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

#include <math.h>
#include <stdlib.h>
#include <string.h>

#ifdef _WIN32
#define AA_API __declspec(dllexport)
#else
#define AA_API __attribute__((visibility("default")))
#endif

enum { KIND_FILE = 0, KIND_BUFFER = 1, KIND_STREAM = 2 };
enum { SET_VOLUME = 0, SET_PAN = 1, SET_PITCH = 2, SET_LOOPING = 3 };

/*
 * A place for a sound: where it is from the listener's head, heard with two ears. After Brown and Duda's model of a
 * head ("A structural model for binaural sound synthesis", 1998): what's to one side comes to the other ear later, and
 * duller, round the head; and, more simply, what's behind is duller, and height moves a notch in the treble. Every
 * setting glides to where it's told to be, so a head can turn as quickly as it likes without a click.
 */
#define EAR_LINE 256                    /* samples: longer than a head is wide, at 192 kHz */
#define EAR_BASE 2.0f                   /* what both ears wait, for there to be samples on each side */

typedef struct {
    float wait[2], alpha[2], gain[2];   /* each ear's: samples it waits, how much treble it has, how loud it is */
    float back, air, notch, deep;       /* treble from behind; and from far off (0 to 1); the notch: Hz, and how deep */
} ear_set;

typedef struct {
    float rate;
    ear_set now, want;
    float line[EAR_LINE];
    int at;
    float low[2], dull, thin;           /* the filters' memories: each ear's shadow, what's behind, the air */
    float b0, b1, b2, a1, a2, z1, z2;   /* the notch */
    int count;
} ear;

static void ear_notch(ear* e) {
    float w = 6.2831853f * e->now.notch / e->rate, A = powf(10.0f, -e->now.deep / 40.0f);
    if (w > 2.9f) w = 2.9f;
    float al = sinf(w) / 5.0f, c = cosf(w), k = 1.0f / (1.0f + al / A);
    e->b0 = (1.0f + al * A) * k;
    e->b1 = e->a1 = -2.0f * c * k;
    e->b2 = (1.0f - al * A) * k;
    e->a2 = (1.0f - al / A) * k;
}

/* x, y, z: metres to the right, up, and behind (so -z is ahead). two: heard with both ears; or else only panned, for
   loudspeakers. */
static ear_set ear_place(float rate, float x, float y, float z, float gain, int two) {
    ear_set s;
    float away = sqrtf(x * x + y * y + z * z);     /* (not "far" or "near": Windows' headers have those) */
    float r = away > 1e-4f ? x / away : 0.0f, u = away > 1e-4f ? y / away : 0.0f, b = away > 1e-4f ? z / away : 0.0f;
    float close = away < 0.15f ? away / 0.15f : 1.0f;                  /* (inside the head it's from nowhere) */
    r *= close;
    s.back = s.air = 1.0f;
    s.notch = 8000.0f;
    s.deep = 0.0f;
    if (!two) {
        float pan = 0.8f * r;
        s.wait[0] = s.wait[1] = EAR_BASE;
        s.alpha[0] = s.alpha[1] = 1.0f;
        s.gain[0] = gain * (pan > 0.0f ? 1.0f - pan : 1.0f);
        s.gain[1] = gain * (pan < 0.0f ? 1.0f + pan : 1.0f);
        return s;
    }
    float later = 0.0875f / 343.0f * (asinf(r) + r) * rate;         /* (Woodworth's formula, for a round head) */
    s.wait[0] = EAR_BASE + (later > 0.0f ? later : 0.0f);
    s.wait[1] = EAR_BASE + (later < 0.0f ? -later : 0.0f);
    for (int i = 0; i < 2; i++) {
        float from = acosf(i ? r : -r);                             /* the angle from that ear's own way */
        s.alpha[i] = 1.05f + 0.95f * cosf(from * 1.2f);
        s.gain[i] = gain * (1.0f + 0.12f * (i ? r : -r));
    }
    s.back = (1.0f - 0.62f * (b > 0.0f ? b : 0.0f)) * (1.0f + 0.22f * u) * close + (1.0f - close);
    s.air = 1.0f / (1.0f + away / 60.0f);
    s.notch = 8200.0f * powf(2.0f, 0.65f * u);
    s.deep = 13.0f * close;
    return s;
}

static void ear_begin(ear* e, float rate) {
    memset(e, 0, sizeof(*e));
    e->rate = rate;
}

static void ear_there(ear* e) {
    e->now = e->want;
    ear_notch(e);
}

/* in: one channel, `step` apart; out: two, `wide` apart. */
static void ear_run(ear* e, const float* in, int step, float* out, int wide, int frames) {
    const float glide = 1.0f - expf(-1.0f / (0.010f * e->rate));
    const float shadow = 1.0f - expf(-6.2831853f * 1248.0f / e->rate);
    const float behind = 1.0f - expf(-6.2831853f * 3200.0f / e->rate);
    const float air = 1.0f - expf(-6.2831853f * 4000.0f / e->rate);
    const float* want = (const float*)&e->want;
    float* now = (float*)&e->now;
    for (int n = 0; n < frames; n++) {
        for (int k = 0; k < (int)(sizeof(ear_set) / sizeof(float)); k++) now[k] += (want[k] - now[k]) * glide;
        if ((e->count++ & 31) == 0) ear_notch(e);
        float x = in[n * step];
        e->dull += (x - e->dull) * behind;
        x = e->dull + (x - e->dull) * e->now.back;
        e->thin += (x - e->thin) * air;
        x = e->thin + (x - e->thin) * e->now.air;
        float y = e->b0 * x + e->z1;
        e->z1 = e->b1 * x - e->a1 * y + e->z2;
        e->z2 = e->b2 * x - e->a2 * y;
        e->at = (e->at + 1) & (EAR_LINE - 1);
        e->line[e->at] = y;
        for (int i = 0; i < 2; i++) {
            float w = e->now.wait[i];
            int whole = (int)w;
            float part = w - (float)whole;
            float a = e->line[(e->at - whole) & (EAR_LINE - 1)], b = e->line[(e->at - whole - 1) & (EAR_LINE - 1)];
            a += (b - a) * part;
            e->low[i] += (a - e->low[i]) * shadow;
            out[n * wide + i] = (e->low[i] + (a - e->low[i]) * e->now.alpha[i]) * e->now.gain[i];
        }
    }
    if (fabsf(e->low[0]) + fabsf(e->low[1]) + fabsf(e->z1) + fabsf(e->z2) + fabsf(e->dull) + fabsf(e->thin) < 1e-15f)
        e->low[0] = e->low[1] = e->z1 = e->z2 = e->dull = e->thin = 0.0f;       /* (silence costs nothing) */
}

typedef struct {
    ma_node_base base;                  /* first: miniaudio takes it for its own */
    ear e;
    int channels;
    volatile float told[5];             /* x, y, z, gain, two ears: the program writes, the audio thread reads */
} ear_node;

static void ear_node_run(ma_node* node, const float** in, ma_uint32* n_in, float** out, ma_uint32* n_out) {
    ear_node* v = (ear_node*)node;
    ma_uint32 n = *n_out;
    float mono[128];
    if (n_in != NULL && *n_in < n) n = *n_in;
    v->e.want = ear_place(v->e.rate, v->told[0], v->told[1], v->told[2], v->told[3], v->told[4] != 0.0f);
    for (ma_uint32 done = 0; done < n;) {
        int part = (int)(n - done > 128 ? 128 : n - done), c = v->channels;
        const float* a = in[0] + (size_t)done * c;
        float* b = out[0] + (size_t)done * c;
        for (int i = 0; i < part; i++) mono[i] = 0.5f * (a[i * c] + a[i * c + 1]);
        if (c > 2) memset(b, 0, sizeof(float) * (size_t)part * c);
        ear_run(&v->e, mono, 1, b, c, part);
        done += (ma_uint32)part;
    }
    *n_out = n;
    if (n_in != NULL) *n_in = n;
}

static ma_node_vtable g_ear_kind = { ear_node_run, NULL, 1, 1, 0 };

typedef struct {
    ma_sound sound;
    int kind;
    int streamed;          /* KIND_FILE loaded with MA_SOUND_FLAG_STREAM (can't be copied) */
    ma_audio_buffer buffer; /* KIND_BUFFER */
    ma_pcm_rb rb;          /* KIND_STREAM */
    ear_node* ears;        /* once it has a place */
    float volume, gain;    /* gain: its place's, where there's one loudspeaker */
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
    else {
        v->kind = kind;
        v->volume = v->gain = 1.0f;
    }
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
    if (v->ears != NULL) {
        ma_node_uninit(&v->ears->base, NULL);
        free(v->ears);
    }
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
        case SET_VOLUME:
            v->volume = value;
            ma_sound_set_volume(&v->sound, value * v->gain);
            break;
        case SET_PAN: ma_sound_set_pan(&v->sound, value); break;
        case SET_PITCH: ma_sound_set_pitch(&v->sound, value > 0.01f ? value : 0.01f); break;
        case SET_LOOPING: ma_sound_set_looping(&v->sound, value != 0.0f); break;
    }
}

/*
 * Where a voice is, from the listener's head: metres to the right, up, and behind (-z is ahead). gain goes with its
 * volume. ears = 1 for headphones; 0 only pans it. Call it as often as it or the head moves; before aa_start, it's
 * there from its first sample.
 */
AA_API int aa_place(void* voice, float x, float y, float z, float gain, int ears) {
    aa_voice* v = (aa_voice*)voice;
    if (v == NULL || !g_ready) return MA_INVALID_ARGS;
    ma_uint32 channels = ma_engine_get_channels(&g_engine);
    if (channels < 2) {                                             /* one loudspeaker: there's only how loud */
        v->gain = gain;
        ma_sound_set_volume(&v->sound, v->volume * v->gain);
        return MA_SUCCESS;
    }
    int fresh = v->ears == NULL;
    if (fresh) {
        ear_node* n = (ear_node*)calloc(1, sizeof(ear_node));
        if (n == NULL) return MA_OUT_OF_MEMORY;
        ma_node_config config = ma_node_config_init();
        config.vtable = &g_ear_kind;
        config.pInputChannels = config.pOutputChannels = &channels;
        ma_result r = ma_node_init(ma_engine_get_node_graph(&g_engine), &config, NULL, &n->base);
        if (r != MA_SUCCESS) {
            free(n);
            return r;
        }
        n->channels = (int)channels;
        ear_begin(&n->e, (float)ma_engine_get_sample_rate(&g_engine));
        v->ears = n;
    }
    float told[5] = { x, y, z, gain, ears ? 1.0f : 0.0f };
    for (int i = 0; i < 5; i++) v->ears->told[i] = told[i];
    if (fresh) {
        v->ears->e.want = ear_place(v->ears->e.rate, x, y, z, gain, ears);
        ear_there(&v->ears->e);
        ma_node_attach_output_bus(&v->ears->base, 0, ma_engine_get_endpoint(&g_engine), 0);
        ma_node_attach_output_bus(&v->sound, 0, &v->ears->base, 0);
    }
    return MA_SUCCESS;
}

/* The same, worked out here and now: one channel in, two out. path: places (x, y, z), evenly spread over it. */
AA_API void aa_heard(const float* in, float* out, int frames, int sample_rate, const float* path, int places,
                     int ears) {
    ear e;
    if (frames <= 0 || places <= 0 || sample_rate <= 0) return;
    ear_begin(&e, (float)sample_rate);
    for (int done = 0; done < frames; done += 64) {
        float t = places > 1 ? (float)done / (float)frames * (float)(places - 1) : 0.0f, p[3];
        int k = (int)t, n = frames - done < 64 ? frames - done : 64;
        for (int i = 0; i < 3; i++) {
            float a = path[k * 3 + i], b = path[(k + 1 < places ? k + 1 : k) * 3 + i];
            p[i] = a + (b - a) * (t - (float)k);
        }
        e.want = ear_place(e.rate, p[0], p[1], p[2], 1.0f, ears);
        if (done == 0) ear_there(&e);
        ear_run(&e, in + done, 1, out + done * 2, 2, n);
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

/*
 * Listening: a microphone, or what a program on this computer plays (Windows 10 from 2004 on, or 11), as one channel
 * of float samples in a ring that Python empties. When nobody does, the newest are lost.
 */
enum { HEAR_MICROPHONE = 0, HEAR_PROGRAM = 1 };

typedef struct {
    ma_device device;
    ma_pcm_rb rb;
} aa_ear;

static void ear_filled(ma_device* device, void* out, const void* in, ma_uint32 frames) {
    aa_ear* e = (aa_ear*)device->pUserData;
    const float* p = (const float*)in;
    (void)out;
    while (p != NULL && frames > 0) {
        ma_uint32 n = frames;
        void* to;
        if (ma_pcm_rb_acquire_write(&e->rb, &n, &to) != MA_SUCCESS || n == 0) return;
        MA_COPY_MEMORY(to, p, n * sizeof(float));
        if (ma_pcm_rb_commit_write(&e->rb, n) != MA_SUCCESS) return;
        p += n;
        frames -= n;
    }
}

/* what: HEAR_...; pid: whose sounds, and those of what it has started; null_backend: silence, for tests. */
AA_API void* aa_hear_new(int what, unsigned int pid, int sample_rate, int null_backend, int* result) {
    if (sample_rate < 8000 || sample_rate > 48000 || (what == HEAR_PROGRAM && pid == 0)) {
        *result = MA_INVALID_ARGS;
        return NULL;
    }
#ifndef _WIN32
    if (what == HEAR_PROGRAM && !null_backend) {
        *result = MA_DEVICE_TYPE_NOT_SUPPORTED;
        return NULL;
    }
#endif
    aa_ear* e = (aa_ear*)calloc(1, sizeof(aa_ear));
    if (e == NULL) {
        *result = MA_OUT_OF_MEMORY;
        return NULL;
    }
    *result = ma_pcm_rb_init(ma_format_f32, 1, (ma_uint32)sample_rate / 2, NULL, NULL, &e->rb);
    if (*result != MA_SUCCESS) {
        free(e);
        return NULL;
    }
    ma_device_config config = ma_device_config_init(
        what == HEAR_PROGRAM && !null_backend ? ma_device_type_loopback : ma_device_type_capture);
    config.capture.format = ma_format_f32;
    config.capture.channels = 1;
    config.sampleRate = (ma_uint32)sample_rate;
    config.periodSizeInMilliseconds = 20;
    config.dataCallback = ear_filled;
    config.pUserData = e;
    if (what == HEAR_PROGRAM) config.wasapi.loopbackProcessID = pid;
    ma_backend nothing[] = { ma_backend_null };
    *result = null_backend ? ma_device_init_ex(nothing, 1, NULL, &config, &e->device)
                           : ma_device_init(NULL, &config, &e->device);
    if (*result == MA_SUCCESS) {
        *result = ma_device_start(&e->device);
        if (*result == MA_SUCCESS) return e;
        ma_device_uninit(&e->device);
    }
    ma_pcm_rb_uninit(&e->rb);
    free(e);
    return NULL;
}

/* Up to so many samples that have come in: how many. */
AA_API int aa_hear_read(void* ear_, float* out, int most) {
    aa_ear* e = (aa_ear*)ear_;
    int got = 0;
    while (e != NULL && got < most) {
        ma_uint32 n = (ma_uint32)(most - got);
        void* from;
        if (ma_pcm_rb_acquire_read(&e->rb, &n, &from) != MA_SUCCESS || n == 0) break;
        MA_COPY_MEMORY(out + got, from, n * sizeof(float));
        ma_pcm_rb_commit_read(&e->rb, n);
        got += (int)n;
    }
    return got;
}

AA_API void aa_hear_free(void* ear_) {
    aa_ear* e = (aa_ear*)ear_;
    if (e == NULL) return;
    ma_device_uninit(&e->device);
    ma_pcm_rb_uninit(&e->rb);
    free(e);
}
