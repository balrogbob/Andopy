"""Every andopy_gui.hud widget on one screen, with markers projected through a camera (test_games.test_hud)."""

import numpy as np
from andopy_gui import gl, hud, imgui, scene

view = gl.window("HUD gallery")
ui = imgui.Renderer(view)
cam = scene.Camera(position=(0, 1.7, 0), target=(0, 1.7, 10), fov=60, near=0.1, far=200)
state = {"numbers": hud.DamageNumbers(seed=1), "bar": hud.GhostBar(100, 100), "arcs": hud.DamageArcs(),
         "spread": hud.Spread(), "feed": hud.Feed(), "cool": hud.Cooldown(4.0), "t": 0.0, "drawn": 0}
things = [{"pos": (0, 0, 30), "label": "GATE"}, {"pos": (25, 0, 25), "colour": (90, 200, 255), "label": "CAMP"},
          {"pos": (-8, 0, 12), "colour": (240, 80, 60)}, {"pos": (60, 0, -40), "colour": (240, 80, 60)}]


def setup():
    s = state
    s["numbers"].add((1.0, 1.5, 8.0), 24, target="a")
    s["numbers"].add((-1.5, 1.2, 9.0), 61, "crit")
    s["numbers"].add((0.5, 2.0, 7.0), 15, "heal")
    s["bar"].set(55)
    s["arcs"].add((10, 0, 0), (0, 0, 0), 30)
    s["arcs"].add((0, 0, -10), (0, 0, 0), 10)
    s["spread"].kick()
    s["feed"].add("Rook took the east tower", (240, 200, 90))
    s["feed"].add("+12 gold")
    s["cool"].use()


def draw(f):
    s = state
    dt = 1 / 30
    s["t"] += dt
    if s["drawn"] == 0:
        setup()
    for k in ("numbers", "bar", "arcs", "spread", "feed", "cool"):
        s[k].step(dt)
    scene.clear((0.32, 0.38, 0.34, 1))
    ui.new_frame(f)
    dl = imgui.get_foreground_draw_list()
    w, h = f.width, f.height
    yaw = 20.0
    hud.compass(dl, (w / 2 - 220, 10, w / 2 + 220, 40), yaw, things)
    hud.radar(dl, (90, 110), 70, yaw, (0, 0), things, reach=50, sweep=s["t"] * 120)
    hud.gauge(dl, (w - 100, h - 100), 80, 132, 0, 240, red=200, label="KM/H")
    hud.crosshair(dl, (w / 2, h / 2), "cross_dot", s["spread"].value)
    hud.hit_marker(dl, (w / 2, h / 2), 0.8)
    for k, style in enumerate(hud.CROSSHAIRS):
        hud.crosshair(dl, (200 + k * 60, h - 150), style, 4)
    hud.bar(dl, (20, h - 40, 280, h - 22), s["bar"].fraction, s["bar"].ghost_fraction, segments=10, label="55")
    hud.damage_arcs(dl, (w / 2, h / 2), min(w, h) * 0.3, s["arcs"].arcs(yaw))
    for p, label in (((0, 1, 30), "GATE"), ((40, 1, 0), "CAMP"), ((0, 1, -30), "BEHIND")):
        hud.marker(dl, cam, f, p, label, distance=float(np.linalg.norm(p)))
    hud.damage_numbers(dl, cam, f, s["numbers"])
    hud.cooldown(dl, (w - 260, 60, w - 200, 120), s["cool"].fraction)
    dl.add_rect((w - 260, 60), (w - 200, 120), hud.col((240, 240, 235)), 6.0, thickness=2.0)
    hud.feed(dl, (w - 10, 140), s["feed"])
    x = hud.keycap(dl, (20, h - 90), "E", hint="Open")
    hud.keycap(dl, (x + 90, h - 90), "space", hint="Jump")
    s["icons_end"] = hud.status_icons(dl, (300, h - 44), ["poison", "haste", "shield", "burn"],
                                      timers={"haste": 0.4})
    ui.render()
    s["drawn"] += 1


gl.run(view, draw)
