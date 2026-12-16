# stb (vendored)

From https://github.com/nothings/stb by Sean Barrett, under its dual licence: public domain (Unlicense) or
MIT, at the user's choice (the text is at the end of each header). Part of Andopy's own native libraries,
like miniaudio.

- `stb_voxel_render.h`: meshing and shaders for block worlds (`andopy_voxel.c`, `andopy_voxel_model.c`).
  Patched for Andopy; the changes are listed in its version history under "andopy (vendored copy)".
- `stb_perlin.h`: noise for terrain generation.
- `stb_image.h`: image decoding (`andopy_voxel.load_image`).
