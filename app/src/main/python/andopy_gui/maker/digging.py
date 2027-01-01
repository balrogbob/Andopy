"""Digging in block worlds: in a maker voxel level (voxel_level) the player mines and digs the blocks
themselves, the way they mine rocks elsewhere (maker.activities): USE with nothing to talk to or pick up
works the block in front of them (the one under the crosshair in first person; the one ahead, low down,
in third person), stroke by stroke, and takes it out of the world.

    stone, cobblestone   a pickaxe: stone (procibattle.work's boulder skill and xp)
    coal, iron, gold,    a pickaxe and the mining level their work.SOURCES vein needs: its ore (and
    copper, tin ores     sometimes a gem), and mining xp
    dirt, grass, sand,   quicker with a shovel, by hand too; gravel sometimes gives stone
    gravel, snow, ice
    logs, planks,        by hand
    leaves, plants
    bedrock, water, lava not at all

The walk grid follows (Game.level.blocks_changed), so the player walks down into what they dig and foes
route round it. Ore near the surface is ground for drills too (maker.factory: Works reads deposits()):
a drill on a seam mines it without using it up. Block worlds made by voxel_level have copper and tin
veins through their stone and a few seams at the surface near the start (sprinkle, seams).

    game.digging.aim()           # the Hit of the block the player would work now, or None
    game.digging.dig(x, y, z)    # takes a block out at once and gives what it holds (scripts)
"""

import math
import random

import numpy as np

from procibattle import work as W

REACH = 4.0           # metres from the eye
# block -> (work source whose tool, skill level and xp it uses, or None; strokes by hand, with its tool)
ORE = {"coal_ore": "coal_seam", "iron_ore": "iron_vein", "gold_ore": "gold_vein", "copper_ore": "copper_vein",
       "tin_ore": "tin_vein"}
STONE = {"stone", "cobblestone", "bricks", "ashlar", "furnace", "obsidian"}
SOFT = {"dirt": (4, 2), "grass": (4, 2), "sand": (3, 1), "gravel": (4, 2), "snow": (3, 1), "snow_layer": (1, 1),
        "ice": (4, 2), "log": (5, 5), "planks": (4, 4), "leaves": (1, 1), "tall_grass": (1, 1), "flower": (1, 1),
        "crafting_table": (4, 4), "thatch": (2, 2), "glass": (2, 2), "torch": (1, 1), "lamp": (2, 2)}
SHOVEL = {"dirt", "grass", "sand", "gravel", "snow", "snow_layer"}
VEINS = (("copper_ore", 0.012, 1.0), ("tin_ore", 0.006, 0.7))   # block, share of stone, of the height down
SEAMS = ("copper_ore", "coal_ore", "copper_ore", "tin_ore")     # the surface seams near the start, in order


def source_of(name):
    """The work source a block is mined as (an ore's vein; "boulder" for stone), or None."""
    return ORE.get(name) or ("boulder" if name in STONE else None)


def deposits(world, depth=2):
    """{(x, z): work source} for drills: columns with an ore block in their top `depth` solid blocks."""
    ids = world.ids                                   # [x, z, y]
    solid = np.zeros(256, bool)
    src = {}
    for b in world.blocks:
        solid[b.id] = b.solid and not b.fluid
        if b.name in ORE:
            src[b.id] = ORE[b.name]
    if not src:
        return {}
    filled = solid[ids]
    sy = ids.shape[2]
    top = sy - 1 - np.argmax(filled[:, :, ::-1], axis=2)
    top[~filled.any(axis=2)] = -1
    out = {}
    for d in range(depth):
        y = np.clip(top - d, 0, sy - 1)
        got = np.take_along_axis(ids, y[:, :, None], axis=2)[:, :, 0]
        for bid, s in src.items():
            for x, z in zip(*np.nonzero((got == bid) & (top - d >= 0))):
                out.setdefault((int(x), int(z)), s)
    return out


def sprinkle(world, seed=0):
    """Puts copper and tin ore through a generated world's stone (World.generate makes coal, iron and gold)."""
    ids = world.ids
    names = {b.name: b.id for b in world.blocks}
    if "stone" not in names:
        return 0
    stone = ids == names["stone"]
    rng = np.random.default_rng(seed + 9001)
    roll = rng.random(ids.shape)
    sy = ids.shape[2]
    depth = np.arange(sy)[None, None, :]
    n = 0
    lo = 0.0
    for name, share, down in VEINS:
        if name not in names:
            continue
        hit = stone & (roll >= lo) & (roll < lo + share) & (depth < sy * down)
        lo += share
        ids[hit] = names[name]
        n += int(hit.sum())
    return n


def seams(world, grid, start, seed=0, count=4):
    """Lays a few 3 x 3 ore seams at the surface 6 to 18 m from the start, where the start can walk to
    (their top two blocks: coal, copper and tin as SEAMS). Returns [(x, z, block), ...] (the middles)."""
    names = {b.name: b.id for b in world.blocks}
    reg = grid.regions()
    s = grid.nearest(*start[:3], radius=6.0)
    if s is None:
        return []
    rng = random.Random(seed + 77)
    cands = []
    for k in np.nonzero(grid.walk & (reg == reg[s]))[0]:
        x, z = int(grid.node_ix[k]), int(grid.node_iz[k])
        if 6 <= math.hypot(x + 0.5 - start[0], z + 0.5 - start[2]) <= 18:
            cands.append((x, z))
    rng.shuffle(cands)
    out, ids, sx, sz = [], world.ids, world.size[0], world.size[2]
    for x, z in cands:
        if len(out) >= count:
            break
        if any(math.hypot(x - a, z - b) < 6 for a, b, _ in out):
            continue
        name = SEAMS[len(out) % len(SEAMS)]
        if name not in names:
            continue
        cols = [(i, k) for i in range(x - 1, x + 2) for k in range(z - 1, z + 2) if 0 <= i < sx and 0 <= k < sz]
        tops = [world.top(i, k) for i, k in cols]
        if max(tops) - min(tops) > 1:                 # flat enough for a drill
            continue
        for (i, k), t in zip(cols, tops):
            for y in (t - 1, t - 2):
                b = world.block(i, y, k)
                if b is not None and b.solid and not b.fluid and b.name != "bedrock":
                    ids[i, k, y] = names[name]
        out.append((x, z, name))
    return out


def restore(level):
    """Puts back the blocks dug out of a voxel level kept between plays (levels are cached by their spec)."""
    kept = getattr(level, "_pristine", None)
    if kept is None:
        return False
    w = level.voxels
    w.ids[...], w.meta[...] = kept
    w.touched()
    w.bits.clear()
    level._pristine = None
    level.blocks_changed()
    return True


class Digging:
    """The player's digging in a voxel level (Game.digging; None on other levels)."""

    def __init__(self, game, level):
        self.game, self.level, self.world = game, level, level.voxels
        self.hit = None          # what aim() found this frame
        self.dug = 0
        self.beaten = None, 0.0  # the block that's being worked with swings, and how many it has had

    @classmethod
    def make(cls, game, level):
        return cls(game, level) if hasattr(level, "voxels") else None

    # ------------------------------------------------------------------ what's in front
    def _rays(self):
        g, p = self.game, self.game.player
        from andopy_gui.maker.modes import forward
        eye = p.pos + np.array([0.0, 1.55, 0.0], dtype=np.float32)
        if getattr(g.mode, "hands", None) is not None:          # first person: where the crosshair is
            return [(eye, forward(p.yaw, p.pitch))]
        chest = p.pos + np.array([0.0, 1.1, 0.0], dtype=np.float32)
        return [(chest, forward(p.yaw, pitch)) for pitch in (-35.0, 0.0, -65.0)]

    def aim(self):
        """The Hit of the block the player would work now (within reach, one that can be worked), or None."""
        for o, d in self._rays():
            h = self.world.raycast(o, d, REACH)
            if h is not None and self.rule(self.world.blocks[h.id].name) is not None:
                return h
        return None

    def rule(self, name):
        """(source or None, tool or None, strokes) for a block that can be worked, else None."""
        src = source_of(name)
        if src is not None:
            return src, W.SOURCES[src]["tool"], None
        if name in SOFT:
            by_hand, with_tool = SOFT[name]
            return None, ("shovel" if name in SHOVEL else None), (by_hand, with_tool)
        return None

    def blocked(self, name):
        """Why the player can't work a block now ("" if they can)."""
        from andopy_gui.maker import activities as A
        r = self.rule(name)
        if r is None:
            return "That won't budge."
        src = r[0]
        if src is not None:
            s = W.SOURCES[src]
            if s["tool"] and not A.has(self.game, s["tool"]):
                return f"You need a {W.label(s['tool']).lower()}."
            if A.skill(self.game, s["skill"]) < s["level"]:
                return f"You need {W.label(s['skill'])} level {s['level']}."
        return ""

    def under_piece(self, x, y, z):
        works = getattr(self.game, "works", None)
        if works is None:
            return None
        if self.world.top(x, z) - 1 != y:
            return None
        return works.factory.cells.get((x, z))

    # ------------------------------------------------------------------ working a block
    def use(self):
        """USE with nothing else at hand: starts work on the block in front. True if it did something."""
        from andopy_gui.maker import activities as A
        h = self.aim()
        if h is None:
            return False
        x, y, z = h.block
        name = self.world.blocks[h.id].name
        piece = self.under_piece(x, y, z)
        if piece is not None:
            self.game.say(f"Take up the {piece.label().lower()} first.")
            return True
        why = self.blocked(name)
        if why:
            self.game.say(why)
            return True
        src, tool, strokes = self.rule(name)
        if src is not None:
            n = W.hits(src, self.game.player.skills)
            act = W.activity(src)
        else:
            n = strokes[1] if tool and A.has(self.game, tool) else strokes[0]
            act = W.activity("dig" if tool == "shovel" else "chop")
        target = _Block((x, y, z), self)
        what = f"Mining: {W.label(name)}" if src else f"Digging: {W.label(name)}"
        A.start_job(self.game, target, act, n, A.STROKE, target.stroke, target.done, what)
        return True

    def swung(self, blade):
        """In a headset: what the player swings (a blows.Blows) works the block it runs into, a stroke a blow."""
        from andopy_gui.maker import activities as A
        def solid(p):
            b = self.world.block(*np.floor(p).astype(int).tolist())
            return b is not None and b.solid

        got = blade.digs(solid)
        if got is None:
            return
        place, way, power = got
        cell = tuple(np.floor(place + way * 0.01).astype(int).tolist())
        if self.world.block(*cell) is None:
            return
        name = self.world.block(*cell).name
        rule = self.rule(name)
        why = "" if rule is None else "First take up what's on it." if self.under_piece(*cell) is not None \
            else self.blocked(name)
        self.game.effect("debris" if source_of(name) else "dust", place, 0.5)
        self.game.play("footstep_stone", 0.6, 0.9, at=place)
        if rule is None or why:
            return self.game.say(why) if why else None
        src, tool, strokes = rule
        n = W.hits(src, self.game.player.skills) if src is not None else \
            strokes[1] if tool and A.has(self.game, tool) else strokes[0]
        had = (self.beaten[1] if self.beaten[0] == cell else 0.0) + max(0.5, power)
        self.beaten = cell, had
        if had >= n:
            self.beaten = None, 0.0
            self.dig(*cell)

    def dig(self, x, y, z, give=True):
        """Takes block (x, y, z) out: gives what it holds (if give) and lets the walk grid, ice and drills
        know. Returns {resource: n} given (None if there was nothing to take)."""
        from andopy_gui.maker import activities as A
        w = self.world
        b = w.block(x, y, z)
        if b is None or b.id == 0 or self.rule(b.name) is None:
            return None
        g = self.game
        if getattr(self.level, "_pristine", None) is None:      # restore() puts it back next play
            self.level._pristine = (w.ids.copy(), w.meta.copy())
        got = {}
        if give:
            src = source_of(b.name)
            rng = random.Random(hash((x, y, z, self.dug)))
            if src == "boulder":                            # a block is one stone, not a boulder's worth
                A.ready(g)
                lv = g.player.skills.level("mining")
                got = {"stone": 1 + (1 if rng.random() < 0.1 * lv else 0)}
                A.xp(g, "mining", 2)
            elif src is not None:
                A.ready(g)
                before = g.player.skills.level(W.SOURCES[src]["skill"])
                got = W.gather(src, g.player.skills, rng, W.SOURCES[src]["tool"])
                after = g.player.skills.level(W.SOURCES[src]["skill"])
                if after > before:
                    g.say(f"{W.label(W.SOURCES[src]['skill'])} is now level {after}!")
                    g.play("skill_up", 0.8)
            elif b.name == "gravel" and rng.random() < 0.3:
                got = {"stone": 1}
            if got:
                A.gained(g, got, "You mine" if src else "You dig up")
        # it bursts into little cubes, towards whoever's in front of it
        away = np.asarray(g.player.pos, float) + (0, 1.2, 0) - (x + 0.5, y + 0.5, z + 0.5)
        w.smash(x, y, z, push=away / max(1.0, float(np.linalg.norm(away))) * 1.2)
        w.step(None)
        self.dug += 1
        self.game.company.order("dug", [int(x), int(y), int(z)])
        self.changed([(x, z)])
        centre = np.array([x + 0.5, y + 0.5, z + 0.5], dtype=np.float32)
        g.effect("debris" if source_of(b.name) else "dust", centre, 1.0)
        return got

    def changed(self, columns):
        """After blocks change: the walk grid, the ice's map and the drills' ore catch up."""
        self.level.blocks_changed()
        ice = getattr(self.game, "block_ice", None)
        if ice is not None:
            ice._scan()
        works = getattr(self.game, "works", None)
        if works is not None:
            works.ground_changed(columns)

    def step(self, dt):
        """Each frame: which block is outlined (the one being worked, else the one USE would work)."""
        job = getattr(self.game.player, "job", None)
        if job is not None and isinstance(job["target"], _Block):
            self.level.highlight = job["target"].cell
            return
        works = getattr(self.game, "works", None)
        if (works is not None and (works.building or works.riding is not None)) or not self.game.player.alive:
            self.level.highlight = None
            return
        self.hit = self.aim()
        self.level.highlight = None if self.hit is None else self.hit.block


class _Block:
    """A block being worked: start_job's target."""

    def __init__(self, cell, digging):
        self.cell, self.digging = tuple(int(v) for v in cell), digging
        self.pos = np.array([self.cell[0] + 0.5, self.cell[1] + 0.5, self.cell[2] + 0.5], dtype=np.float32)
        self.id = digging.world.get(*self.cell)

    @property
    def alive(self):
        return self.digging.world.get(*self.cell) == self.id

    def stroke(self, k, n):
        name = self.digging.world.blocks[self.id].name
        self.digging.game.effect("debris" if source_of(name) else "dust", self.pos, 0.6)

    def done(self):
        self.digging.dig(*self.cell)
