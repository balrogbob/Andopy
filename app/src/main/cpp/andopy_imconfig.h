// Dear ImGui configuration for Andopy (used by every Dear ImGui source file, through IMGUI_USER_CONFIG).
#pragma once

// A failed check must not abort the app: it is recorded, and Python raises it after the frame.
#ifdef __cplusplus
extern "C"
#endif
void andopy_imgui_assert(const char* expr, const char* file, int line);
#define IM_ASSERT(_EXPR) do { if (!(_EXPR)) andopy_imgui_assert(#_EXPR, __FILE__, __LINE__); } while (0)

#define IMGUI_DISABLE_OBSOLETE_FUNCTIONS
// Andopy for PC builds with ANDOPY_DESKTOP_GL: desktop OpenGL through Dear ImGui's own loader (which
// still recognises an OpenGL ES 3 context at run time).
#ifndef ANDOPY_DESKTOP_GL
#define IMGUI_IMPL_OPENGL_ES3
#endif
