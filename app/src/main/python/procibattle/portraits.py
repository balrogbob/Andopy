"""Dialogue portraits: a character's head and shoulders, close up, wearing a mood.

Characters wear their face as a texture, so a mood is a repainted face tile:
mood_atlas() copies a folk atlas image with every face slot redrawn for the
mood (brows, eyes and mouth, in each face style: realistic, stylized and
chibi), and the bust is rendered with that. Needs numpy.

    img = portraits.portrait(model, folk_atlas, mood="angry", size=128)
    faces = portraits.portrait_set(model, folk_atlas)          # {mood: image}
    box = portraits.dialogue_box(faces["happy"], "Mira", "Well met, traveller!", width=480)

MOODS: neutral, happy, angry, sad, surprised, worried, smug, thinking.
story.portraits(chain) renders one set for each of a storyline's cast, and a
dialogue node's "mood" says which to show (Conversation.mood).
"""

import math

import numpy as np

from . import atlas as atlas_mod
from . import peopletex, ui
from .folktex import BROW, LINE, LIP, MOUTH, WHITE, _Decal

MOODS = ["neutral", "happy", "angry", "sad", "surprised", "worried", "smug", "thinking"]

# the face slots of each style on the folk atlas
STYLE_SLOTS = {"realistic": ("face_real", "face_real_stern"), "stylized": ("face_stylized", "face_stylized_smile"),
               "chibi": ("face_chibi", "face_chibi_happy")}
# ... and of children and elders, whose faces are their own (a chibi child wears the grown-up chibi face)
AGE_SLOTS = {("realistic", "child"): ("face_child", "face_child_smile"),
             ("stylized", "child"): ("face_child_stylized", "face_child_stylized_smile"),
             ("realistic", "elder"): ("face_elder", "face_elder_smile"),
             ("stylized", "elder"): ("face_elder_stylized", "face_elder_stylized_smile"),
             ("chibi", "elder"): ("face_elder_chibi", "face_elder_chibi_happy")}

# backdrop tints, so a mood reads at a glance even when the portrait is small
MOOD_TINT = {"neutral": (70, 80, 96), "happy": (96, 110, 70), "angry": (120, 52, 44), "sad": (52, 66, 110),
             "surprised": (110, 96, 50), "worried": (92, 76, 104), "smug": (100, 70, 96), "thinking": (60, 92, 100)}


# --------------------------------------------------------------------------- the faces

def _brows(d, mood, cx, s, y, half, w, colour=BROW):
    """One brow: s is -1 for the left eye, 1 for the right; inner end toward the nose."""
    inner, outer = cx - s * half, cx + s * half
    if mood == "angry":                                  # pulled down and in
        pts = [(inner, y + 0.045), (cx, y + 0.015), (outer, y - 0.01)]
    elif mood in ("sad", "worried"):                     # inner ends raised
        pts = [(inner, y - 0.04), (cx, y - 0.01), (outer, y + 0.02)]
    elif mood == "surprised":                            # both high and round
        pts = [(inner, y - 0.035), (cx, y - 0.06), (outer, y - 0.035)]
    elif mood == "smug":                                 # one up, one level
        lift = -0.035 if s > 0 else 0.0
        pts = [(inner, y + lift), (cx, y - 0.02 + lift), (outer, y + lift)]
    elif mood == "thinking":                             # one knitted
        lift = 0.025 if s < 0 else -0.02
        pts = [(inner, y + lift), (cx, y - 0.01 + lift * 0.5), (outer, y)]
    else:
        pts = [(inner, y), (cx, y - 0.025), (outer, y)]
    d.line(pts, w, colour)


def _eye(d, mood, cx, cy, rx, ry, iris, iris_r, lid_w, s):
    """An open eye shaped by mood: wide when surprised, narrowed when angry or smug, closed in a happy arc."""
    if mood == "happy":
        d.arc(cx, cy + ry * 0.4, rx, ry * 1.2, 200, 340, lid_w * 1.3, LINE)
        return
    sy = {"surprised": 1.35, "angry": 0.7, "smug": 0.6, "sad": 0.85, "thinking": 0.85}.get(mood, 1.0)
    ry2 = ry * sy
    look = {"thinking": (0.35 * rx, -0.25 * ry2), "worried": (-s * 0.2 * rx, 0.0), "sad": (0.0, 0.25 * ry2),
            "smug": (s * 0.25 * rx, 0.0)}.get(mood, (0.0, 0.0))
    inside = d.ellipse(cx, cy, rx, ry2, WHITE)
    ir = iris_r * (0.8 if mood == "surprised" else 1.0)
    d.ellipse(cx + look[0], cy + look[1] + ry2 * 0.05, ir, ir * 1.05, iris, clip=inside)
    d.ellipse(cx + look[0], cy + look[1] + ry2 * 0.05, ir * 0.45, ir * 0.47, (20, 16, 18), clip=inside)
    d.ellipse(cx + look[0] - ir * 0.35, cy + look[1] - ir * 0.35, ir * 0.28, ir * 0.28, (255, 255, 255), clip=inside)
    if mood in ("angry", "smug"):                        # a heavy upper lid
        d.paint(inside & (d.y < cy - ry2 * 0.25), LINE)
    d.arc(cx, cy, rx * 1.02, ry2 * 1.05, 190, 350, lid_w, LINE)


def _mouth(d, mood, cx, y, w, lw, lips=True):
    if mood == "happy":
        m = d.ellipse(cx, y - 0.01, w * 0.85, w * 0.45, MOUTH)
        d.paint(m & (d.y < y - 0.01), (40, 24, 24))      # an open smile: dark top half, teeth below
        d.paint(m & (d.y >= y - 0.01) & (d.y < y + w * 0.08), WHITE)
    elif mood == "angry":
        m = d.ellipse(cx, y + 0.005, w * 0.7, w * 0.2, (50, 26, 26))
        d.paint(m & (np.abs(d.y - (y + 0.005)) < w * 0.06), WHITE)          # bared teeth
        d.line([(cx - w * 0.8, y + 0.02), (cx - w * 0.65, y)], lw, MOUTH)
        d.line([(cx + w * 0.65, y), (cx + w * 0.8, y + 0.02)], lw, MOUTH)
    elif mood in ("sad", "worried"):
        d.arc(cx, y + w * 0.35, w * 0.75, w * 0.3, 200 if mood == "sad" else 215, 340 if mood == "sad" else 325, lw,
              MOUTH)
        if mood == "worried":                            # a wavering line
            d.line([(cx - w * 0.3, y + 0.004), (cx, y - 0.004), (cx + w * 0.3, y + 0.004)], lw * 0.8, MOUTH)
    elif mood == "surprised":
        m = d.ellipse(cx, y, w * 0.32, w * 0.4, MOUTH)
        d.ellipse(cx, y + w * 0.05, w * 0.2, w * 0.25, (40, 24, 24), clip=m)
    elif mood == "smug":
        d.line([(cx - w * 0.6, y + 0.01), (cx, y + 0.012), (cx + w * 0.5, y - 0.01), (cx + w * 0.75, y - 0.03)], lw,
               MOUTH)
    elif mood == "thinking":
        d.line([(cx - w * 0.45, y + 0.005), (cx + w * 0.35, y - 0.006)], lw, MOUTH)
    else:
        d.line([(cx - w * 0.75, y), (cx, y + 0.012), (cx + w * 0.75, y)], lw, MOUTH)
        if lips:
            d.ellipse(cx, y + 0.035, w * 0.5, w * 0.13, LIP)


def _aged_face(style, mood, age):
    """A child's face (big low eyes, pink cheeks) or an elder's (grey brows, lines) wearing a mood."""
    def paint(n, rng):
        d = _Decal(n)
        if age == "child":
            cy, rx, ry, ir = (0.5, 0.092, 0.062, 0.05) if style == "realistic" else (0.53, 0.112, 0.108, 0.078)
            iris = (92, 64, 40) if style == "realistic" else (70, 120, 90)
            for s in (-1, 1):
                cx = 0.5 + s * 0.195
                d.ellipse(cx + s * 0.03, cy + 0.17, 0.065, 0.034, peopletex.BLUSH)
                _eye(d, mood, cx, cy, rx, ry, iris, ir, 0.015, s)
                _brows(d, mood, cx, s, cy - ry - 0.055, 0.075, 0.015)
            if style == "realistic":
                d.line([(0.475, 0.665), (0.5, 0.675), (0.525, 0.665)], 0.011, LINE)
            _mouth(d, mood, 0.5, 0.775, 0.09, 0.015, lips=False)
            return d.tile()
        cy, rx, ry, ir, ex, y, lw = {"realistic": (0.46, 0.082, 0.036, 0.031, 0.19, 0.35, 0.016),
                                     "stylized": (0.5, 0.1, 0.07, 0.054, 0.2, 0.355, 0.018),
                                     "chibi": (0.58, 0.1, 0.1, 0.07, 0.22, 0.4, 0.018)}[style]
        mouth = 0.79
        peopletex._wrinkles(d, ex, cy, rx, mouth)
        for s in (-1, 1):
            cx = 0.5 + s * ex
            _eye(d, mood, cx, cy, rx, ry, (104, 116, 124), ir, lw, s)
            _brows(d, mood, cx, s, y, 0.1, 0.024, peopletex.GREY_BROW)
        if style == "realistic":
            d.line([(0.465, 0.66), (0.5, 0.678), (0.535, 0.66)], 0.012, LINE)
        _mouth(d, mood, 0.5, mouth, 0.075 if style == "chibi" else 0.12, lw, lips=style == "realistic")
        return d.tile()
    return paint


def mood_face(style, mood, age="adult"):
    """A painter (n, rng) -> RGBA face tile for a style (realistic, stylized or chibi) wearing a mood;
    age: "adult", "child" or "elder"."""
    if style not in STYLE_SLOTS:
        raise ValueError(f"style must be one of {sorted(STYLE_SLOTS)}")
    if mood not in MOODS:
        raise ValueError(f"mood must be one of {MOODS}")
    if (style, age) in AGE_SLOTS:
        return _aged_face(style, mood, age)

    def paint(n, rng):
        d = _Decal(n)
        if style == "realistic":
            for s in (-1, 1):
                cx = 0.5 + s * 0.19
                _eye(d, mood, cx, 0.46, 0.085, 0.042, (96, 66, 40), 0.034, 0.014, s)
                _brows(d, mood, cx, s, 0.35, 0.11, 0.021)
            d.line([(0.47, 0.66), (0.5, 0.675), (0.53, 0.66)], 0.012, LINE)
            _mouth(d, mood, 0.5, 0.785, 0.13, 0.016)
        elif style == "stylized":
            for s in (-1, 1):
                cx = 0.5 + s * 0.2
                _eye(d, mood, cx, 0.5, 0.1, 0.085, (60, 110, 170), 0.06, 0.02, s)
                _brows(d, mood, cx, s, 0.345, 0.105, 0.028)
            _mouth(d, mood, 0.5, 0.76, 0.12, 0.02, lips=False)
        else:
            for s in (-1, 1):
                cx = 0.5 + s * 0.22
                if mood == "happy":
                    d.arc(cx, 0.6, 0.1, 0.08, 200, 340, 0.03, LINE)
                else:
                    sy = {"surprised": 1.15, "angry": 0.75, "smug": 0.65, "sad": 0.9}.get(mood, 1.0)
                    inside = d.ellipse(cx, 0.57, 0.105, 0.15 * sy, LINE)
                    d.ellipse(cx, 0.6, 0.085, 0.12 * sy, (70, 90, 200), clip=inside)
                    d.ellipse(cx, 0.63, 0.06, 0.08 * sy, (40, 40, 110), clip=inside)
                    d.ellipse(cx - 0.035, 0.52, 0.035, 0.04, (255, 255, 255), clip=inside)
                    if mood in ("angry", "smug"):
                        d.paint(inside & (d.y < 0.53), LINE)
                    if mood == "sad":                    # a welling tear
                        d.ellipse(cx + s * 0.08, 0.72, 0.02, 0.035, (150, 200, 255))
                d.ellipse(cx + s * 0.06, 0.76, 0.06, 0.03, (236, 140, 150))
                _brows(d, mood, cx, s, 0.37, 0.075, 0.022)
            _mouth(d, mood, 0.5, 0.79, 0.075, 0.018, lips=False)
        return d.tile()
    return paint


def mood_atlas(atlas_image, mood, layout="folk", seed=0):
    """A copy of a folk-layout atlas image with every face slot repainted for `mood` ("neutral" returns
    a copy with each style's calm face in both of its slots, so the expressive slot doesn't smile)."""
    lay = atlas_mod.layout(layout)
    img = np.array(atlas_image, copy=True)
    w, _ = lay.image_size(1)
    tile = img.shape[1] // w
    faces = [(style, "adult", slots) for style, slots in STYLE_SLOTS.items()]
    faces += [(style, age, slots) for (style, age), slots in AGE_SLOTS.items()]
    for style, age, slots in faces:
        face = mood_face(style, mood, age)(tile, np.random.default_rng(seed))
        for slot in slots:
            if slot not in lay:
                continue
            c, r = lay.cell(slot)
            cell = img[r * tile:(r + 1) * tile, c * tile:(c + 1) * tile]
            cell[..., :3] = face[..., :3]
            if img.shape[-1] == 4:
                cell[..., 3] = face[..., 3]
    return img


# --------------------------------------------------------------------------- busts

def _head_frame(model):
    """(centre, radius) framing the head and shoulders: around the face texture when the model wears one
    (so hats and helmets don't pull the frame up), else the rig's head joint, else the top of the model."""
    from .render import bounding_sphere, model_arrays

    face = []
    for name, part in model.parts.items():
        if part.mesh is None:
            continue
        tris = [t for t in part.mesh.tris if str(t[6]).startswith("face_")]
        if tris:
            from .mesh import Mesh
            sub = Mesh()
            sub.tris = tris
            lo, hi = sub.transformed(model.world_matrix(name)).bounds()
            face.append((lo, hi))
    if face:
        lo = np.min([f[0] for f in face], axis=0)
        hi = np.max([f[1] for f in face], axis=0)
        h = max(float(hi[1] - lo[1]), float(hi[0] - lo[0]) * 0.8, 0.05)
        c = (lo + hi) / 2
        return np.array([float(c[0]), float(c[1]) - h * 0.2, float(c[2])]), h * 1.05
    pos, _, _ = model_arrays(model)
    pts = pos.reshape(-1, 3)
    top = float(pts[:, 1].max())
    if "head" in model.parts:
        hy = model.world_matrix("head")[1][3]
        h = float(pts[:, 1].max() - pts[:, 1].min())
        return np.array([0.0, hy + h * 0.03, 0.0]), h * 0.17
    centre, radius = bounding_sphere(pos)
    h = top - float(pts[:, 1].min())
    return np.array([float(centre[0]), top - h * 0.14, float(centre[2])]), h * 0.17


def portrait(model, atlas_image, mood="neutral", size=128, th=None, azimuth=18.0, elevation=6.0, frame=True,
             tint=True, layout="folk", seed=0):
    """The model's head and shoulders wearing `mood`, over a backdrop tinted for the mood, framed like a
    unit portrait (frame=False: a plain transparent-edged RGBA bust)."""
    from .render import render

    tex = mood_atlas(atlas_image, mood, layout, seed) if layout == "folk" and mood in MOODS else atlas_image
    centre, radius = _head_frame(model)
    shot = render(model, tex, size, azimuth=azimuth, elevation=elevation, centre=centre, radius=radius,
                  outline=True)
    if not frame:
        return shot
    th = th or ui.theme()
    img = ui._new(size, size)
    x, y = ui._grid(size, size)
    base = np.array(MOOD_TINT[mood] if tint and mood in MOOD_TINT else th["dark"], float)
    vign = 1.35 - 0.95 * np.hypot((x - size / 2) / size, (y - size * 0.4) / size)[:, :, None]
    d = ui.sd_box(x, y, size / 2, size / 2, size / 2 - 0.5, size / 2 - 0.5, size / 14)
    ui._over_rgb(img, np.clip(base * vign + ui._noise(size, size, seed, 4)[:, :, None], 0, 255), ui._cov(d))
    sf = ui._float(shot)
    ui._over_rgb(img, sf[:, :, :3], sf[:, :, 3] * ui._cov(d + 3))
    ui._frame(img, th, x, y, size)
    return ui._done(img)


def portrait_set(model, atlas_image, moods=None, size=128, **kw):
    """{mood: portrait} for each of `moods` (all of MOODS by default)."""
    return {m: portrait(model, atlas_image, m, size, **kw) for m in (moods or MOODS)}


def sheet(images, columns=None, gap=4):
    """Portraits side by side (a row per `columns`), on a transparent sheet."""
    images = list(images)
    columns = columns or len(images)
    rows = math.ceil(len(images) / columns)
    h, w = images[0].shape[:2]
    out = np.zeros((rows * h + (rows - 1) * gap, columns * w + (columns - 1) * gap, 4), np.uint8)
    for i, im in enumerate(images):
        r, c = divmod(i, columns)
        out[r * (h + gap):r * (h + gap) + h, c * (w + gap):c * (w + gap) + w] = im
    return out


# --------------------------------------------------------------------------- the box

def _wrap(text, width_px, scale):
    per = max(1, (width_px + scale) // (6 * scale))              # the 5x7 font: 6 px a letter, with spacing
    lines, cur = [], ""
    for word in str(text).split():
        if cur and len(cur) + 1 + len(word) > per:
            lines.append(cur)
            cur = word
        else:
            cur = f"{cur} {word}" if cur else word
    if cur:
        lines.append(cur)
    return lines


def dialogue_box(portrait_img, name, text, width=480, height=None, th=None, side="left", options=(), scale=2,
                 seed=0):
    """A dialogue box: a panel with the portrait on one side (`side` left or right), the speaker's name on
    a plate, the line word-wrapped beside it and any numbered options under it. RGBA uint8."""
    th = th or ui.theme()
    p = portrait_img.shape[0] if portrait_img is not None else 0
    pad = 10
    text_w = width - p - pad * 3
    lines = _wrap(text, text_w, scale)
    opt_lines = []
    for k, o in enumerate(options):
        opt_lines += _wrap(f"{k + 1}. {o}", text_w - 6 * scale, scale)
    line_h = 9 * scale
    need = pad * 2 + line_h * 1.6 + line_h * (len(lines) + len(opt_lines)) + (line_h * 0.5 if opt_lines else 0)
    height = height or int(max(p + pad * 2, need))
    base, _ = ui.panel(width, height, th, "panel", seed=seed)
    img = ui._float(base)

    def paste(src, x0, y0):
        s = ui._float(src)
        h, w = s.shape[:2]
        x0, y0 = int(x0), int(y0)
        if x0 >= width or y0 >= height:
            return
        h, w = min(h, height - y0), min(w, width - x0)
        ui._over_rgb(img[y0:y0 + h, x0:x0 + w], s[:h, :w, :3], s[:h, :w, 3])

    tx = pad * 2 + p if side == "left" else pad
    if portrait_img is not None:
        paste(portrait_img, pad if side == "left" else width - pad - p, (height - p) // 2)
    plate = ui.text(name, scale, colour=th["accent"] if "accent" in th else (250, 220, 120))
    paste(plate, tx, pad)
    y = pad + line_h * 1.6
    for ln in lines:
        paste(ui.text(ln, scale, colour=th["text"]), tx, y)
        y += line_h
    y += line_h * 0.5 if opt_lines else 0
    for ln in opt_lines:
        paste(ui.text(ln, scale, colour=(200, 210, 230)), tx + 6 * scale, y)
        y += line_h
    return ui._done(img)
