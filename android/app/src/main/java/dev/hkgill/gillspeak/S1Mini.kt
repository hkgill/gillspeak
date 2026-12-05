package dev.hkgill.gillspeak

import android.app.DownloadManager
import android.content.Context
import android.net.Uri
import android.os.SystemClock
import android.util.Log
import java.io.File
import java.util.concurrent.Executors
import java.util.concurrent.ScheduledFuture
import java.util.concurrent.TimeUnit

/**
 * "S1-mini" by "Superwhisper": a 0.6B model trained only to turn raw dictation into clean written text (fillers out,
 * self-corrections resolved, punctuation, numbers written as numbers). English only. It runs on the phone's CPU
 * through llama.cpp; nothing leaves the phone. Its licence (Apache 2.0 plus a naming term) asks that it is always
 * called "S1-mini" by "Superwhisper", so the app names it that way wherever it appears.
 *
 * The 484 MB Q4_K_M build, pinned to one revision, is fetched by DownloadManager over Wi-Fi and checked against its
 * SHA256, like [LocalLlm]'s Gemma. It is released after ten idle minutes.
 */
object S1Mini {
    const val NAME = "S1-mini"
    const val BY = "Superwhisper"
    const val FILE = "s1-mini-q4_k_m.gguf"
    const val SIZE = 484_219_808L
    const val SHA256 = "3b41ebe2502cbd03e811d5d16b022f5ab551eda58d62597d152f89535003c634"
    private const val URL = "https://huggingface.co/superwhisper/s1-mini-GGUF/resolve/" +
        "34add00a48a2e5d24e5a4ee5405a99620a3a240c/$FILE"
    private const val DOWNLOAD_DIR = "s1mini-download"
    private const val IDLE_RELEASE_MS = 10 * 60_000L

    // The model card's system prompt and control line, word for word: the model was never trained without them.
    private const val SYSTEM = "You are a text normalizer for speech-to-text transcripts. The input begins with a " +
        "control line specifying the styling, structure, and context settings; clean the transcript to match those " +
        "settings and output only the cleaned text."
    private const val CONTROL = "[Styling: semi-formal] [Structure: prose] [Context: general]"

    // The card asks for single passes under about 1,000 tokens; at roughly four characters a token, longer
    // dictation is left to the rules.
    const val MAX_CHARS = 3500

    data class Reply(val text: String, val ms: Long, val loadMs: Long)

    private val lock = Any()
    private var loaded = false
    private val background = Executors.newSingleThreadScheduledExecutor()
    private var releaseTask: ScheduledFuture<*>? = null

    fun file(context: Context) = File(context.filesDir, "models/$FILE")
    fun isReady(context: Context) = supported && file(context).length() == SIZE

    /**
     * llama.cpp is built for ARMv8.2 with dot-product and half-float arithmetic (see CMakeLists.txt). Most phones since
     * 2017 have both, but arm64 doesn't require them, and running without them would crash the app with an illegal
     * instruction, which no catch can stop. So the model is only offered where the kernel lists both features.
     */
    val supported: Boolean by lazy {
        runCatching { cpuSupports(File("/proc/cpuinfo").readText()) }.getOrDefault(false)
    }

    /** Whether every core in a /proc/cpuinfo listing has dot product (asimddp) and FP16 arithmetic (asimdhp). */
    fun cpuSupports(cpuinfo: String): Boolean {
        val cores = cpuinfo.lines().filter { it.startsWith("Features") }.map { it.substringAfter(':').trim().split(Regex("\\s+")).toSet() }
        return cores.isNotEmpty() && cores.all { "asimddp" in it && "asimdhp" in it }
    }

    /** The chat-templated input, as the model card writes it out by hand (Qwen3 ChatML, thinking off). */
    fun prompt(transcript: String) = "<|im_start|>system\n$SYSTEM<|im_end|>\n" +
        "<|im_start|>user\n$CONTROL\n$transcript<|im_end|>\n" +
        "<|im_start|>assistant\n<think>\n\n</think>\n\n"

    /** The card's ceiling for the reply: 1.3 × the input's tokens + 32, with tokens estimated from characters. */
    fun maxTokens(transcript: String) = (transcript.length / 3) * 13 / 10 + 32

    // ---- Download: one file, like Gemma's ----

    @Volatile private var installing = false
    @Volatile private var failure: String? = null
    // Callers waiting on the install that is running (the download broadcast's goAsync), told when it ends.
    private val waiting = mutableListOf<() -> Unit>()

    private fun dm(context: Context) = context.getSystemService(DownloadManager::class.java)
    private fun prefs(context: Context) = context.getSharedPreferences("s1mini_download", Context.MODE_PRIVATE)
    private fun pendingId(context: Context) = prefs(context).getLong("id", -1).takeIf { it >= 0 }
    private fun setPending(context: Context, id: Long?) =
        prefs(context).edit().apply { if (id == null) remove("id") else putLong("id", id) }.apply()
    private fun downloaded(context: Context) = File(context.getExternalFilesDir(DOWNLOAD_DIR), FILE)
    private fun partFile(context: Context) = File(file(context).path + ".part")

    fun owns(context: Context, id: Long) = id == pendingId(context)

    fun refresh(context: Context): LocalAsr.Status {
        if (installing) return LocalAsr.Status.Installing
        if (isReady(context)) return LocalAsr.Status.Ready
        failure?.let { return LocalAsr.Status.Failed(it) }
        val id = pendingId(context) ?: return LocalAsr.Status.Missing
        dm(context).query(DownloadManager.Query().setFilterById(id)).use { c ->
            if (!c.moveToFirst()) return fail(context, "the download was cancelled")
            val reason = c.getInt(c.getColumnIndexOrThrow(DownloadManager.COLUMN_REASON))
            return when (c.getInt(c.getColumnIndexOrThrow(DownloadManager.COLUMN_STATUS))) {
                DownloadManager.STATUS_SUCCESSFUL -> { install(context); LocalAsr.Status.Installing }
                DownloadManager.STATUS_FAILED -> fail(context, "the download failed (error $reason)")
                else -> LocalAsr.Status.Downloading(
                    c.getLong(c.getColumnIndexOrThrow(DownloadManager.COLUMN_BYTES_DOWNLOADED_SO_FAR)).coerceAtLeast(0), SIZE,
                    reason == DownloadManager.PAUSED_QUEUED_FOR_WIFI,
                )
            }
        }
    }

    private fun fail(context: Context, reason: String): LocalAsr.Status {
        cancelDownload(context)
        failure = reason
        return LocalAsr.Status.Failed(reason)
    }

    fun download(context: Context) {
        failure = null
        if (!supported || isReady(context) || pendingId(context) != null) return
        downloaded(context).delete()
        val request = DownloadManager.Request(Uri.parse(URL))
            .setTitle("${Settings.APP_NAME}: $NAME by $BY")
            .setDescription(FILE)
            .setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE)
            .setAllowedOverMetered(false)
            .setAllowedOverRoaming(false)
            // Unmetered mobile data counts as allowed above; this keeps the 484 MB to Wi-Fi.
            .setAllowedNetworkTypes(DownloadManager.Request.NETWORK_WIFI)
            .setDestinationInExternalFilesDir(context, DOWNLOAD_DIR, FILE)
        setPending(context, dm(context).enqueue(request))
        Log.i(Dictation.TAG, "s1-mini download queued")
    }

    fun cancelDownload(context: Context) {
        pendingId(context)?.let { dm(context).remove(it) }
        setPending(context, null)
    }

    /** Copies the finished download into private storage, checking its SHA256 on the way. */
    fun install(context: Context, onDone: () -> Unit = {}) {
        synchronized(waiting) {
            waiting += onDone
            if (installing) return // the running install calls onDone when it ends
            installing = true
        }
        background.execute {
            try {
                val part = partFile(context).also { it.parentFile?.mkdirs() }
                val md = java.security.MessageDigest.getInstance("SHA-256")
                downloaded(context).inputStream().use { input ->
                    part.outputStream().use { out ->
                        val buf = ByteArray(1 shl 20)
                        while (true) {
                            val n = input.read(buf)
                            if (n < 0) break
                            md.update(buf, 0, n)
                            out.write(buf, 0, n)
                        }
                    }
                }
                if (md.digest().joinToString("") { "%02x".format(it) } != SHA256) {
                    part.delete()
                    fail(context, "the model failed its checksum")
                    Log.e(Dictation.TAG, "s1-mini install: checksum mismatch")
                } else if (!part.renameTo(file(context))) {
                    // Keep the verified download and its id: opening the app tries the install again.
                    part.delete()
                    failure = "the model couldn't be moved into place"
                    Log.e(Dictation.TAG, "s1-mini install: rename failed")
                } else {
                    pendingId(context)?.let { dm(context).remove(it) }
                    setPending(context, null)
                    Log.i(Dictation.TAG, "s1-mini download complete and verified")
                }
            } catch (e: Exception) {
                Log.e(Dictation.TAG, "s1-mini install failed", e)
                partFile(context).delete()
                fail(context, e.message ?: e.javaClass.simpleName)
            } finally {
                val done = synchronized(waiting) {
                    installing = false
                    waiting.toList().also { waiting.clear() }
                }
                done.forEach { it() }
            }
        }
    }

    fun delete(context: Context, onDone: () -> Unit) {
        background.execute {
            synchronized(lock) {
                releaseTask?.cancel(false)
                unload()
                cancelDownload(context)
                file(context).delete()
                partFile(context).delete()
                failure = null
            }
            onDone()
        }
    }

    // ---- Running ----

    /** Loads the model ahead of time so the first clean-up doesn't wait. Worker thread only. */
    fun warm(context: Context) {
        if (!isReady(context)) return
        synchronized(lock) { load(context) }
        scheduleRelease()
    }

    /** Cleans one transcript. Throws if the model can't run; worker thread only. */
    fun clean(context: Context, transcript: String): Reply {
        val t0 = SystemClock.uptimeMillis()
        val loadMs: Long
        val text: String
        try {
            synchronized(lock) {
                val tl = SystemClock.uptimeMillis()
                load(context)
                loadMs = SystemClock.uptimeMillis() - tl
                text = String(S1MiniNative.generate(prompt(transcript).toByteArray(), maxTokens(transcript)), Charsets.UTF_8).trim()
            }
        } finally {
            scheduleRelease()
        }
        val ms = SystemClock.uptimeMillis() - t0
        Log.i(Dictation.TAG, "s1-mini ${ms - loadMs} ms${if (loadMs > 50) " + load $loadMs ms" else ""}")
        return Reply(text, ms, loadMs)
    }

    private fun load(context: Context) {
        if (loaded) return
        val t0 = SystemClock.uptimeMillis()
        // The big cores do the work; more threads than that only fight over them.
        S1MiniNative.load(file(context).path, Runtime.getRuntime().availableProcessors().coerceIn(2, 4))
        loaded = true
        Log.i(Dictation.TAG, "s1-mini loaded in ${SystemClock.uptimeMillis() - t0} ms")
    }

    private fun unload() {
        if (!loaded) return
        S1MiniNative.free()
        loaded = false
    }

    private fun scheduleRelease() {
        releaseTask?.cancel(false)
        releaseTask = background.schedule({
            synchronized(lock) {
                unload()
                Log.i(Dictation.TAG, "s1-mini released")
            }
        }, IDLE_RELEASE_MS, TimeUnit.MILLISECONDS)
    }
}
