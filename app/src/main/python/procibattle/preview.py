"""Perspective previews of big scenes: coloured triangles, a sky behind them and
haze over them, rasterised in numpy. For docs and checks (landing.Landing.view),
not for games: a GPU draws the same arrays far faster.
"""

import json
import math

import numpy as np


def _look(eye, target, up):
    f = np.asarray(target, float) - np.asarray(eye, float)
    f /= np.linalg.norm(f)
    r = np.cross(f, up)
    if np.linalg.norm(r) < 1e-9:
        r = np.cross(f, np.array([1.0, 0.0, 0.0]))
    r /= np.linalg.norm(r)
    u = np.cross(r, f)
    return r, u, f


def rasterise(tris, cols, flags, eye, target, up, width, height, fov, background, light, ambient=0.35,
              haze=None, near=0.5):
    """Draw triangles (N, 3, 3 world float64) with colours (N, 3) float 0..255;
    flags: 1 unlit. Returns an RGB float image over `background` (H, W, 3)."""
    r, u, f = _look(eye, target, up)
    rel = tris - np.asarray(eye, float)
    vx, vy, vz = rel @ r, rel @ u, rel @ f
    img = np.array(background, float, copy=True)
    if not len(tris):
        return img
    focal = (height / 2) / math.tan(math.radians(fov) / 2)
    front = (vz > near).all(1)
    z = np.maximum(vz, near)
    sx = width / 2 + focal * vx / z
    sy = height / 2 - focal * vy / z
    e1, e2 = tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]
    n = np.cross(e1, e2)
    nl = np.linalg.norm(n, axis=1)
    n = n / np.maximum(nl, 1e-12)[:, None]
    facing = np.einsum("ij,ij->i", n, rel[:, 0]) < 0
    inview = (sx.max(1) >= 0) & (sx.min(1) < width) & (sy.max(1) >= 0) & (sy.min(1) < height)
    L = np.asarray(light, float) / np.linalg.norm(light)
    lum = np.where(flags == 1, 1.0, ambient + (1 - ambient) * np.clip(n @ L, 0, 1) * 1.1)
    col = cols * lum[:, None]
    dist = np.linalg.norm(rel.mean(1), axis=1)
    if haze is not None:
        hc, scale, strength = haze
        a = (1 - np.exp(-dist / scale)) * strength
        col = col + (np.asarray(hc, float) - col) * a[:, None]
    zbuf = np.full((height, width), np.inf)
    order = np.nonzero(front & facing & inview & (nl > 1e-12))[0]
    order = order[np.argsort(dist[order])]  # near first: fewer overdraws
    for i in order:
        x0, x1 = int(max(math.floor(sx[i].min()), 0)), int(min(math.ceil(sx[i].max()), width - 1))
        y0, y1 = int(max(math.floor(sy[i].min()), 0)), int(min(math.ceil(sy[i].max()), height - 1))
        if x1 < x0 or y1 < y0:
            continue
        if x1 == x0 and y1 == y0:  # one pixel: no need for weights
            d = dist[i]
            if d < zbuf[y0, x0]:
                zbuf[y0, x0] = d
                img[y0, x0] = col[i]
            continue
        px, py = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        ax, ay, bx, by, cx, cy = sx[i, 0], sy[i, 0], sx[i, 1], sy[i, 1], sx[i, 2], sy[i, 2]
        area = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
        if abs(area) < 1e-12:
            continue
        w0 = ((bx - px) * (cy - py) - (by - py) * (cx - px)) / area
        w1 = ((cx - px) * (ay - py) - (cy - py) * (ax - px)) / area
        w2 = 1.0 - w0 - w1
        inside = (w0 >= -1e-3) & (w1 >= -1e-3) & (w2 >= -1e-3)
        if not inside.any():
            continue
        depth = w0 * z[i, 0] + w1 * z[i, 1] + w2 * z[i, 2]
        zb = zbuf[y0:y1 + 1, x0:x1 + 1]
        draw = inside & (depth < zb)
        if draw.any():
            zb[draw] = depth[draw]
            img[y0:y1 + 1, x0:x1 + 1][draw] = col[i]
    return img


def model_triangles(model, matrix=None):
    """(tris (N, 3, 3), colours (N, 3), flags (N,)) of a Model: each triangle in its
    material's average colour, flag 1 for light-emitting materials."""
    from . import atlas
    lay = atlas.layout(model)
    tris = model.world_mesh().tris
    if not tris:
        return np.zeros((0, 3, 3)), np.zeros((0, 3)), np.zeros(0, np.int8)
    pos = np.array([t[:3] for t in tris], float)
    cols = np.array([lay.colours.get(t[6], (200, 0, 200)) for t in tris], float)
    flags = np.array([1 if t[6] in lay.unlit else 0 for t in tris], np.int8)
    if matrix is not None:
        pos = pos @ matrix[:3, :3].T + matrix[:3, 3]
    return pos, cols, flags


def _placement_matrix(p, offset=(0.0, 0.0, 0.0)):
    yaw = p["rot"][1]
    tilt = p["rot"][0] if len(p["rot"]) > 0 else 0.0
    c, s = math.cos(yaw), math.sin(yaw)
    ry = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
    ct, st = math.cos(tilt), math.sin(tilt)
    rx = np.array([[1, 0, 0], [0, ct, -st], [0, st, ct]])
    m = np.eye(4)
    m[:3, :3] = ry @ rx
    m[:3, 3] = np.array(p["pos"], float) + np.asarray(offset, float)
    return m


_MODELS = {}


def _instance_tris(p, offset):
    from . import registry
    key = (p["asset"], p["variant"], p["seed"], json.dumps(p.get("params", {}), sort_keys=True))
    if key not in _MODELS:
        if len(_MODELS) > 400:
            _MODELS.clear()
        try:
            _MODELS[key] = model_triangles(registry.build(p["asset"], p["variant"], p["seed"], **p.get("params", {})))
        except Exception:  # a preview never fails on one odd asset
            _MODELS[key] = (np.zeros((0, 3, 3)), np.zeros((0, 3)), np.zeros(0, np.int8))
    pos, cols, flags = _MODELS[key]
    m = _placement_matrix(p, offset)
    return pos @ m[:3, :3].T + m[:3, 3], cols, flags


def landing_view(site, step, width=480, height=270, fov=60.0, chunks=2, nature=True, sun=(0.4, 0.7, 0.55),
                 supersample=1, wildlife=True):
    """See landing.Landing.view."""
    from . import region as R
    W, H = width * supersample, height * supersample
    eye_p = np.asarray(step["pos"], float)
    look_p = np.asarray(step["look"], float)
    surf = site.surface
    up_ax, ex, sz = site.axes
    eye = site.to_local(eye_p)
    target = site.to_local(look_p)
    alt = site.altitude(eye_p)
    centre_local = site.to_local(np.zeros(3))
    up = eye - centre_local
    up /= np.linalg.norm(up)
    sun_l = np.asarray(sun, float) / np.linalg.norm(sun)
    # the sky behind: air near the ground, space above it
    r_, u_, f_ = _look(eye, target, up)
    focal = (H / 2) / math.tan(math.radians(fov) / 2)
    gx, gy = np.meshgrid(np.arange(W) + 0.5 - W / 2, -(np.arange(H) + 0.5 - H / 2))
    rays = gx[..., None] * r_ + gy[..., None] * u_ + focal * f_
    rays /= np.linalg.norm(rays, axis=-1, keepdims=True)
    space = S_sky(site).colour(rays, math.radians(fov) / H)
    bg = space
    air = site.haze()
    if air is not None:
        thin = float(np.exp(-max(alt, 0.0) / 30000.0))
        if thin > 0.01:
            sky = site.sky().colour(rays)
            bg = space + (sky - space) * thin
    tris, cols, flags = [], [], []
    # patches, in the local frame
    for p in surf.patches(surf.select(eye_p)):
        P = p["positions"].astype(float) + p["origin"]
        L = site.to_local(P)
        t = p["indices"]
        tris.append(L[t])
        c = p["colours"].astype(float)[t].mean(1)
        cols.append(c)
        flags.append(np.zeros(len(t), np.int8))
        if p["water"] is not None:
            wp = site.to_local(p["water"]["positions"].astype(float) + p["origin"])
            wt = p["water"]["indices"]
            tris.append(wp[wt])
            cols.append(np.tile(np.array(p["water"]["colour"], float), (len(wt), 1)))
            flags.append(np.full(len(wt), 1 if surf.liquid == "lava" else 0, np.int8))
    # the region's chunks round the site, near the ground
    if alt < 25000:
        r = site.region()
        n = r.size // R.CHUNK
        cx, cz = eye[0], eye[2]
        ci0, cj0 = r.cell_of(cx, cz)
        ci0, cj0 = ci0 // R.CHUNK, cj0 // R.CHUNK
        reach = chunks if alt < 1500 else n
        for cj in range(n):
            for ci in range(n):
                if abs(ci - ci0) > reach or abs(cj - cj0) > reach:
                    continue
                g = R.chunk_ground(r, ci, cj, sub=1 if alt > 300 else 2)
                a, b, c = model_triangles(g)
                tris.append(a)
                cols.append(b)
                flags.append(c)
                if nature and alt < 1500:
                    for q in site.chunk(ci, cj, ground=False)["instances"]:
                        if math.hypot(q["pos"][0] - eye[0], q["pos"][2] - eye[2]) > 900:
                            continue
                        a, b, c = _instance_tris(q, (0.0, 0.0, 0.0))
                        tris.append(a)
                        cols.append(b)
                        flags.append(c)
    if wildlife and nature and alt < 1500 and getattr(site, "theme", None):  # the world's animals near the eye
        for herd in site.wildlife():
            ref = herd["model"]
            for mb in herd["members"]:
                if math.hypot(mb["pos"][0] - eye[0], mb["pos"][2] - eye[2]) > 600:
                    continue
                q = {"asset": ref["asset"], "variant": ref["variant"], "seed": ref["seed"],
                     "params": dict(ref["params"], individual=mb["individual"],
                                    **({"caste": mb["caste"]} if "caste" in mb else {})), "pos": mb["pos"],
                     "rot": [0.0, math.radians(mb["yaw"]), 0.0]}
                a, b, c = _instance_tris(q, (0.0, 0.0, 0.0))
                tris.append(a)
                cols.append(b)
                flags.append(c)
    tris = np.concatenate(tris) if tris else np.zeros((0, 3, 3))
    cols = np.concatenate(cols) if cols else np.zeros((0, 3))
    flags = np.concatenate(flags) if flags else np.zeros(0, np.int8)
    hz = None
    if air is not None:
        hz = (air[0], air[1] * (1 + max(alt, 0) / 8000.0), 0.85 * (0.4 + 0.6 * float(np.exp(-max(alt, 0) / 60000.0))))
    img = rasterise(tris, cols, flags, eye, target, up, W, H, fov, bg, sun_l, haze=hz)
    if supersample > 1:
        img = img.reshape(height, supersample, width, supersample, 3).mean((1, 3))
    return np.clip(img, 0, 255).astype(np.uint8)


def S_sky(site):
    if getattr(site, "_space_sky", None) is None:
        from . import space
        site._space_sky = space.sky("deep", site.seed)
    return site._space_sky
