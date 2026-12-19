package uz.tarjimon.overlay

import android.annotation.SuppressLint
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.graphics.Bitmap
import android.graphics.PixelFormat
import android.hardware.display.DisplayManager
import android.hardware.display.VirtualDisplay
import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioPlaybackCaptureConfiguration
import android.media.AudioRecord
import android.media.Image
import android.media.ImageReader
import android.media.MediaRecorder
import android.media.projection.MediaProjection
import android.media.projection.MediaProjectionManager
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.speech.tts.TextToSpeech
import android.util.Log
import android.view.WindowManager
import android.widget.Toast
import java.io.ByteArrayOutputStream
import java.io.IOException
import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.Executors
import java.util.concurrent.ThreadPoolExecutor
import java.util.concurrent.TimeUnit
import kotlin.math.sqrt

/**
 * Asosiy ish shu yerda: video ovozini yozib oladi, bo'laklab Gemini'ga yuboradi,
 * tarjimani suzuvchi oynada ko'rsatadi va xohlansa o'qib beradi.
 */
class TranslatorService : Service() {

    private val main = Handler(Looper.getMainLooper())
    private lateinit var prefs: Prefs
    private lateinit var gemini: GeminiClient

    private var projection: MediaProjection? = null
    private var audioRecord: AudioRecord? = null
    private var captureThread: Thread? = null
    private var virtualDisplay: VirtualDisplay? = null
    private var imageReader: ImageReader? = null
    private val imageLock = Any()
    private var latestImage: Image? = null

    private var overlay: SubtitleOverlay? = null
    private var tts: TextToSpeech? = null
    private var ttsReady = false

    @Volatile private var running = false
    @Volatile private var paused = false
    @Volatile private var lastSubtitle: String? = null

    // Audio tarjimasi: navbat to'lib ketsa eng eski bo'lak tashlanadi (kechikish oshmasligi uchun)
    private val audioExecutor = ThreadPoolExecutor(
        1, 1, 0L, TimeUnit.MILLISECONDS, ArrayBlockingQueue(2), ThreadPoolExecutor.DiscardOldestPolicy(),
    )
    private val screenExecutor = Executors.newSingleThreadExecutor()

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == ACTION_STOP) {
            stopSelf()
            return START_NOT_STICKY
        }
        if (running) return START_NOT_STICKY

        startAsForeground()

        val resultCode = intent?.getIntExtra(EXTRA_RESULT_CODE, 0) ?: 0
        @Suppress("DEPRECATION")
        val data: Intent? = intent?.getParcelableExtra(EXTRA_DATA)
        if (data == null) { stopSelf(); return START_NOT_STICKY }

        prefs = Prefs(this)
        gemini = GeminiClient(prefs.apiKey, prefs.model)

        val mpm = getSystemService(MediaProjectionManager::class.java)
        val mp = mpm.getMediaProjection(resultCode, data)
        if (mp == null) { stopSelf(); return START_NOT_STICKY }
        projection = mp
        mp.registerCallback(object : MediaProjection.Callback() {
            override fun onStop() { main.post { stopSelf() } }
        }, main)

        running = true
        isRunning = true
        setupOverlay()
        setupScreenCapture(mp)
        if (prefs.speak) setupTts()
        if (!startAudio(mp)) {
            overlay?.setStatus("⚠ Ovozni yozib bo'lmadi")
        }
        return START_NOT_STICKY
    }

    // ---------------- Bildirishnoma / foreground ----------------

    private fun startAsForeground() {
        val nm = getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(
            NotificationChannel(CHANNEL, "Jonli tarjima", NotificationManager.IMPORTANCE_LOW)
        )
        val stopIntent = PendingIntent.getService(
            this, 1, Intent(this, TranslatorService::class.java).setAction(ACTION_STOP),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        )
        val openIntent = PendingIntent.getActivity(
            this, 2, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE,
        )
        val notification = Notification.Builder(this, CHANNEL)
            .setSmallIcon(R.drawable.ic_launcher)
            .setContentTitle("Jonli tarjima ishlayapti")
            .setContentText("Video ovozi tarjima qilinmoqda")
            .setContentIntent(openIntent)
            .setOngoing(true)
            .addAction(Notification.Action.Builder(null, "To'xtatish", stopIntent).build())
            .build()

        val type = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R)
            ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION or ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE
        else
            ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION
        startForeground(NOTIFICATION_ID, notification, type)
    }

    // ---------------- Suzuvchi oyna ----------------

    private fun setupOverlay() {
        overlay = SubtitleOverlay(
            this, prefs.textSize,
            onPauseToggle = {
                paused = !paused
                overlay?.setPaused(paused)
                overlay?.setStatus(if (paused) "To'xtatilgan" else "Tinglanmoqda…")
            },
            onScreenTranslate = { translateScreen() },
            onClose = { stopSelf() },
        ).also {
            it.show()
            if (!prefs.showSubtitles) it.setSubtitle("Faqat ovozli tarjima yoqilgan")
        }
    }

    private fun showResult(text: String) {
        lastSubtitle = text
        main.post {
            if (prefs.showSubtitles) overlay?.setSubtitle(text)
            overlay?.setStatus(if (paused) "To'xtatilgan" else "Tinglanmoqda…")
            speak(text)
        }
    }

    private fun showError(e: Exception) {
        val msg = when (e) {
            is GeminiException -> e.message ?: "Xato"
            is IOException -> "Internet bilan muammo"
            else -> "Xato: ${e.message}"
        }
        Log.w(TAG, "translate failed", e)
        main.post { overlay?.setStatus("⚠ $msg") }
    }

    // ---------------- Ovozli tarjima (TTS) ----------------

    private fun setupTts() {
        tts = TextToSpeech(this) { status ->
            val engine = tts ?: return@TextToSpeech
            if (status != TextToSpeech.SUCCESS) return@TextToSpeech
            val res = engine.setLanguage(prefs.language.locale)
            if (res == TextToSpeech.LANG_MISSING_DATA || res == TextToSpeech.LANG_NOT_SUPPORTED) {
                Toast.makeText(this, "Telefoningizda ${prefs.language.label} ovozi yo'q — faqat subtitr chiqadi", Toast.LENGTH_LONG).show()
                return@TextToSpeech
            }
            // ASSISTANT turidagi ovoz video ovozi bilan birga qayta yozib olinmaydi
            engine.setAudioAttributes(
                AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_ASSISTANT)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                    .build()
            )
            engine.setSpeechRate(1.1f)
            ttsReady = true
        }
    }

    private fun speak(text: String) {
        if (!prefs.speak || !ttsReady) return
        tts?.speak(text, TextToSpeech.QUEUE_ADD, null, System.nanoTime().toString())
    }

    // ---------------- Audio yozib olish ----------------

    @SuppressLint("MissingPermission")
    private fun startAudio(mp: MediaProjection): Boolean {
        val format = AudioFormat.Builder()
            .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
            .setSampleRate(SAMPLE_RATE)
            .setChannelMask(AudioFormat.CHANNEL_IN_MONO)
            .build()
        val minBuf = AudioRecord.getMinBufferSize(SAMPLE_RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
        val builder = AudioRecord.Builder()
            .setAudioFormat(format)
            .setBufferSizeInBytes(maxOf(minBuf, SAMPLE_RATE * 2) * 2)
        if (prefs.useMic) {
            builder.setAudioSource(MediaRecorder.AudioSource.VOICE_RECOGNITION)
        } else {
            builder.setAudioPlaybackCaptureConfig(
                AudioPlaybackCaptureConfiguration.Builder(mp)
                    .addMatchingUsage(AudioAttributes.USAGE_MEDIA)
                    .addMatchingUsage(AudioAttributes.USAGE_GAME)
                    .addMatchingUsage(AudioAttributes.USAGE_UNKNOWN)
                    .build()
            )
        }
        val record = try { builder.build() } catch (e: Exception) {
            Log.e(TAG, "AudioRecord build failed", e); return false
        }
        if (record.state != AudioRecord.STATE_INITIALIZED) { record.release(); return false }
        audioRecord = record
        record.startRecording()

        captureThread = Thread({ captureLoop(record) }, "audio-capture").also { it.start() }
        return true
    }

    private fun captureLoop(record: AudioRecord) {
        val chunkBytes = SAMPLE_RATE * 2 * prefs.chunkSeconds
        val buf = ByteArray(4096)
        var chunk = ByteArrayOutputStream(chunkBytes)
        while (running) {
            val n = try { record.read(buf, 0, buf.size) } catch (e: Exception) { break }
            if (n <= 0) {
                if (n < 0) try { Thread.sleep(50) } catch (e: InterruptedException) { break }
                continue
            }
            if (paused) { chunk.reset(); continue }
            chunk.write(buf, 0, n)
            if (chunk.size() >= chunkBytes) {
                val pcm = chunk.toByteArray()
                chunk = ByteArrayOutputStream(chunkBytes)
                if (rms(pcm) < SILENCE_RMS) continue   // jimlik — so'rov yubormaymiz
                audioExecutor.execute { translateChunk(pcm) }
            }
        }
    }

    private fun translateChunk(pcm: ByteArray) {
        if (!running) return
        try {
            val text = gemini.translateAudio(pcm, SAMPLE_RATE, prefs.language.promptName, lastSubtitle)
            if (text != null) showResult(text)
        } catch (e: Exception) {
            showError(e)
        }
    }

    private fun rms(pcm: ByteArray): Double {
        var sum = 0.0
        var i = 0
        while (i + 1 < pcm.size) {
            val s = ((pcm[i + 1].toInt() shl 8) or (pcm[i].toInt() and 0xFF)).toShort().toDouble()
            sum += s * s
            i += 2
        }
        return sqrt(sum / (pcm.size / 2).coerceAtLeast(1))
    }

    // ---------------- Ekrandagi matnni tarjima qilish ----------------

    @SuppressLint("WrongConstant")
    private fun setupScreenCapture(mp: MediaProjection) {
        val wm = getSystemService(WindowManager::class.java)
        val (sw, sh) = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            val b = wm.maximumWindowMetrics.bounds; b.width() to b.height()
        } else {
            val m = resources.displayMetrics; m.widthPixels to m.heightPixels
        }
        val scale = minOf(1f, 720f / minOf(sw, sh))
        val w = (sw * scale).toInt() / 2 * 2
        val h = (sh * scale).toInt() / 2 * 2
        val reader = ImageReader.newInstance(w, h, PixelFormat.RGBA_8888, 3)
        reader.setOnImageAvailableListener({ r ->
            val img = r.acquireLatestImage() ?: return@setOnImageAvailableListener
            synchronized(imageLock) { latestImage?.close(); latestImage = img }
        }, main)
        imageReader = reader
        virtualDisplay = mp.createVirtualDisplay(
            "tarjimon-screen", w, h, resources.displayMetrics.densityDpi,
            DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR, reader.surface, null, main,
        )
    }

    private fun translateScreen() {
        overlay?.setStatus("Ekran o'qilmoqda…")
        overlay?.setVisible(false)          // oynaning o'zi rasmga tushmasin
        main.postDelayed({
            val bitmap = grabFrame()
            overlay?.setVisible(true)
            if (bitmap == null) { overlay?.setStatus("⚠ Ekran rasmini olib bo'lmadi"); return@postDelayed }
            overlay?.setStatus("Tarjima qilinmoqda…")
            screenExecutor.execute {
                try {
                    val jpeg = ByteArrayOutputStream().use {
                        bitmap.compress(Bitmap.CompressFormat.JPEG, 85, it); it.toByteArray()
                    }
                    bitmap.recycle()
                    val text = gemini.translateScreen(jpeg, prefs.language.promptName)
                    showResult(text ?: "Ekranda tarjima qilinadigan matn topilmadi")
                } catch (e: Exception) {
                    showError(e)
                }
            }
        }, 350)
    }

    private fun grabFrame(): Bitmap? = synchronized(imageLock) {
        val img = latestImage ?: return null
        val plane = img.planes[0]
        val rowPadding = plane.rowStride - plane.pixelStride * img.width
        val full = Bitmap.createBitmap(img.width + rowPadding / plane.pixelStride, img.height, Bitmap.Config.ARGB_8888)
        plane.buffer.rewind()
        full.copyPixelsFromBuffer(plane.buffer)
        if (rowPadding == 0) full
        else Bitmap.createBitmap(full, 0, 0, img.width, img.height).also { full.recycle() }
    }

    // ---------------- Tozalash ----------------

    override fun onDestroy() {
        running = false
        isRunning = false
        audioRecord?.let { runCatching { it.stop() } }
        captureThread?.let { it.interrupt(); runCatching { it.join(500) } }
        audioRecord?.release()
        audioRecord = null
        audioExecutor.shutdownNow()
        screenExecutor.shutdownNow()
        virtualDisplay?.release()
        synchronized(imageLock) { latestImage?.close(); latestImage = null }
        imageReader?.close()
        projection?.stop()
        projection = null
        overlay?.remove()
        tts?.shutdown()
        super.onDestroy()
    }

    companion object {
        private const val TAG = "Tarjimon"
        const val ACTION_START = "uz.tarjimon.overlay.START"
        const val ACTION_STOP = "uz.tarjimon.overlay.STOP"
        const val EXTRA_RESULT_CODE = "resultCode"
        const val EXTRA_DATA = "data"
        private const val CHANNEL = "translator"
        private const val NOTIFICATION_ID = 42
        private const val SAMPLE_RATE = 16_000
        private const val SILENCE_RMS = 150.0

        @Volatile var isRunning = false
            private set

        fun stop(context: Context) {
            context.startService(Intent(context, TranslatorService::class.java).setAction(ACTION_STOP))
        }
    }
}
