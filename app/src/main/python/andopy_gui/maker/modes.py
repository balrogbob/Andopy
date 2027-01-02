"""How a maker game is played: its controls, camera and HUD buttons, one class per project mode.

    first_person   FirstPerson: move with the left thumb (WASD), look with the right (mouse drag, Q/E),
                   FIRE (space) attacks, USE (F) talks, opens and picks up, JUMP (C) jumps; in a headset
                   a squeezed grip holds on to whatever juts out, and climbs (andopy_gui.afoot)
    third_person   ThirdPerson: the same, with the camera behind your character
    commander      Commander: a camera over the battlefield; tap units to select them, the ground to move
                   them and a foe to attack it; drag to scroll, pinch (mouse wheel) to zoom; train units
                   at your base

With keyboard and mouse (andopy_gui.controls, the title screen's choice) the on-screen thumbs go: first and third
person lock the mouse while playing (it looks; left button attacks, right button uses; Esc frees it), and
the commander selects with the left button and orders with the right.

A mode makes its touch regions when the game starts and removes them in leave(), so the editor's own
controls come back when play stops.
"""

import math
import random

import numpy as np

from andopy_gui import afoot, belt, blows, carried, handling, imgui, physics, posture, procgen, scene, vr


def _np(v):
    return np.array(v, dtype=np.float32)


def forward(heading, pitch=0.0):
    h, p = math.radians(heading), math.radians(pitch)
    return _np((math.sin(h) * math.cos(p), math.sin(p), math.cos(h) * math.cos(p)))


def right_of(heading):
    h = math.radians(heading)
    return _np((-math.cos(h), 0.0, math.sin(h)))


class Mode:
    help = ""
    pad = {}                 # what a gamepad's buttons do (andopy_gui.gamepad), beside its sticks
    pad_pointer = False      # a gamepad moves a pointer
    mouse_help = ""          # the title screen's help with keyboard and mouse controls ("" for help)
    locks_mouse = False      # keyboard and mouse: the mouse is locked while playing, and is the look

    def __init__(self, game):
        self.game = game
        self.owners = []

    def own(self, region):
        self.owners.append(region)
        return region

    def enter_level(self):
        pass

    def step(self, dt):
        pass

    def place_camera(self, f):
        pass

    def draw(self, r):
        pass

    def draw_overlay(self, r):
        pass

    def hud(self, f, dl):
        pass

    def weapon_changed(self):
        """The player took up another loot weapon (maker.loot)."""

    def reloading(self):
        """The player's weapon is reloading."""

    def leave(self):
        for o in self.owners:
            self.game.pad.remove(o)
        self.owners = []

    def button(self, dl, btn, label):
        if not self.game.keys.touch:           # keyboard and mouse: no on-screen thumbs
            return
        x0, y0, x1, y1 = btn.rect()
        dl.add_circle_filled(((x0 + x1) / 2, (y0 + y1) / 2), min(x1 - x0, y1 - y0) * 0.35,
                             imgui.color_u32(1, 1, 1, 0.25 if btn.held else 0.12))
        dl.add_text(((x0 + x1) / 2 - 4 * len(label), (y0 + y1) / 2 - 7), imgui.color_u32(1, 1, 1, 0.8), label)

    def push_out(self, pos, radius=0.35):
        """pos moved out of solid entities (props, NPCs, foes)."""
        for e in self.game.entities:
            if e.solid and e.alive and e.visible:
                v = pos - e.pos
                d = float(math.hypot(v[0], v[2]))
                r = radius + getattr(e, "bulk", 0.45 * e.scale)
                if 1e-4 < d < r:
                    moved = self.game.level.walk(pos, _np((v[0] / d * (r - d), 0, v[2] / d * (r - d))))
                    pos = moved
        return pos


class Walker(Mode):
    """What first and third person share: a stick to move, a drag to look, FIRE and USE (with keyboard and mouse:
    WASD, the locked mouse, the left button and the right)."""
    camera_relative = False
    locks_mouse = True
    jumps = False
    pace = 1.0                                           # how much of their speed they walk at (crouched, half)
    pad = {"rt": ("@fire", "Attack"), "a": ("@use", "Use"), "x": ("r", "Reload"), "b": ("@ward|g", "Ward"),
           "y": ("b", "Bag"), "lb": ("wheel_up", ""), "rb": ("wheel_down", ""), "select": ("m", "Map"),
           "start": ("Escape", ""), "up": ("i", "Skills"), "down": ("g", "Build"), "left": ("t", ""),
           "right": ("x", "")}

    def __init__(self, game):
        super().__init__(game)
        pad = game.pad
        self.fire = self.own(pad.button((0.8, 0.6, 1, 1), name="fire"))
        self.use_btn = self.own(pad.button((0.8, 0.35, 1, 0.58), name="use"))
        self.move = self.own(pad.stick((0, 0.3, 0.45, 1), radius=70))
        self.ward_btn = self.own(pad.button((0.62, 0.72, 0.8, 1), name="ward")) if game.player.ward else None
        self.look = self.own(pad.drag((0.45, 0.12, 1, 1)))
        self.cool, self.bob, self.step_t, self.moving = 0.0, 0.0, 0.0, 0.0
        self.swing = 0.0

    def stick(self):
        k = self.game.keys
        mx, my = self.move.value
        mx += k.any("d", "right") - k.any("a", "left")
        my += k.any("s", "down") - k.any("w", "up")
        return mx, my

    def walk(self, heading, dt):
        g, p = self.game, self.game.player
        mx, my = self.stick()
        push = min(1.0, math.hypot(mx, my))
        if g.climate is not None:
            drag, grip = g.climate.footing(p.pos)
        else:                                  # swimming in a block world, through its ice
            drag, grip = (0.4, 1.0) if g.level.swimming(p.pos) else (1.0, 1.0)
        want, d = np.zeros(3, dtype=np.float32), None
        if push >= 0.1:
            v = forward(heading) * -my + right_of(heading) * mx
            d = v / float(np.linalg.norm(v))
            speed = float(g.project.player.get("speed", 4.5)) * push * drag * carried.pace() * self.pace
            want = (d * speed * (1.3 if grip < 0.3 else 1.0)).astype(np.float32)   # ice: faster once going
        p.vel = (g.climate.slide(p.vel, want, grip, dt) if g.climate is not None else want).astype(np.float32)
        moved = float(np.linalg.norm(p.vel))
        if moved < 0.05:
            p.vel[:] = 0.0
            self.moving = 0.0
            return d
        before = p.pos
        p.pos = self.push_out(g.level.walk(p.pos, p.vel * dt))
        if float(np.linalg.norm(p.pos[[0, 2]] - before[[0, 2]])) < moved * dt * 0.3:
            p.vel[:] = 0.0                              # slid into a wall: stop
        self.moving = moved if d is not None else 0.0
        self.bob += dt * self.moving * 2.2
        self.step_t += dt * self.moving
        if self.step_t > 2.2:
            self.step_t = 0.0
            spot = g.climate.at(p.pos) if g.climate is not None else None
            if spot is not None and spot.depth > 0.03:
                g.play("footstep_gravel", 0.35, random.uniform(0.7, 0.8))      # a crunch in the snow
            else:
                g.play("footstep_grass" if g.level.outdoor else "footstep_stone", 0.3 * p.quiet,
                       random.uniform(0.9, 1.1))
        return d

    def actions(self, dt):
        g, k = self.game, self.game.keys
        works = getattr(g, "works", None)
        if works is not None and works.building:     # builder mode: FIRE places (maker.factory)
            self.swing = 0.0
            works.controls(self, dt)
            if self.use_btn.pressed or k.tap("f", 3):
                g.use()
            return
        if works is not None and works.riding is not None:   # aboard a cart: FIRE sets it off again
            self.swing = 0.0
            works.ride_controls(self, dt)
            if self.use_btn.pressed or k.tap("f", 3):
                g.use()
            return
        ward = g.player.ward
        if ward is not None and ((self.ward_btn is not None and self.ward_btn.pressed) or k.tap("g", 2)) \
                and not ward.cast():
            g.say("The ward is up" if ward.up else f"The ward returns in {ward.cooldown_left:.0f} s")
        a = g.project.player["attack"]
        self.cool -= dt
        self.swing = max(0.0, self.swing - dt)
        space = ("space", ) if not (self.jumps and k.mouse) else ()      # (with the mouse, it jumps)
        fire = self.fire.held or k.any(1, *space) or k.tap(1, *space)
        if not self.brought(dt, fire) and self.cool <= 0 and self.pulled(fire):
            self.cool = g.attack_cooldown(float(a.get("rate", 0.5)))
            self.swing = 0.5
            self.attacked()
            g.attack()
        if self.use_btn.pressed or k.tap("f", 3):
            g.use()

    def brought(self, dt, fire):
        """Whether something from the hub's bag is in the hand, and does what the trigger says."""
        return False

    def guard(self, by):
        """How much of a blow of theirs gets through."""
        return 1.0

    def stops(self, was, now):
        """Whether what the player holds stops a shot that went from was to now: "parry", "block" or None."""
        return None

    def pulled(self, fire):
        """Whether there's an attack, for a trigger that is or isn't pulled."""
        return fire

    def attacked(self):
        pass

    def pose(self):
        """(clip, time) of the player's figure."""
        from andopy_gui.maker import activities
        job = activities.job_clip(self.game)
        if not self.game.player.alive:
            return "die", 3.0
        if job is not None:       # at work: mining, hoeing, milking... (the figure's work clips)
            return job
        if self.swing > 0:
            return "attack", 0.5 - self.swing
        if self.moving > 0:
            return ("run" if self.moving > 3.5 else "walk"), self.bob / 2.2
        return "idle", self.game.time

    def hud(self, f, dl):
        w = self.game.player.weapon
        shoots = w["role"] != "melee" if w is not None else self.game.project.player["attack"].get("kind") == "bolt"
        self.button(dl, self.fire, "FIRE" if shoots else "HIT")
        self.button(dl, self.use_btn, "USE")
        ward = self.game.player.ward
        if self.ward_btn is not None:
            self.button(dl, self.ward_btn, "WARD" if ward.ready else ("UP" if ward.up else
                                                                      f"{ward.cooldown_left:.0f}s"))


class FirstPerson(Walker):
    jumps = True
    pad = dict(Walker.pad, a=("c", "Jump"), x=("@use", "Use"), rs=("r", "Reload"), ls=("z", "Crouch"))
    help = ("Left thumb: move. Right thumb: look. FIRE attacks, USE talks, opens and picks up, JUMP jumps, "
            "CROUCH goes down and gets up. "
            "Keys: WASD or arrows, Q/E to turn (or drag with the mouse), space to attack, F to use, C to jump, "
            "Ctrl or Z to crouch. "
            "If the game gives you a ward, WARD (G) raises it.")
    mouse_help = ("WASD or the arrows move; the mouse looks. Left click attacks, right click (or F) talks, opens "
                  "and picks up, space (or C) jumps, Ctrl (held, or Z) crouches, the middle button (or G) raises a "
                  "ward if you have one. Esc frees the mouse; click to take it back.")

    def __init__(self, game):
        super().__init__(game)
        self.hands = None
        self.jump_btn = self.own(game.pad.button((0.62, 0.46, 0.8, 0.7), name="jump"))
        self.low_btn = self.own(game.pad.button((0.47, 0.8, 0.61, 1), name="crouch"))
        self.hop, self.climber, self.safe = afoot.Hop(), None, None
        self.belt, self.holsters, self.worn = None, belt.Holsters(), {}
        self.blade = None                                # and what's swung: a blows.Blows
        self.handled = None                              # what's worked by hand of the weapon: a handling.Works
        self.arms = carried.Arms(game.view, self.shot, foe=40.0, burst=self.burst)

    def enter_level(self):
        if self.game.player.weapon is not None and self.hands is None:
            self.weapon_changed()
        vm = self.game.project.player.get("viewmodel")
        if vm and self.hands is None:
            try:
                self.hands = procgen.Viewmodel(vm["asset"], vm.get("variant"), seed=2)
                self.hands.play("draw")
            except Exception:  # noqa: BLE001  no weapon in hand, then
                self.hands = None

    def _foes(self):
        from andopy_gui.maker import loot
        for e in loot.foes(self.game):
            yield e, e.pos + _np((0, 0.9 * e.scale, 0)), 0.7 * e.scale

    def _wall(self, p):
        lv = self.game.level
        y = lv.grid.height_at(float(p[0]), float(p[2]), float(p[1]))
        return y is None or p[1] < y or not lv.can_stand(_np((p[0], y, p[2])))

    def shot(self, at, way, far, harm):
        """Something from the hub's bag flies: how far off it hits, or None."""
        world = self.game.things.world
        if world is None:
            d, foe = carried.first(at, way, far, self._wall, self._foes(), 0.25)
        else:                                            # (a hand may be nearer a wall than anybody could stand)
            on = world.ray(at, way, far, physics.THINGS)
            d, foe = carried.first(at, way, far if on is None else on[1], lambda p: False, self._foes(), 0.25)
            d = on[1] if on is not None and foe is None else d
        if foe is not None:
            self.game.harm(foe, harm, self.game.player)
            self.game.effect("sparks", at + way * d, 0.9, color=(1.0, 0.8, 0.5, 1.0))
        return d

    def burst(self, at, reach, harm):
        """And a grenade goes off."""
        self.game.effect("explosion", at, reach * 0.6)
        self.game.rumble("explosion")
        for foe, middle, _ in list(self._foes()):
            d = float(np.linalg.norm(middle - at))
            if d < reach and self._open(at, foe, middle):
                self.game.harm(foe, harm * (1.0 - 0.6 * d / reach), self.game.player)

    def _open(self, at, foe, middle):
        """Whether there's no wall between something that goes off and a foe."""
        lv, world = self.game.level, self.game.things.world
        if world is not None:
            v = middle - at
            return world.ray(at, v, float(np.linalg.norm(v)), physics.THINGS) is None
        y = lv.grid.height_at(float(at[0]), float(at[2]), float(at[1]))
        return lv.clear_line(_np((at[0], foe.pos[1] if y is None else y, at[2])), foe.pos)

    def brought(self, dt, fire):
        g, p = self.game, self.game.player
        if not carried.active():
            return False
        full = sorted(e.max_health for e in g.entities if e.kind == "enemy")
        if full:                                             # (an ordinary foe's, here)
            self.arms.foe = float(full[len(full) // 2])
        return self.arms.step(dt, p.pos + _np((0, 1.6 + p.lift, 0)) + p.head, forward(p.yaw, p.pitch), fire)

    def weapon_changed(self):
        self.arms.away()
        w = self.game.player.weapon
        try:
            self.hands = procgen.Viewmodel("fps/gear", w["role"], seed=w["seed"], **w["params"])
            self.hands.play("draw")
        except Exception:  # noqa: BLE001  keep the old hands, then
            pass

    def reloading(self):
        if self.hands is not None:
            self.hands.play("reload")

    def work(self):
        """In a headset a gun's slide is pulled, and a bow drawn, by hand."""
        g, p = self.game, self.game.player
        w = self.handled = handling.of(g.view) if p.weapon is not None and self.hands is not None else None
        if w is not None and self.arms.out is None:
            w.hold(self.hands, 0 if p.reload_t > 0 or w.bow and self.cool > 0 else p.ammo)
            w.tell(lambda words: g.say(words, 4.0))

    def swung(self):
        """In a headset a blade hits what it's swung through."""
        from andopy_gui.maker import loot
        g, p = self.game, self.game.player
        b, w, a = blows.of(g.view), p.weapon, g.project.player["attack"]
        self.blade = None
        melee = w["role"] == "melee" if w is not None else a.get("kind") == "melee"
        if b is None or not melee or self.hands is None or self.arms.out is not None or not p.alive:
            return
        b.hold(self.hands, rate=1.0 / max(0.1, g.attack_cooldown(float(a.get("rate", 0.5)))))
        self.blade = b
        foes = [(e, e.pos, 0.35 * e.scale if e.kind == "enemy" else e.radius, 1.8 * e.scale) for e in loot.foes(g)]
        for e, place, power in b.hits(foes):
            g.effect("sparks", place, 0.4)
            if w is not None:
                loot.strike(g, e, power)
            else:
                g.struck(e, power)
        if g.digging is not None:
            g.digging.swung(b)

    def guard(self, by):
        """A blow of theirs lands: how much of it gets through (andopy_gui.blows)."""
        if self.blade is None or not self.blade.on:
            return 1.0
        what = self.blade.guard(np.asarray(by.pos, dtype=np.float32) + (0, 1.2 * getattr(by, "scale", 1.0), 0))
        if what is not None:
            self.game.effect("sparks", self.blade.middle, 0.9 if what == "parry" else 0.5)
        if what == "parry" and hasattr(by, "reel"):
            by.reel(blows.REELS)
        return blows.LEFT[what]

    def stops(self, was, now):
        """Whether the blade's in the way of a shot that went from was to now: "parry", "block" or None."""
        return self.blade.stops(was, now) if self.blade is not None and self.blade.on else None

    def pulled(self, fire):
        w = self.handled
        if w is None or not w.on or self.game.player.reload_t > 0:
            return fire
        return w.loosed > 0 if w.bow else fire and w.ready()

    def attacked(self):
        if self.game.player.reload_t > 0:
            return
        if self.hands is not None:
            self.hands.play("cast" if "cast" in self.hands.rig.clips else "attack" if "attack" in
                            self.hands.rig.clips else "fire")

    def step(self, dt):
        g, p, k = self.game, self.game.player, self.game.keys
        dx, dy = k.look(self.look)
        p.yaw -= dx / g.pad.scale * 0.3
        p.pitch = max(-70.0, min(70.0, p.pitch - dy / g.pad.scale * 0.3))
        p.yaw += (k.any("q") - k.any("e")) * 120 * dt
        riding = g.works is not None and g.works.riding is not None
        self.pace = posture.keys(g.view, k, dt, not (riding or g.level.weightless or g.level.swimming(p.pos)),
                                 self.low_btn.pressed)
        p.head, p.quiet = posture.head(g.view).astype(np.float32), posture.quiet(g.view)
        jump = k.jump(self.jump_btn)
        self.wear()
        self.work()
        self.swung()
        if not self.climb(dt, jump):
            if jump and not riding and not g.level.swimming(p.pos) and self.hop.jump():
                g.play("footstep_grass" if g.level.outdoor else "footstep_stone", 0.25, 1.3)
            p.lift = self.hop.step(dt)
            if self.hop.landed:
                self.land(self.hop.fell)
            self.walk(p.yaw, dt)
            self._paddle(dt)
        self.actions(dt)
        if self.hands is not None:
            self.hands.update(dt, self.moving > 0)

    def wear(self):
        """In a headset the first weapons in the bag are in holsters, and there's a clip on the belt."""
        from andopy_gui.maker import loot
        g, p = self.game, self.game.player
        b = self.belt = belt.of(g.view)
        if b is None:
            return
        for e in b.events:
            if e[0] == "draw":
                self.holsters.swap(e[2], id(p.weapon) if p.weapon is not None else None)
                loot.equip(g, e[3].key)
            elif e[0] == "load":
                p.ammo, p.reload_t = p.weapon["stats"]["magazine"], 0.0
                if self.handled is not None:
                    self.handled.load()
                g.play("lever", 0.6, 1.5)
        guns = {id(w): w for w in p.bag}
        small = {k: w["role"] in ("pistol", "smg", "melee") for k, w in guns.items()}
        worn = {at: belt.Item(guns[k], guns[k]["name"], "gun") for at, k in self.holsters.lay(small).items()}
        bow = self.handled is not None and self.handled.bow
        if p.weapon is not None and p.weapon["stats"].get("magazine") and not bow:
            worn["pouch_2"] = belt.Item("clip", "Reload", "load")
        b.wear(**worn)

    def _worn(self, item):
        """A holstered weapon's model."""
        if item.kind != "gun":
            return None
        key = item.key["role"], item.key["seed"], item.key["rarity"]
        if key not in self.worn:
            m = dict(item.key["model"])
            self.worn[key] = procgen.Static(procgen.build(m["asset"], m.get("variant"), m.get("seed", 0),
                                                          **m.get("params", {})))
        return self.worn[key]

    def land(self, fell):
        g = self.game
        g.play("footstep_grass" if g.level.outdoor else "footstep_stone", min(0.8, 0.25 + 0.06 * fell), 0.8)

    def climb(self, dt, jump):
        """In a headset: up whatever a hand has hold of (andopy_gui.afoot). Whether it's this that moves the player."""
        g, p, world = self.game, self.game.player, self.game.things.world
        adrift = g.level.weightless
        if world is None or world.hands is None and not adrift:
            self.climber = None
            return False
        c = self.climber
        if c is None or c.world is not world:
            c = self.climber = afoot.Climber(world, self._floor, tall=1.6, gravity=0.0 if adrift else 9.8)
        mx, my = self.stick()
        want = (forward(p.yaw) * -my + right_of(p.yaw) * mx) * float(g.project.player.get("speed", 4.5))
        want /= max(1.0, math.hypot(mx, my))
        if not c.off:
            self.safe = p.pos.copy()
        free = [g.things.use_of(side) is None and not g.things.grasp.has(i)
                for i, side in enumerate(world.hands.sides)] if world.hands is not None else ()
        if adrift:                                       # (little jets, the way you look)
            want = (forward(p.yaw, p.pitch) * -my + right_of(p.yaw) * mx) * 1.6
            stage = vr.stage(g.view)
            look = forward(p.yaw, p.pitch)
            if world.hands is not None and stage is not None:
                look = -(stage.world.origin[:3, :3] @ stage.head.R)[:, 2]
            at = c.step(dt, p.pos + _np((0, p.lift, 0)), look, want, jump, free)
            if at is not None:
                self._drifted(c, at)
                return True
        else:
            at = c.step(dt, p.pos + _np((0, p.lift, 0)), forward(p.yaw), want, jump and c.off, free)
        if at is None:
            return False
        if at[1] < float(g.level.bounds[0][1]) - 4.0:    # (there was nothing under that)
            c.drop()
            at = self.safe
        self.hop = afoot.Hop()
        p.pos, p.lift, p.vel[:] = _np(at), 0.0, 0.0
        self.moving = float(np.linalg.norm(want)) if c.on else 0.0
        self.bob += dt * self.moving * 2.2
        if c.landed:
            self.land(c.landed)
        return True

    def _drifted(self, c, at):
        """Nothing weighs anything: where that has the player, who doesn't walk, but may bump into a wall."""
        g, p = self.game, self.game.player
        lo, hi = (np.asarray(b, float) for b in g.level.bounds[:2])
        if (at < lo - (6, 6, 6)).any() or (at > hi + (6, 12, 6)).any():      # (out of the level, and nothing to hold)
            c.drop()
            at = self.safe
        p.pos, p.lift, p.vel[:] = _np(at), 0.0, 0.0
        self.hop, self.moving = afoot.Hop(), 0.0
        if c.took or c.landed > 0.5:
            g.play("footstep_stone", min(0.6, 0.2 + 0.1 * c.landed), 0.7 if c.landed else 1.4)

    def _paddle(self, dt):
        """In a headset, in the water: arms that pull you along."""
        g, p, stage = self.game, self.game.player, vr.stage(self.game.view)
        if stage is None or not stage.world.want or not g.level.swimming(p.pos):
            self.arms_pull = None
            return
        a = self.arms_pull = self.arms_pull or afoot.Strokes()
        turn, top = stage.world.origin[:3, :3], g.level.liquid(float(p.pos[0]), float(p.pos[2]))[1]
        v = a.step(dt, stage.hands, turn, -(turn @ stage.head.R)[:, 2], lambda q: p.pos[1] + 1.6 + q[1] < top + 0.1)
        if a.pulled:
            g.play("swim_stroke", 0.4)
        if np.abs(v[[0, 2]]).max() > 0.02:
            p.pos = self.push_out(g.level.walk(p.pos, _np((v[0], 0.0, v[2])) * dt))

    arms_pull = None

    def _floor(self, q):
        """How high the level's own floor is at q."""
        grid = self.game.level.grid
        n = grid.node_at(float(q[0]), float(q[1]), float(q[2]))
        return None if n is None else float(grid.node_y[n])

    def place_camera(self, f):
        p, cam = self.game.player, self.game.cam
        cam.fov, cam.near, cam.far = 72, 0.03, 200
        cam.blinks = not (self.game.level.weightless or self.game.level.swimming(p.pos))
        eye = p.pos + _np((0, 1.6 + p.lift - posture.sink(self.game.view) +
                           (math.sin(self.bob) * 0.04 if scene.through is None else 0.0), 0))
        cam.position = eye                   # (in a headset the player's own head does the nodding)
        cam.target = eye + forward(p.yaw, p.pitch)

    def draw_overlay(self, r):
        if self.belt is not None:
            self.belt.draw(r, self._worn)
        if self.hands is not None and self.arms.out is None:
            self.hands.draw(r)

    def hud(self, f, dl):
        super().hud(f, dl)
        self.button(dl, self.jump_btn, "JUMP")
        self.button(dl, self.low_btn, "UP" if posture.crouched(self.game.view) else "CROUCH")


class ThirdPerson(Walker):
    help = ("Left thumb: walk. Right thumb: turn the camera. HIT attacks, USE talks, opens and picks up. "
            "Keys: WASD to walk, Q/E to turn the camera (or drag with the mouse), space to attack, F to use. "
            "If the game gives you a ward, WARD (G) raises it.")
    mouse_help = ("WASD walks; the mouse turns the camera. Left click (or space) attacks, right click (or F) "
                  "talks, opens and picks up, the middle button (or G) raises a ward if you have one. Esc frees "
                  "the mouse; click to take it back.")

    def __init__(self, game):
        super().__init__(game)
        self.cam_yaw, self.cam_pitch = 0.0, 22.0
        self.t = 0.0

    def enter_level(self):
        self.cam_yaw = self.game.player.yaw
        self.cam_pitch = 22.0

    def step(self, dt):
        g, p, k = self.game, self.game.player, self.game.keys
        self.t += dt
        dx, dy = k.look(self.look)
        self.cam_yaw -= dx / g.pad.scale * 0.35
        self.cam_yaw += (k.any("q") - k.any("e")) * 100 * dt
        self.cam_pitch = max(5.0, min(65.0, self.cam_pitch + dy / g.pad.scale * 0.25))
        d = None if self.swing > 0.25 else self.walk(self.cam_yaw, dt)
        if d is not None:
            want = math.degrees(math.atan2(d[0], d[2]))
            diff = (want - p.yaw + 180) % 360 - 180
            p.yaw += max(-600 * dt, min(600 * dt, diff))
        self.actions(dt)

    def attacked(self):
        self.t = 0.0

    def place_camera(self, f):
        p, cam = self.game.player, self.game.cam
        cam.fov, cam.near, cam.far = 60, 0.15, 300
        target = p.pos + _np((0, 1.5, 0))
        back = -forward(self.cam_yaw, -self.cam_pitch)
        want = self.game.level.camera_reach(target, back, 6.0 if self.game.level.outdoor else 4.2)
        # pull in at once when something gets in the way, ease back out
        old = getattr(self, "dist", want)
        self.dist = want if want < old else old + (want - old) * 0.1
        cam.target = target
        cam.position = target + back * self.dist

    def draw(self, r):
        g, p = self.game, self.game.player
        model = g.project.player.get("model")
        if not model:
            return
        if g.company.on:
            model = g.company.look()
        clip, t = self.pose()
        rig = g.models.get(model, "blue", True)
        if clip not in rig.clips:
            from andopy_gui.maker import activities
            rig = activities.worker_rig(g, model)
        tint = (1.0, 0.5, 0.5, 1.0) if p.hurt_t > 0 else (1, 1, 1, 1)
        rig.draw(r, procgen.yaw_matrix(*p.pos, p.yaw), clip=clip, time=t, tint=tint)


class Commander(Mode):
    pad = {"y": ("space", "All units"), "x": ("mouse3", "Order"), "start": ("Escape", "")}
    pad_pointer = True
    help = ("Tap (click) your units to select them, then the ground to move or a foe to attack. Drag to scroll, "
            "pinch or the mouse wheel to zoom. ALL selects every unit; train more at your base for gold. "
            "Keys: WASD scroll, space selects all.")
    mouse_help = ("Left click selects your units (on open ground, lets them go); right click sends them there, "
                  "or at a foe. Drag to scroll, the wheel zooms. Keys: WASD scroll, space selects all.")

    def __init__(self, game):
        super().__init__(game)
        self.target = _np((0, 0, 0))
        self.dist, self.yaw, self.pitch = 70.0, 45.0, 55.0
        self.selected = []
        self.fingers = {}
        self.pinch = None
        self.frame = None
        self.income_t = 0.0
        self.order_mark = None
        self.handler = self.own(game.pad.on_touch(self._down, self._move, self._up, name="commander"))
        self._ring = None

    def enter_level(self):
        g = self.game
        base = next((e for e in g.entities if e.kind == "base" and e.team == g.player_team), None)
        centre = base.pos if base is not None else g.level.start[0]
        self.target = centre.copy()
        mid = g.level.centre
        self.yaw = math.degrees(math.atan2(centre[0] - mid[0], centre[2] - mid[2]))
        for kind in g.project.data.get("army", []):
            g.spawn_unit(kind["name"], g.player_team, near=base, count=int(kind.get("count", 1)))
        g.player.gold = max(g.player.gold, 200)

    # -- touch
    def _ground(self, x, y):
        if self.frame is None:
            return None
        o, d = procgen.screen_ray(self.game.cam, self.frame, x, y)
        return procgen.ray_plane(o, d, float(self.target[1]))

    def _down(self, f):
        self.fingers[f.id] = f
        if len(self.fingers) == 2:
            a, b = list(self.fingers.values())
            self.pinch = math.hypot(a.x - b.x, a.y - b.y) or 1.0

    def _move(self, f):
        if len(self.fingers) >= 2 and self.pinch:
            a, b = list(self.fingers.values())[:2]
            s = math.hypot(a.x - b.x, a.y - b.y) or 1.0
            self.dist = max(18.0, min(160.0, self.dist * self.pinch / s))
            self.pinch = s
        elif len(self.fingers) == 1 and math.hypot(f.dx, f.dy) > 12 * self.game.pad.scale:
            a, b = self._ground(f._px, f._py), self._ground(f.x, f.y)
            if a is not None and b is not None:
                self.target = self.target - (b - a) * _np((1, 0, 1))

    def _up(self, f):
        self.fingers.pop(f.id, None)
        if len(self.fingers) < 2:
            self.pinch = None
        if f.cancelled or math.hypot(f.dx, f.dy) > 12 * self.game.pad.scale or f.duration > 0.6:
            return
        self.tap(f.x, f.y, False if self.game.keys.mouse else None)

    def tap(self, x, y, order=None):
        """A tap at (x, y): selects, or orders the selection. order: with a mouse, True for a right click
        (orders only) and False for a left click (selects only; on open ground it lets go)."""
        g = self.game
        hit = self._ground(x, y)
        if hit is None:
            return
        best, bd = None, None
        for e in g.entities:
            if not e.alive or e.kind not in ("unit", "base", "enemy"):
                continue
            d = float(math.hypot(e.pos[0] - hit[0], e.pos[2] - hit[2])) - getattr(e, "radius", 1.0)
            if d < 2.5 and (bd is None or d < bd):
                best, bd = e, d
        mine = [u for u in self.selected if u.alive]
        if best is not None and best.kind == "unit" and best.team == g.player_team and not order:
            self.selected = [best]
            g.play("ack_select", 0.6)
        elif order is False:
            self.selected = []
        elif best is not None and getattr(best, "team", "red") != g.player_team and mine:
            for u in mine:
                u.target, u.order = best, None
            g.play("ack_attack", 0.6)
        elif mine:
            floor = g.level.floor(hit, radius=6.0)
            goal = floor if floor is not None else hit
            n = len(mine)
            for k, u in enumerate(mine):
                a = 2 * math.pi * k / max(1, n)
                spot = goal + (_np((math.cos(a), 0, math.sin(a))) * 2.5 * math.sqrt(n) if n > 1 else 0)
                on_floor = g.level.floor(spot, radius=3.0)
                u.order, u.target = (on_floor if on_floor is not None else goal), None
            self.order_mark = (goal, 0.0)
            g.play("ack_move", 0.6)

    # -- each frame
    def step(self, dt):
        g, k = self.game, self.game.keys
        h = math.radians(self.yaw)
        fwd, right = _np((-math.sin(h), 0, -math.cos(h))), _np((math.cos(h), 0, -math.sin(h)))
        pan = (fwd * (k.any("w", "up") - k.any("s", "down")) + right * (k.any("d", "right") - k.any("a", "left")))
        self.target = self.target + pan * self.dist * 0.8 * dt
        if k.wheel:
            self.dist = max(18.0, min(160.0, self.dist * (0.88 ** k.wheel)))
        lo, hi = g.level.bounds
        self.target[0] = min(max(self.target[0], lo[0]), hi[0])
        self.target[2] = min(max(self.target[2], lo[2]), hi[2])
        floor = g.level.floor(self.target, radius=8.0)
        if floor is not None:
            self.target[1] += (floor[1] - self.target[1]) * min(1.0, dt * 4)
        g.player.pos = self.target.copy()
        if k.tap("space"):
            self.select_all()
        if k.tap(3) and not g.ui.wants_mouse:
            self.tap(*k.pointer, order=True)
        self.selected = [u for u in self.selected if u.alive]
        base = next((e for e in g.entities if e.kind == "base" and e.team == g.player_team and e.alive), None)
        if base is not None:
            self.income_t += dt
            if self.income_t >= 1.0:
                self.income_t -= 1.0
                g.player.gold += 6
        if self.order_mark is not None:
            p, t = self.order_mark
            self.order_mark = (p, t + dt) if t < 1.2 else None

    def select_all(self):
        g = self.game
        self.selected = [u for u in g.entities if u.kind == "unit" and u.alive and u.team == g.player_team]

    def place_camera(self, f):
        self.frame = f
        cam = self.game.cam
        cam.fov, cam.near, cam.far = 50, 0.5, 600
        cam.target = self.target
        cam.position = self.target + forward(self.yaw, self.pitch) * self.dist

    def draw(self, r):
        if self._ring is None:
            self._ring = scene.Mesh.cube(1.0)
        for u in self.selected:
            s = u.radius * 2.2
            r.draw(self._ring, scene.translate(u.pos[0], u.pos[1] + 0.05, u.pos[2]) @ scene.scale(s, 0.05, s), None,
                   (0.3, 1.0, 0.4), glow=1.0)
        if self.order_mark is not None:
            p, t = self.order_mark
            self.game.draw_beacon(r, p, (0.3, 1.0, 0.4))
        for e in self.game.entities:  # health bars over damaged things
            if e.alive and e.kind in ("unit", "base") and e.max_health and e.health < e.max_health:
                frac = e.health / e.max_health
                top = e.pos + _np((0, 3.5 if e.kind == "unit" else 9.0, 0))
                r.draw(self._ring, scene.translate(*top) @ scene.scale(2.0 * frac, 0.25, 0.25), None,
                       (1 - frac, frac, 0.2), glow=1.0)

    def hud(self, f, dl):
        g = self.game
        imgui.set_next_window_pos((f.width / 2, f.height - 8), imgui.Cond_.always, (0.5, 1.0))
        imgui.set_next_window_bg_alpha(0.55)
        imgui.begin("##command", None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.always_auto_resize
                    | imgui.WindowFlags_.no_saved_settings)
        mine = [u for u in g.entities if u.kind == "unit" and u.alive and u.team == g.player_team]
        if imgui.button(f"ALL ({len(mine)})", (0, 44)):
            self.select_all()
        base = next((e for e in g.entities if e.kind == "base" and e.team == g.player_team and e.alive), None)
        if base is not None:
            for kind in g.project.data.get("army", []):
                if kind["name"] not in base.props.get("trains", [kind["name"]]):
                    continue
                imgui.same_line()
                cost = int(kind.get("cost", 50))
                if imgui.button(f"{kind['name']} ({cost})", (0, 44)):
                    if g.player.gold >= cost:
                        g.player.gold -= cost
                        g.spawn_unit(kind["name"], g.player_team, near=base)
                        g.play("build_complete", 0.6)
                    else:
                        g.say("Not enough gold.")
                        g.play("ui_error")
        imgui.end()


def make(mode, game):
    return {"first_person": FirstPerson, "third_person": ThirdPerson, "commander": Commander}[mode](game)
