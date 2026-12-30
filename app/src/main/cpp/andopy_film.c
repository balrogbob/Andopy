/* andopy_film: moving pictures and sound small enough to send to a friend (andopy_film.py).

   A picture is packed as a JPEG is (its colour and brightness apart, blocks of 8 by 8 as waves, the finer ones
   coarsely, and the tables of its standard's Annex K), but without a file's headers, and only the squares of 16 by 16
   that aren't as they were when they were last sent. Sound is IMA ADPCM: four bits a sample. What's read back may be
   anything at all: nothing's read or written past its end, whatever it says. Built into libandopy_voxel. */

#ifdef _WIN32
#define AF_API __declspec(dllexport)
#else
#define AF_API __attribute__((visibility("default")))
#endif

#include <math.h>
#include <string.h>

typedef unsigned char u8;
typedef unsigned int u32;
typedef unsigned long long u64;

#define BIGGEST 4096                    /* pixels, each way */

static const u8 ZIG[64] = {0, 1, 8, 16, 9, 2, 3, 10, 17, 24, 32, 25, 18, 11, 4, 5, 12, 19, 26, 33, 40, 48, 41, 34, 27, 20,
    13, 6, 7, 14, 21, 28, 35, 42, 49, 56, 57, 50, 43, 36, 29, 22, 15, 23, 30, 37, 44, 51, 58, 59, 52, 45, 38, 31, 39, 46,
    53, 60, 61, 54, 47, 55, 62, 63};
static const u8 COARSE[2][64] = {        /* how coarsely each wave is kept: brightness, colour (row by row) */
    {16, 11, 10, 16, 24, 40, 51, 61, 12, 12, 14, 19, 26, 58, 60, 55, 14, 13, 16, 24, 40, 57, 69, 56, 14, 17, 22, 29, 51,
     87, 80, 62, 18, 22, 37, 56, 68, 109, 103, 77, 24, 35, 55, 64, 81, 104, 113, 92, 49, 64, 78, 87, 103, 121, 120, 101,
     72, 92, 95, 98, 112, 100, 103, 99},
    {17, 18, 24, 47, 99, 99, 99, 99, 18, 21, 26, 66, 99, 99, 99, 99, 24, 26, 56, 99, 99, 99, 99, 99, 47, 66, 99, 99, 99,
     99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99,
     99, 99, 99, 99, 99, 99}};

/* The standard's Huffman codes: how many there are of each length, 1 to 16 bits, and what they stand for. */
static const u8 DC_N[2][16] = {{0, 1, 5, 1, 1, 1, 1, 1, 1}, {0, 3, 1, 1, 1, 1, 1, 1, 1, 1, 1}};
static const u8 DC_V[12] = {0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11};
static const u8 AC_N[2][16] = {{0, 2, 1, 3, 3, 2, 4, 3, 5, 5, 4, 4, 0, 0, 1, 0x7d}, {0, 2, 1, 2, 4, 4, 3, 4, 7, 5, 4, 4, 0, 1, 2, 0x77}};
static const u8 AC_V[2][162] = {
    {0x01, 0x02, 0x03, 0x00, 0x04, 0x11, 0x05, 0x12, 0x21, 0x31, 0x41, 0x06, 0x13, 0x51, 0x61, 0x07, 0x22, 0x71, 0x14, 0x32,
     0x81, 0x91, 0xa1, 0x08, 0x23, 0x42, 0xb1, 0xc1, 0x15, 0x52, 0xd1, 0xf0, 0x24, 0x33, 0x62, 0x72, 0x82, 0x09, 0x0a, 0x16,
     0x17, 0x18, 0x19, 0x1a, 0x25, 0x26, 0x27, 0x28, 0x29, 0x2a, 0x34, 0x35, 0x36, 0x37, 0x38, 0x39, 0x3a, 0x43, 0x44, 0x45,
     0x46, 0x47, 0x48, 0x49, 0x4a, 0x53, 0x54, 0x55, 0x56, 0x57, 0x58, 0x59, 0x5a, 0x63, 0x64, 0x65, 0x66, 0x67, 0x68, 0x69,
     0x6a, 0x73, 0x74, 0x75, 0x76, 0x77, 0x78, 0x79, 0x7a, 0x83, 0x84, 0x85, 0x86, 0x87, 0x88, 0x89, 0x8a, 0x92, 0x93, 0x94,
     0x95, 0x96, 0x97, 0x98, 0x99, 0x9a, 0xa2, 0xa3, 0xa4, 0xa5, 0xa6, 0xa7, 0xa8, 0xa9, 0xaa, 0xb2, 0xb3, 0xb4, 0xb5, 0xb6,
     0xb7, 0xb8, 0xb9, 0xba, 0xc2, 0xc3, 0xc4, 0xc5, 0xc6, 0xc7, 0xc8, 0xc9, 0xca, 0xd2, 0xd3, 0xd4, 0xd5, 0xd6, 0xd7, 0xd8,
     0xd9, 0xda, 0xe1, 0xe2, 0xe3, 0xe4, 0xe5, 0xe6, 0xe7, 0xe8, 0xe9, 0xea, 0xf1, 0xf2, 0xf3, 0xf4, 0xf5, 0xf6, 0xf7, 0xf8,
     0xf9, 0xfa},
    {0x00, 0x01, 0x02, 0x03, 0x11, 0x04, 0x05, 0x21, 0x31, 0x06, 0x12, 0x41, 0x51, 0x07, 0x61, 0x71, 0x13, 0x22, 0x32, 0x81,
     0x08, 0x14, 0x42, 0x91, 0xa1, 0xb1, 0xc1, 0x09, 0x23, 0x33, 0x52, 0xf0, 0x15, 0x62, 0x72, 0xd1, 0x0a, 0x16, 0x24, 0x34,
     0xe1, 0x25, 0xf1, 0x17, 0x18, 0x19, 0x1a, 0x26, 0x27, 0x28, 0x29, 0x2a, 0x35, 0x36, 0x37, 0x38, 0x39, 0x3a, 0x43, 0x44,
     0x45, 0x46, 0x47, 0x48, 0x49, 0x4a, 0x53, 0x54, 0x55, 0x56, 0x57, 0x58, 0x59, 0x5a, 0x63, 0x64, 0x65, 0x66, 0x67, 0x68,
     0x69, 0x6a, 0x73, 0x74, 0x75, 0x76, 0x77, 0x78, 0x79, 0x7a, 0x82, 0x83, 0x84, 0x85, 0x86, 0x87, 0x88, 0x89, 0x8a, 0x92,
     0x93, 0x94, 0x95, 0x96, 0x97, 0x98, 0x99, 0x9a, 0xa2, 0xa3, 0xa4, 0xa5, 0xa6, 0xa7, 0xa8, 0xa9, 0xaa, 0xb2, 0xb3, 0xb4,
     0xb5, 0xb6, 0xb7, 0xb8, 0xb9, 0xba, 0xc2, 0xc3, 0xc4, 0xc5, 0xc6, 0xc7, 0xc8, 0xc9, 0xca, 0xd2, 0xd3, 0xd4, 0xd5, 0xd6,
     0xd7, 0xd8, 0xd9, 0xda, 0xe2, 0xe3, 0xe4, 0xe5, 0xe6, 0xe7, 0xe8, 0xe9, 0xea, 0xf2, 0xf3, 0xf4, 0xf5, 0xf6, 0xf7, 0xf8,
     0xf9, 0xfa}};

typedef struct {
    unsigned short code[256];           /* by what it stands for */
    u8 len[256];
    int first[17], count[17], at[17];   /* by how long it is */
    const u8 *what;
} codes;

typedef struct {                        /* (made anew for each picture: nothing's shared between threads) */
    codes dc[2], ac[2];
    float wave[8][8];
    float q[2][64];
} tables;

static void codes_make(codes *c, const u8 *n, const u8 *what) {
    int code = 0, k = 0;
    memset(c, 0, sizeof(*c));
    c->what = what;
    for (int l = 1; l <= 16; l++) {
        c->first[l] = code;
        c->count[l] = n[l - 1];
        c->at[l] = k;
        for (int i = 0; i < n[l - 1]; i++, k++, code++) {
            c->code[what[k]] = (unsigned short)code;
            c->len[what[k]] = (u8)l;
        }
        code <<= 1;
    }
}

static void tables_make(tables *t, int quality) {
    quality = quality < 1 ? 1 : quality > 100 ? 100 : quality;
    int scale = quality < 50 ? 5000 / quality : 200 - quality * 2;
    for (int i = 0; i < 2; i++) {
        codes_make(&t->dc[i], DC_N[i], DC_V);
        codes_make(&t->ac[i], AC_N[i], AC_V[i]);
        for (int k = 0; k < 64; k++) {
            int q = (COARSE[i][k] * scale + 50) / 100;
            t->q[i][k] = (float)(q < 1 ? 1 : q > 255 ? 255 : q);
        }
    }
    for (int u = 0; u < 8; u++)
        for (int x = 0; x < 8; x++)
            t->wave[u][x] = (float)(cos((2 * x + 1) * u * 3.14159265358979 / 16) * (u ? 0.5 : 0.353553390593273762));
}

/* -------------------------------------------------------------------------------------------------- bits */

typedef struct {
    u8 *out;
    int n, most;                        /* bytes; it stops at most, and full says so */
    u64 bits;
    int have, full;
} writer;

static void put(writer *w, u32 v, int n) {
    w->bits = (w->bits << n) | (v & ((1u << n) - 1));
    w->have += n;
    while (w->have >= 8) {
        w->have -= 8;
        if (w->n < w->most) w->out[w->n++] = (u8)(w->bits >> w->have);
        else w->full = 1;
    }
}

typedef struct {
    const u8 *in;
    int n, at, have;
    u64 bits;
    int bad;
} reader;

static u32 get(reader *r, int n) {
    if (n == 0) return 0;
    while (r->have < n) {
        if (r->at >= r->n + 8) r->bad = 1;                      /* (well past the end: it was cut short) */
        r->bits = (r->bits << 8) | (r->at < r->n ? r->in[r->at] : 0);
        r->at++;
        r->have += 8;
        if (r->bad) return 0;
    }
    r->have -= n;
    return (u32)(r->bits >> r->have) & ((1u << n) - 1);
}

/* How many squares are left as they are: as many noughts as its number has bits after the first, then those. */
static void put_run(writer *w, u32 v) {
    int n = 0;
    v++;
    while (v >> (n + 1)) n++;
    put(w, 0, n);
    put(w, v, n + 1);
}

static u32 get_run(reader *r) {
    int n = 0;
    while (!get(r, 1)) if (++n > 20 || r->bad) { r->bad = 1; return 0; }
    return ((1u << n) | get(r, n)) - 1;
}

static int size_of(int v) {
    int n = 0;
    if (v < 0) v = -v;
    while (v) { n++; v >>= 1; }
    return n;
}

static void put_number(writer *w, int v, int n) { put(w, (u32)(v < 0 ? v + (1 << n) - 1 : v), n); }

static int get_number(reader *r, int n) {
    if (n == 0) return 0;
    int v = (int)get(r, n);
    return v < (1 << (n - 1)) ? v - (1 << n) + 1 : v;
}

static int get_code(reader *r, const codes *c) {
    int code = 0;
    for (int l = 1; l <= 16; l++) {
        code = (code << 1) | (int)get(r, 1);
        if (code - c->first[l] < c->count[l] && code >= c->first[l]) return c->what[c->at[l] + code - c->first[l]];
    }
    r->bad = 1;
    return 0;
}

/* -------------------------------------------------------------------------------------------------- blocks */

static void block_put(writer *w, const tables *t, int kind, const float *p, int step, int *dc) {
    float a[8][8], v;
    int c[64], last = 0;
    for (int y = 0; y < 8; y++)
        for (int u = 0; u < 8; u++) {
            v = 0;
            for (int x = 0; x < 8; x++) v += p[y * step + x] * t->wave[u][x];
            a[u][y] = v;                                        /* (turned, so that the next goes along rows too) */
        }
    for (int k = 0; k < 64; k++) {
        int u = ZIG[k] & 7, z = ZIG[k] >> 3;
        v = 0;
        for (int y = 0; y < 8; y++) v += a[u][y] * t->wave[z][y];
        v /= t->q[kind][ZIG[k]];
        c[k] = (int)(v < 0 ? v - 0.5f : v + 0.5f);
        if (c[k] > 1023) c[k] = 1023;
        if (c[k] < -1023) c[k] = -1023;
        if (c[k]) last = k;
    }
    int d = c[0] - *dc, n = size_of(d), run = 0;
    *dc = c[0];
    put(w, t->dc[kind].code[n], t->dc[kind].len[n]);
    if (n) put_number(w, d, n);
    for (int k = 1; k <= last; k++) {
        if (!c[k]) { run++; continue; }
        for (; run > 15; run -= 16) put(w, t->ac[kind].code[0xf0], t->ac[kind].len[0xf0]);
        n = size_of(c[k]);
        put(w, t->ac[kind].code[run << 4 | n], t->ac[kind].len[run << 4 | n]);
        put_number(w, c[k], n);
        run = 0;
    }
    if (last < 63) put(w, t->ac[kind].code[0], t->ac[kind].len[0]);
}

static void block_get(reader *r, const tables *t, int kind, float *p, int step, int *dc) {
    float c[64], a[8][8], v;
    int wide = 0;
    memset(c, 0, sizeof(c));
    *dc += get_number(r, get_code(r, &t->dc[kind]));
    if (*dc > 2047) *dc = 2047;                                 /* (only nonsense goes there) */
    if (*dc < -2047) *dc = -2047;
    c[0] = *dc * t->q[kind][0];
    for (int k = 1; k < 64 && !r->bad;) {
        int s = get_code(r, &t->ac[kind]), n = s & 15;
        if (!n) {
            if (s != 0xf0) break;
            k += 16;
            continue;
        }
        k += s >> 4;
        if (k > 63) { r->bad = 1; break; }
        c[ZIG[k]] = get_number(r, n) * t->q[kind][ZIG[k]];
        k++;
        wide = 1;
    }
    if (!wide) {
        v = c[0] * 0.125f;
        for (int y = 0; y < 8; y++) for (int x = 0; x < 8; x++) p[y * step + x] = v;
        return;
    }
    for (int z = 0; z < 8; z++)
        for (int x = 0; x < 8; x++) {
            v = 0;
            for (int u = 0; u < 8; u++) v += c[z * 8 + u] * t->wave[u][x];
            a[z][x] = v;
        }
    for (int y = 0; y < 8; y++) {
        for (int x = 0; x < 8; x++) p[y * step + x] = 0;
        for (int z = 0; z < 8; z++) for (int x = 0; x < 8; x++) p[y * step + x] += a[z][x] * t->wave[z][y];
    }
}

/* -------------------------------------------------------------------------------------------------- pictures */

/* Packs what has changed of rgb (w by h, 3 bytes each) since `was`, which is then as the other end has it. It begins at the square *from, and if out (most bytes) is full it stops, with *from where
   the next begins: what's left is still to be sent then. near: how far a byte may be off and count as the same.
   Returns the bytes written, or 0 for nothing to send. */
AF_API int af_pack(const u8 *rgb, u8 *was, int w, int h, int quality, int near_, int *from, u8 *out, int most) {
    tables t;
    writer o = {out, 0, most, 0, 0, 0};
    if (w < 1 || h < 1 || w > BIGGEST || h > BIGGEST || most < 1024) return 0;
    int across = (w + 15) / 16, all = across * ((h + 15) / 16), dc[3] = {0, 0, 0}, run = 0, sent = 0;
    int first = *from >= 0 && *from < all ? *from : 0, i;
    tables_make(&t, quality);
    put(&o, (u32)w, 16);
    put(&o, (u32)h, 16);
    put(&o, (u32)quality, 8);
    put(&o, (u32)first, 24);
    for (i = 0; i < all; i++) {
        int k = (first + i) % all, x0 = k % across * 16, y0 = k / across * 16;
        int wide = w - x0 < 16 ? w - x0 : 16, high = h - y0 < 16 ? h - y0 : 16, same = 1;
        for (int y = 0; same && y < high; y++) {
            const u8 *a = rgb + ((y0 + y) * w + x0) * 3, *b = was + ((y0 + y) * w + x0) * 3;
            if (!memcmp(a, b, (size_t)wide * 3)) continue;
            for (int x = 0; x < wide * 3; x++) {
                int d = a[x] - b[x];
                if (d > near_ || d < -near_) { same = 0; break; }
            }
        }
        if (same) { run++; continue; }
        writer back = o;
        int dc_back[3] = {dc[0], dc[1], dc[2]};
        float Y[256], C[2][64];
        memset(C, 0, sizeof(C));
        for (int y = 0; y < 16; y++) {
            const u8 *a = rgb + ((y0 + (y < high ? y : high - 1)) * w + x0) * 3;
            for (int x = 0; x < 16; x++) {
                const u8 *p = a + (x < wide ? x : wide - 1) * 3;
                float R = p[0], G = p[1], B = p[2], l = 0.299f * R + 0.587f * G + 0.114f * B;
                Y[y * 16 + x] = l - 128.0f;
                C[0][(y >> 1) * 8 + (x >> 1)] += (B - l) * (0.564334f * 0.25f);
                C[1][(y >> 1) * 8 + (x >> 1)] += (R - l) * (0.713267f * 0.25f);
            }
        }
        put_run(&o, (u32)run);
        for (int b = 0; b < 4; b++) block_put(&o, &t, 0, Y + (b >> 1) * 128 + (b & 1) * 8, 16, &dc[0]);
        block_put(&o, &t, 1, C[0], 8, &dc[1]);
        block_put(&o, &t, 1, C[1], 8, &dc[2]);
        if (o.full || o.n > most - 16) {                        /* (this one's for the next) */
            o = back;
            memcpy(dc, dc_back, sizeof(dc));
            break;
        }
        for (int y = 0; y < high; y++) memcpy(was + ((y0 + y) * w + x0) * 3, rgb + ((y0 + y) * w + x0) * 3, (size_t)wide * 3);
        run = 0;
        sent++;
    }
    *from = i < all ? (first + i) % all : 0;
    if (!sent) return 0;
    put_run(&o, (u32)(all + 1));                                /* (past them all: that's the end) */
    put(&o, 0, 7);
    return o.full ? 0 : o.n;
}

/* How big the picture is that it's for: w | h << 16, or -1. */
AF_API int af_size(const u8 *in, int n) {
    if (n < 9) return -1;
    int w = in[0] << 8 | in[1], h = in[2] << 8 | in[3];
    return w < 1 || h < 1 || w > BIGGEST || h > BIGGEST ? -1 : w | h << 16;
}

/* Puts it into rgb, which has to be w by h: how many squares were new, or -1 if it's nonsense (some may be there). */
AF_API int af_unpack(const u8 *in, int n, u8 *rgb, int w, int h) {
    tables t;
    if (af_size(in, n) != (w | h << 16)) return -1;
    reader r = {in, n, 4, 0, 0, 0};
    int across = (w + 15) / 16, all = across * ((h + 15) / 16), dc[3] = {0, 0, 0}, sent = 0;
    int quality = (int)get(&r, 8), first = (int)get(&r, 24);
    if (first >= all) return -1;
    tables_make(&t, quality);
    for (u32 i = 0;; i++) {
        i += get_run(&r);
        if (r.bad) return -1;
        if (i >= (u32)all) return sent;
        float Y[256], C[2][64];
        for (int b = 0; b < 4; b++) block_get(&r, &t, 0, Y + (b >> 1) * 128 + (b & 1) * 8, 16, &dc[0]);
        block_get(&r, &t, 1, C[0], 8, &dc[1]);
        block_get(&r, &t, 1, C[1], 8, &dc[2]);
        if (r.bad) return -1;
        int k = (first + (int)i) % all, x0 = k % across * 16, y0 = k / across * 16;
        int wide = w - x0 < 16 ? w - x0 : 16, high = h - y0 < 16 ? h - y0 : 16;
        for (int y = 0; y < high; y++) {
            u8 *p = rgb + ((y0 + y) * w + x0) * 3;
            for (int x = 0; x < wide; x++, p += 3) {
                float l = Y[y * 16 + x] + 128.5f, cb = C[0][(y >> 1) * 8 + (x >> 1)], cr = C[1][(y >> 1) * 8 + (x >> 1)];
                float v[3] = {l + 1.402f * cr, l - 0.344136f * cb - 0.714136f * cr, l + 1.772f * cb};
                for (int j = 0; j < 3; j++) p[j] = v[j] < 0 ? 0 : v[j] > 255 ? 255 : (u8)v[j];
            }
        }
        sent++;
    }
}

/* A window's picture (w by h, 4 bytes each, blue first, `row` bytes to a row) made ow by oh, red first: each pixel is
   what there was in its place, on the whole. */
AF_API void af_fit(const u8 *in, int w, int h, int row, u8 *out, int ow, int oh) {
    static const int F = 256;
    if (w < 1 || h < 1 || ow < 1 || oh < 1 || w > 16384 || h > 16384 || ow > w || oh > h) return;
    for (int y = 0; y < oh; y++) {
        int ya = (int)((long long)y * h * F / oh), yb = (int)((long long)(y + 1) * h * F / oh);
        for (int x = 0; x < ow; x++, out += 3) {
            int xa = (int)((long long)x * w * F / ow), xb = (int)((long long)(x + 1) * w * F / ow);
            u64 s[3] = {0, 0, 0}, all = 0;
            for (int j = ya / F; j * F < yb && j < h; j++) {
                int top = j * F > ya ? j * F : ya, end = (j + 1) * F < yb ? (j + 1) * F : yb;
                const u8 *p = in + (size_t)j * row + (size_t)(xa / F) * 4;
                u32 line[3] = {0, 0, 0}, much = 0;
                for (int i = xa / F; i * F < xb && i < w; i++, p += 4) {
                    int a = i * F > xa ? i * F : xa, b = (i + 1) * F < xb ? (i + 1) * F : xb;
                    line[0] += p[2] * (u32)(b - a);
                    line[1] += p[1] * (u32)(b - a);
                    line[2] += p[0] * (u32)(b - a);
                    much += (u32)(b - a);
                }
                for (int c = 0; c < 3; c++) s[c] += (u64)line[c] * (u32)(end - top);
                all += (u64)much * (u32)(end - top);
            }
            for (int c = 0; c < 3; c++) out[c] = (u8)(all ? (s[c] + all / 2) / all : 0);
        }
    }
}

/* -------------------------------------------------------------------------------------------------- sound */

static const int STEP[89] = {7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45, 50, 55, 60, 66,
    73, 80, 88, 97, 107, 118, 130, 143, 157, 173, 190, 209, 230, 253, 279, 307, 337, 371, 408, 449, 494, 544, 598, 658,
    724, 796, 876, 963, 1060, 1166, 1282, 1411, 1552, 1707, 1878, 2066, 2272, 2499, 2749, 3024, 3327, 3660, 4026, 4428,
    4871, 5358, 5894, 6484, 7132, 7845, 8630, 9493, 10442, 11487, 12635, 13899, 15289, 16818, 18500, 20350, 22385, 24623,
    27086, 29794, 32767};
static const int ON[8] = {-1, -1, -1, -1, 2, 4, 6, 8};

static int next(int *value, int *step, int four) {
    int s = STEP[*step], d = s >> 3;
    if (four & 4) d += s;
    if (four & 2) d += s >> 1;
    if (four & 1) d += s >> 2;
    *value += four & 8 ? -d : d;
    *value = *value > 32767 ? 32767 : *value < -32768 ? -32768 : *value;
    *step += ON[four & 7];
    *step = *step < 0 ? 0 : *step > 88 ? 88 : *step;
    return *value;
}

/* n samples, -1 to 1, as 4 + (n + 1) / 2 bytes that stand by themselves. step: how loud it was at the end of the last. */
AF_API int af_pack_sound(const float *in, int n, int *step, u8 *out) {
    if (n < 1) return 0;
    int k = *step < 0 ? 0 : *step > 88 ? 88 : *step, value = 0, at = 4;
    for (int i = 0; i < n; i++) {
        float f = in[i] == in[i] ? in[i] : 0.0f;
        int v = (int)((f > 1.0f ? 1.0f : f < -1.0f ? -1.0f : f) * 32767.0f), four = 0;
        if (!i) {
            value = v;
            out[0] = (u8)(v & 255);
            out[1] = (u8)(v >> 8 & 255);
            out[2] = (u8)k;
            out[3] = (u8)(n & 1);
        }
        int d = v - value, s = STEP[k];
        if (d < 0) { four = 8; d = -d; }
        if (d >= s) { four |= 4; d -= s; }
        if (d >= s >> 1) { four |= 2; d -= s >> 1; }
        if (d >= s >> 2) four |= 1;
        next(&value, &k, four);
        if (i & 1) out[at++] |= (u8)(four << 4);
        else out[at] = (u8)four;
    }
    *step = k;
    return 4 + (n + 1) / 2;
}

/* Back again: how many samples there are (out has room for `most`), or -1. */
AF_API int af_unpack_sound(const u8 *in, int n, float *out, int most) {
    if (n < 5 || in[2] > 88 || in[3] > 1) return -1;
    int all = (n - 4) * 2 - in[3], value = (short)(in[0] | in[1] << 8), k = in[2];
    if (all > most) return -1;
    for (int i = 0; i < all; i++) out[i] = next(&value, &k, in[4 + i / 2] >> (i & 1 ? 4 : 0) & 15) / 32768.0f;
    return all;
}
