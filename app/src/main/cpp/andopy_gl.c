/*
 * Andopy's OpenGL ES support: an EGL context for Python, and the surfaces it draws on.
 *
 * Python owns the frame loop. It calls agl_init() once (the context becomes current on its thread),
 * then for each frame agl_begin(view) -> draw with OpenGL ES 3.0 (through libGLESv3 directly) ->
 * agl_end(view), which presents the frame. Between frames no surface is current, only a tiny pbuffer,
 * so GL resources can still be created then.
 *
 * Android gives us each GL view's window through JNI (GlSurfaces.attach/detach, called by the UI
 * thread when the SurfaceView's surface comes and goes). The UI thread never touches EGL surfaces:
 * it only leaves the new window (or its absence) "pending", under a lock held for an instant, and
 * the Python thread takes it on between frames. A frame can take long (a program building its
 * meshes in its first frame), and the UI thread must not wait for it: Android would call the app
 * not responding, and a surface freed in the middle of a frame crashes the GL driver. Only when a
 * window goes away does the UI thread wait, briefly, for a frame in progress, as Android asks.
 *
 * For tests (and drawing without a screen), agl_offscreen() makes a view backed by a pbuffer.
 */

#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <errno.h>
#include <pthread.h>
#include <stdio.h>
#include <string.h>
#include <time.h>

#ifdef __ANDROID__
#include <android/native_window.h>
#include <android/native_window_jni.h>
#include <jni.h>
#endif

#define AGL_API __attribute__((visibility("default")))
#define MAX_VIEWS 32

typedef struct {
    int id;                 /* 0 = free slot */
    void* window;           /* ANativeWindow* on Android: the window the EGL surface is for */
    void* pending;          /* the window Android gave since (NULL: taken away), if has_pending */
    int has_pending;
    int offscreen_w, offscreen_h;  /* > 0 for a pbuffer view */
    EGLSurface surface;
    float density;
    int forgotten;          /* the widget is gone; free the slot once the window goes too */
    pthread_mutex_t lock;   /* held from agl_begin to agl_end */
    pthread_mutex_t state;  /* guards window, pending and has_pending; held only for an instant */
} View;

static View g_views[MAX_VIEWS];
static pthread_mutex_t g_table = PTHREAD_MUTEX_INITIALIZER;
static EGLDisplay g_display = EGL_NO_DISPLAY;
static EGLContext g_context = EGL_NO_CONTEXT;
static EGLConfig g_config;
static EGLSurface g_idle = EGL_NO_SURFACE;
static int g_window_capable = 0;
static char g_error[256];

static void set_error(const char* what) {
    snprintf(g_error, sizeof g_error, "%s failed (EGL error 0x%04X)", what, eglGetError());
}

AGL_API const char* agl_error(void) { return g_error; }

/* The slot for a view id, creating it if asked. */
static View* find_view(int id, int create) {
    View* free_slot = NULL;
    pthread_mutex_lock(&g_table);
    for (int i = 0; i < MAX_VIEWS; i++) {
        if (g_views[i].id == id) {
            pthread_mutex_unlock(&g_table);
            return &g_views[i];
        }
        if (g_views[i].id == 0 && free_slot == NULL) free_slot = &g_views[i];
    }
    if (create && free_slot != NULL) {
        memset(free_slot, 0, sizeof *free_slot);
        pthread_mutex_init(&free_slot->lock, NULL);
        pthread_mutex_init(&free_slot->state, NULL);
        free_slot->id = id;
        free_slot->surface = EGL_NO_SURFACE;
        free_slot->density = 1.0f;
    } else {
        free_slot = NULL;
    }
    pthread_mutex_unlock(&g_table);
    return free_slot;
}

static int choose_config(int window) {
    EGLint attribs[] = {
        EGL_RENDERABLE_TYPE, EGL_OPENGL_ES3_BIT,
        EGL_SURFACE_TYPE, window ? (EGL_WINDOW_BIT | EGL_PBUFFER_BIT) : EGL_PBUFFER_BIT,
        EGL_RED_SIZE, 8, EGL_GREEN_SIZE, 8, EGL_BLUE_SIZE, 8, EGL_ALPHA_SIZE, 8,
        EGL_DEPTH_SIZE, 24, EGL_STENCIL_SIZE, 8,
        EGL_NONE,
    };
    EGLint n = 0;
    return eglChooseConfig(g_display, attribs, &g_config, 1, &n) && n > 0;
}

/* Creates the context and makes it current on the calling thread. Returns 0 on success. */
AGL_API int agl_init(void) {
    if (g_context != EGL_NO_CONTEXT) {
        return eglMakeCurrent(g_display, g_idle, g_idle, g_context) ? 0 : (set_error("eglMakeCurrent"), -1);
    }
    g_display = eglGetDisplay(EGL_DEFAULT_DISPLAY);
    if (g_display == EGL_NO_DISPLAY || !eglInitialize(g_display, NULL, NULL)) {
        set_error("eglInitialize");
        return -1;
    }
    eglBindAPI(EGL_OPENGL_ES_API);
    g_window_capable = choose_config(1);
    if (!g_window_capable && !choose_config(0)) {
        set_error("eglChooseConfig (OpenGL ES 3)");
        return -1;
    }
    EGLint ctx_attribs[] = { EGL_CONTEXT_CLIENT_VERSION, 3, EGL_NONE };
    g_context = eglCreateContext(g_display, g_config, EGL_NO_CONTEXT, ctx_attribs);
    if (g_context == EGL_NO_CONTEXT) {
        set_error("eglCreateContext (OpenGL ES 3)");
        return -1;
    }
    EGLint pb[] = { EGL_WIDTH, 1, EGL_HEIGHT, 1, EGL_NONE };
    g_idle = eglCreatePbufferSurface(g_display, g_config, pb);
    if (g_idle == EGL_NO_SURFACE || !eglMakeCurrent(g_display, g_idle, g_idle, g_context)) {
        set_error("eglMakeCurrent");
        return -1;
    }
    return 0;
}

AGL_API int agl_ready(void) { return g_context != EGL_NO_CONTEXT; }

/* Releases a view's EGL surface. The view's lock must be held and the surface not current. */
static void drop_surface(View* v) {
    if (v->surface != EGL_NO_SURFACE && g_display != EGL_NO_DISPLAY) eglDestroySurface(g_display, v->surface);
    v->surface = EGL_NO_SURFACE;
}

static void release_window(void* window) {
#ifdef __ANDROID__
    if (window != NULL) ANativeWindow_release((ANativeWindow*)window);
#else
    (void)window;
#endif
}

/* Takes on the window Android last gave or took away. The view's lock must be held, its surface not current. */
static void apply_pending(View* v) {
    pthread_mutex_lock(&v->state);
    if (v->has_pending) {
        drop_surface(v);
        release_window(v->window);
        v->window = v->pending;
        v->pending = NULL;
        v->has_pending = 0;
    }
    pthread_mutex_unlock(&v->state);
}

static int window_pending(View* v) {
    pthread_mutex_lock(&v->state);
    int pending = v->has_pending;
    pthread_mutex_unlock(&v->state);
    return pending;
}

/* Frees a forgotten view's slot once it has no window left. */
static void free_if_done(View* v) {
    pthread_mutex_lock(&v->state);
    int done = v->forgotten && v->window == NULL && !(v->has_pending && v->pending != NULL);
    pthread_mutex_unlock(&v->state);
    if (done) {
        pthread_mutex_lock(&g_table);
        v->id = 0;
        pthread_mutex_unlock(&g_table);
    }
}

/* A view drawn into memory instead of on screen (tests, rendering to a picture). */
AGL_API int agl_offscreen(int id, int width, int height) {
    View* v = find_view(id, 1);
    if (v == NULL || width <= 0 || height <= 0) return -1;
    pthread_mutex_lock(&v->lock);
    drop_surface(v);
    v->offscreen_w = width;
    v->offscreen_h = height;
    pthread_mutex_unlock(&v->lock);
    return 0;
}

/* Starts a frame on a view: 1 = draw now (size in *w, *h, pixels), 0 = no surface yet, -1 = error. */
AGL_API int agl_begin(int id, int* w, int* h) {
    if (g_context == EGL_NO_CONTEXT) {
        snprintf(g_error, sizeof g_error, "agl_init() wasn't called");
        return -1;
    }
    View* v = find_view(id, 0);
    if (v == NULL) return 0;
    pthread_mutex_lock(&v->lock);
    apply_pending(v);
    if (v->surface == EGL_NO_SURFACE) {
        if (v->offscreen_w > 0) {
            EGLint pb[] = { EGL_WIDTH, v->offscreen_w, EGL_HEIGHT, v->offscreen_h, EGL_NONE };
            v->surface = eglCreatePbufferSurface(g_display, g_config, pb);
        } else if (v->window != NULL && g_window_capable) {
            v->surface = eglCreateWindowSurface(g_display, g_config, (EGLNativeWindowType)v->window, NULL);
        } else {
            pthread_mutex_unlock(&v->lock);
            return 0;
        }
        if (v->surface == EGL_NO_SURFACE) {
            set_error("eglCreateSurface");
            pthread_mutex_unlock(&v->lock);
            return -1;
        }
    }
    if (!eglMakeCurrent(g_display, v->surface, v->surface, g_context)) {
        set_error("eglMakeCurrent");
        drop_surface(v);
        pthread_mutex_unlock(&v->lock);
        return -1;
    }
    if (v->offscreen_w == 0) eglSwapInterval(g_display, 1);
    EGLint sw = 0, sh = 0;
    eglQuerySurface(g_display, v->surface, EGL_WIDTH, &sw);
    eglQuerySurface(g_display, v->surface, EGL_HEIGHT, &sh);
    if (w) *w = sw;
    if (h) *h = sh;
    return 1; /* the lock stays held until agl_end */
}

/* Ends the frame started by agl_begin (which returned 1): shows it, and releases the view. */
AGL_API int agl_end(int id) {
    View* v = find_view(id, 0);
    if (v == NULL) return -1;
    int ok = 1;
    if (v->offscreen_w == 0 && v->surface != EGL_NO_SURFACE) ok = eglSwapBuffers(g_display, v->surface);
    /* A window taken away during the frame can't show it; that's no error, the next frame waits for one. */
    if (!ok && window_pending(v)) ok = 1;
    if (!ok) set_error("eglSwapBuffers");
    eglMakeCurrent(g_display, g_idle, g_idle, g_context);
    apply_pending(v);
    pthread_mutex_unlock(&v->lock);
    return ok ? 0 : -1;
}

/* Screen density (pixels per Tk unit) of a view, as Android reported it. */
AGL_API float agl_density(int id) {
    View* v = find_view(id, 0);
    return v ? v->density : 1.0f;
}

/* Whether a view has something to draw on (an attached window or an offscreen size). */
AGL_API int agl_has_surface(int id) {
    View* v = find_view(id, 0);
    if (v == NULL) return 0;
    pthread_mutex_lock(&v->state);
    void* window = v->has_pending ? v->pending : v->window;
    pthread_mutex_unlock(&v->state);
    return window != NULL || v->offscreen_w > 0;
}

/* Forgets a view (its widget was destroyed). */
AGL_API void agl_forget(int id) {
    View* v = find_view(id, 0);
    if (v == NULL) return;
    pthread_mutex_lock(&v->lock);
    apply_pending(v);
    drop_surface(v);
    v->offscreen_w = v->offscreen_h = 0;
    pthread_mutex_lock(&v->state);
    v->forgotten = 1;
    pthread_mutex_unlock(&v->state);
    pthread_mutex_unlock(&v->lock);
    free_if_done(v);
}

AGL_API void agl_shutdown(void) {
    if (g_display == EGL_NO_DISPLAY) return;
    eglMakeCurrent(g_display, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT);
    for (int i = 0; i < MAX_VIEWS; i++) {
        if (g_views[i].id == 0) continue;
        pthread_mutex_lock(&g_views[i].lock);
        drop_surface(&g_views[i]);
        pthread_mutex_unlock(&g_views[i].lock);
    }
    if (g_idle != EGL_NO_SURFACE) eglDestroySurface(g_display, g_idle);
    if (g_context != EGL_NO_CONTEXT) eglDestroyContext(g_display, g_context);
    eglTerminate(g_display);
    g_idle = EGL_NO_SURFACE;
    g_context = EGL_NO_CONTEXT;
    g_display = EGL_NO_DISPLAY;
}

#ifdef __ANDROID__
/* Waits up to half a second for a frame in progress to end. */
static int lock_view(View* v) {
    struct timespec until;
    clock_gettime(CLOCK_REALTIME, &until);
    until.tv_nsec += 500L * 1000 * 1000;
    if (until.tv_nsec >= 1000000000L) {
        until.tv_sec += 1;
        until.tv_nsec -= 1000000000L;
    }
    return pthread_mutex_timedlock(&v->lock, &until) == 0;
}

/* A view's surface came or changed (UI thread). Never waits: the Python thread takes the window on. */
JNIEXPORT void JNICALL Java_io_github_balrogbob_andopy_gui_GlSurfaces_attach(
        JNIEnv* env, jclass cls, jint id, jobject surface, jfloat density) {
    (void)cls;
    View* v = find_view(id, 1);
    if (v == NULL) return;
    ANativeWindow* window = ANativeWindow_fromSurface(env, surface);
    pthread_mutex_lock(&v->state);
    v->density = density;
    void* current = v->has_pending ? v->pending : v->window;
    if ((void*)window == current) {
        /* Only its size changed (surfaceChanged): the EGL surface follows by itself. */
        pthread_mutex_unlock(&v->state);
        release_window(window);
        return;
    }
    if (v->has_pending) release_window(v->pending);
    v->pending = window;
    v->has_pending = 1;
    pthread_mutex_unlock(&v->state);
}

/*
 * A view's surface is going away (UI thread). Android wants it no longer drawn on once this returns,
 * so a frame in progress is waited for, but only briefly: past that the frame ends on a window we
 * still hold a reference to, and agl_end lets it go.
 */
JNIEXPORT void JNICALL Java_io_github_balrogbob_andopy_gui_GlSurfaces_detach(JNIEnv* env, jclass cls, jint id) {
    (void)env;
    (void)cls;
    View* v = find_view(id, 0);
    if (v == NULL) return;
    pthread_mutex_lock(&v->state);
    if (v->has_pending) release_window(v->pending);
    v->pending = NULL;
    v->has_pending = 1;
    pthread_mutex_unlock(&v->state);
    if (lock_view(v)) {
        apply_pending(v);
        pthread_mutex_unlock(&v->lock);
        free_if_done(v);
    }
}
#endif
