/* andopy_texel: the native half of texel splatting for andopy_texel.py.

Texel splatting (Dylan Ebert, "Texel Splatting: Perspective-Stable 3D Pixel Art", arXiv 2603.14587; reference
implementation MIT licensed, github.com/dylanebert/texel-splatting) renders a scene into a cube probe from a
fixed, grid-snapped origin, shades each probe texel, and draws every texel as a world-space quad. Pixels then
stay put as the camera turns (the cube is indexed by direction) and moves (the origin only changes when the
camera crosses a grid cell).

Python captures a probe on the GPU (OpenGL ES 3: lit colour, Chebyshev depth, object id and normal for each
texel of six faces, side by side in one row) and reads it back; tx_splat turns it into quads here: world
positions from the depth, depth-edge masks that decide how far each quad may grow past its texel, outlines
where object ids or normals change, OKLab posterizing, and culling to a camera for the eye probe. A small
BVH (tx_bvh_*) answers ray casts against the same triangles, for games (ground, walls, line of sight).

No GL here: Python draws the quads. Built into libandopy_voxel with the other small native helpers. */

#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#ifdef _WIN32
#define API __declspec(dllexport)
#else
#define API __attribute__((visibility("default")))
#endif

/* ------------------------------------------------------------------------------------------------ faces */
/* Face f looks along F; screen x is R and screen y is U (R = F x U). Texel (px, py), py = 0 the bottom row,
   has direction F + (2u - 1) R + (2v - 1) U with u = (px + 0.5) / n, v = (py + 0.5) / n. andopy_texel.py
   builds its capture cameras from the same table. */
static const float FACES[6][9] = {
    /* F            R             U */
    {1, 0, 0,    0, 0, 1,     0, 1, 0},
    {-1, 0, 0,   0, 0, -1,    0, 1, 0},
    {0, 1, 0,    -1, 0, 0,    0, 0, -1},
    {0, -1, 0,   -1, 0, 0,    0, 0, 1},
    {0, 0, 1,    -1, 0, 0,    0, 1, 0},
    {0, 0, -1,   1, 0, 0,     0, 1, 0},
};

API const float *tx_faces(void) { return &FACES[0][0]; }

static void face_dir(int f, float a, float b, float *out) {   /* a, b in -1..1 (and past, for corners) */
    const float *t = FACES[f];
    for (int k = 0; k < 3; k++) out[k] = t[k] + a * t[3 + k] + b * t[6 + k];
}

/* ------------------------------------------------------------------------------------------------ OKLab */
static float srgb_to_linear(float c) { return c <= 0.04045f ? c / 12.92f : powf((c + 0.055f) / 1.055f, 2.4f); }
static float linear_to_srgb(float c) {
    if (c <= 0.0f) return 0.0f;
    return c <= 0.0031308f ? c * 12.92f : 1.055f * powf(c, 1.0f / 2.4f) - 0.055f;
}

static void to_oklab(const float *c, float *lab) {
    float l = 0.4122214708f * c[0] + 0.5363325363f * c[1] + 0.0514459929f * c[2];
    float m = 0.2119034982f * c[0] + 0.6806995451f * c[1] + 0.1073969566f * c[2];
    float s = 0.0883024619f * c[0] + 0.2817188376f * c[1] + 0.6299787005f * c[2];
    l = cbrtf(fmaxf(l, 0.0f)); m = cbrtf(fmaxf(m, 0.0f)); s = cbrtf(fmaxf(s, 0.0f));
    lab[0] = 0.2104542553f * l + 0.7936177850f * m - 0.0040720468f * s;
    lab[1] = 1.9779984951f * l - 2.4285922050f * m + 0.4505937099f * s;
    lab[2] = 0.0259040371f * l + 0.7827717662f * m - 0.8086757660f * s;
}

static void from_oklab(const float *lab, float *c) {
    float l = lab[0] + 0.3963377774f * lab[1] + 0.2158037573f * lab[2];
    float m = lab[0] - 0.1055613458f * lab[1] - 0.0638541728f * lab[2];
    float s = lab[0] - 0.0894841775f * lab[1] - 1.2914855480f * lab[2];
    l = l * l * l; m = m * m * m; s = s * s * s;
    c[0] = fmaxf(4.0767416621f * l - 3.3077115913f * m + 0.2309699292f * s, 0.0f);
    c[1] = fmaxf(-1.2684380046f * l + 2.6097574011f * m - 0.3413193965f * s, 0.0f);
    c[2] = fmaxf(-0.0041960863f * l - 0.7034186147f * m + 1.7076147010f * s, 0.0f);
}

/* An sRGB colour (0..1) with its OKLab lightness shifted by shift bands and quantized to bands steps (as the
   reference's posterize: a slight warm/cool tilt with lightness); bands 0 leaves the colour as it is. */
static void posterize(const float *in, float bands, float shift, float *out) {
    if (bands <= 0.0f && shift == 0.0f) { memcpy(out, in, 3 * sizeof(float)); return; }
    float lin[3] = {srgb_to_linear(in[0]), srgb_to_linear(in[1]), srgb_to_linear(in[2])}, lab[3], rgb[3];
    to_oklab(lin, lab);
    float b = bands > 0.0f ? bands : 32.0f;
    lab[0] += shift / b;
    float L = fminf(fmaxf(lab[0], 0.0f), 1.0f);
    if (bands > 0.0f) {
        lab[0] = floorf(L * bands + 0.5f) / bands;
        lab[2] += (lab[0] - 0.5f) * 0.05f;
    } else lab[0] = L;
    from_oklab(lab, rgb);
    for (int k = 0; k < 3; k++) out[k] = fminf(fmaxf(linear_to_srgb(rgb[k]), 0.0f), 1.0f);
}

/* rgb: n * 3 floats (sRGB 0..1), posterized in place. */
API void tx_posterize(float *rgb, int n, float bands, float shift) {
    for (int i = 0; i < n; i++) posterize(rgb + 3 * i, bands, shift, rgb + 3 * i);
}

/* ------------------------------------------------------------------------------------------------ splats */
typedef struct {
    int n;              /* texels along a face's side */
    int faces;          /* bit f: build face f */
    float origin[3];    /* the probe's origin */
    float near, far;    /* depth range the capture packed into 24 bits */
    float bands;        /* OKLab lightness steps (0: no posterizing) */
    int outlines;       /* 1: darken silhouettes, lighten creases */
    float expansion;    /* how far quads grow past their texel where the depth jumps (in texels) */
    int cull;           /* 1: keep only texels in view of clip (a row-major 4x4 view-projection) */
    float clip[16];
    float margin, slack;
} TxProbe;

/* Buffers are glReadPixels rows (bottom first) of a 6n x n image, face f in columns f*n .. f*n+n-1.
   colour: lit sRGB and (alpha) unused. geo: depth in rgb (24 bits, r high: 0 near .. 1 far), object id in a
   (0: nothing, the sky). normal: octahedral x in r (high) g (low), y in b (high) a (low). */
typedef struct {
    const uint8_t *colour, *geo, *normal;
} TxBuffers;

static inline int at(const TxProbe *p, int f, int x, int y) { return (y * 6 * p->n + f * p->n + x) * 4; }

static inline float depth_of(const uint8_t *g) {
    return (float)(((uint32_t)g[0] << 16) | ((uint32_t)g[1] << 8) | g[2]) / 16777215.0f;
}

static void normal_of(const uint8_t *e, float *n) {
    float x = ((e[0] << 8) | e[1]) / 65535.0f * 2.0f - 1.0f, y = ((e[2] << 8) | e[3]) / 65535.0f * 2.0f - 1.0f;
    float z = 1.0f - fabsf(x) - fabsf(y);
    if (z < 0.0f) {
        float ox = x, oy = y;
        x = (1.0f - fabsf(oy)) * (ox >= 0.0f ? 1.0f : -1.0f);
        y = (1.0f - fabsf(ox)) * (oy >= 0.0f ? 1.0f : -1.0f);
    }
    float l = sqrtf(x * x + y * y + z * z);
    n[0] = x / l; n[1] = y / l; n[2] = z / l;
}

static int in_view(const TxProbe *p, const float *w) {
    const float *m = p->clip;
    float cx = m[0] * w[0] + m[1] * w[1] + m[2] * w[2] + m[3];
    float cy = m[4] * w[0] + m[5] * w[1] + m[6] * w[2] + m[7];
    float cw = m[12] * w[0] + m[13] * w[1] + m[14] * w[2] + m[15];
    float lim = cw * (1.0f + p->margin) + p->slack;
    return cw > -p->slack && fabsf(cx) <= lim && fabsf(cy) <= lim;
}

#define SAME_DEPTH 0.002f    /* neighbours this close (relative) are one surface: quads barely overlap there */
#define CREASE 0.7f          /* normals further apart than this (cosine) make a crease outline */

/* 1: a silhouette (darken), 2: a crease facing the probe (lighten), 0: nothing. */
static int edge_at(const TxProbe *p, const TxBuffers *b, int f, int x, int y, float d, const float *nrm,
                   const float *view) {
    static const int OFF[4][2] = {{1, 0}, {-1, 0}, {0, 1}, {0, -1}};
    int id = b->geo[at(p, f, x, y) + 3];
    for (int i = 0; i < 4; i++) {
        int nx = x + OFF[i][0], ny = y + OFF[i][1];
        if (nx < 0 || ny < 0 || nx >= p->n || ny >= p->n) continue;
        const uint8_t *g = b->geo + at(p, f, nx, ny);
        if (g[3] != 0 && g[3] != id) {
            if (d <= depth_of(g)) return 1;
            continue;
        }
        if (g[3] == 0) continue;
        float nn[3];
        normal_of(b->normal + at(p, f, nx, ny), nn);
        if (nrm[0] * nn[0] + nrm[1] * nn[1] + nrm[2] * nn[2] < CREASE) {
            float a = nrm[0] * view[0] + nrm[1] * view[1] + nrm[2] * view[2];
            float c = nn[0] * view[0] + nn[1] * view[1] + nn[2] * view[2];
            return a > c ? 2 : 1;
        }
    }
    return 0;
}

/* Quads for every covered texel of the probe's chosen faces: 4 vertices each, a vertex 4 floats (x, y, z and
   the colour's RGB8 bytes and the texel's object id in the fourth). Returns how many quads were written
   (at most cap). */
API int tx_splat(const TxProbe *p, const TxBuffers *b, float *out, int cap) {
    int n = p->n, count = 0;
    float half = 0.5f / n, grow = half + p->expansion / n, snug = half * 1.15f;
    for (int f = 0; f < 6; f++) {
        if (!(p->faces & (1 << f))) continue;
        for (int y = 0; y < n; y++) {
            for (int x = 0; x < n; x++) {
                const uint8_t *g = b->geo + at(p, f, x, y);
                if (g[3] == 0) continue;
                float d01 = depth_of(g), d = p->near + d01 * (p->far - p->near);
                float u = (x + 0.5f) / n, v = (y + 0.5f) / n, dir[3], w[3];
                face_dir(f, 2 * u - 1, 2 * v - 1, dir);
                for (int k = 0; k < 3; k++) w[k] = p->origin[k] + dir[k] * d;
                if (p->cull && !in_view(p, w)) continue;
                if (count >= cap) return count;
                /* toward a face's edge the quads are seen slantwise, and seams between quads of one surface open
                   into hairline cracks once the camera moves off the origin: grow those sides a little more there
                   (the reference's halfTexel * 1.15 + 0.0005 * tan(theta)) */
                float cos_t = fmaxf(1.0f / sqrtf(dir[0] * dir[0] + dir[1] * dir[1] + dir[2] * dir[2]), 0.14f);
                float snug_here = snug + 0.0005f * sqrtf(1.0f - cos_t * cos_t) / cos_t;
                /* how far each side may grow: freely where the neighbour's depth jumps (the depth test sorts
                   the overlap), just past the texel where it is the same surface (no z-fighting) */
                float hs[4];   /* left, right, bottom, top */
                static const int OFF[4][2] = {{-1, 0}, {1, 0}, {0, -1}, {0, 1}};
                for (int i = 0; i < 4; i++) {
                    int nx = x + OFF[i][0], ny = y + OFF[i][1];
                    int same = 1;
                    if (nx >= 0 && ny >= 0 && nx < n && ny < n) {
                        const uint8_t *h = b->geo + at(p, f, nx, ny);
                        if (h[3] == 0) same = 1;   /* sky: nothing behind to cover, so don't spill into it */
                        else {
                            float e = depth_of(h);
                            if (fabsf(d01 - e) / fmaxf(fmaxf(d01, e), 1e-6f) >= SAME_DEPTH) same = 0;
                        }
                    }
                    hs[i] = same ? snug_here : grow;
                }
                /* colour: lit on the GPU, outlined and posterized here */
                const uint8_t *c = b->colour + at(p, f, x, y);
                float rgb[3] = {c[0] / 255.0f, c[1] / 255.0f, c[2] / 255.0f}, shift = 0.0f;
                if (p->outlines) {
                    float nrm[3], view[3], vl;
                    normal_of(b->normal + at(p, f, x, y), nrm);
                    for (int k = 0; k < 3; k++) view[k] = p->origin[k] - w[k];
                    vl = sqrtf(view[0] * view[0] + view[1] * view[1] + view[2] * view[2]) + 1e-9f;
                    for (int k = 0; k < 3; k++) view[k] /= vl;
                    int e = edge_at(p, b, f, x, y, d01, nrm, view);
                    shift = e == 1 ? -1.0f : e == 2 ? 1.0f : 0.0f;
                }
                posterize(rgb, p->bands, shift, rgb);
                uint8_t rgba[4] = {(uint8_t)(rgb[0] * 255.0f + 0.5f), (uint8_t)(rgb[1] * 255.0f + 0.5f),
                                   (uint8_t)(rgb[2] * 255.0f + 0.5f), g[3]};   /* alpha: the object id */
                float packed;
                memcpy(&packed, rgba, 4);
                float cu[4] = {u - hs[0], u + hs[1], u + hs[1], u - hs[0]};
                float cv[4] = {v - hs[2], v - hs[2], v + hs[3], v + hs[3]};
                float *o = out + (size_t)count * 16;
                for (int k = 0; k < 4; k++) {
                    float cd[3];
                    face_dir(f, 2 * cu[k] - 1, 2 * cv[k] - 1, cd);
                    o[k * 4 + 0] = p->origin[0] + cd[0] * d;
                    o[k * 4 + 1] = p->origin[1] + cd[1] * d;
                    o[k * 4 + 2] = p->origin[2] + cd[2] * d;
                    o[k * 4 + 3] = packed;
                }
                count++;
            }
        }
    }
    return count;
}

/* ------------------------------------------------------------------------------------------------ BVH */
typedef struct { float lo[3], hi[3]; int left, count; } Node;   /* count 0: inner, children left, left+1 */
typedef struct { Node *nodes; int n_nodes; float *tris; int *ids; int n; } Bvh;

static void tri_bounds(const float *t, float *lo, float *hi) {
    for (int k = 0; k < 3; k++) {
        lo[k] = fminf(t[k], fminf(t[3 + k], t[6 + k]));
        hi[k] = fmaxf(t[k], fmaxf(t[3 + k], t[6 + k]));
    }
}

static float area(const float *lo, const float *hi) {
    float x = hi[0] - lo[0], y = hi[1] - lo[1], z = hi[2] - lo[2];
    return x < 0 ? 0 : 2 * (x * y + y * z + z * x);
}

#define BINS 12
#define LEAF 4

static void build(Bvh *b, int node, int first, int count, const float *cent, const float *blo, const float *bhi) {
    Node *nd = &b->nodes[node];
    for (int k = 0; k < 3; k++) { nd->lo[k] = 1e30f; nd->hi[k] = -1e30f; }
    float clo[3] = {1e30f, 1e30f, 1e30f}, chi[3] = {-1e30f, -1e30f, -1e30f};
    for (int i = first; i < first + count; i++) {
        int t = b->ids[i];
        for (int k = 0; k < 3; k++) {
            nd->lo[k] = fminf(nd->lo[k], blo[t * 3 + k]); nd->hi[k] = fmaxf(nd->hi[k], bhi[t * 3 + k]);
            clo[k] = fminf(clo[k], cent[t * 3 + k]); chi[k] = fmaxf(chi[k], cent[t * 3 + k]);
        }
    }
    nd->left = first; nd->count = count;
    if (count <= LEAF) return;
    /* binned SAH over the widest centroid axis */
    int axis = 0;
    for (int k = 1; k < 3; k++) if (chi[k] - clo[k] > chi[axis] - clo[axis]) axis = k;
    float extent = chi[axis] - clo[axis];
    if (extent <= 1e-9f) return;
    int bn[BINS] = {0};
    float bl[BINS][3], bh[BINS][3];
    for (int i = 0; i < BINS; i++) for (int k = 0; k < 3; k++) { bl[i][k] = 1e30f; bh[i][k] = -1e30f; }
    for (int i = first; i < first + count; i++) {
        int t = b->ids[i], j = (int)((cent[t * 3 + axis] - clo[axis]) / extent * BINS);
        if (j >= BINS) j = BINS - 1;
        bn[j]++;
        for (int k = 0; k < 3; k++) {
            bl[j][k] = fminf(bl[j][k], blo[t * 3 + k]); bh[j][k] = fmaxf(bh[j][k], bhi[t * 3 + k]);
        }
    }
    float best = 1e30f;
    int split = -1;
    for (int s = 1; s < BINS; s++) {
        float l0[3] = {1e30f, 1e30f, 1e30f}, h0[3] = {-1e30f, -1e30f, -1e30f}, l1[3], h1[3];
        int c0 = 0, c1 = 0;
        memcpy(l1, l0, sizeof l0); memcpy(h1, h0, sizeof h0);
        for (int i = 0; i < BINS; i++) {
            if (!bn[i]) continue;
            float *L = i < s ? l0 : l1, *H = i < s ? h0 : h1;
            for (int k = 0; k < 3; k++) { L[k] = fminf(L[k], bl[i][k]); H[k] = fmaxf(H[k], bh[i][k]); }
            if (i < s) c0 += bn[i]; else c1 += bn[i];
        }
        if (!c0 || !c1) continue;
        float cost = area(l0, h0) * c0 + area(l1, h1) * c1;
        if (cost < best) { best = cost; split = s; }
    }
    if (split < 0 || best >= area(nd->lo, nd->hi) * count) return;   /* splitting wouldn't pay */
    int i = first, j = first + count - 1;
    while (i <= j) {
        int t = b->ids[i], bin = (int)((cent[t * 3 + axis] - clo[axis]) / extent * BINS);
        if (bin >= BINS) bin = BINS - 1;
        if (bin < split) i++;
        else { b->ids[i] = b->ids[j]; b->ids[j--] = t; }
    }
    int left_count = i - first;
    if (left_count == 0 || left_count == count) return;
    int l = b->n_nodes;
    b->n_nodes += 2;
    nd->left = l; nd->count = 0;
    build(b, l, first, left_count, cent, blo, bhi);
    build(b, l + 1, i, count - left_count, cent, blo, bhi);
}

/* tris: n triangles of 9 floats (three corners). A BVH over a copy of them; free with tx_bvh_free. */
API void *tx_bvh_new(const float *tris, int n) {
    Bvh *b = calloc(1, sizeof(Bvh));
    if (!b) return NULL;
    b->n = n;
    b->tris = malloc(sizeof(float) * 9 * (n > 0 ? n : 1));
    b->ids = malloc(sizeof(int) * (n > 0 ? n : 1));
    b->nodes = malloc(sizeof(Node) * (2 * (n > 0 ? n : 1)));
    float *cent = malloc(sizeof(float) * 3 * (n > 0 ? n : 1)), *blo = malloc(sizeof(float) * 3 * (n > 0 ? n : 1)),
          *bhi = malloc(sizeof(float) * 3 * (n > 0 ? n : 1));
    if (!b->tris || !b->ids || !b->nodes || !cent || !blo || !bhi) {
        free(cent); free(blo); free(bhi); free(b->tris); free(b->ids); free(b->nodes); free(b);
        return NULL;
    }
    memcpy(b->tris, tris, sizeof(float) * 9 * n);
    for (int i = 0; i < n; i++) {
        b->ids[i] = i;
        tri_bounds(tris + 9 * i, blo + 3 * i, bhi + 3 * i);
        for (int k = 0; k < 3; k++) cent[3 * i + k] = (blo[3 * i + k] + bhi[3 * i + k]) * 0.5f;
    }
    b->n_nodes = 1;
    if (n > 0) build(b, 0, 0, n, cent, blo, bhi);
    else memset(&b->nodes[0], 0, sizeof(Node));
    free(cent); free(blo); free(bhi);
    return b;
}

API void tx_bvh_free(void *h) {
    Bvh *b = h;
    if (!b) return;
    free(b->tris); free(b->ids); free(b->nodes); free(b);
}

API int tx_bvh_nodes(void *h) { return h ? ((Bvh *)h)->n_nodes : 0; }

static int box_hit(const Node *nd, const float *o, const float *inv, float tmax, float *tnear) {
    float t0 = 0.0f, t1 = tmax;
    for (int k = 0; k < 3; k++) {
        float a = (nd->lo[k] - o[k]) * inv[k], b = (nd->hi[k] - o[k]) * inv[k];
        if (a > b) { float s = a; a = b; b = s; }
        t0 = a > t0 ? a : t0;
        t1 = b < t1 ? b : t1;
        if (t0 > t1) return 0;
    }
    *tnear = t0;
    return 1;
}

static float tri_hit(const float *t, const float *o, const float *d) {   /* Moller-Trumbore, both sides */
    float e1[3] = {t[3] - t[0], t[4] - t[1], t[5] - t[2]}, e2[3] = {t[6] - t[0], t[7] - t[1], t[8] - t[2]};
    float pv[3] = {d[1] * e2[2] - d[2] * e2[1], d[2] * e2[0] - d[0] * e2[2], d[0] * e2[1] - d[1] * e2[0]};
    float det = e1[0] * pv[0] + e1[1] * pv[1] + e1[2] * pv[2];
    if (fabsf(det) < 1e-12f) return -1.0f;
    float inv = 1.0f / det, tv[3] = {o[0] - t[0], o[1] - t[1], o[2] - t[2]};
    float u = (tv[0] * pv[0] + tv[1] * pv[1] + tv[2] * pv[2]) * inv;
    if (u < 0.0f || u > 1.0f) return -1.0f;
    float qv[3] = {tv[1] * e1[2] - tv[2] * e1[1], tv[2] * e1[0] - tv[0] * e1[2], tv[0] * e1[1] - tv[1] * e1[0]};
    float v = (d[0] * qv[0] + d[1] * qv[1] + d[2] * qv[2]) * inv;
    if (v < 0.0f || u + v > 1.0f) return -1.0f;
    return (e2[0] * qv[0] + e2[1] * qv[1] + e2[2] * qv[2]) * inv;
}

/* The nearest hit along o + t d (d need not be unit) with 0 < t < tmax: its t, or -1; *tri gets the
   triangle's index (in the order given) and normal (3 floats, facing the ray) its unit normal, if not NULL.
   any: stop at the first hit found (shadow and line-of-sight tests). */
static float ray(const Bvh *b, const float *o, const float *d, float tmax, int any, int *tri) {
    if (!b || b->n == 0) return -1.0f;
    float inv[3];
    for (int k = 0; k < 3; k++) inv[k] = 1.0f / (fabsf(d[k]) > 1e-12f ? d[k] : (d[k] < 0 ? -1e-12f : 1e-12f));
    int stack[64], sp = 0, hit = -1;
    float best = tmax, tn;
    stack[sp++] = 0;
    while (sp) {
        const Node *nd = &b->nodes[stack[--sp]];
        if (!box_hit(nd, o, inv, best, &tn)) continue;
        if (nd->count) {
            for (int i = nd->left; i < nd->left + nd->count; i++) {
                float t = tri_hit(b->tris + 9 * b->ids[i], o, d);
                if (t > 1e-5f && t < best) {
                    best = t; hit = b->ids[i];
                    if (any) { if (tri) *tri = hit; return best; }
                }
            }
        } else if (sp < 62) {
            stack[sp++] = nd->left + 1;
            stack[sp++] = nd->left;
        }
    }
    if (tri) *tri = hit;
    return hit >= 0 ? best : -1.0f;
}

/* Rays in a batch: origins and dirs n x 3; out_t n floats (-1: no hit), out_tri n ints (or NULL),
   out_normal n x 3 (or NULL). any: 1 for occlusion tests. Returns how many hit. */
API int tx_bvh_rays(void *h, const float *origins, const float *dirs, int n, float tmax, int any, float *out_t,
                    int *out_tri, float *out_normal) {
    const Bvh *b = h;
    int hits = 0;
    for (int i = 0; i < n; i++) {
        int tri = -1;
        float t = ray(b, origins + 3 * i, dirs + 3 * i, tmax, any, &tri);
        out_t[i] = t;
        if (out_tri) out_tri[i] = tri;
        if (t >= 0.0f) hits++;
        if (out_normal) {
            float *nm = out_normal + 3 * i;
            nm[0] = nm[1] = nm[2] = 0.0f;
            if (tri >= 0) {
                const float *v = b->tris + 9 * tri;
                float e1[3] = {v[3] - v[0], v[4] - v[1], v[5] - v[2]}, e2[3] = {v[6] - v[0], v[7] - v[1], v[8] - v[2]};
                nm[0] = e1[1] * e2[2] - e1[2] * e2[1];
                nm[1] = e1[2] * e2[0] - e1[0] * e2[2];
                nm[2] = e1[0] * e2[1] - e1[1] * e2[0];
                float l = sqrtf(nm[0] * nm[0] + nm[1] * nm[1] + nm[2] * nm[2]) + 1e-20f;
                const float *dd = dirs + 3 * i;
                if (nm[0] * dd[0] + nm[1] * dd[1] + nm[2] * dd[2] > 0) l = -l;   /* face the ray */
                for (int k = 0; k < 3; k++) nm[k] /= l;
            }
        }
    }
    return hits;
}
