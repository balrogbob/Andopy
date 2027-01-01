"""What is in a level while it plays: entities, each with a behaviour. The built-in kinds (Prop, Enemy, Npc,
Pickup, Chest, Exit, Light, Base, Unit, Start) are classes here; a project's scripts subclass them, and
the entity's "script" ("file.py:ClassName") says which class it is made with.

    from andopy_gui import maker

    class Shrine(maker.Prop):
        def use(self, by):                   # the player pressed USE near it
            self.game.give(heal=50)
            self.say("You feel better.")

The work kinds (Rock, Herb, Plot, Animal, Station: mining, farming, husbandry, crafting) are in
maker.activities, and the factory's (Machine, BeltRun, RailRun, Cart) in maker.factory; both are
importable from here too. Shipyard (USE: refits and ships; maker.ships has the player's Hangar) is here.

A behaviour has game (the running maker Game), spec (its entry in game.json), id, name, kind, props (a copy
of its props: change them freely), pos (numpy x, y, z), yaw (degrees, 0 facing +z), alive, visible,
health, team. Override any of:

    start()                  once, when the level starts
    update(dt)               every frame
    handled(what, by)        in a headset, a hand's on it ("touch"), takes hold ("take"), lets go ("let"), or it has
                             pulled free ("loose"): people and creatures, in a level that has it (maker.grasp)
    use(by)                  the player pressed USE (F) within reach (by: the player)
    touched(by)              the player (or a unit) came within its radius
    shared(changes, who)     with friends: one of them did something to it on their device, which changed these of its
                             plain attributes ({name: value}, set here already): show it (maker.company)
    hurt(amount, by)         it was hit; the default takes the health off and calls died() at 0
    died()                   its health ran out
    draw(r)                  draws it (the default draws its model, playing its clip)

and use the helpers say(text), talk(text), remove(), distance(thing), face(point), walk_toward(point, speed, dt).
"""

import math
import random

import numpy as np

from andopy_gui import procgen, scene


def _np(v):
    return np.array(v, dtype=np.float32)


class Behaviour:
    kind = "prop"
    radius = 0.8           # how near the player must be for touched()
    reach = 2.2            # how near for use()
    solid = False          # whether the player bumps into it
    animated = False       # drawn as a Rig with clips (characters, creatures, units)
    body = None            # in a headset, its physics.Body if it can be picked up (maker.things)
    grip = None            # and what a hand has of it, if it's somebody (maker.grasp.Hold)

    def __init__(self, game, spec, pos):
        self.game, self.spec = game, spec
        self.id, self.name = spec.get("id", ""), spec.get("name", "")
        self.kind = spec.get("kind", self.kind)
        self.props = dict(spec.get("props") or {})
        self.pos = _np(pos)
        self.yaw = float(spec.get("yaw", 0.0))
        self.scale = float(spec.get("scale", 1.0) or 1.0)
        self.model = spec.get("model")
        self.alive, self.visible = True, True
        self.health = float(self.props.get("health", 0) or 0)
        self.max_health = self.health
        self.team = self.props.get("team", "blue")
        self.clip, self.t = "idle", random.random()
        self.tint = (1.0, 1.0, 1.0, 1.0)
        self.flash = 0.0
        self._said = {}
        self._inside = False
        self.key = None        # its name among friends (maker.company)
        self.own = False       # each player's own: what's done to it isn't done for the others

    # ------------------------------------------------------------------ hooks (override these)
    def start(self):
        pass

    def update(self, dt):
        pass

    def use(self, by):
        pass

    def touched(self, by):
        pass

    def handled(self, what, by):
        pass

    def shared(self, changes, who):
        pass

    def hurt(self, amount, by=None):
        if not self.alive or self.max_health <= 0:
            return
        if self.puppet:                      # another device looks after it: the blow goes there
            self.game.company.hit(self, amount)
            return
        self.health -= amount
        self.flash = 0.2
        if self.health <= 0:
            self.health = 0
            self.alive = False
            self.game.company.down(self, by)

    def died(self):
        self.remove()

    # ------------------------------------------------------------------ helpers
    @property
    def puppet(self):
        """Whether a friend's device (the host's) moves it, and this one only shows it."""
        return self.kind in ("enemy", "unit", "animal") and self.game.company.guest

    @property
    def usable(self):
        """Whether USE does something here (the HUD offers it)."""
        return type(self).use is not Behaviour.use

    def say(self, text, every=None):
        """Shows text for a few seconds. every: at most once in that many seconds (for touched())."""
        if every is not None:
            last = self._said.get(text)
            if last is not None and self.game.time - last < every:
                return
            self._said[text] = self.game.time
        self.game.say(text)

    def talk(self, text, options=None):
        """Opens a dialogue box with this entity's name and text (options: [(label, function or None)])."""
        self.game.dialogue(self, text, options)

    def remove(self):
        self.alive = False
        self.visible = False

    def distance(self, other):
        p = other.pos if hasattr(other, "pos") else _np(other)
        return float(math.hypot(p[0] - self.pos[0], p[2] - self.pos[2]))

    def face(self, point):
        p = point.pos if hasattr(point, "pos") else point
        dx, dz = float(p[0] - self.pos[0]), float(p[2] - self.pos[2])
        if dx or dz:
            self.yaw = math.degrees(math.atan2(dx, dz))

    def walk_toward(self, point, speed, dt):
        """Moves toward point over the floor (round walls by the level's flow field); True when there."""
        goal = point.pos if hasattr(point, "pos") else _np(point)
        if self.distance(goal) < 0.3:
            return True
        step_to = self.game.route(self, goal)
        v = step_to - self.pos
        v[1] = 0.0
        n = float(np.linalg.norm(v))
        if n < 1e-4:
            return True
        c = self.game.climate
        if c is not None:      # deep snow slows, ice slides (maker.climate)
            drag, grip = c.footing(self.pos, 0.5 * self.scale)
            speed *= drag
            vel = getattr(self, "_vel", None)
            self._vel = c.slide(np.zeros(3, np.float32) if vel is None else vel, v / n * speed, grip, dt)
            move = self._vel * dt
            if float(np.linalg.norm(move)) > n:
                move = move * (n / float(np.linalg.norm(move)))
        else:
            if self.game.level.swimming(self.pos):     # fallen through a block world's ice
                speed *= 0.4
            move = v / n * min(n, speed * dt)
        new = self.game.level.walk(self.pos, move)
        self.stuck = float(np.linalg.norm(new - self.pos)) < speed * dt * 0.2
        if c is not None and self.stuck:
            self._vel = np.zeros(3, np.float32)
        self.pos = new
        self.yaw = math.degrees(math.atan2(v[0], v[2]))
        return False

    def matrix(self):
        if self.body is not None:            # (maker.things: it may lie on its side by now)
            return self.body.matrix.astype(np.float32) @ scene.scale(self.scale)
        return procgen.yaw_matrix(*self.pos, self.yaw, self.scale)

    def draw(self, r):
        if not self.visible or not self.model:
            return
        thing = self.game.models.get(self.model, self.team, self.animated)
        tint = (1.0, 0.45, 0.45, 1.0) if self.flash > 0 else self.tint
        if isinstance(thing, procgen.Rig):
            thing.draw(r, self.matrix(), clip=self.clip, time=self.t, tint=tint)
        else:
            thing.draw(r, self.matrix(), tint)

    def draw_marks(self, r):
        """What's drawn over the model each frame (an exit's beacon): drawn as an actor when the model is in
        texel splats."""

    def _tick(self, dt):
        self.t += dt
        self.flash = max(0.0, self.flash - dt)

    def __repr__(self):
        return f"<{type(self).__name__} {self.id} {self.name!r} at {np.round(self.pos, 1).tolist()}>"


class Prop(Behaviour):
    kind = "prop"

    def __init__(self, game, spec, pos):
        super().__init__(game, spec, pos)
        self.solid = bool(self.props.get("solid", True)) and bool(self.model)
        self.radius = 0.9 * self.scale


class Building(Prop):
    """A building of the project's own (maker.building_edit). It's part of the level, with its doors, and draws nothing
    itself; in a block world it's a prop."""
    kind = "building"

    def __init__(self, game, spec, pos):
        super().__init__(game, spec, pos)
        if spec.get("id") in getattr(game.level, "standing", ()):
            self.visible = self.solid = False


class Start(Behaviour):
    kind = "start"

    def __init__(self, game, spec, pos):
        super().__init__(game, spec, pos)
        self.visible = False


class Light(Behaviour):
    kind = "light"

    def __init__(self, game, spec, pos):
        super().__init__(game, spec, pos)
        self.visible = False

    def light(self):
        return (self.pos + _np((0, 0.0, 0)), tuple(self.props.get("color", (1.0, 0.8, 0.5))),
                float(self.props.get("range", 8.0)))


class Pickup(Behaviour):
    """Gold, health, a key, a ship part's blueprint (part) or a loot weapon (props gear, or weapon: a role and
    rarity to roll): picked up by walking over it."""
    kind = "pickup"
    radius = 1.0

    def start(self):
        if self.props.get("weapon"):
            from andopy_gui.maker import loot
            loot.placed(self.game, self)
        p = self.props                       # a weapon found, or healing: each player's own
        self.own = self.own or bool((p.get("gear") and not p.get("handed")) or p.get("heal")
                                    and not any(p.get(k) for k in ("gold", "key", "item", "part")))

    def touched(self, by):
        if by is not self.game.player:
            return
        p = self.props
        if p.get("heal") and self.game.player.health >= self.game.player.max_health and not p.get("gold"):
            self.say("You're already well.", every=3.0)
            return
        bits = []
        if p.get("gold"):
            self.game.give(gold=int(p["gold"]))
            bits.append(f"+{int(p['gold'])} gold")
        if p.get("heal"):
            self.game._give(heal=float(p["heal"]))
            bits.append(f"+{int(p['heal'])} health")
        if p.get("key"):
            self.game.give(key=p["key"])
            bits.append(self.game.key_name(p["key"]))
        if p.get("item"):
            self.game.give(item=p["item"])
            bits.append(str(p["item"]).replace("_", " "))
        if p.get("part"):
            self.game.give(part=p["part"])
            bits.append(f"the blueprint for {_part_name(p['part'])}")
        if p.get("gear"):
            from andopy_gui.maker import loot
            if loot.take(self.game, p["gear"], alone=True):
                self.remove()
            return
        self.game.play("coin" if p.get("gold") else "potion_drink" if p.get("heal") else "pickup")
        self.say("You pick up " + ", ".join(bits) if bits else "You pick it up.")
        self.remove()

    def draw(self, r):
        if not self.visible or not self.model:
            return
        w = self.props.get("gear")
        if w:   # a loot weapon: a beacon of its rarity's colour
            c = w["colour"]
            self.game.draw_beacon(r, self.pos, (c[0] / 255, c[1] / 255, c[2] / 255))
        thing = self.game.models.get(self.model, self.team, False)
        bob = 0.25 + 0.1 * math.sin(self.game.time * 3 + self.t)
        x, y, z = (float(v) for v in self.pos)
        thing.draw(r, procgen.yaw_matrix(x, y + bob, z, self.game.time * 90, 1.6 * self.scale))


def _part_name(what):
    """A ship part's or family's name (procibattle.shipyard), for "You pick up the blueprint for ..."."""
    from procibattle import shipyard as sy
    if what in sy.PARTS:
        return sy.PARTS[what]["name"]
    return sy.FAMILIES[what]["name"].lower() + " parts" if what in sy.FAMILIES else str(what).replace("_", " ")


class Chest(Behaviour):
    """Opened with USE: gold and items, if you have its key."""
    kind = "chest"
    reach = 2.0
    solid = True
    animated = True

    def __init__(self, game, spec, pos):
        super().__init__(game, spec, pos)
        self.opened = False
        self.lid = 0.0
        self.mover = None      # a level part (a coffin lid, an urn) instead of a model

    def use(self, by):
        if self.opened:
            self.say("It's empty.")
            return
        key = self.props.get("key")
        if key and key not in self.game.player.keys:
            self.game.play("gate_rattle")
            self.say(f"Locked. It needs {self.game.key_name(key)}.")
            return
        self.opened = True
        if self.mover is not None:
            self.mover["target"] = 1.0
        gold = int(self.props.get("gold", 0))
        items = list(self.props.get("items", []))
        bits = []
        if gold:
            self.game.give(gold=gold)
            bits.append(f"{gold} gold")
        for it in items:
            self.game.give(item=it)
            bits.append(it.get("name", "something") if isinstance(it, dict) else str(it))
        from andopy_gui.maker import loot
        w = loot.chest_weapon(self.game, self)
        if w is not None:
            bits.append(f"{w['name']} ({w['rarity']})")
            if not loot.take(self.game, w, alone=True):
                loot.spawn(self.game, self.pos.copy(), w)
        self.game.play("chest_open")
        if gold:
            self.game.play("coin", 0.7)
        self.say(("Inside: " + ", ".join(bits)) if bits else "Empty, but for dust.")

    def shared(self, changes, who):
        if changes.get("opened"):            # a friend opened it: its weapon is there for each of us
            self.game.play("chest_open", at=self.pos)
            from andopy_gui.maker import loot
            w = loot.chest_weapon(self.game, self)
            if w is not None:
                loot.spawn(self.game, self.pos.copy(), w)

    def update(self, dt):
        if self.opened:
            self.lid = min(1.0, self.lid + dt * 1.5)
            if self.mover is not None:
                self.mover["target"] = 1.0

    def draw(self, r):
        if not self.visible or not self.model or self.mover is not None:
            return
        thing = self.game.models.get(self.model, self.team, True)
        joints = {j["part"]: self.lid * j["range"][1] for j in thing.model.meta.get("joints", [])}
        thing.draw(r, self.matrix(), joints=joints)


class Exit(Behaviour):
    """Walk in to leave the level: to the next one ("next"), a level by name, or "win"."""
    kind = "exit"
    radius = 1.3

    def touched(self, by):
        if by is self.game.player:
            self.game.exit_to(self.props.get("to", "next"))

    def draw(self, r):
        if self.model:
            super().draw(r)
        self.draw_marks(r)

    def draw_marks(self, r):
        self.game.draw_beacon(r, self.pos, (0.4, 1.0, 0.5))


class Npc(Behaviour):
    """Someone to talk to: their lines in turn, or a generated character's dialogue tree (and shop)."""
    kind = "npc"
    solid = True
    animated = True
    reach = 2.6

    def __init__(self, game, spec, pos):
        super().__init__(game, spec, pos)
        self.line = 0
        self.character = None
        self.home_yaw = self.yaw
        self.talked_t = 99.0
        self.led = None        # where somebody has led them: [x, y, z, yaw]

    def start(self):
        if self.props.get("generated"):
            from procibattle import rpg
            from andopy_gui.maker import loot
            role = self.props.get("role", "villager")
            contact = self.game.project.data.get("contact") or {}
            race = self.props.get("race") or contact.get("race")
            era = self.props.get("era") or (contact.get("era") if race else None)
            if era is None and loot.on(self.game) and role in rpg.ARMS_DEALERS:
                era = loot.era_for(self.game)   # weapons on the rack, in the level's era
            self.character = rpg.npc(role if role in rpg.ROLES or race else "farmer",
                                     seed=sum(map(ord, self.id or self.name)) % 1000, level=self.game.player.level,
                                     race=race, era=era, people=self.props.get("people") or contact.get("people"),
                                     model=self.model)

    def use(self, by):
        self.face(by)
        self.talked_t = 0.0
        if self.props.get("trade"):     # a trader in work goods (maker.activities)
            from andopy_gui.maker import activities
            if activities.open_trade(self.game, self, self.props["trade"]) is not None:
                return
        if self.character is not None:
            self.game.converse(self, self.character)
            return
        lines = self.props.get("lines") or [f"Hello, traveller. I'm {self.name}."]
        self.talk(lines[self.line % len(lines)])
        self.line += 1

    def shared(self, changes, who):
        led = changes.get("led")
        if isinstance(led, list) and len(led) == 4 and all(type(v) in (int, float) and abs(v) < 1e5 for v in led):
            self.pos, self.yaw = _np(led[:3]), float(led[3])

    def update(self, dt):
        self.talked_t += dt
        self.clip = "idle"
        if self.talked_t > 8.0:
            self.yaw += (self.home_yaw - self.yaw) * min(1.0, dt * 2)


def grown(model):
    """A fighter's model spec: whoever fights is grown up, whatever age the model was picked at."""
    if model and str(model.get("asset", "")).startswith("characters/"):
        from procibattle import figure
        from procibattle.kits import characters
        kit = model["asset"].split("/")[1]
        params = model.get("params") or {}
        variant = model.get("variant") or next(iter(characters.ARCHETYPES.get(kit, {})), None)
        if variant in characters.ARCHETYPES.get(kit, {}) and characters.age_of(
                kit, variant, int(model.get("seed", 0) or 0), params.get("age", "default")) in figure.YOUNG:
            return dict(model, params=dict(params, age="adult"))
    return model


FAR = 3.5                                                # metres: who reaches further than that shoots


class Fighter(Behaviour):
    """What enemies and units share: health, a target, attacks in range, dying."""
    animated = True
    solid = True

    def __init__(self, game, spec, pos):
        super().__init__(game, spec, pos)
        self.model = grown(self.model)
        p = self.props
        self.damage = p.get("damage", 6)
        self.attack_range = float(p.get("range", 1.6))
        self.speed = float(p.get("speed", 3.0))
        self.rate = float(p.get("rate", 1.0))
        self.cool = random.random() * self.rate
        self.target = None
        self.dead_t = 0.0
        self.stuck = False
        self.blow, self.reels = None, 0.0               # one that's on its way: [seconds left, on whom]; parried

    def roll_damage(self):
        d = self.damage
        return random.uniform(d[0], d[1]) if isinstance(d, (list, tuple)) else float(d)

    def died(self):
        self.clip, self.t = "die", 0.0
        self.game.on_death(self)

    def strike(self, target):
        """One attack on target (a behaviour or the player)."""
        self.face(target)
        self.clip, self.t = "attack", 0.0
        if self.attack_range > FAR and (target is self.game.player or target.kind == "friend"):
            self.game.fling(self, target)                        # (there's time to step aside)
            return
        if target is self.game.player and getattr(self.game.mode, "blade", None) is not None:
            self.blow = [0.45, target]                   # (time to get a blade in its way)
            return
        target.hurt(self.roll_damage(), self)

    def reel(self, seconds):
        """Its blow was parried: it's out of it for a while."""
        self.reels, self.cool = float(seconds), max(self.cool, seconds + 0.2)
        self.blow = None
        self.sound("hurt")

    def sound(self, what):
        """It makes a noise, if it has a voice."""

    def _strikes(self, dt):
        """A blow that's on its way lands, if there's still somebody there."""
        self.blow[0] -= dt
        if self.blow[0] > 0:
            return
        target, self.blow = self.blow[1], None
        if self.distance(target) <= self.attack_range + 0.6:
            left = self.game.mode.guard(self)
            if left > 0:
                target.hurt(self.roll_damage() * left, self)

    def _tick(self, dt):
        super()._tick(dt)
        self.reels = max(0.0, self.reels - dt)
        if self.alive and self.blow is not None:
            self._strikes(dt)
        if not self.alive:
            self.dead_t += dt
            if self.dead_t > 6.0:
                self.visible = False


class Enemy(Fighter):
    """A foe: wakes when the player comes near (or it's hit), chases them and attacks; drops gold."""
    kind = "enemy"

    def __init__(self, game, spec, pos):
        super().__init__(game, spec, pos)
        self.awake = False
        self.aggro = float(self.props.get("aggro", 12.0))
        self.home = self.pos.copy()
        self.voice = None

    def start(self):
        if self.model:
            meta = self.game.models.model(self.model).meta
            self.voice = meta.get("voice")

    def sound(self, what):
        if self.voice and what in self.voice:
            name, pitch = self.voice[what]
            self.game.play(name, 0.9, pitch * random.uniform(0.95, 1.05), at=self.pos)

    def hurt(self, amount, by=None):
        if self.alive and not self.awake:
            self.wake()
        super().hurt(amount, by)
        if self.alive:
            self.sound("hurt")

    def wake(self):
        if not self.awake:
            self.awake = True
            self.sound("alert")

    def died(self):
        super().died()
        self.sound("die")
        gold = int(self.props.get("gold", 0))
        if gold:
            self.game.give(gold=gold)
            self.say(f"{self.name} falls. +{gold} gold")
        else:
            self.say(f"{self.name} falls.")
        carries = self.props.get("carries")
        if carries:
            self.game.drop_pickup(self.pos, key=carries, name="Key")
        from andopy_gui.maker import loot
        self.game._safe(loot.foe_died, self.game, self)

    def update(self, dt):
        if not self.alive:
            return
        target = self.game.target_for(self)
        if target is None:
            self.clip = "idle"
            return
        dist = self.distance(target)
        if not self.awake:
            self.clip = "idle"
            if dist < self.aggro * getattr(target, "quiet", 1.0) and self.game.sees(self, target):
                self.wake()
            return
        self.cool -= dt
        if self.reels > 0:
            self.clip = "idle"
            return
        if self.clip == "attack" and self.t < 0.6:
            return
        if dist <= self.attack_range and (self.attack_range <= FAR or self.game.sees(self, target)):
            self.face(target)
            self.clip = "idle"
            if self.cool <= 0:
                self.cool = self.rate
                self.sound("attack")
                self.strike(target)
        else:
            self.clip = "run" if self.speed > 3.2 else "walk"
            self.walk_toward(target, self.speed, dt)


class Unit(Fighter):
    """Commander mode: a unit on a team. Ordered to move (order) or attack (target); attacks foes in range
    on its own; the enemy's units march on your base."""
    kind = "unit"

    def __init__(self, game, spec, pos):
        super().__init__(game, spec, pos)
        self.order = None
        self.radius = 1.0
        self.tank = bool(self.model) and self.model.get("asset", "").startswith("rts/tank")
        self.aim = self.yaw
        if self.tank:
            self.radius = 2.2

    def update(self, dt):
        if not self.alive:
            return
        self.cool -= dt
        if self.target is not None and not self.target.alive:
            self.target = None
        foe = self.target or self.game.nearest_foe(self, self.attack_range)
        if foe is not None and self.distance(foe) <= self.attack_range + getattr(foe, "radius", 1.0):
            self.aim = math.degrees(math.atan2(foe.pos[0] - self.pos[0], foe.pos[2] - self.pos[2]))
            if not self.tank:
                self.yaw = self.aim
            self.clip = "aim"
            if self.cool <= 0:
                self.cool = self.rate
                self.game.shoot(self, foe)
            return
        goal = self.order
        if goal is None and self.target is not None:
            goal = self.target.pos
        if goal is None and self.team != self.game.player_team:
            enemy_base = self.game.nearest_foe(self, 1e9, bases=True)
            goal = enemy_base.pos if enemy_base is not None else None
        if goal is not None:
            self.clip = "walk"
            if self.walk_toward(goal, self.speed, dt) and self.order is not None:
                self.order = None
            if not self.tank:
                self.aim = self.yaw
        else:
            self.clip = "idle"

    def draw(self, r):
        if not self.visible or not self.model:
            return
        thing = self.game.models.get(self.model, self.team, True)
        if not self.alive and self.tank:
            self.game.models.wreck(self.model, self.team).draw(r, self.matrix())
            return
        tint = (1.0, 0.45, 0.45, 1.0) if self.flash > 0 else (1, 1, 1, 1)
        if self.tank:
            thing.draw(r, self.matrix(), tint=tint, turn={"turret": math.radians(self.aim - self.yaw)})
        else:
            thing.draw(r, procgen.yaw_matrix(*self.pos, self.yaw, 1.6 * self.scale), clip=self.clip, time=self.t,
                       tint=tint)


class Base(Behaviour):
    """Commander mode: a team's base. The player's trains units (HUD buttons, for gold); the enemy's sends
    a wave of its trains list every `every` seconds."""
    kind = "base"
    solid = True

    def __init__(self, game, spec, pos):
        super().__init__(game, spec, pos)
        self.radius = 7.0
        self.wave_t = float(self.props.get("every", 0) or 0)

    def died(self):
        self.game.on_death(self)
        self.game.effect("explosion", self.pos + _np((0, 2, 0)), size=8.0)
        self.game.play("explosion", at=self.pos)
        self.say(f"{self.name} is destroyed!")

    def update(self, dt):
        every = float(self.props.get("every", 0) or 0)
        if not self.alive or every <= 0 or self.team == self.game.player_team:
            return
        self.wave_t -= dt
        if self.wave_t <= 0:
            self.wave_t = every
            for name in self.props.get("trains", []):
                self.game.spawn_unit(name, self.team, near=self)

    def draw(self, r):
        if not self.visible:
            return
        if not self.alive:
            if self.model:
                self.game.models.wreck(self.model, self.team).draw(r, self.matrix())
            return
        super().draw(r)


class Shipyard(Behaviour):
    """A shipyard (USE): its menu refits the player's ship and sells the game's designs. With props
    "dock" true it shows the player's ship (else its own model)."""
    kind = "shipyard"
    reach = 3.0

    def use(self, by):
        if by is self.game.player:
            self.game.ships.open(self)

    def draw(self, r):
        ships = getattr(self.game, "ships", None)
        model = ships.model() if ships is not None and self.props.get("dock") else None
        if model is None:
            super().draw(r)
        elif self.visible:
            model.draw(r, self.matrix())



class Lift(Behaviour):
    """A lift's controls (USE): a menu of its stops, the levels it goes to (props "stops": level names; empty:
    every level), each named by props "labels" ({level name: label}) if given. Going is at once: no level
    complete screen; you arrive at the level's start (put it in the lift there)."""
    kind = "lift"
    reach = 2.4

    def __init__(self, game, spec, pos):
        super().__init__(game, spec, pos)
        if not self.model:
            self.visible = False

    def stops(self):
        return list(self.props.get("stops") or [lv["name"] for lv in self.game.project.levels])

    def use(self, by):
        if by is not self.game.player:
            return
        here = self.game.spec["name"]
        labels = self.props.get("labels") or {}
        options = []
        for s in self.stops():
            label = labels.get(s, s)
            if s == here:
                options.append((f"{label}  (you are here)", None))
            else:
                options.append((label, lambda s=s: self.game.travel(s)))
        self.talk(self.props.get("prompt") or "Which deck?", options)


class Seat(Behaviour):
    """A seat to take (USE), as the controls of a machine. A game that sets game.on_seat (a function of the
    seat) takes over from there; otherwise props "to" says what sitting does: a level's name (go there),
    "win" (the game is won) or "" (just a word, props "text")."""
    kind = "seat"
    reach = 3.2

    def __init__(self, game, spec, pos):
        super().__init__(game, spec, pos)
        if not self.model:
            self.visible = False

    def use(self, by):
        if by is not self.game.player:
            return
        hook = getattr(self.game, "on_seat", None)
        if hook is not None:
            hook(self)
            return
        to = self.props.get("to", "win")
        if to:
            self.game.exit_to(to)
        else:
            self.say(self.props.get("text") or "You sit a while.")


KINDS = {"prop": Prop, "enemy": Enemy, "npc": Npc, "pickup": Pickup, "chest": Chest, "exit": Exit,
         "light": Light, "base": Base, "unit": Unit, "start": Start, "shipyard": Shipyard, "lift": Lift,
         "seat": Seat, "building": Building}

WORK_KINDS = ("Animal", "Herb", "Plot", "Rock", "Station")
FACTORY_KINDS = ("Machine", "BeltRun", "RailRun", "Cart")


def __getattr__(name):
    # the work kinds (rocks, herbs, plots, animals, stations) live in maker.activities, the factory's
    # (machines, belts) in maker.factory
    if name in WORK_KINDS:
        from andopy_gui.maker import activities
        return getattr(activities, name)
    if name in FACTORY_KINDS:
        from andopy_gui.maker import factory
        return getattr(factory, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


# maker.activities and maker.factory add their kinds to KINDS when they load (or here, if they loaded first)
from andopy_gui.maker import activities as _activities  # noqa: E402
from andopy_gui.maker import factory as _factory  # noqa: E402

KINDS.update(getattr(_activities, "KINDS", {}))
KINDS.update(getattr(_factory, "KINDS", {}))
