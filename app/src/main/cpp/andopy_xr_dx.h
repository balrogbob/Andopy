/*
 * The headset's pictures by way of Direct3D 11, for andopy_xr.c on Windows. A headset's program hands its pictures to
 * OpenGL with GL_EXT_memory_object_win32, which some drivers haven't got working (Intel's Arc for one). So here the
 * session is a Direct3D 11 one: the game draws an eye into an OpenGL texture as ever, and axr_give() takes it across,
 * upside down (Direct3D's pictures begin at the top), into the headset's.
 *
 * It goes across one of three ways, the first that's seen to work when the session starts: WGL_NV_DX_interop2 with a
 * plain texture, the same with a shared one (both stay in the graphics card), or through the computer's memory, which
 * any driver can do but takes longer.
 */
#define COBJMACROS
#include <d3d11.h>
#include <dxgi.h>
#undef small  /* (Windows' headers have these for something) */
#undef near
#undef far

typedef struct { XrStructureType type; const void* next; ID3D11Device* device; } BindDx;
typedef struct { XrStructureType type; void* next; ID3D11Texture2D* texture; } DxImage;
typedef struct { XrStructureType type; void* next; LUID card; D3D_FEATURE_LEVEL least; } DxNeeds;
typedef XrResult(XRAPI_PTR* GetDxNeeds)(XrInstance, XrSystemId, DxNeeds*);

/* (so that dxguid.lib isn't needed) */
static const GUID DX_FACTORY1 = { 0x770aae78, 0xf26f, 0x4dba, { 0xa8, 0x29, 0x25, 0x3c, 0x83, 0xd1, 0xb3, 0x87 } };

#define GL_FUNCTIONS(X) \
    X(void, GenTextures, (int, unsigned*)) X(void, DeleteTextures, (int, const unsigned*)) \
    X(void, BindTexture, (unsigned, unsigned)) X(void, TexParameteri, (unsigned, unsigned, int)) \
    X(void, TexStorage2D, (unsigned, int, unsigned, int, int)) \
    X(void, TextureView, (unsigned, unsigned, unsigned, unsigned, unsigned, unsigned, unsigned, unsigned)) \
    X(void, GenFramebuffers, (int, unsigned*)) X(void, DeleteFramebuffers, (int, const unsigned*)) \
    X(void, BindFramebuffer, (unsigned, unsigned)) X(unsigned, CheckFramebufferStatus, (unsigned)) \
    X(void, FramebufferTexture2D, (unsigned, unsigned, unsigned, unsigned, int)) \
    X(void, BlitFramebuffer, (int, int, int, int, int, int, int, int, unsigned, unsigned)) \
    X(void, GenBuffers, (int, unsigned*)) X(void, DeleteBuffers, (int, const unsigned*)) \
    X(void, BindBuffer, (unsigned, unsigned)) X(void, BufferData, (unsigned, intptr_t, const void*, unsigned)) \
    X(void*, MapBufferRange, (unsigned, intptr_t, intptr_t, unsigned)) X(unsigned char, UnmapBuffer, (unsigned)) \
    X(void, ReadPixels, (int, int, int, int, unsigned, unsigned, void*)) X(void, PixelStorei, (unsigned, int)) \
    X(void, GetIntegerv, (unsigned, int*)) X(unsigned char, IsEnabled, (unsigned)) X(void, Enable, (unsigned)) \
    X(void, Disable, (unsigned)) X(void, Scissor, (int, int, int, int)) \
    X(void, ClearBufferfv, (unsigned, int, const float*)) X(unsigned, GetError, (void))

#define GL_DECLARE(result, name, takes) result(WINAPI* name) takes;
static struct { GL_FUNCTIONS(GL_DECLARE) } gl;

static struct {
    HANDLE(WINAPI* open)(void*);
    BOOL(WINAPI* close)(HANDLE);
    HANDLE(WINAPI* add)(HANDLE, void*, unsigned, unsigned, unsigned);
    BOOL(WINAPI* take_off)(HANDLE, HANDLE);
    BOOL(WINAPI* lock)(HANDLE, int, HANDLE*);
    BOOL(WINAPI* unlock)(HANDLE, int, HANDLE*);
} wgl;

enum { DX_PLAIN = 1, DX_SHARED = 2, DX_MEMORY = 3 };

typedef struct {
    unsigned drawn, raw, from;         /* the game's texture; the same seen as plain bytes; a framebuffer to read it */
    unsigned over, to;                 /* the Direct3D one, in OpenGL, and a framebuffer to write it */
    unsigned buffer;                   /* for the way through memory */
    HANDLE shared;
    ID3D11Texture2D* across;           /* what's copied into the headset's picture */
    ID3D11Texture2D* images[MAX_IMAGES];
    uint32_t image;
} DxEye;

static struct {
    ID3D11Device* device;
    ID3D11DeviceContext* context;
    HANDLE link;
    int way;
    DxEye eye[EYES + 1];               /* (the last is the panel's) */
} g_dx;
#define DX_SLOT(chain) ((chain) == QUAD ? EYES : (chain))

/* What OpenGL had bound, for putting it back. */
typedef struct {
    int texture, read, draw, pack, row, align, skip_rows, skip_pixels, scissor[4];
    unsigned char cut;
} Bindings;

static void* gl_function(const char* name) {
    static void*(WINAPI* get)(const char*);
    if (!get) get = (void*(WINAPI*)(const char*))gl_symbol("wglGetProcAddress");
    void* f = get ? get(name) : NULL;
#ifdef AXR_TEST_FUNCTION
    if (AXR_TEST_FUNCTION(name)) return AXR_TEST_FUNCTION(name);
#endif
    if (f == NULL || (uintptr_t)f <= 3 || f == (void*)-1) f = gl_symbol(name);  /* (1.1's are in the library itself) */
    return f;
}

static int gl_functions(void) {
    int missing = 0;
#define GL_FIND(result, name, takes) \
    if (!(gl.name = (result(WINAPI*) takes)gl_function("gl" #name))) missing++;
    GL_FUNCTIONS(GL_FIND)
    *(void**)&wgl.open = gl_function("wglDXOpenDeviceNV");
    *(void**)&wgl.close = gl_function("wglDXCloseDeviceNV");
    *(void**)&wgl.add = gl_function("wglDXRegisterObjectNV");
    *(void**)&wgl.take_off = gl_function("wglDXUnregisterObjectNV");
    *(void**)&wgl.lock = gl_function("wglDXLockObjectsNV");
    *(void**)&wgl.unlock = gl_function("wglDXUnlockObjectsNV");
    return !missing;
}

static void remember(Bindings* b) {
    gl.GetIntegerv(0x8069, &b->texture);      /* GL_TEXTURE_BINDING_2D */
    gl.GetIntegerv(0x8CAA, &b->read);         /* GL_READ_FRAMEBUFFER_BINDING, GL_DRAW_FRAMEBUFFER_BINDING */
    gl.GetIntegerv(0x8CA6, &b->draw);
    gl.GetIntegerv(0x88ED, &b->pack);         /* GL_PIXEL_PACK_BUFFER_BINDING */
    gl.GetIntegerv(0x0D02, &b->row);          /* GL_PACK_ROW_LENGTH, _SKIP_ROWS, _SKIP_PIXELS, _ALIGNMENT */
    gl.GetIntegerv(0x0D03, &b->skip_rows);
    gl.GetIntegerv(0x0D04, &b->skip_pixels);
    gl.GetIntegerv(0x0D05, &b->align);
    gl.GetIntegerv(0x0C10, b->scissor);       /* GL_SCISSOR_BOX, GL_SCISSOR_TEST */
    b->cut = gl.IsEnabled(0x0C11);
    gl.Disable(0x0C11);
}

static void restore(const Bindings* b) {
    gl.BindTexture(0x0DE1, (unsigned)b->texture);
    gl.BindFramebuffer(0x8CA8, (unsigned)b->read);
    gl.BindFramebuffer(0x8CA9, (unsigned)b->draw);
    gl.BindBuffer(0x88EB, (unsigned)b->pack);
    gl.PixelStorei(0x0D02, b->row);
    gl.PixelStorei(0x0D03, b->skip_rows);
    gl.PixelStorei(0x0D04, b->skip_pixels);
    gl.PixelStorei(0x0D05, b->align);
    gl.Scissor(b->scissor[0], b->scissor[1], b->scissor[2], b->scissor[3]);
    if (b->cut) gl.Enable(0x0C11);
}

/* A Direct3D 11 device on the graphics card the headset's on. */
static int dx_device(LUID card, D3D_FEATURE_LEVEL least) {
    typedef HRESULT(WINAPI* MakeFactory)(const GUID*, void**);
    MakeFactory make = (MakeFactory)symbol(open_library("dxgi.dll"), "CreateDXGIFactory1");
    PFN_D3D11_CREATE_DEVICE create = (PFN_D3D11_CREATE_DEVICE)symbol(open_library("d3d11.dll"), "D3D11CreateDevice");
    IDXGIFactory1* factory = NULL;
    if (!make || !create || FAILED(make(&DX_FACTORY1, (void**)&factory))) return 0;
    IDXGIAdapter1 *adapter = NULL, *found = NULL;
    for (UINT i = 0; !found && IDXGIFactory1_EnumAdapters1(factory, i, &adapter) == S_OK; i++) {
        DXGI_ADAPTER_DESC1 about;
        if (SUCCEEDED(IDXGIAdapter1_GetDesc1(adapter, &about)) && !memcmp(&about.AdapterLuid, &card, sizeof card))
            found = adapter;
        else
            IDXGIAdapter1_Release(adapter);
    }
    IDXGIFactory1_Release(factory);
    if (!found) return 0;
    const D3D_FEATURE_LEVEL levels[] = { D3D_FEATURE_LEVEL_11_1, D3D_FEATURE_LEVEL_11_0 };
    HRESULT r = E_INVALIDARG;
    for (int k = 0; k < 2 && FAILED(r); k++)     /* (Windows 7 doesn't know 11.1) */
        r = create((IDXGIAdapter*)found, D3D_DRIVER_TYPE_UNKNOWN, NULL, D3D11_CREATE_DEVICE_BGRA_SUPPORT, levels + k,
                   (UINT)(2 - k), D3D11_SDK_VERSION, &g_dx.device, NULL, &g_dx.context);
    IDXGIAdapter1_Release(found);
    return SUCCEEDED(r) && ID3D11Device_GetFeatureLevel(g_dx.device) >= least;
}

static ID3D11Texture2D* dx_texture(int wide, int high, int staging, UINT access, UINT misc) {
    D3D11_TEXTURE2D_DESC d;
    memset(&d, 0, sizeof d);
    d.Width = (UINT)wide;
    d.Height = (UINT)high;
    d.MipLevels = d.ArraySize = d.SampleDesc.Count = 1;
    d.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
    d.Usage = staging ? D3D11_USAGE_STAGING : D3D11_USAGE_DEFAULT;
    d.BindFlags = staging ? 0 : D3D11_BIND_RENDER_TARGET | D3D11_BIND_SHADER_RESOURCE;
    d.CPUAccessFlags = access;
    d.MiscFlags = misc;
    ID3D11Texture2D* t = NULL;
    return SUCCEEDED(ID3D11Device_CreateTexture2D(g_dx.device, &d, NULL, &t)) ? t : NULL;
}

/* Takes the lower left w by h of an eye's picture across, to the upper left of its Direct3D one. */
static int dx_across(DxEye* e, int w, int h) {
    int fine = 1;
    Bindings had;
    remember(&had);
    gl.BindFramebuffer(0x8CA8, e->from);
    if (g_dx.way != DX_MEMORY) {
        fine = wgl.lock(g_dx.link, 1, &e->shared);
        if (fine) {
            gl.BindFramebuffer(0x8CA9, e->to);
            gl.BlitFramebuffer(0, 0, w, h, 0, h, w, 0, 0x4000, 0x2600);  /* GL_COLOR_BUFFER_BIT, GL_NEAREST */
            fine = wgl.unlock(g_dx.link, 1, &e->shared);
        }
    } else {
        size_t row = (size_t)w * 4;
        D3D11_MAPPED_SUBRESOURCE there;
        gl.BindBuffer(0x88EB, e->buffer);                                /* GL_PIXEL_PACK_BUFFER */
        gl.PixelStorei(0x0D02, 0);
        gl.PixelStorei(0x0D03, 0);
        gl.PixelStorei(0x0D04, 0);
        gl.PixelStorei(0x0D05, 4);
        gl.ReadPixels(0, 0, w, h, 0x1908, 0x1401, NULL);                 /* GL_RGBA, GL_UNSIGNED_BYTE */
        const char* here = gl.MapBufferRange(0x88EB, 0, (intptr_t)(row * (size_t)h), 1);  /* GL_MAP_READ_BIT */
        fine = here && SUCCEEDED(ID3D11DeviceContext_Map(g_dx.context, (ID3D11Resource*)e->across, 0, D3D11_MAP_WRITE,
                                                         0, &there));
        if (fine) {
            for (int y = 0; y < h; y++)
                memcpy((char*)there.pData + (size_t)y * there.RowPitch, here + (size_t)(h - 1 - y) * row, row);
            ID3D11DeviceContext_Unmap(g_dx.context, (ID3D11Resource*)e->across, 0);
        }
        if (here) gl.UnmapBuffer(0x88EB);
    }
    restore(&had);
    return fine;
}

static void dx_unlink(DxEye* e) {
    if (e->shared) wgl.take_off(g_dx.link, e->shared);
    if (e->to) gl.DeleteFramebuffers(1, &e->to);
    if (e->over) gl.DeleteTextures(1, &e->over);
    if (e->buffer) gl.DeleteBuffers(1, &e->buffer);
    if (e->across) ID3D11Texture2D_Release(e->across);
    e->shared = NULL;
    e->across = NULL;
    e->to = e->over = e->buffer = 0;
}

/* Makes what an eye's picture goes across by, in the way that g_dx.way says. */
static int dx_link(DxEye* e, int wide, int high) {
    int fine = 0;
    Bindings had;
    remember(&had);
    if (g_dx.way == DX_MEMORY) {
        e->across = dx_texture(wide, high, 1, D3D11_CPU_ACCESS_READ | D3D11_CPU_ACCESS_WRITE, 0);
        gl.GenBuffers(1, &e->buffer);
        gl.BindBuffer(0x88EB, e->buffer);
        gl.BufferData(0x88EB, (intptr_t)wide * high * 4, NULL, 0x88E1);  /* GL_STREAM_READ */
        fine = e->across != NULL;
    } else if (g_dx.link) {
        e->across = dx_texture(wide, high, 0, 0, g_dx.way == DX_SHARED ? D3D11_RESOURCE_MISC_SHARED : 0);
        gl.GenTextures(1, &e->over);
        if (e->across)
            e->shared = wgl.add(g_dx.link, e->across, e->over, 0x0DE1, 2);  /* WGL_ACCESS_WRITE_DISCARD_NV */
        if (e->shared && wgl.lock(g_dx.link, 1, &e->shared)) {
            gl.GenFramebuffers(1, &e->to);
            gl.BindFramebuffer(0x8CA9, e->to);
            gl.FramebufferTexture2D(0x8CA9, 0x8CE0, 0x0DE1, e->over, 0);
            fine = gl.CheckFramebufferStatus(0x8CA9) == 0x8CD5;
            fine = wgl.unlock(g_dx.link, 1, &e->shared) && fine;
        }
    }
    restore(&had);
    return fine;
}

/* Whether a picture that's half red and half blue comes across as it should: some drivers say yes and give black. */
static int dx_proves(DxEye* e, int wide, int high) {
    const float red[] = { 1, 0, 0, 1 }, blue[] = { 0, 0, 1, 1 };
    Bindings had;
    remember(&had);
    gl.BindFramebuffer(0x8CA9, e->from);
    gl.ClearBufferfv(0x1800, 0, red);                 /* GL_COLOR */
    gl.Enable(0x0C11);
    gl.Scissor(0, 0, wide, high / 2);                 /* (the lower half) */
    gl.ClearBufferfv(0x1800, 0, blue);
    gl.Disable(0x0C11);
    restore(&had);
    if (!dx_across(e, wide, high)) return 0;
    ID3D11Texture2D* seen = dx_texture(wide, high, 1, D3D11_CPU_ACCESS_READ, 0);
    if (!seen) return 0;
    D3D11_MAPPED_SUBRESOURCE there;
    int fine = 0;
    ID3D11DeviceContext_CopyResource(g_dx.context, (ID3D11Resource*)seen, (ID3D11Resource*)e->across);
    if (SUCCEEDED(ID3D11DeviceContext_Map(g_dx.context, (ID3D11Resource*)seen, 0, D3D11_MAP_READ, 0, &there))) {
        const unsigned char* top = there.pData;
        top += (size_t)(high / 4) * there.RowPitch + (size_t)(wide / 2) * 4;
        const unsigned char* low = top + (size_t)(high / 2) * there.RowPitch;
        fine = top[0] > 250 && top[2] < 5 && low[0] < 5 && low[2] > 250;
        ID3D11DeviceContext_Unmap(g_dx.context, (ID3D11Resource*)seen, 0);
    }
    ID3D11Texture2D_Release(seen);
    return fine;
}

/* What the game draws into, wide by high. */
static int dx_drawn(DxEye* e, int wide, int high) {
    Bindings had;
    remember(&had);
    gl.GenTextures(1, &e->drawn);
    gl.BindTexture(0x0DE1, e->drawn);
    gl.TexStorage2D(0x0DE1, 1, g_srgb ? 0x8C43 : 0x8058, wide, high);
    gl.TexParameteri(0x0DE1, 0x2801, 0x2601);                           /* GL_TEXTURE_MIN_FILTER, GL_LINEAR */
    gl.GenTextures(1, &e->raw);
    gl.TextureView(e->raw, 0x0DE1, e->drawn, 0x8058, 0, 1, 0, 1);
    gl.GenFramebuffers(1, &e->from);
    gl.BindFramebuffer(0x8CA8, e->from);
    gl.FramebufferTexture2D(0x8CA8, 0x8CE0, 0x0DE1, e->raw, 0);
    int fine = gl.CheckFramebufferStatus(0x8CA8) == 0x8CD5;
    restore(&had);
    return fine;
}

static void dx_undrawn(DxEye* e) {
    if (e->from) gl.DeleteFramebuffers(1, &e->from);
    if (e->raw) gl.DeleteTextures(1, &e->raw);
    if (e->drawn) gl.DeleteTextures(1, &e->drawn);
    e->from = e->raw = e->drawn = 0;
}

/* The same for the panel, by the way that the eyes' go. */
static int dx_panel(int wide, int high) {
    DxEye* e = &g_dx.eye[EYES];
    dx_unlink(e);
    dx_undrawn(e);
    int fine = dx_drawn(e, wide, high) && dx_link(e, wide, high) && dx_proves(e, wide, high);
    clear_errors();
    return fine;
}

/* The game's textures, and the quickest way across that works. */
static int dx_ready(void) {
    char only[8] = "";
    GetEnvironmentVariableA("ANDOPY_XR_ACROSS", only, sizeof only);     /* 1, 2 or 3: that way and no other */
    for (int k = 0; k < EYES; k++)
        if (!dx_drawn(&g_dx.eye[k], g_wide[k], g_high[k])) return 0;
    if (wgl.open && wgl.add && wgl.take_off && wgl.lock && wgl.unlock && wgl.close) g_dx.link = wgl.open(g_dx.device);
    for (g_dx.way = DX_PLAIN; g_dx.way <= DX_MEMORY; g_dx.way++) {
        if (only[0] && atoi(only) != g_dx.way) continue;
        int fine = 1;
        for (int k = 0; k < EYES && fine; k++)
            fine = dx_link(&g_dx.eye[k], g_wide[k], g_high[k]) && dx_proves(&g_dx.eye[k], g_wide[k], g_high[k]);
        clear_errors();
        if (fine) return 1;
        for (int k = 0; k < EYES; k++) dx_unlink(&g_dx.eye[k]);
    }
    return 0;
}

/* An eye's picture, w by h of it, into the headset's. */
static void dx_give(int eye, int w, int h) {
    DxEye* e = &g_dx.eye[eye];
    if (!dx_across(e, w, h)) return;
    D3D11_BOX part = { 0, 0, 0, (UINT)w, (UINT)h, 1 };
    ID3D11DeviceContext_CopySubresourceRegion(g_dx.context, (ID3D11Resource*)e->images[e->image], 0, 0, 0, 0,
                                              (ID3D11Resource*)e->across, 0, &part);
}

static void dx_end(void) {
    for (int k = 0; k <= EYES && gl.DeleteTextures; k++) {
        dx_unlink(&g_dx.eye[k]);
        dx_undrawn(&g_dx.eye[k]);
    }
    if (g_dx.link) wgl.close(g_dx.link);
    if (g_dx.context) ID3D11DeviceContext_Release(g_dx.context);
    if (g_dx.device) ID3D11Device_Release(g_dx.device);
    memset(&g_dx, 0, sizeof g_dx);
}
