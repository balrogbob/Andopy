/* andopy_noise: procibattle.space's 3D gradient noise in native code (andopy_noise.py).

   This is Noise3.noise, sum for sum, in doubles: planets, skies and the ground made with it come out the same,
   several times as quickly, and other threads can run Python meanwhile. Built into libandopy_voxel. */

#ifdef _WIN32
#define AN_API __declspec(dllexport)
#else
#define AN_API __attribute__((visibility("default")))
#endif
#ifdef __clang__
#pragma STDC FP_CONTRACT OFF
#elif defined(__GNUC__)
#pragma GCC optimize("fp-contract=off")
#endif

#include <math.h>

static double fade(double t) { return t * t * t * (t * (t * 6 - 15) + 10); }

/* n points (x, y, z each) to n values. perm: the numbers 0 to 255 shuffled, twice over; grad: 256 unit vectors. */
AN_API void an_noise3(const long long *perm, const double *grad, const double *p, long long n, double *out) {
    for (long long i = 0; i < n; i++, p += 3) {
        double fx = floor(p[0]), fy = floor(p[1]), fz = floor(p[2]);
        double x = p[0] - fx, y = p[1] - fy, z = p[2] - fz;
        int xi = (int)((long long)fx & 255), yi = (int)((long long)fy & 255), zi = (int)((long long)fz & 255);
        double u = fade(x), v = fade(y), w = fade(z), sum = 0.0;
        for (int dx = 0; dx < 2; dx++) {
            double wx = dx ? u : 1 - u;
            int px = (int)perm[xi + dx];
            for (int dy = 0; dy < 2; dy++) {
                double wxy = wx * (dy ? v : 1 - v);
                int py = (int)perm[px + yi + dy];
                for (int dz = 0; dz < 2; dz++) {
                    const double *g = grad + 3 * perm[py + zi + dz];
                    double a = g[0] * (x - dx), b = g[1] * (y - dy), c = g[2] * (z - dz);
                    double d = a + b;
                    d = d + c;
                    double t = wxy * (dz ? w : 1 - w);
                    t = t * d;
                    sum += t;
                }
            }
        }
        out[i] = sum * 1.15;
    }
}
