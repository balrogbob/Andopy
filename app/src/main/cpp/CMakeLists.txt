cmake_minimum_required(VERSION 3.22.1)
project(andopy_native C CXX)

# Andopy's audio library: miniaudio (plus stb_vorbis for Ogg) behind a small C API that Python
# loads with ctypes (see andopy_audio.c and app/src/main/python/andopy_audio.py).
add_library(andopy_audio SHARED andopy_audio.c)
# Always optimized: debug builds would otherwise mix audio unoptimized. -w: the vendored code is noisy.
target_compile_options(andopy_audio PRIVATE -O2 -w -fvisibility=hidden)
target_link_libraries(andopy_audio log m dl)

# Andopy's OpenGL ES library: an EGL context for Python and the surfaces of GL views (andopy_gl.c,
# app/src/main/python/andopy_gui/gl). Python calls OpenGL ES itself, through the system's libGLESv3.
add_library(andopy_gl SHARED andopy_gl.c)
target_compile_options(andopy_gl PRIVATE -O2 -Wall -fvisibility=hidden)
target_link_libraries(andopy_gl EGL android log)

# Dear ImGui (docking branch, vendored in imgui/) with cimgui's C API and the OpenGL ES 3 renderer,
# plus Andopy's helpers (andopy_imgui.cpp). Python's andopy_gui.imgui loads it with ctypes.
add_library(andopy_imgui SHARED
    andopy_imgui.cpp
    cimgui/cimgui.cpp
    imgui/imgui.cpp imgui/imgui_draw.cpp imgui/imgui_tables.cpp imgui/imgui_widgets.cpp imgui/imgui_demo.cpp
    imgui/backends/imgui_impl_opengl3.cpp)
target_include_directories(andopy_imgui PRIVATE ${CMAKE_CURRENT_SOURCE_DIR} ${CMAKE_CURRENT_SOURCE_DIR}/imgui)
target_compile_definitions(andopy_imgui PRIVATE "IMGUI_USER_CONFIG=\"andopy_imconfig.h\"")
target_compile_options(andopy_imgui PRIVATE -O2 -w -fvisibility=hidden)
target_link_libraries(andopy_imgui GLESv3 log)

# Andopy's voxel library: block worlds (storage, terrain, light, finite fluids, rays, collision) and their meshes,
# made by stb_voxel_render (stb/, public domain, with stb_perlin and stb_image). Python's andopy_voxel loads it
# with ctypes and draws the meshes with OpenGL ES itself, so this needs no GL. andopy_draw.c (draw batching for
# andopy_gui.gl.batch) calls GL through function addresses Python hands it; andopy_surface.c is surface weather
# (snow, ice, glaze, grip) for andopy_surface; andopy_belts.c steps procibattle.factory's conveyor belts.
# andopy_texel.c turns captured cube probes into texel-splat quads and casts rays (BVH) for andopy_texel.
add_library(andopy_voxel SHARED andopy_voxel.c andopy_voxel_model.c andopy_draw.c andopy_surface.c andopy_belts.c
            andopy_texel.c)
target_include_directories(andopy_voxel PRIVATE ${CMAKE_CURRENT_SOURCE_DIR})
target_compile_options(andopy_voxel PRIVATE -O2 -w -fvisibility=hidden)
target_link_libraries(andopy_voxel m)
