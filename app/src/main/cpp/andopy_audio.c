/*
 * Andopy's audio library: a small, flat C API over miniaudio's engine, loaded from Python with ctypes
 * (app/src/main/python/andopy_audio.py). It needs no Python headers, so it doesn't depend on the
 * Python version.
 *
 * Everything that plays is a "voice": a sound decoded from a file (WAV, MP3, FLAC, Ogg Vorbis),
 * a file streamed while it plays, samples copied from memory, or a ring buffer that Python keeps
 * filling (a stream). Python never runs on the audio thread: it only pushes samples and flips settings.
 *
 * Build for a desktop test with:  cc -shared -fPIC -O1 andopy_audio.c -o libandopy_audio.so -lm -lpthread -ldl
 */

#define STB_VORBIS_HEADER_ONLY
#include "stb_vorbis.c"

#define MA_NO_ENCODING
#define MA_NO_GENERATION
#ifdef __ANDROID__
#define MA_ENABLE_ONLY_SPECIFIC_BACKENDS
#define MA_ENABLE_AAUDIO
#define MA_ENABLE_OPENSL
#define MA_ENABLE_NULL
#endif
#define MINIAUDIO_IMPLEMENTATION
#include "miniaudio.h"

#undef STB_VORBIS_HEADER_ONLY
#include "stb_vorbis.c"

#include <stdlib.h>

#ifdef _WIN32
#define AA_API __declspec(dllexport)
#else
#define AA_API __attribute__((visibility("default")))
#endif

enum { KIND_FILE = 0, KIND_BUFFER = 1, KIND_STREAM = 2 };
enum { SET_VOLUME = 0, SET_PAN = 1, SET_PITCH = 2, SET_LOOPING = 3 };

typedef struct {
    ma_sound sound;
    int kind;
    int streamed;          /* KIND_FILE loaded with MA_SOUND_FLAG_STREAM (can't be copied) */
    ma_audio_buffer buffer; /* KIND_BUFFER */
    ma_pcm_rb rb;          /* KIND_STREAM */
} aa_voice;

static ma_context g_context;
static int g_has_context = 0;
static ma_engine g_engine;
static int g_ready = 0;

static const ma_uint32 SOUND_FLAGS = MA_SOUND_FLAG_NO_SPATIALIZATION;

/* Starts the engine. null_backend = 1 plays into nothing (for tests); sample_rate 0 = the device's. */
AA_API int aa_init(int null_backend, int sample_rate) {
    if (g_ready) return MA_SUCCESS;
    ma_engine_config config = ma_engine_config_init();
    config.sampleRate = (ma_uint32)(sample_rate > 0 ? sample_rate : 0);
    config.periodSizeInMilliseconds = 10;
    if (null_backend) {
        ma_backend backends[] = { ma_backend_null };
        ma_result r = ma_context_init(backends, 1, NULL, &g_context);
        if (r != MA_SUCCESS) return r;
        g_has_context = 1;
        config.pContext = &g_context;
    }
    ma_result result = ma_engine_init(&config, &g_engine);
    if (result != MA_SUCCESS) {
        if (g_has_context) ma_context_uninit(&g_context);
        g_has_context = 0;
        return result;
    }
    g_ready = 1;
    return MA_SUCCESS;
}

/* Stops the engine. Every voice must be freed first. */
AA_API void aa_shutdown(void) {
    if (!g_ready) return;
    ma_engine_uninit(&g_engine);
    if (g_has_context) ma_context_uninit(&g_context);
    g_has_context = 0;
    g_ready = 0;
}

AA_API int aa_ready(void) { return g_ready; }

AA_API const char* aa_error(int result) { return ma_result_description((ma_result)result); }

AA_API int aa_sample_rate(void) { return g_ready ? (int)ma_engine_get_sample_rate(&g_engine) : 0; }

AA_API int aa_set_master_volume(float volume) {
    return g_ready ? ma_engine_set_volume(&g_engine, volume) : MA_INVALID_OPERATION;
}

AA_API double aa_time(void) {
    return g_ready ? (double)ma_engine_get_time_in_milliseconds(&g_engine) / 1000.0 : 0.0;
}

static aa_voice* new_voice(int kind, int* result) {
    if (!g_ready) {
        *result = MA_INVALID_OPERATION;
        return NULL;
    }
    aa_voice* v = (aa_voice*)calloc(1, sizeof(aa_voice));
    if (v == NULL) *result = MA_OUT_OF_MEMORY;
    else v->kind = kind;
    return v;
}

/* A sound from a file: decoded into memory, or streamed (stream = 1) for long music. */
AA_API void* aa_sound_file(const char* path, int stream, int* result) {
    aa_voice* v = new_voice(KIND_FILE, result);
    if (v == NULL) return NULL;
    ma_uint32 flags = SOUND_FLAGS | (stream ? MA_SOUND_FLAG_STREAM : MA_SOUND_FLAG_DECODE);
    *result = ma_sound_init_from_file(&g_engine, path, flags, NULL, NULL, &v->sound);
    if (*result != MA_SUCCESS) {
        free(v);
        return NULL;
    }
    v->streamed = stream ? 1 : 0;
    return v;
}

/* A sound from float samples (interleaved), copied. */
AA_API void* aa_sound_samples(const float* data, long long frames, int channels, int sample_rate, int* result) {
    if (frames <= 0 || channels < 1 || channels > 8 || sample_rate <= 0) {
        *result = MA_INVALID_ARGS;
        return NULL;
    }
    aa_voice* v = new_voice(KIND_BUFFER, result);
    if (v == NULL) return NULL;
    ma_audio_buffer_config config = ma_audio_buffer_config_init(ma_format_f32, (ma_uint32)channels, (ma_uint64)frames, data, NULL);
    config.sampleRate = (ma_uint32)sample_rate;
    *result = ma_audio_buffer_init_copy(&config, &v->buffer);
    if (*result != MA_SUCCESS) {
        free(v);
        return NULL;
    }
    *result = ma_sound_init_from_data_source(&g_engine, &v->buffer, SOUND_FLAGS, NULL, &v->sound);
    if (*result != MA_SUCCESS) {
        ma_audio_buffer_uninit(&v->buffer);
        free(v);
        return NULL;
    }
    return v;
}

/*
 * Another voice playing the same sound, so one sound can overlap itself. It shares the original's
 * data: free every copy before the original.
 */
AA_API void* aa_sound_copy(void* source, int* result) {
    aa_voice* src = (aa_voice*)source;
    if (src == NULL || src->kind == KIND_STREAM || (src->kind == KIND_FILE && src->streamed)) {
        *result = MA_INVALID_OPERATION;
        return NULL;
    }
    aa_voice* v = new_voice(src->kind, result);
    if (v == NULL) return NULL;
    if (src->kind == KIND_FILE) {
        *result = ma_sound_init_copy(&g_engine, &src->sound, SOUND_FLAGS, NULL, &v->sound);
    } else {
        ma_audio_buffer_config config = ma_audio_buffer_config_init(
            src->buffer.ref.format, src->buffer.ref.channels, src->buffer.ref.sizeInFrames, src->buffer.ref.pData, NULL);
        config.sampleRate = src->buffer.ref.sampleRate;
        *result = ma_audio_buffer_init(&config, &v->buffer);
        if (*result == MA_SUCCESS) {
            *result = ma_sound_init_from_data_source(&g_engine, &v->buffer, SOUND_FLAGS, NULL, &v->sound);
            if (*result != MA_SUCCESS) ma_audio_buffer_uninit(&v->buffer);
        }
    }
    if (*result != MA_SUCCESS) {
        free(v);
        return NULL;
    }
    return v;
}

/* A stream: a ring buffer of float samples that Python fills while it plays. Silence when empty. */
AA_API void* aa_stream_new(int channels, int sample_rate, int capacity_frames, int* result) {
    if (channels < 1 || channels > 8 || sample_rate <= 0 || capacity_frames <= 0) {
        *result = MA_INVALID_ARGS;
        return NULL;
    }
    aa_voice* v = new_voice(KIND_STREAM, result);
    if (v == NULL) return NULL;
    *result = ma_pcm_rb_init(ma_format_f32, (ma_uint32)channels, (ma_uint32)capacity_frames, NULL, NULL, &v->rb);
    if (*result != MA_SUCCESS) {
        free(v);
        return NULL;
    }
    ma_pcm_rb_set_sample_rate(&v->rb, (ma_uint32)sample_rate);
    *result = ma_sound_init_from_data_source(&g_engine, &v->rb, SOUND_FLAGS, NULL, &v->sound);
    if (*result != MA_SUCCESS) {
        ma_pcm_rb_uninit(&v->rb);
        free(v);
        return NULL;
    }
    return v;
}

/* Adds interleaved frames to a stream. Returns how many fit (the rest didn't: try again later). */
AA_API int aa_stream_write(void* voice, const float* data, int frames) {
    aa_voice* v = (aa_voice*)voice;
    if (v == NULL || v->kind != KIND_STREAM || frames <= 0) return 0;
    ma_uint32 channels = v->rb.channels;
    int written = 0;
    while (written < frames) {
        ma_uint32 count = (ma_uint32)(frames - written);
        void* out;
        if (ma_pcm_rb_acquire_write(&v->rb, &count, &out) != MA_SUCCESS || count == 0) break;
        MA_COPY_MEMORY(out, data + (size_t)written * channels, (size_t)count * channels * sizeof(float));
        if (ma_pcm_rb_commit_write(&v->rb, count) != MA_SUCCESS) break;
        written += (int)count;
    }
    return written;
}

/* Frames waiting in a stream. */
AA_API int aa_stream_queued(void* voice) {
    aa_voice* v = (aa_voice*)voice;
    return (v != NULL && v->kind == KIND_STREAM) ? (int)ma_pcm_rb_available_read(&v->rb) : 0;
}

/* Drops a stream's waiting frames. Only while it's stopped (the audio thread reads it otherwise). */
AA_API void aa_stream_clear(void* voice) {
    aa_voice* v = (aa_voice*)voice;
    if (v != NULL && v->kind == KIND_STREAM && !ma_sound_is_playing(&v->sound)) ma_pcm_rb_reset(&v->rb);
}

AA_API void aa_free(void* voice) {
    aa_voice* v = (aa_voice*)voice;
    if (v == NULL) return;
    ma_sound_uninit(&v->sound);
    if (v->kind == KIND_BUFFER) ma_audio_buffer_uninit(&v->buffer);
    if (v->kind == KIND_STREAM) ma_pcm_rb_uninit(&v->rb);
    free(v);
}

AA_API int aa_start(void* voice) { return voice ? ma_sound_start(&((aa_voice*)voice)->sound) : MA_INVALID_ARGS; }

AA_API int aa_stop(void* voice) { return voice ? ma_sound_stop(&((aa_voice*)voice)->sound) : MA_INVALID_ARGS; }

AA_API void aa_set(void* voice, int what, float value) {
    aa_voice* v = (aa_voice*)voice;
    if (v == NULL) return;
    switch (what) {
        case SET_VOLUME: ma_sound_set_volume(&v->sound, value); break;
        case SET_PAN: ma_sound_set_pan(&v->sound, value); break;
        case SET_PITCH: ma_sound_set_pitch(&v->sound, value > 0.01f ? value : 0.01f); break;
        case SET_LOOPING: ma_sound_set_looping(&v->sound, value != 0.0f); break;
    }
}

/* Fades the volume from `from` (-1 = the current volume) to `to` over ms milliseconds. */
AA_API void aa_fade(void* voice, float from, float to, int ms) {
    if (voice) ma_sound_set_fade_in_milliseconds(&((aa_voice*)voice)->sound, from, to, (ma_uint64)(ms > 0 ? ms : 0));
}

AA_API int aa_playing(void* voice) { return voice ? (int)ma_sound_is_playing(&((aa_voice*)voice)->sound) : 0; }

AA_API int aa_at_end(void* voice) { return voice ? (int)ma_sound_at_end(&((aa_voice*)voice)->sound) : 1; }

AA_API int aa_seek(void* voice, double seconds) {
    aa_voice* v = (aa_voice*)voice;
    if (v == NULL || v->kind == KIND_STREAM) return MA_INVALID_OPERATION;
    return ma_sound_seek_to_second(&v->sound, (float)(seconds > 0 ? seconds : 0));
}

AA_API double aa_cursor(void* voice) {
    float t = 0;
    if (voice) ma_sound_get_cursor_in_seconds(&((aa_voice*)voice)->sound, &t);
    return t;
}

AA_API double aa_length(void* voice) {
    aa_voice* v = (aa_voice*)voice;
    float t = 0;
    if (v != NULL && v->kind != KIND_STREAM) ma_sound_get_length_in_seconds(&v->sound, &t);
    return t;
}
