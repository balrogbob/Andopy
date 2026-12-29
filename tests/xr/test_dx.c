/* Tests the way by Direct3D (andopy_xr_dx.h) on Windows, or on Linux with Wine: a headset's program with Direct3D 11
 * pictures is in here, and what's drawn with OpenGL has to be in them, the right way up. test_xr.py builds and runs it.
 *
 *     test_dx.exe 3      through memory;  1 or 2: with WGL_NV_DX_interop2, or a stand-in for it where there's none
 *     test_dx.exe 0      as it comes: with a stand-in that says yes and gives black, so it has to end up with memory */
static void* stand_in(const char* name);
#define AXR_TEST_FUNCTION stand_in
#include "../../app/src/main/cpp/andopy_xr.c"

enum { IMAGES = 3, WIDE = 320, HIGH = 352, FLAT = 200, TALL = 150 };  /* the eyes', and the panel's */
static int g_way, g_wrong, g_next[EYES + 1], g_last_image[EYES + 1], g_chains_made, g_shown, g_states;
static ID3D11Device* g_its_device;
static ID3D11Texture2D* g_its[EYES + 1][IMAGES];
static LUID g_card;

#define NEED(is) do { if (!(is)) { printf("FAIL line %d: %s\n", __LINE__, #is); g_wrong++; } } while (0)

/* ------------------------------------------------------------------ the stand-in for WGL_NV_DX_interop2 */

static struct { ID3D11Texture2D* texture; unsigned name; int locked; } g_linked[4];
static int g_links;
static HANDLE WINAPI i_open(void* device) { return device; }
static BOOL WINAPI i_close(HANDLE h) { return h != NULL; }
static HANDLE WINAPI i_add(HANDLE h, void* texture, unsigned name, unsigned type, unsigned access) {
    (void)h, (void)access;
    NEED(type == 0x0DE1 && g_links < 4);
    D3D11_TEXTURE2D_DESC d;
    ID3D11Texture2D_GetDesc((ID3D11Texture2D*)texture, &d);
    if (g_way == 2 && !(d.MiscFlags & D3D11_RESOURCE_MISC_SHARED)) return NULL;
    int was;
    gl.GetIntegerv(0x8069, &was);
    gl.BindTexture(0x0DE1, name);
    gl.TexStorage2D(0x0DE1, 1, 0x8058, (int)d.Width, (int)d.Height);
    gl.BindTexture(0x0DE1, (unsigned)was);
    g_linked[g_links].texture = texture;
    g_linked[g_links].name = name;
    return &g_linked[g_links++];
}
static BOOL WINAPI i_take_off(HANDLE h, HANDLE o) { (void)h; g_links--; return o != NULL; }
static BOOL WINAPI i_lock(HANDLE h, int n, HANDLE* o) {
    (void)h;
    int* locked = &g_linked[((char*)*o - (char*)g_linked) / (int)sizeof *g_linked].locked;
    NEED(n == 1 && !*locked);
    *locked = 1;
    return TRUE;
}
static BOOL WINAPI i_unlock(HANDLE h, int n, HANDLE* o) {
    (void)h;
    int k = (int)(((char*)*o - (char*)g_linked) / (int)sizeof *g_linked);
    NEED(n == 1 && g_linked[k].locked);
    g_linked[k].locked = 0;
    if (g_way == 0) return TRUE;  /* (this one's no good) */
    static unsigned char all[WIDE * HIGH * 4];
    D3D11_TEXTURE2D_DESC d;
    ID3D11Texture2D_GetDesc(g_linked[k].texture, &d);
    unsigned f;
    int was;
    gl.GetIntegerv(0x8CAA, &was);
    gl.GenFramebuffers(1, &f);
    gl.BindFramebuffer(0x8CA8, f);
    gl.FramebufferTexture2D(0x8CA8, 0x8CE0, 0x0DE1, g_linked[k].name, 0);
    gl.ReadPixels(0, 0, (int)d.Width, (int)d.Height, 0x1908, 0x1401, all);
    gl.BindFramebuffer(0x8CA8, (unsigned)was);
    gl.DeleteFramebuffers(1, &f);
    ID3D11DeviceContext_UpdateSubresource(g_dx.context, (ID3D11Resource*)g_linked[k].texture, 0, NULL, all, d.Width * 4,
                                          0);
    return TRUE;
}
static void* stand_in(const char* name) {
    static const struct { const char* name; void* f; } all[] = {
        { "wglDXOpenDeviceNV", (void*)i_open }, { "wglDXCloseDeviceNV", (void*)i_close },
        { "wglDXRegisterObjectNV", (void*)i_add }, { "wglDXUnregisterObjectNV", (void*)i_take_off },
        { "wglDXLockObjectsNV", (void*)i_lock }, { "wglDXUnlockObjectsNV", (void*)i_unlock } };
    for (int i = 0; i < 6; i++)
        if (!strcmp(all[i].name, name)) return all[i].f;
    return NULL;
}

/* ------------------------------------------------------------------ the headset's program */

static XrResult XRAPI_CALL f_nothing(void) { return XR_SUCCESS; }
static XrResult XRAPI_CALL f_needs(XrInstance i, XrSystemId s, DxNeeds* n) {
    (void)i, (void)s;
    n->card = g_card;
    n->least = D3D_FEATURE_LEVEL_11_0;
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_extensions(const char* l, uint32_t cap, uint32_t* n, XrExtensionProperties* p) {
    (void)l;
    *n = 2;
    if (cap) strcpy(p[0].extensionName, "XR_KHR_D3D11_enable"), strcpy(p[1].extensionName, "XR_KHR_opengl_enable");
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_instance(const XrInstanceCreateInfo* c, XrInstance* out) {
    NEED(c->enabledExtensionCount == 1 && !strcmp(c->enabledExtensionNames[0], "XR_KHR_D3D11_enable"));
    *out = (XrInstance)(uintptr_t)1;
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_system(XrInstance i, const XrSystemGetInfo* g, XrSystemId* s) {
    (void)i, (void)g;
    *s = 7;
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_session(XrInstance i, const XrSessionCreateInfo* s, XrSession* out) {
    (void)i;
    const BindDx* b = s->next;
    NEED(b && b->type == XR_TYPE_GRAPHICS_BINDING_D3D11_KHR && b->device);
    g_its_device = b->device;
    *out = (XrSession)(uintptr_t)2;
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_poll(XrInstance i, XrEventDataBuffer* e) {
    (void)i;
    if (g_states >= 1) return XR_EVENT_UNAVAILABLE;
    XrEventDataSessionStateChanged* c = (XrEventDataSessionStateChanged*)e;
    c->type = XR_TYPE_EVENT_DATA_SESSION_STATE_CHANGED;
    c->state = XR_SESSION_STATE_READY;
    g_states++;
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_space(XrSession s, const void* c, XrSpace* out) {
    (void)s, (void)c;
    *out = (XrSpace)(uintptr_t)3;
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_made(void* a, const void* c, uint64_t* out) {
    (void)a, (void)c;
    *out = 5;
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_kinds(XrSession s, uint32_t cap, uint32_t* n, XrReferenceSpaceType* k) {
    (void)s, (void)cap, (void)k;
    *n = 0;
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_sizes(XrInstance i, XrSystemId s, XrViewConfigurationType t, uint32_t cap, uint32_t* n,
                                   XrViewConfigurationView* v) {
    (void)i, (void)s, (void)t;
    *n = 2;
    for (uint32_t k = 0; k < cap; k++) {
        v[k].recommendedImageRectWidth = v[k].maxImageRectWidth = WIDE;
        v[k].recommendedImageRectHeight = v[k].maxImageRectHeight = HIGH;
    }
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_formats(XrSession s, uint32_t cap, uint32_t* n, int64_t* f) {
    (void)s;
    *n = 2;
    if (cap) f[0] = 28, f[1] = 29;
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_chain(XrSession s, const XrSwapchainCreateInfo* c, XrSwapchain* out) {
    (void)s;
    NEED(c->format == 29 && (c->usageFlags & XR_SWAPCHAIN_USAGE_TRANSFER_DST_BIT));
    D3D11_TEXTURE2D_DESC d;
    memset(&d, 0, sizeof d);
    d.Width = c->width;
    d.Height = c->height;
    d.MipLevels = d.ArraySize = d.SampleDesc.Count = 1;
    d.Format = DXGI_FORMAT_R8G8B8A8_TYPELESS;  /* (as OpenXR says it's made) */
    d.BindFlags = D3D11_BIND_RENDER_TARGET | D3D11_BIND_SHADER_RESOURCE;
    for (int i = 0; i < IMAGES; i++)
        NEED(SUCCEEDED(ID3D11Device_CreateTexture2D(g_its_device, &d, NULL, &g_its[g_chains_made][i])));
    *out = (XrSwapchain)(uintptr_t)(100 + g_chains_made++);
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_images(XrSwapchain s, uint32_t cap, uint32_t* n, XrSwapchainImageBaseHeader* b) {
    *n = IMAGES;
    for (uint32_t i = 0; i < cap; i++) {
        NEED(((DxImage*)b)[i].type == XR_TYPE_SWAPCHAIN_IMAGE_D3D11_KHR);
        ((DxImage*)b)[i].texture = g_its[(uintptr_t)s - 100][i];
    }
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_acquire(XrSwapchain s, const void* a, uint32_t* n) {
    (void)a;
    int e = (int)((uintptr_t)s - 100);
    *n = (uint32_t)(g_last_image[e] = g_next[e]);
    g_next[e] = (g_next[e] + 1) % IMAGES;
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_wait_frame(XrSession s, const void* w, XrFrameState* f) {
    (void)s, (void)w;
    f->predictedDisplayTime = 1000000000;
    f->predictedDisplayPeriod = 13888888;
    f->shouldRender = XR_TRUE;
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_views(XrSession s, const XrViewLocateInfo* l, XrViewState* st, uint32_t cap, uint32_t* n,
                                   XrView* v) {
    (void)s, (void)l;
    st->viewStateFlags = XR_VIEW_STATE_ORIENTATION_VALID_BIT;
    *n = 2;
    for (uint32_t k = 0; k < cap; k++) v[k].pose.orientation.w = 1;
    return XR_SUCCESS;
}
static XrResult XRAPI_CALL f_end(XrSession s, const XrFrameEndInfo* f) {
    (void)s;
    g_shown += (int)f->layerCount;
    return XR_SUCCESS;
}

static XrResult XRAPI_CALL proc(XrInstance i, const char* name, PFN_xrVoidFunction* out) {
    (void)i;
    static const struct { const char* name; void* f; } all[] = {
        { "xrGetD3D11GraphicsRequirementsKHR", (void*)f_needs }, { "xrCreateInstance", (void*)f_instance },
        { "xrEnumerateInstanceExtensionProperties", (void*)f_extensions }, { "xrGetSystem", (void*)f_system },
        { "xrCreateSession", (void*)f_session }, { "xrPollEvent", (void*)f_poll },
        { "xrCreateReferenceSpace", (void*)f_space }, { "xrCreateActionSpace", (void*)f_space },
        { "xrCreateActionSet", (void*)f_made }, { "xrCreateAction", (void*)f_made },
        { "xrStringToPath", (void*)f_made }, { "xrEnumerateReferenceSpaces", (void*)f_kinds },
        { "xrEnumerateViewConfigurationViews", (void*)f_sizes }, { "xrEnumerateSwapchainFormats", (void*)f_formats },
        { "xrCreateSwapchain", (void*)f_chain }, { "xrEnumerateSwapchainImages", (void*)f_images },
        { "xrAcquireSwapchainImage", (void*)f_acquire }, { "xrWaitFrame", (void*)f_wait_frame },
        { "xrLocateViews", (void*)f_views }, { "xrEndFrame", (void*)f_end } };
    *out = (PFN_xrVoidFunction)f_nothing;
    for (size_t k = 0; k < sizeof all / sizeof *all; k++)
        if (!strcmp(all[k].name, name)) *out = (PFN_xrVoidFunction)all[k].f;
    return XR_SUCCESS;
}
__declspec(dllexport) XrResult XRAPI_CALL agree(const XrNegotiateLoaderInfo* l, XrNegotiateRuntimeRequest* r) {
    (void)l;
    r->getInstanceProcAddr = proc;
    return XR_SUCCESS;
}

/* ------------------------------------------------------------------ */

static void pixel(ID3D11Texture2D* t, int w, int h, int x, int y, unsigned char* out) {
    ID3D11Texture2D* seen = dx_texture(w, h, 1, D3D11_CPU_ACCESS_READ, 0);
    D3D11_MAPPED_SUBRESOURCE m;
    memset(out, 0, 4);
    ID3D11DeviceContext_CopyResource(g_dx.context, (ID3D11Resource*)seen, (ID3D11Resource*)t);
    if (SUCCEEDED(ID3D11DeviceContext_Map(g_dx.context, (ID3D11Resource*)seen, 0, D3D11_MAP_READ, 0, &m))) {
        memcpy(out, (char*)m.pData + (size_t)y * m.RowPitch + (size_t)x * 4, 4);
        ID3D11DeviceContext_Unmap(g_dx.context, (ID3D11Resource*)seen, 0);
    }
    ID3D11Texture2D_Release(seen);
}

int main(int argc, char** argv) {
    g_way = argc > 1 ? atoi(argv[1]) : 0;
    if (g_way) SetEnvironmentVariableA("ANDOPY_XR_ACROSS", argv[1]);
    HWND w = CreateWindowA("STATIC", "test", WS_POPUP, 0, 0, 64, 64, NULL, NULL, NULL, NULL);
    HDC dc = GetDC(w);
    PIXELFORMATDESCRIPTOR p = { sizeof p, 1, PFD_DRAW_TO_WINDOW | PFD_SUPPORT_OPENGL, PFD_TYPE_RGBA, 32 };
    SetPixelFormat(dc, ChoosePixelFormat(dc, &p), &p);
    NEED(wglMakeCurrent(dc, wglCreateContext(dc)));
    IDXGIFactory1* factory = NULL;
    IDXGIAdapter1* card = NULL;
    DXGI_ADAPTER_DESC1 about;
    CreateDXGIFactory1(&DX_FACTORY1, (void**)&factory);
    if (!factory || FAILED(IDXGIFactory1_EnumAdapters1(factory, 0, &card))) return printf("no Direct3D\n"), 2;
    IDXGIAdapter1_GetDesc1(card, &about);
    g_card = about.AdapterLuid;
    char self[MAX_PATH];
    GetModuleFileNameA(NULL, self, sizeof self);
    axr_way(1);
    if (axr_open(self, "agree", "test") || axr_start(1, 0, 0)) return printf("FAIL %s\n", axr_error()), 1;
    int want = g_way ? g_way : DX_MEMORY;
    NEED(g_dx.way == want && g_srgb);
    NEED(!axr_panel_start(FLAT, TALL) && !axr_panel_start(FLAT, TALL) && g_chains_made == EYES + 1);
    gl.Enable(0x0C11);
    gl.Scissor(1, 2, 3, 4);
    AxrFrame f;
    for (int n = 0; n < 5; n++) {
        float part = n < 3 ? 1.0f : 0.5f;
        axr_part(part);
        NEED(!axr_frame(&f) && f.draw);
        for (int e = 0; e <= EYES; e++) {
            int panel = e == EYES, which = panel ? QUAD : e, w = panel ? FLAT : WIDE, h = panel ? TALL : HIGH;
            int wide = panel ? FLAT : part_of(WIDE), high = panel ? TALL : part_of(HIGH);
            unsigned t = axr_take(which), b;
            NEED(t);
            /* the colour goes in as it is: a grey that sRGB would change, another at the top, and each frame its own */
            const float low[] = { 0.5f, 0.25f, (float)(e == 1), 1 }, top[] = { 0.0f, (float)n * 0.2f, 1, 1 };
            gl.GenFramebuffers(1, &b);
            gl.BindFramebuffer(0x8D40, b);
            gl.FramebufferTexture2D(0x8D40, 0x8CE0, 0x0DE1, t, 0);
            gl.Disable(0x8DB9);
            gl.Scissor(0, 0, wide, high);
            gl.ClearBufferfv(0x1800, 0, low);
            gl.Scissor(0, high - 20, wide, 20);
            gl.ClearBufferfv(0x1800, 0, top);
            gl.Scissor(1, 2, 3, 4);
            axr_give(which);
            int bound = 0, box[4];
            gl.GetIntegerv(0x8CA6, &bound);
            gl.GetIntegerv(0x0C10, box);
            NEED(bound == (int)b && box[0] == 1 && box[3] == 4 && gl.IsEnabled(0x0C11));
            gl.DeleteFramebuffers(1, &b);
            unsigned char up[4], down[4];
            pixel(g_its[e][g_last_image[e]], w, h, wide / 2, 10, up);
            pixel(g_its[e][g_last_image[e]], w, h, wide / 2, high - 10, down);
            int is = up[0] < 3 && abs(up[1] - n * 51) < 3 && up[2] == 255 && abs(down[0] - 127) < 3 &&
                     abs(down[1] - 64) < 3 && down[2] == (e == 1) * 255;
            if (!is) printf("frame %d eye %d: top %d %d %d, bottom %d %d %d\n", n, e, up[0], up[1], up[2], down[0],
                            down[1], down[2]);
            NEED(is);
        }
        const float at[7] = { 0, 0, -2, 0, 0, 0, 1 };
        axr_panel(at, 2, 1.5f);
        NEED(!axr_show(0.1f, 100));
    }
    NEED(g_shown == 10 && !gl.GetError());
    printf("%s, way %d\n", axr_by(), g_dx.way);
    axr_close();
    NEED(!g_dx.device && !g_links && !gl.GetError());
    printf(g_wrong ? "%d wrong\n" : "fine\n", g_wrong);
    return g_wrong != 0;
}
