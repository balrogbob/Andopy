"""HUD widgets drawn on a Dear ImGui draw list: crosshairs, hit markers, a compass strip, a radar, dials,
bars with a trailing ghost, damage arcs, world markers that stick to the screen edge, floating damage
numbers, cooldown wipes, a message feed, key prompts and status icons.

    from andopy_gui import hud
    numbers, health = hud.DamageNumbers(), hud.GhostBar(100, 100)
    ...
    ui.new_frame(f)
    dl = imgui.get_foreground_draw_list()
    hud.crosshair(dl, scene.middle(f.width, f.height), "cross_dot", spread=spread.value)
    hud.compass(dl, (f.width / 2 - 200, 8, f.width / 2 + 200, 40), yaw, things, origin=(x, z))
    hud.bar(dl, (20, f.height - 40, 260, f.height - 20), health.fraction, health.ghost_fraction)
    hud.marker(dl, cam, f, stairs_pos, "STAIRS", distance=12.5)
    hud.damage_numbers(dl, cam, f, numbers)
    ui.render()

The timing and bookkeeping (DamageNumbers, GhostBar, DamageArcs, Spread, Feed, Cooldown, edge_marker,
compass_marks, radar_blips) are procibattle.hud's, re-exported here; procibattle.hud also draws all of
these as pictures for engines that want sprites. Yaw is a compass bearing in degrees: 0 looks along +z,
90 along +x. Colours are (r, g, b) 0..255 or (r, g, b, a) 0..1 tuples.
"""

import math

import numpy as np

from andopy_gui import scene
from procibattle.hud import (CROSSHAIRS, STATUS, Cooldown, DamageArcs, DamageNumbers, Feed, GhostBar, Spread,
                             compass_marks, edge_marker, heading_name, radar_blips)

__all__ = ["crosshair", "hit_marker", "compass", "radar", "gauge", "bar", "damage_arcs", "marker", "project",
           "damage_numbers", "cooldown", "feed", "keycap", "status_icons", "text", "DamageNumbers", "GhostBar",
           "DamageArcs", "Spread", "Feed", "Cooldown", "compass_marks", "radar_blips", "edge_marker",
           "heading_name", "wrapped", "flow", "CROSSHAIRS", "STATUS"]

_INK = (14, 16, 20)


def _imgui():
    from andopy_gui import imgui
    return imgui


def col(c, alpha=1.0):
    """A u32 colour from (r, g, b) 0..255 or (r, g, b, a) floats 0..1, times alpha."""
    im = _imgui()
    if len(c) == 4 and max(c) <= 1.0:
        return im.color_u32(c[0], c[1], c[2], c[3] * alpha)
    return im.color_u32(c[0] / 255, c[1] / 255, c[2] / 255, (c[3] / 255 if len(c) > 3 else 1.0) * alpha)


def text(dl, pos, colour, s, size=None, centre=False, shadow=True, alpha=1.0):
    """Text at a size of its own, with a drop shadow; centre=True centres it on pos. Returns its width."""
    im = _imgui()
    base = max(1.0, im.get_font_size())
    size = size or base
    w = im.calc_text_size(s)[0] * size / base
    x, y = pos
    if centre:
        x, y = x - w / 2, y - size / 2
    passes = [((x + 1.5, y + 1.5), col(_INK, 0.85 * alpha))] if shadow else []
    for p, c in passes + [((x, y), col(colour, alpha))]:
        try:
            dl.add_text_font_ptr(im.get_font(), size, p, c, s)
        except Exception:  # noqa: BLE001  (bindings without the sized call)
            dl.add_text(p, c, s)
    return w


def _line(dl, a, b, colour, thickness, alpha=1.0):
    dl.add_line(a, b, col(_INK, 0.7 * alpha), thickness + 2)
    dl.add_line(a, b, col(colour, alpha), thickness)


# --------------------------------------------------------------------------- aiming


def crosshair(dl, centre, style="cross", spread=8.0, colour=(240, 240, 235), size=12.0, thickness=2.0, alpha=1.0):
    """A crosshair at centre (see CROSSHAIRS); spread opens the arms (a Spread's value)."""
    x, y = centre
    g, a = spread, spread + size
    if style in ("cross", "cross_dot", "scope"):
        for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
            _line(dl, (x + dx * g, y + dy * g), (x + dx * a, y + dy * a), colour, thickness, alpha)
    if style in ("circle", "scope"):
        r = spread + size * 0.6
        dl.add_circle((x, y), r, col(_INK, 0.7 * alpha), 32, thickness + 2)
        dl.add_circle((x, y), r, col(colour, alpha), 32, thickness)
    if style == "chevron":
        _line(dl, (x - size, y + size * 0.6 + g * 0.3), (x, y + g * 0.3), colour, thickness, alpha)
        _line(dl, (x, y + g * 0.3), (x + size, y + size * 0.6 + g * 0.3), colour, thickness, alpha)
    if style == "brackets":
        k, m = g + size, size * 0.6
        for sx in (-1, 1):
            for sy in (-1, 1):
                _line(dl, (x + sx * k, y + sy * k), (x + sx * (k - m), y + sy * k), colour, thickness, alpha)
                _line(dl, (x + sx * k, y + sy * k), (x + sx * k, y + sy * (k - m)), colour, thickness, alpha)
    if style == "diamond":
        r = g + size * 0.6
        pts = [(x, y - r), (x + r, y), (x, y + r), (x - r, y), (x, y - r)]
        for p, q in zip(pts, pts[1:]):
            _line(dl, p, q, colour, thickness, alpha)
    if style in ("dot", "cross_dot", "circle", "chevron", "diamond"):
        dl.add_circle_filled((x, y), thickness * (1.6 if style == "dot" else 1.1) + 1, col(_INK, 0.7 * alpha))
        dl.add_circle_filled((x, y), thickness * (1.6 if style == "dot" else 1.1), col(colour, alpha))


def hit_marker(dl, centre, fresh=1.0, kill=False, size=14.0):
    """The X of ticks that says a shot hit (fresh 1 just now, fading to 0); red for a kill."""
    if fresh <= 0:
        return
    x, y = centre
    c = (235, 60, 50) if kill else (245, 245, 240)
    r0, r1 = size * 0.45, size * (1.0 + 0.3 * (1 - fresh))
    for sx in (-1, 1):
        for sy in (-1, 1):
            _line(dl, (x + sx * r0, y + sy * r0), (x + sx * r1, y + sy * r1), c, 2.5, min(1.0, fresh * 1.5))


# --------------------------------------------------------------------------- where things are


def compass(dl, rect, yaw, things=(), origin=(0.0, 0.0), span=120.0, colour=(235, 235, 230), back=(0, 0, 0, 0.4)):
    """A heading strip in rect (x0, y0, x1, y1) showing span degrees round yaw: ticks, the eight points,
    the bearing in the middle, and things (dicts with "pos", optional "colour" and "label") as markers
    with their distance."""
    x0, y0, x1, y1 = rect
    w, h = x1 - x0, y1 - y0
    dl.add_rect_filled((x0, y0), (x1, y1), col(back), h * 0.3)
    dl.push_clip_rect((x0, y0), (x1, y1), True)
    first = int(math.floor((yaw - span / 2) / 5) * 5)
    for deg in range(first, int(yaw + span / 2) + 6, 5):
        f = 0.5 + (deg - yaw) / span
        px = x0 + f * w
        name = {0: "N", 45: "NE", 90: "E", 135: "SE", 180: "S", 225: "SW", 270: "W", 315: "NW"}.get(deg % 360)
        fade = 1 - abs(f - 0.5) * 1.6
        if name:
            text(dl, (px, y0 + h * 0.42), (240, 90, 70) if name == "N" else colour, name, h * 0.5, True,
                 alpha=fade)
        else:
            tall = h * (0.3 if deg % 15 == 0 else 0.16)
            dl.add_line((px, y1 - 2), (px, y1 - 2 - tall), col(colour, 0.8 * fade), 1.5)
    for frac, dist, t in compass_marks(yaw, things, span, origin):
        px = x0 + frac * w
        c = t.get("colour", (250, 205, 60))
        s = h * 0.22
        dl.add_triangle_filled((px - s, y0 + 1), (px + s, y0 + 1), (px, y0 + 1 + s * 1.3), col(c))
        if t.get("label") or dist is not None:
            label = f"{t.get('label', '')} {dist:.0f}m".strip()
            text(dl, (px, y1 + h * 0.35), c, label, h * 0.4, True)
    dl.pop_clip_rect()
    dl.add_triangle_filled((x0 + w / 2 - 5, y1), (x0 + w / 2 + 5, y1), (x0 + w / 2, y1 - 7), col(colour))
    text(dl, (x0 + w / 2, y1 + h * 0.35), colour, f"{yaw % 360:03.0f}", h * 0.4, True)


def radar(dl, centre, radius, yaw, origin, things=(), reach=50.0, sweep=None, colour=(90, 230, 140)):
    """A round radar: things (dicts with "pos", optional "colour", "size") turned so ahead is up; those
    past reach sit on the rim, hollow. sweep: the sweep line's angle in degrees (None for none)."""
    cx, cy = centre
    dl.add_circle_filled(centre, radius, col((8, 22, 14, 0.75)), 48)
    for k in (1, 2, 3):
        dl.add_circle(centre, radius * k / 3, col(colour, 0.35), 48, 1.0)
    dl.add_line((cx - radius, cy), (cx + radius, cy), col(colour, 0.25), 1.0)
    dl.add_line((cx, cy - radius), (cx, cy + radius), col(colour, 0.25), 1.0)
    if sweep is not None:
        for k in range(12):                                  # the fading wedge behind the line
            a0 = math.radians(sweep - 90 - k * 4)
            a1 = math.radians(sweep - 90 - (k + 1) * 4)
            dl.add_triangle_filled(centre, (cx + math.cos(a0) * radius, cy + math.sin(a0) * radius),
                                   (cx + math.cos(a1) * radius, cy + math.sin(a1) * radius),
                                   col(colour, 0.22 * (1 - k / 12)))
    for u, v, dist, t in radar_blips(origin, yaw, things, reach):
        p = (cx + u * radius * 0.94, cy - v * radius * 0.94)
        c = t.get("colour", (240, 80, 60))
        s = t.get("size", 3.5)
        if dist > reach:
            dl.add_circle(p, s, col(c), 12, 1.5)
        else:
            dl.add_circle_filled(p, s, col(c), 12)
    dl.add_triangle_filled((cx, cy - 6), (cx + 4.5, cy + 4.5), (cx - 4.5, cy + 4.5), col(colour))
    dl.add_circle(centre, radius, col(colour, 0.9), 48, 2.0)


def gauge(dl, centre, radius, value, lo=0.0, hi=240.0, red=None, label="", step=None, sweep=270.0,
          colour=(235, 235, 230), needle=(240, 80, 50), digits=True):
    """A dial with ticks, numbers and a needle at value; red marks the ticks from red up."""
    from procibattle.hud import _nice_step, needle_angle
    cx, cy = centre
    dl.add_circle_filled(centre, radius, col((14, 16, 20, 0.8)), 48)
    dl.add_circle(centre, radius, col((90, 96, 108)), 48, 2.0)
    step = step or _nice_step(hi - lo)
    minor = step / 5
    n = int(round((hi - lo) / minor))
    for k in range(n + 1):
        v = lo + k * minor
        a = math.radians(needle_angle(v, lo, hi, sweep))
        major = k % 5 == 0
        r0 = radius * (0.76 if major else 0.85)
        c = (230, 60, 50) if red is not None and v >= red else colour
        dl.add_line((cx + math.sin(a) * r0, cy - math.cos(a) * r0),
                    (cx + math.sin(a) * radius * 0.93, cy - math.cos(a) * radius * 0.93),
                    col(c, 1.0 if major else 0.6), 2.5 if major else 1.2)
        if major and digits:
            text(dl, (cx + math.sin(a) * radius * 0.58, cy - math.cos(a) * radius * 0.58), c, f"{v:g}",
                 radius * 0.16, True, shadow=False)
    if label:
        text(dl, (cx, cy + radius * 0.42), colour, label, radius * 0.14, True, shadow=False)
    a = math.radians(needle_angle(value, lo, hi, sweep))
    tip = (cx + math.sin(a) * radius * 0.84, cy - math.cos(a) * radius * 0.84)
    side = (math.cos(a) * radius * 0.03, math.sin(a) * radius * 0.03)
    dl.add_triangle_filled((cx + side[0], cy + side[1]), tip, (cx - side[0], cy - side[1]), col(needle))
    dl.add_circle_filled(centre, radius * 0.07, col((200, 204, 212)), 16)


def bar(dl, rect, fraction, ghost=None, colour=(210, 50, 45), back=(0, 0, 0, 0.55), ghost_colour=(250, 230, 200),
        segments=0, label=None, rounding=4.0):
    """A bar filled to fraction, with a ghost (the trailing part of a GhostBar) behind it, optional
    segment lines and a label in the middle."""
    x0, y0, x1, y1 = rect
    w = x1 - x0
    dl.add_rect_filled((x0 - 2, y0 - 2), (x1 + 2, y1 + 2), col(back), rounding)
    f = min(1.0, max(0.0, fraction))
    if ghost is not None and ghost > f:
        dl.add_rect_filled((x0, y0), (x0 + w * min(1.0, ghost), y1), col(ghost_colour, 0.85), rounding)
    if f > 0:
        dl.add_rect_filled((x0, y0), (x0 + w * f, y1), col(colour), rounding)
        dl.add_rect_filled((x0, y0), (x0 + w * f, y0 + (y1 - y0) * 0.35), col((255, 255, 255), 0.18), rounding)
    for k in range(1, segments):
        sx = x0 + w * k / segments
        dl.add_line((sx, y0), (sx, y1), col(_INK, 0.6), 1.5)
    if label:
        text(dl, ((x0 + x1) / 2, (y0 + y1) / 2), (250, 250, 250), label, max(11.0, (y1 - y0) * 0.8), True)


def damage_arcs(dl, centre, radius, arcs, colour=(225, 40, 35), width=60.0):
    """Red arcs round centre pointing where hits came from: arcs from DamageArcs.arcs(yaw)."""
    for angle, alpha, strength in arcs:
        a = math.radians(angle - 90)
        half = math.radians(width / 2)
        dl.path_clear()
        dl.path_arc_to(centre, radius, a - half, a + half, 16)
        dl.path_stroke(col(colour, alpha * 0.9), 4 + 8 * strength, 0)


def project(camera, frame, point):
    """A world point's pixel and whether it is behind the camera: ((x, y), behind)."""
    if scene.through is not None:                        # (a headset has room for marks beyond the HUD's edges)
        x, y, ok = scene.sights(frame, camera.fov).spot((camera.view_matrix() @ np.array([*point, 1.0]))[:3])
        return (x, y), not ok
    p = camera.projection_matrix(frame.aspect) @ camera.view_matrix() @ np.array([*point, 1.0], dtype=np.float32)
    w = float(p[3])
    behind = w <= 1e-6
    w = abs(w) if abs(w) > 1e-6 else 1e-6
    return ((p[0] / w + 1) / 2 * frame.width, (1 - p[1] / w) / 2 * frame.height), behind


def marker(dl, camera, frame, point, label="", colour=(250, 205, 60), distance=None, margin=48.0, size=10.0):
    """A world point marked on screen: a diamond with its label and distance where it shows; pinned to the
    screen edge with an arrow when it's off screen or behind. Returns (x, y, onscreen)."""
    xy, behind = project(camera, frame, point)
    S = scene.sights(frame, camera.fov)
    x, y = xy
    on = S.seen(x, y, not behind, margin)
    if not on:
        x, y, fx, fy = S.pin(x, max(y, S.middle[1] + 1) if behind else y, margin)
    if on:
        pts = [(x, y - size), (x + size * 0.8, y), (x, y + size), (x - size * 0.8, y)]
        dl.add_convex_poly_filled([(px + 1.5, py + 1.5) for px, py in pts], col(_INK, 0.6))
        dl.add_convex_poly_filled(pts, col(colour))
    else:
        rx, ry = -fy, fx
        tip = (x + fx * size * 1.3, y + fy * size * 1.3)
        dl.add_triangle_filled(tip, (x - fx * size * 0.5 + rx * size, y - fy * size * 0.5 + ry * size),
                               (x - fx * size * 0.5 - rx * size, y - fy * size * 0.5 - ry * size), col(colour))
    words = " ".join(s for s in (label, f"{distance:.0f}m" if distance is not None else "") if s)
    if words:
        text(dl, (x, y + size * 2.1), colour, words, 13.0, True)
    return x, y, on


def damage_numbers(dl, camera, frame, numbers, size=20.0):
    """Draws a DamageNumbers' numbers at their world positions (rising as they age)."""
    for pos, lift, side, s, c, alpha, scale in numbers.view():
        if len(pos) == 3:
            xy, behind = project(camera, frame, (pos[0], pos[1] + lift, pos[2]))
            if behind:
                continue
            x, y = xy
        else:
            x, y = pos[0], pos[1] - lift * 40
        text(dl, (x + side * 30, y), c, s, size * scale, True, alpha=alpha)


def cooldown(dl, rect, fraction, ready_flash=0.0):
    """Darkens the part of an icon in rect still cooling down (fraction 1..0, clockwise from the top), and
    rims it bright for ready_flash (1..0) once it's ready."""
    x0, y0, x1, y1 = rect
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    r = math.hypot(x1 - x0, y1 - y0) / 2
    f = min(1.0, max(0.0, fraction))
    if f > 0:
        dl.push_clip_rect((x0, y0), (x1, y1), True)
        start = -90 + 360 * (1 - f)
        k = max(1, int(math.ceil(f * 8)))
        for i in range(k):                                    # convex slices of at most 45 degrees
            a0 = math.radians(start + 360 * f * i / k)
            a1 = math.radians(start + 360 * f * (i + 1) / k)
            dl.add_triangle_filled((cx, cy), (cx + math.cos(a0) * r, cy + math.sin(a0) * r),
                                   (cx + math.cos(a1) * r, cy + math.sin(a1) * r), col((0, 0, 0, 0.62)))
        dl.pop_clip_rect()
    if ready_flash > 0:
        dl.add_rect((x0, y0), (x1, y1), col((255, 240, 180), ready_flash), 6.0, thickness=3.0)


def wrapped(s, width, size=None):
    """s in lines no wider than width at a text size (a word too long for it has a line to itself)."""
    im = _imgui()
    k = (size or im.get_font_size()) / max(1.0, im.get_font_size())
    out = []
    for word in s.split(" "):
        if out and im.calc_text_size(f"{out[-1]} {word}")[0] * k <= width:
            out[-1] += f" {word}"
        else:
            out.append(word)
    return out


def flow(width):
    """Before each button of a row after the first: keeps to the row if one this wide still fits in the window,
    or starts another, so that a row of buttons is all there on a narrow screen too."""
    im = _imgui()
    end = im.get_item_rect_max()[0] + im.get_style().item_spacing[0] + width
    if end <= im.get_window_pos()[0] + im.get_window_width() - im.get_style().window_padding[0]:
        im.same_line()


def feed(dl, pos, lines, size=16.0, align="right", gap=4.0, width=None):
    """A Feed's lines stacked down from pos (its top-right corner with align="right"), fading out; those wider
    than width (if given) go on to another line."""
    x, y = pos
    shown = [(part, *rest) for s, *rest in lines.view() for part in (wrapped(s, width, size) if width else [s])]
    for s, c, _icon, alpha, slide in shown:
        im = _imgui()
        w = im.calc_text_size(s)[0] * size / max(1.0, im.get_font_size())
        off = (1 - slide) * 40
        left = x - w - 12 + off if align == "right" else x - off
        dl.add_rect_filled((left - 6, y - 2), (left + w + 6, y + size + 2), col((0, 0, 0, 0.45 * alpha)), 4.0)
        text(dl, (left, y), c, s, size, alpha=alpha)
        y += size + gap + 4


def keycap(dl, pos, label, size=26.0, colour=(225, 228, 232), hint=None):
    """A key prompt at pos (its top-left): a little key with label on it, and hint text after it."""
    im = _imgui()
    label = str(label).upper()
    ts = size * 0.55
    tw = im.calc_text_size(label)[0] * ts / max(1.0, im.get_font_size())
    w = max(size, tw + size * 0.6)
    x, y = pos
    dl.add_rect_filled((x, y), (x + w, y + size), col((90, 94, 104)), size * 0.2)
    dl.add_rect_filled((x + 2, y + 1), (x + w - 2, y + size - size * 0.14), col(colour), size * 0.18)
    text(dl, (x + w / 2, y + size * 0.43), (30, 32, 38), label, ts, True, shadow=False)
    if hint:
        text(dl, (x + w + 8, y + size * 0.5 - 7), (240, 240, 235), hint, 14.0)
    return w


_icons = {}


def status_icons(dl, pos, kinds, size=30.0, timers=None, gap=4.0):
    """A row of status icons (procibattle.hud.status_icon, made into textures once) from pos, each with an
    optional countdown wipe: timers {kind: fraction left}. Call inside draw (GL makes the textures)."""
    from andopy_gui import procgen
    from procibattle.hud import status_icon
    x, y = pos
    for kind in kinds:
        tex = _icons.get(kind)
        if tex is None:
            tex = _icons[kind] = procgen.image_texture(status_icon(kind, 64), True)
        dl.add_image(tex.id, (x, y), (x + size, y + size), (0, 1), (1, 0))      # GL's v runs up
        if timers and kind in timers:
            cooldown(dl, (x, y, x + size, y + size), 1 - timers[kind])
        x += size + gap
    return x
