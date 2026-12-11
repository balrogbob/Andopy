cmake_minimum_required(VERSION 3.22.1)
project(andopy_audio C)

# Andopy's audio library: miniaudio (plus stb_vorbis for Ogg) behind a small C API that Python
# loads with ctypes (see andopy_audio.c and app/src/main/python/andopy_audio.py).
add_library(andopy_audio SHARED andopy_audio.c)
# Always optimized: debug builds would otherwise mix audio unoptimized. -w: the vendored code is noisy.
target_compile_options(andopy_audio PRIVATE -O2 -w -fvisibility=hidden)
target_link_libraries(andopy_audio log m dl)
