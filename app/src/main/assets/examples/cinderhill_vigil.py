"""Cinderhill Vigil: keep the old beacons of a ruined hilltop alight through the dusk while the gloamwisps come
up the slopes for you. A first-person game drawn with texel splatting (andopy_texel): 3D pixel art whose
pixels stay put as you turn and walk, with lighting, shadows, outlines and colour bands baked into the
pixels themselves.

Texel splatting is Dylan Ebert's technique ("Texel Splatting: Perspective-Stable 3D Pixel Art", arXiv
2603.14587; reference implementation MIT licensed, https://github.com/dylanebert/texel-splatting). Here it
runs on OpenGL ES 3 with a native helper (andopy_texel.c): the hill is captured into a small cube probe from
the middle of the grid cell you stand in, every probe texel becomes a little world-space square, and a new
probe crossfades in as you cross into the next cell. Light a beacon and its light goes into the probes too.

Stand by a cold beacon to kindle it; a lit beacon keeps the wisps away. FLARE drives off the wisps around
you, then needs time to recover. WARD raises a blue bubble round you for a while: a wisp that reaches it
breaks on it instead of taking an ember, until the ward itself gives way. Six beacons alight bring the dawn;
three wisp touches put out your embers.

Left thumb: move. Right thumb: look. FLARE and WARD are on the right. Keys: WASD or arrows, Q/E to turn, space
to flare, R for the ward, C to jump. With keyboard and mouse (on the menu: Chromebooks and PCs) the mouse looks, a click
flares, space jumps and the middle button raises the ward; Esc frees it. In a headset, squeeze a grip on anything
that juts out to hold on to it, and climb.
The II button (P or Esc; Start on a gamepad) pauses.
The menu sets how fierce the wisps are, the pixel size (probe texels), outlines, the eye probe and blocky wisps.
"""
import math
import random

import numpy as np

import andopy_texel as tx
from andopy_gui import afoot, awards, controls, ears, gl, imgui, pausing, posture, prizes, procgen, rumble, scene, touch
from procibattle import shields
from andopy_gui import hud as hudkit

EYE, RADIUS, SPEED = 1.6, 0.35, 3.8
BEACONS = 6
KINDLE = 1.6             # seconds by a beacon to light it
SAFE = 5.0               # a lit beacon keeps wisps this far away
EMBERS = 3
HARD = {"Gentle": (5, 0.75, 1.5), "Normal": (EMBERS, 1.0, 1.0),      # embers, the wisps' speed, the gaps between them
        "Fierce": (EMBERS, 1.3, 0.7)}
FLARE_RANGE, FLARE_COOL = 4.5, 8.0
WARD, WISP_BLOW = 45, 20       # the ward's strength, and what a wisp breaking on it takes
FIRE = (1.7, 0.85, 0.35)
DUSK = {"sun_dir": (-0.85, -0.22, -0.35), "sun": (1.0, 0.6, 0.36), "ambient": (0.34, 0.3, 0.46),
        "sky": ((0.26, 0.24, 0.48), (0.95, 0.56, 0.38)), "fog": (0.42, 0.34, 0.44)}
DAWN = {"sun_dir": (0.7, -0.45, 0.3), "sun": (1.0, 0.92, 0.75), "ambient": (0.42, 0.44, 0.5),
        "sky": ((0.42, 0.62, 0.9), (1.0, 0.86, 0.66)), "fog": (0.8, 0.78, 0.74)}
SIZES = [96, 128, 192, 256, 384]
CUPS = awards.Awards("cinderhill_vigil", [
    awards.Award("spark", "First Light", "Kindle a beacon", icon="torch"),
    awards.Award("dawn", "Dawn over Cinderhill", "Kindle all six in one night", icon="level_up"),
    awards.Award("embers", "Untouched", "See the dawn with every ember still lit", icon="health"),
    awards.Award("dark", "Without a Flare", "See the dawn and never use the flare", icon="danger"),
    awards.Award("three", "Scatter", "Drive off three wisps with one flare", icon="attack"),
    awards.Award("ward", "Moth to a Lamp", "Have 10 wisps break on your ward", icon="defence", goal=10),
    awards.Award("vigils", "Keeper of the Hill", "Keep the vigil to dawn five times", icon="favourite", goal=5)])
PIXEL = ["smooth", "2x", "3x", "4x"]

view = gl.window("Cinderhill Vigil")
ui = imgui.Renderer(view)
pad = touch.layer(view)
flare_btn = pad.button((0.8, 0.55, 1, 1), name="flare")
ward_btn = pad.button((0.62, 0.72, 0.8, 1), name="ward")
jump_btn = pad.button((0.8, 0.32, 1, 0.53), name="jump")
low_btn = pad.button((0.62, 0.48, 0.8, 0.7), name="crouch")
move = pad.stick((0, 0.3, 0.45, 1), radius=70)
look = pad.drag((0.45, 0.12, 1, 1))
cam = scene.Camera(fov=72, near=0.05, far=80)
hums = ears.Hums(cam, reach=22.0, most=5)       # the wisps, and the beacons that burn
ctl = controls.Controls(view)  # touch, or keyboard and mouse (the mouse looks, locked to the view in play)
ctl.pads.bind({"rt": ("@flare", "Flare"), "a": ("c", "Jump"), "b": ("@ward", "Ward"),
               "ls": ("z", "Crouch"), "start": ("@pause", "Pause")})     # a gamepad's buttons
feet = afoot.Feet(view, lambda: solid())  # jumping; and climbing by hand in a headset
keys, tapped = ctl.held, ctl.tapped


def how_to_play():
    return ("WASD moves, the mouse looks. A click flares, Space (or C) jumps, Ctrl (or Z) crouches, "
            "the middle button (or R) raises the ward. P or Esc pauses." if ctl.mouse else
            "Left thumb moves, right thumb looks. FLARE, WARD, JUMP and CROUCH are on the right, "
            "II pauses.")


pause = pausing.Pause(ctl, how=how_to_play, leave="Leave the hill", awards=CUPS, lost="This vigil will be over.")

settings = {"size": 1, "outlines": True, "eye": True, "pixel": 2, "seed": random.randrange(1000),
            "hard": "Normal"}
game = {"state": "menu"}
gpu = {}
bubbles = procgen.Shields()   # the ward's bubble (its GL objects are made on first draw)


def hill(x, z):
    """The hill's height: a broad mound with a flattened top and gentle ridges."""
    r = np.sqrt(x * x + z * z)
    return 4.0 * np.exp(-(r / 17.0) ** 2) + 0.35 * np.sin(x * 0.31) * np.cos(z * 0.27)


def mix(a, b, t):
    return tuple(float(x + (y - x) * t) for x, y in zip(a, b))


def set_sky(s, k):
    """Lights the scene between dusk (k 0) and dawn (k 1)."""
    L = s.lights
    L.sun_dir = mix(DUSK["sun_dir"], DAWN["sun_dir"], k)
    L.sun = mix(DUSK["sun"], DAWN["sun"], k)
    L.ambient = mix(DUSK["ambient"], DAWN["ambient"], k)
    L.fog, L.fog_near, L.fog_far = mix(DUSK["fog"], DAWN["fog"], k), 18.0, 60.0 + 30 * k
    s.sky = (mix(DUSK["sky"][0], DAWN["sky"][0], k), mix(DUSK["sky"][1], DAWN["sky"][1], k))


# --------------------------------------------------------------------------- building the hill

def build(seed):
    """Makes the hill a step at a time: a generator for procgen.Loader, yielding (progress, what's next)."""
    rng = random.Random(seed)
    yield 0.0, "Painting textures"
    for layout in ("wilds", "dungeon", "folk"):
        procgen.texture(layout)
    s = tx.Scene()
    set_sky(s, 0.0)
    yield 0.2, "Raising the hill"
    s.add_ground(90, (0.34, 0.4, 0.25), cells=36, rough=0.12, seed=seed, height=hill)
    ground = s.bvh()

    def place(asset, variant, x, z, turn=None, size=1.0, sink=0.05):
        y = ground.ground(x, z) or 0.0
        m = scene.translate(x, y - sink, z) @ scene.rotate_y(rng.uniform(0, 360) if turn is None else turn)
        return s.add(procgen.Static(procgen.build(asset, variant, seed=rng.randrange(1000))), m @ scene.scale(size))

    yield 0.35, "Standing the ruin up"
    for k in range(10):                       # a broken ring of columns on the summit
        a = k / 10 * math.tau
        if k in (3, 7):
            continue
        place("desert/ruin", "column" if k % 3 else "broken_column", 6.5 * math.cos(a), 6.5 * math.sin(a),
              turn=-math.degrees(a))
    place("desert/ruin", "obelisk", 0.0, 0.0, turn=20)
    for a in (0.9, 3.9):
        place("desert/ruin", "wall", 9.5 * math.cos(a), 9.5 * math.sin(a), turn=-math.degrees(a) + 90)
    place("desert/ruin", "steps", 0.0, 10.5, turn=0)
    yield 0.55, "Setting the beacons"
    beacons = []
    for k in range(BEACONS):
        a = (k + 0.5) / BEACONS * math.tau + rng.uniform(-0.2, 0.2)
        r = rng.uniform(11.0, 19.0)
        x, z = r * math.cos(a), r * math.sin(a)
        place("dungeon/prop", "brazier", x, z, turn=0, size=1.4, sink=0.0)
        y = ground.ground(x, z) or 0.0
        beacons.append({"pos": np.array([x, y, z], np.float32), "lit": False, "kindle": 0.0})
    yield 0.7, "Growing the woods"
    for _ in range(26):
        a, r = rng.uniform(0, math.tau), rng.uniform(24, 40)
        place("forest/tree", rng.choice(["pine", "spruce", "oak", "birch"]), r * math.cos(a), r * math.sin(a),
              size=rng.uniform(1.0, 1.5))
    for _ in range(14):
        a, r = rng.uniform(0, math.tau), rng.uniform(8, 30)
        place("forest/rock", rng.choice(["boulder", "mossy", "standing_stone", "slab"]), r * math.cos(a),
              r * math.sin(a), size=rng.uniform(0.8, 1.6), sink=0.15)
    yield 0.85, "Waking the gloamwisps"
    gpu["wisp"] = procgen.Rig(procgen.build("creatures/undead", "ghost", seed=seed))
    gpu["flame"] = scene.Mesh.sphere(1.0, 8, 5)
    start = np.array([0.0, 0.0, 8.5], np.float32)
    start[1] = ground.ground(start[0], start[2]) or 0.0
    game.clear()
    feet.reset()
    game.update(state="play", scene=s, beacons=beacons, wisps=[], pos=start, yaw=0.0, pitch=-4.0, bob=0.0,
                embers=HARD[settings["hard"]][0],
                flare=0.0, flash=0.0, hurt=0.0, time=0.0, spawn=4.0, dawn=0.0, msg="", msg_t=0.0,
                seed=seed, splatter=new_splatter(s), fx=procgen.Effects(),
                ward=shields.Shield.spell(WARD, duration=8.0, cooldown=14.0, radii=(0.9, 1.2, 0.9), centre=(0, 1, 0)))
    feet.way.at(start, (0.0, 0.0, -1.0), open_ground)         # (back to the hub, if this was opened from there)
    say("Kindle the six beacons before the gloom comes up the hill")
    yield 1.0, "Ready"


def new_splatter(s):
    return tx.Splatter(s, size=SIZES[settings["size"]], eye_size=40, outlines=settings["outlines"],
                       eye=settings["eye"], faces_per_frame=2)


def say(text, t=3.0):
    game["msg"], game["msg_t"] = text, t


# --------------------------------------------------------------------------- one step of the game

def lit_lights():
    return [(b["pos"] + (0, 1.6, 0), FIRE, 9.0) for b in game["beacons"] if b["lit"]]


def kindle(b):
    """Lights a beacon: its light goes into the scene (and so into the probes)."""
    b["lit"], b["kindle"] = True, KINDLE
    s = game["scene"]
    s.lights.points = lit_lights()
    lit = sum(x["lit"] for x in game["beacons"])
    procgen.play("fireball", 0.7, 0.8, at=b["pos"], camera=cam)
    rumble.play("strike")
    CUPS.unlock("spark")
    if lit == BEACONS:
        game["state"], game["dawn"] = "dawn", 0.0
        procgen.play("level_up", 0.8)
        CUPS.unlock("dawn")
        CUPS.add("vigils")
        if game["embers"] == HARD[settings["hard"]][0]:
            CUPS.unlock("embers")
        if not game.get("flares"):
            CUPS.unlock("dark")
        say("The last beacon catches. Dawn breaks over Cinderhill.", 6)
    else:
        say(f"A beacon burns: {lit} of {BEACONS}")


def flare():
    """Drives off every wisp near you; then it needs FLARE_COOL seconds."""
    if game["flare"] > 0:
        return 0
    near = [w for w in game["wisps"] if np.linalg.norm(w["pos"] - game["pos"]) < FLARE_RANGE]
    game["wisps"] = [w for w in game["wisps"] if not any(w is n for n in near)]
    game["flare"], game["flash"] = FLARE_COOL, 0.3
    procgen.play("spell_cast", 0.8, 1.2)
    game["flares"] = game.get("flares", 0) + 1
    rumble.play("shot")
    if len(near) >= 3:
        CUPS.unlock("three")
    say(f"Your flare scatters {len(near)} wisp{'s' if len(near) != 1 else ''}" if near else "A flare into the dark")
    return len(near)


def raise_ward():
    """Raises the ward round you, if it's ready; True when it went up."""
    ward = game["ward"]
    if ward.cast():
        say("A ward rises round you")
        return True
    say("The ward is up" if ward.up else f"The ward returns in {ward.cooldown_left:.0f} s")
    return False


def spawn_wisp(pos=None):
    if pos is None:
        a = random.uniform(0, math.tau)
        pos = game["pos"] + np.array([math.cos(a) * 26, 0, math.sin(a) * 26], np.float32)
    p = np.array(pos, np.float32)
    p[1] = (game["scene"].bvh().ground(p[0], p[2], top=p[1] + 2.0, depth=40.0) or p[1]) + 0.4   # under, not on top
    w = {"pos": p, "phase": random.uniform(0, 6.3), "yaw": 0.0}
    game["wisps"].append(w)
    return w


def solid():
    """The hill and all that's on it, for hands to climb: (corners, triangles)."""
    points = game["scene"].bvh().tris.reshape(-1, 3)
    return points, np.arange(len(points)).reshape(-1, 3)


def under(p):
    """How high the ground is there, or what's on it."""
    return game["scene"].bvh().ground(p[0], p[2], top=p[1] + 0.45, depth=6.0)


def open_ground(p):
    """How high the ground is there, or None if there's stone or a tree within reach."""
    bvh, p = game["scene"].bvh(), np.array(p, np.float32)
    for k in range(8):
        d = np.array([math.cos(k * math.pi / 4), 0.0, math.sin(k * math.pi / 4)], np.float32)
        for h in (0.7, 1.3):
            t, n = bvh.ray(p + (0, h, 0), d, 0.45)
            if t is not None and abs(n[1]) < 0.7:
                return None
    return bvh.ground(p[0], p[2], top=p[1] + 2.4, depth=8.0)


def move_player(step_vec):
    """Walks by step_vec, sliding along whatever the rays hit, and stands on the ground."""
    s, bvh = game, game["scene"].bvh()
    pos = s["pos"].copy()
    for _ in range(2):
        length = float(np.linalg.norm(step_vec))
        if length < 1e-6:
            break
        d = step_vec / length
        blocked = False
        for h in (0.5, 1.3):
            t, n = bvh.ray(pos + (0, h, 0), d, length + RADIUS)
            if t is not None and abs(n[1]) < 0.7:   # walls, not the slope underfoot
                n = np.array([n[0], 0.0, n[2]], np.float32)
                n /= max(float(np.linalg.norm(n)), 1e-6)
                step_vec = step_vec - n * float(np.dot(step_vec, n))
                blocked = True
                break
        if not blocked:
            break
    pos = pos + step_vec
    y = bvh.ground(pos[0], pos[2], top=pos[1] + 0.8, depth=6.0)
    if y is not None:
        pos[1] = y
    if math.hypot(pos[0], pos[2]) < 42:
        s["pos"] = pos


def step(dt):
    s = game
    s["time"] += dt
    s["msg_t"] -= dt
    s["flare"] = max(0.0, s["flare"] - dt)
    s["flash"] = max(0.0, s["flash"] - dt)
    s["hurt"] = max(0.0, s["hurt"] - dt)
    dx, dy = ctl.look(look)
    s["yaw"] -= dx / pad.scale * 0.3
    s["pitch"] = max(-70.0, min(70.0, s["pitch"] - dy / pad.scale * 0.3))
    s["yaw"] += (("q" in keys) - ("e" in keys)) * 120 * dt
    mx, my = move.value
    mx += ("d" in keys or "right" in keys) - ("a" in keys or "left" in keys)
    my += ("s" in keys or "down" in keys) - ("w" in keys or "up" in keys)
    yaw = math.radians(s["yaw"])
    fwd, right = np.array([-math.sin(yaw), 0, -math.cos(yaw)]), np.array([math.cos(yaw), 0, -math.sin(yaw)])
    speed = SPEED * min(1.0, math.hypot(mx, my)) * posture.keys(view, ctl, dt, tap=low_btn.pressed)
    want = scene.normalize(fwd * -my + right * mx) * speed if speed > 0 else np.zeros(3)
    at = feet.step(dt, s["pos"], fwd, want, ctl.jump(jump_btn), under)      # (and up what a hand has hold of, in VR)
    if feet.jumped or feet.landed:
        procgen.play("footstep_grass", 0.25 if feet.jumped else 0.5, 1.3 if feet.jumped else 0.8)
    if at is not None:
        s["pos"] = at.astype(np.float32)
    elif speed > 0:
        move_player((want * dt).astype(np.float32))
        s["bob"] += dt * speed * 2.2
    if flare_btn.pressed or ctl.tap(1) or not ctl.mouse and ctl.tap("space"):
        flare()
    ward = s["ward"]
    if ward_btn.pressed or ctl.tap(2, "r"):
        raise_ward()
    ward.step(dt)
    bubbles.step(dt)
    bubbles.react(ward, scene.translate(*s["pos"]), s["fx"])
    s["fx"].step(dt)
    hums.update([(id(w), "amb_wind", w, 0.7, 1.9) for w in s["wisps"]] +
                [(id(b), "amb_fire", b["pos"] + (0, 1.6, 0), 0.9, 1.0) for b in s["beacons"] if b["lit"]], dt)
    # kindling: stand by a cold beacon
    for b in s["beacons"]:
        if b["lit"]:
            continue
        if np.linalg.norm((b["pos"] - s["pos"])[[0, 2]]) < 2.2:
            b["kindle"] += dt
            if b["kindle"] >= KINDLE:
                kindle(b)
        else:
            b["kindle"] = max(0.0, b["kindle"] - dt)
    # wisps come up the hill, faster as more beacons burn; lit beacons push them back
    lit = sum(b["lit"] for b in s["beacons"])
    _, swift, gaps = HARD[settings["hard"]]
    s["spawn"] -= dt
    if s["spawn"] <= 0 and len(s["wisps"]) < 3 + lit:
        spawn_wisp()
        s["spawn"] = max(2.0, 6.0 - lit * 0.7) * gaps
    bvh = s["scene"].bvh()
    for w in list(s["wisps"]):
        to = s["pos"] + (0, 1.0, 0) - w["pos"]
        dist = float(np.linalg.norm(to))
        pace = (1.6 + 0.25 * lit) * swift
        w["pos"] = w["pos"] + to / max(dist, 1e-6) * pace * dt
        w["yaw"] = math.degrees(math.atan2(to[0], to[2]))
        for b in s["beacons"]:
            if b["lit"]:
                away = (w["pos"] - b["pos"])[[0, 2]]
                r = float(np.linalg.norm(away))
                if r < SAFE:
                    push = away / max(r, 1e-6) * (SAFE - r)
                    w["pos"][0] += push[0]
                    w["pos"][2] += push[1]
        floor = bvh.ground(w["pos"][0], w["pos"][2], top=w["pos"][1] + 3.0, depth=10.0)
        if floor is not None:
            w["pos"][1] = max(w["pos"][1], floor + 0.3)
        if ward.up and dist < 1.25:      # it breaks on the ward; what the ward can't hold gets through
            s["wisps"] = [x for x in s["wisps"] if x is not w]
            CUPS.add("ward")
            rumble.play("block")
            if bubbles.strike(ward, scene.translate(*s["pos"]), WISP_BLOW, w["pos"]) <= 0:
                say("A wisp breaks on your ward" if ward.up else "A wisp breaks your ward")
                continue
            dist = 0.0
        if dist < 1.0:
            s["wisps"] = [x for x in s["wisps"] if x is not w]
            s["embers"] -= 1
            s["hurt"] = 0.6
            procgen.play("hurt", 0.8, 0.8)
            rumble.play("hurt")
            say("A wisp's touch: an ember goes out" if s["embers"] > 0 else "Your last ember goes out")
    if s["embers"] <= 0:
        prizes.death(gone_out, relit)


def gone_out():
    game["state"] = "lost"
    procgen.play("death_cry", 0.8, 0.7)
    rumble.play("fail")


def relit():
    # bought back with a nickel (andopy_gui.prizes): the last embers, and nobody near them
    game["embers"], game["wisps"] = 3, []


def step_dawn(dt):
    """After the last beacon: the sky turns to dawn in steps (each one captures the probes again)."""
    s = game
    s["time"] += dt
    s["msg_t"] -= dt
    s["dawn"] = min(1.0, s["dawn"] + dt / 4.0)
    s["ward"].step(dt)
    bubbles.step(dt)
    s["fx"].step(dt)
    k = round(s["dawn"] * 4) / 4
    if k != s.get("dawn_step"):
        s["dawn_step"] = k
        set_sky(s["scene"], k)
    for w in s["wisps"]:
        w["pos"][1] += dt * 2.5                    # the wisps rise away with the light, and are gone
    if s["dawn"] >= 0.75:
        s["wisps"] = []
    if s["dawn"] >= 1.0 and not s["wisps"]:
        s["state"] = "won"


# --------------------------------------------------------------------------- drawing

def draw_world(f):
    s = game
    eye = s["pos"] + (0, EYE + feet.lift - posture.sink(view) + math.sin(s["bob"]) * 0.04, 0)
    yaw, pitch = math.radians(s["yaw"]), math.radians(s["pitch"])
    cam.position = eye.astype(np.float32)
    cam.target = eye + np.array([-math.sin(yaw) * math.cos(pitch), math.sin(pitch),
                                 -math.cos(yaw) * math.cos(pitch)])
    sp = s["splatter"]
    sp.render(cam, f)
    # actors: flames on the lit beacons, and the wisps (blocky, like the splats, unless set smooth)
    r = sp.actor_renderer()
    r.begin(cam, f)
    for b in s["beacons"]:
        if b["lit"]:
            k = 0.28 + 0.05 * math.sin(s["time"] * 9 + b["pos"][0])
            r.draw(gpu["flame"], scene.translate(*(b["pos"] + (0, 1.55, 0))) @ scene.scale(k, k * 1.6, k), None,
                   (1.0, 0.62, 0.22), glow=1.0)
    r.end()
    scale = settings["pixel"] + 1
    if s["wisps"]:
        if scale > 1:
            with sp.pixelated(cam, f, scale) as r:
                draw_wisps(r)
        else:
            r.begin(cam, f)
            draw_wisps(r)
            r.end()
    feet.way.draw(cam, f, 0.5)                             # (back to the hub, if this was opened from there)
    # the ward round you (you stand inside it), and the flares where wisps break on it
    r.begin(cam, f)
    bubbles.draw(r, s["ward"], scene.translate(*s["pos"]), visible=0.14)
    s["fx"].draw(r)
    r.end()


def draw_wisps(r):
    for w in game["wisps"]:
        bob = 0.15 * math.sin(game["time"] * 2.5 + w["phase"])
        m = procgen.yaw_matrix(w["pos"][0], w["pos"][1] + bob, w["pos"][2], w["yaw"], 0.75)
        gpu["wisp"].draw(r, m, clip="idle", time=game["time"] + w["phase"], tint=(0.55, 0.5, 0.95, 1))


def hud(f):
    s = game
    w, h = f.width, f.height
    dl = pause.draw_list()
    if s["hurt"] > 0:
        dl.add_rect_filled((0, 0), (w, h), imgui.color_u32(0.35, 0.1, 0.5, s["hurt"] * 0.6))
    if s["flash"] > 0:
        dl.add_rect_filled((0, 0), (w, h), imgui.color_u32(1.0, 0.8, 0.5, s["flash"]))
    for b in s["beacons"]:
        if not b["lit"]:
            far = float(np.linalg.norm(b["pos"] - s["pos"]))
            hudkit.marker(dl, cam, f, b["pos"] + (0, 1.6, 0), "BEACON", (255, 170, 80), far)
    ready, ward = s["flare"] <= 0, s["ward"]
    if ctl.touch:
        ward_label = "WARD" if ward.ready else ("UP" if ward.up else f"{ward.cooldown_left:.0f}s")
        for btn, label, on, col in ((flare_btn, "FLARE", ready, (1, 0.7, 0.3)),
                                    (ward_btn, ward_label, ward.ready, (0.45, 0.7, 1.0)),
                                    (low_btn, "UP" if posture.crouched(view) else "CROUCH", True, (1.0, 1.0, 1.0)),
                                    (jump_btn, "JUMP", True, (1.0, 1.0, 1.0))):
            x0, y0, x1, y1 = btn.rect()
            dl.add_circle_filled(((x0 + x1) / 2, (y0 + y1) / 2), min(x1 - x0, y1 - y0) * 0.35,
                                 imgui.color_u32(*col, (0.3 if btn.held else 0.18) if on else 0.06))
            dl.add_text(((x0 + x1) / 2 - 3.5 * len(label), (y0 + y1) / 2 - 7),
                        imgui.color_u32(1, 1, 1, 0.85 if on else 0.35), label)
    else:
        dl.add_text((w / 2 - 60, h - 30), imgui.color_u32(1, 0.8, 0.5, 0.85 if ready else 0.35), "CLICK: FLARE")
    imgui.set_next_window_pos((10, 10))
    imgui.set_next_window_bg_alpha(0.45)
    imgui.begin("status", None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.always_auto_resize
                | imgui.WindowFlags_.no_inputs)
    lit = sum(b["lit"] for b in s["beacons"])
    imgui.text(f"Beacons {lit}/{BEACONS}   Embers {'*' * max(0, s['embers'])}   Wisps {len(s['wisps'])}")
    imgui.text("Flare ready" if ready else f"Flare in {s['flare']:.0f}s")
    if ward.up:
        imgui.text(f"Ward {int(ward.value)}   {ward.left:.0f} s")
    else:
        imgui.text("Ward ready" + ("" if ctl.touch else f" ({ctl.prompt('@ward', 'R')})") if ward.ready
                   else f"Ward in {ward.cooldown_left:.0f} s")
    for b in s["beacons"]:
        if not b["lit"] and b["kindle"] > 0:
            imgui.progress_bar(b["kindle"] / KINDLE, (200, 0), "kindling")
    if s["msg_t"] > 0:
        imgui.text(s["msg"])
    st = s["splatter"].stats
    imgui.text_disabled(f"{st['grid'] + st['eye']} texel splats")
    imgui.end()


def centred_window(f, title, width=380):
    imgui.set_next_window_pos((f.width / 2, f.height / 2), imgui.Cond_.always, (0.5, 0.5))
    imgui.set_next_window_size((width, 0))
    imgui.begin(title, None, imgui.WindowFlags_.no_collapse | imgui.WindowFlags_.no_move
                | imgui.WindowFlags_.no_resize)


def options():
    controls.option(ctl)
    for k, name in enumerate(HARD):
        if k:
            imgui.same_line()
        if imgui.radio_button(name, settings["hard"] == name):
            settings["hard"] = name
    _, settings["size"] = imgui.combo("pixel size", settings["size"], ["large (96)", "medium (128)", "fine (192)",
                                                                    "finer (256, PC)", "finest (384, PC)"])
    _, settings["outlines"] = imgui.checkbox("outlines", settings["outlines"])
    _, settings["eye"] = imgui.checkbox("eye probe (fills gaps)", settings["eye"])
    _, settings["pixel"] = imgui.combo("wisps", settings["pixel"], PIXEL)


def begin(seed=None):
    """Starts a vigil (through the loading screen)."""
    if "splatter" in game:
        game["splatter"].delete()         # its probes, buffers and shaders
    game.clear()
    game.update(state="loading", seed=settings["seed"] if seed is None else seed)


def to_menu():
    game["splatter"].delete()
    game.clear()
    game["state"] = "menu"


def draw(f):
    dt = min(f.dt, 0.05)
    state = game["state"]
    ctl.update(playing=state == "play" and not pause.on)
    if state == "loading":
        if "loader" not in game:
            game["loader"] = procgen.Loader(build(game["seed"]), "Climbing Cinderhill")
        loader = game["loader"]   # held here: the build replaces game's contents (loader too) as play starts
        if not loader.run() and game["state"] == "loading":
            loader.screen(f, ui, (0.08, 0.06, 0.1, 1), "Cinderhill Vigil")
            ctl.end_frame()
            return
        state = game["state"]
    if state == "play" and not pause.step():
        step(dt)
    elif state == "dawn":
        step_dawn(dt)
    else:
        hums.stop()
    if state in ("play", "dawn", "won", "lost"):
        draw_world(f)
    else:
        scene.clear((0.1, 0.08, 0.14, 1))
    ui.new_frame(f)
    if state in ("play", "dawn"):
        hud(f)
    if state == "play" and pause.window(f) == "leave":
        to_menu()
    elif state == "menu":
        centred_window(f, "Cinderhill Vigil")
        imgui.text_wrapped("Dusk on Cinderhill. Kindle its six old beacons before the gloamwisps reach you: "
                           "stand by one to light it. A lit beacon keeps the wisps away; FLARE scatters the "
                           "ones around you, and WARD (R, or the middle button) raises a bubble the wisps break on.")
        imgui.text_wrapped("Drawn with texel splatting: the pixels belong to the world, not the screen.")
        options()
        _, settings["seed"] = imgui.input_int("seed", settings["seed"])
        CUPS.menu()
        go = imgui.button("Begin the vigil", (-1, 48))
        imgui.set_item_default_focus()        # (what a gamepad's A presses first)
        if go:
            begin()
        imgui.end()
    elif state in ("won", "lost"):
        centred_window(f, "Dawn" if state == "won" else "The gloom")
        lit = sum(b["lit"] for b in game["beacons"])
        imgui.text_wrapped("Every beacon burns and the wisps fade with the morning." if state == "won" else
                           f"The wisps took your last ember with {lit} of {BEACONS} beacons alight.")
        options()
        if imgui.button("Again", (-1, 48)):
            settings["seed"] = game["seed"] + (state == "won")
            begin()
        if imgui.button("Menu", (-1, 40)):
            to_menu()
        imgui.end()
    ctl.hint(f)
    ui.render()
    ctl.end_frame()


gl.run(view, draw)
