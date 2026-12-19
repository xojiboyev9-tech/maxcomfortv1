package uz.tarjimon.overlay

import android.content.Context
import java.util.Locale

/** Tarjima qilinadigan til: ekranda ko'rinadigan nom, AI uchun nom va TTS uchun Locale. */
data class Language(val label: String, val promptName: String, val locale: Locale)

val LANGUAGES = listOf(
    Language("O'zbekcha", "Uzbek (Latin script)", Locale("uz")),
    Language("Ўзбекча (кирилл)", "Uzbek (Cyrillic script)", Locale("uz")),
    Language("Русский", "Russian", Locale("ru")),
    Language("English", "English", Locale.ENGLISH),
    Language("Türkçe", "Turkish", Locale("tr")),
    Language("Қазақша", "Kazakh", Locale("kk")),
    Language("Тоҷикӣ", "Tajik", Locale("tg")),
    Language("Кыргызча", "Kyrgyz", Locale("ky")),
    Language("العربية", "Arabic", Locale("ar")),
    Language("한국어", "Korean", Locale.KOREAN),
    Language("中文", "Chinese (Simplified)", Locale.SIMPLIFIED_CHINESE),
)

class Prefs(context: Context) {
    private val sp = context.getSharedPreferences("settings", Context.MODE_PRIVATE)

    var apiKey: String
        get() = sp.getString("apiKey", "") ?: ""
        set(v) = sp.edit().putString("apiKey", v.trim()).apply()

    var languageIndex: Int
        get() = sp.getInt("lang", 0).coerceIn(0, LANGUAGES.lastIndex)
        set(v) = sp.edit().putInt("lang", v).apply()

    val language: Language get() = LANGUAGES[languageIndex]

    var useMic: Boolean
        get() = sp.getBoolean("useMic", false)
        set(v) = sp.edit().putBoolean("useMic", v).apply()

    var showSubtitles: Boolean
        get() = sp.getBoolean("subs", true)
        set(v) = sp.edit().putBoolean("subs", v).apply()

    var speak: Boolean
        get() = sp.getBoolean("speak", false)
        set(v) = sp.edit().putBoolean("speak", v).apply()

    /** Bir bo'lak audio uzunligi, soniya (2..10). */
    var chunkSeconds: Int
        get() = sp.getInt("chunk", 4).coerceIn(2, 10)
        set(v) = sp.edit().putInt("chunk", v).apply()

    var textSize: Int
        get() = sp.getInt("textSize", 18).coerceIn(12, 32)
        set(v) = sp.edit().putInt("textSize", v).apply()

    var model: String
        get() = sp.getString("model", DEFAULT_MODEL)?.ifBlank { DEFAULT_MODEL } ?: DEFAULT_MODEL
        set(v) = sp.edit().putString("model", v.trim()).apply()

    companion object {
        const val DEFAULT_MODEL = "gemini-flash-latest"
    }
}
