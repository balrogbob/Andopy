"""What's worked on in the workshop: a piece (procibattle.clay) that floats over the bench, the tools for it, and the
panel that they're on. It knows nothing of hands and mice: workshop.py says where the tool is.

    b = Bench(shelf, sound)                   # shelf: a pieces.Shelf
    b.press(m), b.drag(m), b.let_go()         # the tool in use: m, a 4x4 matrix in the room, its point at the middle
    b.update()                                # each frame: what has changed is made anew, and sent to the GPU
    b.rows(), b.ghosts()                      # [(Thing, matrix)] of the piece; and of what's only shown to help
    b.window(at, size)                        # the panel, in the ImGui frame

While a stroke goes on it's shown at once, a bit at a time; when it's done all of it is one step, and one to undo.
hold is where the piece is: a matrix from its own metres to the room's.
"""
import math
import os
import re
import time

import numpy as np

from andopy_gui import carried, imgui, pieces, vr
from andopy_gui.maker import hifi_view
from procibattle import clay, made
from procibattle.clay import ClayError
from procibattle.hifi import surfaces
from procibattle.hifi.geo import Solid, place, sides

TOOLS = (("clay", "Clay", "Hold it down and draw with it"),
         ("ball", "Ball", "Press for one, or draw it out"),
         ("box", "Box", "Press for one, or draw it from corner to corner"),
         ("can", "Can", "Press for one, or draw it from end to end"),
         ("cubes", "Cubes", "Hold it down to lay them"),
         ("smooth", "Smooth", "Rub over it"), ("pull", "Pull", "Take hold of it, and draw it out"))
HOWS = (("add", "Add"), ("cut", "Cut"), ("paint", "Paint"), ("hard", "Sharp"))
FINE = (("Tiny", 0.0025, 0.005), ("Hand sized", 0.005, 0.01), ("As big as you", 0.012, 0.03), ("A car", 0.03, 0.08),
        ("A house", 0.08, 0.25))                         # how fine clay is, and how big cubes are
USES = (("part", "A part"), ("weapon", "A weapon"), ("vehicle", "A vehicle"), ("outfit", "Something to wear"),
        ("avatar", "Somebody to be"))
USUAL = {"part": 1, "weapon": 1, "vehicle": 3, "outfit": 2, "avatar": 2}        # and which of FINE each begins with
COLOURS = {
    "clay": ("paint", (0.72, 0.42, 0.30)), "white": ("paint", (0.86, 0.85, 0.82)),
    "black": ("paint", (0.06, 0.06, 0.07)), "red": ("paint", (0.70, 0.09, 0.08)),
    "orange": ("paint", (0.90, 0.42, 0.08)), "yellow": ("paint", (0.93, 0.76, 0.16)),
    "green": ("paint", (0.16, 0.48, 0.20)), "blue": ("paint", (0.12, 0.28, 0.66)),
    "purple": ("paint", (0.42, 0.18, 0.56)), "skin": ("skin", (0.72, 0.51, 0.38)),
    "cloth": ("cloth", (0.34, 0.36, 0.44)), "wood": ("composite", (0.40, 0.24, 0.13)),
    "steel": ("metal", (0.62, 0.64, 0.68)), "gold": ("metal", (0.88, 0.66, 0.28)),
    "glass": ("glass", (0.45, 0.62, 0.70)), "glow": ("lit", (0.35, 0.80, 1.0), 3.0)}
MATERIALS = (("paint", "Paint"), ("metal", "Metal"), ("cloth", "Cloth"), ("skin", "Skin"), ("rubber", "Rubber"),
             ("composite", "Dull"), ("shell", "Shell"), ("rock", "Rock"), ("plant", "Leaf"), ("glass", "Glass"),
             ("lit", "Glowing"))
AT = np.array((0.0, 1.18, 0.0))                          # where a piece floats, over the bench
BLOCK = 4                                                # so many chunks along go to the GPU as one
LEAST, MOST = 0.002, 0.12                                # how big a tool can be, in the room


def look(rows, colours):
    """A Thing's arrays of chunks: [(points, normals, colour numbers, triangles)], and a piece's colours."""
    n, idx = 0, []
    for p, _, _, t in rows:
        idx.append(np.asarray(t) + n)
        n += len(p)
    p, nor, c = (np.concatenate([r[k] for r in rows]) for k in (0, 1, 2))
    idx = np.concatenate(idx)
    rgb = np.array([v[1] for v in colours.values()], float)
    mat = np.array([(surfaces.INDEX[v[0]], v[2] if len(v) > 2 else 0.0) for v in colours.values()], float)
    k = c[idx]
    odd = (mat[k] != mat[k[:, :1]]).any((1, 2))          # triangles where two materials meet: they're one of them
    if odd.any():
        i = idx[odd]
        one = np.sort(c[i], 1)[:, 1]
        m = len(p)
        p, nor, c = np.concatenate([p, p[i].reshape(-1, 3)]), np.concatenate([nor, nor[i].reshape(-1, 3)]), \
            np.concatenate([c, np.repeat(one, 3)])
        idx = np.concatenate([idx[~odd], np.arange(3 * len(i)).reshape(-1, 3) + m])
    p, nor, uv, idx, c = sides(p, nor, idx, c)
    return dict(pos=p, nor=nor, uv=uv, col=np.concatenate([rgb[c], np.ones((len(c), 1))], 1), mat=mat[c],
                idx=idx.astype(np.uint32))


def _wire(s, kind, c):
    """A tool's outline, 1 in radius or 1 long."""
    t = np.linspace(0.0, 2 * math.pi, 33)
    ring = np.stack([np.cos(t), np.sin(t), np.zeros_like(t)], 1)
    if kind == "box":
        for a in range(3):
            for x in (-0.5, 0.5):
                for y in (-0.5, 0.5):
                    s.tube([np.roll((z, x, y), a) for z in (-0.5, 0.5)], 0.018, c, 6)
        return
    for q in ((ring, np.roll(ring, 1, 1), np.roll(ring, 2, 1)) if kind == "ball" else
              [ring[:, [0, 2, 1]] + (0, y, 0) for y in (-0.5, 0.5)]):
        s.tube(q, 0.030, c, 6)
    if kind == "can":
        for x, z in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            s.tube([(x, -0.5, z), (x, 0.5, z)], 0.030, c, 6)


class Bench:
    """See the module's doc."""

    def __init__(self, shelf, sound=lambda name, volume=0.5, pitch=1.0: None):
        self.shelf, self.sound = shelf, sound
        self.tool, self.how, self.size, self.melt, self.mirror, self.snap = "clay", "add", 0.015, True, False, False
        self.colour, self.tip = "clay", None             # and where the tool is, in the room, if it's anywhere
        self.said, self._said_at = "", -99.0
        self.log, self.gone = [], []                     # what's been done, to undo; and undone, to do again
        self.meshes, self.things, self._things = {}, {}, {}
        self.who, self.changed = None, False             # whom it's for: (a Person, Things, whether posed)
        self._stroke = None
        self._page, self._kit, self._found, self._list = "Tools", None, None, 0
        self.new("part")

    # ------------------------------------------------------------------ which piece it is
    def new(self, use="part", fine=None):
        self.save()
        _, grid, block = FINE[USUAL[use] if fine is None else fine]
        self._begin(clay.Piece(pieces.new_name(use, self.shelf.names), COLOURS, grid, block, use))
        self.piece.part("head" if use == "avatar" else "chest" if use == "outfit" else "body")
        self.part = self.piece.parts[0]
        self.reset()

    def _begin(self, piece):
        for t in self.things.values():
            t.delete()
        self.piece, self.meshes, self.things, self.log, self.gone = piece, {}, {}, [], []
        self.part, self._stroke, self.changed = piece.parts[0] if piece.parts else None, None, False
        if self.colour not in piece.colours:
            self.colour = next(iter(piece.colours))

    def open(self, name):
        """One from the shelf. Whether it could be."""
        self.save()
        try:
            piece = self.shelf.open(name)
        except Exception as e:  # noqa: BLE001  (its .py is a program: anything may be the matter)
            self.say(f"{name}: {e}")
            return False
        self._begin(piece)
        if self.part is None:
            self.part = piece.part("body")
        for part in piece.parts:
            part._touch("clay", part.clay.chunks)
            part._touch("cubes", part.cubes.chunks)
            part.dirty.add(("hard", None))
        self.reset()
        self.sound("discovery", 0.3)
        return True

    def save(self):
        """Keeps it, if anything's been made. Whether that went well."""
        if not self.changed or not any(p.steps for p in self.piece.parts):
            return True
        try:
            self.shelf.keep(self.piece, str(vr.settings().get("maker") or ""))
        except (OSError, ClayError) as e:
            self.say(f"It couldn't be written: {e}")
            return False
        self.changed = False
        return True

    def reset(self):
        """The piece over the bench, as big as is good to work on, its front to who's before it."""
        k = min(1.0, 0.005 / self.piece.grid)
        b = self.piece.bounds()
        mid = np.zeros(3)
        if self.piece.use in ("outfit", "avatar"):
            mid, k = np.array((0.0, 1.0, 0.0)), 0.42
        elif b is not None:
            mid, wide = (b[0] + b[1]) / 2, float((b[1] - b[0]).max())
            k = min(1.0 if wide < 0.8 else 0.8 / wide, 0.012 / self.piece.grid)
            k = max(k, min(3.0, 0.12 / max(wide, 1e-3)))
        self.hold = place(AT) @ np.diag((k, k, k, 1.0)) @ place(-mid)

    scale = property(lambda self: float(np.linalg.norm(self.hold[:3, 0])), doc="The room's metres to one of its own.")

    def say(self, text):
        self.said, self._said_at = str(text), time.perf_counter()

    # ------------------------------------------------------------------ the tool
    def _in(self, m):
        """A place in the room, as one in the part: (where, the way it's turned)."""
        q = np.linalg.inv(self.hold) @ np.asarray(m, float)
        r = q[:3, :3] / np.linalg.norm(q[:3, 0])
        t = made.turned(self.part.turn)
        p, r = t.T @ (q[:3, 3] - self.part.at), t.T @ r
        if self.snap:
            p = np.round(p / (2 * self.piece.grid)) * 2 * self.piece.grid
            r = made.turned([round(v / 15.0) * 15.0 for v in made.turn_of(r)])
        return p, r

    @property
    def radius(self):
        """How big the tool is, in the piece's metres."""
        return min(4.0, max(self.piece.grid * 0.6, self.size / self.scale))

    def _step(self, name, **fields):
        how = fields.get("how", "add")
        c = -1 if how == "cut" or name in ("smooth", "pull") else self.piece.number(self.colour)
        return clay.step(name, c, mirror=self.mirror, **fields)

    def press(self, m):
        """The tool's put to work there."""
        self.let_go()
        p, r = self._in(m)
        self._stroke = dict(at=[p], turn=r, was={}, live=[], now=p, cells=set(), size=self.radius, time=0.0)
        self._go(p, True)

    def drag(self, m):
        if self._stroke is None:
            return
        p, r = self._in(m)
        self._stroke["now"] = p
        if self.tool in ("ball", "box", "can") and len(self._stroke["at"]) == 1 and not self._far(p):
            self._stroke["turn"] = r
        self._go(p)

    def _far(self, p):
        return np.linalg.norm(p - self._stroke["at"][0]) > max(0.7 * self._stroke["size"], 2 * self.piece.grid)

    def _go(self, p, first=False):
        q, t = self._stroke, self.tool
        r, last = q["size"], q["at"][-1]
        gone = float(np.linalg.norm(p - last))
        try:
            if t == "clay":
                if first or gone > max(0.45 * r, 0.75 * self.piece.grid):
                    if not first:
                        q["at"].append(p)
                    if self.how != "hard" and len(q["at"]) < clay.MOST_POINTS:
                        self._live([self._clay([last, p] if not first else [p])])
            elif t == "smooth":
                if first or gone > 0.4 * r or time.perf_counter() - q["time"] > 0.15:
                    q["at"].append(p)
                    q["time"] = time.perf_counter()
                    s = self._step("smooth", at=p, radius=max(r * 1.6, 3 * self.piece.grid), much=0.6)
                    q["live"].append(s)
                    self._live([s])
            elif t == "pull":
                if gone > 0.3 * self.piece.grid:
                    q["at"] = [q["at"][0], p]
                    self._back()
                    self._live([self._pulled(p)])
            elif t == "cubes":
                self._lay(last, p)
                q["at"].append(p)
        except ClayError as e:
            self.say(e)

    def _clay(self, points):
        r = self._stroke["size"]
        return self._step("stroke", points=points, radius=r, end=r, how=self.how,
                          melt=min(1.0, r * 0.8) if self.melt and self.how == "add" else 0.0)

    def _pulled(self, p):
        a = self._stroke["at"][0]
        return self._step("pull", at=a, by=np.clip(p - a, -5, 5), radius=max(self._stroke["size"] * 1.8,
                                                                            3 * self.piece.grid))

    def _lay(self, a, b):
        """Cubes along the way from a to b, as many wide as the tool is."""
        size, q = self.piece.block, self._stroke
        n = max(1, math.ceil(float(np.linalg.norm(b - a)) / (size * 0.5)))
        w = max(1, int(round(2 * q["size"] / size)))
        steps = []
        for k in range(n + 1):
            lo = tuple(np.floor((a + (b - a) * k / n) / size - (w - 1) / 2).astype(int).tolist())
            if lo not in q["cells"]:
                q["cells"].add(lo)
                steps.append(self._step("blocks", lo=lo, hi=tuple(v + w - 1 for v in lo), how=self._laid()))
        q["live"] += steps
        self._live(steps)

    def _laid(self):
        return "add" if self.how == "hard" else self.how

    def _live(self, steps):
        """Does steps that aren't the piece's yet, and keeps what was there."""
        for s in steps:
            for grid, k, c in self.part._apply(s):
                self._stroke["was"].setdefault((grid, k), c)

    def _back(self):
        """All as it was before the stroke."""
        for (grid, k), c in self._stroke["was"].items():
            chunks = getattr(self.part, grid).chunks
            if c is None:
                chunks.pop(k, None)
            else:
                chunks[k] = c
            self.part._touch(grid, [k])
        self._stroke["was"] = {}

    def let_go(self):
        """What it did is the piece's."""
        q = self._stroke
        if q is None:
            return
        self._back()
        t, a, b, r, steps = self.tool, q["at"][0], q["now"], q["size"], []
        try:
            if t == "clay":
                steps = [self._clay(clay.fewer_points(q["at"][:clay.MOST_POINTS], self.piece.grid * 0.25))]
            elif t == "pull":
                steps = [self._pulled(q["at"][-1])] if len(q["at"]) > 1 else []
            elif t in ("smooth", "cubes"):
                steps = q["live"]
                if t == "cubes" and len(steps) > 1:
                    steps = self._joined(steps)
            else:
                steps = [self._shape(t, a, b, r, q["turn"])]
            self._stroke = None
            self.do(steps)
            self.sound("ui_click", 0.25, 1.3 if self.how != "cut" else 0.8)
        except ClayError as e:
            self.say(e)
        self._stroke = None

    def _joined(self, steps):
        """Many cubes, as few boxes."""
        a = np.array([s.numbers[:6] for s in steps]).astype(int)
        lo, hi = a[:, :3].min(0), a[:, 3:].max(0) + 1
        if np.prod(hi - lo) > 200_000:
            return steps
        cells = np.zeros(hi - lo, np.uint8)
        for q in a:
            cells[tuple(slice(x, y + 1) for x, y in zip(q[:3] - lo, q[3:] - lo))] = 1
        return [self._step("blocks", lo=lo + x, hi=lo + y, how=self._laid()) for x, y, _ in clay.boxes(cells)]

    def _shape(self, t, a, b, r, turn):
        """The step of a ball, a box or a can that's drawn out from a to b, or just put at a."""
        more = dict(how=self.how, melt=min(1.0, r * 0.5) if self.melt and self.how == "add" else 0.0)
        out = b - a
        far = float(np.linalg.norm(out))
        if far <= max(0.7 * r, 2 * self.piece.grid):
            size = (r, r, r) if t == "ball" else (2 * r,) * 3 if t == "box" else (r, r, 2 * r)
            return self._step(t, at=a, size=size, turn=made.turn_of(turn), **more)
        if t == "ball":
            return self._step(t, at=a, size=(min(far, clay.FAR),) * 3, **more)
        if t == "box":
            return self._step(t, at=(a + b) / 2, size=np.maximum(np.abs(out), 2 * self.piece.grid), **more)
        y = out / far
        x = np.cross((0.0, 0.0, 1.0), y)
        x = np.array((1.0, 0.0, 0.0)) if np.linalg.norm(x) < 1e-6 else x / np.linalg.norm(x)
        return self._step(t, at=(a + b) / 2, size=(r, r, far),
                          turn=made.turn_of(np.stack([x, y, np.cross(x, y)], 1)), **more)

    # ------------------------------------------------------------------ doing and undoing
    def do(self, steps, part=None):
        """Steps, that are undone together."""
        part, n = part or self.part, 0
        try:
            for s in steps:
                part.do(s)
                n += 1
        finally:
            if n:
                self.log.append((part, n))
                self.gone, self.changed = [], True

    def whole(self, part, change):
        """Something done to all of a part: change()."""
        was = list(part.steps)
        try:
            change()
        except ClayError as e:
            part.again(was)
            return self.say(e)
        self.log.append((part, was))
        self.gone, self.changed = [], True

    def undo(self):
        self.let_go()
        while self.log and self.log[-1][0] not in self.piece.parts:
            self.log.pop()
        if not self.log:
            return self.say("There's nothing more to undo")
        part, n = self.log.pop()
        if isinstance(n, int):
            some = [part.undo() for _ in range(n)][::-1]
            part.undone = []
            self.gone.append((part, some, None))
        else:
            self.gone.append((part, None, list(part.steps)))
            part.again(n)
        self.part, self.changed = part, True
        self.sound("ui_click", 0.3, 0.7)

    def redo(self):
        self.let_go()
        if not self.gone:
            return
        gone = self.gone[:-1]
        part, some, steps = self.gone[-1]
        if some is not None:
            self.do(some, part)
        else:
            self.whole(part, lambda: part.again(steps))
        self.gone = gone
        self.sound("ui_click", 0.3, 1.1)

    # ------------------------------------------------------------------ other models
    def add_made(self, m, scale=1.0):
        """Another model (a made.Made), as parts of this piece."""
        n = len(self.piece.parts)
        try:
            new = self.piece.add_model(m, scale=scale)
        except ClayError as e:
            del self.piece.parts[n:]
            return self.say(e)
        if new:
            self.part, self.changed = new[0], True
            self.log += [(p, len(p.steps)) for p in new]
            self.gone = []
            self.sound("discovery", 0.3)

    def bring(self, file):
        """A model from another program: a file in the pieces folder."""
        from andopy_gui import bringin
        try:
            self.add_made(bringin.load(os.path.join(self.shelf.where, file)))
        except Exception as e:  # noqa: BLE001  (whatever may be wrong with somebody's file)
            self.say(f"{file}: {e}")

    # ------------------------------------------------------------------ how it's seen
    def update(self, seconds=0.006):
        """Makes what's changed anew: for so long, and the rest next time, so that no frame's kept waiting."""
        until, touched = time.perf_counter() + seconds, set()
        near = None if self.tip is None else self._in(self.tip)[0] / (self.piece.grid * clay.C)
        for part in self.piece.parts:
            todo = [k for k in part.dirty if k[1] is None or (id(part), k) in self.meshes or
                    self._there(part, k)]
            part.dirty.clear()
            if near is not None and len(todo) > 30:
                todo.sort(key=lambda k: 0.0 if k[1] is None else float(np.abs(np.array(k[1]) - near).sum()))
            for i, k in enumerate(todo):
                if i and time.perf_counter() > until:
                    part.dirty.update(todo[i:])
                    break
                mesh = part.chunk(k)
                if mesh is None:
                    if self.meshes.pop((id(part), k), None) is None:
                        continue
                else:
                    self.meshes[id(part), k] = mesh
                touched.add(self._group(part, k))
        here = {id(p) for p in self.piece.parts}
        for k in [k for k in self.meshes if k[0] not in here]:
            touched.add(self._group_of(k))
            del self.meshes[k]
        if touched:
            rows = {}
            for k, mesh in self.meshes.items():
                if self._group_of(k) in touched:
                    rows.setdefault(self._group_of(k), []).append(mesh)
            for t in touched:
                if t in self.things:
                    self.things.pop(t).delete()
                if t in rows:
                    self.things[t] = hifi_view.Thing(look(rows[t], self.piece.colours))

    @staticmethod
    def _there(part, k):
        """Whether anything's near a chunk: most of those round a stroke are empty."""
        chunks, (x, y, z) = getattr(part, k[0]).chunks, k[1]
        return k[1] in chunks or k[0] == "clay" and any(
            (x + a, y + b, z + c) in chunks for a in (-1, 0, 1) for b in (-1, 0, 1) for c in (-1, 0, 1))

    def _group(self, part, k):
        return self._group_of((id(part), k))

    @staticmethod
    def _group_of(k):
        part, (kind, at) = k
        return part, kind, None if at is None else tuple(v // BLOCK for v in at)

    def recolour(self):
        """A colour's been mixed anew: all of it is sent again."""
        for part in self.piece.parts:
            part.dirty |= {k for i, k in self.meshes if i == id(part)}
        self.changed = True

    def _places(self):
        out = {}
        for p in self.piece.parts:
            m = np.eye(4)
            m[:3, :3], m[:3, 3] = made.turned(p.turn), p.at
            out[id(p)] = self.hold @ m
        return out

    def rows(self):
        at = self._places()
        return [(t, at[k[0]]) for k, t in self.things.items() if k[0] in at]

    def _thing(self, key, build):
        if key not in self._things:
            s = Solid()
            build(s)
            self._things[key] = hifi_view.Thing(s.arrays())
        return self._things[key]

    def ghosts(self):
        """[(Thing, matrix[, pose])]: the tool's end, a shape that's being drawn out, and who or what it's made for."""
        out, use = [], self.piece.use
        c = (1.0, 0.35, 0.25) if self.how == "cut" else tuple(self.piece.colours[self.colour][1])
        c = ("lit", tuple(round(0.25 + 0.75 * v, 1) for v in c), 0.7)
        t = self.tool
        kind = {"box": "box", "can": "can", "cubes": "box"}.get(t, "ball")
        if t in ("smooth", "pull"):
            c = ("lit", (0.7, 0.9, 1.0), 0.7)
        thing = self._thing((kind, c), lambda s: _wire(s, kind, c))
        at = self.hold @ self._part_matrix()
        q = self._stroke
        if q is not None and t in ("ball", "box", "can"):
            try:
                rows = [self._shape(t, q["at"][0], q["now"], q["size"], q["turn"])]
            except ClayError:
                rows = []
        elif self.tip is not None:
            p, r = self._in(self.tip)
            size = self.radius
            if t == "cubes":
                b, w = self.piece.block, max(1, int(round(2 * size / self.piece.block)))
                lo = np.floor(p / b - (w - 1) / 2)
                m = np.eye(4)
                m[:3, :3], m[:3, 3] = np.eye(3) * w * b * 1.02, (lo + w / 2) * b
                return out + self._for(use) + [(thing, at @ m)]
            if t in ("ball", "box", "can"):
                rows = [self._shape(t, p, p, size, r)]
            else:
                k = size * {"smooth": 1.6, "pull": 1.8}.get(t, 1.0)
                m = np.eye(4)
                m[:3, :3], m[:3, 3] = np.eye(3) * k, p
                return out + self._for(use) + [(thing, at @ m)]
        else:
            rows = []
        for s in rows:
            size, m = s.get("size"), np.eye(4)
            size = size if t != "can" else (size[0], size[2], size[0])
            m[:3, :3], m[:3, 3] = made.turned(s.get("turn")) * size, s.get("at")
            out.append((thing, at @ m))
        return out + self._for(use)

    def _part_matrix(self):
        m = np.eye(4)
        m[:3, :3], m[:3, 3] = made.turned(self.part.turn), self.part.at
        return m

    def _for(self, use):
        """Who or what it's made for: somebody to dress, a grip, or the ground."""
        soft = ("lit", (0.55, 0.65, 0.85), 0.35)
        if use in ("outfit", "avatar") and self.who is not None:
            who, things, posed = self.who
            pose = (np.tile(np.eye(4)[:3], (len(who.joints), 1, 1)), ) if posed else ()
            return [(t, self.hold, *pose) for t in things]

        def grip(s):
            s.box((0.028, 0.10, 0.04), soft, 0.008, (0, -0.045, -0.005), matrix=place(pitch=12))
            s.tube([(0, 0.038, 0.05), (0, 0.038, 0.16)], 0.003, soft, 8)
            s.lathe([(0.010, 0.0), (0.0, 0.03)], soft, 12, place((0, 0.038, 0.16), pitch=90))

        def ground(s):
            s.disc(1.0, soft, (0, 0, 0), sides=48, hole=0.985)
            s.tube([(0, 0, 0.6), (0, 0, 0.92)], 0.008, soft, 8)
            s.lathe([(0.03, 0.0), (0.0, 0.08)], soft, 12, place((0, 0, 0.92), pitch=90))
        if use == "weapon":
            return [(self._thing("grip", grip), self.hold)]
        if use == "vehicle":
            k = max(0.5, 80 * self.piece.grid)
            return [(self._thing("ground", ground), self.hold @ np.diag((k, k, k, 1.0)))]
        return []

    # ------------------------------------------------------------------ the panel
    def window(self, at, size, done=None):
        """In an ImGui frame: at (left, top, wide, high) in pixels, letters size high. done: what the way out's called,
        if it has one. Whether that's been pressed."""
        F, C = imgui.WindowFlags_, imgui.Cond_
        imgui.push_font(imgui.get_font(), size / imgui.get_style().font_scale_dpi)
        imgui.set_next_window_pos(at[:2], C.always)
        imgui.set_next_window_size(at[2:], C.always)
        imgui.begin("The workshop###bench", None, F.no_collapse | F.no_move | F.no_resize | F.no_saved_settings |
                    F.no_nav | F.no_docking)
        wide = imgui.get_content_region_avail()[0]
        pages = ("Tools", "Colours", "Parts", "Models", "Piece")
        for i, name in enumerate(pages):
            if i:
                imgui.same_line(0, size * 0.15)
            if self._button(name, name == self._page, ((wide - size * 0.6) / len(pages), size * 1.9)):
                self._page = name
        imgui.separator()
        foot = size * (4.2 if done is None else 6.8)
        if imgui.begin_child("page", (0, -foot)):
            getattr(self, "_" + self._page.lower())(size, imgui.get_content_region_avail()[0])
        imgui.end_child()
        half = (wide - size * 0.4) / 2
        if imgui.button("Undo", (half, size * 2.0)):
            self.undo()
        imgui.same_line(0, size * 0.4)
        imgui.begin_disabled(not self.gone)
        if imgui.button("Redo", (half, size * 2.0)):
            self.redo()
        imgui.end_disabled()
        fresh = time.perf_counter() - self._said_at < 8.0
        imgui.text_wrapped(self.said if fresh else self._about())
        out = done is not None and imgui.button(done, (-1, size * 2.0))
        imgui.end()
        imgui.pop_font()
        return out

    def _about(self):
        n = sum(len(p.steps) for p in self.piece.parts)
        return f"{self.piece.name}: {n} step{'s' if n != 1 else ''}"

    @staticmethod
    def _button(name, on, size):
        if on:
            imgui.push_style_color(imgui.Col_.button, (0.80, 0.52, 0.20, 1.0))
        hit = imgui.button(name, size)
        if on:
            imgui.pop_style_color()
        return hit

    def _grid(self, rows, now, wide, size, along):
        """Buttons to choose one of: the one that's been pressed, or None."""
        out, w = None, (wide - size * 0.25 * (along - 1)) / along
        for i, (key, name, *_) in enumerate(rows):
            if i % along:
                imgui.same_line(0, size * 0.25)
            if self._button(f"{name}##{key}", key == now, (w, size * 2.0)):
                out = key
        return out

    def _tools(self, size, wide):
        self.pick(self._grid(TOOLS, self.tool, wide, size, 3))
        imgui.text_disabled(next(q[2] for q in TOOLS if q[0] == self.tool))
        self.how = self._grid(HOWS, self.how, wide, size, 4) or self.how
        imgui.set_next_item_width(wide * 0.62)
        changed, mm = imgui.slider_float("Size", self.size * 1000.0, LEAST * 1000, MOST * 1000, "%.0f mm")
        if changed:
            self.resize(mm / 1000.0 / self.size)
        _, self.mirror = imgui.checkbox("Both sides alike", self.mirror)
        _, self.melt = imgui.checkbox("Melts in", self.melt)
        imgui.same_line()
        _, self.snap = imgui.checkbox("In line", self.snap)

    def pick(self, tool):
        if tool is not None and tool != self.tool:
            self.let_go()
            self.tool = tool

    def resize(self, by):
        self.size = max(LEAST, min(MOST, self.size * by))

    def _colours(self, size, wide):
        n, w = 6, (wide - size * 0.25 * 5) / 6
        for i, (name, c) in enumerate(self.piece.colours.items()):
            if i % n:
                imgui.same_line(0, size * 0.25)
            on = name == self.colour
            if on:
                imgui.push_style_var(imgui.StyleVar_.frame_border_size, max(2.0, size * 0.16))
                imgui.push_style_color(imgui.Col_.border, (1.0, 0.85, 0.5, 1.0))
            if imgui.color_button(name, (*c[1], 1.0), 0, (w, size * 1.9)):
                self.colour = name
            if on:
                imgui.pop_style_color()
                imgui.pop_style_var()
        c = self.piece.colours[self.colour]
        glow = c[2] if len(c) > 2 else 0.0
        kinds = [k for k, _ in MATERIALS]
        i = kinds.index(c[0]) if c[0] in kinds else 0
        new = None
        for sign, by in (("<", -1), (">", 1)):
            if imgui.button(f"{sign}##stuff", (size * 2.2, size * 1.9)):
                k = kinds[(i + by) % len(kinds)]
                new = k, c[1], glow or 2.5 if k == "lit" else 0.0
            imgui.same_line()
        imgui.align_text_to_frame_padding()
        imgui.text(dict(MATERIALS).get(c[0], c[0].capitalize()))
        rgb = list(c[1])
        for k, name in enumerate(("Red", "Green", "Blue")):
            imgui.set_next_item_width(wide * 0.62)
            changed, v = imgui.slider_float(name, rgb[k], 0.0, 1.0, "%.2f")
            if changed:
                rgb[k] = v
                new = c[0], tuple(rgb), glow
        if glow:
            imgui.set_next_item_width(wide * 0.62)
            changed, v = imgui.slider_float("Glow", glow, 0.1, 10.0, "%.1f")
            if changed:
                new = c[0], c[1], v
        if new is not None:
            self.piece.colour(self.colour, *new)
            self.recolour()
        if len(self.piece.colours) < clay.MOST_COLOURS and imgui.button("Another colour like it", (-1, size * 1.9)):
            k = len(self.piece.colours) + 1
            while f"colour {k}" in self.piece.colours:
                k += 1
            self.colour = self.piece.colour(f"colour {k}", *c)

    def _parts(self, size, wide):
        worn = self.piece.use in ("outfit", "avatar")
        if worn:
            imgui.text_disabled("Each part moves with what it's named after")
        if imgui.begin_child("parts", (0, -size * 8.8), True):
            for i, p in enumerate(self.piece.parts):
                if imgui.selectable(f"{p.name}   ({len(p.steps)})##{i}", p is self.part, 0, (0, size * 1.6)):
                    self.let_go()
                    self.part = p
        imgui.end_child()
        half, row = (wide - size * 0.4) / 2, size * 1.9
        if imgui.button("New part", (half, row)):
            self.new_part()
        imgui.same_line(0, size * 0.4)
        if imgui.button("Throw it out", (half, row)) and len(self.piece.parts) > 1:
            self.let_go()
            self.piece.parts.remove(self.part)
            self.part, self.changed = self.piece.parts[-1], True
        if imgui.button("Into cubes", (half, row)):
            self.whole(self.part, self.part.to_blocks)
        imgui.same_line(0, size * 0.4)
        if imgui.button("Into clay", (half, row)):
            self.whole(self.part, self.part.to_clay)
        if imgui.button("Tidy up", (-1, row)):
            self.tidy()
        imgui.text_disabled("Leaves out the steps that nobody sees")

    def new_part(self):
        taken = {p.name for p in self.piece.parts}
        names = list(pieces.GROUPS) if self.piece.use in ("outfit", "avatar") else []
        name = next((n for n in names if n not in taken), None)
        n = len(taken) + 1
        while name is None or name in taken:
            name, n = f"part {n}", n + 1
        self.let_go()
        try:
            self.part, self.changed = self.piece.part(name), True
        except ClayError as e:
            self.say(e)

    def tidy(self):
        self.let_go()
        n = 0
        for p in self.piece.parts:
            was = list(p.steps)
            less = p.tidy(1.0)
            if less:
                n += less
                self.log.append((p, was))
        self.gone, self.changed = [], True
        self.say(f"{n} step{'s' if n != 1 else ''} fewer" if n else "There was nothing to leave out")

    def _models(self, size, wide):
        """Others' models to build with: the kits', what's on the shelf, and files from other programs."""
        from procibattle import registry
        if self._found is None:
            self._found = {}
            for a in registry.assets():
                self._found.setdefault(a.kit, []).append(a.id)
            self._kit = "kitbash" if "kitbash" in self._found else next(iter(self._found))
        kits = ["your pieces", "your files", *sorted(self._found)]
        i = kits.index(self._kit) if self._kit in kits else 0
        for sign, by in (("<", -1), (">", 1)):
            if imgui.button(f"{sign}##kit", (size * 2.2, size * 1.9)):
                self._kit = kits[(i + by) % len(kits)]
            imgui.same_line()
        imgui.align_text_to_frame_padding()
        imgui.text(self._kit.replace("_", " ").capitalize())
        if imgui.begin_child("models", (0, 0), True):
            if self._kit == "your files":
                files = self.shelf.sources()
                imgui.text_wrapped("A .glb, .gltf or .obj that's put in this folder is here to add:")
                imgui.text_wrapped(self.shelf.where)
                for n in files:
                    if imgui.button(n, (-1, size * 1.8)):
                        self.bring(n)
            elif self._kit == "your pieces":
                for n in self.shelf.names:
                    if n != self.piece.name and imgui.button(n, (-1, size * 1.8)):
                        try:
                            self.add_made(self.shelf.open(n).made())
                        except Exception as e:  # noqa: BLE001
                            self.say(f"{n}: {e}")
            else:
                for n in self._found.get(self._kit, ()):
                    if imgui.button(n.split("/", 1)[-1].replace("_", " "), (-1, size * 1.8)):
                        try:
                            self.add_made(clay.kit(n))
                        except Exception as e:  # noqa: BLE001  (not every asset is a model)
                            self.say(f"{n}: {e}")
        imgui.end_child()

    def _piece(self, size, wide):
        p, row, half = self.piece, size * 1.9, (wide - size * 0.4) / 2
        imgui.set_next_item_width(wide * 0.62)
        changed, name = imgui.input_text("Name", p.name)
        if changed:
            self.rename(name)
        if imgui.button("Another name", (half, row)):
            self.rename(pieces.new_name(p.use, self.shelf.names))
        imgui.same_line(0, size * 0.4)
        if imgui.button("Keep it", (half, row)):
            self.changed = True
            if self.save():
                self.say(f"It's a program now: {self.shelf.path(p.name)}")
        imgui.set_next_item_width(wide * 0.62)
        by = str(vr.settings().get("maker") or "")
        changed, by = imgui.input_text("Made by", by)
        if changed and (not by or re.fullmatch(r"\w[\w '_-]{0,23}", by)):
            vr.keep(maker=by)
        use = self._grid(USES, p.use, wide, size, 2)
        if use is not None and use != p.use:
            p.use, self.changed = use, True
            if not any(q.steps for q in p.parts):
                self.changed = False
                self.new(use)
        self._use(size, wide)
        imgui.separator()
        imgui.text("A new one")
        for i, (name, _, _) in enumerate(FINE):
            if i % 2:
                imgui.same_line(0, size * 0.4)
            if imgui.button(f"{name}##new", (half, row)):
                self.new(self.piece.use, i)
        if self.shelf.names:
            imgui.text("Or one that you've kept")
            for n in self.shelf.names[:40]:
                if n != p.name and imgui.button(f"{n}##open", (-1, row)):
                    self.open(n)
                    break
        for n, why in self.shelf.wrong.items():
            imgui.text_wrapped(f"{n}: {why}")

    def rename(self, name):
        name = re.sub(r"[^a-z0-9 -]+", "", name.lower()).lstrip(" -")[:32]
        if name and name != self.piece.name:
            self.piece.name, self.changed = name, True

    def _use(self, size, wide):
        """What can be done with it, as what it is."""
        p, row = self.piece, size * 1.9
        if p.use == "weapon":
            imgui.text("Into your bag, to use as")
            kind = self._grid([(k, k.capitalize()) for k in pieces.WEAPONS], None, wide, size, 4)
            if kind is not None:
                self.to_bag(kind)
        elif p.use in ("outfit", "avatar"):
            worn = worn_now()
            on = worn.get(p.use) == p.name
            if imgui.button("Take it off" if on else "Put it on" if p.use == "outfit" else "Be them", (-1, row)):
                self.wear(not on)
        else:
            imgui.text_disabled("For the Game Maker: it's in the" + (" models" if p.use == "part" else " vehicles") +
                                " there")

    def to_bag(self, kind):
        self.changed = True
        if not self.save():
            return
        it = pieces.weapon(self.piece, kind)
        b = carried.bag()
        b.things = [q for q in b.things if q["kind"] != "weapon" or q["look"] != it["look"]]
        if carried.give(it):
            self.say("It's in your bag: it goes through the portals with you")
            self.sound("discovery", 0.4)
        else:
            self.say("Your bag's full")

    def wear(self, on=True):
        self.changed = True
        if on and not self.save():
            return
        worn = worn_now()
        worn[self.piece.use] = self.piece.name if on else ""
        vr.keep(worn=worn, worn_times=int(vr.settings().get("worn_times") or 0) + 1)
        self.say("Have a look in the mirror" if on else "It's off")

    def close(self):
        self.let_go()
        self.save()
        for t in (*self.things.values(), *self._things.values()):
            t.delete()
        self.things, self._things = {}, {}


def worn_now():
    """{"outfit": a piece's name or "", "avatar": another's}: what the player wears of what's been made."""
    d = vr.settings().get("worn")
    d = d if isinstance(d, dict) else {}
    return {k: str(d.get(k) or "") for k in ("outfit", "avatar")}

