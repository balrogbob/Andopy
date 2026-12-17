/* Andopy's surface weather: snow that piles up and settles, ice on still water, glaze where wet ground
 * freezes, and the grip and drag they give, over the ground of any game (a procgen landscape, a maker
 * level's floor, a planet's landing site), not only voxel worlds.
 *
 * The state lives on a grid of nodes (w x d, `cell` metres apart, node (0, 0) at (x0, z0)): the same
 * points as a landscape's vertices, so the snow's surface lies along the ground's triangles. Each node:
 *
 *   ground   the ground's height (NaN: no ground here, nothing settles)
 *   water    the water's surface height, or below the ground (none)
 *   open     0..255: how open to the sky it is (0 under a roof: no snow, rain or sun)
 *   swe      snow, as the metres of water it would melt to; its depth is swe / dens
 *   dens     the snow's density (0.1 fresh powder .. 0.5 old packed snow)
 *   ice      ice on water (metres thick); walkable from about 5 cm
 *   glaze    a film of ice on ground (freezing rain, meltwater frozen again): very slippery
 *   wet      how wet the ground is (0..1): rain and melt wet it, sun and wind dry it
 *   pool     standing water (metres deep) where melt and rain run off soaked ground: puddles that run
 *            down into hollows, soak in and dry in the sun, and freeze over into glaze
 *
 * sw_step advances it by some hours of weather: snowfall (metres of water an hour), rain (mm an hour),
 * air temperature (C), sun (0..1) and heat sources (fires, torches, lava, engines: x, z, radius, degrees
 * added at the centre). Fresh snow compacts with time and warmth, melts by degree-hours, sun and rain;
 * ice grows by Stefan's law (thinner ice grows faster, snow on top insulates it; about four times as fast as
 * real ice, so ponds hold a walker after a few game hours of hard frost) and melts when warm.
 *
 * sw_query samples points (depth, grip, ice, glaze, water level) for walkers, mobs and vehicles;
 * sw_mesh writes triangles (position, normal, RGBA) of the snow cover or of the ice, to draw blended over
 * the ground. Built into libandopy_voxel (it needs no GL); Python's side is andopy_surface. Public domain
 * (or MIT-0), like the rest of Andopy's native helpers. */

#include <math.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#if defined(_WIN32)
#define SW_API __declspec(dllexport)
#else
#define SW_API __attribute__((visibility("default")))
#endif

typedef struct {
    int w, d;
    float x0, z0, cell;
    const float *ground, *water;
    const uint8_t *open;
    float *swe, *dens, *ice, *glaze, *wet;
    float *warm; /* scratch: degrees added by heat sources, filled by sw_step */
    float *pool; /* puddles (metres of standing water); may be NULL: none */
} sw_grid;

typedef struct {
    float hours, temp, snowfall, rain, sun, wind;
    int n_heat;
    const float *heat; /* n_heat x (x, z, radius, degrees) */
} sw_weather;

#define FRESH 0.1f
#define PACKED 0.35f
#define OLD 0.5f
#define SUPPORT 0.05f /* ice this thick holds a walker */
#define MAX_SLOPE 1.2f /* rise over run past which snow slides off */
#define POOL_MAX 0.08f /* the deepest a puddle gets; more runs off */
#define PUDDLE 0.002f /* standing water this deep shows (and is a puddle to sw_query) */

static uint32_t hash2(int i, int j) {
    uint32_t h = (uint32_t)i * 0x8da6b343u ^ (uint32_t)j * 0xd8163841u;
    h ^= h >> 13;
    h *= 0x5bd1e995u;
    return h ^ (h >> 15);
}

/* Smooth value noise (0..1) on a lattice `scale` nodes apart: drifts that run over several nodes. */
static float drift_noise(int i, int j, int scale) {
    int a = i / scale, b = j / scale;
    float fx = (float)(i % scale) / scale, fz = (float)(j % scale) / scale;
    fx = fx * fx * (3 - 2 * fx), fz = fz * fz * (3 - 2 * fz);
    float h00 = (hash2(a, b) & 0xffff) / 65535.0f, h10 = (hash2(a + 1, b) & 0xffff) / 65535.0f;
    float h01 = (hash2(a, b + 1) & 0xffff) / 65535.0f, h11 = (hash2(a + 1, b + 1) & 0xffff) / 65535.0f;
    return (h00 * (1 - fx) + h10 * fx) * (1 - fz) + (h01 * (1 - fx) + h11 * fx) * fz;
}

static int has_ground(float g) { return g == g; }

static int is_water(const sw_grid *s, int k) { return has_ground(s->ground[k]) && s->water[k] > s->ground[k] + 0.02f; }

static float depth_of(const sw_grid *s, int k) {
    return s->swe[k] > 0.0f ? s->swe[k] / (s->dens[k] > 0.05f ? s->dens[k] : FRESH) : 0.0f;
}

static float slope_at(const sw_grid *s, int i, int j) {
    const float *g = s->ground;
    int w = s->w, k = j * w + i;
    float c = g[k], m = 0.0f;
    int n[4][2] = {{i - 1, j}, {i + 1, j}, {i, j - 1}, {i, j + 1}};
    for (int a = 0; a < 4; a++) {
        int x = n[a][0], z = n[a][1];
        if (x < 0 || z < 0 || x >= w || z >= s->d) continue;
        float h = g[z * w + x];
        if (!has_ground(h)) continue;
        float r = fabsf(h - c) / s->cell;
        if (r > m) m = r;
    }
    return m;
}

/* Degrees each heat source adds round it, falling off with the square of the distance. */
static void stamp_heat(const sw_grid *s, const sw_weather *wx) {
    memset(s->warm, 0, sizeof(float) * (size_t)s->w * (size_t)s->d);
    for (int h = 0; h < wx->n_heat; h++) {
        const float *p = wx->heat + h * 4;
        float r = p[2];
        if (r <= 0.0f) continue;
        int i0 = (int)floorf((p[0] - r - s->x0) / s->cell), i1 = (int)ceilf((p[0] + r - s->x0) / s->cell);
        int j0 = (int)floorf((p[1] - r - s->z0) / s->cell), j1 = (int)ceilf((p[1] + r - s->z0) / s->cell);
        if (i0 < 0) i0 = 0;
        if (j0 < 0) j0 = 0;
        if (i1 >= s->w) i1 = s->w - 1;
        if (j1 >= s->d) j1 = s->d - 1;
        for (int j = j0; j <= j1; j++)
            for (int i = i0; i <= i1; i++) {
                float dx = s->x0 + i * s->cell - p[0], dz = s->z0 + j * s->cell - p[1];
                float t = 1.0f - sqrtf(dx * dx + dz * dz) / r;
                if (t > 0.0f) s->warm[j * s->w + i] += p[3] * t * t;
            }
    }
}

/* Puddles run down into hollows: each node's standing water above its lowest neighbour's (ground plus
 * water) evens out with it a little, and water past POOL_MAX runs on downhill (or is lost off the edge
 * and into rivers and ponds). Scratch: s->warm (stamp_heat refills it next step). */
static void run_off(const sw_grid *s, float hrs) {
    int w = s->w, d = s->d;
    float *move = s->warm;
    memset(move, 0, sizeof(float) * (size_t)w * (size_t)d);
    float rate = hrs * 4.0f;
    if (rate > 0.5f) rate = 0.5f;
    for (int j = 0; j < d; j++)
        for (int i = 0; i < w; i++) {
            int k = j * w + i;
            float p = s->pool[k];
            if (p <= 0.0f || !has_ground(s->ground[k])) continue;
            float lvl = s->ground[k] + p, best = lvl;
            int to = -1;
            int n[4][2] = {{i - 1, j}, {i + 1, j}, {i, j - 1}, {i, j + 1}};
            for (int a = 0; a < 4; a++) {
                int x = n[a][0], z = n[a][1];
                if (x < 0 || z < 0 || x >= w || z >= d) continue;
                int m = z * w + x;
                float g = s->ground[m];
                if (!has_ground(g) || g - s->ground[k] > s->cell * 1.5f + 0.6f) continue;
                if (s->ground[k] - g > s->cell * 1.5f + 0.6f) continue; /* a cliff: not over it */
                float l = is_water(s, m) ? s->water[m] : g + s->pool[m];
                if (l < best) best = l, to = m;
            }
            float go = 0.0f;
            if (to >= 0) {
                go = (lvl - best) * rate;
                if (go > p) go = p;
            }
            if (p - go > POOL_MAX) go = p - POOL_MAX;
            if (go <= 0.0f) continue;
            move[k] -= go;
            if (to >= 0 && !is_water(s, to)) move[to] += go;
        }
    for (int k = 0; k < w * d; k++) {
        float p = s->pool[k] + move[k];
        s->pool[k] = p < 0.0f ? 0.0f : p > POOL_MAX ? POOL_MAX : p;
    }
}

/* Advances the surface by wx->hours of weather. Returns the number of nodes holding snow or ice. */
SW_API int sw_step(const sw_grid *s, const sw_weather *wx) {
    if (!s || !wx || s->w <= 0 || s->d <= 0 || wx->hours <= 0.0f) return 0;
    stamp_heat(s, wx);
    float hrs = wx->hours, covered = 0;
    for (int j = 0; j < s->d; j++)
        for (int i = 0; i < s->w; i++) {
            int k = j * s->w + i;
            float g = s->ground[k];
            if (!has_ground(g)) continue;
            float open = s->open ? s->open[k] / 255.0f : 1.0f;
            float t = wx->temp + s->warm[k];
            int water = is_water(s, k);
            float sun = wx->sun * open;
            /* ice on water: Stefan's law under the cold, insulated by snow on top; melts when warm */
            if (water) {
                float ice = s->ice[k];
                if (t < 0.0f) {
                    float snow = depth_of(s, k);
                    float I = ice > 0.01f ? ice : 0.01f;
                    ice += 6e-5f * -t / I / (1.0f + snow / 0.08f) * hrs * (0.6f + 0.4f * wx->wind);
                    if (ice > 2.0f) ice = 2.0f;
                } else if (ice > 0.0f) {
                    ice -= (0.002f * t + 0.003f * sun) * hrs;
                }
                if (ice < 0.0f) ice = 0.0f;
                s->ice[k] = ice;
            }
            /* snowfall settles where it is cold, open, not too steep, and on land or ice that holds it */
            float swe = s->swe[k], dens = s->dens[k] > 0.05f ? s->dens[k] : FRESH;
            int holds = !water || s->ice[k] >= 0.02f;
            if (wx->snowfall > 0.0f && open > 0.0f && holds) {
                float slope = slope_at(s, i, j);
                float stick = slope >= MAX_SLOPE ? 0.0f : 1.0f - slope / MAX_SLOPE * 0.7f;
                float drift = 1.0f + (drift_noise(i, j, 6) - 0.5f) * (0.3f + 0.5f * wx->wind);
                float add = wx->snowfall * hrs * open * stick * drift;
                if (t <= 1.0f && add > 0.0f) {
                    float depth = swe / dens + add / FRESH;
                    swe += add;
                    dens = swe / depth;
                } else if (add > 0.0f) {
                    s->wet[k] += add * 200.0f; /* sleet: melts as it lands */
                }
            }
            /* rain: wets the ground and the snow; freezing rain glazes it */
            if (wx->rain > 0.0f && open > 0.0f) {
                float r = wx->rain * open * hrs;
                if (t <= 0.0f && !water) {
                    if (swe > 0.0f) swe += r * 0.001f, dens += 0.02f * r;
                    else s->glaze[k] += r * 0.0005f;
                } else {
                    s->wet[k] += r * 0.15f;
                    if (s->pool && s->wet[k] > 1.0f && swe <= 0.0f) {
                        s->pool[k] += (s->wet[k] - 1.0f) * 0.003f; /* about half of it: the rest runs off */
                        s->wet[k] = 1.0f;
                    }
                    if (swe > 0.0f) swe -= r * 0.0002f * (t > 0.0f ? 1.0f + t * 0.2f : 1.0f);
                }
            }
            /* snow: compacts with time and warmth, melts by degree-hours and sun */
            if (swe > 0.0f) {
                float target = t > -2.0f ? OLD : PACKED;
                dens += (target - dens) * (t > -2.0f ? 0.1f : 0.04f) * hrs;
                float melt = 0.0f;
                if (t > 0.0f) melt += 0.0003f * t;
                if (t > -3.0f) melt += 0.0004f * sun;
                melt *= hrs;
                if (melt > swe) melt = swe;
                swe -= melt;
                s->wet[k] += melt * 100.0f;
                if (s->pool && s->wet[k] > 1.0f) { /* soaked: the rest stands in puddles */
                    s->pool[k] += (s->wet[k] - 1.0f) * 0.01f;
                    s->wet[k] = 1.0f;
                }
                if (swe < 1e-5f) swe = 0.0f, dens = FRESH;
            }
            if (dens > OLD) dens = OLD;
            if (dens < FRESH) dens = FRESH;
            s->swe[k] = swe;
            s->dens[k] = dens;
            /* glaze: wet ground freezes when cold; melts when warm */
            float wet = s->wet[k], glaze = s->glaze[k];
            if (water) wet = 0.0f, glaze = 0.0f;
            if (t < 0.0f && wet > 0.0f && swe <= 0.0f) {
                float f = wet * 0.5f * hrs * (-t > 4.0f ? 1.0f : -t / 4.0f);
                if (f > wet) f = wet;
                glaze += f * 0.002f;
                wet -= f;
            } else if (t > 0.0f && glaze > 0.0f) {
                glaze -= (0.002f * t + 0.002f * sun) * hrs;
                wet += 0.05f * hrs;
            }
            if (s->pool) {
                float pool = water ? 0.0f : s->pool[k];
                if (pool > 0.0f) {
                    if (t < 0.0f && swe <= 0.0f) { /* freezes over, from the top: a sheet of glaze */
                        float f = 0.0006f * -t * hrs;
                        if (f > pool) f = pool;
                        pool -= f;
                        glaze += f * 0.25f;
                    } else if (t > 0.0f) { /* soaks in; dries in the sun and wind where no snow covers it */
                        float dry = swe > 0.0f ? 0.0f : 0.0015f * sun + 0.0006f * wx->wind + 0.00005f * t;
                        pool -= (0.0003f + dry) * hrs;
                    }
                    wet = 1.0f; /* the ground round a puddle stays wet */
                }
                s->pool[k] = pool < 0.0f ? 0.0f : pool;
            }
            if (t > 0.0f && swe <= 0.0f && !(s->pool && s->pool[k] > 0.0f)) /* bare ground dries */
                wet -= (0.08f + 0.3f * sun + 0.1f * wx->wind) * hrs;
            s->wet[k] = wet < 0.0f ? 0.0f : wet > 1.0f ? 1.0f : wet;
            s->glaze[k] = glaze < 0.0f ? 0.0f : glaze > 0.01f ? 0.01f : glaze;
            if (swe > 0.0f || s->ice[k] > 0.0f || s->glaze[k] > 0.0f) covered++;
        }
    if (s->pool) run_off(s, hrs);
    return (int)covered;
}

/* The grip of one node: 1 bare ground, less on snow, little on ice or glaze. */
static float grip_of(const sw_grid *s, int k) {
    float depth = depth_of(s, k), g = 1.0f;
    if (is_water(s, k)) {
        if (s->ice[k] < SUPPORT) return 1.0f; /* swimming: the caller's business */
        g = 0.08f;
    } else {
        if (s->glaze[k] > 0.0003f) g = 0.12f;
        else if (s->pool && s->pool[k] > PUDDLE) g = 0.75f;
        else if (s->wet[k] > 0.6f) g = 0.85f;
    }
    if (depth > 0.01f) {
        float snow = 0.8f - 0.25f * (s->dens[k] - FRESH) / (OLD - FRESH); /* packed snow is slicker */
        float k2 = depth / 0.05f;
        if (k2 > 1.0f) k2 = 1.0f;
        g = g + (snow - g) * k2;
    }
    return g;
}

/* For n points (xz: x0, z0, x1, z1...) writes out[6 * i ...]: snow depth (bilinear), grip, ice thickness,
 * glaze, the water's level (-1e30 where there is no water) and the puddle's depth (0 where none, or under
 * PUDDLE). Points off the grid get bare ground. */
SW_API int sw_query(const sw_grid *s, int n, const float *xz, float *out) {
    if (!s || n <= 0) return 0;
    for (int p = 0; p < n; p++) {
        float gx = (xz[2 * p] - s->x0) / s->cell, gz = (xz[2 * p + 1] - s->z0) / s->cell;
        float *o = out + 6 * p;
        if (gx < -0.5f || gz < -0.5f || gx > s->w - 0.5f || gz > s->d - 0.5f) {
            o[0] = 0.0f, o[1] = 1.0f, o[2] = 0.0f, o[3] = 0.0f, o[4] = -1e30f, o[5] = 0.0f;
            continue;
        }
        int i = (int)floorf(gx), j = (int)floorf(gz);
        float fx = gx - i, fz = gz - j, depth = 0.0f, wsum = 0.0f;
        for (int b = 0; b < 2; b++)
            for (int a = 0; a < 2; a++) {
                int x = i + a, z = j + b;
                if (x < 0 || z < 0 || x >= s->w || z >= s->d) continue;
                int k = z * s->w + x;
                if (!has_ground(s->ground[k])) continue;
                float wt = (a ? fx : 1.0f - fx) * (b ? fz : 1.0f - fz);
                depth += depth_of(s, k) * wt;
                wsum += wt;
            }
        int ni = (int)floorf(gx + 0.5f), nj = (int)floorf(gz + 0.5f);
        if (ni >= s->w) ni = s->w - 1;
        if (nj >= s->d) nj = s->d - 1;
        if (ni < 0) ni = 0;
        if (nj < 0) nj = 0;
        int k = nj * s->w + ni;
        o[0] = wsum > 0.0f ? depth / wsum : 0.0f;
        o[1] = grip_of(s, k);
        o[2] = is_water(s, k) ? s->ice[k] : 0.0f;
        o[3] = s->glaze[k];
        o[4] = is_water(s, k) ? s->water[k] : -1e30f;
        o[5] = s->pool && !is_water(s, k) && s->pool[k] > PUDDLE ? s->pool[k] : 0.0f;
    }
    return n;
}

/* The height snow lies on at a node: the ground, or the top of ice that holds it. */
static float base_of(const sw_grid *s, int k) {
    if (is_water(s, k)) return s->ice[k] >= 0.02f ? s->water[k] + 0.03f : NAN;
    return s->ground[k];
}

/* The top of the snow (or bare ground, or ice) at a node, NaN where there is none. */
static float top_of(const sw_grid *s, int i, int j) {
    if (i < 0 || j < 0 || i >= s->w || j >= s->d) return NAN;
    int k = j * s->w + i;
    float b = base_of(s, k);
    if (b != b) b = has_ground(s->ground[k]) ? s->water[k] : NAN;
    return b + depth_of(s, k);
}

/* A smooth normal at a node, from its neighbours' tops (missing ones or cliffs count as level). */
static void smooth_normal(const sw_grid *s, int i, int j, float *n) {
    float c = top_of(s, i, j), lim = s->cell * 1.5f + 0.6f;
    float h[4] = {top_of(s, i - 1, j), top_of(s, i + 1, j), top_of(s, i, j - 1), top_of(s, i, j + 1)};
    for (int a = 0; a < 4; a++)
        if (h[a] != h[a] || fabsf(h[a] - c) > lim) h[a] = c;
    float dx = (h[1] - h[0]) / (2 * s->cell), dz = (h[3] - h[2]) / (2 * s->cell);
    float ln = sqrtf(dx * dx + 1 + dz * dz);
    n[0] = -dx / ln, n[1] = 1 / ln, n[2] = -dz / ln;
}

static float *vertex(float *v, float x, float y, float z, const float *nrm, const float *rgba) {
    v[0] = x, v[1] = y, v[2] = z;
    v[3] = nrm[0], v[4] = nrm[1], v[5] = nrm[2];
    memcpy(v + 6, rgba, 4 * sizeof(float));
    return v + 10;
}

/* Triangles to draw blended over the ground, 10 floats a vertex (x, y, z, nx, ny, nz, r, g, b, a), into
 * out (room for cap vertices; (w - 1) * (d - 1) * 6 always fits). kind 0: the snow cover (and glaze),
 * raised by its depth and `lift`, faded out at its edges; kind 1: the ice on water; kind 2: the puddles
 * (standing water on the ground, under any snow), `lift` over it. Only the cells in
 * [i0, i1) x [j0, j1) (clipped to the grid). Returns the number of vertices written. */
SW_API int sw_mesh(const sw_grid *s, int kind, float lift, int i0, int j0, int i1, int j1, float *out, int cap) {
    if (!s || !out) return 0;
    if (i0 < 0) i0 = 0;
    if (j0 < 0) j0 = 0;
    if (i1 > s->w - 1) i1 = s->w - 1;
    if (j1 > s->d - 1) j1 = s->d - 1;
    static const int corner[4][2] = {{0, 0}, {0, 1}, {1, 1}, {1, 0}};
    static const int tris[2][3] = {{0, 1, 3}, {3, 1, 2}}; /* procibattle's landscape split: (i,j) (i,j+1) (i+1,j) */
    float *v = out;
    int count = 0;
    for (int j = j0; j < j1; j++)
        for (int i = i0; i < i1; i++) {
            float y[4], a[4], rgb[4][3], lo = 1e30f, hi = -1e30f;
            int any = 0, skip = 0;
            for (int c = 0; c < 4; c++) {
                int x = i + corner[c][0], z = j + corner[c][1], k = z * s->w + x;
                if (kind == 0) {
                    float b = base_of(s, k);
                    if (b != b) b = has_ground(s->ground[k]) ? s->water[k] : NAN;
                    if (b != b) {
                        skip = 1;
                        break;
                    }
                    float depth = depth_of(s, k), gl = s->glaze[k];
                    float sa = depth / 0.04f, ga = gl > 0.0f ? 0.25f + gl * 60.0f : 0.0f;
                    sa = sa > 1.0f ? 1.0f : sa;
                    ga = ga > 0.55f ? 0.55f : ga;
                    a[c] = sa > ga ? sa : ga;
                    y[c] = b + depth + lift;
                    float fresh = 1.0f - (s->dens[k] - FRESH) / (OLD - FRESH);
                    float sr = 0.86f + 0.1f * fresh, sg = 0.89f + 0.08f * fresh, sb = 0.94f + 0.05f * fresh;
                    float m = sa + ga > 0.0f ? sa / (sa + ga) : 1.0f;
                    rgb[c][0] = 0.70f + (sr - 0.70f) * m;
                    rgb[c][1] = 0.80f + (sg - 0.80f) * m;
                    rgb[c][2] = 0.92f + (sb - 0.92f) * m;
                    if (a[c] > 0.0f) any = 1;
                    if (b < lo) lo = b;
                    if (b > hi) hi = b;
                } else if (kind == 2) {
                    float g = s->ground[k];
                    if (!has_ground(g)) {
                        skip = 1;
                        break;
                    }
                    float pool = s->pool && !is_water(s, k) ? s->pool[k] : 0.0f;
                    float t = pool / 0.03f;
                    t = t > 1.0f ? 1.0f : t;
                    a[c] = pool > PUDDLE ? 0.5f + 0.35f * t : 0.0f;
                    y[c] = g + pool + lift;
                    rgb[c][0] = 0.30f - 0.1f * t;
                    rgb[c][1] = 0.36f - 0.08f * t;
                    rgb[c][2] = 0.42f - 0.05f * t;
                    if (a[c] > 0.0f) any = 1;
                    if (g < lo) lo = g;
                    if (g > hi) hi = g;
                } else {
                    float ice = is_water(s, k) ? s->ice[k] : 0.0f;
                    y[c] = is_water(s, k) ? s->water[k] + lift : NAN;
                    float t = ice / 0.12f;
                    a[c] = ice > 0.003f ? 0.35f + 0.55f * (t > 1.0f ? 1.0f : t) : 0.0f;
                    rgb[c][0] = 0.74f - 0.1f * (t > 1.0f ? 1.0f : t);
                    rgb[c][1] = 0.86f - 0.06f * (t > 1.0f ? 1.0f : t);
                    rgb[c][2] = 0.95f;
                    if (a[c] > 0.0f) any = 1;
                }
            }
            if (skip || !any) continue;
            if (kind == 1) { /* ice: only flat quads of water, the shore corners at the water's level */
                float lvl = -1e30f;
                for (int c = 0; c < 4; c++)
                    if (y[c] == y[c] && y[c] > lvl) lvl = y[c];
                for (int c = 0; c < 4; c++)
                    if (y[c] != y[c]) y[c] = lvl;
            } else if (hi - lo > s->cell * 1.5f + 0.6f) {
                continue; /* a wall or cliff between floors: no snow sheet across it */
            }
            if (count + 6 > cap) return count;
            float px[4], pz[4];
            for (int c = 0; c < 4; c++) px[c] = s->x0 + (i + corner[c][0]) * s->cell,
                                        pz[c] = s->z0 + (j + corner[c][1]) * s->cell;
            float nrm[4][3];
            for (int c = 0; c < 4; c++) {
                if (kind != 0) nrm[c][0] = 0, nrm[c][1] = 1, nrm[c][2] = 0;
                else smooth_normal(s, i + corner[c][0], j + corner[c][1], nrm[c]);
            }
            for (int t = 0; t < 2; t++)
                for (int e = 0; e < 3; e++) {
                    int c = tris[t][e];
                    float col[4] = {rgb[c][0], rgb[c][1], rgb[c][2], a[c]};
                    v = vertex(v, px[c], y[c], pz[c], nrm[c], col);
                }
            count += 6;
        }
    return count;
}

/* How many nodes hold snow deeper than `depth` metres, and the deepest (for tests and HUDs). */
SW_API float sw_stats(const sw_grid *s, float depth, int *count) {
    float deepest = 0.0f;
    int n = 0;
    for (int k = 0; k < s->w * s->d; k++) {
        float dd = depth_of(s, k);
        if (dd > depth) n++;
        if (dd > deepest) deepest = dd;
    }
    if (count) *count = n;
    return deepest;
}
