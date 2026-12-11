cmake_minimum_required(VERSION 3.22.1)
project(andopy_native C)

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
