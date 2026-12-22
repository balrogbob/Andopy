/*
 * Andopy's voxel library, part two: small coloured voxel models (items, mobs, anything voxelized by
 * procibattle) meshed by stb_voxel_render in mode 20 (24-bit colour per voxel, no textures), with ambient
 * occlusion from the voxels round each corner. A second copy of stb_voxel_render, private to this file, so
 * that it can run in another mode than the world's (andopy_voxel.c).
 *
 * A model goes in as a dense RGBA grid with one empty voxel of padding on every side, laid out as
 * stb_voxel_render reads it: [x][z][y], y (up) fastest. Alpha 0 is empty.
 */

#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#define STB_VOXEL_RENDER_IMPLEMENTATION
#define STB_VOXEL_RENDER_STATIC
#define STBVOX_CONFIG_MODE 20
#define STBVOX_CONFIG_GLES3
#define STBVOX_CONFIG_FOG_SMOOTHSTEP
#include "stb/stb_voxel_render.h"

#ifdef _WIN32
#define VX_API __declspec(dllexport)
#else
#define VX_API __attribute__((visibility("default")))
#endif

#define QUAD_BYTES 32

typedef struct {
    stbvox_mesh_maker mm;
    uint8_t *data;
    size_t len, cap;
    int quads;
    float transform[3][3];
} vxm_mesher;

VX_API vxm_mesher *vxm_new(void) { return (vxm_mesher *)calloc(1, sizeof(vxm_mesher)); }

VX_API void vxm_free(vxm_mesher *m) {
    if (!m) return;
    free(m->data);
    free(m);
}

/* Meshes a grid of nx * ny * nz voxels (ny up; each at most 125) given as rgba[(x * nz + z) * ny + y]
 * with padding included (so the voxels are 1..n-2). Returns the number of quads, or -1. */
VX_API int vxm_mesh(vxm_mesher *m, const uint8_t *rgba, int nx, int ny, int nz) {
    if (nx < 3 || ny < 3 || nz < 3 || nx > 127 || nz > 127 || ny > 250) return -1;
    size_t n = (size_t)nx * ny * nz;
    uint8_t *type = (uint8_t *)malloc(n), *light = (uint8_t *)malloc(n);
    stbvox_rgb *rgb = (stbvox_rgb *)malloc(n * sizeof(stbvox_rgb));
    uint8_t geom[2] = {STBVOX_MAKE_GEOMETRY(STBVOX_GEOM_empty, 0, 0), STBVOX_MAKE_GEOMETRY(STBVOX_GEOM_solid, 0, 0)};
    size_t scratch_len = 1 << 20;
    uint8_t *scratch = (uint8_t *)malloc(scratch_len);
    if (!type || !light || !rgb || !scratch) {
        free(type); free(light); free(rgb); free(scratch);
        return -1;
    }
    for (size_t i = 0; i < n; ++i) {
        int on = rgba[4 * i + 3] != 0;
        type[i] = (uint8_t)on;
        light[i] = on ? 0 : 255;
        rgb[i].r = rgba[4 * i];
        rgb[i].g = rgba[4 * i + 1];
        rgb[i].b = rgba[4 * i + 2];
    }
    stbvox_init_mesh_maker(&m->mm);
    stbvox_input_description *in = stbvox_get_input_description(&m->mm);
    memset(in, 0, sizeof(*in));
    in->blocktype = type;
    in->block_geometry = geom;
    in->rgb = rgb;
    in->lighting = light;
    stbvox_set_input_stride(&m->mm, nz * ny, ny);
    stbvox_set_input_range(&m->mm, 1, 1, 1, nx - 1, nz - 1, ny - 1);
    stbvox_set_mesh_coordinates(&m->mm, -1, -1, -1);
    stbvox_set_buffer(&m->mm, 0, 0, scratch, scratch_len);
    m->len = 0;
    int ok = 1;
    for (;;) {
        int done = stbvox_make_mesh(&m->mm);
        size_t bytes = (size_t)stbvox_get_quad_count(&m->mm, 0) * QUAD_BYTES;
        if (m->len + bytes > m->cap) {
            size_t cap = m->cap ? m->cap : 65536;
            while (cap < m->len + bytes) cap *= 2;
            uint8_t *nd = (uint8_t *)realloc(m->data, cap);
            if (!nd) { ok = 0; break; }
            m->data = nd;
            m->cap = cap;
        }
        memcpy(m->data + m->len, scratch, bytes);
        m->len += bytes;
        if (done) break;
        stbvox_reset_buffers(&m->mm);      /* forgets the buffer as well: hand it back, or the rest goes to NULL */
        stbvox_set_buffer(&m->mm, 0, 0, scratch, scratch_len);
    }
    stbvox_get_transform(&m->mm, m->transform);
    free(type); free(light); free(rgb); free(scratch);
    m->quads = ok ? (int)(m->len / QUAD_BYTES) : -1;
    return m->quads;
}

VX_API uint8_t *vxm_data(vxm_mesher *m) { return m->data; }

VX_API void vxm_transform(vxm_mesher *m, float *out9) { memcpy(out9, m->transform, sizeof(m->transform)); }

VX_API const char *vxm_shader(int which) {
    return which == 0 ? stbvox_get_vertex_shader() : stbvox_get_fragment_shader();
}

VX_API int vxm_uniform(int which, int *type, int *per, int *count, const char **name, const float **defaults) {
    stbvox_uniform_info u;
    if (!stbvox_get_uniform_info(&u, which)) return 0;
    *type = u.type;
    *per = u.bytes_per_element / 4;
    *count = u.array_length;
    *name = u.name;
    *defaults = u.default_value;
    return 1;
}
