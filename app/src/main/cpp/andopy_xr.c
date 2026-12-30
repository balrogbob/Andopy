/*
 * Virtual reality for Andopy, over OpenXR: one interface for Meta Quest headsets on their own, and for a PC's (SteamVR,
 * Virtual Desktop's VDXR, Meta's own link, Monado). Python (andopy_gui/vr.py) loads this with ctypes.
 *
 * There's no loader to ship on a PC: Python finds the active runtime's library, as the OpenXR loader's documentation
 * says where to look, and axr_open() makes the same agreement with it the loader would. On Android the Khronos loader
 * (libopenxr_loader.so, from Maven) finds the headset's runtime.
 *
 * The GL context is whichever is current on the calling thread when axr_start() is called: Andopy's own (EGL on
 * Android, WGL, GLX or EGL on a PC). Every call has to come from that thread. A frame:
 *
 *     axr_frame(&f)          waits for the headset, begins a frame, and says where the head and hands are
 *     axr_take(eye)          the GL texture to draw that eye into (0: none)
 *     axr_give(eye)          done with it
 *     axr_show(near, far)    ends the frame
 *
 * A Quest can be given half the frames and make up the rest itself (application spacewarp, XR_FB_space_warp), if it's
 * told where things are going: axr_take(2 + eye) is a small picture for how far each bit of it has moved since the
 * last frame, on the way from corner to corner (-1 to 1), and axr_take(4 + eye) one for its depth, between near and
 * far.
 *
 * Places are in metres in the runtime's LOCAL space: x right, y up, z back, from where the head was when the player
 * last recentred. A pose is x, y, z and a quaternion x, y, z, w.
 */

#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define XR_NO_PROTOTYPES 1
#include "openxr/openxr.h"
#include "openxr/openxr_loader_negotiation.h"

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#define AXR_API __declspec(dllexport)
#define AXR_EXPORTED
#else
#include <dlfcn.h>
#include <time.h>
#define AXR_API __attribute__((visibility("default")))
#endif
#ifdef __ANDROID__
#include <jni.h>
#endif

/* What openxr_platform.h has, with plain pointers, so that no platform's headers are needed to build this. */
typedef struct { XrStructureType type; const void* next; void* dc; void* rc; } BindWgl;
typedef struct {
    XrStructureType type;
    const void* next;
    void* display;
    uint32_t visual;
    void* config;
    unsigned long drawable;
    void* context;
} BindGlx;
typedef struct { XrStructureType type; const void* next; void* display; void* config; void* context; } BindGles;
typedef struct {
    XrStructureType type;
    const void* next;
    void* get_proc;
    void* display;
    void* config;
    void* context;
} BindEgl;
typedef struct { XrStructureType type; void* next; uint32_t image; } GlImage;
typedef struct { XrStructureType type; void* next; XrVersion least, most; } GlNeeds;
typedef struct { XrStructureType type; const void* next; void* vm; void* activity; } AndroidInstance;
typedef struct { XrStructureType type; const void* next; void* vm; void* context; } AndroidLoader;
typedef XrResult(XRAPI_PTR* GetNeeds)(XrInstance, XrSystemId, GlNeeds*);

#define FUNCTIONS(X) \
    X(DestroyInstance) X(GetInstanceProperties) X(PollEvent) X(GetSystem) X(GetSystemProperties) \
    X(CreateSession) X(DestroySession) X(BeginSession) X(EndSession) X(RequestExitSession) X(WaitFrame) \
    X(BeginFrame) X(EndFrame) X(LocateViews) X(CreateReferenceSpace) X(CreateActionSpace) X(LocateSpace) \
    X(EnumerateViewConfigurationViews) X(EnumerateSwapchainFormats) X(CreateSwapchain) X(DestroySwapchain) \
    X(EnumerateSwapchainImages) X(AcquireSwapchainImage) X(WaitSwapchainImage) X(ReleaseSwapchainImage) \
    X(StringToPath) X(CreateActionSet) X(CreateAction) X(SuggestInteractionProfileBindings) \
    X(AttachSessionActionSets) X(SyncActions) X(GetActionStateFloat) X(GetActionStateBoolean) \
    X(GetActionStateVector2f) X(GetActionStatePose) X(ApplyHapticFeedback) X(GetCurrentInteractionProfile) \
    X(PathToString) X(ResultToString) X(EnumerateReferenceSpaces)

#define DECLARE(n) PFN_xr##n n;
static struct { FUNCTIONS(DECLARE) } xr;

enum { MAX_IMAGES = 8, EYES = 2, CHAINS = 6,  /* the eyes, their motion, and that one's depth */
       QUAD = 6, ALL = 7 };                       /* and what's on the one flat panel the headset shows itself */
enum { A_GRIP, A_AIM, A_TRIGGER, A_SQUEEZE, A_STICK, A_CLICK, A_FIRST, A_SECOND, A_MENU, A_BUZZ, ACTIONS };
/* buttons, as bits of AxrHand.buttons */
enum { B_FIRST = 1, B_SECOND = 2, B_CLICK = 4, B_MENU = 8 };

typedef struct {
    int32_t here;             /* whether it's being followed */
    int32_t buttons;
    float grip[7], aim[7];    /* the middle of the fist; the way it points (down -z) */
    float trigger, squeeze, stick[2];
} AxrHand;

typedef struct {
    int32_t state;            /* 0 waiting, 1 running, 2 in focus (the hands are the program's), -1 over */
    int32_t draw;             /* whether to draw the eyes this time */
    int32_t recentred;        /* how often the player has recentred */
    float floor;              /* the floor's height, or 0 if it isn't known */
    double time, period;      /* seconds */
    float head[7];
    float eye[EYES][7];
    float fov[EYES][4];       /* tangents: left, right, up, down */
    AxrHand hand[2];
} AxrFrame;

static PFN_xrGetInstanceProcAddr g_proc;
static XrInstance g_instance = XR_NULL_HANDLE;
static XrSystemId g_system;
static XrSession g_session = XR_NULL_HANDLE;
static XrSpace g_local, g_view, g_stage, g_grip[2], g_aim[2];
static XrActionSet g_set;
static XrAction g_actions[ACTIONS];
static XrPath g_hands[2];
static XrSwapchain g_chain[ALL];
static uint32_t g_images[ALL][MAX_IMAGES], g_count[ALL];
static int32_t g_wide[ALL], g_high[ALL];
static float g_part = 1;  /* how much of the eyes' pictures is drawn, each way (axr_part) */
static int g_taken[ALL], g_drawn[ALL];
static int64_t g_format;
static struct { int on, bad; XrPosef at; XrExtent2Df size; } g_quad;
static XrView g_views[EYES];
static XrTime g_time;
static int g_running, g_begun, g_focus, g_over, g_draw, g_recentred, g_srgb;
static int g_has_gl, g_has_gles, g_has_egl, g_has_rate, g_has_level, g_has_foveation, g_has_warp, g_has_dx;
static int g_has_mask, g_masks = 1;  /* what the lenses hide can be asked for; how often it has changed */
static char g_error[400], g_runtime[XR_MAX_RUNTIME_NAME_SIZE], g_headset[XR_MAX_SYSTEM_NAME_SIZE];
static AxrFrame g_last;

AXR_API const char* axr_error(void) { return g_error; }
AXR_API const char* axr_runtime(void) { return g_runtime; }
AXR_API const char* axr_headset(void) { return g_headset; }
AXR_API int axr_srgb(void) { return g_srgb; }
AXR_API int axr_frame_size(void) { return (int)sizeof(AxrFrame); }

static int fail(const char* what, XrResult r) {
    char name[XR_MAX_RESULT_STRING_SIZE] = "";
    if (g_instance != XR_NULL_HANDLE && xr.ResultToString) xr.ResultToString(g_instance, r, name);
    if (name[0]) snprintf(g_error, sizeof g_error, "%s: %s", what, name);
    else if (r) snprintf(g_error, sizeof g_error, "%s: OpenXR error %d", what, (int)r);
    else snprintf(g_error, sizeof g_error, "%s", what);
    return -1;
}

/* ------------------------------------------------------------------ libraries and the GL context */

static void* open_library(const char* path) {
#ifdef _WIN32
    wchar_t wide[1024];
    if (!MultiByteToWideChar(CP_UTF8, 0, path, -1, wide, 1024)) return NULL;
    void* lib = NULL;
    if (strchr(path, '\\') || strchr(path, '/')) lib = (void*)LoadLibraryExW(wide, NULL, LOAD_WITH_ALTERED_SEARCH_PATH);
    return lib ? lib : (void*)LoadLibraryW(wide);
#else
    return dlopen(path, RTLD_NOW | RTLD_LOCAL);
#endif
}

static void* symbol(void* lib, const char* name) {
#ifdef _WIN32
    return lib ? (void*)GetProcAddress((HMODULE)lib, name) : NULL;
#else
    return lib ? dlsym(lib, name) : NULL;
#endif
}

enum { NO_GL, WGL, GLX, EGL };
static struct { int kind; void *display, *config, *context, *draw, *read; uint32_t visual; } g_gl;
static void* g_glx_lib;
static void* g_egl_lib;

#ifdef _WIN32
typedef void*(WINAPI* WglGet)(void);
typedef int(WINAPI* WglMake)(void*, void*);
#endif
typedef void* (*Get0)(void);
typedef void* (*Get1)(int);

/* Takes note of the context that's current. Whether there is one. */
static int find_context(void) {
    memset(&g_gl, 0, sizeof g_gl);
#ifdef _WIN32
    void* lib = open_library("opengl32.dll");
    WglGet context = (WglGet)symbol(lib, "wglGetCurrentContext"), dc = (WglGet)symbol(lib, "wglGetCurrentDC");
    if (!context || !dc || !context()) return 0;
    g_gl.kind = WGL;
    g_gl.context = context();
    g_gl.draw = dc();
    return 1;
#else
    if (!g_egl_lib) g_egl_lib = open_library("libEGL.so");
    if (!g_egl_lib) g_egl_lib = open_library("libEGL.so.1");
    Get0 context = (Get0)symbol(g_egl_lib, "eglGetCurrentContext");
    if (context && context()) {
        Get0 display = (Get0)symbol(g_egl_lib, "eglGetCurrentDisplay");
        Get1 surface = (Get1)symbol(g_egl_lib, "eglGetCurrentSurface");
        int (*query)(void*, void*, int, int*) = (int (*)(void*, void*, int, int*))symbol(g_egl_lib, "eglQueryContext");
        int (*choose)(void*, const int*, void**, int, int*) =
            (int (*)(void*, const int*, void**, int, int*))symbol(g_egl_lib, "eglChooseConfig");
        g_gl.kind = EGL;
        g_gl.context = context();
        g_gl.display = display();
        g_gl.draw = surface(0x3059);  /* EGL_DRAW, EGL_READ */
        g_gl.read = surface(0x305A);
        int id = 0, n = 0;
        if (query && choose && query(g_gl.display, g_gl.context, 0x3028, &id)) {  /* EGL_CONFIG_ID */
            int want[] = { 0x3028, id, 0x3038 };
            choose(g_gl.display, want, &g_gl.config, 1, &n);
        }
        return 1;
    }
    const char* names[] = { "libGLX.so.0", "libGL.so.1", "libGL.so" };
    for (int i = 0; i < 3 && !g_glx_lib; i++) g_glx_lib = open_library(names[i]);
    context = (Get0)symbol(g_glx_lib, "glXGetCurrentContext");
    if (!context || !context()) return 0;
    Get0 display = (Get0)symbol(g_glx_lib, "glXGetCurrentDisplay");
    unsigned long (*drawable)(void) = (unsigned long (*)(void))symbol(g_glx_lib, "glXGetCurrentDrawable");
    g_gl.kind = GLX;
    g_gl.context = context();
    g_gl.display = display();
    g_gl.draw = (void*)drawable();
    int (*query)(void*, void*, int, int*) = (int (*)(void*, void*, int, int*))symbol(g_glx_lib, "glXQueryContext");
    void** (*choose)(void*, int, const int*, int*) =
        (void** (*)(void*, int, const int*, int*))symbol(g_glx_lib, "glXChooseFBConfig");
    void* (*visual)(void*, void*) = (void* (*)(void*, void*))symbol(g_glx_lib, "glXGetVisualFromFBConfig");
    int id = 0, screen = 0, n = 0;
    if (query && choose) {
        query(g_gl.display, g_gl.context, 0x8013, &id);  /* GLX_FBCONFIG_ID, GLX_SCREEN */
        query(g_gl.display, g_gl.context, 0x800C, &screen);
        int want[] = { 0x8013, id, 0 };
        void** got = choose(g_gl.display, screen, want, &n);
        if (got && n > 0) g_gl.config = got[0];
        struct { void* visual; unsigned long id; }* info = NULL;
        if (g_gl.config && visual) info = visual(g_gl.display, g_gl.config);
        if (info) g_gl.visual = (uint32_t)info->id;
    }
    return 1;
#endif
}

/* A function of OpenGL 1.1's (or ES's), by name. */
static void* gl_symbol(const char* name) {
#ifdef _WIN32
    return symbol(open_library("opengl32.dll"), name);
#elif defined(__ANDROID__)
    return symbol(open_library("libGLESv3.so"), name);
#else
    void* lib = open_library("libGL.so.1");
    return symbol(lib ? lib : g_egl_lib, name);
#endif
}

#ifdef _WIN32
#define GL_CALL WINAPI
#else
#define GL_CALL
#endif

static XrVersion g_least;  /* the OpenGL the runtime asks for */

/* Says why a session didn't start, with what the player would be asked next: whose runtime, and which OpenGL. */
static int fail_start(const char* what, XrResult r) {
    fail(what, r);
    const char* (GL_CALL* text)(unsigned) = (const char* (GL_CALL*)(unsigned))gl_symbol("glGetString");
    const char* version = text ? text(0x1F02) : NULL;   /* GL_VERSION, GL_RENDERER */
    const char* card = text ? text(0x1F01) : NULL;
    size_t n = strlen(g_error);
    snprintf(g_error + n, sizeof g_error - n, " (%.80s; it wants OpenGL %d.%d; this is %.80s on %.80s)",
             g_runtime[0] ? g_runtime : "unknown runtime", (int)XR_VERSION_MAJOR(g_least),
             (int)XR_VERSION_MINOR(g_least), version ? version : "?", card ? card : "?");
    return -1;
}

/* Forgets errors of the program's own, which a runtime might take for its. */
static void clear_errors(void) {
    unsigned (GL_CALL* error)(void) = (unsigned (GL_CALL*)(void))gl_symbol("glGetError");
    for (int i = 0; error && i < 16 && error(); i++) {}
}

static int g_by_dx;  /* whether the headset's given its pictures by Direct3D (axr_way) */
#ifdef _WIN32
#include "andopy_xr_dx.h"
#endif

/* Which way the next axr_open() goes: 0 by OpenGL, 1 by Direct3D 11 (Windows). Gives back the one that suits this
   graphics card best (its GL context has to be current). */
AXR_API int axr_way(int way) {
#ifdef _WIN32
    const char* (GL_CALL* text)(unsigned) = (const char* (GL_CALL*)(unsigned))gl_symbol("glGetString");
    const char* vendor = text ? text(0x1F00) : NULL;  /* GL_VENDOR: Intel's can't be handed a headset's pictures */
    if (g_instance == XR_NULL_HANDLE) g_by_dx = way;
    return vendor && strstr(vendor, "Intel") != NULL;
#else
    (void)way;
    return 0;
#endif
}

/* How the pictures get to the headset, in words. */
AXR_API const char* axr_by(void) {
#ifdef _WIN32
    if (g_by_dx) return g_dx.way == DX_MEMORY ? "Direct3D, through memory" : "Direct3D";
#endif
    return "OpenGL";
}

/* Some runtimes leave their own context current, or none. */
static void keep_context(void) {
#ifdef _WIN32
    static WglGet context;
    static WglMake make;
    if (!make) {
        void* lib = open_library("opengl32.dll");
        context = (WglGet)symbol(lib, "wglGetCurrentContext");
        make = (WglMake)symbol(lib, "wglMakeCurrent");
    }
    if (g_gl.kind == WGL && context() != g_gl.context) make(g_gl.draw, g_gl.context);
#else
    if (g_gl.kind == EGL) {
        static Get0 context;
        if (!context) context = (Get0)symbol(g_egl_lib, "eglGetCurrentContext");
        if (context() != g_gl.context) {
            unsigned (*make)(void*, void*, void*, void*) =
                (unsigned (*)(void*, void*, void*, void*))symbol(g_egl_lib, "eglMakeCurrent");
            make(g_gl.display, g_gl.draw, g_gl.read, g_gl.context);
        }
    } else if (g_gl.kind == GLX) {
        static Get0 context;
        if (!context) context = (Get0)symbol(g_glx_lib, "glXGetCurrentContext");
        if (context() != g_gl.context) {
            int (*make)(void*, unsigned long, void*) =
                (int (*)(void*, unsigned long, void*))symbol(g_glx_lib, "glXMakeCurrent");
            make(g_gl.display, (unsigned long)g_gl.draw, g_gl.context);
        }
    }
#endif
}

/* ------------------------------------------------------------------ the runtime */

static void* g_vm;
static void* g_activity;

#ifdef __ANDROID__
/* The activity whose window the headset shows (VrActivity; UI thread). NULL: it's gone. */
JNIEXPORT void JNICALL Java_io_github_balrogbob_andopy_gui_Headset_activity(JNIEnv* env, jclass cls, jobject activity) {
    (void)cls;
    JavaVM* vm = NULL;
    (*env)->GetJavaVM(env, &vm);
    void* old = g_activity;
    g_vm = vm;
    g_activity = activity ? (*env)->NewGlobalRef(env, activity) : NULL;
    if (old) (*env)->DeleteGlobalRef(env, (jobject)old);
}
#endif

/* Whether there's an activity to show (always, on a PC). */
AXR_API int axr_ready(void) {
#ifdef __ANDROID__
    return g_activity != NULL;
#else
    return 1;
#endif
}

AXR_API void axr_close(void);

/* Agrees with the runtime in the library at path (on Android: the loader). 0, or -1 (axr_error()). */
AXR_API int axr_open(const char* path, const char* negotiate, const char* program) {
    if (g_instance != XR_NULL_HANDLE) return 0;
    g_error[0] = 0;
    void* lib = open_library(path);
    if (!lib) {
#ifdef _WIN32
        snprintf(g_error, sizeof g_error, "couldn't load %.300s (error %lu)", path, GetLastError());
#else
        snprintf(g_error, sizeof g_error, "couldn't load %.380s", dlerror());
#endif
        return -1;
    }
    int android = 0;
#ifdef __ANDROID__
    android = 1;
    g_proc = (PFN_xrGetInstanceProcAddr)symbol(lib, "xrGetInstanceProcAddr");
    if (!g_proc) return fail("the OpenXR loader has no xrGetInstanceProcAddr", 0);
    PFN_xrInitializeLoaderKHR init = NULL;
    g_proc(XR_NULL_HANDLE, "xrInitializeLoaderKHR", (PFN_xrVoidFunction*)&init);
    if (init) {
        AndroidLoader about = { XR_TYPE_LOADER_INIT_INFO_ANDROID_KHR, NULL, g_vm, g_activity };
        XrResult r = init((const XrLoaderInitInfoBaseHeaderKHR*)&about);
        if (XR_FAILED(r)) return fail("xrInitializeLoaderKHR", r);
    }
#else
    PFN_xrNegotiateLoaderRuntimeInterface agree = (PFN_xrNegotiateLoaderRuntimeInterface)symbol(
        lib, negotiate && *negotiate ? negotiate : "xrNegotiateLoaderRuntimeInterface");
    if (!agree) return fail("it isn't an OpenXR runtime", 0);
    XrNegotiateLoaderInfo mine;
    XrNegotiateRuntimeRequest its;
    memset(&mine, 0, sizeof mine);
    memset(&its, 0, sizeof its);
    mine.structType = XR_LOADER_INTERFACE_STRUCT_LOADER_INFO;
    mine.structVersion = XR_LOADER_INFO_STRUCT_VERSION;
    mine.structSize = sizeof mine;
    mine.minInterfaceVersion = 1;
    mine.maxInterfaceVersion = XR_CURRENT_LOADER_RUNTIME_VERSION;
    mine.minApiVersion = XR_MAKE_VERSION(1, 0, 0);
    mine.maxApiVersion = XR_MAKE_VERSION(1, 0x3ff, 0xfff);
    its.structType = XR_LOADER_INTERFACE_STRUCT_RUNTIME_REQUEST;
    its.structVersion = XR_RUNTIME_INFO_STRUCT_VERSION;
    its.structSize = sizeof its;
    XrResult agreed = agree(&mine, &its);
    if (XR_FAILED(agreed) || !its.getInstanceProcAddr) return fail("the runtime won't work with this program", agreed);
    g_proc = its.getInstanceProcAddr;
#endif
    PFN_xrEnumerateInstanceExtensionProperties list = NULL;
    PFN_xrCreateInstance create = NULL;
    g_proc(XR_NULL_HANDLE, "xrEnumerateInstanceExtensionProperties", (PFN_xrVoidFunction*)&list);
    g_proc(XR_NULL_HANDLE, "xrCreateInstance", (PFN_xrVoidFunction*)&create);
    if (!list || !create) return fail("the runtime lacks xrCreateInstance", 0);
    static XrExtensionProperties have[256];
    uint32_t n = 0;
    for (int i = 0; i < 256; i++) {
        memset(&have[i], 0, sizeof have[i]);
        have[i].type = XR_TYPE_EXTENSION_PROPERTIES;
    }
    XrResult r = list(NULL, 256, &n, have);
    if (XR_FAILED(r)) return fail("the runtime won't say what it can do", r);
    struct { const char* name; int* got; } wants[] = {
        { android ? "XR_KHR_opengl_es_enable" : "XR_KHR_opengl_enable", android ? &g_has_gles : &g_has_gl },
        { "XR_KHR_D3D11_enable", &g_has_dx },
        { "XR_MNDX_egl_enable", &g_has_egl },
        { XR_FB_DISPLAY_REFRESH_RATE_EXTENSION_NAME, &g_has_rate },
        { XR_EXT_PERFORMANCE_SETTINGS_EXTENSION_NAME, &g_has_level },
        { XR_FB_FOVEATION_EXTENSION_NAME, &g_has_foveation },
        { XR_FB_FOVEATION_CONFIGURATION_EXTENSION_NAME, NULL },
        { XR_FB_SWAPCHAIN_UPDATE_STATE_EXTENSION_NAME, NULL },
        { XR_FB_SPACE_WARP_EXTENSION_NAME, &g_has_warp },
        { "XR_KHR_visibility_mask", &g_has_mask },
        { "XR_KHR_android_create_instance", NULL },
    };
    const char* names[16];
    uint32_t count = 0;
    int fine = 0;
    for (size_t k = 0; k < sizeof wants / sizeof *wants; k++) {
        if (wants[k].got) *wants[k].got = 0;
        if (wants[k].got == (g_by_dx ? &g_has_gl : &g_has_dx)) continue;
        for (uint32_t i = 0; i < n; i++) {
            if (strcmp(have[i].extensionName, wants[k].name)) continue;
            names[count++] = wants[k].name;
            if (wants[k].got) *wants[k].got = 1;
            else fine++;
            break;
        }
    }
    g_has_foveation = g_has_foveation && fine >= 2 && android;
    if (g_by_dx && !g_has_dx) return fail("the runtime can't show Direct3D 11 pictures", 0);
    if (!g_by_dx && !g_has_gl && !g_has_gles) return fail("the runtime can't show OpenGL pictures", 0);
    XrInstanceCreateInfo info;
    memset(&info, 0, sizeof info);
    info.type = XR_TYPE_INSTANCE_CREATE_INFO;
    AndroidInstance about = { XR_TYPE_INSTANCE_CREATE_INFO_ANDROID_KHR, NULL, g_vm, g_activity };
    if (android) info.next = &about;
    snprintf(info.applicationInfo.applicationName, XR_MAX_APPLICATION_NAME_SIZE, "%s",
             program && *program ? program : "Andopy");
    snprintf(info.applicationInfo.engineName, XR_MAX_ENGINE_NAME_SIZE, "Andopy");
    info.applicationInfo.applicationVersion = info.applicationInfo.engineVersion = 1;
    info.applicationInfo.apiVersion = XR_MAKE_VERSION(1, 0, 34);
    info.enabledExtensionCount = count;
    info.enabledExtensionNames = names;
    r = create(&info, &g_instance);
    if (XR_FAILED(r)) {
        g_instance = XR_NULL_HANDLE;
        if (r == XR_ERROR_RUNTIME_UNAVAILABLE || r == XR_ERROR_RUNTIME_FAILURE)
            return fail("the headset's program (SteamVR, Virtual Desktop, Meta's) isn't running", r);
        return fail("xrCreateInstance", r);
    }
    int missing = 0;
#define FIND(n) \
    if (XR_FAILED(g_proc(g_instance, "xr" #n, (PFN_xrVoidFunction*)&xr.n)) || !xr.n) missing++;
    FUNCTIONS(FIND)
    if (missing) {
        axr_close();
        return fail("the runtime lacks some of OpenXR 1.0", 0);
    }
    XrInstanceProperties props = { XR_TYPE_INSTANCE_PROPERTIES };
    if (XR_SUCCEEDED(xr.GetInstanceProperties(g_instance, &props)))
        snprintf(g_runtime, sizeof g_runtime, "%s", props.runtimeName);
    XrSystemGetInfo want = { XR_TYPE_SYSTEM_GET_INFO, NULL, XR_FORM_FACTOR_HEAD_MOUNTED_DISPLAY };
    r = xr.GetSystem(g_instance, &want, &g_system);
    if (XR_FAILED(r)) {
        fail(r == XR_ERROR_FORM_FACTOR_UNAVAILABLE ? "the headset isn't connected" : "no headset", r);
        char kept[sizeof g_error];
        memcpy(kept, g_error, sizeof kept);
        axr_close();
        memcpy(g_error, kept, sizeof kept);
        return -1;
    }
    XrSystemProperties sys = { XR_TYPE_SYSTEM_PROPERTIES };
    if (XR_SUCCEEDED(xr.GetSystemProperties(g_instance, g_system, &sys)))
        snprintf(g_headset, sizeof g_headset, "%s", sys.systemName);
    return 0;
}

/* ------------------------------------------------------------------ the hands */

static XrPath path_of(const char* text) {
    XrPath p = XR_NULL_PATH;
    xr.StringToPath(g_instance, text, &p);
    return p;
}

typedef struct { int action; const char* where; } Bound;
#define BOTH(a, w) { a, "/user/hand/left/" w }, { a, "/user/hand/right/" w }
#define POSES BOTH(A_GRIP, "input/grip/pose"), BOTH(A_AIM, "input/aim/pose"), BOTH(A_BUZZ, "output/haptic")

static void suggest(const char* profile, const Bound* b, int n) {
    XrActionSuggestedBinding all[32];
    for (int i = 0; i < n; i++) {
        all[i].action = g_actions[b[i].action];
        all[i].binding = path_of(b[i].where);
    }
    XrInteractionProfileSuggestedBinding s = { XR_TYPE_INTERACTION_PROFILE_SUGGESTED_BINDING, NULL, path_of(profile),
                                               (uint32_t)n, all };
    xr.SuggestInteractionProfileBindings(g_instance, &s);  /* (one the runtime doesn't know is no harm) */
}
#define SUGGEST(profile, list) suggest(profile, list, (int)(sizeof list / sizeof *list))

static int make_actions(void) {
    XrActionSetCreateInfo set = { XR_TYPE_ACTION_SET_CREATE_INFO };
    strcpy(set.actionSetName, "play");
    strcpy(set.localizedActionSetName, "Play");
    XrResult r = xr.CreateActionSet(g_instance, &set, &g_set);
    if (XR_FAILED(r)) return fail("xrCreateActionSet", r);
    g_hands[0] = path_of("/user/hand/left");
    g_hands[1] = path_of("/user/hand/right");
    static const struct { const char *name, *label; XrActionType type; } made[ACTIONS] = {
        { "grip", "Hand", XR_ACTION_TYPE_POSE_INPUT },
        { "aim", "Pointing", XR_ACTION_TYPE_POSE_INPUT },
        { "trigger", "Trigger", XR_ACTION_TYPE_FLOAT_INPUT },
        { "squeeze", "Grip", XR_ACTION_TYPE_FLOAT_INPUT },
        { "stick", "Stick", XR_ACTION_TYPE_VECTOR2F_INPUT },
        { "stick_press", "Stick pressed in", XR_ACTION_TYPE_BOOLEAN_INPUT },
        { "first", "Lower button", XR_ACTION_TYPE_BOOLEAN_INPUT },
        { "second", "Upper button", XR_ACTION_TYPE_BOOLEAN_INPUT },
        { "menu", "Menu", XR_ACTION_TYPE_BOOLEAN_INPUT },
        { "buzz", "Vibration", XR_ACTION_TYPE_VIBRATION_OUTPUT },
    };
    for (int i = 0; i < ACTIONS; i++) {
        XrActionCreateInfo a = { XR_TYPE_ACTION_CREATE_INFO };
        strcpy(a.actionName, made[i].name);
        strcpy(a.localizedActionName, made[i].label);
        a.actionType = made[i].type;
        a.countSubactionPaths = 2;
        a.subactionPaths = g_hands;
        r = xr.CreateAction(g_set, &a, &g_actions[i]);
        if (XR_FAILED(r)) return fail("xrCreateAction", r);
    }
    static const Bound touch[] = {
        POSES, BOTH(A_TRIGGER, "input/trigger/value"), BOTH(A_SQUEEZE, "input/squeeze/value"),
        BOTH(A_STICK, "input/thumbstick"), BOTH(A_CLICK, "input/thumbstick/click"),
        { A_FIRST, "/user/hand/left/input/x/click" }, { A_SECOND, "/user/hand/left/input/y/click" },
        { A_FIRST, "/user/hand/right/input/a/click" }, { A_SECOND, "/user/hand/right/input/b/click" },
        { A_MENU, "/user/hand/left/input/menu/click" },
    };
    static const Bound index[] = {
        POSES, BOTH(A_TRIGGER, "input/trigger/value"), BOTH(A_SQUEEZE, "input/squeeze/value"),
        BOTH(A_STICK, "input/thumbstick"), BOTH(A_CLICK, "input/thumbstick/click"),
        BOTH(A_FIRST, "input/a/click"), BOTH(A_SECOND, "input/b/click"),
        { A_MENU, "/user/hand/left/input/trackpad/force" },
    };
    static const Bound vive[] = {
        POSES, BOTH(A_TRIGGER, "input/trigger/value"), BOTH(A_SQUEEZE, "input/squeeze/click"),
        BOTH(A_STICK, "input/trackpad"), BOTH(A_FIRST, "input/trackpad/click"),
        { A_MENU, "/user/hand/left/input/menu/click" }, { A_SECOND, "/user/hand/right/input/menu/click" },
    };
    static const Bound motion[] = {
        POSES, BOTH(A_TRIGGER, "input/trigger/value"), BOTH(A_SQUEEZE, "input/squeeze/click"),
        BOTH(A_STICK, "input/thumbstick"), BOTH(A_CLICK, "input/thumbstick/click"),
        BOTH(A_FIRST, "input/trackpad/click"),
        { A_MENU, "/user/hand/left/input/menu/click" }, { A_SECOND, "/user/hand/right/input/menu/click" },
    };
    static const Bound simple[] = {
        POSES, BOTH(A_TRIGGER, "input/select/click"),
        { A_MENU, "/user/hand/left/input/menu/click" }, { A_FIRST, "/user/hand/right/input/menu/click" },
    };
    SUGGEST("/interaction_profiles/khr/simple_controller", simple);
    SUGGEST("/interaction_profiles/oculus/touch_controller", touch);
    SUGGEST("/interaction_profiles/valve/index_controller", index);
    SUGGEST("/interaction_profiles/htc/vive_controller", vive);
    SUGGEST("/interaction_profiles/microsoft/motion_controller", motion);
    XrSessionActionSetsAttachInfo attach = { XR_TYPE_SESSION_ACTION_SETS_ATTACH_INFO, NULL, 1, &g_set };
    r = xr.AttachSessionActionSets(g_session, &attach);
    if (XR_FAILED(r)) return fail("xrAttachSessionActionSets", r);
    for (int h = 0; h < 2; h++) {
        XrActionSpaceCreateInfo s = { XR_TYPE_ACTION_SPACE_CREATE_INFO };
        s.subactionPath = g_hands[h];
        s.poseInActionSpace.orientation.w = 1.0f;
        s.action = g_actions[A_GRIP];
        xr.CreateActionSpace(g_session, &s, &g_grip[h]);
        s.action = g_actions[A_AIM];
        xr.CreateActionSpace(g_session, &s, &g_aim[h]);
    }
    return 0;
}

/* ------------------------------------------------------------------ a session */

static int space(XrReferenceSpaceType kind, XrSpace* out) {
    XrReferenceSpaceCreateInfo s = { XR_TYPE_REFERENCE_SPACE_CREATE_INFO };
    s.referenceSpaceType = kind;
    s.poseInReferenceSpace.orientation.w = 1.0f;
    *out = XR_NULL_HANDLE;
    return XR_SUCCEEDED(xr.CreateReferenceSpace(g_session, &s, out));
}

/* Fixed foveation: a phone's kind of GPU draws the edges, which the lenses blur, coarser. */
static void foveate(int level) {
#ifdef __ANDROID__
    PFN_xrCreateFoveationProfileFB make = NULL;
    PFN_xrDestroyFoveationProfileFB end = NULL;
    PFN_xrUpdateSwapchainFB update = NULL;
    g_proc(g_instance, "xrCreateFoveationProfileFB", (PFN_xrVoidFunction*)&make);
    g_proc(g_instance, "xrDestroyFoveationProfileFB", (PFN_xrVoidFunction*)&end);
    g_proc(g_instance, "xrUpdateSwapchainFB", (PFN_xrVoidFunction*)&update);
    if (!make || !end || !update) return;
    XrFoveationLevelProfileCreateInfoFB how = { XR_TYPE_FOVEATION_LEVEL_PROFILE_CREATE_INFO_FB, NULL,
                                                (XrFoveationLevelFB)level, 0.0f, XR_FOVEATION_DYNAMIC_DISABLED_FB };
    XrFoveationProfileCreateInfoFB info = { XR_TYPE_FOVEATION_PROFILE_CREATE_INFO_FB, &how };
    XrFoveationProfileFB profile;
    if (XR_FAILED(make(g_session, &info, &profile))) return;
    for (int e = 0; e < EYES; e++) {
        XrSwapchainStateFoveationFB state = { XR_TYPE_SWAPCHAIN_STATE_FOVEATION_FB, NULL, 0, profile };
        update(g_chain[e], (const XrSwapchainStateBaseHeaderFB*)&state);
    }
    end(profile);
#else
    (void)level;
#endif
}

/* Makes a chain of pictures. */
static int chain(int e, int64_t format, XrSwapchainUsageFlags use, int foveation) {
    XrSwapchainCreateInfo c = { XR_TYPE_SWAPCHAIN_CREATE_INFO };
    XrSwapchainCreateInfoFoveationFB fine = { XR_TYPE_SWAPCHAIN_CREATE_INFO_FOVEATION_FB, NULL,
                                              XR_SWAPCHAIN_CREATE_FOVEATION_SCALED_BIN_BIT_FB };
    if (g_has_foveation && foveation > 0) c.next = &fine;
    c.usageFlags = use | XR_SWAPCHAIN_USAGE_SAMPLED_BIT | (g_by_dx ? XR_SWAPCHAIN_USAGE_TRANSFER_DST_BIT : 0);
    c.format = format;
    c.sampleCount = 1;
    c.width = (uint32_t)g_wide[e];
    c.height = (uint32_t)g_high[e];
    c.faceCount = c.arraySize = c.mipCount = 1;
    XrResult r = xr.CreateSwapchain(g_session, &c, &g_chain[e]);
    if (XR_FAILED(r) && c.next) {
        c.next = NULL;
        g_has_foveation = 0;
        r = xr.CreateSwapchain(g_session, &c, &g_chain[e]);
    }
    keep_context();
    if (XR_FAILED(r)) return fail_start("xrCreateSwapchain", r);
#ifdef _WIN32
    if (g_by_dx) {
        DxImage pictures[MAX_IMAGES];
        memset(pictures, 0, sizeof pictures);
        for (int i = 0; i < MAX_IMAGES; i++) pictures[i].type = XR_TYPE_SWAPCHAIN_IMAGE_D3D11_KHR;
        r = xr.EnumerateSwapchainImages(g_chain[e], 0, &g_count[e], NULL);
        if (XR_SUCCEEDED(r) && g_count[e] > MAX_IMAGES) r = XR_ERROR_SIZE_INSUFFICIENT;
        if (XR_SUCCEEDED(r))
            r = xr.EnumerateSwapchainImages(g_chain[e], g_count[e], &g_count[e],
                                            (XrSwapchainImageBaseHeader*)pictures);
        keep_context();
        if (XR_FAILED(r)) return fail_start("xrEnumerateSwapchainImages", r);
        for (uint32_t i = 0; i < g_count[e]; i++) g_dx.eye[DX_SLOT(e)].images[i] = pictures[i].texture;
        g_taken[e] = g_drawn[e] = 0;
        return 0;
    }
#endif
    GlImage images[MAX_IMAGES];
    memset(images, 0, sizeof images);
    for (int i = 0; i < MAX_IMAGES; i++)
        images[i].type = g_has_gles ? XR_TYPE_SWAPCHAIN_IMAGE_OPENGL_ES_KHR : XR_TYPE_SWAPCHAIN_IMAGE_OPENGL_KHR;
    clear_errors();
    r = xr.EnumerateSwapchainImages(g_chain[e], 0, &g_count[e], NULL);
    if (XR_SUCCEEDED(r) && g_count[e] > MAX_IMAGES) r = XR_ERROR_SIZE_INSUFFICIENT;
    if (XR_SUCCEEDED(r))
        r = xr.EnumerateSwapchainImages(g_chain[e], g_count[e], &g_count[e], (XrSwapchainImageBaseHeader*)images);
    keep_context();
    if (XR_FAILED(r)) return fail_start("xrEnumerateSwapchainImages", r);
    for (uint32_t i = 0; i < g_count[e]; i++) g_images[e][i] = images[i].image;
    g_taken[e] = g_drawn[e] = 0;
    return 0;
}

/* Begins a session with the GL context that's current. scale: of the size the headset would like its pictures to be.
   foveation: 0 to 3. warp: to give it half the frames. 0, or -1 (axr_error()). */
AXR_API int axr_start(float scale, int foveation, int warp) {
    if (g_instance == XR_NULL_HANDLE) return fail("axr_open() wasn't called", 0);
    if (g_session != XR_NULL_HANDLE) return 0;
    if (!find_context()) return fail("no GL context is current", 0);
#ifdef _WIN32
    BindDx dx = { XR_TYPE_GRAPHICS_BINDING_D3D11_KHR, NULL, NULL };
    if (g_by_dx) {
        GetDxNeeds dx_needs = NULL;
        g_proc(g_instance, "xrGetD3D11GraphicsRequirementsKHR", (PFN_xrVoidFunction*)&dx_needs);
        DxNeeds got = { XR_TYPE_GRAPHICS_REQUIREMENTS_D3D11_KHR };
        XrResult asked = dx_needs ? dx_needs(g_instance, g_system, &got) : XR_ERROR_FUNCTION_UNSUPPORTED;
        if (XR_FAILED(asked)) return fail_start("xrGetD3D11GraphicsRequirementsKHR", asked);
        if (!gl_functions()) return fail_start("this OpenGL is too old", 0);
        if (!dx_device(got.card, got.least)) return fail_start("no Direct3D 11 on the headset's graphics card", 0);
        dx.device = g_dx.device;
    }
#endif
    GetNeeds needs = NULL;
    if (!g_by_dx)
        g_proc(g_instance, g_has_gles ? "xrGetOpenGLESGraphicsRequirementsKHR" : "xrGetOpenGLGraphicsRequirementsKHR",
           (PFN_xrVoidFunction*)&needs);
    if (needs) {  /* (it has to be asked, whatever it says) */
        GlNeeds got = { g_has_gles ? XR_TYPE_GRAPHICS_REQUIREMENTS_OPENGL_ES_KHR
                                   : XR_TYPE_GRAPHICS_REQUIREMENTS_OPENGL_KHR };
        g_least = 0;
        if (XR_SUCCEEDED(needs(g_instance, g_system, &got))) g_least = got.least;
    }
    clear_errors();
    BindWgl wgl = { XR_TYPE_GRAPHICS_BINDING_OPENGL_WIN32_KHR, NULL, g_gl.draw, g_gl.context };
    BindGlx glx = { XR_TYPE_GRAPHICS_BINDING_OPENGL_XLIB_KHR, NULL, g_gl.display, g_gl.visual, g_gl.config,
                    (unsigned long)(uintptr_t)g_gl.draw, g_gl.context };
    BindGles gles = { XR_TYPE_GRAPHICS_BINDING_OPENGL_ES_ANDROID_KHR, NULL, g_gl.display, g_gl.config, g_gl.context };
    BindEgl egl = { XR_TYPE_GRAPHICS_BINDING_EGL_MNDX, NULL, symbol(g_egl_lib, "eglGetProcAddress"), g_gl.display,
                    g_gl.config, g_gl.context };
    XrSessionCreateInfo info = { XR_TYPE_SESSION_CREATE_INFO };
    info.systemId = g_system;
    info.next = g_gl.kind == WGL ? (void*)&wgl : g_gl.kind == GLX ? (void*)&glx : g_has_gles ? (void*)&gles
                                                                                             : (void*)&egl;
#ifdef _WIN32
    if (g_by_dx) info.next = &dx;
#endif
    if (g_gl.kind == EGL && !g_has_gles && !g_has_egl)
        return fail("the runtime can't use this window's kind of OpenGL (try an X11 session)", 0);
    XrResult r = xr.CreateSession(g_instance, &info, &g_session);
    keep_context();
    if (XR_FAILED(r)) {
        g_session = XR_NULL_HANDLE;
        return fail_start("xrCreateSession", r);
    }
    g_running = g_begun = g_focus = g_over = 0;
    if (!space(XR_REFERENCE_SPACE_TYPE_LOCAL, &g_local)) return fail("no LOCAL space", 0);
    space(XR_REFERENCE_SPACE_TYPE_VIEW, &g_view);
    XrReferenceSpaceType kinds[16];
    uint32_t n = 0;
    g_stage = XR_NULL_HANDLE;
    if (XR_SUCCEEDED(xr.EnumerateReferenceSpaces(g_session, 16, &n, kinds)))
        for (uint32_t i = 0; i < n; i++)
            if (kinds[i] == XR_REFERENCE_SPACE_TYPE_STAGE) space(XR_REFERENCE_SPACE_TYPE_STAGE, &g_stage);
    if (make_actions()) return -1;

    XrViewConfigurationView views[EYES] = { { XR_TYPE_VIEW_CONFIGURATION_VIEW }, { XR_TYPE_VIEW_CONFIGURATION_VIEW } };
    r = xr.EnumerateViewConfigurationViews(g_instance, g_system, XR_VIEW_CONFIGURATION_TYPE_PRIMARY_STEREO, EYES, &n,
                                           views);
    if (XR_FAILED(r) || n != EYES) return fail("the headset hasn't two eyes", r);
    int64_t formats[64], format = 0;
    r = xr.EnumerateSwapchainFormats(g_session, 64, &n, formats);
    keep_context();
    if (XR_FAILED(r)) return fail("xrEnumerateSwapchainFormats", r);
    /* GL_SRGB8_ALPHA8, GL_RGBA8, or the same as DXGI has them */
    const int64_t liked[] = { g_by_dx ? 29 : 0x8C43, g_by_dx ? 28 : 0x8058 };
    for (int k = 0; k < 2 && !format; k++)
        for (uint32_t i = 0; i < n; i++)
            if (formats[i] == liked[k]) format = liked[k];
    if (!format) return fail("the headset takes no picture of a kind this can draw", 0);
    g_srgb = format == liked[0];
    g_format = format;
    memset(&g_quad, 0, sizeof g_quad);
    for (int e = 0; e < EYES; e++) {
        g_wide[e] = (int32_t)(views[e].recommendedImageRectWidth * scale);
        g_high[e] = (int32_t)(views[e].recommendedImageRectHeight * scale);
        if (g_wide[e] > (int32_t)views[e].maxImageRectWidth) g_wide[e] = (int32_t)views[e].maxImageRectWidth;
        if (g_high[e] > (int32_t)views[e].maxImageRectHeight) g_high[e] = (int32_t)views[e].maxImageRectHeight;
        if (chain(e, format, XR_SWAPCHAIN_USAGE_COLOR_ATTACHMENT_BIT, foveation)) return -1;
        g_views[e].type = XR_TYPE_VIEW;
        g_views[e].next = NULL;
    }
#ifdef _WIN32
    if (g_by_dx && !dx_ready()) return fail_start("the pictures don't get from OpenGL to Direct3D", 0);
#endif
    if (g_has_foveation && foveation > 0) foveate(foveation);
    if (g_has_warp && warp && !g_by_dx) {
        XrSystemSpaceWarpPropertiesFB small = { XR_TYPE_SYSTEM_SPACE_WARP_PROPERTIES_FB };
        XrSystemProperties sys = { XR_TYPE_SYSTEM_PROPERTIES, &small };
        r = xr.GetSystemProperties(g_instance, g_system, &sys);
        int64_t moved = 0, deep = 0;
        for (uint32_t i = 0; i < n; i++) {
            if (formats[i] == 0x881A) moved = 0x881A;                              /* GL_RGBA16F */
            if (formats[i] == 0x81A6 || (!deep && formats[i] == 0x81A5)) deep = formats[i];  /* 24 bits, or 16 */
        }
        g_has_warp = XR_SUCCEEDED(r) && moved && deep && small.recommendedMotionVectorImageRectWidth > 0;
        for (int e = EYES; e < CHAINS && g_has_warp; e++) {
            g_wide[e] = (int32_t)small.recommendedMotionVectorImageRectWidth;
            g_high[e] = (int32_t)small.recommendedMotionVectorImageRectHeight;
            if (chain(e, e < 4 ? moved : deep, e < 4 ? XR_SWAPCHAIN_USAGE_COLOR_ATTACHMENT_BIT
                                                     : XR_SWAPCHAIN_USAGE_DEPTH_STENCIL_ATTACHMENT_BIT, 0))
                g_has_warp = 0;
        }
    } else {
        g_has_warp = 0;
    }
    return 0;
}

/* The size of a chain's pictures (0: there's none). */
AXR_API void axr_size(int which, int* wide, int* high) {
    int there = which >= 0 && which < ALL && g_chain[which] != XR_NULL_HANDLE &&
                (which < EYES || which == QUAD || g_has_warp);
    *wide = there ? g_wide[which] : 0;
    *high = there ? g_high[which] : 0;
}

/* Asks for a rate the headset can do (the nearest it has), and gives what it goes at, or 0 if it won't say. */
AXR_API float axr_rate(float want) {
    float now = 0;
    if (g_session == XR_NULL_HANDLE || !g_has_rate) return 0;
    PFN_xrGetDisplayRefreshRateFB get = NULL;
    PFN_xrRequestDisplayRefreshRateFB ask = NULL;
    PFN_xrEnumerateDisplayRefreshRatesFB list = NULL;
    g_proc(g_instance, "xrGetDisplayRefreshRateFB", (PFN_xrVoidFunction*)&get);
    g_proc(g_instance, "xrRequestDisplayRefreshRateFB", (PFN_xrVoidFunction*)&ask);
    g_proc(g_instance, "xrEnumerateDisplayRefreshRatesFB", (PFN_xrVoidFunction*)&list);
    if (want > 0 && ask && list) {
        float all[32], best = 0;
        uint32_t n = 0;
        if (XR_SUCCEEDED(list(g_session, 32, &n, all)))
            for (uint32_t i = 0; i < n; i++)
                if (best == 0 || fabsf(all[i] - want) < fabsf(best - want)) best = all[i];
        if (best > 0) ask(g_session, best);
    }
    if (get) get(g_session, &now);
    return now;
}

/* A hard game: asks for the processors' highest steady speed. */
static void work_hard(void) {
    PFN_xrPerfSettingsSetPerformanceLevelEXT set = NULL;
    if (g_has_level) g_proc(g_instance, "xrPerfSettingsSetPerformanceLevelEXT", (PFN_xrVoidFunction*)&set);
    if (!set) return;
    set(g_session, XR_PERF_SETTINGS_DOMAIN_CPU_EXT, XR_PERF_SETTINGS_LEVEL_SUSTAINED_HIGH_EXT);
    set(g_session, XR_PERF_SETTINGS_DOMAIN_GPU_EXT, XR_PERF_SETTINGS_LEVEL_SUSTAINED_HIGH_EXT);
}

/* What of an eye's picture its lens hides: triangles, three corners after another, each as (right, up) a metre ahead of
   the eye. How many numbers that is, 0 where there's nothing hidden; they're written if no more than most. */
AXR_API int axr_mask(int eye, float* out, int most) {
    PFN_xrGetVisibilityMaskKHR ask = NULL;
    if (!g_has_mask || !g_session || eye < 0 || eye >= EYES) return 0;
    g_proc(g_instance, "xrGetVisibilityMaskKHR", (PFN_xrVoidFunction*)&ask);
    if (!ask) return 0;
    XrVisibilityMaskKHR m;
    memset(&m, 0, sizeof m);
    m.type = XR_TYPE_VISIBILITY_MASK_KHR;
    const XrViewConfigurationType both = XR_VIEW_CONFIGURATION_TYPE_PRIMARY_STEREO;
    const XrVisibilityMaskTypeKHR hidden = XR_VISIBILITY_MASK_TYPE_HIDDEN_TRIANGLE_MESH_KHR;
    if (XR_FAILED(ask(g_session, both, (uint32_t)eye, hidden, &m))) return 0;
    if (!m.vertexCountOutput || !m.indexCountOutput || m.indexCountOutput > 100000) return 0;
    int n = (int)m.indexCountOutput * 2;
    if (!out || n > most) return n;
    m.vertexCapacityInput = m.vertexCountOutput;
    m.indexCapacityInput = m.indexCountOutput;
    m.vertices = malloc(m.vertexCapacityInput * sizeof *m.vertices);
    m.indices = malloc(m.indexCapacityInput * sizeof *m.indices);
    if (!m.vertices || !m.indices || XR_FAILED(ask(g_session, both, (uint32_t)eye, hidden, &m))) n = 0;
    for (int i = 0; i < n / 2; i++) {
        uint32_t k = m.indices[i];
        if (k >= m.vertexCountOutput) { n = 0; break; }
        out[2 * i] = m.vertices[k].x;
        out[2 * i + 1] = m.vertices[k].y;
    }
    free(m.vertices);
    free(m.indices);
    return n;
}

/* Another number once what's hidden is another. */
AXR_API int axr_masks(void) { return g_masks; }

static void events(void) {
    for (;;) {
        XrEventDataBuffer e = { XR_TYPE_EVENT_DATA_BUFFER };
        if (xr.PollEvent(g_instance, &e) != XR_SUCCESS) return;
        if (e.type == XR_TYPE_EVENT_DATA_INSTANCE_LOSS_PENDING) g_over = 1;
        if (e.type == XR_TYPE_EVENT_DATA_REFERENCE_SPACE_CHANGE_PENDING) g_recentred++;
        if (e.type == XR_TYPE_EVENT_DATA_VISIBILITY_MASK_CHANGED_KHR) g_masks++;
        if (e.type != XR_TYPE_EVENT_DATA_SESSION_STATE_CHANGED) continue;
        XrSessionState s = ((const XrEventDataSessionStateChanged*)&e)->state;
        g_focus = s == XR_SESSION_STATE_FOCUSED;
        if (s == XR_SESSION_STATE_READY) {
            XrSessionBeginInfo b = { XR_TYPE_SESSION_BEGIN_INFO, NULL, XR_VIEW_CONFIGURATION_TYPE_PRIMARY_STEREO };
            if (XR_SUCCEEDED(xr.BeginSession(g_session, &b))) {
                g_running = 1;
                work_hard();
            }
        } else if (s == XR_SESSION_STATE_STOPPING) {
            g_running = 0;
            xr.EndSession(g_session);
        } else if (s == XR_SESSION_STATE_EXITING || s == XR_SESSION_STATE_LOSS_PENDING) {
            g_running = 0;
            g_over = 1;
        }
        keep_context();
    }
}

static void put(float* out, const XrPosef* p) {
    out[0] = p->position.x;
    out[1] = p->position.y;
    out[2] = p->position.z;
    out[3] = p->orientation.x;
    out[4] = p->orientation.y;
    out[5] = p->orientation.z;
    out[6] = p->orientation.w;
}

static int whereabouts(XrSpace s, float* out) {
    XrSpaceLocation at = { XR_TYPE_SPACE_LOCATION };
    if (s == XR_NULL_HANDLE || XR_FAILED(xr.LocateSpace(s, g_local, g_time, &at))) return 0;
    if (!(at.locationFlags & XR_SPACE_LOCATION_ORIENTATION_VALID_BIT)) return 0;
    if (!(at.locationFlags & XR_SPACE_LOCATION_POSITION_VALID_BIT)) return 0;
    put(out, &at.pose);
    return 1;
}

static float pulled(int action, int hand) {
    XrActionStateGetInfo q = { XR_TYPE_ACTION_STATE_GET_INFO, NULL, g_actions[action], g_hands[hand] };
    XrActionStateFloat s = { XR_TYPE_ACTION_STATE_FLOAT };
    return XR_SUCCEEDED(xr.GetActionStateFloat(g_session, &q, &s)) && s.isActive ? s.currentState : 0.0f;
}

static int pressed(int action, int hand) {
    XrActionStateGetInfo q = { XR_TYPE_ACTION_STATE_GET_INFO, NULL, g_actions[action], g_hands[hand] };
    XrActionStateBoolean s = { XR_TYPE_ACTION_STATE_BOOLEAN };
    return XR_SUCCEEDED(xr.GetActionStateBoolean(g_session, &q, &s)) && s.isActive && s.currentState;
}

static void hands(void) {
    XrActiveActionSet active = { g_set, XR_NULL_PATH };
    XrActionsSyncInfo sync = { XR_TYPE_ACTIONS_SYNC_INFO, NULL, 1, &active };
    int mine = xr.SyncActions(g_session, &sync) == XR_SUCCESS;
    for (int h = 0; h < 2; h++) {
        AxrHand* out = &g_last.hand[h];
        out->trigger = out->squeeze = out->stick[0] = out->stick[1] = 0;
        out->buttons = 0;
        out->here = mine && whereabouts(g_grip[h], out->grip);
        if (out->here && !whereabouts(g_aim[h], out->aim)) memcpy(out->aim, out->grip, sizeof out->aim);
        if (!mine) continue;
        out->trigger = pulled(A_TRIGGER, h);
        out->squeeze = pulled(A_SQUEEZE, h);
        XrActionStateGetInfo q = { XR_TYPE_ACTION_STATE_GET_INFO, NULL, g_actions[A_STICK], g_hands[h] };
        XrActionStateVector2f s = { XR_TYPE_ACTION_STATE_VECTOR2F };
        if (XR_SUCCEEDED(xr.GetActionStateVector2f(g_session, &q, &s)) && s.isActive) {
            out->stick[0] = s.currentState.x;
            out->stick[1] = s.currentState.y;
        }
        out->buttons = (pressed(A_FIRST, h) ? B_FIRST : 0) | (pressed(A_SECOND, h) ? B_SECOND : 0) |
                       (pressed(A_CLICK, h) ? B_CLICK : 0) | (pressed(A_MENU, h) ? B_MENU : 0);
    }
}

static void nap(void) {
#ifdef _WIN32
    Sleep(10);
#else
    struct timespec t = { 0, 10000000 };
    nanosleep(&t, NULL);
#endif
}

/* Waits till it's time for a frame, and begins it. out->state says how things are; axr_show() ends it whenever that's
   above 0. */
AXR_API int axr_frame(AxrFrame* out) {
    if (g_session == XR_NULL_HANDLE) return fail("axr_start() wasn't called", 0);
    events();
    g_last.draw = 0;
    g_last.recentred = g_recentred;
    g_last.state = g_over ? -1 : 0;
    if (g_running && !g_over) {
        XrFrameState s = { XR_TYPE_FRAME_STATE };
        XrResult r = xr.WaitFrame(g_session, NULL, &s);
        if (XR_FAILED(r)) return fail("xrWaitFrame", r);
        r = xr.BeginFrame(g_session, NULL);
        keep_context();
        if (XR_FAILED(r)) return fail("xrBeginFrame", r);
        g_begun = 1;
        g_time = s.predictedDisplayTime;
        g_last.time = (double)s.predictedDisplayTime * 1e-9;
        g_last.period = (double)s.predictedDisplayPeriod * 1e-9;
        g_last.state = g_focus ? 2 : 1;
        XrViewLocateInfo at = { XR_TYPE_VIEW_LOCATE_INFO, NULL, XR_VIEW_CONFIGURATION_TYPE_PRIMARY_STEREO, g_time,
                                g_local };
        XrViewState how = { XR_TYPE_VIEW_STATE };
        uint32_t n = 0;
        r = xr.LocateViews(g_session, &at, &how, EYES, &n, g_views);
        g_draw = XR_SUCCEEDED(r) && s.shouldRender && (how.viewStateFlags & XR_VIEW_STATE_ORIENTATION_VALID_BIT) != 0;
        if (g_draw)
            for (int e = 0; e < EYES; e++) {
                put(g_last.eye[e], &g_views[e].pose);
                g_last.fov[e][0] = tanf(g_views[e].fov.angleLeft);
                g_last.fov[e][1] = tanf(g_views[e].fov.angleRight);
                g_last.fov[e][2] = tanf(g_views[e].fov.angleUp);
                g_last.fov[e][3] = tanf(g_views[e].fov.angleDown);
            }
        g_last.draw = g_draw;
        if (g_draw && !whereabouts(g_view, g_last.head)) {
            memcpy(g_last.head, g_last.eye[0], sizeof g_last.head);
            for (int i = 0; i < 3; i++) g_last.head[i] = (g_last.eye[0][i] + g_last.eye[1][i]) / 2;
        }
        float stage[7];
        if (whereabouts(g_stage, stage)) g_last.floor = stage[1];
        hands();
    } else if (!g_over) {
        nap();
    }
    memcpy(out, &g_last, sizeof *out);
    return 0;
}

/* How much of the eyes' pictures is drawn from here on, each way, from their lower left corner: fewer pixels for a
   GPU that can't keep up. The headset stretches them to fill the eyes as ever. */
AXR_API void axr_part(float part) { g_part = part < 0.1f ? 0.1f : part > 1 ? 1 : part; }

/* vr.py works them out the same way. */
static int32_t part_of(int32_t whole) { return (int32_t)((float)whole * g_part + 0.5f); }

/* The texture to draw an eye into, till axr_give(). 0: there's none. */
AXR_API unsigned axr_take(int eye) {
    if (!g_begun || !g_draw || eye < 0 || eye >= ALL || g_chain[eye] == XR_NULL_HANDLE ||
        g_taken[eye])
        return 0;
    uint32_t i = 0;
    XrResult r = xr.AcquireSwapchainImage(g_chain[eye], NULL, &i);
    if (XR_FAILED(r)) return fail("xrAcquireSwapchainImage", r), 0;
    XrSwapchainImageWaitInfo w = { XR_TYPE_SWAPCHAIN_IMAGE_WAIT_INFO, NULL, 1000000000 };
    r = xr.WaitSwapchainImage(g_chain[eye], &w);
    keep_context();
    if (XR_FAILED(r)) return fail("xrWaitSwapchainImage", r), 0;
    g_taken[eye] = 1;
#ifdef _WIN32
    if (g_by_dx) {
        g_dx.eye[DX_SLOT(eye)].image = i;
        return g_dx.eye[DX_SLOT(eye)].drawn;
    }
#endif
    return g_images[eye][i];
}

AXR_API void axr_give(int eye) {
    if (eye < 0 || eye >= ALL || !g_taken[eye]) return;
#ifdef _WIN32
    if (g_by_dx && eye == QUAD) dx_give(EYES, g_wide[QUAD], g_high[QUAD]);
    else if (g_by_dx) dx_give(eye, part_of(g_wide[eye]), part_of(g_high[eye]));
#endif
    xr.ReleaseSwapchainImage(g_chain[eye], NULL);
    keep_context();
    g_taken[eye] = 0;
    g_drawn[eye] = 1;
}

/* Gets a flat panel ready that the headset shows itself, wide by high pixels: what's drawn into chain 6 (axr_take(6),
   its colours as strong as its alpha). 0, or -1 if it can't be, or if the headset wouldn't have it (axr_error()). */
AXR_API int axr_panel_start(int wide, int high) {
    if (g_session == XR_NULL_HANDLE) return fail("axr_start() wasn't called", 0);
    if (g_quad.bad) return fail("the headset won't show a panel", 0);
    if (g_chain[QUAD] != XR_NULL_HANDLE && g_wide[QUAD] == wide && g_high[QUAD] == high) return 0;
    if (g_taken[QUAD]) axr_give(QUAD);
    if (g_chain[QUAD] != XR_NULL_HANDLE) xr.DestroySwapchain(g_chain[QUAD]);
    g_chain[QUAD] = XR_NULL_HANDLE;
    g_wide[QUAD] = wide;
    g_high[QUAD] = high;
    int r = chain(QUAD, g_format, XR_SWAPCHAIN_USAGE_COLOR_ATTACHMENT_BIT, 0);
#ifdef _WIN32
    if (!r && g_by_dx && !dx_panel(wide, high)) r = fail("the panel doesn't get from OpenGL to Direct3D", 0);
#endif
    if (r) {
        if (g_chain[QUAD] != XR_NULL_HANDLE) xr.DestroySwapchain(g_chain[QUAD]);
        g_chain[QUAD] = XR_NULL_HANDLE;
    }
    keep_context();
    return r;
}

/* Where that panel is in this frame (as AxrHand's grip), and its size in metres: behind the eyes' pictures, seen through
   them wherever their alpha's below 1. It's shown if it has been drawn too. */
AXR_API void axr_panel(const float* at, float wide, float high) {
    memcpy(&g_quad.at.position, at, 3 * sizeof(float));
    memcpy(&g_quad.at.orientation, at + 3, 4 * sizeof(float));
    g_quad.size.width = wide;
    g_quad.size.height = high;
    g_quad.on = 1;
}

/* Ends the frame, and shows the eyes if both were drawn. */
AXR_API int axr_show(float near_to, float far_to) {
    if (!g_begun) return 0;
    g_begun = 0;
    XrCompositionLayerProjectionView eyes[EYES];
    memset(eyes, 0, sizeof eyes);
    XrCompositionLayerSpaceWarpInfoFB moved[EYES];
    memset(moved, 0, sizeof moved);
    int got = 0;
    for (int e = 0; e < ALL; e++) {
        if (g_taken[e]) axr_give(e);
        got |= g_drawn[e] << e;
        g_drawn[e] = 0;
    }
    int whole = (got & 3) == 3, panel = whole && (got >> QUAD & 1) && g_quad.on;
    g_quad.on = 0;
    got &= 63;
    for (int e = 0; e < EYES; e++) {
        eyes[e].type = XR_TYPE_COMPOSITION_LAYER_PROJECTION_VIEW;
        eyes[e].pose = g_views[e].pose;
        eyes[e].fov = g_views[e].fov;
        eyes[e].subImage.swapchain = g_chain[e];
        eyes[e].subImage.imageRect.extent.width = part_of(g_wide[e]);
        eyes[e].subImage.imageRect.extent.height = part_of(g_high[e]);
        if (got != 63) continue;
        XrCompositionLayerSpaceWarpInfoFB* m = &moved[e];
        m->type = XR_TYPE_COMPOSITION_LAYER_SPACE_WARP_INFO_FB;
        m->motionVectorSubImage.swapchain = g_chain[2 + e];
        m->depthSubImage.swapchain = g_chain[4 + e];
        m->motionVectorSubImage.imageRect.extent.width = m->depthSubImage.imageRect.extent.width = g_wide[2 + e];
        m->motionVectorSubImage.imageRect.extent.height = m->depthSubImage.imageRect.extent.height = g_high[2 + e];
        m->appSpaceDeltaPose.orientation.w = 1.0f;
        m->maxDepth = 1.0f;
        m->nearZ = near_to;
        m->farZ = far_to;
        eyes[e].next = m;
    }
    XrCompositionLayerProjection layer = { XR_TYPE_COMPOSITION_LAYER_PROJECTION, NULL, 0, g_local, EYES, eyes };
    XrCompositionLayerQuad quad = { XR_TYPE_COMPOSITION_LAYER_QUAD };
    const XrCompositionLayerBaseHeader* layers[] = { (const XrCompositionLayerBaseHeader*)&layer, NULL };
    if (panel) {
        quad.space = g_local;
        quad.eyeVisibility = XR_EYE_VISIBILITY_BOTH;
        quad.subImage.swapchain = g_chain[QUAD];
        quad.subImage.imageRect.extent.width = g_wide[QUAD];
        quad.subImage.imageRect.extent.height = g_high[QUAD];
        quad.pose = g_quad.at;
        quad.size = g_quad.size;
        layer.layerFlags = XR_COMPOSITION_LAYER_BLEND_TEXTURE_SOURCE_ALPHA_BIT;
        layers[0] = (const XrCompositionLayerBaseHeader*)&quad;
        layers[1] = (const XrCompositionLayerBaseHeader*)&layer;
    }
    XrFrameEndInfo end = { XR_TYPE_FRAME_END_INFO, NULL, g_time, XR_ENVIRONMENT_BLEND_MODE_OPAQUE, whole ? 1u + (uint32_t)panel : 0u, layers };
    XrResult r = xr.EndFrame(g_session, &end);
    keep_context();
    if (XR_FAILED(r) && panel) {  /* (it's done without from here on: axr_panel_start() says so) */
        g_quad.bad = 1;
        return 0;
    }
    return XR_FAILED(r) ? fail("xrEndFrame", r) : 0;
}

/* Shakes a hand's controller: how hard (0 to 1), for how many seconds, at how many a second (0: as it likes). */
AXR_API void axr_buzz(int hand, float hard, float seconds, float rate) {
    if (g_session == XR_NULL_HANDLE || !g_focus) return;
    XrHapticVibration v = { XR_TYPE_HAPTIC_VIBRATION, NULL,
                            seconds <= 0 ? XR_MIN_HAPTIC_DURATION : (XrDuration)(seconds * 1e9), rate, hard };
    XrHapticActionInfo a = { XR_TYPE_HAPTIC_ACTION_INFO, NULL, g_actions[A_BUZZ], g_hands[hand & 1] };
    xr.ApplyHapticFeedback(g_session, &a, (const XrHapticBaseHeader*)&v);
}

/* The kind of controller in a hand, as OpenXR calls it, or "". */
AXR_API const char* axr_controller(int hand) {
    static char name[XR_MAX_PATH_LENGTH];
    name[0] = 0;
    if (g_session == XR_NULL_HANDLE) return name;
    XrInteractionProfileState s = { XR_TYPE_INTERACTION_PROFILE_STATE };
    uint32_t n = 0;
    if (XR_SUCCEEDED(xr.GetCurrentInteractionProfile(g_session, g_hands[hand & 1], &s)) &&
        s.interactionProfile != XR_NULL_PATH)
        xr.PathToString(g_instance, s.interactionProfile, sizeof name, &n, name);
    return name;
}

/* The program's done with the headset. */
AXR_API void axr_close(void) {
    if (g_session != XR_NULL_HANDLE) {
        if (g_begun) axr_show(0.1f, 100.0f);
        for (int e = 0; e < ALL; e++)
            if (g_chain[e] != XR_NULL_HANDLE) xr.DestroySwapchain(g_chain[e]);
        xr.DestroySession(g_session);
        keep_context();
    }
#ifdef _WIN32
    dx_end();
#endif
    if (g_instance != XR_NULL_HANDLE && xr.DestroyInstance) xr.DestroyInstance(g_instance);
    g_session = XR_NULL_HANDLE;
    g_instance = XR_NULL_HANDLE;
    memset(g_chain, 0, sizeof g_chain);
    memset(&g_last, 0, sizeof g_last);
    g_running = g_begun = g_focus = g_over = g_draw = 0;
}
