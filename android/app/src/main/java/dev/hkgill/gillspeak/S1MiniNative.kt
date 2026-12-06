package dev.hkgill.gillspeak

/** llama.cpp running S1-mini. One model at a time; [S1Mini] serialises every call. */
internal object S1MiniNative {
    init { System.loadLibrary("gillspeak_s1mini") }
    external fun load(path: String, threads: Int)
    external fun free()
    /** [prompt] is the whole chat-templated input as UTF-8; returns the reply as UTF-8. */
    external fun generate(prompt: ByteArray, maxTokens: Int): ByteArray
}
