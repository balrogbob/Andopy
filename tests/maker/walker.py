"""Somebody who plays the backrooms mode by its rules alone (andopy_gui.maker.backrooms), without a window: they walk to
whatever's needed next, do it, and go on, till they're out."""
import math

from andopy_gui.maker import backrooms, project
from procibattle import backrooms as B

STEP = 0.05


def spec(**said):
    return {**project.DEFAULTS_BACKROOMS_WANDER, "levels": [], "notes": [], **said}


def run(clock=100.0, **said):
    return backrooms.Run(spec(**said), clock if callable(clock) else lambda: clock)


def go(r, at, near=0.5, limit=120.0, fast=False):
    """Walks to a place, opening what doors there are. Whether they got there."""
    way, think, t, level = [], 0.0, 0.0, r.level
    while t < limit and r.state == "in" and r.next is None and r.level is level:
        if math.hypot(at[0] - r.x, at[1] - r.z) < near:
            return True
        think -= STEP
        if think <= 0:
            think = 2.0
            way = r.world.path((r.x, r.z), at, 1, 40000, True, True)
            for u in r.usable(r.x, r.z, 1.7):
                if u.kind == "room_door" and r.k.get(u.id, 0.0) < 0.5:
                    r.press(u)
        while way and math.hypot(way[0][0] - r.x, way[0][1] - r.z) < 0.3:
            way.pop(0)
        to = way[0] if way else at
        a, b = to[0] - r.x, to[1] - r.z
        n = math.hypot(a, b) or 1.0
        r.yaw = math.atan2(-a, -b)
        r.step(STEP, (a / n, b / n), fast=fast, jump=r.world.depth(r.x, r.z) > 0.4)
        t += STEP
    return False


def before(r, goal):
    """What's been put somewhere to be found, and where to stand to use it: (spot, place), or None if it's too far off
    to be there yet."""
    p = r.world.plan(*goal["at"])
    kind = {"exit": r.level.exits, "work": r.level.work}.get(goal["kind"], goal["kind"])
    for s in p.spots if p is not None else ():
        if s["kind"] == kind:
            m = backrooms.frame_of(r.world, goal["at"], s)
            q = m[:3, :3] @ (0.0, 0.0, 0.75) + m[:3, 3]
            return s, r._free(q[0], q[2])
    return None


def use(r, s, goal):
    """Does what's to be done with it."""
    if s["kind"] == "ghost":                             # a wall that isn't one: straight on
        m = backrooms.frame_of(r.world, goal["at"], s)
        q = m[:3, :3] @ (0.0, 0.0, -0.3) + m[:3, 3]
        for _ in range(60):
            if r.next is None:
                r.step(STEP, (q[0] - r.x, q[2] - r.z))
        return
    u = next(u for u in r.usable(r.x, r.z) if u.kind == s["kind"])
    if s["kind"] == "valve":
        for k in range(1, 21):
            r.turn(u, k / 20)
            r.step(STEP)
    else:
        (r.take if s["kind"] in backrooms.TAKEN else r.press)(u)
        for _ in range(40):
            r.step(STEP)


def play(r, limit=3000.0, seen=None):
    """Plays on till it's over, or for so many seconds of it. Its state. seen(r): called now and then."""
    lost = 0
    while r.state == "in" and r.took < limit and lost < 12:
        if seen is not None:
            seen(r)
        if r.next is not None:
            r.enter(*r.next)
            continue
        if not r.world.goals:
            r.step(STEP)
            lost += 0.05
            continue
        goal, side = r.world.goals[0], B.N * r.world.cell
        got = before(r, goal)
        if got is None:                                  # towards it, as far as the rooms are there
            x, z = ((q + 0.5) * side for q in goal["at"])
            k = min(1.0, 22.0 / max(1e-6, math.hypot(x - r.x, z - r.z)))
            go(r, r._free(r.x + (x - r.x) * k, r.z + (z - r.z) * k), 1.0, 40.0)
        elif go(r, got[1]):
            use(r, got[0], goal)
        else:
            lost += 1
    return r.state
