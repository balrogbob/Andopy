/* An OpenXR runtime with no headset, for the tests: it gives the head, the hands and the session's states that a test
 * sets (fake_*), and takes note of what a real one would refuse: wrong structures, calls out of order, frames ended
 * twice, pictures shown that weren't given back. */
#include <dlfcn.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define XR_NO_PROTOTYPES 1
#include "openxr/openxr.h"
#include "openxr/openxr_loader_negotiation.h"

#define OUT __attribute__((visibility("default")))
enum { CHAINS = 7, IMAGES = 3, PATHS = 200, ACTIONS = 16 };

typedef struct { XrStructureType type; void* next; uint32_t image; } GlImage;
static int g_no_pictures;
OUT void fake_no_pictures(int on) { g_no_pictures = on; }

static char g_wrong[4000], g_paths[PATHS][XR_MAX_PATH_LENGTH];
static int g_path_count, g_known_profile[8], g_profiles;
static struct { int type; char name[64]; } g_acts[ACTIONS];
static int g_act_count, g_sets, g_attached;
static struct { int used, w, h, next, taken, waited; int64_t format; unsigned int images[IMAGES]; } g_chains[CHAINS];
static int g_chain_count, g_waited, g_begun, g_running, g_frames, g_layers, g_requested, g_asked_needs, g_instances;
static XrSessionState g_queue[16];
static int g_queued, g_recentre;
static int64_t g_now = 1000000000;
static struct { int action; char where[XR_MAX_PATH_LENGTH]; } g_bound[8][40];
static int g_bound_count[8];
static int g_profile_now;
static struct { XrSpaceLocation at; int kind; } g_spaces[8];  /* 0 local, 1 view, 2 stage; 3.. a hand's grip or aim */
static int g_space_count;

/* what a test sets */
static float g_head[7] = { 0, 1.6f, 0, 0, 0, 0, 1 }, g_apart = 0.064f, g_fov = 0.8f, g_floor = -1.6f;
static float g_hand[2][2][7] = { { { 0, 0, 0, 0, 0, 0, 1 }, { 0, 0, 0, 0, 0, 0, 1 } },
                                 { { 0, 0, 0, 0, 0, 0, 1 }, { 0, 0, 0, 0, 0, 0, 1 } } };
static int g_here[2] = { 1, 1 }, g_render = 1, g_no_headset;
static struct { char where[96]; float x, y; } g_input[40];
static int g_inputs;
static struct { int hand; float hard, seconds; } g_buzz;

static void wrong(const char* text, ...) {
    va_list a;
    va_start(a, text);
    size_t n = strlen(g_wrong);
    vsnprintf(g_wrong + n, sizeof g_wrong - n, text, a);
    n = strlen(g_wrong);
    snprintf(g_wrong + n, sizeof g_wrong - n, "\n");
    va_end(a);
}
#define NEED(is, ...) do { if (!(is)) { wrong(__VA_ARGS__); return XR_ERROR_VALIDATION_FAILURE; } } while (0)
#define TYPE(s, t) NEED((s) && (s)->type == (t), "%s: %s isn't %s", __func__, #s, #t)

OUT const char* fake_wrong(void) { return g_wrong; }
OUT void fake_head(const float* p) { memcpy(g_head, p, sizeof g_head); }
OUT void fake_hand(int h, int here, const float* grip, const float* aim) {
    g_here[h] = here;
    memcpy(g_hand[h][0], grip, sizeof g_hand[h][0]);
    memcpy(g_hand[h][1], aim, sizeof g_hand[h][1]);
}
/* An input's place ("/user/hand/left/input/trigger/value") and how it is; the profile in use is set by fake_profile. */
OUT void fake_input(const char* where, float x, float y) {
    int i = 0;
    while (i < g_inputs && strcmp(g_input[i].where, where)) i++;
    if (i == g_inputs) g_inputs++;
    snprintf(g_input[i].where, sizeof g_input[i].where, "%s", where);
    g_input[i].x = x;
    g_input[i].y = y;
}
OUT void fake_state(int s) { if (g_queued < 16) g_queue[g_queued++] = (XrSessionState)s; }
OUT void fake_recentre(void) { g_recentre = 1; }
OUT void fake_render(int yes) { g_render = yes; }
OUT void fake_no_headset(int yes) { g_no_headset = yes; }
OUT int fake_frames(void) { return g_frames; }
OUT int fake_layers(void) { return g_layers; }
OUT int fake_requested_end(void) { return g_requested; }
OUT int fake_left(void) { return g_instances; }
OUT void fake_buzz(float* out) { out[0] = (float)g_buzz.hand; out[1] = g_buzz.hard; out[2] = g_buzz.seconds; }
OUT int fake_profile(const char* name) {
    for (int i = 0; i < g_profiles; i++)
        if (!strcmp(g_paths[g_known_profile[i]], name)) { g_profile_now = i; return 1; }
    return 0;
}
/* The picture that was last shown to an eye. */
OUT unsigned int fake_picture(int e) { return g_chains[e].images[(g_chains[e].next + IMAGES - 1) % IMAGES]; }

static XrResult XRAPI_CALL f_EnumerateInstanceExtensionProperties(const char* layer, uint32_t cap, uint32_t* n,
                                                                 XrExtensionProperties* out) {
    static const char* names[] = { "XR_KHR_opengl_enable", "XR_FB_display_refresh_rate", "XR_MNDX_egl_enable",
                                   "XR_KHR_visibility_mask" };
    (void)layer;
    *n = 4;
    for (uint32_t i = 0; cap && i < 4; i++) {
        TYPE(&out[i], XR_TYPE_EXTENSION_PROPERTIES);
        strcpy(out[i].extensionName, names[i]);
        out[i].extensionVersion = 1;
    }
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_CreateInstance(const XrInstanceCreateInfo* i, XrInstance* out) {
    TYPE(i, XR_TYPE_INSTANCE_CREATE_INFO);
    NEED(i->applicationInfo.applicationName[0], "a program needs a name");
    g_instances++;                                                    /* (each time from the start) */
    g_act_count = g_sets = g_attached = g_profiles = g_space_count = g_chain_count = g_inputs = g_queued = 0;
    g_waited = g_begun = g_running = g_frames = g_layers = g_requested = g_asked_needs = g_recentre = 0;
    *out = (XrInstance)(uintptr_t)1;
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_DestroyInstance(XrInstance i) { (void)i; g_instances--; return XR_SUCCESS; }
static XrResult XRAPI_CALL f_GetInstanceProperties(XrInstance i, XrInstanceProperties* p) {
    (void)i;
    TYPE(p, XR_TYPE_INSTANCE_PROPERTIES);
    strcpy(p->runtimeName, "Fake runtime");
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_PollEvent(XrInstance i, XrEventDataBuffer* e) {
    (void)i;
    TYPE(e, XR_TYPE_EVENT_DATA_BUFFER);
    if (g_recentre) {
        XrEventDataReferenceSpaceChangePending* c = (XrEventDataReferenceSpaceChangePending*)e;
        g_recentre = 0;
        memset(c, 0, sizeof *c);
        c->type = XR_TYPE_EVENT_DATA_REFERENCE_SPACE_CHANGE_PENDING;
        c->referenceSpaceType = XR_REFERENCE_SPACE_TYPE_LOCAL;
        return XR_SUCCESS;
    }
    if (!g_queued) return XR_EVENT_UNAVAILABLE;
    XrEventDataSessionStateChanged* c = (XrEventDataSessionStateChanged*)e;
    memset(c, 0, sizeof *c);
    c->type = XR_TYPE_EVENT_DATA_SESSION_STATE_CHANGED;
    c->state = g_queue[0];
    memmove(g_queue, g_queue + 1, sizeof g_queue - sizeof g_queue[0]);
    g_queued--;
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_GetSystem(XrInstance i, const XrSystemGetInfo* s, XrSystemId* out) {
    (void)i;
    TYPE(s, XR_TYPE_SYSTEM_GET_INFO);
    if (g_no_headset) return XR_ERROR_FORM_FACTOR_UNAVAILABLE;
    *out = 7;
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_GetSystemProperties(XrInstance i, XrSystemId s, XrSystemProperties* p) {
    (void)i, (void)s;
    TYPE(p, XR_TYPE_SYSTEM_PROPERTIES);
    strcpy(p->systemName, "Fake headset");
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_GetOpenGLGraphicsRequirementsKHR(XrInstance i, XrSystemId s, void* n) {
    (void)i, (void)s;
    typedef struct { XrStructureType type; void* next; XrVersion least, most; } Needs;
    ((Needs*)n)->least = XR_MAKE_VERSION(4, 3, 0);
    ((Needs*)n)->most = XR_MAKE_VERSION(5, 0, 0);
    g_asked_needs = 1;
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_CreateSession(XrInstance i, const XrSessionCreateInfo* s, XrSession* out) {
    (void)i;
    TYPE(s, XR_TYPE_SESSION_CREATE_INFO);
    NEED(g_asked_needs, "the graphics requirements weren't asked for");
    NEED(s->systemId == 7 && s->next, "a session needs the system and a GL context");
    *out = (XrSession)(uintptr_t)2;
    fake_state(XR_SESSION_STATE_IDLE);
    fake_state(XR_SESSION_STATE_READY);
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_DestroySession(XrSession s) { (void)s; g_running = 0; return XR_SUCCESS; }
static XrResult XRAPI_CALL f_BeginSession(XrSession s, const XrSessionBeginInfo* b) {
    (void)s;
    TYPE(b, XR_TYPE_SESSION_BEGIN_INFO);
    NEED(!g_running, "the session is running already");
    g_running = 1;
    fake_state(XR_SESSION_STATE_SYNCHRONIZED);
    fake_state(XR_SESSION_STATE_VISIBLE);
    fake_state(XR_SESSION_STATE_FOCUSED);
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_EndSession(XrSession s) {
    (void)s;
    NEED(g_running, "the session isn't running");
    g_running = 0;
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_RequestExitSession(XrSession s) { (void)s; g_requested++; return XR_SUCCESS; }
static XrResult XRAPI_CALL f_WaitFrame(XrSession s, const XrFrameWaitInfo* w, XrFrameState* f) {
    (void)s, (void)w;
    TYPE(f, XR_TYPE_FRAME_STATE);
    NEED(g_running, "xrWaitFrame with no session running");
    NEED(!g_waited, "xrWaitFrame twice");
    g_waited = 1;
    g_now += 13888889;
    f->predictedDisplayTime = g_now;
    f->predictedDisplayPeriod = 13888889;
    f->shouldRender = (XrBool32)g_render;
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_BeginFrame(XrSession s, const XrFrameBeginInfo* b) {
    (void)s, (void)b;
    NEED(g_waited && !g_begun, "xrBeginFrame out of turn");
    g_waited = 0;
    g_begun = 1;
    return XR_SUCCESS;
}
static float g_panel[6];
static int g_no_panel;
OUT void fake_panel(float* out) { memcpy(out, g_panel, sizeof g_panel); }
OUT void fake_no_panel(int on) { g_no_panel = on; }
static int g_shown[2][2];
OUT int fake_shown(int eye, int which) { return g_shown[eye][which]; }
static XrResult XRAPI_CALL f_EndFrame(XrSession s, const XrFrameEndInfo* e) {
    (void)s;
    TYPE(e, XR_TYPE_FRAME_END_INFO);
    NEED(g_begun, "xrEndFrame with no frame begun");
    g_begun = 0;
    NEED(e->displayTime == g_now, "a frame shown at another time than was said");
    g_layers = (int)e->layerCount;
    memset(g_panel, 0, sizeof g_panel);
    for (uint32_t k = 0; k < e->layerCount; k++) {
        const XrCompositionLayerQuad* flat = (const XrCompositionLayerQuad*)e->layers[k];
        if (flat->type == XR_TYPE_COMPOSITION_LAYER_QUAD) {
            if (g_no_panel) return XR_ERROR_LAYER_INVALID;
            int c = (int)(uintptr_t)flat->subImage.swapchain - 100;
            NEED(k == 0 && e->layerCount == 2, "a panel has to be behind the eyes' pictures");
            NEED(e->layers[1]->layerFlags & XR_COMPOSITION_LAYER_BLEND_TEXTURE_SOURCE_ALPHA_BIT, "it can't be seen");
            NEED(c >= 0 && c < g_chain_count && !g_chains[c].taken && g_chains[c].next, "a panel without a picture");
            NEED(flat->subImage.imageRect.extent.width == g_chains[c].w && flat->space, "a panel's part, or space");
            memcpy(g_panel, &flat->pose.position, 12);
            g_panel[3] = flat->size.width;
            g_panel[4] = flat->size.height;
            g_panel[5] = (float)c;
            continue;
        }
        const XrCompositionLayerProjection* p = (const XrCompositionLayerProjection*)e->layers[k];
        TYPE(p, XR_TYPE_COMPOSITION_LAYER_PROJECTION);
        NEED(p->viewCount == 2 && p->space, "a layer needs both eyes and a space");
        for (int v = 0; v < 2; v++) {
            const XrCompositionLayerProjectionView* q = &p->views[v];
            TYPE(q, XR_TYPE_COMPOSITION_LAYER_PROJECTION_VIEW);
            int c = (int)(uintptr_t)q->subImage.swapchain - 100;
            NEED(c >= 0 && c < g_chain_count, "an eye without pictures");
            NEED(!g_chains[c].taken && g_chains[c].next, "a picture that wasn't given back");
            NEED(q->subImage.imageRect.extent.width <= g_chains[c].w, "more of a picture than there is");
            g_shown[v][0] = q->subImage.imageRect.extent.width;
            g_shown[v][1] = q->subImage.imageRect.extent.height;
            NEED(q->fov.angleLeft < 0 && q->fov.angleRight > 0 && q->fov.angleUp > q->fov.angleDown, "an odd view");
        }
    }
    g_frames++;
    return XR_SUCCESS;
}
static void turn(const float* q, const float* v, float* out) {
    float x = q[0], y = q[1], z = q[2], w = q[3];
    float t[3] = { 2 * (y * v[2] - z * v[1]), 2 * (z * v[0] - x * v[2]), 2 * (x * v[1] - y * v[0]) };
    out[0] = v[0] + w * t[0] + y * t[2] - z * t[1];
    out[1] = v[1] + w * t[1] + z * t[0] - x * t[2];
    out[2] = v[2] + w * t[2] + x * t[1] - y * t[0];
}
static XrResult XRAPI_CALL f_LocateViews(XrSession s, const XrViewLocateInfo* l, XrViewState* st, uint32_t cap,
                                         uint32_t* n, XrView* v) {
    (void)s;
    TYPE(l, XR_TYPE_VIEW_LOCATE_INFO);
    TYPE(st, XR_TYPE_VIEW_STATE);
    NEED(cap >= 2 && l->space && l->displayTime == g_now, "xrLocateViews: the space or the time");
    *n = 2;
    st->viewStateFlags = 15;
    for (int e = 0; e < 2; e++) {
        TYPE(&v[e], XR_TYPE_VIEW);
        float off[3] = { (e ? 0.5f : -0.5f) * g_apart, 0, 0 }, to[3];
        turn(g_head + 3, off, to);
        v[e].pose.position = (XrVector3f){ g_head[0] + to[0], g_head[1] + to[1], g_head[2] + to[2] };
        memcpy(&v[e].pose.orientation, g_head + 3, 16);
        v[e].fov = (XrFovf){ -g_fov, g_fov, g_fov, -g_fov };
    }
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_EnumerateReferenceSpaces(XrSession s, uint32_t cap, uint32_t* n,
                                                      XrReferenceSpaceType* t) {
    (void)s;
    *n = 3;
    for (uint32_t i = 0; i < 3 && i < cap; i++)
        t[i] = (XrReferenceSpaceType[]){ XR_REFERENCE_SPACE_TYPE_VIEW, XR_REFERENCE_SPACE_TYPE_LOCAL,
                                         XR_REFERENCE_SPACE_TYPE_STAGE }[i];
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_CreateReferenceSpace(XrSession s, const XrReferenceSpaceCreateInfo* i, XrSpace* out) {
    (void)s;
    TYPE(i, XR_TYPE_REFERENCE_SPACE_CREATE_INFO);
    NEED(g_space_count < 8, "too many spaces");
    g_spaces[g_space_count].kind = i->referenceSpaceType == XR_REFERENCE_SPACE_TYPE_VIEW ? 1
                                   : i->referenceSpaceType == XR_REFERENCE_SPACE_TYPE_STAGE ? 2 : 0;
    *out = (XrSpace)(uintptr_t)(200 + g_space_count++);
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_CreateActionSpace(XrSession s, const XrActionSpaceCreateInfo* i, XrSpace* out) {
    (void)s;
    TYPE(i, XR_TYPE_ACTION_SPACE_CREATE_INFO);
    int a = (int)(uintptr_t)i->action - 300, right = strstr(g_paths[i->subactionPath], "right") != NULL;
    NEED(a >= 0 && a < g_act_count && g_acts[a].type == XR_ACTION_TYPE_POSE_INPUT, "a space of what isn't a pose");
    NEED(g_space_count < 8, "too many spaces");
    g_spaces[g_space_count].kind = 3 + right * 2 + (strcmp(g_acts[a].name, "aim") == 0);
    *out = (XrSpace)(uintptr_t)(200 + g_space_count++);
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_LocateSpace(XrSpace s, XrSpace base, XrTime t, XrSpaceLocation* l) {
    TYPE(l, XR_TYPE_SPACE_LOCATION);
    NEED(base && t == g_now, "xrLocateSpace: the base or the time");
    int kind = g_spaces[(uintptr_t)s - 200].kind;
    const float floor[7] = { 0, g_floor, 0, 0, 0, 0, 1 };
    const float* p = kind == 1 ? g_head : kind == 2 ? floor : g_hand[(kind - 3) / 2][(kind - 3) % 2];
    l->locationFlags = kind < 3 || g_here[(kind - 3) / 2] ? 15 : 0;
    memcpy(&l->pose.position, p, 12);
    memcpy(&l->pose.orientation, p + 3, 16);
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_EnumerateViewConfigurationViews(XrInstance i, XrSystemId s, XrViewConfigurationType t,
                                                            uint32_t cap, uint32_t* n, XrViewConfigurationView* v) {
    (void)i, (void)s, (void)t;
    *n = 2;
    for (uint32_t e = 0; e < cap && e < 2; e++) {
        TYPE(&v[e], XR_TYPE_VIEW_CONFIGURATION_VIEW);
        v[e].recommendedImageRectWidth = 320;
        v[e].recommendedImageRectHeight = 352;
        v[e].maxImageRectWidth = v[e].maxImageRectHeight = 2048;
        v[e].recommendedSwapchainSampleCount = v[e].maxSwapchainSampleCount = 1;
    }
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_EnumerateSwapchainFormats(XrSession s, uint32_t cap, uint32_t* n, int64_t* f) {
    (void)s;
    *n = 2;
    if (cap > 0) f[0] = 0x8C43;  /* GL_SRGB8_ALPHA8, GL_RGBA8 */
    if (cap > 1) f[1] = 0x8058;
    return XR_SUCCESS;
}
static void* gl(const char* name) {
    static void* lib;
    if (!lib) lib = dlopen("libGLESv2.so.2", RTLD_NOW);
    if (!lib) lib = dlopen("libGL.so.1", RTLD_NOW);
    return lib ? dlsym(lib, name) : NULL;
}
static XrResult XRAPI_CALL f_CreateSwapchain(XrSession s, const XrSwapchainCreateInfo* i, XrSwapchain* out) {
    (void)s;
    TYPE(i, XR_TYPE_SWAPCHAIN_CREATE_INFO);
    NEED(g_chain_count < CHAINS && i->width && i->height && i->width <= 2048 && i->sampleCount == 1, "a chain's size");
    NEED(i->format == 0x8C43 || i->format == 0x8058, "a format that wasn't on the list");
    int c = g_chain_count++;
    memset(&g_chains[c], 0, sizeof g_chains[c]);
    g_chains[c].w = (int)i->width;
    g_chains[c].h = (int)i->height;
    void (*gen)(int, unsigned*) = (void (*)(int, unsigned*))gl("glGenTextures");
    void (*bind)(unsigned, unsigned) = (void (*)(unsigned, unsigned))gl("glBindTexture");
    void (*image)(unsigned, int, int, int, int, int, unsigned, unsigned, const void*) =
        (void (*)(unsigned, int, int, int, int, int, unsigned, unsigned, const void*))gl("glTexImage2D");
    void (*set)(unsigned, unsigned, int) = (void (*)(unsigned, unsigned, int))gl("glTexParameteri");
    gen(IMAGES, g_chains[c].images);
    for (int k = 0; k < IMAGES; k++) {
        bind(0x0DE1, g_chains[c].images[k]);
        image(0x0DE1, 0, (int)i->format, (int)i->width, (int)i->height, 0, 0x1908, 0x1401, NULL);
        set(0x0DE1, 0x2801, 0x2601);
    }
    bind(0x0DE1, 0);
    *out = (XrSwapchain)(uintptr_t)(100 + c);
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_DestroySwapchain(XrSwapchain s) {
    void (*del)(int, const unsigned*) = (void (*)(int, const unsigned*))gl("glDeleteTextures");
    del(IMAGES, g_chains[(uintptr_t)s - 100].images);
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_EnumerateSwapchainImages(XrSwapchain s, uint32_t cap, uint32_t* n,
                                                     XrSwapchainImageBaseHeader* b) {
    GlImage* g = (GlImage*)b;
    NEED(!cap || cap >= IMAGES, "there wasn't room for the pictures");
    if (g_no_pictures && cap) return XR_ERROR_RUNTIME_FAILURE;
    *n = IMAGES;
    for (uint32_t i = 0; i < cap && i < IMAGES; i++) {
        TYPE(&g[i], (XrStructureType)1000023004);  /* ..._SWAPCHAIN_IMAGE_OPENGL_KHR */
        g[i].image = g_chains[(uintptr_t)s - 100].images[i];
    }
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_AcquireSwapchainImage(XrSwapchain s, const XrSwapchainImageAcquireInfo* i, uint32_t* n) {
    (void)i;
    int c = (int)((uintptr_t)s - 100);
    NEED(!g_chains[c].taken, "a second picture taken before the first was given back");
    g_chains[c].taken = 1;
    g_chains[c].waited = 0;
    *n = (uint32_t)(g_chains[c].next++ % IMAGES);
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_WaitSwapchainImage(XrSwapchain s, const XrSwapchainImageWaitInfo* w) {
    TYPE(w, XR_TYPE_SWAPCHAIN_IMAGE_WAIT_INFO);
    int c = (int)((uintptr_t)s - 100);
    NEED(g_chains[c].taken, "waiting for a picture that wasn't taken");
    g_chains[c].waited = 1;
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_ReleaseSwapchainImage(XrSwapchain s, const XrSwapchainImageReleaseInfo* r) {
    (void)r;
    int c = (int)((uintptr_t)s - 100);
    NEED(g_chains[c].taken && g_chains[c].waited, "giving back a picture that wasn't taken and waited for");
    g_chains[c].taken = 0;
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_StringToPath(XrInstance i, const char* t, XrPath* p) {
    (void)i;
    for (int k = 1; k <= g_path_count; k++)
        if (!strcmp(g_paths[k], t)) { *p = (XrPath)k; return XR_SUCCESS; }
    NEED(g_path_count + 1 < PATHS && t[0] == '/', "a path: %s", t);
    snprintf(g_paths[++g_path_count], sizeof g_paths[0], "%s", t);
    *p = (XrPath)g_path_count;
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_PathToString(XrInstance i, XrPath p, uint32_t cap, uint32_t* n, char* out) {
    (void)i;
    *n = (uint32_t)strlen(g_paths[p]) + 1;
    if (cap) snprintf(out, cap, "%s", g_paths[p]);
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_ResultToString(XrInstance i, XrResult r, char* out) {
    (void)i;
    snprintf(out, XR_MAX_RESULT_STRING_SIZE, "result %d", (int)r);
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_CreateActionSet(XrInstance i, const XrActionSetCreateInfo* s, XrActionSet* out) {
    (void)i;
    TYPE(s, XR_TYPE_ACTION_SET_CREATE_INFO);
    g_sets++;
    *out = (XrActionSet)(uintptr_t)299;
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_CreateAction(XrActionSet s, const XrActionCreateInfo* a, XrAction* out) {
    (void)s;
    TYPE(a, XR_TYPE_ACTION_CREATE_INFO);
    NEED(!g_attached && g_act_count < ACTIONS, "an action made too late");
    for (const char* c = a->actionName; *c; c++)
        NEED((*c >= 'a' && *c <= 'z') || *c == '_', "an action's name: %s", a->actionName);
    NEED(a->localizedActionName[0], "an action for people to read needs a name");
    g_acts[g_act_count].type = a->actionType;
    strcpy(g_acts[g_act_count].name, a->actionName);
    *out = (XrAction)(uintptr_t)(300 + g_act_count++);
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_SuggestInteractionProfileBindings(XrInstance i,
                                                              const XrInteractionProfileSuggestedBinding* s) {
    (void)i;
    TYPE(s, XR_TYPE_INTERACTION_PROFILE_SUGGESTED_BINDING);
    NEED(!g_attached && g_profiles < 8 && s->countSuggestedBindings <= 40, "bindings suggested too late, or too many");
    g_known_profile[g_profiles] = (int)s->interactionProfile;
    if (strstr(g_paths[s->interactionProfile], "oculus")) g_profile_now = g_profiles;
    for (uint32_t k = 0; k < s->countSuggestedBindings; k++) {
        g_bound[g_profiles][k].action = (int)(uintptr_t)s->suggestedBindings[k].action - 300;
        snprintf(g_bound[g_profiles][k].where, XR_MAX_PATH_LENGTH, "%s", g_paths[s->suggestedBindings[k].binding]);
    }
    g_bound_count[g_profiles++] = (int)s->countSuggestedBindings;
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_AttachSessionActionSets(XrSession s, const XrSessionActionSetsAttachInfo* a) {
    (void)s;
    TYPE(a, XR_TYPE_SESSION_ACTION_SETS_ATTACH_INFO);
    NEED(!g_attached, "action sets attached twice");
    g_attached = 1;
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_SyncActions(XrSession s, const XrActionsSyncInfo* a) {
    (void)s;
    TYPE(a, XR_TYPE_ACTIONS_SYNC_INFO);
    NEED(g_attached && a->countActiveActionSets == 1, "nothing to sync");
    return XR_SUCCESS;
}
/* How the input a test set is, that an action's bound to on one hand. */
static int input(const XrActionStateGetInfo* g, int type, float* x, float* y) {
    int a = (int)(uintptr_t)g->action - 300;
    if (g->type != XR_TYPE_ACTION_STATE_GET_INFO || g_acts[a].type != type) {
        wrong("the state of %s asked for as another kind", g_acts[a].name);
        return -1;
    }
    const char* hand = g_paths[g->subactionPath];
    *x = *y = 0;
    int bound = 0;
    for (int k = 0; k < g_bound_count[g_profile_now]; k++) {
        if (g_bound[g_profile_now][k].action != a || strncmp(g_bound[g_profile_now][k].where, hand, strlen(hand)))
            continue;
        bound = 1;
        for (int i = 0; i < g_inputs; i++)
            if (!strcmp(g_input[i].where, g_bound[g_profile_now][k].where)) *x = g_input[i].x, *y = g_input[i].y;
    }
    return bound;
}
#define STATE(Name, type_, set)                                                                                \
    static XrResult XRAPI_CALL f_GetActionState##Name(XrSession s, const XrActionStateGetInfo* g,              \
                                                      XrActionState##Name* out) {                              \
        (void)s;                                                                                               \
        float x, y;                                                                                            \
        int on = input(g, type_, &x, &y);                                                                      \
        if (on < 0) return XR_ERROR_ACTION_TYPE_MISMATCH;                                                      \
        out->isActive = (XrBool32)on;                                                                          \
        set;                                                                                                   \
        return XR_SUCCESS;                                                                                     \
    }
STATE(Float, XR_ACTION_TYPE_FLOAT_INPUT, out->currentState = x)
STATE(Boolean, XR_ACTION_TYPE_BOOLEAN_INPUT, out->currentState = x > 0.5f)
STATE(Vector2f, XR_ACTION_TYPE_VECTOR2F_INPUT, out->currentState = ((XrVector2f){ x, y }))
STATE(Pose, XR_ACTION_TYPE_POSE_INPUT, (void)out)
static XrResult XRAPI_CALL f_ApplyHapticFeedback(XrSession s, const XrHapticActionInfo* i,
                                                 const XrHapticBaseHeader* h) {
    (void)s;
    const XrHapticVibration* v = (const XrHapticVibration*)h;
    TYPE(i, XR_TYPE_HAPTIC_ACTION_INFO);
    TYPE(v, XR_TYPE_HAPTIC_VIBRATION);
    g_buzz.hand = strstr(g_paths[i->subactionPath], "right") != NULL;
    g_buzz.hard = v->amplitude;
    g_buzz.seconds = (float)(v->duration / 1e9);
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_GetCurrentInteractionProfile(XrSession s, XrPath top, XrInteractionProfileState* p) {
    (void)s, (void)top;
    TYPE(p, XR_TYPE_INTERACTION_PROFILE_STATE);
    p->interactionProfile = (XrPath)g_known_profile[g_profile_now];
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_GetDisplayRefreshRateFB(XrSession s, float* r) { (void)s; *r = 72; return XR_SUCCESS; }
static XrResult XRAPI_CALL f_RequestDisplayRefreshRateFB(XrSession s, float r) { (void)s, (void)r; return XR_SUCCESS; }
static XrResult XRAPI_CALL f_EnumerateDisplayRefreshRatesFB(XrSession s, uint32_t cap, uint32_t* n, float* r) {
    (void)s;
    *n = 2;
    if (cap > 0) r[0] = 72;
    if (cap > 1) r[1] = 90;
    return XR_SUCCESS;
}

#define EACH(X)                                                                                                    \
    X(EnumerateInstanceExtensionProperties) X(CreateInstance) X(DestroyInstance) X(GetInstanceProperties)          \
    X(PollEvent) X(GetSystem) X(GetSystemProperties) X(GetOpenGLGraphicsRequirementsKHR) X(CreateSession)          \
    X(DestroySession) X(BeginSession) X(EndSession) X(RequestExitSession) X(WaitFrame) X(BeginFrame) X(EndFrame)   \
    X(LocateViews) X(EnumerateReferenceSpaces) X(CreateReferenceSpace) X(CreateActionSpace) X(LocateSpace)         \
    X(EnumerateViewConfigurationViews) X(EnumerateSwapchainFormats) X(CreateSwapchain) X(DestroySwapchain)         \
    X(EnumerateSwapchainImages) X(AcquireSwapchainImage) X(WaitSwapchainImage) X(ReleaseSwapchainImage)            \
    X(StringToPath) X(PathToString) X(ResultToString) X(CreateActionSet) X(CreateAction)                           \
    X(SuggestInteractionProfileBindings) X(AttachSessionActionSets) X(SyncActions) X(GetActionStateFloat)          \
    X(GetActionStateBoolean) X(GetActionStateVector2f) X(GetActionStatePose) X(ApplyHapticFeedback)                \
    X(GetCurrentInteractionProfile) X(GetDisplayRefreshRateFB) X(RequestDisplayRefreshRateFB)                      \
    X(EnumerateDisplayRefreshRatesFB) X(GetVisibilityMaskKHR)

/* A square off the outer upper corner of each eye. */
static XrResult XRAPI_CALL f_GetVisibilityMaskKHR(XrSession s, XrViewConfigurationType v, uint32_t eye,
                                                  XrVisibilityMaskTypeKHR kind, XrVisibilityMaskKHR* m) {
    (void)s;
    static const uint32_t order[6] = { 0, 1, 2, 0, 2, 3 };
    TYPE(m, XR_TYPE_VISIBILITY_MASK_KHR);
    NEED(v == XR_VIEW_CONFIGURATION_TYPE_PRIMARY_STEREO && eye < 2, "the mask of an eye there isn't");
    NEED(kind == XR_VISIBILITY_MASK_TYPE_HIDDEN_TRIANGLE_MESH_KHR, "another kind of mask");
    m->vertexCountOutput = 4;
    m->indexCountOutput = 6;
    if (!m->vertexCapacityInput && !m->indexCapacityInput) return XR_SUCCESS;
    NEED(m->vertexCapacityInput >= 4 && m->indexCapacityInput >= 6, "there wasn't room for the mask");
    float d = eye ? 1.0f : -1.0f;
    for (int k = 0; k < 4; k++) {
        m->vertices[k].x = d * (k == 1 || k == 2 ? 9.0f : 0.6f);
        m->vertices[k].y = k >= 2 ? 9.0f : 0.5f;
    }
    memcpy(m->indices, order, sizeof order);
    return XR_SUCCESS;
}

static XrResult XRAPI_CALL proc(XrInstance i, const char* name, PFN_xrVoidFunction* out) {
    (void)i;
#define ONE(n) if (!strcmp(name, "xr" #n)) { *out = (PFN_xrVoidFunction)f_##n; return XR_SUCCESS; }
    EACH(ONE)
    *out = NULL;
    return XR_ERROR_FUNCTION_UNSUPPORTED;
}

OUT XrResult XRAPI_CALL xrNegotiateLoaderRuntimeInterface(const XrNegotiateLoaderInfo* l,
                                                          XrNegotiateRuntimeRequest* r) {
    NEED(l->structType == XR_LOADER_INTERFACE_STRUCT_LOADER_INFO && l->structSize == sizeof *l, "the loader's words");
    NEED(r->structType == XR_LOADER_INTERFACE_STRUCT_RUNTIME_REQUEST && r->structSize == sizeof *r, "the request");
    r->runtimeInterfaceVersion = 1;
    r->runtimeApiVersion = XR_MAKE_VERSION(1, 0, 34);
    r->getInstanceProcAddr = proc;
    return XR_SUCCESS;
}
