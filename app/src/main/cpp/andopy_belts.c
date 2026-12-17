/* andopy_belts: conveyor belts for procibattle.factory, stepped in native code (andopy_belts.py).

   Each belt holds up to `cap` items, front first: an item id and s, how far along the belt it is
   (0..1). Each step, every belt in `order` (the front of each line first, as procibattle steps them)
   moves its items forward by speed * dt, keeping `gap` between them; the front item, on reaching the
   end, goes on to the belt in front (next[k] >= 0) or, when a machine is in front (next[k] == -1), to
   whatever hand(k, item) says took it. next[k] == -2: nothing takes it, so it waits at the end.

   This is procibattle.factory.Piece._step_belt, item for item, in doubles: the same factory gives the
   same items either way. Built into libandopy_voxel. */

#ifdef _WIN32
#define AB_API __declspec(dllexport)
#else
#define AB_API __attribute__((visibility("default")))
#endif

typedef int (*ab_hand_fn)(int belt, int item);

typedef struct {
    int n, cap;          /* belts, the most items a belt holds */
    double gap;          /* the least gap between items */
    const double *speed; /* n: tiles a second */
    const int *next;     /* n: the belt in front, -1 a machine (ask hand), -2 nothing */
    const int *order;    /* n: the order to step them in */
    int *count;          /* n: items on each */
    int *item;           /* n * cap: item ids, the front first */
    double *s;           /* n * cap: how far along */
} AbBelts;

/* Whether belt k would take an item now: empty, or its last item far enough along. */
AB_API int ab_wants(const AbBelts *b, int k) {
    int c = b->count[k];
    if (c >= b->cap) return 0;
    return c == 0 || b->s[k * b->cap + c - 1] >= b->gap;
}

/* Puts an item at the back of belt k (at s); 1 if it took it. */
AB_API int ab_add(AbBelts *b, int k, int item, double s) {
    if (k < 0 || k >= b->n || !ab_wants(b, k)) return 0;
    int c = b->count[k];
    b->item[k * b->cap + c] = item;
    b->s[k * b->cap + c] = s;
    b->count[k] = c + 1;
    return 1;
}

/* Steps every belt by dt; returns how many items went on (to belts and machines). */
AB_API int ab_step(AbBelts *b, double dt, ab_hand_fn hand) {
    int moved = 0;
    for (int o = 0; o < b->n; o++) {
        int k = b->order[o];
        int c = b->count[k], kept = 0, have_limit = 0;
        int *it = b->item + k * b->cap;
        double *ss = b->s + k * b->cap;
        double move = b->speed[k] * dt, limit = 0.0;
        for (int i = 0; i < c; i++) {
            int name = it[i];
            double s = ss[i] + move;
            if (!have_limit) {
                if (s >= 1.0) {
                    int nx = b->next[k], took = 0;
                    if (nx >= 0 && nx != k) took = ab_add(b, nx, name, 0.0);
                    else if (nx == -1 && hand) took = hand(k, name);
                    if (took) {
                        moved++;
                        continue;
                    }
                    s = 1.0;
                }
            } else if (s > limit) {
                s = limit;
            }
            it[kept] = name;
            ss[kept] = s;
            kept++;
            limit = s - b->gap;
            have_limit = 1;
        }
        b->count[k] = kept;
    }
    return moved;
}

/* Every belt's items as (belt, item, s) rows into out (3 doubles a row, up to max rows), for drawing
   them all at once; returns the number of rows. */
AB_API int ab_dump(const AbBelts *b, double *out, int max) {
    int r = 0;
    for (int k = 0; k < b->n; k++) {
        for (int i = 0; i < b->count[k] && r < max; i++, r++) {
            out[r * 3] = k;
            out[r * 3 + 1] = b->item[k * b->cap + i];
            out[r * 3 + 2] = b->s[k * b->cap + i];
        }
    }
    return r;
}
