package uz.tarjimon.overlay

import android.util.Base64
import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.net.HttpURLConnection
import java.net.URL
import java.nio.ByteBuffer
import java.nio.ByteOrder

class GeminiException(message: String) : Exception(message)

/** Gemini API bilan oddiy HTTP orqali ishlash (qo'shimcha kutubxonasiz). */
class GeminiClient(private val apiKey: String, private val model: String) {

    @Volatile private var thinkingSupported = true

    /** Audio bo'lakni (16-bit PCM, mono) tinglab, tarjimasini qaytaradi. Nutq bo'lmasa null. */
    fun translateAudio(pcm: ByteArray, sampleRate: Int, targetLanguage: String, previous: String?): String? {
        val context = if (previous.isNullOrBlank()) "" else
            "\nFor context, the previous subtitle was: \"$previous\" (do not repeat it)."
        val prompt = """
            You are a live subtitle translator. Listen to this short audio clip cut from a video.
            Translate everything that is spoken into $targetLanguage.
            Output ONLY the translated text as one or two short subtitle lines. No quotes, no notes, no original text.
            If there is no clear human speech (only music, noise or silence), output exactly: -$context
        """.trimIndent()
        val wav = pcmToWav(pcm, sampleRate)
        return clean(generate(prompt, "audio/wav", wav))
    }

    /** Ekran rasmidagi matn va xabarlarni tarjima qiladi. */
    fun translateScreen(jpeg: ByteArray, targetLanguage: String): String? {
        val prompt = """
            This is a screenshot of a phone screen. Translate the meaningful text on it
            (chat messages, captions, subtitles, comments, posts) into $targetLanguage.
            For chat messages use the form "Name: message", one per line, keep the original order.
            Skip the status bar, buttons, menus and text already in $targetLanguage.
            Output ONLY the translations. If there is nothing to translate, output exactly: -
        """.trimIndent()
        return clean(generate(prompt, "image/jpeg", jpeg))
    }

    private fun clean(text: String?): String? {
        val t = text?.trim()?.trim('"')?.trim() ?: return null
        if (t.isEmpty() || t == "-" || t == "—") return null
        return t
    }

    private fun generate(prompt: String, mime: String, data: ByteArray): String? {
        val body = buildBody(prompt, mime, data, thinkingSupported)
        try {
            return post(body)
        } catch (e: HttpError) {
            // Ba'zi modellar "thinkingBudget=0" ni qabul qilmaydi — usiz qayta yuboramiz
            if (e.code == 400 && thinkingSupported && e.body.contains("thinking", ignoreCase = true)) {
                thinkingSupported = false
                return post(buildBody(prompt, mime, data, false))
            }
            throw GeminiException(e.userMessage())
        }
    }

    private fun buildBody(prompt: String, mime: String, data: ByteArray, noThinking: Boolean): String {
        val parts = JSONArray()
            .put(JSONObject().put("text", prompt))
            .put(JSONObject().put("inline_data", JSONObject()
                .put("mime_type", mime)
                .put("data", Base64.encodeToString(data, Base64.NO_WRAP))))
        val config = JSONObject().put("temperature", 0.2)
        if (noThinking) config.put("thinkingConfig", JSONObject().put("thinkingBudget", 0))
        return JSONObject()
            .put("contents", JSONArray().put(JSONObject().put("role", "user").put("parts", parts)))
            .put("generationConfig", config)
            .toString()
    }

    private class HttpError(val code: Int, val body: String) : Exception() {
        fun userMessage(): String {
            val msg = runCatching {
                JSONObject(body).getJSONObject("error").getString("message")
            }.getOrDefault(body.take(200))
            return when (code) {
                400 -> if (msg.contains("API key", true)) "API kalit noto'g'ri" else "Xato so'rov: $msg"
                401, 403 -> "API kalit noto'g'ri yoki ruxsat yo'q"
                404 -> "Model topilmadi. Sozlamalarda model nomini tekshiring"
                429 -> "Limit tugadi, biroz kuting"
                else -> "Server xatosi ($code): $msg"
            }
        }
    }

    private fun post(json: String): String? {
        val url = URL("https://generativelanguage.googleapis.com/v1beta/models/$model:generateContent")
        val conn = url.openConnection() as HttpURLConnection
        try {
            conn.requestMethod = "POST"
            conn.connectTimeout = 15_000
            conn.readTimeout = 30_000
            conn.doOutput = true
            conn.setRequestProperty("Content-Type", "application/json; charset=utf-8")
            conn.setRequestProperty("x-goog-api-key", apiKey)
            conn.outputStream.use { it.write(json.toByteArray(Charsets.UTF_8)) }
            val code = conn.responseCode
            val stream = if (code in 200..299) conn.inputStream else conn.errorStream
            val text = stream?.bufferedReader(Charsets.UTF_8)?.use { it.readText() } ?: ""
            if (code !in 200..299) throw HttpError(code, text)
            return extractText(text)
        } finally {
            conn.disconnect()
        }
    }

    private fun extractText(response: String): String? {
        val candidates = JSONObject(response).optJSONArray("candidates") ?: return null
        if (candidates.length() == 0) return null
        val parts = candidates.getJSONObject(0).optJSONObject("content")?.optJSONArray("parts") ?: return null
        val sb = StringBuilder()
        for (i in 0 until parts.length()) {
            val p = parts.getJSONObject(i)
            if (p.optBoolean("thought", false)) continue
            sb.append(p.optString("text", ""))
        }
        return sb.toString()
    }

    companion object {
        fun pcmToWav(pcm: ByteArray, sampleRate: Int): ByteArray {
            val header = ByteBuffer.allocate(44).order(ByteOrder.LITTLE_ENDIAN).apply {
                put("RIFF".toByteArray()); putInt(36 + pcm.size); put("WAVE".toByteArray())
                put("fmt ".toByteArray()); putInt(16); putShort(1); putShort(1)
                putInt(sampleRate); putInt(sampleRate * 2); putShort(2); putShort(16)
                put("data".toByteArray()); putInt(pcm.size)
            }.array()
            return ByteArrayOutputStream(44 + pcm.size).apply { write(header); write(pcm) }.toByteArray()
        }
    }
}
