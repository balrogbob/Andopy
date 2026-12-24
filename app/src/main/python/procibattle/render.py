"""Software renderer: turns models into RGBA sprites and sprite sheets.

Useful for a 2D game (pygame, arcade...) that wants pre-rendered units seen
from N directions, and for previewing models without a 3D engine. Needs numpy.
Orthographic camera, flat shading, a light fixed relative to the camera (so all
directions are lit alike), supersampled edges and an optional dark outline.
"""

import math

import numpy as np

from . import atlas as atlas_mod
from .mesh import cross, normalize, sub


def _view_matrix(azimuth, elevation):
    """Rotate the world so the camera looks down -Z: azimuth (degrees) turns the
    model, elevation tilts the camera down. azimuth 0 shows the model's front."""
    a, e = math.radians(azimuth), math.radians(elevation)
    ca, sa, ce, se = math.cos(a), math.sin(a), math.cos(e), math.sin(e)
    ry = np.array([[ca, 0, -sa], [0, 1, 0], [sa, 0, ca]])
    rx = np.array([[1, 0, 0], [0, ce, -se], [0, se, ce]])
    return rx @ ry


def model_arrays(model):
    """World-space triangles as numpy arrays: positions (N,3,3), uvs (N,3,2) in
    atlas space, and a per-triangle kind: 0 lit, 1 unlit (light-emitting
    materials), 2 cutout (see-through materials, alpha-tested)."""
    lay = atlas_mod.layout(model)
    tris = model.world_mesh().tris
    pos = np.array([t[:3] for t in tris], dtype=float)
    uv = np.array([[lay.to_atlas(t[6], *t[3 + k]) for k in range(3)] for t in tris], dtype=float)
    kind = np.array([1 if t[6] in lay.unlit else 2 if t[6] in lay.cutout else 0 for t in tris], dtype=np.int8)
    return pos, uv, kind


def bounding_sphere(positions):
    pts = positions.reshape(-1, 3)
    centre = (pts.min(0) + pts.max(0)) / 2
    return centre, float(np.sqrt(((pts - centre) ** 2).sum(1)).max())


def _tri_coverage(sx, sy, i, S):
    """Pixels of triangle i: (x0, y0, x1, y1, w0, w1, w2, inside) or None."""
    x0, x1 = int(max(math.floor(sx[i].min()), 0)), int(min(math.ceil(sx[i].max()), S - 1))
    y0, y1 = int(max(math.floor(sy[i].min()), 0)), int(min(math.ceil(sy[i].max()), S - 1))
    if x1 < x0 or y1 < y0:
        return None
    px, py = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
    ax, ay, bx, by, cx, cy = sx[i, 0], sy[i, 0], sx[i, 1], sy[i, 1], sx[i, 2], sy[i, 2]
    area = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
    if abs(area) < 1e-12:
        return None
    w0 = ((bx - px) * (cy - py) - (by - py) * (cx - px)) / area
    w1 = ((cx - px) * (ay - py) - (cy - py) * (ax - px)) / area
    w2 = 1.0 - w0 - w1
    inside = (w0 >= -1e-6) & (w1 >= -1e-6) & (w2 >= -1e-6)
    if not inside.any():
        return None
    return x0, y0, x1, y1, w0, w1, w2, inside


def _downsample(colour, alpha, size, k):
    col = (colour * alpha[:, :, None]).reshape(size, k, size, k, 3).mean((1, 3))
    a = alpha.reshape(size, k, size, k).mean((1, 3))
    return col / np.maximum(a, 1e-6)[:, :, None], a


SHADOW_LIGHT = (-0.6, 1.2, -0.5)  # view space: shadows fall down-right on screen


def render(model, atlas_image, size=128, azimuth=45.0, elevation=35.0, supersample=3, outline=True,
           centre=None, radius=None, light=(-0.45, 0.75, 0.5), ambient=0.48, background=None,
           shadow=None, shadow_alpha=0.45, ground_y=None, shadow_light=SHADOW_LIGHT):
    """Render a model to an RGBA uint8 array of size x size.

    `centre`/`radius` fix the framing (pass the same values for every frame of a
    sprite sheet so the unit does not jump); by default the model's bounding
    sphere fills the image. `background` (r, g, b) fills transparent pixels.

    shadow: None, "under" (a soft drop shadow cast onto the ground plane
    y=ground_y, drawn beneath the unit) or "layer" (return ONLY the shadow, as
    black with alpha, for units such as planes whose shadow the game draws
    separately on the ground). ground_y defaults to 0, or to the model's lowest
    point for "layer".
    """
    pos, uv, glow = model_arrays(model) if not isinstance(model, tuple) else model
    if centre is None or radius is None:
        c, r = bounding_sphere(pos)
        centre = c if centre is None else np.asarray(centre)
        radius = (r * (1.2 if shadow else 1.0)) if radius is None else radius
    tex = np.asarray(atlas_image)[:, :, :3].astype(float)
    th, tw = tex.shape[:2]
    # alpha-tested (cutout) texels: holes in chain-link and netting
    holes = np.asarray(atlas_image)[:, :, 3] < 128 if np.asarray(atlas_image).shape[2] == 4 else None

    S = size * supersample
    scale = (S / 2 - 2 * supersample) / max(radius, 1e-6)
    view = _view_matrix(azimuth, elevation)
    flat = pos.reshape(-1, 3)
    v = ((flat - centre) @ view.T).reshape(-1, 3, 3)

    shadow_mask = None
    if shadow:
        gy = (flat[:, 1].min() if shadow == "layer" else 0.0) if ground_y is None else ground_y
        ng = view @ np.array([0.0, 1.0, 0.0])
        p0 = view @ (np.array([0.0, gy, 0.0]) - centre)
        Ls = np.asarray(shadow_light, dtype=float)
        Ls /= np.linalg.norm(Ls)
        vf = v.reshape(-1, 3)
        t = ((vf - p0) @ ng) / (Ls @ ng)
        vs = (vf - np.maximum(t, 0)[:, None] * Ls).reshape(-1, 3, 3)
        ssx = S / 2 + vs[:, :, 0] * scale
        ssy = S / 2 - vs[:, :, 1] * scale
        shadow_mask = np.zeros((S, S), dtype=bool)
        for i in range(len(vs)):
            if glow[i] == 2:  # see-through faces cast no solid shadow
                continue
            cov = _tri_coverage(ssx, ssy, i, S)
            if cov is not None:
                x0, y0, x1, y1, _, _, _, inside = cov
                shadow_mask[y0:y1 + 1, x0:x1 + 1] |= inside
        if shadow == "layer":
            sa = shadow_mask.astype(float).reshape(size, supersample, size, supersample).mean((1, 3))
            out = np.zeros((size, size, 4))
            out[:, :, 3] = sa * shadow_alpha * 255
            return out.astype(np.uint8)

    sx = S / 2 + v[:, :, 0] * scale
    sy = S / 2 - v[:, :, 1] * scale
    depth = v[:, :, 2]

    # flat shading from the view-space normal; cull back faces
    e1, e2 = v[:, 1] - v[:, 0], v[:, 2] - v[:, 0]
    n = np.cross(e1, e2)
    nlen = np.linalg.norm(n, axis=1)
    keep = (n[:, 2] > 1e-9) & (nlen > 1e-12)
    n = n / np.maximum(nlen, 1e-12)[:, None]
    L = np.array(light, dtype=float)
    L /= np.linalg.norm(L)
    lum = ambient + (1.0 - ambient) * 1.15 * np.clip(n @ L, 0, 1)
    lum = np.where(glow == 1, 1.0, lum)

    colour = np.zeros((S, S, 3))
    alpha = np.zeros((S, S))
    zbuf = np.full((S, S), -np.inf)
    cutmask = np.zeros((S, S), dtype=bool)  # pixels a cutout face covers, holes and all
    for i in np.nonzero(keep)[0]:
        cov = _tri_coverage(sx, sy, i, S)
        if cov is None:
            continue
        x0, y0, x1, y1, w0, w1, w2, inside = cov
        z = w0 * depth[i, 0] + w1 * depth[i, 1] + w2 * depth[i, 2]
        zb = zbuf[y0:y1 + 1, x0:x1 + 1]
        draw = inside & (z > zb)
        if not draw.any():
            continue
        u = w0 * uv[i, 0, 0] + w1 * uv[i, 1, 0] + w2 * uv[i, 2, 0]
        vv = w0 * uv[i, 0, 1] + w1 * uv[i, 1, 1] + w2 * uv[i, 2, 1]
        tx = np.clip((u * tw).astype(int), 0, tw - 1)
        ty = np.clip((vv * th).astype(int), 0, th - 1)
        if holes is not None:
            if glow[i] == 2:
                cutmask[y0:y1 + 1, x0:x1 + 1] |= inside
            draw = draw & ~holes[ty, tx]
            if not draw.any():
                continue
        texel = tex[ty, tx] * lum[i]
        zb[draw] = z[draw]
        colour[y0:y1 + 1, x0:x1 + 1][draw] = texel[draw]
        alpha[y0:y1 + 1, x0:x1 + 1][draw] = 1.0

    if outline:
        solid = alpha > 0
        grown = solid.copy()
        r = supersample
        for dy in range(-r, r + 1):
            for dx in range(-r, r + 1):
                if dx * dx + dy * dy <= r * r:
                    grown |= np.roll(np.roll(solid, dy, 0), dx, 1)
        ring = grown & ~solid & ~cutmask  # trace the silhouette, not the holes in a fence
        colour[ring] = (22, 22, 24)
        alpha[ring] = 1.0

    col, a = _downsample(colour, alpha, size, supersample)
    if shadow_mask is not None:  # composite the unit over its shadow
        sa = shadow_mask.astype(float).reshape(size, supersample, size, supersample).mean((1, 3)) * shadow_alpha
        out_a = a + sa * (1 - a)
        col = col * (a / np.maximum(out_a, 1e-6))[:, :, None]  # shadow colour is black
        a = out_a
    if background is not None:
        bg = np.asarray(background, dtype=float).reshape(1, 1, 3)
        col = col * a[:, :, None] + bg * (1 - a[:, :, None])
        a = np.ones_like(a)
    out = np.concatenate([col, a[:, :, None] * 255], axis=2)
    return np.clip(out, 0, 255).astype(np.uint8)


def sprite_sheet(models, atlas_image, directions=8, size=96, elevation=35.0, outline=True, start_azimuth=0.0,
                 margin=1.05, shadow=None):
    """Rows = the given models (e.g. animation frames), columns = directions.

    Column d shows the unit turned `start_azimuth + d * 360 / directions`
    degrees: 0 faces the viewer (down the screen), 90 faces screen-left, 180
    faces away (up the screen) and 270 faces screen-right. Every cell shares
    one framing, so frames line up when played back. shadow: see render().
    """
    arrays = [model_arrays(m) for m in models]
    allpos = np.concatenate([a[0] for a in arrays])
    centre, radius = bounding_sphere(allpos)
    if shadow:
        margin *= 1.2
    rows = []
    for arr in arrays:
        gy = allpos[:, :, 1].min() if shadow == "layer" else None
        cells = [render(arr, atlas_image, size, start_azimuth + d * 360.0 / directions, elevation,
                        outline=outline, centre=centre, radius=radius * margin, shadow=shadow, ground_y=gy)
                 for d in range(directions)]
        rows.append(np.concatenate(cells, axis=1))
    return np.concatenate(rows, axis=0)


def contact_sheet(images, columns, background=(46, 50, 56), labels=None):
    """Lay RGBA images (all the same size) out in a grid on a solid background,
    with labels (one string per image, or None) along the bottom of each cell."""
    h, w = images[0].shape[:2]
    rows = (len(images) + columns - 1) // columns
    out = np.zeros((rows * h, columns * w, 3))
    out[:] = background
    for i, img in enumerate(images):
        r, c = divmod(i, columns)
        a = img[:, :, 3:4] / 255.0
        cell = out[r * h:(r + 1) * h, c * w:(c + 1) * w]
        out[r * h:(r + 1) * h, c * w:(c + 1) * w] = img[:, :, :3] * a + cell * (1 - a)
        if labels and i < len(labels) and labels[i]:
            from .ui import text
            t = text(labels[i], 1)[:, :w]  # 5x7 pixel font, cut to the cell
            th, tw = t.shape[:2]
            y, x = (r + 1) * h - th - 2, c * w + (w - tw) // 2
            ta = t[:, :, 3:4] / 255.0
            out[y:y + th, x:x + tw] = t[:, :, :3] * ta + out[y:y + th, x:x + tw] * (1 - ta)
    return out.astype(np.uint8)


def _cut_near(v, uv, glow, plane):
    """Triangles cut at z = plane, keeping what lies beyond it (smaller z): (positions, uvs, glow)."""
    beyond = v[:, :, 2] < plane
    whole, part = beyond.all(1), beyond.any(1) & ~beyond.all(1)
    P, U, G = [v[whole]], [uv[whole]], [glow[whole]]
    for i in np.nonzero(part)[0]:
        pts = []
        for k in range(3):
            a, b = (v[i, k], uv[i, k]), (v[i, (k + 1) % 3], uv[i, (k + 1) % 3])
            if beyond[i, k]:
                pts.append(a)
            if beyond[i, k] != beyond[i, (k + 1) % 3]:
                t = (plane - a[0][2]) / (b[0][2] - a[0][2])
                pts.append((a[0] + (b[0] - a[0]) * t - np.array([0.0, 0.0, 1e-9]), a[1] + (b[1] - a[1]) * t))
        for k in range(1, len(pts) - 1):
            P.append(np.array([[pts[0][0], pts[k][0], pts[k + 1][0]]]))
            U.append(np.array([[pts[0][1], pts[k][1], pts[k + 1][1]]]))
            G.append(glow[i:i + 1])
    return np.concatenate(P), np.concatenate(U), np.concatenate(G)


def first_person(model, atlas_image, width=480, height=270, fov=65.0, supersample=2, light=(-0.35, 0.8, 0.5),
                 ambient=0.5, background=(46, 50, 56), clip=0.0):
    """What a camera at the origin looking down -Z (+Y up) sees of a model in view
    space, such as a first-person weapon: an RGB uint8 image. fov is vertical, in degrees.
    clip: a near plane (metres) that triangles are cut at, with textures in true perspective,
    for a model that is all round the camera (a cockpit); 0 leaves out what crosses it."""
    pos, uv, glow = model_arrays(model) if not isinstance(model, tuple) else model
    if clip:
        pos, uv, glow = _cut_near(np.asarray(pos, float).reshape(-1, 3, 3), np.asarray(uv, float).reshape(-1, 3, 2),
                                  np.asarray(glow).reshape(-1), -clip)
        uv = uv.reshape(-1, 3, 2)
    tex = np.asarray(atlas_image)[:, :, :3].astype(float)
    th, tw = tex.shape[:2]
    W, H = width * supersample, height * supersample
    S = max(W, H)  # rasterise on a square canvas, keep the middle rows
    f = (H / 2) / math.tan(math.radians(fov) / 2)
    v = pos.reshape(-1, 3, 3)
    front = (v[:, :, 2] < -0.01).all(axis=1)  # whole triangles in front of the near plane
    z = np.minimum(v[:, :, 2], -0.01)
    sx = S / 2 + f * v[:, :, 0] / -z
    sy = S / 2 - f * v[:, :, 1] / -z
    e1, e2 = v[:, 1] - v[:, 0], v[:, 2] - v[:, 0]
    n = np.cross(e1, e2)
    nlen = np.linalg.norm(n, axis=1)
    n = n / np.maximum(nlen, 1e-12)[:, None]
    facing = (n * v[:, 0]).sum(1) < 0  # front faces point back at the camera
    L = np.array(light, dtype=float)
    L /= np.linalg.norm(L)
    lum = np.where(glow == 1, 1.0, ambient + (1.0 - ambient) * 1.15 * np.clip(n @ L, 0, 1))
    colour = np.zeros((S, S, 3)) + np.asarray(background, dtype=float)
    zbuf = np.full((S, S), -np.inf)
    for i in np.nonzero(front & facing & (nlen > 1e-12))[0]:
        cov = _tri_coverage(sx, sy, i, S)
        if cov is None:
            continue
        x0, y0, x1, y1, w0, w1, w2, inside = cov
        if clip:
            w0, w1, w2 = w0 / z[i, 0], w1 / z[i, 1], w2 / z[i, 2]
            depth = 1.0 / np.where(np.abs(w0 + w1 + w2) < 1e-12, -1e-12, w0 + w1 + w2)
            w0, w1, w2 = w0 * depth, w1 * depth, w2 * depth
        else:
            depth = w0 * z[i, 0] + w1 * z[i, 1] + w2 * z[i, 2]
        zb = zbuf[y0:y1 + 1, x0:x1 + 1]
        draw = inside & (depth > zb)
        if not draw.any():
            continue
        u = w0 * uv[i, 0, 0] + w1 * uv[i, 1, 0] + w2 * uv[i, 2, 0]
        vv = w0 * uv[i, 0, 1] + w1 * uv[i, 1, 1] + w2 * uv[i, 2, 1]
        tx = np.clip((u * tw).astype(int), 0, tw - 1)
        ty = np.clip((vv * th).astype(int), 0, th - 1)
        zb[draw] = depth[draw]
        colour[y0:y1 + 1, x0:x1 + 1][draw] = (tex[ty, tx] * lum[i])[draw]
    top = (S - H) // 2
    left = (S - W) // 2
    img = colour[top:top + H, left:left + W]
    img = img.reshape(height, supersample, width, supersample, 3).mean((1, 3))
    return np.clip(img, 0, 255).astype(np.uint8)
