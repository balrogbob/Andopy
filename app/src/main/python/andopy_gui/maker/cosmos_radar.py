"""The radar of a ship in a space game, and the boxes round what it sees: red for foes, yellow allies, blue neutral
ships, green your own and white for everything that's only a thing. What's out of view is marked at the edge of
the screen it's nearest to, and arrows round the middle point to your target and to where you're going.

Scope is a part of cosmos_game.Voyage. What's seen, and whose side it's on, are procibattle.radar's."""
import math

from andopy_gui import hud, imgui
from procibattle import deepspace as ds

COLOURS = {
    "foe": (255, 92, 78), "ally": (246, 250, 84), "neutral": (110, 180, 255), "yours": (120, 240, 150),
    "friend": (222, 140, 255),
    "object": (232, 238, 242)
}
GOLD, DIM = (255, 178, 44), (160, 182, 196)
ORDER = ("foe", "friend", "ally", "yours", "neutral", "object")  # whose tag is written, where there's no room for all
TAGS = 14
SPOT = 7.0  # a box is never smaller


class Scope:
    """What a Voyage has of it."""
    contacts, crowds = (), ()  # what the radar has, and what's drawn along the edge: [x, y, ...]
    kept = None  # where the target's mark is, if that's at the edge
    sweeping = False  # a scan asked for by a tap on the radar
    swept = 0.0  # where its sweep is

    def _scope_step(self, dt):
        """Whether a scan that was asked for by a tap goes on."""
        sc = self.sc
        self.swept = (self.swept + dt * 0.45) % 1.0
        if "m" in self.hits and not self.parked:
            self.sweeping = not self.sweeping
            self.sound("ui_click", 0.3, 1.2)
        if self.sweeping and sc.pinged > 59.5:
            self.sweeping = False
        return self.sweeping

    def _edge(self, f, x, y, ok, m, k):
        """Where on the edge of the screen something out of view belongs, and which way it is: (x, y, dx, dy)."""
        S = self.sights(f)
        x, y, dx, dy = S.pin(x, y, m)
        w, h = f.width, f.height
        if not self.ctl.touch and S.pins == (0, 0, w, h):
            # (the corners have the radar and the bars, and the speed and the hold)
            y = min(y, h - (225 if x < 200 * k else 150 if x > w - 230 * k else 0) * k)
        return x, y, dx, dy

    # ------------------------------------------------------------------ round the ships
    def _box(self, dl, x, y, r, colour, k, wide=1.5, alpha=0.9, corners=False):
        if not corners:
            dl.add_rect((x - r, y - r), (x + r, y + r), hud.col(colour, alpha), 0.0, wide)
            return
        for a in (-1, 1):
            for b in (-1, 1):
                q = x + a * r, y + b * r
                dl.add_line(q, (q[0] - a * r * 0.55, q[1]), hud.col(colour, alpha), wide)
                dl.add_line(q, (q[0], q[1] - b * r * 0.55), hud.col(colour, alpha), wide)

    def _boxes(self, dl, f, k, shown):
        """All the radar sees, but for the target: that has marks of its own. shown: where words are already."""
        from andopy_gui.maker.cosmos_game import far_words
        sc, E = self.sc, self.pic.E
        S = self.sights(f)
        big = S.per * 0.64
        out, tags = [], 0
        seen = [c for c in self.contacts if not (c.id and c.id == sc.target)]
        seen.sort(key=lambda c: (c.what not in ("ship", "missile"), ORDER.index(c.stand), c.far))
        for c in seen:
            p = ds.sub(c.at, E)
            x, y, ok = self.spot(f, p)
            colour = COLOURS[c.stand]
            if not S.seen(x, y, ok):
                if c.what in ("ship", "missile", "drone") and not (c.what == "drone" and c.stand != "foe"):
                    out.append((c, x, y, ok))
                continue
            if c.what == "drone":
                dl.add_circle_filled((x, y), 1.8 * k, hud.col(colour, 0.85))
                continue
            if c.what in ("station", "gate"):  # (it's named with the places)
                continue
            r = max(SPOT * k * (0.6 if c.what in ("cargo", "person", "missile") else 1.0),
                    min(f.height * 0.3, c.long / max(1.0, c.far) * big))
            thing = c.stand == "object"
            self._box(dl, x, y, r, colour, k, 1.2 if thing else 1.6, 0.55 if thing else 0.85, r > 16 * k)
            if tags >= TAGS or any(abs(x - a) < 74 * k and abs(y + r - b) < 22 * k for a, b in shown):
                continue
            tags += 1
            shown.append((x, y + r))
            dist = far_words(c.far)
            hud.text(dl, (x, y + r + 8 * k), colour, c.name[:24], 11 * k, centre=True, alpha=0.9)
            what = ds.called(c.kind) if c.what == "ship" else ""
            hud.text(dl, (x, y + r + 19 * k), colour, f"{what}  {dist}".strip(), 9.5 * k, centre=True, alpha=0.7)
        self._crowds(dl, f, k, out)

    def _crowds(self, dl, f, k, out):
        """Those out of view, along the edge: whoever would stand on another of the same colour is counted with it."""
        from andopy_gui.maker.cosmos_game import far_words
        m, step = 20 * k, 17 * k
        x0, y0, x1, y1 = self.sights(f).pins
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        # [x, y, dx, dy, colour, how many, nearest], and the target's place
        held = [[*self.kept, 0, 0, None, 0, 0]] if self.kept else []
        for c, x, y, ok in out:
            ex, ey, dx, dy = self._edge(f, x, y, ok, m, k)
            colour = COLOURS[c.stand]
            same = next((h for h in held if h[4] == colour and math.hypot(h[0] - ex, h[1] - ey) < step * 1.6), None)
            if same:
                same[5] += 1
                same[6] = min(same[6], c.far)
                continue
            for i in range(12):  # (another colour's there: beside it)
                if all(abs(h[0] - ex) >= step or abs(h[1] - ey) >= step for h in held):
                    break
                if x0 + m + 1 < ex < x1 - m - 1:
                    ex = max(x0 + m, min(x1 - m, ex + step * (1 if ex < cx else -1)))
                else:
                    ey = max(y0 + m, min(y1 - m, ey + step * (1 if ey < cy else -1)))
            held.append([ex, ey, dx, dy, colour, 1, c.far])
        held = [h for h in held if h[5]]
        for x, y, dx, dy, colour, n, far in held:
            r = 5.5 * k
            self._box(dl, x, y, r, colour, k, 1.6)
            self._head(dl, x + dx * 12 * k, y + dy * 12 * k, dx, dy, 5 * k, colour)
            side = -1 if x > cx else 1
            words = (f"{n}  " if n > 1 else "") + (far_words(far) if colour == COLOURS["foe"] else "")
            if words:
                size = 10.5 * k
                tw = imgui.calc_text_size(words)[0] * size / max(1.0, imgui.get_font_size())
                at = x + side * 11 * k - (tw if side < 0 else 0.0)
                hud.text(dl, (at, y - size / 2), colour, words, size, alpha=0.95)
        self.crowds = held

    def _head(self, dl, x, y, dx, dy, s, colour, alpha=0.95):
        """An arrow's head, its tip at a place."""
        dl.add_triangle_filled((x + dx * s, y + dy * s), (x - dx * s - dy * s, y - dy * s + dx * s),
                               (x - dx * s + dy * s, y - dy * s - dx * s), hud.col(colour, alpha))

    def _toward(self, dl, f, k, p, colour, r):
        """An arrow round the middle of the view, to something that isn't there already."""
        x, y, ok = self.spot(f, p)
        cx, cy = self.sights(f).middle
        dx, dy = x - cx, y - cy
        n = math.hypot(dx, dy)
        if ok and n < r * 1.35:
            return False
        dx, dy = (dx / n, dy / n) if n > 1e-6 else (0.0, 1.0)
        s = 7 * k
        x, y = cx + dx * r, cy + dy * r
        self._head(dl, x, y, dx, dy, s, colour)
        dl.add_line((x - dx * s * 2.6, y - dy * s * 2.6), (x - dx * s, y - dy * s), hud.col(colour, 0.7), 2.0 * k)
        return True

    def _aim_of_it(self):
        """(name, where from you) of what you're about just now: your course, or the job you're on. Or None."""
        at = self.course_at()
        if at is not None:
            return self.course_name(), self.sc.rel(at)
        u = self.u
        for j in [self.tale.job(u), *u.you.jobs[:1]]:
            to = self.goal_of(j) if j else None
            at = self.course_at(to) if to else None
            if at is not None:
                return j["title"][:26], self.sc.rel(at)
        return None

    def _objective(self, dl, f, k, p, name):
        """A gold box round it, a tag, and an arrow from the middle."""
        self._toward(dl, f, k, p, GOLD, 104 * k)
        return self._tagged(dl, f, k, p, name, GOLD)

    def _tagged(self, dl, f, k, p, name, colour):
        """A box and a tag over a place, or at the edge with an arrow's head. Where the box is."""
        from andopy_gui.maker.cosmos_game import far_words
        x, y, ok = self.spot(f, p)
        S, m = self.sights(f), 34 * k
        x0, y0, x1, y1 = S.rect
        if not S.seen(x, y, ok, m):
            x, y, dx, dy = self._edge(f, x, y, ok, m, k)
            self._head(dl, x + dx * 17 * k, y + dy * 17 * k, dx, dy, 6 * k, colour)
        self._box(dl, x, y, 10 * k, colour, k, 2.0)
        words, size = f"{name}  {far_words(ds.size(p))}", 12 * k
        half = imgui.calc_text_size(words)[0] * size / max(1.0, imgui.get_font_size()) / 2
        under = 19 if y < y0 + (y1 - y0) * 0.8 else -19
        hud.text(dl, (max(x0 + half + 6 * k, min(x1 - half - 6 * k, x)), y + under * k), colour, words, size,
                 centre=True)
        return x, y

    # ------------------------------------------------------------------ the radar
    def _scope_place(self, f, k):
        """(middle, how wide its disc is, half)."""
        if self.helm.live:                               # (on the ship's own screen, over the bars or beside them)
            x0, y0, x1, y1 = self.helm.live[0]
            return ((x0 + 200, y0 + 118), 150) if y1 - y0 > 300 else ((x0 + 122, y0 + 104), 108)
        if self.ctl.touch:
            x0, y0, x1, y1 = self.btn["m"].rect()
            return ((x0 + x1) / 2, (y0 + y1) / 2), min(x1 - x0, y1 - y0) * 0.48
        return (76 * k, f.height - 150 * k), 62 * k

    def _radar(self, dl, f, k):
        """A disc seen from behind and above: what's ahead is up, and a stalk says how far over or under you it is."""
        from andopy_gui.maker.cosmos_game import far_words
        sc = self.sc
        (cx, cy), R = self._scope_place(f, k)
        flat, tall = 0.46, 0.5
        near = sc.radar_reach()
        far = max([near] + [c.far for c in self.contacts if c.what == "ship" and c.stand not in ("yours", "friend")]) \
            if sc.pinged > 0 else near
        share = lambda d: min(1.0, math.log1p(d / 600.0) / math.log1p(far / 600.0))  # noqa: E731
        ring = lambda r: [(cx + math.sin(a) * R * r, cy - math.cos(a) * R * r * flat)  # noqa: E731
                          for a in (i / 40 * 2 * math.pi for i in range(41))]
        dl.add_convex_poly_filled(ring(1.0)[:-1], hud.col((6, 18, 26), 0.55))
        for r, a in ((1.0, 0.75), (share(far / 10), 0.35), (share(far / 100), 0.25)):
            dl.add_polyline(ring(r), hud.col((90, 190, 220), a), 1.2)
        for a in (0.7, -0.7):  # (what's in view)
            dl.add_line((cx, cy), (cx + math.sin(a) * R, cy - math.cos(a) * R * flat),
                        hud.col((90, 190, 220), 0.3), 1.0)
        for i in range(6):
            a = (self.swept - i * 0.012) * 2 * math.pi
            dl.add_line((cx, cy), (cx + math.sin(a) * R, cy - math.cos(a) * R * flat),
                        hud.col((110, 230, 220), 0.42 - i * 0.065), 1.6)
        if sc.pinged > 58:  # (the scan going out)
            dl.add_polyline(ring((60 - sc.pinged) / 2), hud.col((160, 240, 255), 0.9), 2.0)
        aim = self._aim_of_it()
        blips = [(c.at, COLOURS[c.stand], c) for c in reversed(self.contacts)]
        if aim is not None:
            blips.append((aim[1], GOLD, None))
        for at, colour, c in blips:
            x, y, z = ds.qback(sc.ship.q, at)
            d = max(1.0, ds.size(at))
            r = share(d) * R
            bx, by = cx - x / d * r, cy - z / d * r * flat
            up = by - y / d * r * tall
            dl.add_line((bx, by), (bx, up), hud.col(colour, 0.4), 1.0)
            small = c is not None and c.what in ("drone", "cargo", "person", "wreck")
            s = (1.3 if small else 2.4) * k
            if c is None or c.what in ("station", "gate"):
                self._box(dl, bx, up, s, colour, k, 1.3)
            else:
                dl.add_rect_filled((bx - s, up - s), (bx + s, up + s), hud.col(colour, 0.95))
            if c is not None and c.id and c.id == sc.target:
                dl.add_circle((bx, up), 5.5 * k, hud.col(colour, 0.95), 16, 1.4)
        dl.add_triangle_filled((cx, cy - 4 * k), (cx - 3 * k, cy + 3 * k), (cx + 3 * k, cy + 3 * k),
                               hud.col((255, 255, 255), 0.95))
        foes = sum(c.stand == "foe" and c.what == "ship" for c in self.contacts)
        words = f"{foes} hostile" if foes else "Scanning" if self.sweeping or sc.scanning > 0 else far_words(far)
        hud.text(dl, (cx, cy + R * flat + 7 * k), COLOURS["foe"] if foes else DIM, words, 10.5 * k, centre=True)


__all__ = ["COLOURS", "Scope"]
