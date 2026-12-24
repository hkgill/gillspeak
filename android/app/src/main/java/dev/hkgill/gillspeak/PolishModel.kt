package dev.hkgill.gillspeak

import android.content.Context

/** The on-device models that can polish dictation. The ids are stored in preferences: never change them. */
enum class PolishModel(val id: String, val title: String) {
    S1_MINI("s1-mini", "${S1Mini.NAME} by ${S1Mini.BY}"),
    GEMMA("gemma", "Gemma");

    fun isReady(context: Context) = when (this) {
        S1_MINI -> S1Mini.isReady(context)
        GEMMA -> LocalLlm.isReady(context)
    }

    companion object {
        fun fromId(id: String?): PolishModel? = entries.firstOrNull { it.id == id }
    }
}

/** The model for a phone with no saved choice: Gemma if it was already polishing (with Gemma), else S1-mini if it runs. */
fun defaultPolishModel(alreadyPolishing: Boolean, s1MiniRuns: Boolean) =
    if (alreadyPolishing || !s1MiniRuns) PolishModel.GEMMA else PolishModel.S1_MINI
