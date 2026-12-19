package uz.tarjimon.overlay

import android.Manifest
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.media.projection.MediaProjectionManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.widget.ArrayAdapter
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.RadioButton
import android.widget.SeekBar
import android.widget.Spinner
import android.widget.TextView
import android.widget.Toast

class MainActivity : Activity() {

    private lateinit var prefs: Prefs
    private lateinit var apiKey: EditText
    private lateinit var language: Spinner
    private lateinit var srcMic: RadioButton
    private lateinit var showSubs: CheckBox
    private lateinit var speak: CheckBox
    private lateinit var chunk: SeekBar
    private lateinit var textSize: SeekBar
    private lateinit var model: EditText

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)
        prefs = Prefs(this)

        apiKey = findViewById(R.id.apiKey)
        language = findViewById(R.id.language)
        srcMic = findViewById(R.id.srcMic)
        showSubs = findViewById(R.id.showSubs)
        speak = findViewById(R.id.speak)
        chunk = findViewById(R.id.chunk)
        textSize = findViewById(R.id.textSize)
        model = findViewById(R.id.model)
        val chunkLabel = findViewById<TextView>(R.id.chunkLabel)
        val sizeLabel = findViewById<TextView>(R.id.sizeLabel)

        language.adapter = ArrayAdapter(this, android.R.layout.simple_spinner_dropdown_item, LANGUAGES.map { it.label })

        apiKey.setText(prefs.apiKey)
        language.setSelection(prefs.languageIndex)
        srcMic.isChecked = prefs.useMic
        findViewById<RadioButton>(R.id.srcInternal).isChecked = !prefs.useMic
        showSubs.isChecked = prefs.showSubtitles
        speak.isChecked = prefs.speak
        model.setText(prefs.model)

        // chunk: 2..10 s, textSize: 12..32 sp
        chunk.progress = prefs.chunkSeconds - 2
        chunkLabel.text = "Bo'lak uzunligi: ${prefs.chunkSeconds} s (kam — tezroq, ko'p — aniqroq)"
        chunk.setOnSeekBarChangeListener(onChange { chunkLabel.text = "Bo'lak uzunligi: ${it + 2} s (kam — tezroq, ko'p — aniqroq)" })
        textSize.progress = prefs.textSize - 12
        sizeLabel.text = "Shrift o'lchami: ${prefs.textSize}"
        textSize.setOnSeekBarChangeListener(onChange { sizeLabel.text = "Shrift o'lchami: ${it + 12}" })

        findViewById<TextView>(R.id.keyHelp).setOnClickListener {
            startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("https://aistudio.google.com/apikey")))
        }
        findViewById<Button>(R.id.start).setOnClickListener { onStartClicked() }
        findViewById<Button>(R.id.stop).setOnClickListener {
            TranslatorService.stop(this)
            Toast.makeText(this, "To'xtatildi", Toast.LENGTH_SHORT).show()
        }
    }

    private fun onChange(block: (Int) -> Unit) = object : SeekBar.OnSeekBarChangeListener {
        override fun onProgressChanged(s: SeekBar?, p: Int, fromUser: Boolean) = block(p)
        override fun onStartTrackingTouch(s: SeekBar?) {}
        override fun onStopTrackingTouch(s: SeekBar?) {}
    }

    private fun save() {
        prefs.apiKey = apiKey.text.toString()
        prefs.languageIndex = language.selectedItemPosition
        prefs.useMic = srcMic.isChecked
        prefs.showSubtitles = showSubs.isChecked
        prefs.speak = speak.isChecked
        prefs.chunkSeconds = chunk.progress + 2
        prefs.textSize = textSize.progress + 12
        prefs.model = model.text.toString()
    }

    override fun onPause() {
        super.onPause()
        save()
    }

    // 1) API kalit  2) "Boshqa ilovalar ustida" ruxsati  3) Mikrofon/bildirishnoma  4) Ekranni yozish roziligi
    private fun onStartClicked() {
        save()
        if (prefs.apiKey.isBlank()) {
            toast("Avval Gemini API kalitini kiriting"); apiKey.requestFocus(); return
        }
        if (TranslatorService.isRunning) {
            toast("Allaqachon ishlayapti"); return
        }
        if (!Settings.canDrawOverlays(this)) {
            toast("\"Boshqa ilovalar ustida ko'rsatish\" ruxsatini yoqing, so'ng qaytib Boshlash'ni bosing")
            startActivity(Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, Uri.parse("package:$packageName")))
            return
        }
        val needed = mutableListOf(Manifest.permission.RECORD_AUDIO)
        if (Build.VERSION.SDK_INT >= 33) needed += Manifest.permission.POST_NOTIFICATIONS
        val missing = needed.filter { checkSelfPermission(it) != PackageManager.PERMISSION_GRANTED }
        if (missing.isNotEmpty()) {
            requestPermissions(missing.toTypedArray(), REQ_PERMS); return
        }
        requestProjection()
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode != REQ_PERMS) return
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            toast("Ovozni yozib olish ruxsatisiz tarjima qilib bo'lmaydi"); return
        }
        requestProjection()
    }

    private fun requestProjection() {
        val mpm = getSystemService(MediaProjectionManager::class.java)
        toast("Keyingi oynada \"Butun ekran\" ni tanlang")
        @Suppress("DEPRECATION")
        startActivityForResult(mpm.createScreenCaptureIntent(), REQ_PROJECTION)
    }

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode != REQ_PROJECTION) return
        if (resultCode != RESULT_OK || data == null) {
            toast("Ruxsat berilmadi"); return
        }
        val intent = Intent(this, TranslatorService::class.java)
            .setAction(TranslatorService.ACTION_START)
            .putExtra(TranslatorService.EXTRA_RESULT_CODE, resultCode)
            .putExtra(TranslatorService.EXTRA_DATA, data)
        startForegroundService(intent)
        toast("Boshlandi! Endi videoni oching")
        moveTaskToBack(true)
    }

    private fun toast(msg: String) = Toast.makeText(this, msg, Toast.LENGTH_LONG).show()

    companion object {
        private const val REQ_PERMS = 1
        private const val REQ_PROJECTION = 2
    }
}
