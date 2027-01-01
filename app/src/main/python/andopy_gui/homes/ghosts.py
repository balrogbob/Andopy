"""What's seen of the tools of a builder.Builder: what there'd be if it were pressed, what would be changed, the handles
of what's chosen, where it's pointed, and the edges of the land.

    q = Ghosts(builder, (-8, -8, 8, 8))       # the land: from (x, z) to (x, z)
    q.draw(view, back)                        # view: a maker.hifi_view.View that's begun; back: the matrix from the
                                              # building's axes to the picture's
"""
import numpy as np

from andopy_gui.gl import gles as g
from andopy_gui.homes import builder as making
from andopy_gui.maker import hifi_view
from procibattle import joinery
from procibattle.joinery import JoineryError


def _swollen(s, b, by=0.012):
    """What makes a step a hair bigger about its middle, so that it's seen over what's in the same place."""
    lo, hi = making.box_of(s, b)
    k = 1.0 + by / np.maximum(hi - lo, 0.05)
    m = np.diag((*k, 1.0))
    m[:3, 3] = (lo + hi) / 2 * (1.0 - k)
    return s.matrix @ m @ np.linalg.inv(s.matrix)


class Ghosts:
    """See the module's doc."""

    def __init__(self, builder, land):
        self.builder, self.land, self._made = builder, land, {}

    def part(self, key, steps):
        """Steps as a Thing, by themselves: kept as long as they're the same."""
        b = self.builder.b
        now = tuple(steps), tuple(b.colours.values())
        was = self._made.get(key)
        if was is None or was[0] != now:
            if was is not None and was[1] is not None:
                was[1].delete()
            t = None
            try:
                rows = [s.but(how="add") if "how" in s.fields else s for s in steps]
                rows = [s if s.colour >= 0 or s.name == "kit" else s.but(colour=0) for s in rows]
                a = b.copy("part", rows).solid().arrays() if rows else None
                t = hifi_view.Thing(a) if a is not None and len(a["idx"]) else None
            except JoineryError:
                pass
            self._made[key] = was = now, t
        return was[1]

    def simple(self, kind):
        if kind not in self._made:
            q = joinery.Building(kind, {"lit": ("lit", (1.0, 0.72, 0.34), 1.6)})
            if kind == "ball":
                q.ball((0, -0.5, 0), (1, 1, 1), "lit", sides=12)
            elif kind == "beam":
                q.box((0, -0.0015, -0.5), (0.003, 0.003, 1.0), "lit")
            else:
                x0, z0, x1, z1 = self.land
                for x in (x0, x1):
                    q.box((x, 0, (z0 + z1) / 2), (0.05, 0.03, z1 - z0), "lit")
                for z in (z0, z1):
                    q.box(((x0 + x1) / 2, 0, z), (x1 - x0, 0.03, 0.05), "lit")
            self._made[kind] = None, hifi_view.Thing(q.solid().arrays())
        return self._made[kind][1]

    def draw(self, v, back, beam=None, near=0.05, far=200.0, through=False):
        """beam: the matrix of the hand that points (along its -z), or None; near, far: how the picture's depth goes;
        through: whether what there'd be is seen through what's before it (rock, say)."""
        b, rows, reach = self.builder, [], (near, far)
        t = self.part("ghost", b.ghosts())
        if t is not None:
            cut = any(s.how == "cut" for s in b.ghosts())
            burn = (1.0, 0.15, 0.08, 0.55) if not b.fits or cut else (0.45, 0.75, 1.0, 0.22)
            rows.append((t, back @ _swollen(b.ghosts()[0], b.b), {"burn": burn}))
        i = b.marked()
        t = self.part("marked", [b.b.steps[k] for k in b.whole(i)] if i is not None and i < len(b.b.steps) else [])
        if t is not None:
            burn = (1.0, 0.25, 0.1, 0.6) if b.tool == "away" else (1.0, 0.75, 0.25, 0.45)
            rows.append((t, back @ _swollen(b.b.steps[i], b.b), {"burn": burn}))
        if rows:
            if through:
                g.glDepthFunc(g.GL_ALWAYS)
                v.draw(rows, *reach, seeing=0.25)
                g.glDepthFunc(g.GL_LESS)
            v.draw(rows, *reach, seeing=0.55)
        m = np.eye(4)
        m[1, 3] = b.deck
        lit, over = [(self.simple("edge"), back @ m)], []
        for p, _, _ in b.handles() if b.tool == "size" else ():
            m = np.eye(4)
            m[:3, 3] = p
            far = float(np.linalg.norm((back @ m)[:3, 3]))
            over.append((self.simple("ball"), back @ m @ np.diag((*[0.05 + 0.014 * far] * 3, 1.0))))
        if beam is not None:
            far = b.spot[0] if b.spot is not None else 6.0
            lit.append((self.simple("beam"), back @ beam @ np.diag((1.0, 1.0, max(0.05, far), 1.0))))
        if b.spot is not None and not b.busy:
            m = np.eye(4)
            m[:3, 3] = b.spot[1]
            lit.append((self.simple("ball"), back @ m @ np.diag((*[0.02 + 0.004 * b.spot[0]] * 3, 1.0))))
        v.draw(lit, *reach)
        if over:                                         # (its handles are in the middle of its sides: seen through it)
            g.glDepthFunc(g.GL_ALWAYS)
            v.draw(over, *reach)
            g.glDepthFunc(g.GL_LESS)

    def delete(self):
        for _, t in self._made.values():
            if t is not None:
                t.delete()
        self._made = {}
