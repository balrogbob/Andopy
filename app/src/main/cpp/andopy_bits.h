/* The little cubes a broken block bursts into (andopy_voxel.Bits). Part of andopy_voxel.c, which includes it.

   They're boxes with a turn and a spin of their own, that fall, tumble, pile up, float and fall asleep. A cube meets
   the world by its corners, each a small ball against the solid cells round it, and another cube by each one's
   corners against the other's box: contacts straight from the cells, with no mesh between, as in TruVoxel
   (src/physics/collide.hpp, by the same author as Andopy). Contacts are solved in a few substeps, with a soft push out
   of what's inside and friction. All of a cube's axes are alike, so it needs no inertia tensor, which with floats and
   a grid to find neighbours is why thousands cost what a few hundred do in andopy_phys. */

#define BITS_ROW 16
#define BITS_SIDE 3               /* substeps */
#define BITS_WOKEN 256

enum { B_LIVE = 1, B_AWAKE = 2, B_HELD = 4 };

typedef struct {
    float p[3], v[3], w[3], q[4];
    float h, age, life, still, stuck;
    float look[4];                /* the texture's layer, and which part of the block it was, 0..1 */
    float size;                   /* the part of the block it shows, 0..1 */
    float tint[3];
    float to[7];                  /* where a hand has it */
    int flags, id, next;
} vx_bit;

typedef struct {
    int a, b;                     /* b: -1 for what doesn't budge */
    float n[3][3];                /* its normal, and two ways across */
    float ra[3], rb[3], vb[3], ca[3][3], cb[3][3], off[3], m[3], j[3];
    float ima, iia, imb, iib, s, in, mu;
} vx_meet;

typedef struct vx_bits {
    vx_world *world;
    vx_bit *bit;
    int most, live, awake, serial;
    int *head, heads;
    vx_meet *meet;
    int meets, room;
    int woken[BITS_WOKEN][3], wokens;
    uint32_t rng;
} vx_bits;

static float bits_rand(vx_bits *b) {
    b->rng ^= b->rng << 13; b->rng ^= b->rng >> 17; b->rng ^= b->rng << 5;
    return (b->rng & 0xFFFFFF) / 16777216.0f;
}

static inline float dot3(const float *a, const float *b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }
static inline void cross3(const float *a, const float *b, float *o) {
    o[0] = a[1] * b[2] - a[2] * b[1]; o[1] = a[2] * b[0] - a[0] * b[2]; o[2] = a[0] * b[1] - a[1] * b[0];
}

static void bit_axes(const float *q, float m[3][3]) {  /* m[k]: where its k-th axis points */
    float x = q[0], y = q[1], z = q[2], w = q[3];
    m[0][0] = 1 - 2 * (y * y + z * z); m[1][0] = 2 * (x * y - z * w); m[2][0] = 2 * (x * z + y * w);
    m[0][1] = 2 * (x * y + z * w); m[1][1] = 1 - 2 * (x * x + z * z); m[2][1] = 2 * (y * z - x * w);
    m[0][2] = 2 * (x * z - y * w); m[1][2] = 2 * (y * z + x * w); m[2][2] = 1 - 2 * (x * x + y * y);
}

static void bit_spin(float *q, const float *w, float h) {
    float x = q[0], y = q[1], z = q[2], s = q[3], k = 0.5f * h;
    q[0] += k * (w[0] * s + w[1] * z - w[2] * y);
    q[1] += k * (w[1] * s + w[2] * x - w[0] * z);
    q[2] += k * (w[2] * s + w[0] * y - w[1] * x);
    q[3] -= k * (w[0] * x + w[1] * y + w[2] * z);
    k = 1.0f / sqrtf(q[0] * q[0] + q[1] * q[1] + q[2] * q[2] + q[3] * q[3]);
    for (int i = 0; i < 4; ++i) q[i] *= k;
}

/* The world's told us that block changed: what lies by it may have nothing under it now. */
static void bits_changed(vx_bits *b, int x, int y, int z) {
    if (!b->live) return;
    if (b->wokens < BITS_WOKEN) {
        int *c = b->woken[b->wokens];
        c[0] = x; c[1] = y; c[2] = z;
    }
    if (b->wokens <= BITS_WOKEN) b->wokens++;
}

static void bits_orphaned(vx_bits *b) { b->world = NULL; }  /* (its world's gone) */

VX_API vx_bits *vx_bits_new(vx_world *w, int most) {
    vx_bits *b = (vx_bits *)calloc(1, sizeof(vx_bits));
    if (!b) return NULL;
    b->most = most;
    for (b->heads = 64; b->heads < most * 2;) b->heads *= 2;
    b->bit = (vx_bit *)calloc((size_t)most, sizeof(vx_bit));
    b->head = (int *)malloc((size_t)b->heads * sizeof(int));
    b->rng = 0x9E3779B9u;
    if (!b->bit || !b->head) { free(b->bit); free(b->head); free(b); return NULL; }
    b->world = w;
    w->bits = b;
    return b;
}

VX_API void vx_bits_free(vx_bits *b) {
    if (!b) return;
    if (b->world) b->world->bits = NULL;
    free(b->bit); free(b->head); free(b->meet); free(b);
}

VX_API void vx_bits_clear(vx_bits *b) {
    for (int i = 0; i < b->most; ++i) b->bit[i].flags = 0;
    b->live = b->awake = b->wokens = 0;
}

VX_API int vx_bits_count(vx_bits *b, int awake) { return awake ? b->awake : b->live; }

VX_API void vx_bits_wake(vx_bits *b) {
    for (int i = 0; i < b->most; ++i)
        if (b->bit[i].flags & B_LIVE) { b->bit[i].flags |= B_AWAKE; b->bit[i].still = 0; }
}

/* Bursts the block at x, y, z, so high (a layer's less than 1), into n x n x n cubes. push: which way it was
 * struck, m/s; wild: how hard they fly apart; look6: the texture layer of each of the
 * block's sides; tint3; life: seconds. */
VX_API int vx_bits_burst(vx_bits *b, int x, int y, int z, float high, int n, const float *push, float wild,
                         const float *look6, const float *tint3, float life) {
    int slot = 0, made = 0, rows = (int)ceilf(n * high - 0.01f);
    if (rows < 1) rows = 1;
    for (int k = 0; k < n * n * rows; ++k) {
        while (slot < b->most && (b->bit[slot].flags & B_LIVE)) slot++;
        vx_bit *o = NULL;
        if (slot < b->most) o = &b->bit[slot++];
        else {                                           /* no room: the one that's been here longest */
            float old = 0.25f;
            for (int i = 0; i < b->most; ++i)
                if (!(b->bit[i].flags & B_HELD) && b->bit[i].age > old) { old = b->bit[i].age; o = &b->bit[i]; }
            if (!o) break;
            b->live--;
        }
        int c[3] = {k % n, k / (n * n), k / n % n};
        memset(o, 0, sizeof(*o));
        o->h = 0.5f / n * (0.62f + 0.22f * bits_rand(b));
        for (int i = 0; i < 3; ++i) {
            float at01 = (c[i] + 0.5f) / n, off = at01 - 0.5f * (i == 1 ? high : 1.0f);
            o->p[i] = (i == 0 ? x : i == 1 ? y : z) + at01;
            o->v[i] = push[i] * (0.5f + 0.8f * bits_rand(b)) + wild * (3.0f * off + 1.4f * (bits_rand(b) - 0.5f));
            o->w[i] = wild * 14.0f * (bits_rand(b) - 0.5f);
            o->look[1 + i] = (float)c[i] / n;
        }
        o->v[1] += 1.2f * wild;
        o->q[3] = 1.0f;
        int side = c[1] == rows - 1 ? 4 : c[1] == 0 ? 5 : c[0] == 0 ? 2 : c[0] == n - 1 ? 0 : c[2] == 0 ? 3 : 1;
        o->look[0] = look6[side];
        o->size = 1.0f / n;
        memcpy(o->tint, tint3, 12);
        o->life = life * (0.75f + 0.5f * bits_rand(b));
        o->flags = B_LIVE | B_AWAKE;
        o->id = ++b->serial & 0x3FFFFFFF;
        b->live++;
        made++;
    }
    return made;
}

static inline int bits_cell(const vx_bits *b, int x, int y, int z) {
    uint32_t h = (uint32_t)x * 73856093u ^ (uint32_t)y * 19349663u ^ (uint32_t)z * 83492791u;
    return (int)(h & (uint32_t)(b->heads - 1));
}

static vx_meet *bits_meet(vx_bits *b, int a, int o, const float *n, const float *at_, float s, const float *vb,
                          float mu) {
    if (b->meets == b->room) {
        int room = b->room ? b->room * 2 : 4096;
        vx_meet *m = (vx_meet *)realloc(b->meet, (size_t)room * sizeof(vx_meet));
        if (!m) return NULL;
        b->meet = m;
        b->room = room;
    }
    vx_meet *m = &b->meet[b->meets++];
    m->j[0] = m->j[1] = m->j[2] = m->vb[0] = m->vb[1] = m->vb[2] = 0;
    m->a = a; m->b = o; m->s = s; m->mu = mu;
    memcpy(m->n[0], n, 12);
    if (vb) memcpy(m->vb, vb, 12);
    for (int i = 0; i < 3; ++i) {
        m->ra[i] = at_[i] - b->bit[a].p[i];
        if (o >= 0) m->rb[i] = at_[i] - b->bit[o].p[i];
    }
    float side[3] = {fabsf(n[0]) > 0.7f ? 0.0f : 1.0f, fabsf(n[0]) > 0.7f ? 1.0f : 0.0f, 0.0f};
    cross3(n, side, m->n[1]);
    float k = 1.0f / sqrtf(dot3(m->n[1], m->n[1]));
    for (int i = 0; i < 3; ++i) m->n[1][i] *= k;
    cross3(n, m->n[1], m->n[2]);
    return m;
}

/* A small ball (r, and margin m farther out) against the world's solid cells: the nearest, or if its middle is inside
 * one, the way out through the nearest side that isn't covered. Gives the normal and how far off it is. */
static int bits_ball_cells(const vx_world *w, const float *p, float r, float m, float *n, float *s) {
    int c[3] = {(int)floorf(p[0]), (int)floorf(p[1]), (int)floorf(p[2])};
    float high = solid_height(w, c[0], c[1], c[2]);
    if (high > 0 && p[1] < c[1] + high) {
        static const int way[6][3] = {{0, 1, 0}, {1, 0, 0}, {-1, 0, 0}, {0, 0, 1}, {0, 0, -1}, {0, -1, 0}};
        float best = 1e9f;
        for (int k = 0; k < 6; ++k) {
            const int *u = way[k];
            float by = solid_height(w, c[0] + u[0], c[1] + u[1], c[2] + u[2]);
            if (!(k == 0 && high < 1) && by > (u[1] ? 0 : p[1] - c[1])) continue;
            float d = k == 0 ? c[1] + high - p[1] : u[0] + u[1] + u[2] > 0 ? c[u[0] ? 0 : 2] + 1 - p[u[0] ? 0 : 2]
                      : p[u[0] ? 0 : u[1] ? 1 : 2] - c[u[0] ? 0 : u[1] ? 1 : 2];
            if (d < best) { best = d; for (int i = 0; i < 3; ++i) n[i] = (float)u[i]; }
        }
        if (best > 1e8f) return -1;
        *s = -(best + r);
        return 1;
    }
    float reach = r + m, best = reach;
    int lo[3], hi[3], got = 0;
    for (int i = 0; i < 3; ++i) { lo[i] = (int)floorf(p[i] - reach); hi[i] = (int)floorf(p[i] + reach); }
    for (int x = lo[0]; x <= hi[0]; ++x)
        for (int y = lo[1]; y <= hi[1]; ++y)
            for (int z = lo[2]; z <= hi[2]; ++z) {
                float t = solid_height(w, x, y, z);
                if (t <= 0) continue;
                float d[3] = {p[0] - fminf(fmaxf(p[0], (float)x), x + 1.0f), p[1] - fminf(fmaxf(p[1], (float)y), y + t),
                              p[2] - fminf(fmaxf(p[2], (float)z), z + 1.0f)};
                float l = sqrtf(dot3(d, d));
                if (l < best && l > 1e-7f) {
                    best = l;
                    got = 1;
                    for (int i = 0; i < 3; ++i) n[i] = d[i] / l;
                }
            }
    *s = best - r;
    return got;
}

typedef struct { float n[3], at[3], s; } vx_near;

/* a's corners against o's box, the normals from o to a (times way). Keeps the four deepest of both. */
static int bits_corners(const vx_bit *a, const float A[3][3], const vx_bit *o, const float O[3][3], float m, float way,
                        vx_near *out, int count) {
    float r = a->h * 0.12f, in = a->h - r, d[3], c[3], e[3][3];
    for (int i = 0; i < 3; ++i) d[i] = a->p[i] - o->p[i];
    for (int i = 0; i < 3; ++i) {
        c[i] = dot3(O[i], d);
        for (int k = 0; k < 3; ++k) e[k][i] = dot3(O[i], A[k]) * in;
    }
    for (int k = 0; k < 8; ++k) {
        float p[3], l[3], n[3] = {0, 0, 0}, s;
        int inside_ = 1, near_ = 1;
        for (int i = 0; i < 3; ++i) {
            p[i] = c[i] + (k & 1 ? e[0][i] : -e[0][i]) + (k & 2 ? e[1][i] : -e[1][i]) + (k & 4 ? e[2][i] : -e[2][i]);
            l[i] = fabsf(p[i]) - o->h;
            if (l[i] > r + m) { near_ = 0; break; }
            if (l[i] > 0) inside_ = 0;
        }
        if (!near_) continue;
        if (inside_) {
            int i = l[0] > l[1] ? (l[0] > l[2] ? 0 : 2) : l[1] > l[2] ? 1 : 2;
            n[i] = p[i] < 0 ? -1.0f : 1.0f;
            s = l[i] - r;
        } else {
            float sum = 0;
            for (int i = 0; i < 3; ++i) if (l[i] > 0) { n[i] = p[i] < 0 ? -l[i] : l[i]; sum += l[i] * l[i]; }
            sum = sqrtf(sum);
            if (sum > r + m) continue;
            for (int i = 0; i < 3; ++i) n[i] /= sum;
            s = sum - r;
        }
        int slot = count;
        if (count == 4) {
            slot = 0;
            for (int i = 1; i < 4; ++i) if (out[i].s > out[slot].s) slot = i;
            if (out[slot].s <= s) continue;
        } else count++;
        vx_near *q = &out[slot];
        q->s = s;
        for (int i = 0; i < 3; ++i) {
            q->n[i] = way * (n[0] * O[0][i] + n[1] * O[1][i] + n[2] * O[2][i]);
            q->at[i] = o->p[i];
            for (int j = 0; j < 3; ++j) q->at[i] += (p[j] - n[j] * r) * O[j][i];
        }
    }
    return count;
}

static inline float bit_im(const vx_bit *o) { return (o->flags & (B_AWAKE | B_HELD)) == B_AWAKE ? 1.0f : 0.0f; }

/* What it takes to push the two apart along each of a contact's three ways, once a tick: how each turns by it, and how
 * heavy they are together. */
static void bits_ready(vx_bits *b, vx_meet *m) {
    const vx_bit *A = &b->bit[m->a], *B = m->b < 0 ? NULL : &b->bit[m->b];
    m->ima = bit_im(A);
    m->iia = m->ima * 1.5f / (A->h * A->h);
    m->imb = B ? bit_im(B) : 0;
    m->iib = B ? m->imb * 1.5f / (B->h * B->h) : 0;
    for (int k = 0; k < 3; ++k) {
        cross3(m->ra, m->n[k], m->ca[k]);
        if (B) cross3(m->rb, m->n[k], m->cb[k]);
        m->off[k] = B ? 0 : dot3(m->vb, m->n[k]);
        float e = m->ima + m->imb + m->iia * dot3(m->ca[k], m->ca[k]) + (B ? m->iib * dot3(m->cb[k], m->cb[k]) : 0);
        m->m[k] = e > 0 ? 1 / e : 0;
    }
}

static inline float bits_going(const vx_bits *b, const vx_meet *m, int k) {
    const vx_bit *A = &b->bit[m->a];
    float v = dot3(A->v, m->n[k]) + dot3(A->w, m->ca[k]) - m->off[k];
    if (m->b < 0) return v;
    A = &b->bit[m->b];
    return v - dot3(A->v, m->n[k]) - dot3(A->w, m->cb[k]);
}

static inline void bits_push(vx_bits *b, vx_meet *m, int k, float now) {
    vx_bit *A = &b->bit[m->a];
    float j = now - m->j[k], im = m->ima * j, ii = m->iia * j;
    m->j[k] = now;
    for (int i = 0; i < 3; ++i) { A->v[i] += im * m->n[k][i]; A->w[i] += ii * m->ca[k][i]; }
    if (m->b < 0) return;
    A = &b->bit[m->b];
    im = m->imb * j; ii = m->iib * j;
    for (int i = 0; i < 3; ++i) { A->v[i] -= im * m->n[k][i]; A->w[i] -= ii * m->cb[k][i]; }
}

static void bits_solve(vx_bits *b, float h, int soft) {
    for (int i = 0; i < b->meets; ++i) {
        vx_meet *m = &b->meet[i];
        float most = m->mu * m->j[0];
        if (most > 0 || m->j[1] != 0 || m->j[2] != 0)
            for (int k = 1; k < 3; ++k) {
                float now = m->j[k] - bits_going(b, m, k) * m->m[k];
                bits_push(b, m, k, now < -most ? -most : now > most ? most : now);
            }
        float bias = m->s > 0 ? m->s / h : soft ? 0.2f * (m->s + 0.002f) / h : 0.0f;
        if (m->s <= 0) bias = bias > 0 ? 0 : bias < -2 ? -2 : bias;
        float now = m->j[0] - (bits_going(b, m, 0) + bias) * m->m[0];
        if (now > 0 || m->j[0] > 0) bits_push(b, m, 0, now > 0 ? now : 0);
    }
}

static void bits_tick(vx_bits *b, float dt, const float *things, int count) {
    vx_world *w = b->world;
    float big = 0.01f;
    b->awake = 0;
    if (b->wokens) {
        int all = b->wokens > BITS_WOKEN;
        for (int i = 0; i < b->most; ++i) {
            vx_bit *o = &b->bit[i];
            if ((o->flags & (B_LIVE | B_AWAKE)) != B_LIVE) continue;
            for (int k = 0; k < b->wokens && !(o->flags & B_AWAKE); ++k)
            {
                float d[3] = {o->p[0] - b->woken[k][0] - 0.5f, o->p[1] - b->woken[k][1] - 0.5f,
                              o->p[2] - b->woken[k][2] - 0.5f};
                if (all || (fabsf(d[0]) < 0.75f && fabsf(d[1]) < 0.75f && fabsf(d[2]) < 0.75f)) {
                    o->flags |= B_AWAKE;
                    o->still = 0;
                }
            }
        }
        b->wokens = 0;
    }
    /* who's here, and where */
    int gone = 0;
    for (int i = 0; i < b->most; ++i) {
        vx_bit *o = &b->bit[i];
        if (!(o->flags & B_LIVE)) continue;
        if (!(o->flags & B_HELD)) o->age += dt;
        if (o->age > o->life + 0.6f) {
            o->flags = 0;
            o->next = -2;                                /* (what lay on it is woken below) */
            b->live--;
            gone++;
            continue;
        }
        if (o->h > big) big = o->h;
    }
    float cell = 1.0f / (big * 3.6f);
    memset(b->head, 0xFF, (size_t)b->heads * sizeof(int));
    for (int i = 0; i < b->most; ++i) {
        vx_bit *o = &b->bit[i];
        if (!(o->flags & B_LIVE)) continue;
        int c = bits_cell(b, (int)floorf(o->p[0] * cell), (int)floorf(o->p[1] * cell), (int)floorf(o->p[2] * cell));
        o->next = b->head[c];
        b->head[c] = i;
    }
    if (gone)
        for (int i = 0; i < b->most; ++i) {
            vx_bit *o = &b->bit[i];
            if (o->flags || o->next != -2) continue;
            o->next = -1;
            int c[3] = {(int)floorf(o->p[0] * cell), (int)floorf(o->p[1] * cell), (int)floorf(o->p[2] * cell)};
            for (int y = 0; y <= 1; ++y)
                for (int x = -1; x <= 1; ++x)
                    for (int z = -1; z <= 1; ++z)
                        for (int k = b->head[bits_cell(b, c[0] + x, c[1] + y, c[2] + z)]; k >= 0; k = b->bit[k].next) {
                            vx_bit *u = &b->bit[k];
                            float d[3] = {u->p[0] - o->p[0], u->p[1] - o->p[1], u->p[2] - o->p[2]};
                            if (!(u->flags & B_AWAKE) && d[1] > 0 && dot3(d, d) < 12 * big * big) {
                                u->flags |= B_AWAKE;
                                u->still = 0;
                            }
                        }
        }
    b->meets = 0;
    /* people and hands: upright rods of x, y, z, r, high, and how they go */
    for (int k = 0; k < count; ++k) {
        const float *t = things + 8 * k;
        float fast = sqrtf(dot3(t + 5, t + 5));
        for (int i = 0; i < b->most; ++i) {
            vx_bit *o = &b->bit[i];
            if (!(o->flags & B_LIVE) || (o->flags & B_HELD)) continue;
            float y = fminf(fmaxf(o->p[1], t[1]), t[1] + t[4]);
            float d[3] = {o->p[0] - t[0], o->p[1] - y, o->p[2] - t[2]}, l2 = dot3(d, d), r = t[3] + o->h * 1.2f;
            float reach = r + 0.01f + fast * dt;
            if (l2 > reach * reach) continue;
            if (!(o->flags & B_AWAKE)) {
                if (fast < 0.05f) continue;
                o->flags |= B_AWAKE;
                o->still = 0;
            }
            float l = sqrtf(l2), n[3] = {0, 1, 0};
            if (l > 1e-4f) for (int j = 0; j < 3; ++j) n[j] = d[j] / l;
            bits_meet(b, i, -1, n, o->p, l - r, t + 5, 0.0f);
        }
    }
    for (int i = 0; i < b->most; ++i) {
        vx_bit *o = &b->bit[i];
        if ((o->flags & (B_LIVE | B_AWAKE)) != (B_LIVE | B_AWAKE)) continue;
        b->awake++;
        float A[3][3], fast = sqrtf(dot3(o->v, o->v)), n[3], s;
        bit_axes(o->q, A);
        if (o->flags & B_HELD) {
            float to[3];
            for (int k = 0; k < 3; ++k) { to[k] = (o->to[k] - o->p[k]) / dt; o->w[k] = 0; }
            float l = sqrtf(dot3(to, to)), k = l > 12 ? 12 / l : 1;
            for (int j = 0; j < 3; ++j) o->v[j] = to[j] * k;
            memcpy(o->q, o->to + 3, 16);
        } else {
            float r = o->h * 0.12f, in = o->h - r, m = 0.004f + fast * dt;
            int c[3] = {(int)floorf(o->p[0]), (int)floorf(o->p[1]), (int)floorf(o->p[2])}, deep = 0, open = 0;
            float far_ = o->h * 1.75f + m;                /* (nothing solid by it: no need to ask for each corner) */
            for (int x = (int)floorf(o->p[0] - far_); x <= (int)floorf(o->p[0] + far_) && !open; ++x)
                for (int y = (int)floorf(o->p[1] - far_); y <= (int)floorf(o->p[1] + far_) && !open; ++y)
                    for (int z = (int)floorf(o->p[2] - far_); z <= (int)floorf(o->p[2] + far_) && !open; ++z)
                        open = solid_at(w, x, y, z);
            for (int k = 0; k < 8 && open; ++k) {
                float p[3];
                for (int j = 0; j < 3; ++j)
                    p[j] = o->p[j] + in * ((k & 1 ? A[0][j] : -A[0][j]) + (k & 2 ? A[1][j] : -A[1][j]) +
                                           (k & 4 ? A[2][j] : -A[2][j]));
                int got = bits_ball_cells(w, p, r, m, n, &s);
                if (got < 0) deep++;
                if (got <= 0) continue;
                for (int j = 0; j < 3; ++j) p[j] -= n[j] * r;
                bits_meet(b, i, -1, n, p, s, NULL, 0.6f);
            }
            o->stuck = deep == 8 ? o->stuck + dt : 0;     /* a block was put where it is */
            if (o->stuck > 0.1f) o->age = fmaxf(o->age, o->life);
            int f = inside(w, c[0], c[1], c[2]) ? w->kind[w->id[at(w, c[0], c[1], c[2])]].flags : 0;
            float slow = f & F_FLUID ? 3.5f : 0.15f, k = 1 / (1 + slow * dt);
            for (int j = 0; j < 3; ++j) { o->v[j] *= k; o->w[j] *= 1 / (1 + (slow + 0.6f) * dt); }
            if (f & F_WATER) o->v[1] += 11.5f * dt;        /* (a little lighter than water) */
            if (f & F_LAVA) o->age = fmaxf(o->age, o->life);
            if (fast > 25) for (int j = 0; j < 3; ++j) o->v[j] *= 25 / fast;
        }
        int c[3] = {(int)floorf(o->p[0] * cell), (int)floorf(o->p[1] * cell), (int)floorf(o->p[2] * cell)};
        for (int x = c[0] - 1; x <= c[0] + 1; ++x)
            for (int y = c[1] - 1; y <= c[1] + 1; ++y)
                for (int z = c[2] - 1; z <= c[2] + 1; ++z)
                    for (int k = b->head[bits_cell(b, x, y, z)]; k >= 0; k = b->bit[k].next) {
                        vx_bit *u = &b->bit[k];
                        if (k == i || ((u->flags & B_AWAKE) && k < i)) continue;
                        if ((int)floorf(u->p[0] * cell) != x || (int)floorf(u->p[1] * cell) != y ||
                            (int)floorf(u->p[2] * cell) != z) continue;  /* (another cell with the same hash) */
                        float d[3], rel[3];
                        for (int j = 0; j < 3; ++j) { d[j] = o->p[j] - u->p[j]; rel[j] = o->v[j] - u->v[j]; }
                        float l2 = dot3(d, d), m = 0.004f + fminf(sqrtf(dot3(rel, rel)) * dt, big);
                        float r = (o->h + u->h) * 1.733f + m;
                        if (l2 > r * r) continue;
                        float U[3][3];
                        vx_near q[4];
                        bit_axes(u->q, U);
                        int got = bits_corners(o, A, u, U, m, 1, q, 0);
                        got = bits_corners(u, U, o, A, m, -1, q, got);
                        float l = sqrtf(l2);
                        if (!got && l < o->h + u->h && l > 1e-5f) {   /* edge across edge */
                            for (int j = 0; j < 3; ++j) { q[0].n[j] = d[j] / l; q[0].at[j] = u->p[j] + d[j] * 0.5f; }
                            q[0].s = l - o->h - u->h;
                            got = 1;
                        }
                        if (!got) continue;
                        if (!(u->flags & B_AWAKE) && dot3(rel, rel) > 0.36f) { u->flags |= B_AWAKE; u->still = 0; }
                        for (int j = 0; j < got; ++j) bits_meet(b, i, k, q[j].n, q[j].at, q[j].s, NULL, 0.5f);
                    }
    }
    for (int i = 0; i < b->meets; ++i) {
        vx_meet *m = &b->meet[i];
        bits_ready(b, m);
        m->in = bits_going(b, m, 0);
    }
    float h = dt / BITS_SIDE;
    for (int step = 0; step < BITS_SIDE; ++step) {
        for (int i = 0; i < b->most; ++i)
            if ((b->bit[i].flags & (B_LIVE | B_AWAKE | B_HELD)) == (B_LIVE | B_AWAKE)) b->bit[i].v[1] -= 9.81f * h;
        bits_solve(b, h, 1);
        for (int i = 0; i < b->most; ++i) {
            vx_bit *o = &b->bit[i];
            if ((o->flags & (B_LIVE | B_AWAKE)) != (B_LIVE | B_AWAKE)) continue;
            for (int k = 0; k < 3; ++k) o->p[k] += o->v[k] * h;
            if (!(o->flags & B_HELD)) bit_spin(o->q, o->w, h);
        }
        for (int i = 0; i < b->meets; ++i) b->meet[i].s += bits_going(b, &b->meet[i], 0) * h;
        bits_solve(b, h, 0);
    }
    for (int i = 0; i < b->meets; ++i) {                  /* what struck hard bounces a little */
        vx_meet *m = &b->meet[i];
        if (m->in > -1.2f || m->j[0] <= 0) continue;
        bits_push(b, m, 0, fmaxf(0.0f, m->j[0] - (bits_going(b, m, 0) + 0.28f * m->in) * m->m[0]));
    }
    for (int i = 0; i < b->most; ++i) {
        vx_bit *o = &b->bit[i];
        if ((o->flags & (B_LIVE | B_AWAKE | B_HELD)) != (B_LIVE | B_AWAKE)) continue;
        float e = dot3(o->v, o->v) + o->h * o->h * dot3(o->w, o->w);
        o->still = e < 0.012f ? o->still + dt : 0;
        if (o->still > 0.35f) {
            o->flags &= ~B_AWAKE;
            for (int k = 0; k < 3; ++k) o->v[k] = o->w[k] = 0;
        }
    }
}

/* things: count rows of x, y, z, radius, height, and speed x, y, z. */
VX_API int vx_bits_step(vx_bits *b, float dt, const float *things, int count) {
    if (!b->world || !b->live || dt <= 0) return b->live;
    if (dt > 0.1f) dt = 0.1f;
    int n = (int)ceilf(dt * 60 - 0.2f);
    if (n < 1) n = 1;
    for (int i = 0; i < n; ++i) bits_tick(b, dt / n, things, count);
    return b->live;
}

/* Rows to draw: x, y, z, half its size; its turn; the texture's layer, the part of the block; tint, that part's
 * size. */
VX_API int vx_bits_rows(vx_bits *b, float *out) {
    int n = 0;
    for (int i = 0; i < b->most; ++i) {
        const vx_bit *o = &b->bit[i];
        if (!(o->flags & B_LIVE)) continue;
        float k = o->age > o->life ? fmaxf(0.0f, 1 - (o->age - o->life) / 0.6f) : 1.0f, *r = out + BITS_ROW * n++;
        memcpy(r, o->p, 12);
        r[1] -= o->h * (1 - k);                           /* (it goes down into what it lies on) */
        r[3] = o->h * k;
        memcpy(r + 4, o->q, 16);
        memcpy(r + 8, o->look, 16);
        memcpy(r + 12, o->tint, 12);
        r[15] = o->size;
    }
    return n;
}

static vx_bit *bits_find(vx_bits *b, int id) {
    for (int i = 0; i < b->most; ++i)
        if ((b->bit[i].flags & B_LIVE) && b->bit[i].id == id) return &b->bit[i];
    return NULL;
}

/* A hand's: takes the nearest within r of p. Its number, or 0; it stays where vx_bits_hold puts it till
 * it's dropped. */
VX_API int vx_bits_take(vx_bits *b, const float *p, float r) {
    vx_bit *got = NULL;
    for (int i = 0; i < b->most; ++i) {
        vx_bit *o = &b->bit[i];
        if (!(o->flags & B_LIVE) || (o->flags & B_HELD)) continue;
        float d[3] = {o->p[0] - p[0], o->p[1] - p[1], o->p[2] - p[2]}, l = sqrtf(dot3(d, d)) - o->h;
        if (l < r) { r = l; got = o; }
    }
    if (!got) return 0;
    got->flags |= B_HELD | B_AWAKE;
    got->age = 0;
    memcpy(got->to, got->p, 12);
    memcpy(got->to + 3, got->q, 16);
    return got->id;
}

VX_API int vx_bits_where(vx_bits *b, int id, float *out7) {
    vx_bit *o = bits_find(b, id);
    if (!o) return 0;
    memcpy(out7, o->p, 12);
    memcpy(out7 + 3, o->q, 16);
    return 1;
}

VX_API int vx_bits_hold(vx_bits *b, int id, const float *to7) {
    vx_bit *o = bits_find(b, id);
    if (!o) return 0;
    memcpy(o->to, to7, 28);
    return 1;
}

VX_API void vx_bits_drop(vx_bits *b, int id, const float *v, const float *w) {
    vx_bit *o = bits_find(b, id);
    if (!o) return;
    o->flags = (o->flags & ~B_HELD) | B_AWAKE;
    o->still = 0;
    memcpy(o->v, v, 12);
    memcpy(o->w, w, 12);
}
