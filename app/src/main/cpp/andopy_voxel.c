/*
 * Andopy's voxel library: block worlds stored, generated, lit, simulated and meshed in C, loaded from Python
 * with ctypes (app/src/main/python/andopy_voxel.py). It needs no Python headers, so it doesn't depend on the
 * Python version, and it never calls OpenGL: it makes vertex data that Python uploads and draws with the
 * shaders it hands out.
 *
 * Meshing is Sean Barrett's stb_voxel_render (public domain, vendored in stb/ with a GLSL ES 3.00 patch):
 * mode 0 (textured blocks, 32-byte quads, no texture buffers) for worlds, and mode 20 (coloured voxels) for
 * small voxel models in andopy_voxel_model.c. Terrain noise is stb_perlin; stb_image decodes block textures.
 *
 * Axes: the API is y up (x east, z south... whatever the game likes; y is up), as in Andopy's scenes.
 * stb_voxel_render is z up, so a mesh's (x, y, z) is the world's (x, z, y): draw it with a matrix that
 * swaps y and z (andopy_voxel.py does).
 *
 * A world is sx * sy * sz blocks (sy high), one byte of block id, one of meta (a fluid's level, 1..8) and
 * one of light (sky light << 4 | block light, each 0..15) each. Meshes carry only ambient occlusion: the
 * light is drawn from a 3D texture (vx_light_texels) so it can flicker, take colour and follow daylight
 * without remeshing. Python sees the three arrays as numpy
 * arrays without copying (vx_data). Block ids index a table of 256 block kinds that Python fills
 * (vx_define): what collides, what light passes, fluids, plants, light given off, textures and tints.
 *
 * Build for a desktop test with:
 *   cc -shared -fPIC -O2 andopy_voxel.c andopy_voxel_model.c -o libandopy_voxel.so -lm
 */

#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#define STB_VOXEL_RENDER_IMPLEMENTATION
#define STB_VOXEL_RENDER_STATIC
#define STBVOX_CONFIG_MODE 0
#define STBVOX_CONFIG_GLES3
#define STBVOX_CONFIG_DISABLE_TEX2
#define STBVOX_CONFIG_FOG_SMOOTHSTEP
#define STBVOX_CONFIG_LIGHTING      /* light comes from a 3D texture: see vx_light_texels */
/* block types that can be seen through: their shape never hides a neighbour's face (set by vx_mesh_chunk) */
static uint8_t see_through[256];
#define STBVOX_CONFIG_SEE_THROUGH(bt) see_through[bt]
#include "stb/stb_voxel_render.h"

#define STB_PERLIN_IMPLEMENTATION
#include "stb/stb_perlin.h"

#define STB_IMAGE_IMPLEMENTATION
#ifdef __andoc__               /* it has no SIMD intrinsics (it vectorizes loops itself) */
#define STBI_NO_SIMD
#endif
#define STB_IMAGE_STATIC
#define STBI_ONLY_PNG
#define STBI_ONLY_JPEG
#define STBI_ONLY_BMP
#define STBI_ONLY_TGA
#include "stb/stb_image.h"

#ifdef _WIN32
#define VX_API __declspec(dllexport)
#else
#define VX_API __attribute__((visibility("default")))
#endif

#define CHUNK 16
#define QUAD_BYTES 32
#define SCRATCH_QUADS 16384

/* block flags */
enum {
    F_SOLID = 1,      /* collides */
    F_OPAQUE = 2,     /* stops light */
    F_WATER = 4,
    F_LAVA = 8,
    F_PLANT = 16,     /* fluids wash it away */
    F_TARGET = 32,    /* rays hit it */
    F_LAYER = 64,     /* thin layers (snow): meta 1..15 sixteenths high, the 16th makes it its full block */
    F_FLUID = F_WATER | F_LAVA,
};

/* the ids vx_generate uses, in this order */
enum { G_STONE, G_DIRT, G_GRASS, G_SAND, G_WATER, G_LOG, G_LEAVES, G_COAL, G_IRON, G_GRAVEL, G_BEDROCK, G_LAVA,
       G_SNOW, G_TALLGRASS, G_FLOWER, G_GOLD, G_COUNT };

typedef struct {
    uint8_t flags, emit, geom, selector;
    uint8_t glow[3], flicker;             /* the colour of the light it gives off, and how much it flickers */
    uint8_t full;                         /* a layer kind: the block sixteen layers make */
} vx_kind;

typedef struct {
    uint8_t *data;
    size_t len, cap;
} vx_bytes;

typedef struct {
    int *v;
    int len, cap;
} vx_ints;

typedef struct {
    int sx, sy, sz, ncx, ncz;
    uint8_t *id, *meta, *light, *queued;
    uint8_t *source;                      /* the id of the block whose light reached here (block light) */
    uint8_t *dirty;                       /* per chunk: its mesh is out of date */
    vx_kind kind[256];
    uint8_t tex[256][6], color[256][6], selector[256];
    uint8_t lava_turns[2];                /* lava meeting water becomes [0] (a source) or [1] (flowing) */
    uint8_t light_curve[16];
    int daylight;                         /* 0..15: how much sky light counts (vx_set_daylight) */
    int light_box[4], light_pending;      /* x0, z0, x1, z1 to relight */
    int lit_box[4], lit_pending;          /* x0, z0, x1, z1 whose light changed (vx_light_changes) */
    vx_ints fluid_now, fluid_next;
    int fluid_tick, lava_every, changes;
    uint32_t rng;
    /* the mesher */
    stbvox_mesh_maker mm;
    uint8_t *pad_type, *pad_geom, *pad_light;
    uint8_t *scratch[2];
    vx_bytes out[2];
    int quads[2];
    int ice, ice_water;                   /* still water freezes into ice in the snow (vx_define_ice) */
    int puddle;                           /* 0..256: the chance (in 256ths) melted snow leaves a puddle */
    vx_bytes layer_out;                   /* the last chunk's layer quads (vx_layer_quads, vx_layer_data) */
    int layer_quads;
    float transform[3][3];
    struct vx_bits *bits;                 /* the cubes broken blocks burst into (andopy_bits.h) */
} vx_world;

static void bits_changed(struct vx_bits *b, int x, int y, int z);
static void bits_orphaned(struct vx_bits *b);

static void ints_push(vx_ints *a, int v) {
    if (a->len == a->cap) {
        int cap = a->cap ? a->cap * 2 : 1024;
        int *nv = (int *)realloc(a->v, (size_t)cap * sizeof(int));
        if (!nv) return;
        a->v = nv;
        a->cap = cap;
    }
    a->v[a->len++] = v;
}

static int bytes_append(vx_bytes *b, const uint8_t *src, size_t n) {
    if (b->len + n > b->cap) {
        size_t cap = b->cap ? b->cap : 65536;
        while (cap < b->len + n) cap *= 2;
        uint8_t *nd = (uint8_t *)realloc(b->data, cap);
        if (!nd) return 0;
        b->data = nd;
        b->cap = cap;
    }
    memcpy(b->data + b->len, src, n);
    b->len += n;
    return 1;
}

static inline int inside(const vx_world *w, int x, int y, int z) {
    return x >= 0 && y >= 0 && z >= 0 && x < w->sx && y < w->sy && z < w->sz;
}

static inline int at(const vx_world *w, int x, int y, int z) { return (x * w->sz + z) * w->sy + y; }

static inline uint32_t hash3(int x, int y, int z, uint32_t seed) {
    uint32_t h = seed * 0x9E3779B1u ^ (uint32_t)x * 0x85EBCA77u ^ (uint32_t)y * 0xC2B2AE3Du ^ (uint32_t)z * 0x27D4EB2Fu;
    h ^= h >> 15; h *= 0x2C1B3C6Du; h ^= h >> 12; h *= 0x297A2D39u; h ^= h >> 15;
    return h;
}

static inline float rand01(uint32_t h) { return (h & 0xFFFFFF) / 16777216.0f; }

static uint32_t next_rand(vx_world *w) {
    w->rng ^= w->rng << 13; w->rng ^= w->rng >> 17; w->rng ^= w->rng << 5;
    return w->rng;
}

/* ------------------------------------------------------------------ the world */

VX_API vx_world *vx_new(int sx, int sy, int sz) {
    if (sx < 1 || sz < 1 || sy < 2 || sy > 250) return NULL;
    vx_world *w = (vx_world *)calloc(1, sizeof(vx_world));
    if (!w) return NULL;
    size_t n = (size_t)sx * sy * sz;
    w->sx = sx; w->sy = sy; w->sz = sz;
    w->ncx = (sx + CHUNK - 1) / CHUNK;
    w->ncz = (sz + CHUNK - 1) / CHUNK;
    w->id = (uint8_t *)calloc(n, 1);
    w->meta = (uint8_t *)calloc(n, 1);
    w->light = (uint8_t *)calloc(n, 1);
    w->queued = (uint8_t *)calloc(n, 1);
    w->source = (uint8_t *)calloc(n, 1);
    w->dirty = (uint8_t *)malloc((size_t)w->ncx * w->ncz);
    size_t pad = (size_t)(CHUNK + 2) * (CHUNK + 2) * (sy + 2);
    w->pad_type = (uint8_t *)calloc(pad, 1);
    w->pad_geom = (uint8_t *)calloc(pad, 1);
    w->pad_light = (uint8_t *)calloc(pad, 1);
    w->scratch[0] = (uint8_t *)malloc(SCRATCH_QUADS * QUAD_BYTES);
    w->scratch[1] = (uint8_t *)malloc(SCRATCH_QUADS * QUAD_BYTES);
    if (!w->id || !w->meta || !w->light || !w->queued || !w->source || !w->dirty || !w->pad_type || !w->pad_geom ||
        !w->pad_light || !w->scratch[0] || !w->scratch[1]) {
        free(w->id); free(w->meta); free(w->light); free(w->queued); free(w->source); free(w->dirty);
        free(w->pad_type); free(w->pad_geom); free(w->pad_light); free(w->scratch[0]); free(w->scratch[1]);
        free(w);
        return NULL;
    }
    memset(w->dirty, 1, (size_t)w->ncx * w->ncz);
    for (int i = 0; i < 16; ++i) {
        float v = 255.0f * powf(0.8f, (float)(15 - i));
        w->light_curve[i] = (uint8_t)(v < 10.0f ? 10.0f : v);
    }
    w->daylight = 15;
    w->lava_every = 4;
    w->rng = 0x12345678u;
    w->lava_turns[0] = w->lava_turns[1] = 0;
    stbvox_init_mesh_maker(&w->mm);
    return w;
}

VX_API void vx_free(vx_world *w) {
    if (!w) return;
    if (w->bits) bits_orphaned(w->bits);
    free(w->id); free(w->meta); free(w->light); free(w->queued); free(w->source); free(w->dirty);
    free(w->pad_type); free(w->pad_geom); free(w->pad_light); free(w->scratch[0]); free(w->scratch[1]);
    free(w->out[0].data); free(w->out[1].data); free(w->layer_out.data);
    free(w->fluid_now.v); free(w->fluid_next.v);
    free(w);
}

/* which: 0 ids, 1 meta, 2 light. The array is [x][z][y] (y fastest). */
VX_API uint8_t *vx_data(vx_world *w, int which) {
    return which == 0 ? w->id : which == 1 ? w->meta : which == 2 ? w->light : NULL;
}

VX_API void vx_size(vx_world *w, int *out) { out[0] = w->sx; out[1] = w->sy; out[2] = w->sz; }

/* A block kind: flags (F_*), light given off (0..15), stb_voxel_render geometry (STBVOX_GEOM_*), mesh 0
 * (opaque) or 1 (blended: water, glass), the texture layer of each face (east +x, north +z, west -x,
 * south -z, up, down) and each face's colour byte (STBVOX_MAKE_COLOR: palette index + 64 to tint tex1). */
VX_API void vx_define(vx_world *w, int id, int flags, int emit, int geom, int selector, const uint8_t *tex6,
                      const uint8_t *color6) {
    if (id < 0 || id > 255) return;
    w->kind[id].flags = (uint8_t)flags;
    w->kind[id].emit = (uint8_t)(emit < 0 ? 0 : emit > 15 ? 15 : emit);
    if (!w->kind[id].glow[0] && !w->kind[id].glow[1] && !w->kind[id].glow[2])
        w->kind[id].glow[0] = w->kind[id].glow[1] = w->kind[id].glow[2] = 255;
    w->kind[id].geom = (uint8_t)geom;
    w->kind[id].selector = w->selector[id] = (uint8_t)selector;
    for (int f = 0; f < 6; ++f) {
        w->tex[id][f] = tex6 ? tex6[f] : 0;
        w->color[id][f] = color6 ? color6[f] : 0;
    }
}

/* Makes a kind layered (F_LAYER): meta 1..15 sixteenths of a block high; the sixteenth layer turns it into
 * full (snow layers into a snow block). */
VX_API void vx_define_layer(vx_world *w, int id, int full) {
    if (id < 1 || id > 255) return;
    w->kind[id].flags |= F_LAYER;
    w->kind[id].full = (uint8_t)full;
}

/* In the snow (vx_snow), still water (a source) of kind water freezes into ice, and ice thaws back into
 * it when melting. ice 0 turns that off. */
VX_API void vx_define_ice(vx_world *w, int ice, int water) {
    w->ice = ice > 0 && ice < 256 ? ice : 0;
    w->ice_water = water;
}

/* How often snow melting away (vx_snow's melt, vx_thaw) leaves a puddle of the ice's water (vx_define_ice):
 * chance 0 (never) .. 1 (always). */
VX_API void vx_define_puddles(vx_world *w, float chance) {
    w->puddle = chance <= 0.0f ? 0 : chance >= 1.0f ? 256 : (int)(chance * 256.0f);
}

/* The colour of the light a block kind gives off (the brightest channel should be 255) and how much it
 * flickers (0 steady .. 255 a torch). Drawing only: it doesn't change light levels. */
VX_API void vx_define_glow(vx_world *w, int id, int r, int g, int b, int flicker) {
    if (id < 0 || id > 255) return;
    w->kind[id].glow[0] = (uint8_t)r; w->kind[id].glow[1] = (uint8_t)g; w->kind[id].glow[2] = (uint8_t)b;
    w->kind[id].flicker = (uint8_t)flicker;
    if (!w->lit_pending) {
        w->lit_box[0] = 0; w->lit_box[1] = 0; w->lit_box[2] = w->sx; w->lit_box[3] = w->sz;
        w->lit_pending = 1;
    }
}

/* What lava becomes when water touches it: a lava source, and flowing lava. */
VX_API void vx_set_lava_turns(vx_world *w, int source, int flowing, int lava_every) {
    w->lava_turns[0] = (uint8_t)source;
    w->lava_turns[1] = (uint8_t)flowing;
    w->lava_every = lava_every < 1 ? 1 : lava_every;
}

/* Brightness (0..255) of each light level, for drawing: the renderer's shader reads it. */
VX_API void vx_set_light_curve(vx_world *w, const uint8_t *curve16) { memcpy(w->light_curve, curve16, 16); }

VX_API void vx_get_light_curve(vx_world *w, uint8_t *out16) { memcpy(out16, w->light_curve, 16); }

/* How bright the sky is, 0 (night) .. 15 (noon). Sky light is dimmed by 15 - level and block light (torches,
 * lava) is not, so torches glow at night. Light is drawn by the shader, so this remeshes nothing. */
VX_API void vx_set_daylight(vx_world *w, int level) { w->daylight = level < 0 ? 0 : level > 15 ? 15 : level; }

VX_API int vx_get_daylight(vx_world *w) { return w->daylight; }

static void mark_cell(vx_world *w, int x, int z) {
    int cx = x / CHUNK, cz = z / CHUNK;
    for (int dx = -1; dx <= 1; ++dx)
        for (int dz = -1; dz <= 1; ++dz) {
            int nx = (x + dx) / CHUNK, nz = (z + dz) / CHUNK;
            if (x + dx < 0 || z + dz < 0 || nx >= w->ncx || nz >= w->ncz) continue;
            if (nx != cx || nz != cz || (dx == 0 && dz == 0)) w->dirty[nx * w->ncz + nz] = 1;
        }
}

static void want_light(vx_world *w, int x, int z) {
    int x0 = x - 15, z0 = z - 15, x1 = x + 16, z1 = z + 16;
    if (!w->light_pending) {
        w->light_box[0] = x0; w->light_box[1] = z0; w->light_box[2] = x1; w->light_box[3] = z1;
        w->light_pending = 1;
    } else {
        if (x0 < w->light_box[0]) w->light_box[0] = x0;
        if (z0 < w->light_box[1]) w->light_box[1] = z0;
        if (x1 > w->light_box[2]) w->light_box[2] = x1;
        if (z1 > w->light_box[3]) w->light_box[3] = z1;
    }
}

static void queue_fluid(vx_world *w, int x, int y, int z) {
    if (!inside(w, x, y, z)) return;
    int i = at(w, x, y, z);
    if (!(w->kind[w->id[i]].flags & F_FLUID) || w->queued[i]) return;
    w->queued[i] = 1;
    ints_push(&w->fluid_next, i);
}

static void wake_around(vx_world *w, int x, int y, int z) {
    queue_fluid(w, x, y, z);
    queue_fluid(w, x + 1, y, z); queue_fluid(w, x - 1, y, z);
    queue_fluid(w, x, y + 1, z); queue_fluid(w, x, y - 1, z);
    queue_fluid(w, x, y, z + 1); queue_fluid(w, x, y, z - 1);
}

VX_API int vx_get(vx_world *w, int x, int y, int z) { return inside(w, x, y, z) ? w->id[at(w, x, y, z)] : -1; }

VX_API int vx_get_meta(vx_world *w, int x, int y, int z) { return inside(w, x, y, z) ? w->meta[at(w, x, y, z)] : 0; }

VX_API int vx_get_light(vx_world *w, int x, int y, int z) {
    if (!inside(w, x, y, z)) return y >= 0 ? 15 : 0;
    return w->light[at(w, x, y, z)];
}

/* Sets a block (meta: a fluid's level, 8 for a source; 0 picks 8 for fluids). Marks meshes, light and
 * nearby fluids to update. Returns the old id, or -1 outside the world. */
VX_API int vx_set(vx_world *w, int x, int y, int z, int id, int meta) {
    if (!inside(w, x, y, z)) return -1;
    int i = at(w, x, y, z);
    int old = w->id[i];
    uint8_t m = (uint8_t)meta;
    if ((w->kind[id & 255].flags & F_FLUID) && m == 0) m = 8;
    if (old == id && w->meta[i] == m) return old;
    w->id[i] = (uint8_t)id;
    w->meta[i] = m;
    w->dirty[(x / CHUNK) * w->ncz + z / CHUNK] = 1;
    mark_cell(w, x, z);
    if ((w->kind[old].flags & F_OPAQUE) != (w->kind[id].flags & F_OPAQUE) || w->kind[old].emit != w->kind[id].emit ||
        ((w->kind[old].flags | w->kind[id].flags) & F_WATER))
        want_light(w, x, z);
    wake_around(w, x, y, z);
    if (w->bits) bits_changed(w->bits, x, y, z);
    return old;
}

/* Fills a box (inclusive corners) with one block id. */
VX_API void vx_fill(vx_world *w, int x0, int y0, int z0, int x1, int y1, int z1, int id) {
    for (int x = x0; x <= x1; ++x)
        for (int z = z0; z <= z1; ++z)
            for (int y = y0; y <= y1; ++y)
                if (inside(w, x, y, z)) vx_set(w, x, y, z, id, 0);
}

/* The y above the highest block in column (x, z) that is solid (mode 0), or any block but air (mode 1). */
VX_API int vx_top(vx_world *w, int x, int z, int mode) {
    if (x < 0 || z < 0 || x >= w->sx || z >= w->sz) return 0;
    for (int y = w->sy - 1; y >= 0; --y) {
        int b = w->id[at(w, x, y, z)];
        if (mode ? b != 0 : (w->kind[b].flags & F_SOLID) != 0) return y + 1;
    }
    return 0;
}

/* Every chunk needs a new mesh (after loading data into the arrays, or redefining kinds). */
VX_API void vx_touch_all(vx_world *w) { memset(w->dirty, 1, (size_t)w->ncx * w->ncz); }

/* Fills out[] with the (cx, cz) pairs of chunks whose meshes are out of date, at most max of them,
 * nearest to (near_x, near_z) first; returns how many. Doesn't clear them (vx_mesh_chunk does). */
VX_API int vx_dirty_chunks(vx_world *w, int *out, int max, float near_x, float near_z) {
    int n = 0;
    for (int cx = 0; cx < w->ncx; ++cx)
        for (int cz = 0; cz < w->ncz; ++cz)
            if (w->dirty[cx * w->ncz + cz]) {
                float dx = (cx + 0.5f) * CHUNK - near_x, dz = (cz + 0.5f) * CHUNK - near_z;
                float d = dx * dx + dz * dz;
                if (n < max) {
                    out[2 * n] = cx; out[2 * n + 1] = cz; ++n;
                } else {
                    /* replace the farthest kept one if this is nearer */
                    int far = -1;
                    float fd = d;
                    for (int k = 0; k < n; ++k) {
                        float ex = (out[2 * k] + 0.5f) * CHUNK - near_x, ez = (out[2 * k + 1] + 0.5f) * CHUNK - near_z;
                        float e = ex * ex + ez * ez;
                        if (e > fd) { fd = e; far = k; }
                    }
                    if (far >= 0) { out[2 * far] = cx; out[2 * far + 1] = cz; }
                }
            }
    return n;
}

/* ------------------------------------------------------------------ light */

/* Light is two nibbles a block: sky light (high) and block light (low), each 0..15. They spread on their
 * own, so the sky can darken (vx_set_daylight) without touching the torches. */
static void spread(vx_world *w, vx_ints *q, int shift, int x0, int z0, int x1, int z1) {
    int sy = w->sy, keep = shift ? 0x0f : 0xf0;
    for (int h = 0; h < q->len; ++h) {
        int i = q->v[h];
        int y = i % sy, xz = i / sy, z = xz % w->sz, x = xz / w->sz;
        const vx_kind *k = &w->kind[w->id[i]];
        int l = (k->flags & F_OPAQUE) ? (shift ? 0 : k->emit) : (w->light[i] >> shift) & 15;
        if (l <= 1) continue;
        static const int d[6][3] = {{1, 0, 0}, {-1, 0, 0}, {0, 1, 0}, {0, -1, 0}, {0, 0, 1}, {0, 0, -1}};
        for (int f = 0; f < 6; ++f) {
            int nx = x + d[f][0], ny = y + d[f][1], nz = z + d[f][2];
            if (nx < x0 || nx >= x1 || nz < z0 || nz >= z1 || ny < 0 || ny >= sy) continue;
            int n = at(w, nx, ny, nz);
            const vx_kind *nk = &w->kind[w->id[n]];
            if (nk->flags & F_OPAQUE) continue;
            int nl = l - ((nk->flags & F_WATER) ? 2 : 1);
            if (nl > ((w->light[n] >> shift) & 15)) {
                w->light[n] = (uint8_t)((w->light[n] & keep) | (nl << shift));
                if (!shift) w->source[n] = w->source[i];
                ints_push(q, n);
            }
        }
    }
    q->len = 0;
}

static void relight(vx_world *w, int x0, int z0, int x1, int z1) {
    if (x0 < 0) x0 = 0;
    if (z0 < 0) z0 = 0;
    if (x1 > w->sx) x1 = w->sx;
    if (z1 > w->sz) z1 = w->sz;
    if (x0 >= x1 || z0 >= z1) return;
    int sy = w->sy;
    vx_ints q = {0};
    /* columns: sky light straight down, block light where it's given off */
    for (int x = x0; x < x1; ++x)
        for (int z = z0; z < z1; ++z) {
            int base = at(w, x, 0, z);
            int sky = 15;
            for (int y = sy - 1; y >= 0; --y) {
                const vx_kind *k = &w->kind[w->id[base + y]];
                int b = k->emit & 15;
                w->source[base + y] = b ? w->id[base + y] : 0;
                if (k->flags & F_OPAQUE) {
                    sky = 0;
                    w->light[base + y] = 0;
                } else {
                    if (k->flags & F_WATER) sky = sky > 2 ? sky - 2 : 0;
                    w->light[base + y] = (uint8_t)(sky << 4 | b);
                }
            }
        }
    for (int shift = 4; shift >= 0; shift -= 4) {
        for (int x = x0; x < x1; ++x)
            for (int z = z0; z < z1; ++z) {
                int base = at(w, x, 0, z);
                for (int y = 0; y < sy; ++y) {
                    int l = (w->light[base + y] >> shift) & 15;
                    if (l > 1 || (!shift && w->kind[w->id[base + y]].emit > 1)) ints_push(&q, base + y);
                }
            }
        /* light coming in from round the box */
        for (int x = x0 - 1; x <= x1; ++x)
            for (int z = z0 - 1; z <= z1; ++z) {
                if (x >= x0 && x < x1 && z >= z0 && z < z1) continue;
                if (x < 0 || z < 0 || x >= w->sx || z >= w->sz) continue;
                if ((x < x0 || x >= x1) && (z < z0 || z >= z1)) continue;  /* corners touch nothing inside */
                int base = at(w, x, 0, z);
                for (int y = 0; y < sy; ++y) {
                    const vx_kind *k = &w->kind[w->id[base + y]];
                    int l = (k->flags & F_OPAQUE) ? (shift ? 0 : k->emit) : (w->light[base + y] >> shift) & 15;
                    if (l > 1) ints_push(&q, base + y);
                }
            }
        /* spread: each step loses one (two through water) */
        spread(w, &q, shift, x0, z0, x1, z1);
    }
    free(q.v);
    /* the light texture needs this box again */
    if (!w->lit_pending) {
        w->lit_box[0] = x0; w->lit_box[1] = z0; w->lit_box[2] = x1; w->lit_box[3] = z1;
        w->lit_pending = 1;
    } else {
        if (x0 < w->lit_box[0]) w->lit_box[0] = x0;
        if (z0 < w->lit_box[1]) w->lit_box[1] = z0;
        if (x1 > w->lit_box[2]) w->lit_box[2] = x1;
        if (z1 > w->lit_box[3]) w->lit_box[3] = z1;
    }
}

/* The box (x0, z0, x1, z1, whole columns) whose light changed since the last call; returns 0 if none. */
VX_API int vx_light_changes(vx_world *w, int *out4) {
    if (!w->lit_pending) return 0;
    memcpy(out4, w->lit_box, sizeof(w->lit_box));
    w->lit_pending = 0;
    return 1;
}

/* The light texture of the columns x0..x1-1, z0..z1-1, laid out [x][z][y] (y fastest, as the world is), so
 * a GL 3D texture of size (sy, sz, sx) takes it as it is. rgba: the block light's colour times its level
 * (the brightest channel is level * 17) and how much it flickers; sky: sky light * 17. */
VX_API void vx_light_texels(vx_world *w, int x0, int z0, int x1, int z1, uint8_t *rgba, uint8_t *sky) {
    int sy = w->sy;
    size_t k = 0;
    for (int x = x0; x < x1; ++x)
        for (int z = z0; z < z1; ++z) {
            int base = at(w, x, 0, z);
            for (int y = 0; y < sy; ++y, ++k) {
                int l = w->light[base + y], b = l & 15;
                const vx_kind *src = &w->kind[w->source[base + y]];
                uint8_t *o = rgba + 4 * k;
                o[0] = (uint8_t)(src->glow[0] * b / 15);
                o[1] = (uint8_t)(src->glow[1] * b / 15);
                o[2] = (uint8_t)(src->glow[2] * b / 15);
                o[3] = b ? src->flicker : 0;
                sky[k] = (uint8_t)((l >> 4) * 17);
            }
        }
}

/* The id of the block whose light lights (x, y, z) (0: none). */
VX_API int vx_light_source(vx_world *w, int x, int y, int z) {
    return inside(w, x, y, z) ? w->source[at(w, x, y, z)] : 0;
}

/* Relights the whole world (after vx_generate or loading). */
VX_API void vx_relight_all(vx_world *w) {
    relight(w, 0, 0, w->sx, w->sz);
    w->light_pending = 0;
}

/* Brings light up to date after vx_set; returns whether anything was relit. */
VX_API int vx_update_light(vx_world *w) {
    if (!w->light_pending) return 0;
    w->light_pending = 0;
    relight(w, w->light_box[0], w->light_box[1], w->light_box[2], w->light_box[3]);
    return 1;
}

/* ------------------------------------------------------------------ fluids */

static int fluid_kind(const vx_world *w, int id) { return w->kind[id].flags & F_FLUID; }

static void put(vx_world *w, int i, int x, int y, int z, int id, int meta) {
    int old = w->id[i];
    w->id[i] = (uint8_t)id;
    w->meta[i] = (uint8_t)meta;
    w->dirty[(x / CHUNK) * w->ncz + z / CHUNK] = 1;
    mark_cell(w, x, z);
    if (((w->kind[old].flags | w->kind[id].flags) & (F_LAVA | F_OPAQUE)) || w->kind[old].emit != w->kind[id].emit)
        want_light(w, x, z);
    w->changes++;
    if (w->bits) bits_changed(w->bits, x, y, z);
}

static void flow_cell(vx_world *w, int i) {
    int id = w->id[i];
    int kind = fluid_kind(w, id);
    if (!kind) return;
    int y = i % w->sy, xz = i / w->sy, z = xz % w->sz, x = xz / w->sz;
    if ((kind & F_LAVA) && (w->fluid_tick % w->lava_every) != 0) {
        queue_fluid(w, x, y, z);
        return;
    }
    int L = w->meta[i];
    if (L < 1 || L > 8) L = 8;
    static const int d[6][3] = {{1, 0, 0}, {-1, 0, 0}, {0, 0, 1}, {0, 0, -1}, {0, 1, 0}, {0, -1, 0}};
    /* water meeting lava: the lava sets into stone */
    for (int f = 0; f < 6; ++f) {
        int nx = x + d[f][0], ny = y + d[f][1], nz = z + d[f][2];
        if (!inside(w, nx, ny, nz)) continue;
        int n = at(w, nx, ny, nz);
        int nk = fluid_kind(w, w->id[n]);
        if (!nk || nk == kind) continue;
        int lava = (kind & F_LAVA) ? i : n;
        int lx = (kind & F_LAVA) ? x : nx, ly = (kind & F_LAVA) ? y : ny, lz = (kind & F_LAVA) ? z : nz;
        int turns = w->lava_turns[w->meta[lava] >= 8 ? 0 : 1];
        put(w, lava, lx, ly, lz, turns, 0);
        wake_around(w, lx, ly, lz);
        if (lava == i) return;
    }
    int start = L;
    /* down first */
    if (y > 0) {
        int b = at(w, x, y - 1, z);
        int bid = w->id[b];
        if (bid == 0 || (w->kind[bid].flags & F_PLANT)) {
            put(w, b, x, y - 1, z, id, L);
            L = 0;
        } else if (bid == id && w->meta[b] < 8) {
            int t = 8 - w->meta[b];
            if (t > L) t = L;
            put(w, b, x, y - 1, z, id, w->meta[b] + t);
            L -= t;
        }
        if (L != start) wake_around(w, x, y - 1, z);
    }
    /* then out to the sides, a level at a time, in a shuffled order */
    if (L >= 2) {
        int order[4] = {0, 1, 2, 3};
        uint32_t r = next_rand(w);
        for (int k = 3; k > 0; --k) {
            int j = (int)(r % (uint32_t)(k + 1));
            r /= 5;
            int t = order[k]; order[k] = order[j]; order[j] = t;
        }
        int spread = 1;
        while (spread && L >= 2) {
            spread = 0;
            for (int k = 0; k < 4 && L >= 2; ++k) {
                int nx = x + d[order[k]][0], nz = z + d[order[k]][2];
                if (!inside(w, nx, y, nz)) continue;
                int n = at(w, nx, y, nz);
                int nid = w->id[n];
                if (nid == 0 || (w->kind[nid].flags & F_PLANT)) {
                    put(w, n, nx, y, nz, id, 1);
                    L--;
                    spread = 1;
                    wake_around(w, nx, y, nz);
                } else if (nid == id && w->meta[n] + 2 <= L) {
                    put(w, n, nx, y, nz, id, w->meta[n] + 1);
                    L--;
                    spread = 1;
                    wake_around(w, nx, y, nz);
                }
            }
        }
    }
    if (L != start) {
        if (L <= 0)
            put(w, i, x, y, z, 0, 0);
        else
            put(w, i, x, y, z, id, L);
        wake_around(w, x, y, z);
        queue_fluid(w, x, y, z);
    }
}

/* One step of the finite fluids (call it ~10 times a second): every fluid block woken since the last
 * step falls, spreads or settles; lava moves on every lava_every'th step. Returns blocks changed. */
VX_API int vx_fluid_step(vx_world *w, int max_cells) {
    vx_ints t = w->fluid_now;
    w->fluid_now = w->fluid_next;
    w->fluid_next = t;
    w->fluid_next.len = 0;
    w->changes = 0;
    w->fluid_tick++;
    int n = w->fluid_now.len, done = 0;
    for (int k = 0; k < n; ++k) w->queued[w->fluid_now.v[k]] = 0;
    for (int k = 0; k < n; ++k) {
        int i = w->fluid_now.v[k];
        if (max_cells > 0 && done >= max_cells) {
            int y = i % w->sy, xz = i / w->sy;
            queue_fluid(w, xz / w->sz, y, xz % w->sz);
            continue;
        }
        flow_cell(w, i);
        done++;
    }
    w->fluid_now.len = 0;
    return w->changes;
}

/* Fluid blocks waiting to move. */
VX_API int vx_fluid_pending(vx_world *w) { return w->fluid_next.len; }

/* Wakes every fluid block that could move (after loading a saved world). */
VX_API void vx_wake_fluids(vx_world *w) {
    for (int x = 0; x < w->sx; ++x)
        for (int z = 0; z < w->sz; ++z)
            for (int y = 0; y < w->sy; ++y) {
                int i = at(w, x, y, z);
                if (!fluid_kind(w, w->id[i])) continue;
                int below = y > 0 ? w->id[i - 1] : 1;
                if (below == 0 || w->meta[i] < 8) queue_fluid(w, x, y, z);
                else if ((x > 0 && w->id[at(w, x - 1, y, z)] == 0) ||
                         (x < w->sx - 1 && w->id[at(w, x + 1, y, z)] == 0) ||
                         (z > 0 && w->id[at(w, x, y, z - 1)] == 0) || (z < w->sz - 1 && w->id[at(w, x, y, z + 1)] == 0))
                    queue_fluid(w, x, y, z);
            }
}

/* ------------------------------------------------------------------ terrain */

static float fbm2(float x, float z, int seed, int octaves) {
    float sum = 0, amp = 1, norm = 0;
    for (int o = 0; o < octaves; ++o) {
        sum += amp * stb_perlin_noise3_seed(x, 0.37f * (o + 1), z, 0, 0, 0, seed + o);
        norm += amp;
        amp *= 0.5f;
        x *= 2.0f;
        z *= 2.0f;
    }
    return sum / norm;
}

static void gset(vx_world *w, int x, int y, int z, int id) {
    if (inside(w, x, y, z)) {
        int i = at(w, x, y, z);
        w->id[i] = (uint8_t)id;
        w->meta[i] = fluid_kind(w, id) ? 8 : 0;
    }
}

static void tree(vx_world *w, int x, int y, int z, const int *ids, uint32_t h) {
    int height = 4 + (int)(h % 3);
    if (y + height + 2 >= w->sy) return;
    for (int dy = height - 2; dy <= height + 1; ++dy) {
        int r = dy >= height ? 1 : 2;
        for (int dx = -r; dx <= r; ++dx)
            for (int dz = -r; dz <= r; ++dz) {
                if (r == 2 && abs(dx) == 2 && abs(dz) == 2 && (hash3(x + dx, y + dy, z + dz, h) & 1)) continue;
                if (inside(w, x + dx, y + dy, z + dz) && w->id[at(w, x + dx, y + dy, z + dz)] == 0)
                    gset(w, x + dx, y + dy, z + dz, ids[G_LEAVES]);
            }
    }
    for (int dy = 0; dy < height; ++dy) gset(w, x, y + dy, z, ids[G_LOG]);
}

/* Generates terrain with stb_perlin: hills and mountains, beaches, a sea, snowy tops, caves with lava
 * lakes at the bottom, ores, gravel, trees, grass and flowers. ids: G_COUNT block ids (see the enum);
 * sea: the sea level as a fraction of the height; hills: 0..2, how rugged; trees: 0..2, how wooded. */
VX_API void vx_generate(vx_world *w, int seed, const int *ids, float sea, float hills, float trees, int caves) {
    int sy = w->sy;
    int sea_y = (int)(sy * sea);
    memset(w->id, 0, (size_t)w->sx * w->sy * w->sz);
    memset(w->meta, 0, (size_t)w->sx * w->sy * w->sz);
    int *heights = (int *)malloc(sizeof(int) * (size_t)w->sx * w->sz);
    if (!heights) return;
    for (int x = 0; x < w->sx; ++x)
        for (int z = 0; z < w->sz; ++z) {
            float base = fbm2(x / 64.0f, z / 64.0f, seed, 4);
            float m = fbm2(x / 140.0f + 31.7f, z / 140.0f - 12.3f, seed + 17, 3);
            float mount = m > 0.05f ? (m - 0.05f) * (m - 0.05f) * 90.0f * hills : 0.0f;
            float hgt = sea_y + 1.5f + base * 17.0f * (0.4f + 0.6f * hills) + mount;
            /* rivers: a narrow band where another noise crosses zero */
            float riv = fabsf(fbm2(x / 90.0f - 7.1f, z / 90.0f + 3.3f, seed + 41, 2));
            if (riv < 0.035f && hgt < sea_y + 14) hgt = hgt * (riv / 0.035f) + (sea_y - 2) * (1 - riv / 0.035f);
            int h = (int)hgt;
            if (h < 3) h = 3;
            if (h > sy - 12) h = sy - 12;
            heights[x * w->sz + z] = h;
            int snow_y = sea_y + (sy - sea_y) * 6 / 10;
            for (int y = 0; y <= h; ++y) {
                int id;
                if (y == 0) id = ids[G_BEDROCK];
                else if (y < h - 3) id = ids[G_STONE];
                else if (h <= sea_y + 1) id = (y >= h - 2) ? ids[G_SAND] : ids[G_DIRT];
                else if (y < h) id = ids[G_DIRT];
                else id = h >= snow_y ? ids[G_SNOW] : ids[G_GRASS];
                if (h >= snow_y + 4 && y > h - 3 && y < h) id = ids[G_STONE];
                gset(w, x, y, z, id);
            }
            for (int y = h + 1; y <= sea_y; ++y) gset(w, x, y, z, ids[G_WATER]);
        }
    /* caves, ores and gravel */
    for (int x = 0; x < w->sx; ++x)
        for (int z = 0; z < w->sz; ++z) {
            int h = heights[x * w->sz + z];
            for (int y = 1; y < h; ++y) {
                int i = at(w, x, y, z);
                if (w->id[i] != ids[G_STONE]) continue;
                uint32_t r = hash3(x, y, z, (uint32_t)seed);
                float p = rand01(r);
                if (caves && y < h - 4 && !(h <= sea_y + 2 && y > sea_y - 6)) {
                    float a = stb_perlin_noise3_seed(x / 18.0f, y / 11.0f, z / 18.0f, 0, 0, 0, seed + 101);
                    float b = stb_perlin_noise3_seed(x / 18.0f, y / 11.0f, z / 18.0f, 0, 0, 0, seed + 202);
                    if (fabsf(a) < 0.075f && fabsf(b) < 0.075f) {
                        gset(w, x, y, z, y <= 4 ? ids[G_LAVA] : 0);
                        continue;
                    }
                }
                if (y < sy / 3 && p < 0.0025f) gset(w, x, y, z, ids[G_GOLD]);
                else if (y < sy / 2 && p < 0.010f) gset(w, x, y, z, ids[G_IRON]);
                else if (p < 0.022f) gset(w, x, y, z, ids[G_COAL]);
                else if (stb_perlin_noise3_seed(x / 9.0f, y / 9.0f, z / 9.0f, 0, 0, 0, seed + 303) > 0.42f)
                    gset(w, x, y, z, ids[G_GRAVEL]);
            }
        }
    /* trees on a jittered grid, thicker where the forest noise is high; grass and flowers */
    for (int gx = 0; gx < w->sx; gx += 5)
        for (int gz = 0; gz < w->sz; gz += 5) {
            uint32_t h = hash3(gx, 7, gz, (uint32_t)seed + 99);
            int x = gx + (int)(h % 5), z = gz + (int)((h >> 8) % 5);
            if (x < 2 || z < 2 || x >= w->sx - 2 || z >= w->sz - 2) continue;
            float forest = fbm2(x / 50.0f + 5.0f, z / 50.0f - 9.0f, seed + 7, 2);
            if (rand01(h >> 3) > (0.12f + 0.9f * (forest > 0 ? forest : 0)) * trees) continue;
            int y = heights[x * w->sz + z];
            if (w->id[at(w, x, y, z)] == ids[G_GRASS]) tree(w, x, y + 1, z, ids, h);
        }
    for (int x = 0; x < w->sx; ++x)
        for (int z = 0; z < w->sz; ++z) {
            int y = heights[x * w->sz + z];
            if (y + 1 >= sy || w->id[at(w, x, y, z)] != ids[G_GRASS] || w->id[at(w, x, y + 1, z)] != 0) continue;
            float p = rand01(hash3(x, 3, z, (uint32_t)seed + 5));
            if (p < 0.10f) gset(w, x, y + 1, z, ids[G_TALLGRASS]);
            else if (p < 0.125f) gset(w, x, y + 1, z, ids[G_FLOWER]);
        }
    free(heights);
    vx_touch_all(w);
    vx_relight_all(w);
}

/* ------------------------------------------------------------------ snow */

/* A snow layer at (x, y, z) has just melted away: by chance (vx_define_puddles) a puddle, a level of water
 * the fluids leave be, stays on the solid ground under it (not by lava, which it would set into stone). */
static void meltwater(vx_world *w, int x, int y, int z) {
    if (!w->ice || !w->puddle || y < 1 || w->id[at(w, x, y, z)] != 0) return;
    if (!(w->kind[w->id[at(w, x, y - 1, z)]].flags & F_SOLID)) return;
    static const int d[6][3] = {{1, 0, 0}, {-1, 0, 0}, {0, 1, 0}, {0, -1, 0}, {0, 0, 1}, {0, 0, -1}};
    for (int k = 0; k < 6; ++k)
        if (inside(w, x + d[k][0], y + d[k][1], z + d[k][2]) &&
            (w->kind[w->id[at(w, x + d[k][0], y + d[k][1], z + d[k][2])]].flags & F_LAVA))
            return;
    if (w->puddle < 256 && (int)(next_rand(w) & 255) >= w->puddle) return;
    vx_set(w, x, y, z, w->ice_water, 1);
}

/* Shallow water a puddle can be: a level or two of the ice's water, no deeper water beside it. */
static int is_puddle(const vx_world *w, int x, int y, int z) {
    int i = at(w, x, y, z);
    if (!w->ice || w->id[i] != w->ice_water || w->meta[i] > 2) return 0;
    static const int d[4][2] = {{1, 0}, {-1, 0}, {0, 1}, {0, -1}};
    for (int k = 0; k < 4; ++k) {
        int nx = x + d[k][0], nz = z + d[k][1];
        if (!inside(w, nx, y, nz)) continue;
        int n = at(w, nx, y, nz);
        if (w->id[n] == w->ice_water && w->meta[n] > 2) return 0;
    }
    return !(y + 1 < w->sy && w->id[i + 1] == w->ice_water);
}

/* Puddles drying: on count random columns of the box [x0, x1) x [z0, z1), each puddle (shallow water, see
 * is_puddle) under the open sky (sky light 8 or more) or by warm light (block light 11 or more) loses a
 * level (and goes). Returns how many dried. */
VX_API int vx_dry(vx_world *w, int count, int x0, int z0, int x1, int z1) {
    if (x0 < 0) x0 = 0;
    if (z0 < 0) z0 = 0;
    if (x1 > w->sx) x1 = w->sx;
    if (z1 > w->sz) z1 = w->sz;
    if (x1 <= x0 || z1 <= z0 || !w->ice) return 0;
    int changed = 0;
    for (int n = 0; n < count; ++n) {
        int x = x0 + (int)(next_rand(w) % (uint32_t)(x1 - x0));
        int z = z0 + (int)(next_rand(w) % (uint32_t)(z1 - z0));
        int col = at(w, x, 0, z);
        for (int y = 1; y < w->sy; ++y) {
            if (w->id[col + y] != w->ice_water || !is_puddle(w, x, y, z)) continue;
            int l = w->light[col + y];
            if ((l >> 4) < 8 && (l & 15) < 11) continue;
            int m = w->meta[col + y];
            vx_set(w, x, y, z, m > 1 ? w->ice_water : 0, m - 1);
            ++changed;
        }
    }
    return changed;
}

/* Snow settling (or melting, if melt) on count random columns of the box [x0, x1) x [z0, z1): each flake
 * adds a layer of kind layer on the column's top block, or onto the layers there (sixteen of them make
 * its full block, and new layers start on that). Flakes don't settle on fluids, plants that give light
 * or next to warm light (block light 11 or more); grass and flowers are buried. Still water at the top
 * freezes into ice instead (see vx_define_ice), and snow then settles on the ice. Melting takes a layer off
 * a column's top, or thaws its ice; the last layer of a column may leave a puddle (vx_define_puddles), and
 * snow falling on a puddle soaks it up into a layer of snow. Returns how many columns changed. */
VX_API int vx_snow(vx_world *w, int layer, int count, int x0, int z0, int x1, int z1, int melt) {
    if (layer < 1 || layer > 255 || !(w->kind[layer].flags & F_LAYER)) return 0;
    if (x0 < 0) x0 = 0;
    if (z0 < 0) z0 = 0;
    if (x1 > w->sx) x1 = w->sx;
    if (z1 > w->sz) z1 = w->sz;
    if (x1 <= x0 || z1 <= z0) return 0;
    int full = w->kind[layer].full, changed = 0;
    for (int n = 0; n < count; ++n) {
        int x = x0 + (int)(next_rand(w) % (uint32_t)(x1 - x0));
        int z = z0 + (int)(next_rand(w) % (uint32_t)(z1 - z0));
        int y = vx_top(w, x, z, 1) - 1;
        if (y < 0) continue;
        int i = at(w, x, y, z), id = w->id[i], f = w->kind[id].flags;
        if (melt) {
            if (w->ice && y > 0 && w->id[i - 1] == w->ice && is_puddle(w, x, y, z)) {  /* runs into the pond */
                vx_set(w, x, y, z, 0, 0);
                vx_set(w, x, y - 1, z, w->ice_water, 8);
                ++changed;
                continue;
            }
            if (w->ice && id == w->ice) {
                vx_set(w, x, y, z, w->ice_water, 8);
                ++changed;
                continue;
            }
            if (id != layer) continue;
            vx_set(w, x, y, z, w->meta[i] > 1 ? layer : 0, w->meta[i] - 1);
            meltwater(w, x, y, z);
            ++changed;
            continue;
        }
        if ((f & F_FLUID) && is_puddle(w, x, y, z)) {
            if ((w->light[i] & 15) < 11) {
                vx_set(w, x, y, z, layer, 1);
                ++changed;
            }
            continue;
        }
        if (f & F_FLUID) {
            if (w->ice && id == w->ice_water && w->meta[i] >= 8 && (w->light[i] & 15) < 11) {
                vx_set(w, x, y, z, w->ice, 0);
                ++changed;
            }
            continue;
        }
        if (id == layer) {
            if ((w->light[i] & 15) >= 11) continue;
            if (w->meta[i] >= 15) vx_set(w, x, y, z, full, 0);
            else vx_set(w, x, y, z, layer, w->meta[i] + 1);
            ++changed;
            continue;
        }
        if ((f & F_PLANT) && !w->kind[id].emit) {  /* buried */
            if ((w->light[i] & 15) >= 11) continue;
            vx_set(w, x, y, z, layer, 1);
            ++changed;
            continue;
        }
        if (!(f & F_SOLID) || y + 1 >= w->sy) continue;
        if ((w->light[i + 1] & 15) >= 11) continue;
        vx_set(w, x, y + 1, z, layer, 1);
        ++changed;
    }
    return changed;
}

/* The warmth at a cell: the brightest block light (torches, lava) in it or beside it (an opaque snow block
 * keeps no light of its own). */
static int warmth(const vx_world *w, int x, int y, int z) {
    static const int d[7][3] = {{0, 0, 0}, {1, 0, 0}, {-1, 0, 0}, {0, 1, 0}, {0, -1, 0}, {0, 0, 1}, {0, 0, -1}};
    int best = 0;
    for (int k = 0; k < 7; ++k) {
        int nx = x + d[k][0], ny = y + d[k][1], nz = z + d[k][2];
        if (!inside(w, nx, ny, nz)) continue;
        int l = w->light[at(w, nx, ny, nz)] & 15;
        if (l > best) best = l;
    }
    return best;
}

/* Snow and ice by warm light melt: in the box [x0, x1) x [z0, z1), every snow layer, snow block (the full
 * block of kind layer) and ice block whose warmth (block light, see warmth) is at least warm melts a step
 * with chance rate * (warmth - warm + 1) / (16 - warm): a layer gets thinner (and goes), a snow block
 * becomes fifteen layers, ice turns back into water; a layer melting away may leave a puddle
 * (vx_define_puddles). Returns how many blocks changed. */
VX_API int vx_thaw(vx_world *w, int layer, int x0, int z0, int x1, int z1, int warm, float rate) {
    if (layer < 1 || layer > 255 || !(w->kind[layer].flags & F_LAYER)) return 0;
    if (x0 < 0) x0 = 0;
    if (z0 < 0) z0 = 0;
    if (x1 > w->sx) x1 = w->sx;
    if (z1 > w->sz) z1 = w->sz;
    if (warm < 1) warm = 1;
    if (warm > 15) warm = 15;
    int full = w->kind[layer].full, changed = 0;
    for (int x = x0; x < x1; ++x)
        for (int z = z0; z < z1; ++z) {
            int col = at(w, x, 0, z);
            for (int y = 0; y < w->sy; ++y) {
                int id = w->id[col + y];
                if (id != layer && (id != full || !full) && (id != w->ice || !w->ice)) continue;
                int heat = warmth(w, x, y, z);
                if (heat < warm) continue;
                float p = rate * (float)(heat - warm + 1) / (float)(16 - warm);
                if ((next_rand(w) & 0xFFFF) >= (uint32_t)(p * 65536.0f)) continue;
                if (id == layer) {
                    vx_set(w, x, y, z, w->meta[col + y] > 1 ? layer : 0, w->meta[col + y] - 1);
                    meltwater(w, x, y, z);
                } else if (id == full) vx_set(w, x, y, z, layer, 15);
                else vx_set(w, x, y, z, w->ice_water, 8);
                ++changed;
            }
        }
    return changed;
}

/* ------------------------------------------------------------------ meshing */

/* Water a level or two deep on solid ground, with nothing deeper beside it or more water above: a puddle,
 * drawn as a thin sheet with the snow layers (mesh_layers) rather than as a half block. */
static int thin_water(const vx_world *w, int x, int y, int z) {
    int i = at(w, x, y, z), id = w->id[i];
    if (!(w->kind[id].flags & F_WATER) || w->meta[i] > 2 || y < 1) return 0;
    if (!(w->kind[w->id[i - 1]].flags & F_SOLID) || (y + 1 < w->sy && w->id[i + 1] == id)) return 0;
    static const int d[4][2] = {{1, 0}, {-1, 0}, {0, 1}, {0, -1}};
    for (int k = 0; k < 4; ++k) {
        int nx = x + d[k][0], nz = z + d[k][1];
        if (!inside(w, nx, y, nz)) continue;
        int n = at(w, nx, y, nz);
        if (w->id[n] == id && w->meta[n] > 2) return 0;
    }
    return 1;
}

static int geom_of(const vx_world *w, int id, int meta, int above) {
    int g = w->kind[id].geom;
    if ((w->kind[id].flags & F_FLUID) && meta < 8 && above != id) return meta <= 4 ? STBVOX_GEOM_slab_lower : g;
    return g;
}

/* Layer quads: 4 vertices of 9 floats each: position in stb_voxel_render's space (x, z, y up), texture u, v
 * and layer, and the face's normal (same space). */
#define LAYER_FLOATS 36

static int layer_quad(vx_bytes *out, const float c[4][3], float v0, float v1, int tex, float nx, float ny,
                      float nz) {
    float q[LAYER_FLOATS];
    static const float us[4] = {0, 1, 1, 0};
    for (int k = 0; k < 4; ++k) {
        float *o = q + k * 9;
        o[0] = c[k][0]; o[1] = c[k][2]; o[2] = c[k][1];
        o[3] = us[k]; o[4] = k < 2 ? v0 : v1; o[5] = (float)tex;
        o[6] = nx; o[7] = nz; o[8] = ny;
    }
    return bytes_append(out, (const uint8_t *)q, sizeof(q));
}

/* Meshes the layered blocks (snow) of chunk (cx, cz): stb_voxel_render can't make a block a sixteenth
 * high, so they get their own quads (vx_layer_quads, vx_layer_data). Returns 0 if out of memory. */
static int mesh_layers(vx_world *w, int cx, int cz) {
    w->layer_out.len = 0;
    w->layer_quads = 0;
    static const int dirs[4][3] = {{1, 0, 0}, {0, 0, 1}, {-1, 0, 0}, {0, 0, -1}};  /* east north west south */
    for (int x = cx * CHUNK; x < cx * CHUNK + CHUNK && x < w->sx; ++x)
        for (int z = cz * CHUNK; z < cz * CHUNK + CHUNK && z < w->sz; ++z) {
            int col = at(w, x, 0, z);
            for (int y = 0; y < w->sy; ++y) {
                int id = w->id[col + y];
                if ((w->kind[id].flags & F_WATER) && thin_water(w, x, y, z)) {  /* a puddle: its top */
                    float top = y + w->meta[col + y] / 16.0f;
                    const float c[4][3] = {{x, top, z}, {x + 1, top, z}, {x + 1, top, z + 1}, {x, top, z + 1}};
                    if (!layer_quad(&w->layer_out, c, 0, 1, w->tex[id][4], 0, 1, 0)) return 0;
                    w->layer_quads++;
                    continue;
                }
                if (!(w->kind[id].flags & F_LAYER) || !w->meta[col + y]) continue;
                float h = w->meta[col + y] / 16.0f, top = y + h;
                /* the top */
                if (y + 1 >= w->sy || !(w->kind[w->id[col + y + 1]].flags & F_OPAQUE)) {
                    const float c[4][3] = {{x, top, z}, {x + 1, top, z}, {x + 1, top, z + 1}, {x, top, z + 1}};
                    if (!layer_quad(&w->layer_out, c, 0, 1, w->tex[id][4], 0, 1, 0)) return 0;
                    w->layer_quads++;
                }
                /* the sides, down to the neighbour's own layers */
                for (int d = 0; d < 4; ++d) {
                    int nx = x + dirs[d][0], nz = z + dirs[d][2];
                    if (!inside(w, nx, y, nz)) continue;
                    int ni = at(w, nx, y, nz), nid = w->id[ni];
                    if (w->kind[nid].flags & F_OPAQUE) continue;
                    float lo = y + ((w->kind[nid].flags & F_LAYER) ? w->meta[ni] / 16.0f : 0.0f);
                    if (lo >= top) continue;
                    float ax = x + (dirs[d][0] > 0), az = z + (dirs[d][2] > 0);
                    float bx = ax + (dirs[d][2] != 0 ? 1.0f : 0.0f), bz = az + (dirs[d][0] != 0 ? 1.0f : 0.0f);
                    const float c[4][3] = {{ax, lo, az}, {bx, lo, bz}, {bx, top, bz}, {ax, top, az}};
                    if (!layer_quad(&w->layer_out, c, 1.0f - (lo - y), 1.0f - h, w->tex[id][d],
                                    (float)dirs[d][0], 0, (float)dirs[d][2]))
                        return 0;
                    w->layer_quads++;
                }
                /* the bottom, over anything that can be seen through */
                if (y > 0 && !(w->kind[w->id[col + y - 1]].flags & F_OPAQUE)) {
                    const float c[4][3] = {{x, y, z}, {x, y, z + 1}, {x + 1, y, z + 1}, {x + 1, y, z}};
                    if (!layer_quad(&w->layer_out, c, 0, 1, w->tex[id][5], 0, -1, 0)) return 0;
                    w->layer_quads++;
                }
            }
        }
    return 1;
}

VX_API int vx_layer_quads(vx_world *w) { return w->layer_quads; }

VX_API uint8_t *vx_layer_data(vx_world *w) { return w->layer_out.data; }

/* Meshes chunk (cx, cz) (16 x 16 columns, the world's full height): mesh 0 holds the opaque faces, mesh 1
 * the blended ones (vx_mesh_quads, vx_mesh_data). Clears the chunk's dirty mark. Returns 1, or 0 if out of
 * memory. */
VX_API int vx_mesh_chunk(vx_world *w, int cx, int cz) {
    if (cx < 0 || cz < 0 || cx >= w->ncx || cz >= w->ncz) return 0;
    int sy = w->sy, PZ = sy + 2, P = CHUNK + 2;
    for (int px = 0; px < P; ++px)
        for (int pz = 0; pz < P; ++pz) {
            int wx = cx * CHUNK + px - 1, wz = cz * CHUNK + pz - 1;
            int base = (px * P + pz) * PZ;
            int in = wx >= 0 && wz >= 0 && wx < w->sx && wz < w->sz;
            if (!in) {
                memset(w->pad_type + base, 0, (size_t)PZ);
                memset(w->pad_geom + base, 0, (size_t)PZ);
                memset(w->pad_light + base, 255, (size_t)PZ);
                continue;
            }
            int col = at(w, wx, 0, wz);
            /* below the world: as the bottom block, so its underside isn't drawn */
            w->pad_type[base] = w->id[col];
            w->pad_geom[base] = (uint8_t)STBVOX_MAKE_GEOMETRY(w->kind[w->id[col]].geom, 0, 0);
            w->pad_light[base] = 0;
            for (int y = 0; y < sy; ++y) {
                int id = w->id[col + y];
                int above = y + 1 < sy ? w->id[col + y + 1] : 0;
                if ((w->kind[id].flags & F_WATER) && w->meta[col + y] <= 2 && thin_water(w, wx, y, wz))
                    id = 0;  /* a puddle: drawn by mesh_layers */
                w->pad_type[base + 1 + y] = (uint8_t)id;
                int geom = geom_of(w, id, w->meta[col + y], above);
                w->pad_geom[base + 1 + y] = (uint8_t)STBVOX_MAKE_GEOMETRY(geom, 0, 0);
                w->pad_light[base + 1 + y] = (w->kind[id].flags & F_OPAQUE) ? 0 : 255;  /* occlusion only */
            }
            w->pad_type[base + PZ - 1] = 0;
            w->pad_geom[base + PZ - 1] = 0;
            w->pad_light[base + PZ - 1] = 255;
        }
    for (int k = 0; k < 256; ++k) see_through[k] = k && !(w->kind[k].flags & F_OPAQUE);
    stbvox_mesh_maker *mm = &w->mm;
    stbvox_init_mesh_maker(mm);
    stbvox_input_description *in = stbvox_get_input_description(mm);
    memset(in, 0, sizeof(*in));
    in->blocktype = w->pad_type;
    in->geometry = w->pad_geom;
    in->lighting = w->pad_light;
    in->block_tex1_face = w->tex;
    in->block_color_face = w->color;
    in->block_selector = w->selector;
    stbvox_set_input_stride(mm, P * PZ, PZ);
    stbvox_set_input_range(mm, 1, 1, 1, P - 1, P - 1, PZ - 1);
    stbvox_set_mesh_coordinates(mm, cx * CHUNK - 1, cz * CHUNK - 1, -1);
    w->out[0].len = w->out[1].len = 0;
    for (;;) {      /* the buffers go in every time round: stbvox_reset_buffers forgets them */
        for (int m = 0; m < 2; ++m) stbvox_set_buffer(mm, m, 0, w->scratch[m], SCRATCH_QUADS * QUAD_BYTES);
        int done = stbvox_make_mesh(mm);
        for (int m = 0; m < 2; ++m) {
            size_t n = (size_t)stbvox_get_quad_count(mm, m) * QUAD_BYTES;
            if (n && !bytes_append(&w->out[m], w->scratch[m], n)) return 0;
        }
        if (done) break;
        stbvox_reset_buffers(mm);
    }
    w->quads[0] = (int)(w->out[0].len / QUAD_BYTES);
    w->quads[1] = (int)(w->out[1].len / QUAD_BYTES);
    stbvox_get_transform(mm, w->transform);
    if (!mesh_layers(w, cx, cz)) return 0;
    w->dirty[cx * w->ncz + cz] = 0;
    return 1;
}

VX_API int vx_mesh_quads(vx_world *w, int mesh) { return w->quads[mesh & 1]; }

VX_API uint8_t *vx_mesh_data(vx_world *w, int mesh) { return w->out[mesh & 1].data; }

/* The last mesh's 'transform' uniform: 9 floats (scale, translate, texture translate). */
VX_API void vx_mesh_transform(vx_world *w, float *out9) { memcpy(out9, w->transform, sizeof(w->transform)); }

/* ------------------------------------------------------------------ rays and boxes */

/* Walks a ray through the blocks (Amanatides & Woo). Hits blocks with F_TARGET, and fluids too if
 * fluids is set. out: x, y, z of the block, x, y, z of the empty block before it (where a block would be
 * placed), its id. Returns 1 on a hit within dist, else 0. *t gets the distance. */
VX_API int vx_raycast(vx_world *w, float ox, float oy, float oz, float dx, float dy, float dz, float dist, int fluids,
                      int *out, float *t_out) {
    float len = sqrtf(dx * dx + dy * dy + dz * dz);
    if (len < 1e-6f) return 0;
    dx /= len; dy /= len; dz /= len;
    int x = (int)floorf(ox), y = (int)floorf(oy), z = (int)floorf(oz);
    int px = x, py = y, pz = z;
    int stx = dx > 0 ? 1 : -1, sty = dy > 0 ? 1 : -1, stz = dz > 0 ? 1 : -1;
    float tdx = fabsf(dx) > 1e-9f ? fabsf(1.0f / dx) : 1e30f;
    float tdy = fabsf(dy) > 1e-9f ? fabsf(1.0f / dy) : 1e30f;
    float tdz = fabsf(dz) > 1e-9f ? fabsf(1.0f / dz) : 1e30f;
    float tmx = fabsf(dx) > 1e-9f ? ((dx > 0 ? (x + 1 - ox) : (ox - x)) * tdx) : 1e30f;
    float tmy = fabsf(dy) > 1e-9f ? ((dy > 0 ? (y + 1 - oy) : (oy - y)) * tdy) : 1e30f;
    float tmz = fabsf(dz) > 1e-9f ? ((dz > 0 ? (z + 1 - oz) : (oz - z)) * tdz) : 1e30f;
    float t = 0;
    while (t <= dist) {
        if (inside(w, x, y, z)) {
            int id = w->id[at(w, x, y, z)];
            int f = w->kind[id].flags;
            if (id && ((f & F_TARGET) || (fluids && (f & F_FLUID)))) {
                out[0] = x; out[1] = y; out[2] = z;
                out[3] = px; out[4] = py; out[5] = pz;
                out[6] = id;
                if (t_out) *t_out = t;
                return 1;
            }
        }
        px = x; py = y; pz = z;
        if (tmx < tmy && tmx < tmz) { x += stx; t = tmx; tmx += tdx; }
        else if (tmy < tmz) { y += sty; t = tmy; tmy += tdy; }
        else { z += stz; t = tmz; tmz += tdz; }
    }
    return 0;
}

static int solid_at(const vx_world *w, int x, int y, int z) {
    if (y < 0) return 1;
    if (x < 0 || z < 0 || x >= w->sx || z >= w->sz) return 1;  /* the world's edge is a wall */
    if (y >= w->sy) return 0;
    return (w->kind[w->id[at(w, x, y, z)]].flags & F_SOLID) != 0;
}

/* The height of a block's solid part in its cell: 1, a layer's sixteenths, or 0 if it isn't solid. */
static float solid_height(const vx_world *w, int x, int y, int z) {
    if (!solid_at(w, x, y, z)) return 0.0f;
    if (!inside(w, x, y, z)) return 1.0f;
    int i = at(w, x, y, z);
    return (w->kind[w->id[i]].flags & F_LAYER) ? w->meta[i] / 16.0f : 1.0f;
}

#include "andopy_bits.h"

/* Whether any solid block overlaps the box [x0,x1) x [y0,y1) x [z0,z1) (a layer only up to its top). */
VX_API int vx_box_solid(vx_world *w, float x0, float y0, float z0, float x1, float y1, float z1) {
    int ax = (int)floorf(x0), ay = (int)floorf(y0), az = (int)floorf(z0);
    int bx = (int)floorf(x1 - 1e-4f), by = (int)floorf(y1 - 1e-4f), bz = (int)floorf(z1 - 1e-4f);
    for (int x = ax; x <= bx; ++x)
        for (int y = ay; y <= by; ++y)
            for (int z = az; z <= bz; ++z) {
                float h = solid_height(w, x, y, z);
                if (h > 0.0f && y0 < y + h) return 1;
            }
    return 0;
}

/* The top of the highest solid part in row y under the box's footprint (y + 1 for a full block). */
static float floor_top(vx_world *w, float x0, float z0, float x1, float z1, int y) {
    float top = (float)y + 1.0f, best = -1.0f;
    for (int x = (int)floorf(x0); x <= (int)floorf(x1 - 1e-4f); ++x)
        for (int z = (int)floorf(z0); z <= (int)floorf(z1 - 1e-4f); ++z) {
            float h = solid_height(w, x, y, z);
            if (h > 0.0f && y + h > best) best = y + h;
        }
    return best < 0.0f ? top : best;
}

/* Fluids the box touches: bit 0 water, bit 1 lava. */
VX_API int vx_box_fluids(vx_world *w, float x0, float y0, float z0, float x1, float y1, float z1) {
    int ax = (int)floorf(x0), ay = (int)floorf(y0), az = (int)floorf(z0);
    int bx = (int)floorf(x1 - 1e-4f), by = (int)floorf(y1 - 1e-4f), bz = (int)floorf(z1 - 1e-4f);
    int out = 0;
    for (int x = ax; x <= bx; ++x)
        for (int y = ay; y <= by; ++y)
            for (int z = az; z <= bz; ++z) {
                if (!inside(w, x, y, z)) continue;
                int i = at(w, x, y, z);
                int f = w->kind[w->id[i]].flags;
                if (!(f & F_FLUID)) continue;
                /* a shallow fluid only fills the bottom of its block */
                int full = w->meta[i] >= 8 || (y + 1 < w->sy && w->id[i + 1] == w->id[i]);
                float top = y + (full ? 1.0f : w->meta[i] / 8.0f);
                if (y0 >= top) continue;
                out |= (f & F_WATER) ? 1 : 0;
                out |= (f & F_LAVA) ? 2 : 0;
            }
    return out;
}

/* Moves a box standing at pos (the middle of its bottom; half its width, its height) by delta, a little
 * at a time and an axis at a time, stopping at solid blocks. pos is updated. Returns flags: 1 hit along x,
 * 2 landed (hit going down), 4 hit its head, 8 hit along z. step: how high it may step up onto a block
 * while on the ground (0 for none). */
VX_API int vx_move(vx_world *w, float *pos, float half, float height, const float *delta, float step) {
    int hit = 0;
    float d[3] = {delta[0], delta[1], delta[2]};
    float m = fmaxf(fabsf(d[0]), fmaxf(fabsf(d[1]), fabsf(d[2])));
    int n = (int)ceilf(m / 0.4f);
    if (n < 1) n = 1;
    const float eps = 1e-3f;
    for (int s = 0; s < n; ++s) {
        static const int order[3] = {1, 0, 2};
        for (int k = 0; k < 3; ++k) {
            int a = order[k];
            float v = d[a] / n;
            if (v == 0) continue;
            float p[3] = {pos[0], pos[1], pos[2]};
            p[a] += v;
            if (!vx_box_solid(w, p[0] - half, p[1], p[2] - half, p[0] + half, p[1] + height, p[2] + half)) {
                pos[a] = p[a];
                continue;
            }
            if (a != 1 && step > 0 && (hit & 2)) {
                /* step up onto a low block */
                float y = pos[1] + step;
                if (!vx_box_solid(w, p[0] - half, y, p[2] - half, p[0] + half, y + height, p[2] + half)) {
                    while (y - 0.05f > pos[1] &&
                           !vx_box_solid(w, p[0] - half, y - 0.05f, p[2] - half,
                                         p[0] + half, y - 0.05f + height, p[2] + half))
                        y -= 0.05f;
                    pos[a] = p[a];
                    pos[1] = y;
                    continue;
                }
            }
            /* snap against the block face */
            if (a == 1) {
                if (v < 0) {
                    pos[1] = floor_top(w, p[0] - half, p[2] - half, p[0] + half, p[2] + half, (int)floorf(p[1])) + eps;
                    if (pos[1] > p[1] - v) pos[1] = p[1] - v;
                    hit |= 2;
                }
                else {
                    pos[1] = floorf(p[1] + height) - height - eps;
                    if (pos[1] < p[1] - v) pos[1] = p[1] - v;
                    hit |= 4;
                }
                d[1] = 0;
            } else {
                float lo = p[a] - half, hi = p[a] + half;
                if (v < 0) { float s2 = floorf(lo) + 1.0f + half + eps; pos[a] = s2 > pos[a] ? pos[a] : s2; }
                else { float s2 = floorf(hi) - half - eps; pos[a] = s2 < pos[a] ? pos[a] : s2; }
                hit |= a == 0 ? 1 : 8;
                d[a] = 0;
            }
        }
    }
    return hit;
}

/* ------------------------------------------------------------------ shaders and uniforms */

VX_API const char *vx_shader(int which) {
    return which == 0 ? stbvox_get_vertex_shader() : which == 1 ? stbvox_get_fragment_shader()
                                                                 : stbvox_get_fragment_shader_alpha_only();
}

/* A uniform's info (STBVOX_UNIFORM_*): type, floats per element, array length, its name and default
 * values (or NULL). Returns 0 if the uniform isn't used. */
VX_API int vx_uniform(int which, int *type, int *per, int *count, const char **name, const float **defaults) {
    stbvox_uniform_info u;
    if (!stbvox_get_uniform_info(&u, which)) return 0;
    *type = u.type;
    *per = u.bytes_per_element / 4;
    *count = u.array_length;
    *name = u.name;
    *defaults = u.default_value;
    return 1;
}

/* ------------------------------------------------------------------ images */

/* Decodes a PNG, JPEG, BMP or TGA from memory into RGBA; free it with vx_image_free. */
VX_API uint8_t *vx_image_load(const uint8_t *data, int len, int *w, int *h) {
    int n;
    return stbi_load_from_memory(data, len, w, h, &n, 4);
}

VX_API void vx_image_free(uint8_t *pixels) { stbi_image_free(pixels); }

VX_API const char *vx_image_error(void) { return stbi_failure_reason(); }
