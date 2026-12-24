// Andopy's Dear ImGui library: Dear ImGui (docking branch) with cimgui's C API, the OpenGL ES 3
// renderer, and a few helpers for Python (andopy_gui/imgui), which loads it with ctypes.
// Python feeds input and drives frames; the renderer draws into the current GL view.

#include <stddef.h>
#include <stdio.h>
#include <string.h>

#include "imgui/imgui.h"
#include "imgui/backends/imgui_impl_opengl3.h"

#ifdef __ANDROID__
#include <android/log.h>
#endif

#ifdef _WIN32
#define AIM_API extern "C" __declspec(dllexport)
#else
#define AIM_API extern "C" __attribute__((visibility("default")))
#endif

static char g_assert[512];
static int g_assert_count;

extern "C" void andopy_imgui_assert(const char* expr, const char* file, int line) {
    const char* base = strrchr(file, '/');
    if (g_assert_count++ == 0)
        snprintf(g_assert, sizeof g_assert, "%s (%s:%d)", expr, base ? base + 1 : file, line);
#ifdef __ANDROID__
    __android_log_print(ANDROID_LOG_WARN, "AndopyImGui", "check failed: %s (%s:%d)", expr, file, line);
#endif
}

// The first failed check since the last call, or NULL; clears it.
AIM_API const char* aim_take_assert(void) {
    static char taken[512];
    if (g_assert_count == 0) return NULL;
    memcpy(taken, g_assert, sizeof taken);
    g_assert_count = 0;
    return taken;
}

AIM_API int aim_renderer_init(void) { return ImGui_ImplOpenGL3_Init("#version 300 es") ? 1 : 0; }
// With the shader version of the context running: "#version 330 core" etc. on a PC (Andopy for PC).
AIM_API int aim_renderer_init_glsl(const char* glsl) { return ImGui_ImplOpenGL3_Init(glsl) ? 1 : 0; }
AIM_API void aim_renderer_new_frame(void) { ImGui_ImplOpenGL3_NewFrame(); }
AIM_API void aim_renderer_draw(void) { ImGui_ImplOpenGL3_RenderDrawData(ImGui::GetDrawData()); }
AIM_API void aim_renderer_shutdown(void) { ImGui_ImplOpenGL3_Shutdown(); }

AIM_API ImGuiContext* aim_create_context(void) {
    IMGUI_CHECKVERSION();
    return ImGui::CreateContext();
}
AIM_API void aim_destroy_context(ImGuiContext* ctx) { ImGui::DestroyContext(ctx); }

// Struct layout, so tests can check that Python's mirrors of the structs match.
struct AimStruct { const char* name; size_t size; };
struct AimField { const char* st; const char* field; size_t offset; };
#pragma GCC diagnostic ignored "-Winvalid-offsetof"
#include "imgui/imgui_internal.h"
typedef ImSmallStack_<ImDrawFlags, 3> ImSmallStack__ImDrawFlags__3;
#include "andopy_imgui_layout.inc"

AIM_API long aim_struct_size(const char* name) {
    for (const AimStruct& s : aim_structs)
        if (strcmp(s.name, name) == 0) return (long)s.size;
    return -1;
}

AIM_API int aim_field_count(void) { return (int)(sizeof aim_fields / sizeof aim_fields[0]); }

AIM_API const char* aim_field(int i, long* offset, const char** st) {
    if (i < 0 || i >= aim_field_count()) return NULL;
    *offset = (long)aim_fields[i].offset;
    *st = aim_fields[i].st;
    return aim_fields[i].field;
}

// Whether a touch at (x, y) (pixels) belongs to Dear ImGui: it lands on one of its windows (as they
// were last frame), or a popup is open (a tap elsewhere must reach it, to close it).
AIM_API int aim_hit_test(float x, float y) {
    ImGuiContext* ctx = ImGui::GetCurrentContext();
    if (ctx == NULL) return 0;
    if (ctx->OpenPopupStack.Size > 0) return 1;
    ImGuiWindow* hovered = NULL;
    ImGuiWindow* under_moving = NULL;
    ImGui::FindHoveredWindowEx(ImVec2(x, y), false, &hovered, &under_moving);
    return hovered != NULL;
}

// Whether the item a gamepad (or the keys) has chosen was on the screen in the last frame: a window whose
// contents changed (a title giving way to a list of levels) can leave the choice on one that's gone. Ask before
// NewFrame.
static ImGuiID nav_was = 0;

AIM_API int aim_nav_alive(void) {
    ImGuiContext* ctx = ImGui::GetCurrentContext();
    nav_was = ctx != NULL ? ctx->NavId : 0;
    return ctx != NULL && ctx->NavId != 0 && ctx->NavIdIsAlive;
}

// Chooses the front window's first item (as its items come, this frame), unless NewFrame has just chosen one (a
// window's default). Call after NewFrame, when aim_nav_alive() said 0 before it.
AIM_API void aim_nav_first(void) {
    ImGuiContext* ctx = ImGui::GetCurrentContext();
    if (ctx != NULL && ctx->NavWindow != NULL && ctx->NavId == nav_was && ctx->ActiveId == 0 && !ctx->NavInitRequest)
        ImGui::NavInitWindow(ctx->NavWindow, true);
}
