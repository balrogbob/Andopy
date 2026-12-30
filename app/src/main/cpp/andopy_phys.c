/* andopy_phys: rigid bodies for andopy_gui.physics: crates, tools, doors, switches, and the hands that hold them.

   A world has bodies, each of one or more shapes: a ball, a capsule, a convex solid (boxes and cylinders are those too,
   or the hull of a few points), an endless floor, or, for what never moves, any triangles at all. Joints hold two
   bodies together, or one to the world: a pin, a weld, a hinge or a slide with ends, stops, friction and a spring; and
   a pull, which draws a body to a place with so much force and no more: a hand that carries it.

   Each step finds what touches (sorted along x, then shape by shape: separating axes and clipped faces, or the nearest
   points of a ball's or capsule's middle), then goes through its time in small substeps, each of which solves every
   contact and joint once with a soft pull towards where it should be and once without, as Box2D 3's "soft step" does.
   What lies still falls asleep, with all that rests on it, and costs next to nothing.

   Everything's in metres, kilograms, seconds and radians, in doubles. Quaternions are x, y, z, w; matrices are rows
   first. Body 0 is the world itself. Built into libandopy_voxel. */

#include <float.h>
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#ifdef _WIN32
#define AP_API __declspec(dllexport)
#else
#define AP_API __attribute__((visibility("default")))
#endif

typedef double R;
typedef struct { R x, y, z; } V;
typedef struct { R x, y, z, w; } Q;
typedef struct { V r[3]; } M;  /* rows */

#define PI 3.14159265358979323846

static V v3(R x, R y, R z) { V o; o.x = x; o.y = y; o.z = z; return o; }
static V add(V a, V b) { return v3(a.x + b.x, a.y + b.y, a.z + b.z); }
static V sub(V a, V b) { return v3(a.x - b.x, a.y - b.y, a.z - b.z); }
static V mul(V a, R k) { return v3(a.x * k, a.y * k, a.z * k); }
static V mad(V a, V b, R k) { return v3(a.x + b.x * k, a.y + b.y * k, a.z + b.z * k); }
static R dot(V a, V b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
static V cross(V a, V b) { return v3(a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x); }
static R len(V a) { return sqrt(dot(a, a)); }
static V unit(V a) { R n = len(a); return n > 1e-12 ? mul(a, 1 / n) : v3(0, 1, 0); }
static R clampr(R v, R lo, R hi) { return v < lo ? lo : v > hi ? hi : v; }
static V least(V a, V b) { return v3(fmin(a.x, b.x), fmin(a.y, b.y), fmin(a.z, b.z)); }
static V most(V a, V b) { return v3(fmax(a.x, b.x), fmax(a.y, b.y), fmax(a.z, b.z)); }
static V aside(V n) {  /* any way across n */
    return unit(fabs(n.x) > 0.7 ? v3(-n.z, 0, n.x) : v3(0, n.z, -n.y));
}
static M mat(Q q) {
    R x = q.x, y = q.y, z = q.z, w = q.w;
    M m;
    m.r[0] = v3(1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w));
    m.r[1] = v3(2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w));
    m.r[2] = v3(2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y));
    return m;
}
static V mv(const M* m, V a) { return v3(dot(m->r[0], a), dot(m->r[1], a), dot(m->r[2], a)); }
static V tmv(const M* m, V a) { return add(add(mul(m->r[0], a.x), mul(m->r[1], a.y)), mul(m->r[2], a.z)); }
static M mm(const M* a, const M* b) {
    M o;
    for (int i = 0; i < 3; i++) o.r[i] = tmv(b, a->r[i]);
    return o;
}
static M transposed(const M* a) {
    M o;
    o.r[0] = v3(a->r[0].x, a->r[1].x, a->r[2].x);
    o.r[1] = v3(a->r[0].y, a->r[1].y, a->r[2].y);
    o.r[2] = v3(a->r[0].z, a->r[1].z, a->r[2].z);
    return o;
}
static M inverse(const M* a) {
    V c0 = cross(a->r[1], a->r[2]), c1 = cross(a->r[2], a->r[0]), c2 = cross(a->r[0], a->r[1]);
    R d = dot(a->r[0], c0), k = fabs(d) > 1e-300 ? 1 / d : 0;
    M o;
    o.r[0] = mul(v3(c0.x, c1.x, c2.x), k);
    o.r[1] = mul(v3(c0.y, c1.y, c2.y), k);
    o.r[2] = mul(v3(c0.z, c1.z, c2.z), k);
    return o;
}
static Q qmul(Q a, Q b) {
    Q o;
    o.x = a.w * b.x + a.x * b.w + a.y * b.z - a.z * b.y;
    o.y = a.w * b.y - a.x * b.z + a.y * b.w + a.z * b.x;
    o.z = a.w * b.z + a.x * b.y - a.y * b.x + a.z * b.w;
    o.w = a.w * b.w - a.x * b.x - a.y * b.y - a.z * b.z;
    return o;
}
static Q conj_(Q a) { a.x = -a.x; a.y = -a.y; a.z = -a.z; return a; }
static Q qunit(Q a) {
    R n = sqrt(a.x * a.x + a.y * a.y + a.z * a.z + a.w * a.w);
    if (n < 1e-12) { a.x = a.y = a.z = 0; a.w = 1; return a; }
    a.x /= n; a.y /= n; a.z /= n; a.w /= n;
    return a;
}

/* ------------------------------------------------------------------ shapes */

enum { BALL, ROD, SOLID, FLOOR, MESH };
enum { MAX_CORNERS = 32, MAX_FACES = 60, MAX_EDGES = 90 };

typedef struct {
    int corners, faces, edges, ways;
    V corner[MAX_CORNERS];
    V face_n[MAX_FACES];
    R face_d[MAX_FACES];
    int start[MAX_FACES + 1], around[2 * MAX_EDGES];  /* each face's corners, turning left seen from outside */
    int edge[MAX_EDGES][2];
    V way[MAX_EDGES];  /* the edges' different directions */
} Solid;

typedef struct { V lo, hi; int left, right, first, count; } Node;
typedef struct { int n; V* corner; int* tri; int* order; Node* node; int nodes; } Tris;

typedef struct {
    int kind;
    R r;          /* round it by this much (a ball's, a capsule's) */
    V a, b;       /* its middle, or its ends; a floor's normal */
    R d;          /* a floor's height along it */
    Solid* solid;
    Tris* tris;
    V lo, hi;     /* how far it goes, in the body's space (not a floor) */
} Shape;

static void solid_edges(Solid* s) {
    s->edges = s->ways = 0;
    for (int f = 0; f < s->faces; f++)
        for (int i = s->start[f], n = s->start[f + 1]; i < n; i++) {
            int a = s->around[i], b = s->around[i + 1 < n ? i + 1 : s->start[f]];
            if (a > b || s->edges >= MAX_EDGES) continue;  /* (its other face has it the other way) */
            s->edge[s->edges][0] = a;
            s->edge[s->edges][1] = b;
            s->edges++;
            V w = unit(sub(s->corner[b], s->corner[a]));
            int k = 0;
            while (k < s->ways && fabs(dot(w, s->way[k])) < 0.99999) k++;
            if (k == s->ways) s->way[s->ways++] = w;
        }
}

/* The convex hull of a few points: every plane through three with all the rest behind. */
static int hull(Solid* s, const V* p, int n) {
    memset(s, 0, sizeof *s);
    V lo = p[0], hi = p[0];
    for (int i = 1; i < n; i++) lo = least(lo, p[i]), hi = most(hi, p[i]);
    R size = len(sub(hi, lo)), eps = size * 1e-5;
    if (size < 1e-6) return 0;
    V mid = v3(0, 0, 0);
    int used[MAX_CORNERS] = { 0 };
    for (int i = 0; i < n; i++) mid = mad(mid, p[i], 1.0 / n);
    for (int i = 0; i < n; i++)
        for (int j = i + 1; j < n; j++)
            for (int k = j + 1; k < n; k++) {
                V c = cross(sub(p[j], p[i]), sub(p[k], p[i]));
                if (len(c) < size * size * 1e-7) continue;
                V u = unit(c);
                R d = dot(u, p[i]);
                if (dot(u, mid) > d) u = mul(u, -1), d = -d;
                int out = 0, seen = 0;
                for (int m = 0; m < n && !out; m++) out = dot(u, p[m]) > d + eps;
                for (int f = 0; f < s->faces && !out && !seen; f++)
                    seen = dot(u, s->face_n[f]) > 1 - 1e-6 && fabs(d - s->face_d[f]) < 4 * eps;
                if (out || seen) continue;
                int on[MAX_CORNERS], count = 0;
                V about = v3(0, 0, 0);
                for (int m = 0; m < n; m++)
                    if (dot(u, p[m]) > d - eps) on[count++] = m, about = add(about, p[m]);
                about = mul(about, 1.0 / count);
                V ex = aside(u), ey = cross(u, ex);
                R at[MAX_CORNERS];
                for (int m = 0; m < count; m++) {
                    V q = sub(p[on[m]], about);
                    at[m] = atan2(dot(q, ey), dot(q, ex));
                }
                for (int a = 1; a < count; a++)
                    for (int b = a; b > 0 && at[b] < at[b - 1]; b--) {
                        R t = at[b]; at[b] = at[b - 1]; at[b - 1] = t;
                        int o = on[b]; on[b] = on[b - 1]; on[b - 1] = o;
                    }
                int keep[MAX_CORNERS], kept = 0;  /* (points along an edge aren't corners) */
                for (int m = 0; m < count; m++) {
                    V a = p[on[(m + count - 1) % count]], b = p[on[m]], e = p[on[(m + 1) % count]];
                    if (dot(cross(sub(b, a), sub(e, b)), u) > size * size * 1e-9) keep[kept++] = on[m];
                }
                if (kept < 3) continue;
                if (s->faces >= MAX_FACES || s->start[s->faces] + kept > 2 * MAX_EDGES) return 0;
                int f = s->faces++;
                s->face_n[f] = u;
                s->face_d[f] = d;
                s->start[f + 1] = s->start[f] + kept;
                for (int m = 0; m < kept; m++) s->around[s->start[f] + m] = keep[m], used[keep[m]] = 1;
            }
    if (s->faces < 4) return 0;
    int renamed[MAX_CORNERS];
    for (int i = 0; i < n; i++)
        if (used[i]) renamed[i] = s->corners, s->corner[s->corners++] = p[i];
    for (int i = 0; i < s->start[s->faces]; i++) s->around[i] = renamed[s->around[i]];
    solid_edges(s);
    return 1;
}

/* ------------------------------------------------------------------ bodies, joints, the world */

enum { FREE = 0, STATIC = 1, MOVED = 2, DYNAMIC = 3 };

typedef struct {
    int kind, shapes, room, asleep, group, joints;
    Shape* shape;
    V x, v, w;         /* its middle of mass */
    Q q;
    M rot;
    V com;             /* the middle of mass, from its own origin */
    R mass, im;
    M local, ii;       /* inertia, the inverse of it, in the world's axes */
    M ilocal;
    V lo, hi, dx, dth;
    V to_x;            /* where a moved one goes this step */
    Q to_q;
    int moving;
    R friction, bounce, weight, slow, turn_slow, still;
    unsigned layer, hits;
    V force, torque;
} Body;

enum { PIN = 1, WELD = 2, HINGE = 3, SLIDE = 4, PULL = 5 };

typedef struct {
    int kind, a, b, limited, sprung, snap, collide;
    V la, lb;          /* where it is on each, from their middles */
    Q qa, qb;          /* its axes on each: z is the hinge's, or the way it slides */
    R lo, hi, friction, spring, damp, rest, most, twist;
    R sum[8];          /* last step's impulses */
    R value;           /* how far it is: radians or metres */
    V e[3];            /* a pull's own axes, that its first three sums are along */
} Joint;

/* One thing for the solver to put right: so much of v along n at two bodies' places. */
typedef struct {
    int a, b;
    V n, ra, rb;       /* n on b, -n on a; what turns them */
    V ia, ib;          /* how each turns for it */
    R ma, mb, c, mass, sum, lo, hi, bias, soft_m, soft_i, speed, fastest, friction, top;
    int one;           /* only one way: it may come apart */
    int always, parent, joint, slot;
} Row;

typedef struct { V la, lb, p; R s, jn, j1, j2; } Point;
typedef struct {
    uint64_t key, tri;
    int a, b, n, row;
    V normal;
    R friction, bounce;
    Point pt[4];
} Touch;

typedef struct { int a, b; float p[3], n[3], speed, push; } Hit;

typedef struct {
    V gravity;
    Body* body;
    int bodies, body_room;
    Joint* joint;
    int joints, joint_room;
    Touch *touch, *old;
    int touches, touch_room, olds, old_room;
    int* hash;
    int hash_size;
    Row* row;
    int rows, row_room;
    int* sorted;
    int sorted_count, sorted_room, unsorted;
    int* group;        /* for what lies still together */
    Hit hit[256];
    int hits;
    R time;
    int awake;
} World;

#define GROW(p, n, room, add_)                                                      \
    do {                                                                            \
        if ((n) + (add_) > (room)) {                                                \
            int more_ = (room) ? (room) : 16;                                       \
            while (more_ < (n) + (add_)) more_ *= 2;                                \
            (p) = realloc((p), (size_t)more_ * sizeof *(p));                        \
            memset((p) + (room), 0, (size_t)(more_ - (room)) * sizeof *(p));        \
            (room) = more_;                                                         \
        }                                                                           \
    } while (0)

static Body* there(World* w, int i) {
    return w && i > 0 && i < w->bodies && w->body[i].kind != FREE ? &w->body[i] : NULL;
}

AP_API World* ap_new(double gx, double gy, double gz) {
    World* w = calloc(1, sizeof *w);
    w->gravity = v3(gx, gy, gz);
    GROW(w->body, 0, w->body_room, 1);
    w->bodies = 1;
    w->body[0].kind = STATIC;
    w->body[0].q.w = 1;
    w->body[0].rot = mat(w->body[0].q);
    return w;
}

static void drop_shapes(Body* b) {
    for (int i = 0; i < b->shapes; i++) {
        free(b->shape[i].solid);
        if (b->shape[i].tris) {
            free(b->shape[i].tris->corner);
            free(b->shape[i].tris->tri);
            free(b->shape[i].tris->order);
            free(b->shape[i].tris->node);
            free(b->shape[i].tris);
        }
    }
    free(b->shape);
    b->shape = NULL;
    b->shapes = b->room = 0;
}

AP_API void ap_free(World* w) {
    if (!w) return;
    for (int i = 0; i < w->bodies; i++) drop_shapes(&w->body[i]);
    free(w->body);
    free(w->joint);
    free(w->touch);
    free(w->old);
    free(w->hash);
    free(w->row);
    free(w->sorted);
    free(w->group);
    free(w);
}

AP_API void ap_gravity(World* w, double x, double y, double z) {
    w->gravity = v3(x, y, z);
    for (int i = 1; i < w->bodies; i++) w->body[i].asleep = 0, w->body[i].still = 0;
}

static void turned(Body* b) {
    b->rot = mat(b->q);
    if (b->kind == DYNAMIC) {
        M t = transposed(&b->rot), half = mm(&b->rot, &b->ilocal);
        b->ii = mm(&half, &t);
    }
}

static void bounds(Body* b, R by) {
    V lo = v3(1e18, 1e18, 1e18), hi = v3(-1e18, -1e18, -1e18);
    for (int i = 0; i < b->shapes; i++) {
        const Shape* s = &b->shape[i];
        if (s->kind == FLOOR) {
            b->lo = v3(-1e18, -1e18, -1e18);
            b->hi = v3(1e18, 1e18, 1e18);
            return;
        }
        V c = mul(add(s->lo, s->hi), 0.5), h = mul(sub(s->hi, s->lo), 0.5);
        V at = add(b->x, mv(&b->rot, c)), e;
        e.x = fabs(b->rot.r[0].x) * h.x + fabs(b->rot.r[0].y) * h.y + fabs(b->rot.r[0].z) * h.z;
        e.y = fabs(b->rot.r[1].x) * h.x + fabs(b->rot.r[1].y) * h.y + fabs(b->rot.r[1].z) * h.z;
        e.z = fabs(b->rot.r[2].x) * h.x + fabs(b->rot.r[2].y) * h.y + fabs(b->rot.r[2].z) * h.z;
        lo = least(lo, sub(at, e));
        hi = most(hi, add(at, e));
    }
    if (b->shapes == 0) lo = hi = b->x;
    V m = v3(by, by, by);
    b->lo = sub(lo, m);
    b->hi = add(hi, m);
}

/* Makes a body: kind STATIC, MOVED (it goes where it's told) or DYNAMIC. Its number. */
AP_API int ap_body(World* w, int kind, const double* p, const double* q) {
    int i = 1;
    while (i < w->bodies && w->body[i].kind != FREE) i++;
    if (i == w->bodies) {
        GROW(w->body, w->bodies, w->body_room, 1);
        w->bodies++;
    }
    Body* b = &w->body[i];
    memset(b, 0, sizeof *b);
    b->kind = kind;
    b->x = v3(p[0], p[1], p[2]);
    b->q.x = q[0]; b->q.y = q[1]; b->q.z = q[2]; b->q.w = q[3];
    b->q = qunit(b->q);
    b->friction = 0.6;
    b->bounce = 0.1;
    b->weight = 1;
    b->slow = 0.05;
    b->turn_slow = 0.2;
    b->layer = 1;
    b->hits = 0xffffffffu;
    b->mass = 1;
    turned(b);
    w->unsorted = 1;
    return i;
}

static Shape* new_shape(Body* b, int kind) {
    GROW(b->shape, b->shapes, b->room, 1);
    Shape* s = &b->shape[b->shapes++];
    memset(s, 0, sizeof *s);
    s->kind = kind;
    return s;
}

static void shape_bounds(Shape* s) {
    if (s->kind == SOLID) {
        s->lo = s->hi = s->solid->corner[0];
        for (int i = 1; i < s->solid->corners; i++)
            s->lo = least(s->lo, s->solid->corner[i]), s->hi = most(s->hi, s->solid->corner[i]);
    } else if (s->kind == MESH) {
        s->lo = s->tris->node[0].lo;
        s->hi = s->tris->node[0].hi;
    } else {
        V r = v3(s->r, s->r, s->r);
        s->lo = sub(least(s->a, s->b), r);
        s->hi = add(most(s->a, s->b), r);
    }
}

/* Shapes are given in the body's own space. 0, or -1 if it can't be made of that. */
AP_API int ap_ball(World* w, int i, double x, double y, double z, double r) {
    Body* b = there(w, i);
    if (!b || r <= 0) return -1;
    Shape* s = new_shape(b, BALL);
    s->a = s->b = v3(x, y, z);
    s->r = r;
    shape_bounds(s);
    return 0;
}

AP_API int ap_rod(World* w, int i, const double* a, const double* b_, double r) {
    Body* b = there(w, i);
    if (!b || r <= 0) return -1;
    Shape* s = new_shape(b, ROD);
    s->a = v3(a[0], a[1], a[2]);
    s->b = v3(b_[0], b_[1], b_[2]);
    s->r = r;
    if (len(sub(s->a, s->b)) < 1e-6) s->kind = BALL;
    shape_bounds(s);
    return 0;
}

/* Everything behind a plane (normal n, d along it). */
AP_API int ap_floor(World* w, int i, double x, double y, double z, double d) {
    Body* b = there(w, i);
    if (!b || b->kind == DYNAMIC) return -1;
    Shape* s = new_shape(b, FLOOR);
    R n = len(v3(x, y, z));
    if (n < 1e-9) { b->shapes--; return -1; }
    s->a = mul(v3(x, y, z), 1 / n);
    s->d = d / n;
    return 0;
}

/* The convex solid round n points (of many, those farthest out one way or another). */
AP_API int ap_solid(World* w, int i, const double* p, int n) {
    Body* b = there(w, i);
    if (!b || n < 4) return -1;
    V few[MAX_CORNERS];
    int count = 0;
    if (n <= MAX_CORNERS) {
        for (int k = 0; k < n; k++) few[count++] = v3(p[3 * k], p[3 * k + 1], p[3 * k + 2]);
    } else {
        V lo = v3(1e18, 1e18, 1e18), hi = v3(-1e18, -1e18, -1e18);
        for (int k = 0; k < n; k++) {
            V q = v3(p[3 * k], p[3 * k + 1], p[3 * k + 2]);
            lo = least(lo, q);
            hi = most(hi, q);
        }
        V size = sub(hi, lo);
        size = v3(fmax(size.x, 1e-9), fmax(size.y, 1e-9), fmax(size.z, 1e-9));
        for (int x = -1; x <= 1; x++)
            for (int y = -1; y <= 1; y++)
                for (int z = -1; z <= 1; z++) {
                    if (!x && !y && !z) continue;
                    V u = v3(x / size.x, y / size.y, z / size.z), best = v3(0, 0, 0);
                    R far_ = -1e300;
                    for (int k = 0; k < n; k++) {
                        V q = v3(p[3 * k], p[3 * k + 1], p[3 * k + 2]);
                        R d = dot(u, q);
                        if (d > far_) far_ = d, best = q;
                    }
                    int seen = 0;
                    for (int k = 0; k < count && !seen; k++) seen = len(sub(few[k], best)) < 1e-9;
                    if (!seen && count < MAX_CORNERS) few[count++] = best;
                }
    }
    Solid* made = malloc(sizeof *made);
    if (count < 4 || !hull(made, few, count)) {
        free(made);
        return -1;
    }
    Shape* s = new_shape(b, SOLID);
    s->solid = made;
    shape_bounds(s);
    return 0;
}

/* A box with its middle at p, turned by q. */
AP_API int ap_box(World* w, int i, const double* p, const double* q, double hx, double hy, double hz) {
    Body* b = there(w, i);
    if (!b || hx <= 0 || hy <= 0 || hz <= 0) return -1;
    static const int face[6][4] = { { 1, 3, 7, 5 }, { 0, 4, 6, 2 }, { 2, 6, 7, 3 }, { 0, 1, 5, 4 }, { 4, 5, 7, 6 },
                                    { 0, 2, 3, 1 } };
    Solid* s = calloc(1, sizeof *s);
    Q t;
    t.x = q[0]; t.y = q[1]; t.z = q[2]; t.w = q[3];
    M m = mat(qunit(t));
    V at = v3(p[0], p[1], p[2]);
    s->corners = 8;
    s->faces = 6;
    for (int k = 0; k < 8; k++)
        s->corner[k] = add(at, mv(&m, v3(k & 1 ? hx : -hx, k & 2 ? hy : -hy, k & 4 ? hz : -hz)));
    for (int f = 0; f < 6; f++) {
        s->start[f + 1] = 4 * (f + 1);
        memcpy(&s->around[4 * f], face[f], sizeof face[f]);
        V* c = s->corner;
        s->face_n[f] = unit(cross(sub(c[face[f][1]], c[face[f][0]]), sub(c[face[f][2]], c[face[f][1]])));
        s->face_d[f] = dot(s->face_n[f], c[face[f][0]]);
    }
    solid_edges(s);
    Shape* o = new_shape(b, SOLID);
    o->solid = s;
    shape_bounds(o);
    return 0;
}

static R axis_of(V a, int k) { return k == 0 ? a.x : k == 1 ? a.y : a.z; }

static int split(Tris* t, int first, int count, const V* mid) {
    int me = t->nodes++;
    Node* n = &t->node[me];
    n->lo = v3(1e18, 1e18, 1e18);
    n->hi = v3(-1e18, -1e18, -1e18);
    V ml = n->lo, mh = n->hi;
    for (int i = first; i < first + count; i++) {
        for (int k = 0; k < 3; k++) {
            V c = t->corner[t->tri[3 * t->order[i] + k]];
            n->lo = least(n->lo, c);
            n->hi = most(n->hi, c);
        }
        ml = least(ml, mid[t->order[i]]);
        mh = most(mh, mid[t->order[i]]);
    }
    n->first = first;
    n->count = count;
    n->left = n->right = -1;
    V size = sub(mh, ml);
    int ax = size.x > size.y ? (size.x > size.z ? 0 : 2) : (size.y > size.z ? 1 : 2);
    if (count <= 4 || axis_of(size, ax) < 1e-9) return me;
    R half = (axis_of(ml, ax) + axis_of(mh, ax)) / 2;
    int k = first;
    for (int i = first; i < first + count; i++)
        if (axis_of(mid[t->order[i]], ax) < half) {
            int o = t->order[i];
            t->order[i] = t->order[k];
            t->order[k++] = o;
        }
    if (k == first || k == first + count) return me;
    int left = split(t, first, k - first, mid), right = split(t, k, first + count - k, mid);
    t->node[me].left = left;
    t->node[me].right = right;
    return me;
}

/* Any triangles, for a body that never moves by itself. */
AP_API int ap_mesh(World* w, int i, const double* corners, int n, const int* tris, int count) {
    Body* b = there(w, i);
    if (!b || b->kind == DYNAMIC || count < 1) return -1;
    for (int k = 0; k < 3 * count; k++)
        if (tris[k] < 0 || tris[k] >= n) return -1;
    Tris* t = calloc(1, sizeof *t);
    t->n = count;
    t->corner = malloc((size_t)n * sizeof(V));
    t->tri = malloc((size_t)count * 3 * sizeof(int));
    t->order = malloc((size_t)count * sizeof(int));
    t->node = calloc((size_t)count * 2, sizeof(Node));
    V* mid = malloc((size_t)count * sizeof(V));
    for (int k = 0; k < n; k++) t->corner[k] = v3(corners[3 * k], corners[3 * k + 1], corners[3 * k + 2]);
    memcpy(t->tri, tris, (size_t)count * 3 * sizeof(int));
    for (int k = 0; k < count; k++) {
        t->order[k] = k;
        mid[k] = mul(add(add(t->corner[tris[3 * k]], t->corner[tris[3 * k + 1]]), t->corner[tris[3 * k + 2]]), 1 / 3.0);
    }
    split(t, 0, count, mid);
    free(mid);
    Shape* s = new_shape(b, MESH);
    s->tris = t;
    shape_bounds(s);
    return 0;
}

/* Works out where a body's middle of mass is and how hard it is to turn, of so much mass (kg). Shapes that overlap
   count twice. 0, or -1 if it has no shape. */
AP_API int ap_ready(World* w, int i, double mass) {
    Body* b = there(w, i);
    if (!b) return -1;
    if (b->kind != DYNAMIC) {
        bounds(b, 0.01);
        return 0;
    }
    if (!b->shapes || mass <= 0) return -1;
    R vol = 0;
    V mid = v3(0, 0, 0);
    M c;  /* the sum of x x^T over the volume, about the origin */
    memset(&c, 0, sizeof c);
#define SPREAD(p, q, k)                                                                       \
    c.r[0] = mad(c.r[0], (q), (p).x * (k)), c.r[1] = mad(c.r[1], (q), (p).y * (k)),           \
    c.r[2] = mad(c.r[2], (q), (p).z * (k))
    for (int k = 0; k < b->shapes; k++) {
        const Shape* s = &b->shape[k];
        if (s->kind == SOLID) {  /* as four-cornered pieces from its first corner */
            const Solid* o = s->solid;
            V z = o->corner[0];
            for (int f = 0; f < o->faces; f++)
                for (int m = o->start[f] + 1; m + 1 < o->start[f + 1]; m++) {
                    V q[4] = { z, o->corner[o->around[o->start[f]]], o->corner[o->around[m]],
                               o->corner[o->around[m + 1]] };
                    R u = dot(sub(q[1], z), cross(sub(q[2], z), sub(q[3], z))) / 6;
                    V sum = add(add(q[0], q[1]), add(q[2], q[3]));
                    vol += u;
                    mid = mad(mid, sum, u / 4);
                    for (int e = 0; e < 4; e++) SPREAD(q[e], q[e], u / 20);
                    SPREAD(sum, sum, u / 20);
                }
        } else {
            V along = sub(s->b, s->a), at = mul(add(s->a, s->b), 0.5);
            R r = s->r, h = len(along), ball = 4 * PI * r * r * r / 3, tube = PI * r * r * h;
            V u = h > 1e-9 ? mul(along, 1 / h) : v3(0, 1, 0);
            R cross_ = tube * r * r / 4 + ball * r * r / 5;                   /* across it, and along it */
            R down = tube * h * h / 12 + ball * (r * r / 5 + h * h / 4 + 3 * h * r / 8);
            V t1 = aside(u), t2 = cross(u, t1);
            vol += ball + tube;
            mid = mad(mid, at, ball + tube);
            SPREAD(t1, t1, cross_);
            SPREAD(t2, t2, cross_);
            SPREAD(u, u, down);
            SPREAD(at, at, ball + tube);
        }
    }
    if (vol < 1e-15) return -1;
    mid = mul(mid, 1 / vol);
    SPREAD(mid, mid, -vol);
    R k = mass / vol, trace = c.r[0].x + c.r[1].y + c.r[2].z;
    M in;
    in.r[0] = mul(v3(trace - c.r[0].x, -c.r[0].y, -c.r[0].z), k);
    in.r[1] = mul(v3(-c.r[1].x, trace - c.r[1].y, -c.r[1].z), k);
    in.r[2] = mul(v3(-c.r[2].x, -c.r[2].y, trace - c.r[2].z), k);
    R size = len(sub(b->shape[0].hi, b->shape[0].lo)), floor_ = mass * size * size * 0.001;  /* (never like a needle) */
    in.r[0].x += floor_;
    in.r[1].y += floor_;
    in.r[2].z += floor_;
    for (int s = 0; s < b->shapes; s++) {  /* shapes are kept about the middle of mass */
        Shape* o = &b->shape[s];
        o->a = sub(o->a, mid);
        o->b = sub(o->b, mid);
        o->lo = sub(o->lo, mid);
        o->hi = sub(o->hi, mid);
        for (int f = 0; o->solid && f < o->solid->faces; f++) o->solid->face_d[f] -= dot(o->solid->face_n[f], mid);
        for (int f = 0; o->solid && f < o->solid->corners; f++) o->solid->corner[f] = sub(o->solid->corner[f], mid);
    }
    b->x = add(b->x, mv(&b->rot, mid));
    b->com = add(b->com, mid);
    b->mass = mass;
    b->im = 1 / mass;
    b->local = in;
    b->ilocal = inverse(&in);
    turned(b);
    bounds(b, 0.01);
    return 0;
}

/* ------------------------------------------------------------------ what a program asks and sets */

static void wake(World* w, int i) {
    Body* b = &w->body[i];
    if (b->kind == DYNAMIC) b->asleep = 0, b->still = 0;
}

static void wake_near(World* w, const Body* b) {
    V lo = sub(b->lo, v3(0.05, 0.05, 0.05)), hi = add(b->hi, v3(0.05, 0.05, 0.05));
    for (int i = 1; i < w->bodies; i++) {
        const Body* o = &w->body[i];
        if (o->kind == DYNAMIC && o->asleep && o->lo.x < hi.x && o->hi.x > lo.x && o->lo.y < hi.y && o->hi.y > lo.y &&
            o->lo.z < hi.z && o->hi.z > lo.z)
            wake(w, i);
    }
}

AP_API void ap_unjoin(World* w, int j) {
    if (j < 1 || j > w->joints || !w->joint[j - 1].kind) return;
    Joint* k = &w->joint[j - 1];
    wake(w, k->a);
    wake(w, k->b);
    w->body[k->a].joints--;
    w->body[k->b].joints--;
    k->kind = 0;
}

AP_API void ap_remove(World* w, int i) {
    Body* b = there(w, i);
    if (!b) return;
    for (int j = 0; j < w->joints; j++)
        if (w->joint[j].kind && (w->joint[j].a == i || w->joint[j].b == i)) ap_unjoin(w, j + 1);
    wake_near(w, b);
    drop_shapes(b);
    b->kind = FREE;
    w->unsorted = 1;
    for (int k = 0; k < w->touches; k++)
        if (w->touch[k].a == i || w->touch[k].b == i) w->touch[k].n = 0;
}

/* What it's like: friction, bounce, its share of gravity, how air slows it and its turning; what it's of (bits), what
   it runs into, and a group whose bodies don't run into each other (0: none). */
AP_API void ap_like(World* w, int i, double friction, double bounce, double weight, double slow, double turn_slow,
                    unsigned layer, unsigned hits, int group) {
    Body* b = there(w, i);
    if (!b) return;
    b->friction = friction;
    b->bounce = bounce;
    b->weight = weight;
    b->slow = slow;
    b->turn_slow = turn_slow;
    b->layer = layer;
    b->hits = hits;
    b->group = group;
    wake(w, i);
}

static Q quat(const double* q) {
    Q o;
    o.x = q[0]; o.y = q[1]; o.z = q[2]; o.w = q[3];
    return qunit(o);
}

/* Puts it somewhere at once. */
AP_API void ap_put(World* w, int i, const double* p, const double* q) {
    Body* b = there(w, i);
    if (!b) return;
    wake_near(w, b);
    b->q = quat(q);
    turned(b);
    b->x = add(v3(p[0], p[1], p[2]), mv(&b->rot, b->com));
    b->moving = 0;
    bounds(b, 0.01);
    wake(w, i);
    wake_near(w, b);
}

/* Where a MOVED body is to be at the end of the next step: what's in its way is pushed. */
AP_API void ap_move(World* w, int i, const double* p, const double* q) {
    Body* b = there(w, i);
    if (!b || b->kind != MOVED) return;
    b->to_q = quat(q);
    b->to_x = v3(p[0], p[1], p[2]);
    b->moving = 1;
}

AP_API void ap_speed(World* w, int i, const double* v, const double* turn) {
    Body* b = there(w, i);
    if (!b) return;
    if (v) b->v = v3(v[0], v[1], v[2]);
    if (turn) b->w = v3(turn[0], turn[1], turn[2]);
    wake(w, i);
}

/* A knock at a place: kg m/s. p NULL: at its middle. */
AP_API void ap_knock(World* w, int i, const double* push, const double* p) {
    Body* b = there(w, i);
    if (!b || b->kind != DYNAMIC) return;
    V j = v3(push[0], push[1], push[2]);
    b->v = mad(b->v, j, b->im);
    if (p) b->w = add(b->w, mv(&b->ii, cross(sub(v3(p[0], p[1], p[2]), b->x), j)));
    wake(w, i);
}

/* A force (N) and a twist (N m), for the next step. */
AP_API void ap_push(World* w, int i, const double* f, const double* twist, const double* p) {
    Body* b = there(w, i);
    if (!b || b->kind != DYNAMIC) return;
    V a = v3(f[0], f[1], f[2]);
    b->force = add(b->force, a);
    if (twist) b->torque = add(b->torque, v3(twist[0], twist[1], twist[2]));
    if (p) b->torque = add(b->torque, cross(sub(v3(p[0], p[1], p[2]), b->x), a));
    wake(w, i);
}

/* out: place (3), turn (4), speed (3), turning (3), mass, whether it's asleep. */
AP_API int ap_get(World* w, int i, double* out) {
    Body* b = there(w, i);
    if (!b) return -1;
    V p = sub(b->x, mv(&b->rot, b->com));
    const R all[15] = { p.x, p.y, p.z, b->q.x, b->q.y, b->q.z, b->q.w, b->v.x, b->v.y, b->v.z, b->w.x, b->w.y, b->w.z,
                        b->kind == DYNAMIC ? b->mass : 0, b->asleep };
    memcpy(out, all, sizeof all);
    return 0;
}

/* The 4x4 matrices (rows first) of these bodies, all at once. */
AP_API void ap_matrices(World* w, const int* which, int n, float* out) {
    for (int k = 0; k < n; k++, out += 16) {
        const Body* b = there(w, which[k]);
        memset(out, 0, 16 * sizeof(float));
        out[15] = 1;
        if (!b) continue;
        V p = sub(b->x, mv(&b->rot, b->com));
        const R at[3] = { p.x, p.y, p.z };
        for (int r = 0; r < 3; r++) {
            out[4 * r] = (float)b->rot.r[r].x;
            out[4 * r + 1] = (float)b->rot.r[r].y;
            out[4 * r + 2] = (float)b->rot.r[r].z;
            out[4 * r + 3] = (float)at[r];
        }
    }
}

/* Lies still from the start, till something touches it. */
AP_API void ap_rest(World* w, int i) {
    Body* b = there(w, i);
    if (!b || b->kind != DYNAMIC) return;
    b->v = b->w = v3(0, 0, 0);
    b->asleep = 1;
    b->still = 1;
}

AP_API int ap_awake(World* w) { return w->awake; }

/* ------------------------------------------------------------------ joints */

/* Joins b to a (0: the world), at p (in the world), z of q its axis. Its number. collide: whether they still run into
   each other. */
AP_API int ap_join(World* w, int kind, int a, int b, const double* p, const double* q, int collide) {
    if (!there(w, b) || (a != 0 && !there(w, a)) || a == b || kind < PIN || kind > PULL) return 0;
    int j = 0;
    while (j < w->joints && w->joint[j].kind) j++;
    if (j == w->joints) {
        GROW(w->joint, w->joints, w->joint_room, 1);
        w->joints++;
    }
    Joint* k = &w->joint[j];
    memset(k, 0, sizeof *k);
    Body *A = &w->body[a], *B = &w->body[b];
    V at = v3(p[0], p[1], p[2]);
    Q t = quat(q);
    k->kind = kind;
    k->a = a;
    k->b = b;
    k->collide = collide;
    k->la = tmv(&A->rot, sub(at, A->x));
    k->lb = tmv(&B->rot, sub(at, B->x));
    k->qa = qmul(conj_(A->q), t);
    k->qb = qmul(conj_(B->q), t);
    k->most = k->twist = 1e18;
    A->joints++;
    B->joints++;
    wake(w, a);
    wake(w, b);
    return j + 1;
}

/* A hinge's or slide's ends (lo > hi: none), and the friction that keeps it where it's left (N, or N m). */
AP_API void ap_ends(World* w, int j, double lo, double hi, double friction) {
    if (j < 1 || j > w->joints) return;
    Joint* k = &w->joint[j - 1];
    k->limited = lo <= hi;
    k->lo = lo;
    k->hi = hi;
    k->friction = friction;
    wake(w, k->a);
    wake(w, k->b);
}

/* A spring back to rest: how fast it swings (times a second), how damped (1: not at all past it), and no harder than
   most. snap: it goes to whichever end it's nearer, as a switch does. hertz 0: none. */
AP_API void ap_spring(World* w, int j, double rest, double hertz, double damp, double most_, int snap) {
    if (j < 1 || j > w->joints) return;
    Joint* k = &w->joint[j - 1];
    k->sprung = hertz > 0;
    k->rest = rest;
    k->spring = hertz;
    k->damp = damp;
    k->most = most_;
    k->snap = snap;
    wake(w, k->a);
    wake(w, k->b);
}

/* Where a PULL draws its body's place to, and how hard at the most (N, and N m to turn it; 0: it doesn't). */
AP_API void ap_pull(World* w, int j, const double* p, const double* q, double most_, double twist) {
    if (j < 1 || j > w->joints || w->joint[j - 1].kind != PULL) return;
    Joint* k = &w->joint[j - 1];
    const Body* A = &w->body[k->a];
    Q t = quat(q);
    k->la = tmv(&A->rot, sub(v3(p[0], p[1], p[2]), A->x));
    k->qa = qmul(conj_(A->q), t);
    k->most = most_;
    k->twist = twist;
    wake(w, k->b);
}

/* How far a hinge has turned (radians) or a slide has gone (metres) from where it was joined. */
AP_API double ap_value(World* w, int j) {
    if (j < 1 || j > w->joints) return 0;
    const Joint* k = &w->joint[j - 1];
    const Body *A = &w->body[k->a], *B = &w->body[k->b];
    if (k->kind == SLIDE) {
        Q qa = qmul(A->q, k->qa);
        M m = mat(qa);
        V d = sub(add(B->x, mv(&B->rot, k->lb)), add(A->x, mv(&A->rot, k->la)));
        return dot(d, v3(m.r[0].z, m.r[1].z, m.r[2].z));
    }
    Q r = qmul(conj_(qmul(A->q, k->qa)), qmul(B->q, k->qb));
    R a = 2 * atan2(r.z, r.w);
    return a > PI ? a - 2 * PI : a < -PI ? a + 2 * PI : a;
}

/* How hard a joint was held at the last step's end (N). */
AP_API double ap_strain(World* w, int j) {
    if (j < 1 || j > w->joints) return 0;
    const R* s = w->joint[j - 1].sum;
    return sqrt(s[0] * s[0] + s[1] * s[1] + s[2] * s[2]);
}

/* ------------------------------------------------------------------ what touches */

/* A shape as it's compared: its middle, or ends, or corners, in the space of the comparison. */
typedef struct { V n; R s; int count; V p[8]; R d[8]; } Meet;  /* n from A to B; p on B's side; d: below 0, inside */

/* The nearest points of two stretches of line. */
static void two_lines(V a, V b, V c, V d, V* p, V* q) {
    V u = sub(b, a), v = sub(d, c), r = sub(a, c);
    R uu = dot(u, u), vv = dot(v, v), uv = dot(u, v), ur = dot(u, r), vr = dot(v, r), s = 0, t = 0;
    if (uu > 1e-14 && vv > 1e-14) {
        R det = uu * vv - uv * uv;
        s = det > 1e-10 * uu * vv ? clampr((uv * vr - ur * vv) / det, 0, 1) : 0.5;
        t = (uv * s + vr) / vv;
        if (t < 0) t = 0, s = clampr(-ur / uu, 0, 1);
        else if (t > 1) t = 1, s = clampr((uv - ur) / uu, 0, 1);
    } else if (uu > 1e-14) {
        s = clampr(-ur / uu, 0, 1);
    } else if (vv > 1e-14) {
        t = clampr(vr / vv, 0, 1);
    }
    *p = mad(a, u, s);
    *q = mad(c, v, t);
}

/* Whether a point over a face is within its sides. */
static int within(const Solid* s, int f, V p) {
    int a = s->start[f], b = s->start[f + 1];
    for (int i = a; i < b; i++) {
        V c = s->corner[s->around[i]], e = s->corner[s->around[i + 1 < b ? i + 1 : a]];
        if (dot(cross(sub(e, c), sub(p, c)), s->face_n[f]) < 0) return 0;
    }
    return 1;
}

/* A ball or capsule's middle line (from a to b), against a solid (both in the solid's space): the way out, n from the
   solid; how far; and one or two points on the line. */
static int line_solid(const Solid* s, V a, V b, R r, R margin, Meet* m) {
    R t0 = 0, t1 = 1, best = -1e300;
    V u = sub(b, a);
    int in = 1, face = 0;
    for (int f = 0; f < s->faces; f++) {
        R da = dot(s->face_n[f], a) - s->face_d[f], db = dot(s->face_n[f], b) - s->face_d[f], sep = fmin(da, db);
        if (sep > r + margin) return 0;
        if (sep > best) best = sep, face = f;
        if (da > 0 && db > 0) in = 0;
        else if (da > 0) t0 = fmax(t0, da / (da - db));
        else if (db > 0) t1 = fmin(t1, da / (da - db));
    }
    if (in && s->faces == 2) in = t0 < t1 + 1e-9 && within(s, 0, mad(a, u, (t0 + t1) / 2));  /* (a triangle) */
    if (in && t0 < t1 + 1e-9) {  /* it goes into it */
        m->n = s->face_n[face];
        m->s = best;
    } else {
        R near_ = 1e300;
        V from = v3(0, 0, 0), to = from;
        const V end[2] = { a, b };
        for (int f = 0; f < s->faces; f++)
            for (int k = 0; k < 2; k++) {
                R d = dot(s->face_n[f], end[k]) - s->face_d[f];
                if (d < 0 || d >= near_) continue;
                V p = mad(end[k], s->face_n[f], -d);
                if (within(s, f, p)) near_ = d, from = p, to = end[k];
            }
        for (int e = 0; e < s->edges; e++) {
            V p, q;
            two_lines(s->corner[s->edge[e][0]], s->corner[s->edge[e][1]], a, b, &p, &q);
            R d = len(sub(q, p));
            if (d < near_ - 1e-9) near_ = d, from = p, to = q;
        }
        if (near_ > r + margin) return 0;
        m->n = near_ > 1e-9 ? mul(sub(to, from), 1 / near_) : s->face_n[face];
        m->s = near_;
        m->count = 1;
        m->p[0] = to;
        m->d[0] = near_ - r;
        face = -1;
        for (int f = 0; f < s->faces; f++)
            if (dot(s->face_n[f], m->n) > 0.9995) face = f;
        if (face < 0) return 1;
    }
    m->count = 0;  /* over a face: what's of the line within its sides */
    R lo = 0, hi = 1;
    int st = s->start[face], en = s->start[face + 1];
    for (int i = st; i < en; i++) {
        V c = s->corner[s->around[i]], e = s->corner[s->around[i + 1 < en ? i + 1 : st]];
        V side = cross(sub(e, c), s->face_n[face]);
        R da = dot(side, sub(a, c)), db = dot(side, sub(b, c));
        if (da > 0 && db > 0) lo = 1, hi = 0;
        else if (da > 0) lo = fmax(lo, da / (da - db));
        else if (db > 0) hi = fmin(hi, da / (da - db));
    }
    if (lo > hi) lo = 0, hi = 1;
    for (int k = 0; k < 2; k++) {
        V p = mad(a, u, k ? hi : lo);
        R d = dot(s->face_n[face], p) - s->face_d[face] - r;
        if (d < margin) m->p[m->count] = p, m->d[m->count++] = d;
        if ((hi - lo) * len(u) < 0.002) break;
    }
    return m->count > 0;
}

static void ends_along(const Solid* s, V n, R* lo, R* hi) {
    *lo = 1e300;
    *hi = -1e300;
    for (int i = 0; i < s->corners; i++) {
        R d = dot(n, s->corner[i]);
        if (d < *lo) *lo = d;
        if (d > *hi) *hi = d;
    }
}

/* Clips face `inc` of I against the sides of face `ref` of F, and keeps what's near it. flip: F is B. */
static int clip(const Solid* F, int ref, const Solid* I, int inc, int flip, R margin, Meet* m) {
    V poly[MAX_CORNERS * 2], next[MAX_CORNERS * 2];
    int n = 0;
    for (int i = I->start[inc]; i < I->start[inc + 1]; i++) poly[n++] = I->corner[I->around[i]];
    V N = F->face_n[ref];
    int st = F->start[ref], en = F->start[ref + 1];
    for (int i = st; i < en && n; i++) {
        V c = F->corner[F->around[i]], e = F->corner[F->around[i + 1 < en ? i + 1 : st]];
        V side = unit(cross(sub(e, c), N));
        int k = 0;
        for (int j = 0; j < n; j++) {
            V p = poly[j], q = poly[(j + 1) % n];
            R dp = dot(side, sub(p, c)), dq = dot(side, sub(q, c));
            if (dp <= 1e-9) next[k++] = p;
            if ((dp > 1e-9) != (dq > 1e-9) && k < MAX_CORNERS * 2 - 1) next[k++] = mad(p, sub(q, p), dp / (dp - dq));
            if (k >= MAX_CORNERS * 2 - 2) break;
        }
        n = k;
        memcpy(poly, next, (size_t)n * sizeof(V));
    }
    V keep[MAX_CORNERS * 2];
    R deep[MAX_CORNERS * 2];
    int k = 0;
    for (int j = 0; j < n; j++) {
        R d = dot(N, poly[j]) - F->face_d[ref];
        if (d < margin) keep[k] = poly[j], deep[k++] = d;
    }
    if (!k) return 0;
    /* four of them do: the deepest, the farthest from it, and the farthest to either side */
    int pick[4] = { 0, -1, -1, -1 };
    for (int j = 1; j < k; j++)
        if (deep[j] < deep[pick[0]] - 1e-6) pick[0] = j;
    R far_ = 1e-8, left = 1e-8, right = -1e-8;
    for (int j = 0; j < k; j++) {
        V d = sub(keep[j], keep[pick[0]]);
        if (dot(d, d) > far_) far_ = dot(d, d), pick[1] = j;
    }
    for (int j = 0; j < k && pick[1] >= 0; j++) {
        R area = dot(N, cross(sub(keep[pick[1]], keep[pick[0]]), sub(keep[j], keep[pick[0]])));
        if (area > left) left = area, pick[2] = j;
        if (area < right) right = area, pick[3] = j;
    }
    m->count = 0;
    m->n = flip ? mul(N, -1) : N;
    for (int j = 0; j < 4; j++)
        if (pick[j] >= 0) {
            V p = keep[pick[j]];
            m->p[m->count] = flip ? mad(p, N, -deep[pick[j]]) : p;  /* on B */
            m->d[m->count++] = deep[pick[j]];
        }
    return 1;
}

/* Two solids in one space. thin: A is a triangle, whose sides push only what isn't over it. */
static int solid_solid(const Solid* A, const Solid* B, R margin, int thin, Meet* m) {
    R best = -1e300, edge = -1e300;
    int face = -1, of = 0;
    for (int f = 0; f < A->faces; f++) {
        R lo, hi;
        ends_along(B, A->face_n[f], &lo, &hi);
        R s = lo - A->face_d[f];
        if (s > margin) return 0;
        if (s > best) best = s, face = f, of = 0;
    }
    for (int f = 0; f < B->faces; f++) {
        R lo, hi;
        ends_along(A, B->face_n[f], &lo, &hi);
        R s = lo - B->face_d[f];
        if (s > margin) return 0;
        if (s > best + (of ? 0 : 1e-4) && !(thin && best > -0.03)) best = s, face = f, of = 1;
    }
    V en = v3(0, 1, 0);
    int ea = 0, eb = 0;
    for (int i = 0; i < A->ways; i++)
        for (int j = 0; j < B->ways; j++) {
            V n = cross(A->way[i], B->way[j]);
            R l = len(n), alo, ahi, blo, bhi;
            if (l < 0.02) continue;
            n = mul(n, 1 / l);
            ends_along(A, n, &alo, &ahi);
            ends_along(B, n, &blo, &bhi);
            R s1 = blo - ahi, s2 = alo - bhi, s = fmax(s1, s2);
            if (s > margin) return 0;
            if (s > edge) edge = s, en = s1 > s2 ? n : mul(n, -1), ea = i, eb = j;
        }
    if (edge > best + 0.001 + 0.05 * fabs(best) && !(thin && best > -0.03)) {
        /* edge to edge: the farthest edges that way */
        R fa = -1e300, fb = 1e300;
        int ia = -1, ib = -1;
        for (int i = 0; i < A->edges; i++) {
            V p = A->corner[A->edge[i][0]], q = A->corner[A->edge[i][1]];
            R d = dot(en, add(p, q));
            if (fabs(dot(unit(sub(q, p)), A->way[ea])) > 0.9999 && d > fa) fa = d, ia = i;
        }
        for (int i = 0; i < B->edges; i++) {
            V p = B->corner[B->edge[i][0]], q = B->corner[B->edge[i][1]];
            R d = dot(en, add(p, q));
            if (fabs(dot(unit(sub(q, p)), B->way[eb])) > 0.9999 && d < fb) fb = d, ib = i;
        }
        V p, q;
        two_lines(A->corner[A->edge[ia][0]], A->corner[A->edge[ia][1]], B->corner[B->edge[ib][0]],
                  B->corner[B->edge[ib][1]], &p, &q);
        m->n = en;
        m->count = 1;
        m->p[0] = q;
        m->d[0] = edge;
        return 1;
    }
    const Solid *F = of ? B : A, *I = of ? A : B;
    int inc = 0;
    R low = 1e300;
    for (int f = 0; f < I->faces; f++) {
        R d = dot(I->face_n[f], F->face_n[face]);
        if (d < low) low = d, inc = f;
    }
    return clip(F, face, I, inc, of, margin, m);
}

/* B's shape in A's space. */
static void solid_in(const Solid* s, const M* rot, V at, Solid* out) {
    out->corners = s->corners;
    out->faces = s->faces;
    out->edges = s->edges;
    out->ways = s->ways;
    for (int i = 0; i < s->corners; i++) out->corner[i] = add(at, mv(rot, s->corner[i]));
    for (int i = 0; i < s->faces; i++) {
        out->face_n[i] = mv(rot, s->face_n[i]);
        out->face_d[i] = s->face_d[i] + dot(out->face_n[i], at);
    }
    for (int i = 0; i < s->ways; i++) out->way[i] = mv(rot, s->way[i]);
    memcpy(out->start, s->start, sizeof(int) * (size_t)(s->faces + 1));
    memcpy(out->around, s->around, sizeof(int) * (size_t)s->start[s->faces]);
    memcpy(out->edge, s->edge, sizeof(int) * 2 * (size_t)s->edges);
}

static void triangle(Solid* s, V a, V b, V c) {
    V n = unit(cross(sub(b, a), sub(c, a)));
    static const int around[6] = { 0, 1, 2, 0, 2, 1 };
    s->corners = 3;
    s->faces = 2;
    s->corner[0] = a;
    s->corner[1] = b;
    s->corner[2] = c;
    s->face_n[0] = n;
    s->face_n[1] = mul(n, -1);
    s->face_d[0] = dot(n, a);
    s->face_d[1] = -s->face_d[0];
    s->start[0] = 0;
    s->start[1] = 3;
    s->start[2] = 6;
    memcpy(s->around, around, sizeof around);
    solid_edges(s);
}

static void touch_add(World* w, int a, int b, uint64_t key, uint64_t tri, const M* rot, V at, const Meet* m, int swap) {
    GROW(w->touch, w->touches, w->touch_room, 1);
    Touch* t = &w->touch[w->touches++];
    const Body *A = &w->body[a], *B = &w->body[b];
    memset(t, 0, sizeof *t);
    t->a = a;
    t->b = b;
    t->key = key;
    t->tri = tri;
    V n = mv(rot, m->n);
    if (swap) n = mul(n, -1);  /* (it was worked out with b first) */
    t->normal = n;
    t->friction = sqrt(A->friction * B->friction);
    t->bounce = fmax(A->bounce, B->bounce);
    for (int i = 0; i < m->count && i < 4; i++) {
        Point* p = &t->pt[t->n++];
        V on = add(at, mv(rot, m->p[i]));  /* on the second shape of the comparison */
        if (swap) on = mad(on, n, m->d[i]);
        V half = mad(on, n, -m->d[i] / 2);  /* between the two */
        p->p = half;
        p->la = sub(half, A->x);
        p->lb = sub(half, B->x);
        p->s = m->d[i];
    }
}

/* Two shapes, neither of them triangles or a floor: with Y's in X's space by rot and at. n goes from X to Y. */
static int shapes_meet(const Shape* X, const Shape* Y, const M* rot, V at, R margin, Meet* m) {
    if (X->kind == SOLID && Y->kind == SOLID) {
        Solid o;
        solid_in(Y->solid, rot, at, &o);
        return solid_solid(X->solid, &o, margin, 0, m);
    }
    if (X->kind == SOLID) {
        V a = add(at, mv(rot, Y->a)), b = add(at, mv(rot, Y->b));
        if (!line_solid(X->solid, a, b, Y->r, margin, m)) return 0;
        for (int i = 0; i < m->count; i++) m->p[i] = mad(m->p[i], m->n, -Y->r);
        return 1;
    }
    /* two round ones */
    V a = add(at, mv(rot, Y->a)), b = add(at, mv(rot, Y->b)), p, q;
    two_lines(X->a, X->b, a, b, &p, &q);
    V d = sub(q, p);
    R l = len(d);
    if (l > X->r + Y->r + margin) return 0;
    m->n = l > 1e-9 ? mul(d, 1 / l) : v3(0, 1, 0);
    m->count = 1;
    m->p[0] = mad(q, m->n, -Y->r);
    m->d[0] = l - X->r - Y->r;
    V u = sub(X->b, X->a), v = sub(b, a);
    if (dot(u, u) > 1e-8 && dot(v, v) > 1e-8 && len(cross(unit(u), unit(v))) < 0.05) {  /* side by side */
        V w = unit(u);
        R x0 = 0, x1 = len(u), y0 = dot(w, sub(a, X->a)), y1 = dot(w, sub(b, X->a));
        R lo = fmax(x0, fmin(y0, y1)), hi = fmin(x1, fmax(y0, y1));
        if (hi - lo > 0.004) {
            m->count = 0;
            for (int k = 0; k < 2; k++) {
                R s = k ? hi : lo;
                V on = mad(X->a, w, s), of = mad(a, v, clampr((s - y0) / (y1 - y0), 0, 1));
                m->p[m->count] = mad(of, m->n, -Y->r);
                m->d[m->count++] = dot(m->n, sub(of, on)) - X->r - Y->r;
            }
        }
    }
    return 1;
}

static void meet_mesh(World* w, int a, int b, const Shape* mesh, const Shape* s, const M* rot, V at, R margin,
                      uint64_t key, int swap) {
    /* s in the mesh's space */
    const Tris* t = mesh->tris;
    Solid o, tri;
    V pa = add(at, mv(rot, s->a)), pb = add(at, mv(rot, s->b)), lo, hi;
    const Body* M_ = &w->body[swap ? b : a];
    if (s->kind == SOLID) {
        solid_in(s->solid, rot, at, &o);
        lo = hi = o.corner[0];
        for (int i = 1; i < o.corners; i++) lo = least(lo, o.corner[i]), hi = most(hi, o.corner[i]);
    } else {
        lo = sub(least(pa, pb), v3(s->r, s->r, s->r));
        hi = add(most(pa, pb), v3(s->r, s->r, s->r));
    }
    lo = sub(lo, v3(margin, margin, margin));
    hi = add(hi, v3(margin, margin, margin));
    int stack[64], top = 0, made = 0, which[24], flat[24];
    Meet all[24];
    stack[top++] = 0;
    while (top) {
        const Node* n = &t->node[stack[--top]];
        if (n->lo.x > hi.x || n->hi.x < lo.x || n->lo.y > hi.y || n->hi.y < lo.y || n->lo.z > hi.z || n->hi.z < lo.z)
            continue;
        if (n->left >= 0) {
            if (top < 62) stack[top++] = n->left, stack[top++] = n->right;
            continue;
        }
        for (int i = n->first; i < n->first + n->count && made < 24; i++) {
            const int* c = &t->tri[3 * t->order[i]];
            V p = t->corner[c[0]], q = t->corner[c[1]], r = t->corner[c[2]];
            if (dot(cross(sub(q, p), sub(r, p)), cross(sub(q, p), sub(r, p))) < 1e-18) continue;
            Meet m;
            m.count = 0;
            triangle(&tri, p, q, r);
            int got;
            if (s->kind == SOLID) {
                got = solid_solid(&tri, &o, margin, 1, &m);
            } else {
                got = line_solid(&tri, pa, pb, s->r, margin, &m);
                for (int k = 0; k < m.count && got; k++) m.p[k] = mad(m.p[k], m.n, -s->r);
            }
            if (!got || !m.count) continue;
            flat[made] = fabs(dot(m.n, tri.face_n[0])) > 0.999;
            which[made] = t->order[i];
            all[made++] = m;
        }
    }
    for (int i = 0; i < made; i++) {
        /* what's round, going over an edge between two triangles, isn't to trip on it */
        int trips = 0;
        for (int j = 0; j < made && !flat[i] && !trips; j++)
            trips = flat[j] && fabs(dot(all[j].n, sub(mad(all[i].p[0], all[i].n, -all[i].d[0]),
                                                      mad(all[j].p[0], all[j].n, -all[j].d[0])))) < 0.003;
        if (!trips) touch_add(w, a, b, key, (uint64_t)which[i] + 1, &M_->rot, M_->x, &all[i], swap);
    }
}

static void meet_floor(World* w, int a, int b, const Shape* f, const Shape* s, const M* rot, V at, R margin,
                       uint64_t key, int swap) {
    V p[MAX_CORNERS];
    R d[MAX_CORNERS];
    int n = 0;
    if (s->kind == SOLID) {
        for (int i = 0; i < s->solid->corners; i++) p[n++] = add(at, mv(rot, s->solid->corner[i]));
    } else {
        p[n++] = mad(add(at, mv(rot, s->a)), f->a, -s->r);
        if (s->kind == ROD) p[n++] = mad(add(at, mv(rot, s->b)), f->a, -s->r);
    }
    int k = 0;
    for (int i = 0; i < n; i++) {
        R e = dot(f->a, p[i]) - f->d;
        if (e < margin) p[k] = p[i], d[k++] = e;
    }
    if (!k) return;
    Meet m;
    m.n = f->a;
    m.count = 0;
    int pick[4] = { 0, -1, -1, -1 };
    for (int j = 1; j < k; j++)
        if (d[j] < d[pick[0]] - 1e-6) pick[0] = j;
    R far_ = 1e-8, left = 1e-8, right = -1e-8;
    for (int j = 0; j < k; j++) {
        V e = sub(p[j], p[pick[0]]);
        if (dot(e, e) > far_) far_ = dot(e, e), pick[1] = j;
    }
    for (int j = 0; j < k && pick[1] >= 0; j++) {
        R area = dot(f->a, cross(sub(p[pick[1]], p[pick[0]]), sub(p[j], p[pick[0]])));
        if (area > left) left = area, pick[2] = j;
        if (area < right) right = area, pick[3] = j;
    }
    for (int j = 0; j < 4; j++)
        if (pick[j] >= 0) m.p[m.count] = p[pick[j]], m.d[m.count++] = d[pick[j]];
    const Body* F = &w->body[swap ? b : a];
    touch_add(w, a, b, key, 0, &F->rot, F->x, &m, swap);
}

static int joined(const World* w, int a, int b) {
    if (!w->body[a].joints || !w->body[b].joints) return 0;
    for (int j = 0; j < w->joints; j++) {
        const Joint* k = &w->joint[j];
        if (k->kind && !k->collide && ((k->a == a && k->b == b) || (k->a == b && k->b == a))) return 1;
    }
    return 0;
}

static void pair(World* w, int a, int b, R dt) {
    const Body *A = &w->body[a], *B = &w->body[b];
    if (A->lo.y > B->hi.y || A->hi.y < B->lo.y || A->lo.z > B->hi.z || A->hi.z < B->lo.z) return;
    int la = A->kind == DYNAMIC && !A->asleep, lb = B->kind == DYNAMIC && !B->asleep;
    if (!la && !lb && !((A->kind == DYNAMIC && B->kind == MOVED && B->moving) ||
                        (B->kind == DYNAMIC && A->kind == MOVED && A->moving))) return;
    if (!(A->hits & B->layer) || !(B->hits & A->layer) || (A->group && A->group == B->group)) return;
    if (joined(w, a, b)) return;
    R margin = 0.01 + fmin(0.6, len(sub(A->v, B->v)) * dt);  /* what will meet before the next look */
    for (int i = 0; i < A->shapes; i++)
        for (int j = 0; j < B->shapes; j++) {
            const Shape *X = &A->shape[i], *Y = &B->shape[j];
            uint64_t key = ((uint64_t)a << 40) ^ ((uint64_t)b << 16) ^ ((uint64_t)i << 8) ^ (uint64_t)j;
            int swap = 0;  /* the first of the comparison: a mesh, a floor or a solid */
            if (Y->kind > X->kind) swap = 1;
            const Shape *P = swap ? Y : X, *S = swap ? X : Y;
            const Body *PB = swap ? B : A, *SB = swap ? A : B;
            if (S->kind >= FLOOR) continue;
            M t = transposed(&PB->rot), rot = mm(&t, &SB->rot);
            V at = tmv(&PB->rot, sub(SB->x, PB->x));
            if (P->kind == MESH) {
                meet_mesh(w, a, b, P, S, &rot, at, margin, key, swap);
            } else if (P->kind == FLOOR) {
                meet_floor(w, a, b, P, S, &rot, at, margin, key, swap);
            } else {
                Meet m;
                m.count = 0;
                if (shapes_meet(P, S, &rot, at, margin, &m) && m.count)
                    touch_add(w, a, b, key, 0, &PB->rot, PB->x, &m, swap);
            }
        }
}

typedef struct { R lo; int i; } Order;
static int before(const void* a, const void* b) {
    R x = ((const Order*)a)->lo, y = ((const Order*)b)->lo;
    return x < y ? -1 : x > y;
}

static void sort_bodies(World* w) {
    if (w->unsorted) {
        Order* all = malloc((size_t)w->bodies * sizeof *all);
        int n = 0;
        for (int i = 1; i < w->bodies; i++)
            if (w->body[i].kind != FREE && w->body[i].shapes) all[n].lo = w->body[i].lo.x, all[n++].i = i;
        qsort(all, (size_t)n, sizeof *all, before);
        GROW(w->sorted, 0, w->sorted_room, n + 1);
        for (int i = 0; i < n; i++) w->sorted[i] = all[i].i;
        w->sorted_count = n;
        w->unsorted = 0;
        free(all);
        return;
    }
    int* s = w->sorted;  /* (nearly in order: they've hardly moved) */
    for (int i = 1; i < w->sorted_count; i++) {
        int me = s[i], j = i;
        R lo = w->body[me].lo.x;
        for (; j > 0 && w->body[s[j - 1]].lo.x > lo; j--) s[j] = s[j - 1];
        s[j] = me;
    }
}

static void find_touches(World* w, R dt) {
    w->touches = 0;
    for (int i = 0; i < w->sorted_count; i++) {
        int a = w->sorted[i];
        R hi = w->body[a].hi.x;
        int fixed = w->body[a].kind == STATIC;
        for (int j = i + 1; j < w->sorted_count && w->body[w->sorted[j]].lo.x <= hi; j++) {
            int b = w->sorted[j];
            if (fixed && w->body[b].kind == STATIC) continue;
            if (a < b) pair(w, a, b, dt);
            else pair(w, b, a, dt);
        }
    }
}

/* ------------------------------------------------------------------ the solver */

static void remember(World* w) {
    /* last step's touches, by what they were between */
    int size = 64;
    while (size < 2 * w->olds) size *= 2;
    if (size > w->hash_size) {
        w->hash = realloc(w->hash, (size_t)size * sizeof(int));
        w->hash_size = size;
    }
    for (int i = 0; i < w->hash_size; i++) w->hash[i] = -1;
    for (int i = 0; i < w->olds; i++) {
        uint64_t h = (w->old[i].key * 0x9E3779B97F4A7C15ull) ^ (w->old[i].tri * 0xC2B2AE3D27D4EB4Full);
        int k = (int)((h >> 20) & (uint64_t)(w->hash_size - 1));
        while (w->hash[k] >= 0) k = (k + 1) & (w->hash_size - 1);
        w->hash[k] = i;
    }
}

static const Touch* recall(const World* w, const Touch* t) {
    uint64_t h = (t->key * 0x9E3779B97F4A7C15ull) ^ (t->tri * 0xC2B2AE3D27D4EB4Full);
    for (int k = (int)((h >> 20) & (uint64_t)(w->hash_size - 1)); w->hash[k] >= 0; k = (k + 1) & (w->hash_size - 1)) {
        const Touch* o = &w->old[w->hash[k]];
        if (o->key == t->key && o->tri == t->tri) return o;
    }
    return NULL;
}

/* A row that asks for n . (vb - va) + rb . wb - ra . wa: how far off it is (c), and how softly it's put right. */
static Row* row(World* w, int a, int b, V n, V ra, V rb, R c) {
    GROW(w->row, w->rows, w->row_room, 1);
    Row* r = &w->row[w->rows++];
    const Body *A = &w->body[a], *B = &w->body[b];
    memset(r, 0, sizeof *r);
    r->a = a;
    r->b = b;
    r->n = n;
    r->ra = ra;
    r->rb = rb;
    r->c = c;
    r->lo = -1e18;
    r->hi = 1e18;
    r->parent = r->joint = -1;
    r->ma = A->kind == DYNAMIC && !A->asleep ? A->im : 0;
    r->mb = B->kind == DYNAMIC && !B->asleep ? B->im : 0;
    if (r->ma > 0) r->ia = mv(&A->ii, ra);
    if (r->mb > 0) r->ib = mv(&B->ii, rb);
    R k = (r->ma + r->mb) * dot(n, n) + dot(ra, r->ia) + dot(rb, r->ib);
    r->mass = k > 1e-12 ? 1 / k : 0;
    return r;
}

static void softly(Row* r, R hertz, R damp, R h, int always) {
    R om = 2 * PI * hertz, a1 = 2 * damp + h * om, a2 = h * om * a1, a3 = 1 / (1 + a2);
    r->bias = om / a1;
    r->soft_m = a2 * a3;
    r->soft_i = a3;
    r->always = always;
}

static R going(const World* w, const Row* r) {
    const Body *A = &w->body[r->a], *B = &w->body[r->b];
    return dot(r->n, sub(B->v, A->v)) + dot(r->rb, B->w) - dot(r->ra, A->w);
}

static void give(World* w, const Row* r, R j) {
    Body *A = &w->body[r->a], *B = &w->body[r->b];
    if (r->ma > 0) A->v = mad(A->v, r->n, -r->ma * j), A->w = mad(A->w, r->ia, -j);
    if (r->mb > 0) B->v = mad(B->v, r->n, r->mb * j), B->w = mad(B->w, r->ib, j);
}

static void solve(World* w, R h, int soft) {
    for (int i = 0; i < w->rows; i++) {
        Row* r = &w->row[i];
        if (r->mass == 0) continue;
        R bias = 0, km = 1, ki = 0, lo = r->lo, hi = r->hi;
        if (r->parent >= 0) {
            hi = r->friction * w->row[r->parent].sum;
            lo = -hi;
        } else {
            const Body *A = &w->body[r->a], *B = &w->body[r->b];
            R c = r->c + dot(r->n, sub(B->dx, A->dx)) + dot(r->rb, B->dth) - dot(r->ra, A->dth);
            if (r->one && c > 0) {
                bias = c / h;
            } else if ((soft || r->always) && r->soft_m > 0) {
                bias = r->bias * c;
                if (r->one) bias = fmax(bias, -r->fastest);
                km = r->soft_m;
                ki = r->soft_i;
            }
        }
        R j = -r->mass * km * (going(w, r) + bias) - ki * r->sum;
        R sum = clampr(r->sum + j, lo, hi);
        j = sum - r->sum;
        r->sum = sum;
        give(w, r, j);
    }
}

static R hinge_value(const Body* A, const Body* B, const Joint* k) {
    Q r = qmul(conj_(qmul(A->q, k->qa)), qmul(B->q, k->qb));
    R a = 2 * atan2(r.z, r.w);
    return a > PI ? a - 2 * PI : a < -PI ? a + 2 * PI : a;
}

static void joint_rows(World* w, int j, R h) {
    Joint* k = &w->joint[j];
    const Body *A = &w->body[k->a], *B = &w->body[k->b];
    if (!(A->kind == DYNAMIC && !A->asleep) && !(B->kind == DYNAMIC && !B->asleep)) return;
    R hz = fmin(60, 0.25 / h), damp = 2;
    V ra = mv(&A->rot, k->la), rb = mv(&B->rot, k->lb), zero = v3(0, 0, 0);
    V d = sub(add(B->x, rb), add(A->x, ra));
    M fa = mat(qmul(A->q, k->qa)), fb = mat(qmul(B->q, k->qb));
    V ax = v3(fa.r[0].x, fa.r[1].x, fa.r[2].x), ay = v3(fa.r[0].y, fa.r[1].y, fa.r[2].y);
    V az = v3(fa.r[0].z, fa.r[1].z, fa.r[2].z), bz = v3(fb.r[0].z, fb.r[1].z, fb.r[2].z);
    int first = w->rows, always = 0;
    R f = 1e18, tw = 1e18;
    if (k->kind == PULL) {
        if (k->sprung) hz = fmin(hz, k->spring);
        damp = 1;
        always = 1;
        f = k->most * h;
        tw = k->twist * h;
    }
    Row* r;
#define SLOT(n_) (w->row[w->rows - 1].joint = j, w->row[w->rows - 1].slot = (n_))
    if (k->kind != SLIDE) {
        V e[3] = { v3(1, 0, 0), v3(0, 1, 0), v3(0, 0, 1) };
        if (k->kind == PULL) {  /* the first is straight to the hand, so that an arm at its limit pulls that way */
            V was = add(add(mul(k->e[0], k->sum[0]), mul(k->e[1], k->sum[1])), mul(k->e[2], k->sum[2]));
            if (len(d) > 0.002) e[0] = unit(d), e[1] = aside(e[0]), e[2] = cross(e[0], e[1]);
            for (int i = 0; i < 3; i++) k->e[i] = e[i], k->sum[i] = dot(was, e[i]);
        }
        for (int i = 0; i < 3; i++) {
            r = row(w, k->a, k->b, e[i], cross(ra, e[i]), cross(rb, e[i]), dot(d, e[i]));
            softly(r, hz, damp, h, always);
            r->lo = -f;
            r->hi = f;
            SLOT(i);
        }
    } else {
        const V e[2] = { ax, ay };
        for (int i = 0; i < 2; i++) {  /* (its arm on a goes as far as b is) */
            r = row(w, k->a, k->b, e[i], cross(add(ra, d), e[i]), cross(rb, e[i]), dot(d, e[i]));
            softly(r, hz, damp, h, 0);
            SLOT(i);
        }
    }
    if (k->kind == HINGE) {
        V off = cross(az, bz);
        const V e[2] = { ax, ay };
        for (int i = 0; i < 2; i++) {
            r = row(w, k->a, k->b, zero, e[i], e[i], dot(off, e[i]));
            softly(r, hz, damp, h, 0);
            SLOT(3 + i);
        }
    } else if (k->kind == WELD || k->kind == SLIDE || (k->kind == PULL && tw > 0)) {
        Q q = qmul(conj_(qmul(A->q, k->qa)), qmul(B->q, k->qb));
        R s = q.w < 0 ? -2 : 2;
        V off = mv(&fa, v3(q.x * s, q.y * s, q.z * s));
        const V e[3] = { v3(1, 0, 0), v3(0, 1, 0), v3(0, 0, 1) };
        for (int i = 0; i < 3; i++) {
            r = row(w, k->a, k->b, zero, e[i], e[i], dot(off, e[i]));
            softly(r, hz, damp, h, always);
            r->lo = -tw;
            r->hi = tw;
            SLOT(3 + i);
        }
    }
    if (k->kind == HINGE || k->kind == SLIDE) {  /* what it's free to do */
        int turns = k->kind == HINGE;
        V n = turns ? zero : az, ja = turns ? az : cross(add(ra, d), az), jb = turns ? az : cross(rb, az);
        R at = turns ? hinge_value(A, B, k) : dot(d, az);
        k->value = at;
        if (k->sprung) {
            R rest = k->snap ? (at > (k->lo + k->hi) / 2 ? k->hi : k->lo) : k->rest;
            r = row(w, k->a, k->b, n, ja, jb, at - rest);
            softly(r, fmin(k->spring, 0.25 / h), k->damp, h, 1);
            r->lo = -k->most * h;
            r->hi = k->most * h;
            SLOT(6);
        }
        if (k->friction > 0) {
            r = row(w, k->a, k->b, n, ja, jb, 0);
            r->lo = -k->friction * h;
            r->hi = k->friction * h;
            SLOT(7);
        }
        if (k->limited)
            for (int i = 0; i < 2; i++) {
                R s = i ? -1 : 1;
                r = row(w, k->a, k->b, mul(n, s), mul(ja, s), mul(jb, s), i ? k->hi - at : at - k->lo);
                softly(r, hz, damp, h, 0);
                r->one = 1;
                r->fastest = 8;
                r->lo = 0;
            }
    }
    for (int i = first; i < w->rows; i++) {
        r = &w->row[i];
        if (r->joint >= 0) r->sum = clampr(k->sum[r->slot], r->lo, r->hi);
    }
}

static int find_group(int* g, int i) {
    while (g[i] != i) i = g[i] = g[g[i]];
    return i;
}

static void put_to_sleep(World* w, R dt) {
    int* g = w->group = realloc(w->group, (size_t)w->bodies * 2 * sizeof(int));
    int* restless = g + w->bodies;
    for (int i = 0; i < w->bodies; i++) {
        Body* b = &w->body[i];
        g[i] = i;
        restless[i] = 0;
        if (b->kind != DYNAMIC || b->asleep) continue;
        b->still = dot(b->v, b->v) < 0.0025 && dot(b->w, b->w) < 0.01 ? b->still + dt : 0;
    }
    for (int j = 0; j < w->joints; j++) {
        const Joint* k = &w->joint[j];
        if (!k->kind) continue;
        if (k->kind == PULL) w->body[k->b].still = 0;
        if (w->body[k->a].kind == DYNAMIC && w->body[k->b].kind == DYNAMIC)
            g[find_group(g, k->a)] = find_group(g, k->b);
    }
    for (int i = 0; i < w->touches; i++) {
        const Touch* t = &w->touch[i];
        Body *A = &w->body[t->a], *B = &w->body[t->b];
        if (A->kind == DYNAMIC && B->kind == DYNAMIC) g[find_group(g, t->a)] = find_group(g, t->b);
        else if (A->kind == MOVED && dot(A->v, A->v) + dot(A->w, A->w) > 1e-6) B->still = 0;
        else if (B->kind == MOVED && dot(B->v, B->v) + dot(B->w, B->w) > 1e-6) A->still = 0;
    }
    for (int i = 1; i < w->bodies; i++)
        if (w->body[i].kind == DYNAMIC && !w->body[i].asleep && w->body[i].still < 0.5) restless[find_group(g, i)] = 1;
    w->awake = 0;
    for (int i = 1; i < w->bodies; i++) {
        Body* b = &w->body[i];
        if (b->kind != DYNAMIC || b->asleep) continue;
        if (restless[find_group(g, i)]) {
            w->awake++;
        } else {
            b->asleep = 1;
            b->v = b->w = v3(0, 0, 0);
        }
    }
}

static int wake_what_is_struck(World* w) {
    int woken = 0;
    for (int i = 0; i < w->touches; i++) {
        const Touch* t = &w->touch[i];
        for (int k = 0; k < 2; k++) {
            Body *S = &w->body[k ? t->a : t->b], *O = &w->body[k ? t->b : t->a];
            if (!S->asleep || S->kind != DYNAMIC || O->asleep) continue;
            R s = 1;
            for (int p = 0; p < t->n; p++) s = fmin(s, t->pt[p].s);
            if (dot(O->v, O->v) + dot(O->w, O->w) * 0.01 < 0.01 || s > 0.02 + len(O->v) * 0.02) continue;
            S->asleep = 0;
            S->still = 0;
            woken++;
        }
    }
    for (int j = 0; j < w->joints; j++) {
        const Joint* k = &w->joint[j];
        if (!k->kind) continue;
        Body *A = &w->body[k->a], *B = &w->body[k->b];
        int a = A->kind == DYNAMIC, b = B->kind == DYNAMIC;
        if (a && A->asleep && ((b && !B->asleep) || (B->kind == MOVED && B->moving)))
            A->asleep = 0, A->still = 0, woken++;
        if (b && B->asleep && ((a && !A->asleep) || (A->kind == MOVED && A->moving)))
            B->asleep = 0, B->still = 0, woken++;
    }
    return woken;
}

/* Goes dt seconds on, in so many substeps (4 is plenty at 60 steps a second). How many bodies are awake. */
AP_API int ap_step(World* w, double dt, int substeps) {
    if (dt <= 0) return w->awake;
    if (substeps < 1) substeps = 1;
    R h = dt / substeps;
    w->hits = 0;
    w->time += dt;
    int live = 0;
    for (int i = 1; i < w->bodies; i++) {
        Body* b = &w->body[i];
        if (b->kind == MOVED) {
            b->v = b->w = v3(0, 0, 0);
            if (b->moving) {
                b->v = mul(sub(b->to_x, b->x), 1 / dt);
                Q q = qmul(b->to_q, conj_(b->q));
                R s = q.w < 0 ? -1 : 1, n = sqrt(q.x * q.x + q.y * q.y + q.z * q.z);
                if (n > 1e-9) b->w = mul(v3(q.x * s / n, q.y * s / n, q.z * s / n), 2 * atan2(n, q.w * s) / dt);
                live++;
            }
        }
        if (b->kind == DYNAMIC && !b->asleep) live++;
        if (b->kind == MOVED || (b->kind == DYNAMIC && !b->asleep)) {
            bounds(b, 0.01);
            V far_ = mul(b->v, dt);
            b->lo = add(b->lo, least(far_, v3(0, 0, 0)));
            b->hi = add(b->hi, most(far_, v3(0, 0, 0)));
        }
        b->dx = b->dth = v3(0, 0, 0);
    }
    if (!live && !w->unsorted) {
        w->touches = w->olds = 0;
        return w->awake = 0;
    }
    sort_bodies(w);
    Touch* spare = w->old;  /* this step's go where the ones before last were */
    int room = w->old_room;
    w->old = w->touch;
    w->olds = w->touches;
    w->old_room = w->touch_room;
    w->touch = spare;
    w->touch_room = room;
    remember(w);
    for (int again = 0; again < 4; again++) {
        find_touches(w, dt);
        if (!wake_what_is_struck(w)) break;
    }
    w->rows = 0;
    for (int j = 0; j < w->joints; j++)
        if (w->joint[j].kind) joint_rows(w, j, h);
    int contacts = w->rows;
    R hz = fmin(30, 0.25 / h);
    for (int i = 0; i < w->touches; i++) {
        Touch* t = &w->touch[i];
        const Body *A = &w->body[t->a], *B = &w->body[t->b];
        const Touch* o = recall(w, t);
        V t1 = aside(t->normal), t2 = cross(t->normal, t1);
        int both = A->kind == DYNAMIC && !A->asleep && B->kind == DYNAMIC && !B->asleep;
        t->row = w->rows;
        for (int k = 0; k < t->n; k++) {
            Point* p = &t->pt[k];
            R best = 0.0004;  /* (2 cm) */
            for (int m = 0; o && m < o->n; m++) {
                /* where it was on a, or on b, whichever has turned less: they're from their middles, in the world */
                V d = sub(p->la, o->pt[m].la), e = sub(p->lb, o->pt[m].lb);
                R far_ = fmin(dot(d, d), dot(e, e));
                if (far_ < best) best = far_, p->jn = o->pt[m].jn, p->j1 = o->pt[m].j1, p->j2 = o->pt[m].j2;
            }
            if (o && dot(o->normal, t->normal) < 0.9) p->jn = p->j1 = p->j2 = 0;
            V n = t->normal;
            Row* r = row(w, t->a, t->b, n, cross(p->la, n), cross(p->lb, n), 0);
            r->c = p->s > 0 ? p->s : p->s < -0.0005 ? p->s + 0.0005 : 0;
            softly(r, both ? hz : 2 * hz, 10, h, 0);
            r->one = 1;
            r->fastest = 3;
            r->lo = 0;
            r->sum = p->jn;
            r->speed = going(w, r);
            int up = w->rows - 1;
            for (int m = 0; m < 2; m++) {
                V u = m ? t2 : t1;
                r = row(w, t->a, t->b, u, cross(p->la, u), cross(p->lb, u), 0);
                r->parent = up;
                r->friction = t->friction;
                r->sum = m ? p->j2 : p->j1;
            }
        }
    }
    for (int s = 0; s < substeps; s++) {
        for (int i = 1; i < w->bodies; i++) {
            Body* b = &w->body[i];
            if (b->kind != DYNAMIC || b->asleep) continue;
            b->v = add(b->v, mul(add(mul(w->gravity, b->weight), mul(b->force, b->im)), h));
            b->w = mad(b->w, mv(&b->ii, b->torque), h);
            b->v = mul(b->v, 1 / (1 + h * b->slow));
            b->w = mul(b->w, 1 / (1 + h * b->turn_slow));
            R v = len(b->v), t = len(b->w);
            if (v > 200) b->v = mul(b->v, 200 / v);
            if (t > 60) b->w = mul(b->w, 60 / t);
        }
        for (int i = 0; i < w->rows; i++) give(w, &w->row[i], w->row[i].sum);
        solve(w, h, 1);
        for (int i = 1; i < w->bodies; i++) {
            Body* b = &w->body[i];
            if (b->kind == MOVED ? !b->moving : b->kind != DYNAMIC || b->asleep) continue;
            b->dx = mad(b->dx, b->v, h);
            b->dth = mad(b->dth, b->w, h);
            b->x = mad(b->x, b->v, h);
            Q q;
            q.x = b->w.x * h / 2;
            q.y = b->w.y * h / 2;
            q.z = b->w.z * h / 2;
            q.w = 1;
            b->q = qunit(qmul(q, b->q));
        }
        solve(w, h, 0);
        for (int i = contacts; i < w->rows; i++)
            if (w->row[i].sum > w->row[i].top) w->row[i].top = w->row[i].sum;
    }
    for (int i = 0; i < w->touches; i++) {  /* bounce, and what's to be told of it */
        Touch* t = &w->touch[i];
        R speed = 0, push = 0;
        V at = v3(0, 0, 0);
        for (int k = 0; k < t->n; k++) {
            Row* r = &w->row[t->row + 3 * k];
            if (r->top > 0 && r->speed < -1 && t->bounce > 0) {
                R j = -r->mass * (going(w, r) + t->bounce * r->speed), sum = fmax(0, r->sum + j);
                give(w, r, sum - r->sum);
                r->sum = sum;
            }
            t->pt[k].jn = r->sum;
            t->pt[k].j1 = r[1].sum;
            t->pt[k].j2 = r[2].sum;
            if (r->top > 0) {
                push += r->top;
                if (-r->speed > speed) speed = -r->speed, at = add(w->body[t->a].x, t->pt[k].la);
            }
        }
        if (speed > 0.3 && w->hits < 256) {
            Hit* o = &w->hit[w->hits++];
            o->a = t->a;
            o->b = t->b;
            o->p[0] = (float)at.x; o->p[1] = (float)at.y; o->p[2] = (float)at.z;
            o->n[0] = (float)t->normal.x; o->n[1] = (float)t->normal.y; o->n[2] = (float)t->normal.z;
            o->speed = (float)speed;
            o->push = (float)(push * substeps);
        }
    }
    for (int i = 0; i < contacts; i++)
        if (w->row[i].joint >= 0) w->joint[w->row[i].joint].sum[w->row[i].slot] = w->row[i].sum;
    for (int i = 1; i < w->bodies; i++) {
        Body* b = &w->body[i];
        if (b->kind == MOVED && b->moving) b->x = b->to_x, b->q = b->to_q;
        if (b->kind == MOVED || (b->kind == DYNAMIC && !b->asleep)) turned(b);
        b->force = b->torque = v3(0, 0, 0);
    }
    put_to_sleep(w, dt);
    for (int i = 1; i < w->bodies; i++) {
        Body* b = &w->body[i];
        if (b->kind == MOVED || b->kind == DYNAMIC) {
            if (b->kind == MOVED || !b->asleep || b->still < 0.5 + 2 * dt) bounds(b, 0.01);
            b->moving = 0;
        }
    }
    return w->awake;
}

/* ------------------------------------------------------------------ what a program may ask */

AP_API int ap_hits(World* w, Hit* out, int most_) {
    int n = w->hits < most_ ? w->hits : most_;
    memcpy(out, w->hit, (size_t)n * sizeof *out);
    return n;
}

/* The bodies that touch this one, and how hard each is pushed (N s a step). */
AP_API int ap_touching(World* w, int i, int* who, double* push, int most_) {
    int n = 0;
    for (int k = 0; k < w->touches; k++) {
        const Touch* t = &w->touch[k];
        if (t->a != i && t->b != i) continue;
        R j = 0;
        int near_ = 0;
        for (int p = 0; p < t->n; p++) j += t->pt[p].jn, near_ |= t->pt[p].s < 0.004;
        if (!near_ && j <= 0) continue;
        int o = t->a == i ? t->b : t->a, m = 0;
        while (m < n && who[m] != o) m++;
        if (m == n) {
            if (n >= most_) break;
            who[n] = o;
            push[n++] = 0;
        }
        push[m] += j;
    }
    return n;
}

/* A line from p along u (unit) against a shape in its body's space: how far, or a big number. */
static R line_shape(const Shape* s, V p, V u, R far_, V* n) {
    if (s->kind == FLOOR) {
        R d = dot(s->a, p) - s->d, v = dot(s->a, u);
        if (d < 0 || v >= -1e-12) return 1e18;
        *n = s->a;
        return -d / v;
    }
    if (s->kind == SOLID) {
        R t0 = 0, t1 = far_;
        int hit = 0;
        for (int f = 0; f < s->solid->faces; f++) {
            R d = dot(s->solid->face_n[f], p) - s->solid->face_d[f], v = dot(s->solid->face_n[f], u);
            if (fabs(v) < 1e-12) {
                if (d > 0) return 1e18;
                continue;
            }
            R t = -d / v;
            if (v < 0 && t > t0) t0 = t, *n = s->solid->face_n[f], hit = 1;
            if (v > 0 && t < t1) t1 = t;
            if (t0 > t1) return 1e18;
        }
        return hit ? t0 : 1e18;
    }
    if (s->kind == MESH) {
        R best = 1e18;
        const Tris* t = s->tris;
        int stack[64], top = 0;
        stack[top++] = 0;
        while (top) {
            const Node* o = &t->node[stack[--top]];
            R t0 = 0, t1 = fmin(far_, best);
            for (int k = 0; k < 3 && t0 <= t1; k++) {
                R a = axis_of(o->lo, k) - axis_of(p, k), b = axis_of(o->hi, k) - axis_of(p, k), v = axis_of(u, k);
                if (fabs(v) < 1e-12) {
                    if (a > 0 || b < 0) t1 = -1;
                    continue;
                }
                a /= v;
                b /= v;
                t0 = fmax(t0, fmin(a, b));
                t1 = fmin(t1, fmax(a, b));
            }
            if (t0 > t1) continue;
            if (o->left >= 0) {
                if (top < 62) stack[top++] = o->left, stack[top++] = o->right;
                continue;
            }
            for (int i = o->first; i < o->first + o->count; i++) {
                const int* c = &t->tri[3 * t->order[i]];
                V a = t->corner[c[0]], e = sub(t->corner[c[1]], a), g = sub(t->corner[c[2]], a), q = cross(u, g);
                R det = dot(e, q);
                if (fabs(det) < 1e-14) continue;
                V m = sub(p, a), z = cross(m, e);
                R x = dot(m, q) / det, y = dot(u, z) / det, d = dot(g, z) / det;
                if (x < 0 || y < 0 || x + y > 1 || d < 0 || d >= best || d > far_) continue;
                best = d;
                *n = unit(cross(e, g));
                if (dot(*n, u) > 0) *n = mul(*n, -1);
            }
        }
        return best;
    }
    /* a ball, or a capsule: its side, then its ends */
    R best = 1e18;
    V ab = sub(s->b, s->a), ap = sub(p, s->a);
    R l = dot(ab, ab);
    if (l > 1e-12) {
        V m = mad(ap, ab, -dot(ap, ab) / l), k = mad(u, ab, -dot(u, ab) / l);
        R a = dot(k, k), b = dot(m, k), c = dot(m, m) - s->r * s->r, q = b * b - a * c;
        if (a > 1e-12 && q >= 0) {
            R t = (-b - sqrt(q)) / a, y = (dot(ap, ab) + t * dot(u, ab)) / l;
            if (t >= 0 && y >= 0 && y <= 1) best = t, *n = unit(mad(m, k, t));
        }
    }
    for (int k = 0; k < (l > 1e-12 ? 2 : 1); k++) {
        V m = sub(p, k ? s->b : s->a);
        R b = dot(m, u), c = dot(m, m) - s->r * s->r, q = b * b - c;
        if (q < 0) continue;
        R t = -b - sqrt(q);
        if (t >= 0 && t < best) best = t, *n = unit(mad(m, u, t));
    }
    return best;
}

/* The first thing a line meets, of what's in layers: its number, or 0. out: how far, the place (3), its normal (3). */
AP_API int ap_ray(World* w, const double* p, const double* u, double far_, unsigned layers, int except, double* out) {
    V a = v3(p[0], p[1], p[2]), way = unit(v3(u[0], u[1], u[2])), n = v3(0, 1, 0);
    int got = 0;
    R best = far_;
    V end = mad(a, way, far_), lo = least(a, end), hi = most(a, end);
    for (int i = 1; i < w->bodies; i++) {
        const Body* b = &w->body[i];
        if (b->kind == FREE || i == except || !(b->layer & layers)) continue;
        if (b->lo.x > hi.x || b->hi.x < lo.x || b->lo.y > hi.y || b->hi.y < lo.y || b->lo.z > hi.z || b->hi.z < lo.z)
            continue;
        V q = tmv(&b->rot, sub(a, b->x)), v = tmv(&b->rot, way);
        for (int k = 0; k < b->shapes; k++) {
            V m = n;
            R t = line_shape(&b->shape[k], q, v, best, &m);
            if (t < best) best = t, got = i, n = mv(&b->rot, m);
        }
    }
    if (got) {
        V at = mad(a, way, best);
        const R all[7] = { best, at.x, at.y, at.z, n.x, n.y, n.z };
        memcpy(out, all, sizeof all);
    }
    return got;
}

/* The nearest place on a triangle. */
static V nearest_on(V p, V a, V b, V c) {
    V ab = sub(b, a), ac = sub(c, a), ap = sub(p, a);
    R d1 = dot(ab, ap), d2 = dot(ac, ap);
    if (d1 <= 0 && d2 <= 0) return a;
    V bp = sub(p, b);
    R d3 = dot(ab, bp), d4 = dot(ac, bp);
    if (d3 >= 0 && d4 <= d3) return b;
    R vc = d1 * d4 - d3 * d2;
    if (vc <= 0 && d1 >= 0 && d3 <= 0) return mad(a, ab, d1 / fmax(d1 - d3, 1e-300));
    V cp = sub(p, c);
    R d5 = dot(ab, cp), d6 = dot(ac, cp);
    if (d6 >= 0 && d5 <= d6) return c;
    R vb = d5 * d2 - d1 * d6;
    if (vb <= 0 && d2 >= 0 && d6 <= 0) return mad(a, ac, d2 / fmax(d2 - d6, 1e-300));
    R va = d3 * d6 - d5 * d4;
    if (va <= 0 && d4 >= d3 && d5 >= d6) return mad(b, sub(c, b), (d4 - d3) / fmax((d4 - d3) + (d5 - d6), 1e-300));
    R all = va + vb + vc;
    if (fabs(all) < 1e-300) return a;
    return mad(mad(a, ab, vb / all), ac, vc / all);
}

/* Which of a mesh's triangles come within a box of r round a place: up to NEAR of them. */
enum { NEAR = 1024 };
static int tris_by(const Tris* t, V p, R r, int* out) {
    int stack[64], top = 0, n = 0;
    stack[top++] = 0;
    while (top) {
        const Node* o = &t->node[stack[--top]];
        if (o->lo.x > p.x + r || o->hi.x < p.x - r || o->lo.y > p.y + r || o->hi.y < p.y - r || o->lo.z > p.z + r ||
            o->hi.z < p.z - r) continue;
        if (o->left >= 0) {
            if (top < 62) stack[top++] = o->left, stack[top++] = o->right;
            continue;
        }
        for (int i = o->first; i < o->first + o->count && n < NEAR; i++) {
            const int* c = &t->tri[3 * t->order[i]];
            V x = t->corner[c[0]], y = t->corner[c[1]], z = t->corner[c[2]];
            V lo = least(x, least(y, z)), hi = most(x, most(y, z));
            if (lo.x > p.x + r || hi.x < p.x - r || lo.y > p.y + r || hi.y < p.y - r || lo.z > p.z + r ||
                hi.z < p.z - r || len(cross(sub(y, x), sub(z, x))) < 1e-10) continue;
            out[n++] = t->order[i];
        }
    }
    return n;
}

typedef struct { V a, b, c, n; } Face;

/* The faces of a body's shapes that come within r of a place in its space. */
static int faces_by(const Body* b, V p, R r, Face* out) {
    int n = 0;
    for (int k = 0; k < b->shapes; k++) {
        const Shape* s = &b->shape[k];
        if (s->kind == MESH) {
            int near_[NEAR];
            const int many = tris_by(s->tris, p, r, near_);
            for (int t = 0; t < many && n < NEAR; t++) {
                const int* c = &s->tris->tri[3 * near_[t]];
                Face f = { s->tris->corner[c[0]], s->tris->corner[c[1]], s->tris->corner[c[2]], v3(0, 0, 0) };
                f.n = unit(cross(sub(f.b, f.a), sub(f.c, f.a)));
                if (len(sub(p, nearest_on(p, f.a, f.b, f.c))) <= r) out[n++] = f;
            }
        } else if (s->kind == SOLID) {
            const Solid* o = s->solid;
            for (int f = 0; f < o->faces; f++)
                for (int i = o->start[f] + 1; i + 1 < o->start[f + 1] && n < NEAR; i++) {
                    Face g = { o->corner[o->around[o->start[f]]], o->corner[o->around[i]],
                               o->corner[o->around[i + 1]], o->face_n[f] };
                    if (len(sub(p, nearest_on(p, g.a, g.b, g.c))) <= r) out[n++] = g;
                }
        }
    }
    return n;
}

/* Something fingers close over, no farther than r from a place: an edge, a ledge, a rung, a knob, on what's fixed (or
   moved by the game). What's near is felt all round for so far (span), and there's a hold if it bends away from the
   hand by at least so much (sharp, radians). Its body, or 0. out: how far, where (3), the way out of what's nearest
   (3), and how far it bends; if there's none, but something's near, its body's number, below 0, and as much of it. */
AP_API int ap_hold(World* w, const double* p, double r, double span, double sharp, unsigned layers, double* out) {
    const V a = v3(p[0], p[1], p[2]);
    const R all = r + span;
    Face* face = malloc(sizeof(Face) * NEAR);
    R best = 1e18;
    int got = 0, held = 0;
    for (int i = 1; face && i < w->bodies; i++) {
        const Body* b = &w->body[i];
        if ((b->kind != STATIC && b->kind != MOVED) || !(b->layer & layers)) continue;
        if (b->lo.x > a.x + r || b->hi.x < a.x - r || b->lo.y > a.y + r || b->hi.y < a.y - r || b->lo.z > a.z + r ||
            b->hi.z < a.z - r) continue;
        const V q = tmv(&b->rot, sub(a, b->x));
        const int n = faces_by(b, q, all, face);
        V on = q, up = v3(0, 1, 0), edge;
        R far_ = 1e18, bend = 0;
        for (int k = 0; k < n; k++) {
            V x = nearest_on(q, face[k].a, face[k].b, face[k].c);
            R d = len(sub(q, x)), over = dot(face[k].n, sub(q, x));
            /* (of two as near, the one it's more over) */
            if (d < far_ - 1e-6 || (d < far_ + 1e-6 && fabs(over) > fabs(dot(up, sub(q, x)))))
                far_ = d, on = x, up = face[k].n;
        }
        edge = on;
        const R way = dot(up, sub(q, on)) < 0 ? -1 : 1;  /* (a mesh that's inside out) */
        up = mul(up, way);
        for (int k = 0; far_ <= r && k < n; k++) {
            const V m = mul(face[k].n, way), x = nearest_on(on, face[k].a, face[k].b, face[k].c);
            if (len(sub(x, on)) > span) continue;
            const R turn = acos(fmax(-1, fmin(1, dot(m, up))));
            if (turn < sharp || turn > 2.62 || turn <= bend) continue;  /* (nor the back of something thin) */
            const V corner[3] = { face[k].a, face[k].b, face[k].c };
            int out_ = 0;
            for (int j = 0; j < 3; j++) {  /* does it come towards the hand? then it's a corner of the room */
                const V along = sub(corner[j], x);
                const V y = mad(x, along, fmin(1, span / fmax(len(along), 1e-9)));
                out_ |= dot(sub(y, on), up) > 0.004;
            }
            if (!out_) bend = turn, edge = x;
        }
        for (int k = 0; k < b->shapes; k++) {
            const Shape* s = &b->shape[k];
            if ((s->kind != BALL && s->kind != ROD) || s->r > span) continue;
            V x = s->a, y;
            if (s->kind == ROD) two_lines(s->a, s->b, q, q, &x, &y);
            const V v = sub(q, x);
            const R d = fmax(0, len(v) - s->r);
            if (d < far_) far_ = d, up = unit(v), on = edge = mad(x, up, s->r), bend = 2.6;
        }
        if (far_ > r) continue;
        const int hold = bend > 0;
        if (held && !hold) continue;
        if (far_ >= best && hold == held) continue;
        best = far_;
        held = hold;
        got = hold ? i : -i;
        const V at = add(b->x, mv(&b->rot, edge)), m = mv(&b->rot, up);
        const R tell[8] = { far_, at.x, at.y, at.z, m.x, m.y, m.z, bend };
        memcpy(out, tell, sizeof tell);
    }
    free(face);
    return got;
}

/* What's nearest to a place, no farther than r: up to `most_` of them, the nearest first. out: for each how far (below
   0: inside it), and its nearest place. */
AP_API int ap_near(World* w, const double* p, double r, unsigned layers, int* who, double* out, int most_) {
    V a = v3(p[0], p[1], p[2]);
    int n = 0;
    for (int i = 1; i < w->bodies; i++) {
        const Body* b = &w->body[i];
        if (b->kind == FREE || !(b->layer & layers)) continue;
        if (b->lo.x > a.x + r || b->hi.x < a.x - r || b->lo.y > a.y + r || b->hi.y < a.y - r || b->lo.z > a.z + r ||
            b->hi.z < a.z - r) continue;
        V q = tmv(&b->rot, sub(a, b->x)), on = q;
        R best = r;
        int got = 0;
        for (int k = 0; k < b->shapes; k++) {
            const Shape* s = &b->shape[k];
            R d = 1e18;
            V at = q;
            Meet m;
            m.count = 0;
            if (s->kind == FLOOR) {
                d = dot(s->a, q) - s->d;
                at = mad(q, s->a, -d);
            } else if (s->kind == SOLID) {
                if (line_solid(s->solid, q, q, 0, r, &m) && m.count) d = m.d[0], at = mad(q, m.n, -d);
            } else if (s->kind == MESH) {
                int near_[NEAR];
                const int many = tris_by(s->tris, q, r, near_);
                for (int t = 0; t < many; t++) {
                    const int* c = &s->tris->tri[3 * near_[t]];
                    V x = nearest_on(q, s->tris->corner[c[0]], s->tris->corner[c[1]], s->tris->corner[c[2]]);
                    R far_ = len(sub(q, x));
                    if (far_ < d) d = far_, at = x;
                }
            } else {
                V x, y;
                two_lines(s->a, s->b, q, q, &x, &y);
                V v = sub(q, x);
                d = len(v) - s->r;
                at = mad(x, unit(v), s->r);
            }
            if (d < best) best = d, on = at, got = 1;
        }
        if (!got) continue;
        on = add(b->x, mv(&b->rot, on));
        if (n == most_ && out[4 * n - 4] <= best) continue;
        int k = n < most_ ? n++ : n - 1;
        for (; k > 0 && out[4 * (k - 1)] > best; k--) who[k] = who[k - 1], memcpy(&out[4 * k], &out[4 * k - 4], 32);
        who[k] = i;
        out[4 * k] = best;
        out[4 * k + 1] = on.x;
        out[4 * k + 2] = on.y;
        out[4 * k + 3] = on.z;
    }
    return n;
}
