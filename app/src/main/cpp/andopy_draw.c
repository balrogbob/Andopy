/* Andopy's draw batching: loops of GL calls done in native code, so Python makes one call where it made
 * hundreds (each through ctypes). It links no GL: Python hands over the addresses of the GL functions it
 * already has (adr_init), the same on Android (libGLESv3) and on a PC (GLFW's loader).
 *
 *   adr_draw_list   for each mesh: a vec3[3] "transform" uniform (stb_voxel_render's chunks), bind its
 *                   vertex array, draw its triangles
 *   adr_draw_parts  a model of parts (VoxelModel): for each part, its matrix from base @ pose @ local, the
 *                   model_view uniform (pv @ that), the camera, sun and fog in the part's own space
 *                   (stb_voxel_render's shaders light and fog there), its transform, then draw
 *
 * Matrices are 4 x 4 floats, row major (numpy's layout), sent with transpose on.
 *
 * Built into libandopy_voxel (with andopy_voxel.c); Python's side is andopy_gui.gl.batch. Public domain
 * (or MIT-0), like the rest of Andopy's native helpers. */

#include <math.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#if defined(_WIN32)
#define ADR_API __declspec(dllexport)
#define ADR_GL __stdcall
#else
#define ADR_API __attribute__((visibility("default")))
#define ADR_GL
#endif

#define ADR_TRIANGLES 0x0004
#define ADR_UNSIGNED_INT 0x1405

typedef void(ADR_GL *uniform_fv)(int location, int count, const float *value);
typedef void(ADR_GL *uniform_matrix_fv)(int location, int count, unsigned char transpose, const float *value);
typedef void(ADR_GL *bind_vertex_array)(unsigned int array);
typedef void(ADR_GL *draw_elements)(unsigned int mode, int count, unsigned int type, const void *indices);

enum { P_UNIFORM3FV, P_UNIFORM4FV, P_UNIFORM_MATRIX4FV, P_BIND_VERTEX_ARRAY, P_DRAW_ELEMENTS, P_COUNT };

static struct {
    uniform_fv uniform3fv, uniform4fv;
    uniform_matrix_fv uniform_matrix4fv;
    bind_vertex_array bind_vertex_array;
    draw_elements draw_elements;
    int ready;
} gl;

/* The GL functions, in this order: glUniform3fv, glUniform4fv, glUniformMatrix4fv, glBindVertexArray,
 * glDrawElements. Returns 1 if they are all there. */
ADR_API int adr_init(void *const *procs, int n) {
    if (n < P_COUNT) return 0;
    for (int i = 0; i < P_COUNT; ++i)
        if (!procs[i]) return 0;
    gl.uniform3fv = (uniform_fv)procs[P_UNIFORM3FV];
    gl.uniform4fv = (uniform_fv)procs[P_UNIFORM4FV];
    gl.uniform_matrix4fv = (uniform_matrix_fv)procs[P_UNIFORM_MATRIX4FV];
    gl.bind_vertex_array = (bind_vertex_array)procs[P_BIND_VERTEX_ARRAY];
    gl.draw_elements = (draw_elements)procs[P_DRAW_ELEMENTS];
    gl.ready = 1;
    return 1;
}

ADR_API int adr_ready(void) { return gl.ready; }

/* Draws n meshes: vertex array vaos[i] with indices[i] indices (unsigned ints, from the bound element
 * buffer). If transform_loc >= 0, sets that vec3[3] uniform to transforms + 9 i first. Leaves the last
 * vertex array bound. Returns the meshes drawn. */
ADR_API int adr_draw_list(int n, const unsigned int *vaos, const int *indices, const float *transforms,
                          int transform_loc) {
    if (!gl.ready) return 0;
    int drawn = 0;
    for (int i = 0; i < n; ++i) {
        if (!vaos[i] || indices[i] <= 0) continue;
        if (transform_loc >= 0 && transforms) gl.uniform3fv(transform_loc, 3, transforms + 9 * i);
        gl.bind_vertex_array(vaos[i]);
        gl.draw_elements(ADR_TRIANGLES, indices[i], ADR_UNSIGNED_INT, NULL);
        ++drawn;
    }
    return drawn;
}

/* out = a @ b (4 x 4, row major), in double for the inverse that follows. */
static void mul4(const double *a, const double *b, double *out) {
    for (int r = 0; r < 4; ++r)
        for (int c = 0; c < 4; ++c) {
            double s = 0;
            for (int k = 0; k < 4; ++k) s += a[r * 4 + k] * b[k * 4 + c];
            out[r * 4 + c] = s;
        }
}

/* The inverse of a 4 x 4 matrix (row major); returns 0 if it has none. */
static int inverse4(const double *m, double *inv) {
    double a[16];
    a[0] = m[5] * m[10] * m[15] - m[5] * m[11] * m[14] - m[9] * m[6] * m[15] + m[9] * m[7] * m[14] +
           m[13] * m[6] * m[11] - m[13] * m[7] * m[10];
    a[4] = -m[4] * m[10] * m[15] + m[4] * m[11] * m[14] + m[8] * m[6] * m[15] - m[8] * m[7] * m[14] -
           m[12] * m[6] * m[11] + m[12] * m[7] * m[10];
    a[8] = m[4] * m[9] * m[15] - m[4] * m[11] * m[13] - m[8] * m[5] * m[15] + m[8] * m[7] * m[13] +
           m[12] * m[5] * m[11] - m[12] * m[7] * m[9];
    a[12] = -m[4] * m[9] * m[14] + m[4] * m[10] * m[13] + m[8] * m[5] * m[14] - m[8] * m[6] * m[13] -
            m[12] * m[5] * m[10] + m[12] * m[6] * m[9];
    a[1] = -m[1] * m[10] * m[15] + m[1] * m[11] * m[14] + m[9] * m[2] * m[15] - m[9] * m[3] * m[14] -
           m[13] * m[2] * m[11] + m[13] * m[3] * m[10];
    a[5] = m[0] * m[10] * m[15] - m[0] * m[11] * m[14] - m[8] * m[2] * m[15] + m[8] * m[3] * m[14] +
           m[12] * m[2] * m[11] - m[12] * m[3] * m[10];
    a[9] = -m[0] * m[9] * m[15] + m[0] * m[11] * m[13] + m[8] * m[1] * m[15] - m[8] * m[3] * m[13] -
           m[12] * m[1] * m[11] + m[12] * m[3] * m[9];
    a[13] = m[0] * m[9] * m[14] - m[0] * m[10] * m[13] - m[8] * m[1] * m[14] + m[8] * m[2] * m[13] +
            m[12] * m[1] * m[10] - m[12] * m[2] * m[9];
    a[2] = m[1] * m[6] * m[15] - m[1] * m[7] * m[14] - m[5] * m[2] * m[15] + m[5] * m[3] * m[14] +
           m[13] * m[2] * m[7] - m[13] * m[3] * m[6];
    a[6] = -m[0] * m[6] * m[15] + m[0] * m[7] * m[14] + m[4] * m[2] * m[15] - m[4] * m[3] * m[14] -
           m[12] * m[2] * m[7] + m[12] * m[3] * m[6];
    a[10] = m[0] * m[5] * m[15] - m[0] * m[7] * m[13] - m[4] * m[1] * m[15] + m[4] * m[3] * m[13] +
            m[12] * m[1] * m[7] - m[12] * m[3] * m[5];
    a[14] = -m[0] * m[5] * m[14] + m[0] * m[6] * m[13] + m[4] * m[1] * m[14] - m[4] * m[2] * m[13] -
            m[12] * m[1] * m[6] + m[12] * m[2] * m[5];
    a[3] = -m[1] * m[6] * m[11] + m[1] * m[7] * m[10] + m[5] * m[2] * m[11] - m[5] * m[3] * m[10] -
           m[9] * m[2] * m[7] + m[9] * m[3] * m[6];
    a[7] = m[0] * m[6] * m[11] - m[0] * m[7] * m[10] - m[4] * m[2] * m[11] + m[4] * m[3] * m[10] +
           m[8] * m[2] * m[7] - m[8] * m[3] * m[6];
    a[11] = -m[0] * m[5] * m[11] + m[0] * m[7] * m[9] + m[4] * m[1] * m[11] - m[4] * m[3] * m[9] -
            m[8] * m[1] * m[7] + m[8] * m[3] * m[5];
    a[15] = m[0] * m[5] * m[10] - m[0] * m[6] * m[9] - m[4] * m[1] * m[10] + m[4] * m[2] * m[9] +
            m[8] * m[1] * m[6] - m[8] * m[2] * m[5];
    double det = m[0] * a[0] + m[1] * a[4] + m[2] * a[8] + m[3] * a[12];
    if (fabs(det) < 1e-30) return 0;
    for (int i = 0; i < 16; ++i) inv[i] = a[i] / det;
    return 1;
}

/* Draws a model's parts. For part i: placed = base @ poses[i] @ locals[i] (each 4 x 4); model_view =
 * pv @ placed; in the part's own space, the camera (eye: x, y, z in the world), the sun (ambient[0] holds
 * it z up) and the fog distance (ambient[3].w, scaled by the part's size), as camera_pos and ambient
 * (4 vec4). locs: model_view, camera_pos, ambient, transform (-1 to skip one). transforms: 9 floats a
 * part. Parts whose vaos[i] is 0 are skipped. Returns the parts drawn. */
ADR_API int adr_draw_parts(int n, const unsigned int *vaos, const int *indices, const float *base,
                           const float *poses, const float *locals, const float *pv, const float *eye,
                           const float *ambient, const float *transforms, const int *locs) {
    if (!gl.ready) return 0;
    double b[16], p[16], l[16], bp[16], placed[16], inv[16], vp[16], mv[16];
    for (int k = 0; k < 16; ++k) {
        b[k] = base[k];
        vp[k] = pv[k];
    }
    int drawn = 0;
    for (int i = 0; i < n; ++i) {
        if (!vaos[i] || indices[i] <= 0) continue;
        for (int k = 0; k < 16; ++k) {
            p[k] = poses[16 * i + k];
            l[k] = locals[16 * i + k];
        }
        mul4(b, p, bp);
        mul4(bp, l, placed);
        mul4(vp, placed, mv);
        float f[16];
        if (locs[0] >= 0) {
            for (int k = 0; k < 16; ++k) f[k] = (float)mv[k];
            gl.uniform_matrix4fv(locs[0], 1, 1, f);
        }
        if (inverse4(placed, inv)) {
            float cam[4], amb[16];
            for (int r = 0; r < 3; ++r)
                cam[r] = (float)(inv[r * 4] * eye[0] + inv[r * 4 + 1] * eye[1] + inv[r * 4 + 2] * eye[2] +
                                 inv[r * 4 + 3]);
            cam[3] = 0.0f;
            memcpy(amb, ambient, sizeof(amb));
            /* the sun, z up in ambient: as (x, y, z) world, then into the part's space, normalized */
            double sw[3] = {ambient[0], ambient[2], ambient[1]}, s[3];
            for (int r = 0; r < 3; ++r) s[r] = inv[r * 4] * sw[0] + inv[r * 4 + 1] * sw[1] + inv[r * 4 + 2] * sw[2];
            double len = sqrt(s[0] * s[0] + s[1] * s[1] + s[2] * s[2]);
            if (len < 1e-9) len = 1e-9;
            for (int r = 0; r < 3; ++r) amb[r] = (float)(s[r] / len);
            double det = placed[0] * (placed[5] * placed[10] - placed[6] * placed[9]) -
                         placed[1] * (placed[4] * placed[10] - placed[6] * placed[8]) +
                         placed[2] * (placed[4] * placed[9] - placed[5] * placed[8]);
            double k = cbrt(fabs(det));
            amb[15] = (float)(ambient[15] * k * k);
            if (locs[1] >= 0) gl.uniform4fv(locs[1], 1, cam);
            if (locs[2] >= 0) gl.uniform4fv(locs[2], 4, amb);
        }
        if (locs[3] >= 0 && transforms) gl.uniform3fv(locs[3], 3, transforms + 9 * i);
        gl.bind_vertex_array(vaos[i]);
        gl.draw_elements(ADR_TRIANGLES, indices[i], ADR_UNSIGNED_INT, NULL);
        ++drawn;
    }
    return drawn;
}
