// S1-mini by Superwhisper, run on the phone's CPU through llama.cpp. One model, one context, one call at a time:
// S1Mini.kt serialises every call, so nothing here locks.
#include <jni.h>
#include <llama.h>
#include <android/log.h>
#include <string>
#include <vector>

namespace {
llama_model* model = nullptr;
llama_context* ctx = nullptr;
llama_batch_ext* batch = nullptr;
llama_sampler* sampler = nullptr;

constexpr int kContext = 4096;

void fail(JNIEnv* env, const char* message) {
    env->ThrowNew(env->FindClass("java/lang/IllegalStateException"), message);
}

std::string utf8(JNIEnv* env, jbyteArray bytes) {
    const jsize n = env->GetArrayLength(bytes);
    std::string s(static_cast<size_t>(n), '\0');
    env->GetByteArrayRegion(bytes, 0, n, reinterpret_cast<jbyte*>(s.data()));
    return s;
}

// Only warnings and errors reach logcat. llama.cpp's info lines, and its loading dots (sent as "continue" lines,
// which rank above errors), would flood it on every load.
void log(ggml_log_level level, const char* text, void*) {
    if (level == GGML_LOG_LEVEL_WARN || level == GGML_LOG_LEVEL_ERROR) __android_log_write(ANDROID_LOG_WARN, "gillspeak-llama", text);
}

void release() {
    if (sampler) llama_sampler_free(sampler);
    if (batch) llama_batch_ext_free(batch);
    if (ctx) llama_free(ctx);
    if (model) llama_model_free(model);
    sampler = nullptr;
    batch = nullptr;
    ctx = nullptr;
    model = nullptr;
}

// Fills the batch with tokens at consecutive positions from pos0, asking for logits only for the last one.
void set_tokens(const llama_token* tokens, int32_t n, llama_pos pos0) {
    llama_batch_ext_clear(batch);
    for (int32_t i = 0; i < n; ++i) {
        const int32_t idx = llama_batch_ext_add_token(batch, 0, tokens[i]);
        const llama_pos pos = pos0 + i;
        llama_batch_ext_set_pos(batch, idx, &pos);
    }
    llama_batch_ext_set_output_logits(batch, n - 1, true);
}
}  // namespace

extern "C" JNIEXPORT void JNICALL
Java_dev_hkgill_gillspeak_S1MiniNative_load(JNIEnv* env, jobject, jstring path, jint threads) {
    if (model) return;
    llama_log_set(log, nullptr);
    llama_backend_init();
    const char* file = env->GetStringUTFChars(path, nullptr);
    if (!file) return fail(env, "Cannot read the S1-mini path");
    llama_model_params mp = llama_model_default_params();
    mp.n_gpu_layers = 0;
    model = llama_model_load_from_file(file, mp);
    env->ReleaseStringUTFChars(path, file);
    if (!model) return fail(env, "Cannot load S1-mini");

    llama_context_params cp = llama_context_default_params();
    cp.n_ctx = kContext;
    cp.n_batch = kContext;
    cp.n_ubatch = 512;
    cp.n_threads = threads;
    cp.n_threads_batch = threads;
    ctx = llama_init_from_model(model, cp);
    if (!ctx) {
        release();
        return fail(env, "Cannot start S1-mini");
    }
    batch = llama_batch_ext_init(ctx);
    sampler = llama_sampler_chain_init(llama_sampler_chain_default_params());
    llama_sampler_chain_add(sampler, llama_sampler_init_greedy());  // the model card: decode greedily
}

extern "C" JNIEXPORT void JNICALL
Java_dev_hkgill_gillspeak_S1MiniNative_free(JNIEnv*, jobject) {
    release();
}

// Takes the whole prompt, chat template included, as UTF-8 and returns the reply as UTF-8, without the end token.
extern "C" JNIEXPORT jbyteArray JNICALL
Java_dev_hkgill_gillspeak_S1MiniNative_generate(JNIEnv* env, jobject, jbyteArray promptBytes, jint maxTokens) {
    if (!model) {
        fail(env, "S1-mini is not loaded");
        return nullptr;
    }
    const std::string prompt = utf8(env, promptBytes);
    const llama_vocab* vocab = llama_model_get_vocab(model);
    // parse_special: the template's <|im_start|> markers are single tokens, not text.
    const int n = -llama_tokenize(vocab, prompt.data(), prompt.size(), nullptr, 0, false, true);
    if (n <= 0 || n + maxTokens > kContext) {
        fail(env, "The text is too long for S1-mini");
        return nullptr;
    }
    std::vector<llama_token> tokens(n);
    if (llama_tokenize(vocab, prompt.data(), prompt.size(), tokens.data(), n, false, true) < 0) {
        fail(env, "Cannot tokenise the text for S1-mini");
        return nullptr;
    }

    llama_memory_clear(llama_get_memory(ctx), true);  // every clean-up starts fresh
    llama_sampler_reset(sampler);
    set_tokens(tokens.data(), n, 0);
    std::string out;
    llama_pos pos = 0;
    int32_t pending = n;
    bool finished = false;
    for (int i = 0; i < maxTokens; ++i) {
        if (llama_process(ctx, LLAMA_PROCESS_TYPE_DECODE, batch) != 0) {
            fail(env, "S1-mini failed while writing");
            return nullptr;
        }
        pos += pending;
        llama_token next = llama_sampler_sample(sampler, ctx, -1);
        if (llama_vocab_is_eog(vocab, next)) {
            finished = true;
            break;
        }
        char piece[256];
        const int len = llama_token_to_piece(vocab, next, piece, sizeof(piece), 0, false);
        if (len > 0) out.append(piece, static_cast<size_t>(len));
        set_tokens(&next, 1, pos);
        pending = 1;
    }
    // A reply cut off by the token limit may be missing its last sentence: report it, so the rules text is typed.
    if (!finished) {
        fail(env, "S1-mini ran out of room before finishing");
        return nullptr;
    }
    jbyteArray result = env->NewByteArray(static_cast<jsize>(out.size()));
    env->SetByteArrayRegion(result, 0, static_cast<jsize>(out.size()), reinterpret_cast<const jbyte*>(out.data()));
    return result;
}
