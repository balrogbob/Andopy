"""Genome Corp's three machines, for procibattle.mechs: prototypes that can't be destroyed, one of them in each game.

    kind, system, body, way = u.vault_at()       # which it is ("light", "heavy" or "giant"), and where it was left
    u.vault_clue()                               # what an old stone tells you about it, one thing after another: a line
    u.vault_known()                              # how much of that you've been told, 0 to 4 (4: exactly where)
    m = u.new_mech("heavy", "genome")            # (for a game's own purposes: nobody sells one)
    genome.back_in(u, m)                         # seconds till it's whole again; 0 when it is

They're never sold, bought, copied or taken apart, and can't be mended. What's shot off them is gone (m["lost"]), and
at the last they lie there, a body with neither arms nor legs. But left alone for a day (deepspace.DAY) they're whole.
The light one flies for as long as you like. The heavy one leaps (LEAP metres, up and along together, back in AGAIN
seconds), carries shields of its own, and once a day fires a beam that destroys any ship it hits: land.gun is how far
it's charged, and ("great beam", from, way) is the event, for barrage.skyward() to see what's in its way. The giant is a
ship that walks: procibattle.colossus. Standard library only.
"""
import math
import random

from . import deepspace as ds

add, sub, mul, dot, unit, size = ds.add, ds.sub, ds.mul, ds.dot, ds.unit, ds.size
KINDS = ("light", "heavy", "giant")
NAMES = {"light": "Helix", "heavy": "Telomere", "giant": "Chimera", "car": "Exon"}
ABOUT = {
    "light": "It flies for as long as you like. It can't be destroyed: left alone for a day, it's whole again",
    "heavy": "It leaps, it has shields, and once a day it can shoot a ship out of the sky. It can't be destroyed",
    "giant": "A ship that walks, with arms of its own. It can't be destroyed",
    "car": "A car that's a ship, or the other way about. It can't be destroyed"
}
LOOSE = {  # what's shot off, in this order, as its health goes below LEVELS
    "light": ("mount.l", "arm.l", "mount.r", "arm.r"), "heavy": ("arm.l", "head", "beam", "arm.r"),
    "giant": ("arm.l", "mount.l", "mount.r", "arm.r"), "car": ()
}
LEVELS = (0.72, 0.48, 0.28, 0.12)
HOLDS = {"shoulder.l": "mount.l", "shoulder.r": "mount.r", "hand.l": "arm.l", "hand.r": "arm.r", "beam": "beam"}
LEAP, AGAIN = 320.0, 30.0  # metres of jets, and seconds till they're all back
GUARD, GUARD_WAIT, GUARD_FILL = 5200.0, 5.0, 16.0  # what the shields take; seconds of quiet before they fill; to fill
CHARGE = 2.2  # seconds
REACH = 2400.0  # as far along the ground as the beam matters
CLUES = 4
SHIPS = ("chimera", "spacecar")  # their classes of ship, besides those of procibattle.genomeships
MARK = "!genome"
LASTING = ("prometheus", )  # somebody else's, that can't be either (procibattle.prometheus)
CORE = 0.02  # what's left of a hull that can't be destroyed


def is_ship(kind):
    """Whether a class of ship is one of theirs, or can't be destroyed any more than theirs can."""
    return kind in SHIPS or kind in LASTING or isinstance(kind, str) and kind.endswith(MARK)


def laid(c):
    """Whether a Craft of theirs is only what's left of it, and can't be flown till it's whole."""
    return is_ship(c.kind) and c.hull <= CORE + 1e-6


def back_in(u, m):
    """Seconds till it's whole again, if it's left alone; 0 when it is."""
    if m["who"] != "genome" or m["health"] >= 1.0 and not m.get("lost"):
        return 0.0
    return max(0.0, m.get("hurt_at", 0.0) + ds.DAY - u.time)


def gun_in(u, m):
    """Seconds till its beam can be fired again."""
    return max(0.0, m.get("fired_at", -ds.DAY) + ds.DAY - u.time)


def loose(m):
    """Shoots off what its health says ought to be gone. Gives what went."""
    gone = m.setdefault("lost", [])
    out = [p for p, v in zip(LOOSE[m["kind"]], LEVELS) if m["health"] < v and p not in gone]
    if m["health"] <= 0:
        out += [p for p in ("leg.l", "leg.r") if p not in gone]
    gone.extend(out)
    return out


class Vaulted:
    """What a Universe has of them."""

    def vault_at(self):
        """(which, system, body, way), or None where there's none in this game (or it's yours already)."""
        more = self.you.more
        if not more.get("genome", {}).get("on", True):
            return None
        v = more.get("vault")
        if v is None:
            r = random.Random(f"genome-{self.seed}")
            towns = {(p.system, p.body) for p in self.places.values() if p.kind == "town"}
            some = [(s.id, i) for s in self.systems for i, b in enumerate(s.bodies) if "giant" not in b["kind"]]
            for keep in (lambda k: k not in towns, lambda k: k[0] != 0, lambda k: self.systems[k[0]].danger > 0.2):
                some = [k for k in some if keep(k)] or some
            if not some:
                return None
            a, y = r.uniform(0, 2 * math.pi), r.uniform(-0.6, 0.6)
            q = math.sqrt(1 - y * y)
            v = more["vault"] = [r.choice(KINDS), *r.choice(some), math.sin(a) * q, y, math.cos(a) * q]
        return None if v[0] == "" else (v[0], v[1], v[2], tuple(v[3:]))

    def vault_known(self):
        return self.you.more.get("vault_clues", 0)

    def vault_clue(self):
        """You're told the next thing: the line that says it, or "" when there's no more to know."""
        v, n = self.vault_at(), self.vault_known()
        if v is None or n >= CLUES:
            return ""
        self.you.more["vault_clues"] = n + 1
        return self.vault_lines()[n]

    def vault_lines(self):
        """All that you've been told."""
        v = self.vault_at()
        if v is None:
            return []
        s = self.systems[v[1]]
        return ["Genome Corp made three machines that nothing could destroy. One was never accounted for",
                f"Their last ship was seen making for {s.name}, and came back empty",
                f"They were digging on {s.bodies[v[2]]['name']} for a year before the doors were shut",
                f"The vault's exact place on {s.bodies[v[2]]['name']}: it's marked for you now"][:self.vault_known()]

    def _regrow(self):
        """Those left alone for long enough are whole."""
        for m in self.mechs:
            if m["who"] == "genome" and (m["health"] < 1.0 or m.get("lost")) and back_in(self, m) <= 0:
                m["health"], m["guard"] = 1.0, 1.0
                m["lost"] = []
                self.news.append((self.time, f"The {m['name']} is whole again."))
        self._heal_ships()


class Unbroken:
    """What an Outland has of them."""

    gun, flying, guarded = 0.0, False, 0.0  # how far its beam's charged; whether it's in the air; shields that show

    def _find_vault(self):
        """The place it was left, when it's on this planet and near you."""
        from .outland import CELL_SITE, SITES, Site
        v = self.u.vault_at()
        if v is None or v[1:3] != (self.system, self.body):
            return
        key = f"{self.key}/vault"
        d = v[3]
        if self.sea and not self.u.you.more.get("vault_dry"):
            d = unit(tuple(map(float, self.ground.dry(d))))
            self.u.you.more["vault"][3:] = list(d)
            self.u.you.more["vault_dry"] = True
        if key in self.sites or math.dist(d, self.up) * self.R > CELL_SITE * 1.5:
            return
        s = Site(key, "vault", SITES["vault"][0][0], d, self.u.seed % 9973, style="engine")
        self._found_ground(s)
        self.sites[key] = s

    def _open_vault(self, s):
        """For _open: it stands in there, and what was left to look after it does, too."""
        v = self.u.vault_at()
        if v is None:
            return
        if s.key + "!" not in self.f["taken"]:
            for i in range(6):
                a = i * math.pi / 3 + 0.4
                self._mob("warden", self.put(s.d, math.sin(a) * 15, math.cos(a) * 15), i + 1, 260.0, site=s.key,
                          name="Warden", size=2.3, look=dict(people="engine", role="guard", style="engine"))
        m = self.add_mech(v[0], "genome", self.put_flat(s.d, 0.0, 0.0), s.key, side="genome", empty=True, vault=True)
        m.way = self._flat(self.put_flat(s.d, 0.0, 40.0), self.ahead)

    def _take_giant(self, m):
        """The Chimera's yours: you're its pilot, and the ship you came in follows. Gives its Craft."""
        u, old = self.u, self.u.ship
        del self.mobs[m.id]
        c = u._craft("chimera", "engine", NAMES["giant"])
        old.order, old.task, old.place = "follow", "", ""
        u.you.ship, u.you.place, c.missiles = c.id, "", u.missiles(c)
        u.you.more["ship_way"] = [self.system, self.body, *map(float, unit(m.p))]
        self._took_vault()
        self.walk_on(c)
        self.events.append(("giant", c.id))
        return c

    def _took_vault(self):
        """It's yours: there's no other."""
        self.u.you.more["vault"][0] = ""
        self.u.note("genome", "mech")

    # ------------------------------------------------------------------ hurting them
    def _hurt_genome(self, q, n, by):
        """For _hurt_mech: its shields first, then what's on it, and at the last it lies down."""
        from . import mechs
        s = mechs.spec(q["kind"], q["who"])
        if by == "fall":
            return
        if q["kind"] != "light":
            g, most = q.get("guard", 1.0), GUARD * (8.0 if q["kind"] == "giant" else 1.0)
            took = min(n, g * most)
            q["guard"], n = g - took / most, n - took
            self.guarded = 0.6 if took else self.guarded
        self.calm = 0.0
        if n <= 0:
            return
        q["health"] = max(0.0, float(q["health"] - n / s.health))
        q["hurt_at"] = self.u.time
        self.events.append(("dented", by, n / s.health))
        for part in loose(q):
            self.events.append(("part", part, self.mech_mount(next((k for k, p in HOLDS.items() if p == part),
                                                                   "chest"))))
        if q["health"] <= 0:
            self._down_genome(q, by)

    def _down_genome(self, q, by):
        """It's a body with no arms or legs; you're out of it."""
        if q.get("craft"):  # (it's a ship of yours: a tug takes it, and brings you another)
            self.walk_off()
            self.p = add(self.p, self.right(), 24.0)
            self.up = unit(self.p)
            c = self.u.relieve()
            self.u.you.more["ship_way"] = [self.system, self.body, *map(float, self.put_flat(self.up, 60.0, 0.0))]
            self.events.append(("relieved", q["name"], c.name))
        else:
            self._leave_mech()
            self._mechs_about()
        self.vel = add(mul(self.up, 6.0), self.ahead, -3.0)
        self.events.append(("disabled", q, by))

    # ------------------------------------------------------------------ what they can do
    def _guard_step(self, q, dt):
        self.guarded = max(0.0, self.guarded - dt)
        if self.calm > GUARD_WAIT:
            q["guard"] = min(1.0, q.get("guard", 1.0) + dt / GUARD_FILL)
        if q["health"] < 1.0 or q.get("lost"):
            q["hurt_at"] = self.u.time  # (it isn't being left alone)

    def _fly_genome(self, dt, x, z, run, jump, off):
        """The light one, in the air: it goes where it looks, as fast as there's room to. Gives (along, up)."""
        top = (46.0 if not run else 120.0) + min(off, 5000.0) * (0.10 if not run else 0.18)
        look = max(-1.2, min(1.2, self.pitch)) if abs(self.pitch) > 0.12 else 0.0
        want = add(mul(self.right(), x * top * 0.7), self.ahead, z * top * math.cos(look))
        rise = z * top * math.sin(look) + (0.55 * top if jump else 0.0)
        return want, max(-max(7.0, off * 1.1), min(rise, (self.edge() - off) * 0.8))

    def _great_gun(self, q, dt, on):
        """The heavy one's: held for CHARGE seconds, it goes off. Let go of in time, it doesn't."""
        ready = on and gun_in(self.u, q) <= 0 and "beam" not in q.get("lost", ()) and not self.dropping
        if not ready:
            self.gun = max(0.0, self.gun - dt * 1.5)
            return
        self.gun = min(1.0, self.gun + dt / CHARGE)
        if self.gun < 1.0:
            return
        self.gun = 0.0
        q["fired_at"] = self.u.time
        eye, aim = self.eye(), self.aim()
        m, d = self.ray(eye, aim, REACH)
        a = self.mech_mount("beam")
        if d < REACH - 1 or m is not None:
            at = add(eye, aim, d)
            self.events.append(("beam", a, at, "great beam", 0))
            if m is not None:
                self.strike(m, 1.0e6)
            self.burst(at, 4.0e4, 48.0, "you", 0, digs=False)
            self.events.append(("boom", at, 48.0, "orbital"))
            self.events.append(("burnt", at, 26.0, self.crater(at, 15.0, 4.5)))
        else:
            self.events.append(("beam", a, add(a, aim, 60000.0), "great beam", 0))
            self.events.append(("great beam", a, aim))
        self._startle(900.0)
