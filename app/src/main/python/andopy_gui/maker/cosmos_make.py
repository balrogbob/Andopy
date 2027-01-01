"""Makes the models and pictures a space game is drawn with (maker/cosmos_art.py says what's wanted), and keeps them on
disk. It draws nothing and needs no window, so other processes can do it while the game goes on:

    fetch(("ship", "corvette", "league", 3, 1.0), folder)    # made, or read from the folder
    h = Helper(folder); h.fetch(key)                         # the same, by a Python of its own; None if that's no good
"""
import hashlib
import os
import pickle
import struct
import subprocess
import sys
import zlib

import numpy as np


class Packed:
    """A geo.Solid's arrays, small enough to keep."""

    KINDS = {
        "pos": np.float32, "nor": np.int8, "uv": np.float32, "col": np.float16, "mat": np.float16, "idx": np.uint32
    }

    def __init__(self, solid):
        self.a = {
            k: (np.clip(np.round(v * 127), -127, 127) if k == "nor" else v).astype(self.KINDS.get(k, v.dtype))
            for k, v in solid.arrays().items()
        }
        self.loose = list(getattr(solid, "loose", ()))   # (what in it can be picked up)
        self.hung = list(getattr(solid, "hung", ()))     # (and what has hinges)

    def arrays(self):
        out = dict(self.a)
        n = out["nor"].astype(np.float32)
        out["nor"] = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-6)
        return out


def slim(o, deep=0):
    """A made thing with its solids packed, and what only making it needed left out."""
    from procibattle.hifi import geo
    if isinstance(o, geo.Solid):
        return Packed(o)
    if isinstance(o, dict):
        return {k: slim(v, deep + 1) for k, v in o.items()}
    if isinstance(o, list) and o and isinstance(o[0], geo.Solid):
        return [slim(v, deep + 1) for v in o]
    if hasattr(o, "__dict__") and type(o).__module__.startswith("procibattle.hifi") and deep < 4:
        for k, v in list(vars(o).items()):
            if k in ("pieces", "field", "rng") or k == "_all" and not hasattr(o, "rooms"):
                setattr(o, k, [] if k in ("pieces", "_all") else None)
            elif isinstance(v, (geo.Solid, dict, list)) or type(v).__module__.startswith("procibattle.hifi"):
                setattr(o, k, slim(v, deep + 1))
    return o


def top():
    base = os.environ.get("ANDOPY_WORKSPACE") or os.path.join(os.path.expanduser("~"), ".andopy")
    return os.path.join(base, "cache", "hifi")


def stamp():
    """Changes whenever the modules that make things do."""
    import procibattle.hifi as pack
    h, here = hashlib.sha1(b"2"), os.path.dirname(pack.__file__)
    try:
        names = [n for n in sorted(os.listdir(here)) if n.endswith((".py", ".pyc"))]
    except OSError:
        names = []
    for n in names:
        with open(os.path.join(here, n), "rb") as f:
            h.update(f.read())
    if not names:  # (in the app they're packed inside it: there's no such folder, but it says which version they are)
        from andopy_gui import procgen
        h.update(procgen._revision().encode())
    return h.hexdigest()[:12]


def ball(planet, width=1024):
    """A planet's skin, its lights at night and its clouds, from afar."""
    night, cover = planet.glow_texture(width // 2), planet.cloud_texture(width // 2)
    return (planet.texture(width), np.zeros(
        (2, 2, 3), np.uint8) if night is None else night, np.zeros((2, 2, 4), np.uint8) if cover is None else cover)


def build(key):
    """Makes what a key says: (what, and its own words...)."""
    from procibattle import space
    from procibattle.hifi import afield, habitat, hulls, mechs, people, rooms, stations, wild
    what, a = key[0], key[1:]
    if what == "ball":  # a planet's pictures, from afar
        kind, seed, true, width = a
        return ball(space.planet(kind, seed=seed, radius_km=true / 1000.0), width)
    if what == "sky":
        preset, seed, width = a
        sky = space.SpaceSky(preset, seed)
        return sky.panorama(width, False), sky.points(2048, 2.5)
    if what == "ship":
        return hulls.make(*a)
    if what == "aboard":
        return habitat.aboard(hulls.make(*a, 0, 0.2))
    if what == "cabin":  # (the captain's, aboard the Prometheus: its walls and floor)
        from procibattle.hifi import flagship
        return flagship.cabin(*a)
    if what == "station":
        s = stations.make(*a)
        if a[3] >= 1.0:
            s.inside()
        return s
    if what == "ruin":  # (its kind, style and seed)
        return stations.ruin(*a)
    if what == "site":  # (and how far on it is: 0 to 4)
        return stations.site(*a)
    if what.startswith("arc ") or what in ("arc", "furniture"):
        return arc(what, a)
    if what.startswith("anchor"):
        return anchored(what, a)
    if what.startswith("city") or what == "traffic":
        return city(what, a)
    if what == "house":
        b = habitat.make(*a)
        b.inside()
        return b
    if what == "person":
        return people.make(*a)
    if what == "racer":  # (a race "ship" or "car", in one of its paint jobs)
        from procibattle.hifi import raceway
        s = getattr(raceway, a[0])(*a[1:])
        s.parts = {}
        return s
    if what == "beast":
        seed, climate, plan, size, detail = a
        return wild.creature(seed, climate, plan, detail, size)
    if what == "rock":
        seed, colour, vein, detail = a
        return wild.rock(seed, 1.0, detail, colour, vein)
    if what == "plant":
        kind, seed, hues, size, detail = a
        return wild.plant(kind, seed, hues, size, detail)
    if what == "mech":  # (its kind, whose, seed and detail)
        return mechs.make(*a)
    if what == "mech gun":  # (which, whose, and whether it's the smaller size)
        return mechs.weapon(*a)
    if what == "tool":
        return rooms.tool(*a)
    return afield.make(*a)  # ("afield", kind, style, seed)


def city(what, a):
    """What there is of a cyber city (procibattle.hifi.city, cityrooms and traffic)."""
    from procibattle import cybercity
    from procibattle.hifi import city as looks
    from procibattle.hifi import cityrooms, traffic
    if what == "traffic":  # (a car: its kind, colour and detail)
        return traffic.make(*a)
    if what == "city rooms":  # (what for, whose, seed, which floor, a home's walls and floor)
        return cityrooms.inside(a[0], a[1], a[2], 1.0, a[3], a[4])
    if what in ("city", "city without"):  # a block: its kind, variant, and detail or the part that's left out
        s = looks.block(*a) if what == "city" else looks.block(*a[:2], 0.5, a[2])
        s.parts = {}
        return s
    plan = cybercity.plan(*a[:2])  # what's further off, all in one, and as round as the planet is (its radius)
    s = Packed(looks.quarter(plan, *a[2:4]) if what == "city far" else looks.avenues(plan))
    p = s.a["pos"]
    p[:, 1] -= (p[:, 0]**2 + p[:, 2]**2) / (2.0 * a[-1])
    return s


def arc(what, a):
    """What there is of Genome Corp's station, besides its core (procibattle.hifi.arcology)."""
    from procibattle.hifi import arcology, furnish, hulls, stations
    if what == "arc":  # a module: its kind, look and detail
        return arcology.module(*a[:2], 0, a[2])
    if what == "arc joint":  # (which, and how long)
        return arcology.joint(*a)
    if what == "arc deck":  # (the station's seed, which deck, what's on it, the apartment's walls and floor)
        seed, level, rows, (wall, floor) = a
        return arcology.deck(seed, 1.0, level, rows, {"wall": wall, "floor": floor, "things": []})
    if what == "furniture":  # (kind and colour)
        return furnish.make(*a)
    kind, look, stage = a  # a module that's being built, or a ship in the yard: how far on it is, 0 to 4
    s = arcology.module(kind, look, 0, 0.5) if what == "arc site" else hulls.make(kind, look, 0, 0.5)
    return stations.part(s, (0.04, 0.16, 0.34, 0.56, 0.80)[stage], 0, True)


def anchored(what, a):
    """What there is of an asteroid station (procibattle.hifi.anchors)."""
    from procibattle.hifi import anchors
    if what == "anchor":  # a part: its kind, style and detail
        return anchors.make(*a[:2], 0, a[2])
    if what == "anchor deck":  # (its style and seed, and the kinds of parts there's a room for)
        return anchors.deck(*a)
    kind, style, stage = a  # one that's being built, 0 to 4, or what's left of it (-1)
    return anchors.ruin(kind, style) if stage < 0 else anchors.site(kind, style, 0, stage)


def path(key, folder):
    return os.path.join(folder, hashlib.sha1(repr(key).encode()).hexdigest()[:20])


def fetch(key, folder=None):
    """What a key says, made or read."""
    return pickle.loads(_bytes(key, folder))


def _bytes(key, folder):
    at = path(key, folder) if folder else None
    if at and os.path.exists(at):
        try:
            with open(at, "rb") as f:
                got = zlib.decompress(f.read())
            os.utime(at)
            return got  # (our own, written below)
        except (OSError, zlib.error):  # (half written: it's made again)
            pass
    made = pickle.dumps(slim(pickle.loads(pickle.dumps(build(key), 5))), 5)
    if at:
        try:
            os.makedirs(folder, exist_ok=True)
            part = f"{at}.{os.getpid()}"
            with open(part, "wb") as f:
                f.write(zlib.compress(made, 1))
            os.replace(part, at)
        except OSError:  # (no room, or nowhere to write: never mind)
            pass
    return made


class Helper:
    """Another Python, that makes things for this one."""

    def __init__(self, folder=None):
        self.folder, self.p, self.ground = folder, None, None
        try:
            env = dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in sys.path if p), OPENBLAS_NUM_THREADS="1",
                       OMP_NUM_THREADS="1")
            more = {"creationflags": 0x08004000} if os.name == "nt" else {}  # (no console, and below the game)
            self.p = subprocess.Popen(
                [sys.executable, "-c", "from andopy_gui.maker import cosmos_make as m; m.serve()"],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env, **more)
        except (OSError, ValueError):
            pass

    def fetch(self, key):
        """None if there's no such process, or it's gone."""
        return self._ask((key, self.folder))

    def patch(self, ground, key):
        """worldground.Ground.arrays(key); the ground's sent over when it's new or has changed."""
        k = id(ground), len(ground.changes)
        got = self._ask((("patch", key, None if k == self.ground else ground), None))
        self.ground = k if got is not None else None
        return got

    def _ask(self, what):
        if self.p is None:
            return None
        try:
            q = pickle.dumps(what, 5)
            self.p.stdin.write(struct.pack("<q", len(q)) + q)
            self.p.stdin.flush()
            n = struct.unpack("<q", self.p.stdout.read(8))[0]
            return pickle.loads(self.p.stdout.read(n)) if n else None
        except (OSError, ValueError, struct.error, EOFError, pickle.UnpicklingError):
            self.close()
            return None

    def close(self):
        p, self.p = self.p, None
        if p is not None:
            p.kill()
            p.stdin.close()
            p.stdout.close()
            p.wait()


def serve():
    """What a Helper's process does, till the game's gone."""
    out, sys.stdout, ground = sys.stdout.buffer, sys.stderr, None
    if hasattr(os, "nice"):
        os.nice(5)
    while len(n := sys.stdin.buffer.read(8)) == 8:
        key, folder = pickle.loads(sys.stdin.buffer.read(struct.unpack("<q", n)[0]))
        try:
            if key[0] == "patch":
                ground = key[2] or ground
                got = pickle.dumps(ground.arrays(key[1]), 5)
            else:
                got = _bytes(key, folder)
        except Exception:  # noqa: BLE001  (the game tries for itself, and says what's wrong)
            got = b""
        try:
            out.write(struct.pack("<q", len(got)))
            out.write(got)
            out.flush()
        except OSError:  # (the game's gone)
            os._exit(0)
