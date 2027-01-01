"""Houses, and other buildings, from other programs (.glb, .gltf, .fbx, .obj), as steps of joinery.py: to build on.

    from procibattle import housein
    pack = housein.read("villa.glb")
    print(pack)                               # what came of it
    pack.shell                                # a joinery.Building: walls, floors, roof
    pack.props                                # [Prop]: name, inside, building (it alone), at, turn, loose
    pack.whole()                              # a Building with everything in its place

    python -m procibattle housein villa.glb -o villa/          # shell.py, whole.py, props/chair.py...

Boxes, cylinders, balls and whatever has one outline all the way through come back as what they are. A wall with holes
in it is a wall, and boxes that cut it. A house that's all of one piece, with straight walls, is taken apart into boxes,
and what's open (single sheets) into thin walls and floors. What's none of these stays as it is: a "mesh" step.

What's a thing of its own in the file (a named object, or a separate one) is one here too: what's small, and isn't
called wall, window, stairs or the like, is a prop. One that stands on something is loose: it can be picked up. A door
that's an object by that name becomes a door that opens. If all of it's one object, all of it's the shell.

OBJ files don't say how big a metre is, or which way is up: that's guessed, from the doors if there are any. Pictures
become colours and materials (brick, boards, tiles...). Needs numpy.
"""
import math
import os
import re

import numpy as np

from . import convert, joinery, made, modelin, shapefit
from .hifi import surfaces

SHEET = 0.02                                             # metres: how thick a wall is that's a single sheet
MOST = 40_000                                            # triangles of what stays as it is, all together
MOST_BOXES, MOST_SHEETS = 160, 80                        # of one piece: more, and it stays as it is
SMALL = 3.2                                              # metres: what's longer is no prop, unless its name says so
UNITS = (("metres", 1.0), ("centimetres", 0.01), ("millimetres", 0.001), ("inches", 0.0254), ("feet", 0.3048))
SHELL = (r"walls?|floors?|flooring|roof|ceiling|beams?|columns?|pillars?|stairs?|staircase|steps?|windows?|glass|"
         r"glazing|frames?|foundation|chimney|railings?|rails?|handrail|banister|balcony|porch|deck|slab|gutters?|"
         r"trim|skirting|baseboard|moulding|molding|facade|exterior|interior|house|building|structure|shell|ground|"
         r"terrain|garage|gable|dormer|rafters?|joists?|plaster|bricks?|room|arch|sill|shutters?|lintel|fence|"
         r"driveway|path|patio|doorway|partition|cladding|siding|tiles?")
PROP = (r"chair|stool|armchair|sofa|couch|table|desk|bed|pillow|cushion|lamp|light|bulb|lantern|candle|plant|pot|"
        r"vase|book|books|bookcase|bookshelf|shelf|shelves|cabinet|cupboard|wardrobe|dresser|drawers?|nightstand|"
        r"tv|television|monitor|computer|laptop|keyboard|mouse|phone|radio|speaker|clock|mirror|picture|painting|"
        r"poster|rug|carpet|mat|curtains?|blinds|fridge|refrigerator|oven|stove|cooker|microwave|kettle|toaster|"
        r"sink|tap|toilet|bath|bathtub|shower|basin|washer|dryer|cup|mug|glasses|plate|bowl|bottle|jar|pan|knife|"
        r"fork|spoon|box|crate|barrel|basket|bin|bucket|bench|car|bike|bicycle|mailbox|bush|tree|flower|flowers|"
        r"grill|umbrella|toy|ball|fan|heater|piano|guitar|statue|sculpture|ladder|tool|broom|towel|hammock|swing")
HANGS = (r"curtains?|blinds|painting|picture|poster|mirror|chandelier|sconce|pendant|ceiling|wall|sink|toilet|bath|"
         r"bathtub|tap")
GONE = r"handle|knob|hinge|doorknob|lock"
STUFF = (("brick", r"brick"), ("shingles", r"shingle|slate"), ("tiles", r"tile"),
         ("boards", r"wood|plank|board|oak|pine|parquet|timber|laminate|walnut|birch|cedar"),
         ("blocks", r"block|cobble|masonry|stone ?wall"),
         ("concrete", r"concrete|plaster|stucco|cement|render|drywall|gypsum"), ("rock", r"rock|stone|marble|granite"),
         ("glass", r"glass|glazing"), ("metal", r"metal|steel|iron|chrome|alumin|brass|copper|gold|silver"),
         ("cloth", r"cloth|fabric|leather|cotton|wool|carpet|curtain|linen|velvet"),
         ("plant", r"leaf|leaves|grass|plant|foliage|hedge"), ("paint", r"paint|wall"))

USUAL = {  # what colour things are of which only the name's known
    "brick": (0.60, 0.29, 0.21), "shingles": (0.30, 0.32, 0.36), "tiles": (0.70, 0.66, 0.60),
    "boards": (0.52, 0.35, 0.20), "blocks": (0.60, 0.58, 0.53), "concrete": (0.80, 0.77, 0.70),
    "rock": (0.50, 0.49, 0.46), "glass": (0.45, 0.60, 0.68), "metal": (0.58, 0.60, 0.62),
    "cloth": (0.55, 0.45, 0.38), "plant": (0.22, 0.38, 0.14)}
HUES = {"red": (0.62, 0.14, 0.11), "green": (0.16, 0.38, 0.18), "blue": (0.15, 0.30, 0.55),
        "yellow": (0.86, 0.66, 0.18), "orange": (0.82, 0.42, 0.12), "brown": (0.38, 0.24, 0.14),
        "black": (0.05, 0.05, 0.06), "white": (0.86, 0.85, 0.82), "gr[ae]y": (0.50, 0.50, 0.50),
        "pink": (0.85, 0.50, 0.58), "purple": (0.40, 0.20, 0.50), "gold": (0.80, 0.60, 0.22)}


class Prop:
    """A thing of its own: name; building: it alone, standing at 0, 0, 0; where it stands: at, turn (degrees about Y);
    inside: whether there's a roof over it; loose: whether it stands there and can be taken."""

    def __init__(self, name, building, at, turn, inside, loose):
        self.name, self.building, self.at, self.turn, self.inside, self.loose = name, building, at, turn, inside, loose

    def __repr__(self):
        return f"<{self.name} {'in' if self.inside else 'out'}side at {self.at}>"


class Pack:
    """What came of a file: name, shell, props, size (metres), unit, up, notes."""

    def __init__(self, name):
        self.name, self.shell, self.props, self.notes = name, None, [], []
        self.size, self.unit, self.up, self.scale = (0.0, 0.0, 0.0), "metres", "y", 1.0

    def whole(self):
        """A Building of the shell with all its props in it."""
        b = joinery.Building(self.shell.name, self.shell.colours, shapes=self.shell.shapes)
        b.all(self.shell.steps)
        for p in self.props:
            add(b, p.building, p.at, p.turn, p.name if p.loose else None)
        b._did.clear()
        return b

    def __str__(self):
        def many(b):
            out = {}
            for s in b.steps:
                out[s.name] = out.get(s.name, 0) + 1
            return ", ".join(f"{k} {n}" for k, n in sorted(out.items(), key=lambda q: -q[1])) or "nothing"
        out = [f"{self.name}: " + " x ".join(f"{v:.3g}" for v in self.size) + f" m (across, up, along), in {self.unit}",
               f"  shell: {many(self.shell)}"]
        for where, yes in (("indoors", True), ("outdoors", False)):
            some = [p.name for p in self.props if p.inside == yes]
            if some:
                out.append(f"  {where}: " + ", ".join(some))
        return "\n".join(out + ["  note: " + n for n in self.notes])


def add(b, other, at, turn=0.0, loose=None):
    """Puts one Building's things into another: with their colours and shapes, moved to `at` and turned about Y. loose:
    a name (another's found, if it's taken) for them to go by as one prop. The name."""
    was, looks, n = list(b.colours.items()), [], len(b.steps)
    for k, c in other.colours.items():
        same = next((q for q, d in was if d == c), None)
        if same is None and len(b.colours) >= joinery.MOST_COLOURS:              # (the nearest there is, then)
            same = min(b.colours, key=lambda q: math.dist(b.colours[q][1], c[1]) + (b.colours[q][0] != c[0]) * 0.3)
        if same is None:
            same = _free_name(k, b.colours)
            b.colour(same, *c)
        looks.append(b.number(same))
    shapes, texts = {}, {v: k for k, v in b.shapes.items()}
    for k, v in other.shapes.items():
        shapes[k] = texts.get(v) or b.shape(_free_name(k, b.shapes), v)
    taken = {s.label for s in b.steps} | b.props
    name = _free_name(loose, taken) if loose else ""
    own = {}
    go = np.eye(4)
    go[:3, :3], go[:3, 3] = made.turned((turn, 0, 0)), at
    out = []
    for s in other.steps:
        m = go @ np.block([[made.turned(s["turn"]), np.array(s["at"]).reshape(3, 1)], [np.zeros((1, 3)), 1.0]])
        label = s.label
        if name:
            label = name if not s.of and s.how == "add" else ""
        elif label:
            label = own.setdefault(label, _free_name(label, taken))
        more = {"asset": shapes[s.asset]} if s.name == "mesh" else {"asset": s.asset}
        fields = {**s.fields, "at": tuple(m[:3, 3]), "turn": shapefit.straight(made.turn_of(m[:3, :3]))}
        out.append(joinery.step(s.name, looks[s.colour] if s.colour >= 0 else -1, looks[s.trim] if s.trim >= 0 else -1,
                                label, name if name and s.of else own.get(s.of, s.of), **more, **fields))
    b.all(b.steps[:n] + out)
    if name:
        b.prop(name)
    return name


def _free_name(name, taken):
    k, out = 2, name[:32].strip()
    while out in taken:
        out = f"{name[:28].strip()} {k}"
        k += 1
    return out


def _word(name):
    """A name as joinery has them: "Chair.001" is a chair."""
    s = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", str(name))
    s = re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()
    s = re.sub(r"\b(lod ?\d|geo|mesh|obj|object|low|high|poly|sm|grp|group|node|default|material|low ?poly)\b", " ", s)
    s = re.sub(r"(?<=[a-z]) ?0*\d{1,5}$", "", re.sub(r"\s+", " ", s).strip())
    return s[:28].strip()


PLAIN = r"(cube|box|cylinder|sphere|plane|cone|torus|circle|shape|part|body|component|instance|root|scene|empty|\d+| )*"


def _is(words, name):
    return re.search(rf"\b({words})\b", name) is not None


# --------------------------------------------------------------------------- reading it

class _Object:
    """Nodes that are one thing: name, its nodes, and once it's looked at: points (all its corners), frame."""

    def __init__(self, name, nodes):
        self.name, self.nodes = name, nodes


def _corners(scene, worlds, i):
    n = scene.nodes[i]
    return [p.pos[np.unique(p.tris)] @ worlds[i][:3, :3].T + worlds[i][:3, 3] for p in n.prims if len(p.tris)]


def _up_and_unit(scene, worlds, obj):
    """(up, unit's name, its size, what to say about it), from the doors; or else from how big it all is."""
    doors = []
    for i, n in enumerate(scene.nodes):
        if re.search(r"\bdoor\b", _word(n.name)) and not _is(SHELL + "|" + GONE, re.sub("door", "", _word(n.name))):
            some = _corners(scene, worlds, i)
            if some:
                doors.append(np.ptp(np.concatenate(some), 0))
    up = "y"
    if obj and doors:
        tall = [int(np.argmax(d)) for d in doors]
        up = "z" if tall.count(2) > tall.count(1) else "y"
    if doors:
        high = float(np.median([d[2 if up == "z" else 1] for d in doors]))
        for name, k in UNITS:
            if 1.7 <= high * k <= 3.2:
                return up, name, k
    some = [p for i in range(len(scene.nodes)) for p in _corners(scene, worlds, i)]
    size = np.ptp(np.concatenate(some), 0)
    if obj and not doors and size[1] > 1.2 * max(size[0], size[2]) and size[2] < 0.8 * min(size[0], size[1]):
        up = "z"                                         # (few houses are taller than they're wide and deep)
    big = float(size.max())
    if not obj and big <= 150 or 2.0 <= big <= 60.0:
        return up, "metres", 1.0
    for name, k in UNITS[1:]:
        if 3.0 <= big * k <= 60.0:
            return up, name, k
    return up, "metres", 10.0 / max(big, 1e-9)


class _Reader(convert._Job):
    """convert's reader, with every object as a part of its own, and colours for its pictures."""

    def __init__(self, scene, name, report, scale, up, groups):
        self.groups = groups
        super().__init__(scene, name, report, None, scale, up, False, False, MOST)

    def _is_skin(self, i, prim):
        return False

    def _built(self, i, prim):
        if self.scene.nodes[i].skin is not None and prim.joints is not None:
            p = self._skinned(i, prim)
            return p @ self.fix[:3, :3].T + self.fix[:3, 3]
        return super()._built(i, prim)

    def _parts(self):
        self.names, self.frames, self.into, self.order, self.fold = {}, {}, {}, [], {}
        for k, g in enumerate(self.groups):
            head = max(g.nodes, key=lambda i: sum(len(p.tris) for p in self.scene.nodes[i].prims))
            for i in g.nodes:
                self.into[i] = head
            self.names[head], self.frames[head] = k, convert._rigid(self.fix @ self.rest[head])
            g.frame = self.frames[head]
            self.order.append((head, None))

    def _thin(self):
        pass                                             # (that's done here, in another way)

    def _colour(self, m, rgb=None):
        rgb = np.clip(m.colour if rgb is None else np.asarray(rgb) / 255.0, 0, 1)
        name = _word(m.name)
        kind = next((k for k, words in STUFF if re.search(words, name)), None) or convert._material(m)
        if not m.known:                                  # (it's of the colour such things are, then)
            rgb = next((c for w, c in HUES.items() if re.search(rf"\b{w}\b", name)), None) or \
                USUAL.get(kind if kind != "paint" else "", tuple(rgb))
        if m.glow > 0 or m.clear:
            kind = "lit" if m.glow > 0 else "glass"
        look = (kind if kind in surfaces.INDEX else "paint", tuple(round(float(v), 3) for v in rgb))
        if m.glow > 0:
            look += (round(min(m.glow, 20.0), 2), )
        for n, c in self.colours.items():
            if c[0] == look[0] and c[2:] == look[2:] and max(abs(a - b) for a, b in zip(c[1], look[1])) < 0.03:
                return n
        if re.fullmatch(PLAIN, name) or m.picture is not None and kind not in name:
            name = convert.colour_name(rgb).replace("_", " ")
        n = _free_name(name or "plain", self.colours)
        self.colours[n] = look
        return n


def read(path, name=None, unit=None, up=None, height=None):
    """A Pack of a .glb, .gltf, .fbx or .obj. unit: a name from UNITS, or how many metres one of the file's is; up: "y"
    or "z"; height: metres it should be, instead. modelin.ModelError if there's no building to be made of it."""
    scene = modelin.read(path)
    worlds = scene.worlds()
    if not any(len(p.tris) for n in scene.nodes for p in n.prims):
        raise modelin.ModelError("there's nothing to be seen in it")
    obj = path.lower().endswith(".obj")
    guess = _up_and_unit(scene, worlds, obj)
    up = up or guess[0]
    if unit is None:
        unit, scale = guess[1], guess[2]
    else:
        scale = dict(UNITS).get(unit) or float(unit)
    pack = Pack(joinery._label(_word(name or os.path.splitext(os.path.basename(path))[0]) or "house"))
    if height:
        some = np.concatenate([p for i in range(len(scene.nodes)) for p in _corners(scene, worlds, i)])
        scale = height / max(float(np.ptp(some[:, 2 if up == "z" else 1])), 1e-9)
    pack.unit, pack.up, pack.scale = unit if isinstance(unit, str) and not height else "a size of its own", up, scale
    groups = _objects(scene, worlds, scale, up)
    report = convert.Report()
    job = _Reader(scene, pack.name, report, scale, up, groups)
    pack.size = report.size
    if max(report.size) > joinery.FAR:
        raise modelin.ModelError(f"it's {max(report.size):.0f} m across: that's too big to be a building "
                                 f"(at most {joinery.FAR:.0f})")
    pack.notes += scene.notes
    if len(scene.clips):
        pack.notes.append("what moves in it stands still")
    _Work(pack, job, groups).go()
    return pack


def _objects(scene, worlds, scale, up):
    """[_Object]: which nodes are one thing."""
    nodes, below = scene.nodes, {}
    for i, n in enumerate(nodes):
        below.setdefault(n.parent, []).append(i)
    everything = {}

    def under(i):
        """All the nodes from there down that have something to show."""
        if i not in everything:
            out = [i] if any(len(p.tris) for p in nodes[i].prims) else []
            for k in below.get(i, ()):
                out += under(k)
            everything[i] = out
        return everything[i]
    out, all_ = [], sum(1 for n in nodes if any(len(p.tris) for p in n.prims))

    def take(i):
        some, name = under(i), _word(nodes[i].name)
        if not some:
            return
        if len(some) > 1 and len(some) < all_:
            size = np.ptp(np.concatenate([p for k in some for p in _corners(scene, worlds, k)]), 0) * scale
            small = float(size.max()) <= SMALL and not _is(SHELL, name)
            if (small or _is(PROP, name) and not _is(SHELL, name) and float(size.max()) < 6.0) and \
                    not re.fullmatch(PLAIN, name) and not any(
                        re.search(r"\bdoor\b|\bwalls?\b|\broof\b|\bfloor\b", _word(nodes[k].name)) for k in some):
                out.append(_Object(name, some))
                return
        if i in some:
            out.append(_Object(name, [i]))
        for k in below.get(i, ()):
            take(k)
    for i in below.get(None, ()):
        take(i)
    return out


# --------------------------------------------------------------------------- what each is

class _Work:

    def __init__(self, pack, job, groups):
        self.pack, self.job, self.groups, self.left = pack, job, groups, MOST
        self.colours = dict(job.colours)
        self.to = {k: k for k in self.colours}
        if len(self.colours) > joinery.MOST_COLOURS - 4:
            self._fewer()
        for g in groups:
            g.lumps = []
        for a in job.lumps:
            groups[a.part].lumps.append(a)

    def _fewer(self):
        """At most as many colours as a building may have: the nearest of a kind are one."""
        rows = list(self.colours.items())
        rgb = np.array([c[1] for _, c in rows]) * 255
        kinds = {k: n * 90.0 for n, k in enumerate(sorted({c[0] for _, c in rows}))}
        pal, which = made.fewer(np.column_stack([rgb, [kinds[c[0]] for _, c in rows]]), joinery.MOST_COLOURS - 4)
        heads = {}
        for (k, _), w in zip(rows, which.tolist()):
            self.to[k] = heads.setdefault(w, k)
        self.colours = {k: self.colours[k] for k in heads.values()}

    def go(self):
        pack = self.pack
        for g in self.groups:
            if g.lumps:
                p = np.concatenate([a.pos.reshape(-1, 3) for a in g.lumps])
                yaw = _yaw(g.frame)                      # (which way it faces: it stands upright in its own building)
                g.look = yaw
                q = p @ g.frame[:3, :3].T + g.frame[:3, 3]
                own = q @ yaw
                for a in g.lumps:                        # (from here on its own axes are upright ones)
                    a.pos = (a.pos @ g.frame[:3, :3].T + g.frame[:3, 3]) @ yaw
                g.frame = np.eye(4)
                g.frame[:3, :3] = yaw
                g.lo, g.hi = own.min(0), own.max(0)
                g.box = q.min(0), q.max(0)
        groups = [g for g in self.groups if g.lumps]
        whole = np.min([g.box[0] for g in groups], 0), np.max([g.box[1] for g in groups], 0)
        shell = joinery.Building(pack.name, self.colours)
        self.shell, doors, rest = shell, [], []
        for g in groups:
            d = self._door(g)
            (doors if d else rest).append((g, d))
        gone = 0
        solo = len(rest) < 2 and not doors
        parts = []
        for g, _ in rest:
            size = g.hi - g.lo
            near = [d for d, _ in doors if (g.box[0] > d.box[0] - 0.12).all() and (g.box[1] < d.box[1] + 0.12).all()]
            if near and (_is(GONE, g.name) or max(size) < 0.35):
                gone += 1
                continue
            g.prop = not solo and self._is_prop(g, size, whole)
            parts.append(g)
        if gone:
            pack.notes.append(f"{gone} handles and hinges went: the doors here have their own")
        total = sum(len(a.pos) for g in parts for a in g.lumps)
        self.share = min(1.0, MOST / max(total, 1))
        still, kinds = [g for g in parts if not g.prop], {}
        house = still + [g for g, _ in doors]            # (that's what is to stand in the middle)
        if house:
            mid = -(np.min([g.box[0] for g in house], 0) + np.max([g.box[1] for g in house], 0)) / 2 * (1, 0, 1)
            for g in self.groups:
                if g.lumps:
                    g.frame[:3, 3] += mid
                    g.lo, g.hi = g.lo + mid @ g.look, g.hi + mid @ g.look
                    g.box = g.box[0] + mid, g.box[1] + mid
            doors = [(g, d.but(at=np.array(d["at"]) + mid)) for g, d in doors]
        steps = []
        for g in still:
            steps += self._steps(g, shell, g.frame)
        for g, d in doors:
            steps.append(d)
        roofed = [g for g in still if g.hi[1] > whole[0][1] + 1.8]
        for g in (g for g in parts if g.prop):
            name = joinery._label(g.name if g.name and not re.fullmatch(PLAIN, g.name) else "thing")
            foot = np.array([(g.lo[0] + g.hi[0]) / 2, g.lo[1], (g.lo[2] + g.hi[2]) / 2])
            at = g.look @ foot
            again = self._again(g, pack.props)
            if again:
                like, at, g.look = again
                pack.props.append(self._prop(g, like, at, parts, roofed))
                continue
            back = np.eye(4)
            back[:3, :3], back[:3, 3] = g.look.T, -foot
            b = joinery.Building(name, self.colours)
            b.all(self._steps(g, b, back @ g.frame))
            b._did.clear()
            _only_used(b)
            if not b.steps:
                continue
            key = _same(b)
            like = kinds.get(key)
            if like is None:                             # (the same chair, six times: one, in six places)
                b.name = _free_name(name, {q.name for q in kinds.values()})
                kinds[key] = like = b
            pack.props.append(self._prop(g, like, at, parts, roofed))
        if len(steps) > joinery.MOST_STEPS:
            raise modelin.ModelError(f"it's of {len(steps)} parts: more than a building can have")
        shell.all(steps)
        shell._did.clear()
        _only_used(shell)
        pack.shell = shell
        if self.share < 1.0:
            pack.notes.append(f"its {total} triangles were thinned out")

    def _prop(self, g, like, at, parts, roofed):
        inside = any((g.box[0][[0, 2]] > q.box[0][[0, 2]] - 0.05).all() and
                     (g.box[1][[0, 2]] < q.box[1][[0, 2]] + 0.05).all() and q.box[1][1] > g.box[1][1] - 0.02
                     for q in roofed)
        loose = not _is(HANGS, g.name) and self._stands(g, parts) and float((g.hi - g.lo).max()) < SMALL
        turn = round(math.degrees(math.atan2(g.look[0, 2], g.look[2, 2])), 3) + 0.0
        out = Prop(like.name, like, tuple(np.round(at, 4).tolist()), turn, inside, loose)
        out.group = g
        return out

    @staticmethod
    def _again(g, props):
        """(its Building, where it stands, how it's turned) if there's one just like it already."""
        def corners(g):
            return np.concatenate([a.pos.reshape(-1, 3) @ g.frame[:3, :3].T + g.frame[:3, 3] for a in g.lumps])
        mine, looks = None, [(a.colour, len(a.pos)) for a in g.lumps]
        for q in props:
            if [(a.colour, len(a.pos)) for a in q.group.lumps] != looks:
                continue
            theirs, mine = corners(q.group), corners(g) if mine is None else mine
            got = shapefit.copy_of(theirs, mine, 2e-3 * float(np.linalg.norm(np.ptp(mine, 0))))
            if got and not got[2] and max(abs(got[1][1]), abs(got[1][2])) < 0.05:
                r = made.turned((got[1][0], 0, 0))
                return q.building, r @ (np.array(q.at) - theirs.mean(0)) + got[0], r @ q.group.look
        return None

    # ------------------------------------------------------------------ what an object is
    def _door(self, g):
        """A door's step, if that's what an object is; or None."""
        if not g.lumps or not re.search(r"\bdoor\b", g.name) or _is(GONE + "|frame|garage|sill|mat|bell|cabinet|"
                                                                   r"cupboard|fridge|wardrobe|oven", g.name):
            return None
        size = g.hi - g.lo
        thin, wide = (2, 0) if size[2] <= size[0] else (0, 2)
        if not (0.5 <= size[wide] <= 3.0 and 1.5 <= size[1] <= 3.4 and size[thin] <= 0.45 * size[wide]):
            return None
        foot = np.array([(g.lo[0] + g.hi[0]) / 2, g.lo[1], (g.lo[2] + g.hi[2]) / 2])
        turn = math.degrees(math.atan2(g.look[0, 2], g.look[2, 2])) + (90 if thin == 0 else 0)
        area = {}
        for a in g.lumps:
            much = np.linalg.norm(np.cross(a.pos[:, 1] - a.pos[:, 0], a.pos[:, 2] - a.pos[:, 0]), axis=1).sum()
            area[self.to[a.colour]] = area.get(self.to[a.colour], 0.0) + float(much)
        looks = sorted(area, key=lambda k: -area[k])
        clear = [k for k in looks if self.colours[k][0] == "glass"]
        plain = [k for k in looks if k not in clear] or looks
        number = list(self.colours).index
        return joinery.step("door", number(plain[0]), number(plain[1 if len(plain) == 2 else 0]), at=g.look @ foot,
                            size=(size[wide], size[1], min(max(size[thin], 0.12), 0.4)), turn=(turn, 0, 0),
                            kind="double" if size[wide] > 1.4 else "glazed" if clear else "panelled")

    @staticmethod
    def _is_prop(g, size, whole):
        big = float(size.max())
        if _is(SHELL, g.name) and not (_is(PROP, g.name) and big < SMALL):
            return False
        if _is(PROP, g.name):
            return big < 8.0
        if big > SMALL or big > 0.6 * float((whole[1] - whole[0]).max()):
            return False
        # nobody's said what it is: what's flat and long is more likely a part of the house
        return sorted(size)[1] > 0.12 * big or big < 0.5

    @staticmethod
    def _stands(g, parts):
        """Whether there's something under it: what hangs on a wall, or from the ceiling, stays there."""
        if g.box[0][1] < 0.06:
            return True
        lo, hi = g.box
        mid = (lo + hi) / 2
        for q in parts:
            if q is g or (q.box[0][[0, 2]] > hi[[0, 2]]).any() or (q.box[1][[0, 2]] < lo[[0, 2]]).any():
                continue
            for a in q.lumps:                            # (is one of its triangles there, under the middle?)
                t = a.pos @ q.frame[:3, :3].T + q.frame[:3, 3]
                near = (t[..., 1].max(1) < lo[1] + 0.08) & (t[..., 1].max(1) > lo[1] - 0.08)
                if near.any() and _over(t[near][:, :, [0, 2]], mid[[0, 2]]):
                    return True
        return False

    # ------------------------------------------------------------------ what it's of
    def _steps(self, g, b, frame):
        """An object's steps, in a building to whose axes `frame` takes its own."""
        out, forms = [], []
        for a in g.lumps:
            colour, near = b.number(self.to[a.colour]), self.job.near
            p, t = shapefit.weld(a.pos.reshape(-1, 3), np.arange(3 * len(a.pos)).reshape(-1, 3), near)
            if not len(t):
                continue
            which = shapefit.islands(len(p), t)
            order, ends = np.argsort(which, kind="stable"), np.cumsum(np.bincount(which))
            loose, some = [], []
            for k in range(len(ends)):
                some += [shapefit.tidy(p, s) for s in _apart(t[order[ends[k - 1] if k else 0:ends[k]]])]
            for k, (q, s) in enumerate(some):
                size = float(np.linalg.norm(np.ptp(q, 0)))
                if size < 0.002:
                    continue
                got = None
                if k < 1500 and len(b.steps) + len(out) < joinery.MOST_STEPS - 200:
                    got = _parts_of(q, s, min(max(size * 1e-3, near * 2), 0.002), self._word_for(g, b, out))
                if got is None:
                    loose.append((q, s))
                else:
                    out += [_put(row, frame, colour) for row in got]
            forms += [(colour, *q) for q in loose]
        return out + self._forms(g, b, forms, frame)

    def _word_for(self, g, b, out):
        """Names for what's cut: one of its own for each."""
        base = g.name if g.name and not re.fullmatch(PLAIN, g.name) else "wall"
        taken = {s.label for s in b.steps} | {s.label for s in out} | getattr(self, "words", set())
        self.words = taken

        def word():
            n = _free_name(base[:26], taken | {""})
            taken.add(n)
            return n
        return word

    def _forms(self, g, b, forms, frame):
        """What stays as it is: the small ones of a colour together, and those that are the same only once."""
        out, lone, heads = [], {}, {}
        for colour, p, t in forms:
            size = float(np.linalg.norm(np.ptp(p, 0)))
            for q, n in heads.get((len(p), len(t)), ()):
                if np.array_equal(q[1], t):
                    got = shapefit.copy_of(q[0], p, max(size * 2e-3, 1e-4))
                    if got and not got[2]:
                        out.append(self._form(n, colour, got[0], got[1], frame))
                        break
            else:
                if len(t) < 40 and len(forms) > 1:
                    lone.setdefault(colour, []).append((p, t))
                    continue
                n = self._shape(g, b, p, t)
                heads.setdefault((len(p), len(t)), []).append(((p, t), n))
                out.append(self._form(n, colour, p.mean(0), (0, 0, 0), frame))
        for colour, rows in lone.items():
            at, ps, ts = 0, [], []
            for p, t in rows:
                ps.append(p)
                ts.append(t + at)
                at += len(p)
            p, t = np.concatenate(ps), np.concatenate(ts)
            out.append(self._form(self._shape(g, b, p, t), colour, p.mean(0), (0, 0, 0), frame))
        return out

    def _shape(self, g, b, p, t):
        base = joinery._label(g.name if g.name and not re.fullmatch(PLAIN, g.name) else "shape")
        if self.share < 1.0 and len(t) > 40:
            t = convert.thin(p, t, max(int(len(t) * self.share), 40))
            p, t = shapefit.tidy(p, t)
        return b.shape(_free_name(base, b.shapes), p - p.mean(0), t)

    @staticmethod
    def _form(name, colour, at, turn, frame):
        m = np.eye(4)
        m[:3, :3], m[:3, 3] = made.turned(turn), at
        m = frame @ m
        return joinery.step("mesh", colour, asset=name, at=m[:3, 3], turn=shapefit.straight(made.turn_of(m[:3, :3])))


def _over(tris, p):
    """Whether any of some triangles (n, 3, 2) has a place in it."""
    a, b, c = (tris[:, k] - p for k in range(3))

    def side(u, v):
        return u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
    s = np.stack([side(a, b), side(b, c), side(c, a)])
    return bool(((s >= -1e-9).all(0) | (s <= 1e-9).all(0)).any())


def _yaw(frame):
    """The turn about Y that's nearest to a frame's: what of it lies level, from 0 to 90 degrees."""
    m = frame[:3, :3]
    k = int(np.argmax(np.hypot(m[0], m[2])))
    a = math.atan2(-m[2, k], m[0, k]) % (math.pi / 2)
    if min(a, math.pi / 2 - a) < 1e-4:
        a = 0.0
    return made.turned((math.degrees(a), 0, 0))


def _only_used(b):
    """Leaves out colours that nothing has."""
    used = sorted({c for s in b.steps for c in (s.colour, s.trim) if c >= 0})
    looks = list(b.colours.items())
    b.colours = dict(looks[k] for k in used)
    to = {k: n for n, k in enumerate(used)}
    b.all([s.but(colour=to.get(s.colour, -1), trim=to.get(s.trim, -1)) for s in b.steps])
    b._did.clear()


def _same(b):
    """What two props have in common that are the same."""
    return tuple((k, *c) for k, c in b.colours.items()), \
        tuple((s.name, s.colour, v if isinstance(v, str) else tuple(np.round(np.array(v, float), 2).ravel().tolist()))
              for s in b.steps for v in s.fields.values()), tuple(len(t) for t in b.shapes.values())


# --------------------------------------------------------------------------- a piece, as steps

class _Row:
    """A step to be: what, its fields, where its foot is and how it's turned (3x3), its label, or what it's cut of."""

    def __init__(self, what, at, turn, label="", of="", **fields):
        self.what, self.at, self.turn, self.label, self.of, self.fields = what, at, turn, label, of, fields


def _put(row, frame, colour):
    m = frame[:3, :3] @ row.turn
    if row.of:
        row.fields["how"], colour = "cut", -1
    return joinery.step(row.what, colour, label=row.label, of=row.of, at=frame[:3, :3] @ row.at + frame[:3, 3],
                        turn=shapefit.straight(made.turn_of(m)), **row.fields)


def _apart(t):
    """Triangles that hang together only by corners or edges where solid things touch: each thing's own."""
    if len(t) > 5000:
        return [t]
    side = {}
    for k, q in enumerate(t.tolist()):
        for i in range(3):
            side.setdefault((q[i], q[(i + 1) % 3]), []).append(k)
    up = list(range(len(t)))

    def top(k):
        while up[k] != k:
            up[k] = up[up[k]]
            k = up[k]
        return k
    for (a, b), ks in side.items():
        other = side.get((b, a), ())
        if len(ks) == len(other) == 1:
            up[top(ks[0])] = top(other[0])
    groups = {}
    for k in range(len(t)):
        groups.setdefault(top(k), []).append(k)
    out = [t[g] for g in groups.values()]
    return out if len(out) > 1 and all(shapefit.closed(g) for g in out) else [t]


def _parts_of(p, t, near, word):
    """[_Row] that make up a welded piece; None if it's to stay as it is."""
    for one in (_simple, _drawn, _straight, _sheets):
        try:
            got = one(p, t, near, word)
        except (joinery.JoineryError, ValueError, ZeroDivisionError):
            got = None
        if got:
            return got
    return None


def _simple(p, t, near, word):
    """One of the primitives."""
    f = shapefit.fit(p, t, near)
    if f is None:
        return None
    r, a = made.turned(f.turn), f.args
    if f.call == "box":
        x, y, z = a["size"]
        more = {k: a[k] for k in ("top", "shift") if k in a}
        if not more:
            return [_slim(f.at, r, (x, y, z))]
        return [_checked(_Row("box", f.at - r[:, 1] * y / 2, r, size=(x, y, z), **more), p, near)]
    if f.call == "prism":
        o, y = a["outline"], a["height"]
        if len(o) > joinery.MOST_POINTS:
            return None
        return [_checked(_Row("slab", f.at - r[:, 1] * y / 2, r, outline=o, high=y), p, near)]
    if f.call == "flat":
        return _sheets(p, t, near, word)
    if f.call == "ball" and a["sides"] >= 6:
        q = np.ones(3) * a["radius"]
        return [_Row("ball", f.at - r[:, 1] * q[1], r, size=tuple(2 * q), sides=min(a["sides"], 48))]
    if f.call == "cylinder" and "ends" not in a and 3 <= a["sides"] <= 64:
        low, high, y = a["bottom"], a["top"], a["height"]
        if low < high:                                   # (the wide end's the foot)
            low, high, r = high, low, r @ np.diag([1.0, -1.0, -1.0])
        if low < 1e-6:
            return None
        size = (2 * low, y, 2 * low * a.get("squash", (1, 1))[1])
        for k in range(8 if "squash" not in a else 1):   # (where its corners are)
            turn = r @ made.turned((k * 45.0 / a["sides"], 0, 0))
            row = _Row("can", f.at - r[:, 1] * y / 2, turn, size=size, top=high / low, sides=a["sides"])
            if _fits(row, p, 4 * near):
                return [row]
        phase = _phase(p, f.at, r)
        row.turn = r @ made.turned((phase, 0, 0))
        return [row]
    if f.call == "lathe":
        return _ring(f, a, r)
    return None


def _phase(p, at, r):
    q = (p - at) @ r
    k = int(np.argmax(np.hypot(q[:, 0], q[:, 2])))
    return math.degrees(math.atan2(q[k, 0], q[k, 2]))


def _ring(f, a, r):
    """A pipe, or a ring of a round bar, from what a lathe makes."""
    o = np.array(a["profile"])
    if not a.get("loop") or "squash" in a:
        return None
    lo, hi = o.min(0), o.max(0)
    sides = min(max(a["sides"], 6), 64)
    if len(o) == 4 and all(min(abs(q[0] - lo[0]), abs(q[0] - hi[0])) < 1e-4 and
                           min(abs(q[1] - lo[1]), abs(q[1] - hi[1])) < 1e-4 for q in o):
        return [_Row("tube", f.at + r[:, 1] * lo[1], r, size=(2 * hi[0], hi[1] - lo[1], 2 * hi[0]),
                     thick=hi[0] - lo[0], sides=sides)]
    mid = (lo + hi) / 2
    far = np.linalg.norm(o - mid, axis=1)
    if len(o) >= 6 and np.ptp(far) < 0.08 * far.max():
        return [_Row("torus", f.at + r[:, 1] * lo[1], r, size=(2 * hi[0], hi[1] - lo[1], 2 * hi[0]), sides=sides)]
    return None


def _fits(row, p, near):
    s = joinery.step(row.what, 0, at=row.at, turn=made.turn_of(row.turn), **row.fields)
    q = np.array([v for c in joinery.shape_of(s).moved(s.matrix).pieces for v in c.points])
    return shapefit.gap(p, q) < near and shapefit.gap(q, p) < near


def _checked(row, p, near):
    if not _fits(row, p, 4 * near + 2e-4):
        raise ValueError("that's not what it was")
    return row


def _slim(mid, r, size):
    """A box, as a wall or a floor if that's how it stands: from its middle."""
    size = np.array(size, float)
    up = np.abs(r[1])
    k = int(np.argmax(up))
    if up[k] > 0.99999:                                  # (upright: its own y is up, then)
        others = [q for q in range(3) if q != k]
        i, j = sorted(others, key=lambda q: -size[q])
        x = r[:, i] * (1 if r[int(np.argmax(np.abs(r[:, i]))), i] > 0 else -1)
        y = np.array([0.0, 1.0, 0.0])
        m = np.stack([x, y, np.cross(x, y)], 1)
        size = size[[i, k, j]]
        if size[2] < 0.6 and size[0] > 0.6 and size[1] > 0.6 and size[2] < 0.35 * min(size[0], size[1]):
            return _Row("wall", mid - y * size[1] / 2, m, size=tuple(size))
        what = "floor" if size[1] < 0.6 and size[1] < 0.35 * size[2] and size[2] > 0.8 else "box"
        return _Row(what, mid - y * size[1] / 2, m, size=tuple(size))
    return _Row("box", mid - r[:, 1] * size[1] / 2, r, size=tuple(size))


# ---- flat sides

class _Side:
    """What's flat, and all of one piece: way (its normal), far, area, mid, and rims: [the points round it,
    anticlockwise; then those round each hole], or None if that can't be told."""

    def __init__(self, way, area, mid, rims):
        self.way, self.area, self.mid, self.far, self.rims = way, area, mid, float(mid @ way), rims


def _sides(p, t):
    """[_Side] of a piece."""
    n = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])
    long = np.linalg.norm(n, axis=1)
    t, n, long = t[long > 1e-10], n[long > 1e-10], long[long > 1e-10]
    n = n / long[:, None]
    near = 2e-4 * float(np.linalg.norm(np.ptp(p, 0))) + 1e-5
    far = (n * p[t[:, 0]]).sum(1)
    left, out = np.ones(len(t), bool), []
    for k in np.argsort(-long).tolist():
        if left[k]:
            own = left & (n @ n[k] > 0.99999) & (np.abs(far - far[k]) < near)
            left &= ~own
            out += _pieces(p, t[own], n[k], near)
            if len(out) > 400:
                break
    return out


def _pieces(p, t, way, near):
    """The _Sides that triangles in one plane come to. Their edges needn't meet corner to corner."""
    x = np.cross((0.0, 1.0, 0.0) if abs(way[1]) < 0.9 else (1.0, 0.0, 0.0), way)
    x = x / np.linalg.norm(x)
    q = np.column_stack([p @ x, p @ np.cross(way, x)])
    edges = {}
    for a in t.tolist():
        for i in range(3):
            e = a[i], a[(i + 1) % 3]
            edges[e] = edges.get(e, 0) + 1
    rim = {}
    some = np.unique(t)

    def one(a, b, many):
        k = min(many, rim.get((b, a), 0))                # (there and back again is nothing)
        if k:
            rim[b, a] -= k
        if many > k:
            rim[a, b] = rim.get((a, b), 0) + many - k
    for (a, b), many in edges.items():
        if edges.get((b, a)) == many:
            continue
        way_, off = q[b] - q[a], q[some] - q[a]          # (with the corners of others that are on it)
        long = float(way_ @ way_)
        s = off @ way_ / max(long, 1e-20)
        on = (s > 1e-6) & (s < 1 - 1e-6) & (np.abs(off[:, 0] * way_[1] - off[:, 1] * way_[0]) < near * math.sqrt(long))
        stops = [a, *some[on][np.argsort(s[on])].tolist(), b]
        for c, d in zip(stops, stops[1:]):
            one(c, d, many)
    c = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]) @ way / 2
    area = float(c.sum())
    all_ = _Side(way, area, (p[t].mean(1) * c[:, None]).sum(0) / max(area, 1e-12), None)
    loops = _loops({e: m for e, m in rim.items() if m}, q)
    if loops is None:
        return [all_]

    def much(r):
        u, v = q[r, 0], q[r, 1]
        return float((np.roll(u, 1) * v - u * np.roll(v, 1)).sum()) / 2
    outer = sorted(((much(r), r) for r in loops if much(r) > 0), key=lambda g: g[0])
    holes = {k: [] for k in range(len(outer))}
    for r in loops:
        if much(r) < 0:
            k = next((k for k, (_, o) in enumerate(outer) if all(_in(q[o], q[v], near) for v in r)), None)
            if k is None:
                return [all_]
            holes[k].append(r)
    out = []
    for k, (a, o) in enumerate(outer):
        a += sum(much(r) for r in holes[k])
        out.append(_Side(way, a, all_.mid if len(outer) == 1 else p[o].mean(0), [o] + holes[k]))
    return out if abs(sum(s.area for s in out) - area) < 1e-3 * area + 1e-9 else [all_]


def _in(outline, at, near):
    """Whether a place is in an outline, or on it."""
    a, b = outline, np.roll(outline, -1, 0)
    way, off = b - a, at - a
    s = np.clip((off * way).sum(1) / np.maximum((way**2).sum(1), 1e-20), 0, 1)
    if float(np.linalg.norm(off - way * s[:, None], axis=1).min()) < 2 * near:
        return True
    up = (a[:, 1] > at[1]) != (b[:, 1] > at[1])
    x = a[up, 0] + (at[1] - a[up, 1]) / (b[up, 1] - a[up, 1]) * (b[up, 0] - a[up, 0])
    return bool((x > at[0]).sum() % 2)


def _loops(rim, q):
    """[[points' numbers]]: edges, {(from, to): how many}, one after the other; None if they don't close."""
    go, many = {}, 0
    for (a, b), m in rim.items():
        go.setdefault(a, []).extend([b] * m)
        many += m
    out = []
    while go:
        a = next(iter(go))
        loop, b = [a], go[a].pop()
        while b != a:
            loop.append(b)
            if len(loop) > many or not go.get(b):
                return None
            if len(go[b]) > 1:                           # (outlines that touch: the way that keeps them apart)
                back = math.atan2(*(q[loop[-2]] - q[b])[::-1])
                c = min(go[b], key=lambda k: (back - math.atan2(*(q[k] - q[b])[::-1])) % (2 * math.pi) or 9.0)
                go[b].remove(c)
            else:
                c = go[b].pop()
            if not go[b]:
                del go[b]
            b = c
        if not go[a]:
            del go[a]
        loop = _plain(loop, q[:, 0], q[:, 1])
        if len(loop) > 2:
            out.append(loop)
    return out


def _plain(rim, u, v):
    """Without the points that are only on the way."""
    out = list(rim)
    k = 0
    while k < len(out) and len(out) > 3:
        a, b, c = out[k - 1], out[k], out[(k + 1) % len(out)]
        ab, bc = (u[b] - u[a], v[b] - v[a]), (u[c] - u[b], v[c] - v[b])
        if abs(ab[0] * bc[1] - ab[1] * bc[0]) < 1e-5 * (math.hypot(*ab) * math.hypot(*bc) + 1e-9):
            del out[k]
            k = max(k - 1, 0)
        else:
            k += 1
    return out


def _square(q, near):
    """(lo, hi) if an outline's a rectangle along x and z, else None."""
    lo, hi = q.min(0), q.max(0)
    if len(q) == 4 and (np.minimum(np.abs(q - lo), np.abs(q - hi)) < near).all():
        return lo, hi
    return None


def _bitten(q, near):
    """((lo, hi), [(lo, hi)]): a rectangle, and what's to be cut from its edges to make an outline of it: where doors
    are, mostly. (None, []) if it isn't of that kind."""
    way = np.abs(np.roll(q, -1, 0) - q)
    if len(q) > 24 or (way.min(1) > near).any():
        return None, []
    lines = [_lines(q[:, k], near) for k in (0, 1)]
    mids = [(v[1:] + v[:-1]) / 2 for v in lines]
    empty = np.array([[[not _in(q, (x, z), 0.0) for z in mids[1]]] for x in mids[0]])
    got = _boxes(empty, (2, 0, 1))
    if not 0 < len(got) <= 4:
        return None, []
    lo, hi = np.array([v[0] for v in lines]), np.array([v[-1] for v in lines])
    out = []
    for a, b in got:
        a, b = np.array([lines[0][a[0]], lines[1][a[2]]]), np.array([lines[0][b[0]], lines[1][b[2]]])
        out.append((np.where(a <= lo, a - 0.05, a), np.where(b >= hi, b + 0.05, b)))     # (well past its edge)
    return (lo, hi), out


def _thick(p, side, high, near, word):
    """[_Row] of a flat side made `high` thick, back from where it is: the holes in it cut out."""
    if side.rims is None or len(side.rims) > 40 or any(len(r) > joinery.MOST_POINTS for r in side.rims):
        return None
    y = side.way
    # its own x along what's longest of it; level, if it stands upright
    if abs(y[1]) < 0.9999:
        x = np.cross((0.0, 1.0, 0.0), y)
    else:
        q = p[side.rims[0]]
        e = np.roll(q, -1, 0) - q
        x = e[int(np.argmax(np.linalg.norm(e, axis=1)))]
        x = x * (1 if x[int(np.argmax(np.abs(x)))] > 0 else -1)
    x = x - y * (x @ y)
    x = x / np.linalg.norm(x)
    r = np.stack([x, y, np.cross(x, y)], 1)
    base = side.far - high
    outer = p[side.rims[0]] @ r[:, [0, 2]]
    box, bites = _square(outer, near * 2), []
    if box is None:
        box, bites = _bitten(outer, near * 2)
    name = word() if len(side.rims) > 1 or bites else ""
    if box is not None:
        mid = r @ ((box[0][0] + box[1][0]) / 2, base + high / 2, (box[0][1] + box[1][1]) / 2)
        first = _slim(mid, r, (box[1][0] - box[0][0], high, box[1][1] - box[0][1]))
        first.label = name
    else:
        mid = (outer.min(0) + outer.max(0)) / 2
        first = _Row("slab", r @ (mid[0], base, mid[1]), r, label=name, outline=(outer - mid).tolist(), high=high)
    out = [first]
    for lo, hi in bites:
        mid = r @ ((lo[0] + hi[0]) / 2, base + high / 2, (lo[1] + hi[1]) / 2)
        row = _slim(mid, r, (hi[0] - lo[0], high + 0.1, hi[1] - lo[1]))
        row.what, row.of = "box", name
        out.append(row)
    for rim in side.rims[1:]:
        q = p[rim] @ r[:, [0, 2]]
        box = _square(q, near * 2)
        mid = (q.min(0) + q.max(0)) / 2
        if box is not None:
            wide, deep = box[1] - box[0]
            row = _slim(r @ (mid[0], base + high / 2, mid[1]), r, (wide, high + 0.1, deep))
            row.what, row.of = "box", name
        else:
            row = _Row("slab", r @ (mid[0], base - 0.05, mid[1]), r, of=name, outline=(q - mid).tolist(),
                       high=high + 0.1)
        out.append(row)
    return out


def _drawn(p, t, near, word):
    """What has one outline all the way through, with holes in it: a wall with its windows."""
    sides = _sides(p, t)
    if not 5 <= len(sides) <= 400:
        return None
    for a in sorted(sides, key=lambda s: -s.area)[:6]:
        if a.rims is None:
            continue
        other = [b for b in sides if a.way @ b.way < -0.99999 and abs(b.area - a.area) < 1e-3 * a.area + near * 4]
        if not other or any(b is not a and b is not other[0] and abs(b.way @ a.way) > 1e-3 for b in sides):
            continue
        high = a.far + other[0].far
        mine, theirs = np.unique(np.concatenate(a.rims)), other[0].rims
        if high < near or theirs is None or len(theirs) != len(a.rims):
            continue
        if shapefit.gap(p[mine] - a.way * high, p[np.unique(np.concatenate(theirs))]) > 4 * near:
            continue
        # its other sides have to be all there: as many as it has edges, and as big
        round_ = sum(float(np.linalg.norm(p[r] - p[np.roll(r, 1)], axis=1).sum()) for r in a.rims) * high
        if abs(sum(s.area for s in sides) - 2 * a.area - round_) > 0.01 * round_ + 1e-6:
            continue
        return _thick(p, a, high, near, word)
    return None


def _straight(p, t, near, word):
    """What's straight up and down, along and across, however it goes on: boxes. (A whole house in one piece.)"""
    n = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])
    long = np.linalg.norm(n, axis=1)
    keep = long > 1e-10
    t, n = t[keep], n[keep] / long[keep, None]
    level = n[np.abs(n[:, 1]) < 0.01]
    if not len(level) or len(t) > 20000:
        return None
    x = level[int(np.argmax(long[keep][np.abs(n[:, 1]) < 0.01]))]
    x = np.array([x[0], 0.0, x[2]]) / math.hypot(x[0], x[2])
    x = x if x[int(np.argmax(np.abs(x)))] > 0 else -x
    if abs(x[2]) > abs(x[0]):
        x = np.array([x[2], 0.0, -x[0]]) * (1 if x[2] > 0 else -1)
    r = np.stack([x, (0.0, 1.0, 0.0), np.cross(x, (0.0, 1.0, 0.0))], 1)
    q, m = p @ r, n @ r                                  # (from here on along its own axes)
    axis = np.argmax(np.abs(m), 1)
    if (np.abs(m).max(1) < 0.9999).any():
        return None
    lines = [_lines(q[:, k], near) for k in range(3)]
    if any(len(v) < 2 for v in lines) or np.prod([len(v) for v in lines]) > 200_000:
        return None
    mids = [(v[1:] + v[:-1]) / 2 for v in lines]
    # along x: how many times one goes in and out, for each row of cells
    c = np.zeros([len(v) for v in mids], np.int64)
    a = t[axis == 0]
    turn = -np.sign(m[axis == 0, 0]).astype(int)
    yy, zz = np.meshgrid(mids[1], mids[2], indexing="ij")
    for tri, s in zip(q[a], turn):
        u, v = tri[:, 1], tri[:, 2]
        inside = np.ones(yy.shape, bool)
        way = np.sign((u[1] - u[0]) * (v[2] - v[0]) - (u[2] - u[0]) * (v[1] - v[0]))
        for k in range(3):
            i = (k + 1) % 3
            # (a corner of a cell's middle on an edge belongs to one side of it only)
            d = ((u[i] - u[k]) * (zz - v[k]) - (yy - u[k]) * (v[i] - v[k])) * way
            first = (v[k], u[k]) < (v[i], u[i])
            inside &= (d > 0) | ((d == 0) & (first == (way > 0)))
        k = int(np.argmin(np.abs(lines[0] - tri[0, 0])))
        if k < len(mids[0]):
            c[k][inside] += int(s)
    c = np.cumsum(c, 0)
    if (c < 0).any() or (c > 0).sum() == 0:
        return None
    full = c > 0
    size = [np.diff(v) for v in lines]
    # it has to be as big as it was, and closed: what goes in comes out again
    area = float(long[keep].sum()) / 2
    shown = 0.0
    for k in range(3):
        f = np.moveaxis(full, k, 0).astype(int)
        steps = np.abs(np.diff(f, axis=0, prepend=0, append=0)).sum(0)
        i, j = (g for g in range(3) if g != k)
        shown += float((steps * size[i][:, None] * size[j][None]).sum())
    if abs(shown - area) > 0.002 * area:
        return None
    best = None
    for order in ((0, 2, 1), (1, 0, 2), (2, 0, 1), (0, 1, 2)):
        got = _boxes(full, order)
        if best is None or len(got) < len(best):
            best = got
    if len(best) > MOST_BOXES:
        return None
    out = []
    for lo, hi in best:
        a, b = np.array([lines[k][lo[k]] for k in range(3)]), np.array([lines[k][hi[k]] for k in range(3)])
        out.append(_slim(r @ ((a + b) / 2), r, b - a))
    return out


def _lines(v, near):
    """Where there's a side, along one axis: those nearly in one place are one."""
    v = np.sort(v)
    cut = np.nonzero(np.diff(v) > near * 2)[0] + 1
    return np.array([g.mean() for g in np.split(v, cut)])


def _boxes(full, order):
    """Cells as few boxes: [(from, to)], each grown as far as it goes along the axes in that order."""
    left, out = full.copy(), []
    while len(out) <= MOST_BOXES * 2:
        some = np.argwhere(left)
        if not len(some):
            return out
        lo = some[0].copy()
        hi = lo + 1
        for k in order:
            for way in (1, -1):
                while True:
                    at = hi[k] if way > 0 else lo[k] - 1
                    if not 0 <= at < full.shape[k]:
                        break
                    cut = [slice(a, b) for a, b in zip(lo, hi)]
                    cut[k] = slice(at, at + 1)
                    if not left[tuple(cut)].all():
                        break
                    if way > 0:
                        hi[k] += 1
                    else:
                        lo[k] -= 1
        left[tuple(slice(a, b) for a, b in zip(lo, hi))] = False
        out.append((lo, hi))
    return out


def _sheets(p, t, near, word):
    """Single sheets, each as thick as a board: a room that's only its inside, a roof that's two slopes."""
    sides = _sides(p, t)
    if len(sides) > MOST_SHEETS or len(sides) > 12 and sum(s.area for s in sides) / len(sides) < 0.05:
        return None
    if len(sides) > 3 and shapefit.closed(t) and float(np.ptp(p, 0).max()) < 1.0:
        return None                                      # (something small that's solid: not of boards)
    out, done = [], []
    for s in sides:
        if any(q.way @ s.way < -0.9999 and abs(q.area - s.area) < 1e-3 * s.area and
               np.linalg.norm(q.mid - s.mid) < 4 * near for q in done):
            continue                                     # (the back of one that's seen from both sides)
        done.append(s)
        rows = _thick(p, s, SHEET, near, word)
        if rows is None:
            return None
        out += rows
    return out


# --------------------------------------------------------------------------- the command line

def arguments(sp):
    sp.add_argument("model", help="a .glb, .gltf, .fbx or .obj file")
    sp.add_argument("-o", "--output", default="", help="the folder to write (default: its name, beside it)")
    sp.add_argument("--unit", default=None, help="what it's measured in: " + ", ".join(k for k, _ in UNITS))
    sp.add_argument("--up", choices=("y", "z"), default=None, help="which way is up in it (default: that's guessed)")
    sp.add_argument("--height", type=float, default=None, help="metres it should be, up to the top of its roof")
    sp.set_defaults(func=run)


def run(args):
    try:
        pack = read(args.model, unit=args.unit, up=args.up, height=args.height)
    except (OSError, ValueError) as e:
        raise SystemExit(f"{args.model}: {e}")
    out = args.output or os.path.join(os.path.dirname(args.model), pack.name.replace(" ", "_"))
    rows = [("shell", pack.shell), ("whole", pack.whole())] + \
        [(os.path.join("props", p.name.replace(" ", "_")), p.building) for p in pack.props]
    for name, b in rows:
        path = os.path.join(out, name + ".py")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(b.text())
    print(pack)
    print(f"  written: {out}")
    return out
