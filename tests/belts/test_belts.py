"""Tests andopy_belts (procibattle.factory's belts stepped in native code) against the real C library,
built here with the system's C compiler: the same factory gives the same items as stepping it in
Python, placing and taking away pieces, machines and carts with native belts, drawing rows, and speed.

Run: python tests/belts/test_belts.py  (exits nonzero on failure; needs numpy)
"""
import os
import subprocess
import sys
import tempfile
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
CPP = os.path.join(ROOT, "app", "src", "main", "cpp")
OUT = tempfile.mkdtemp(prefix="andopy-belts-")
LIB = os.path.join(OUT, "libandopy_voxel.so")

subprocess.run([os.environ.get("CC", "cc"), "-shared", "-fPIC", "-O2", "-w", "-fvisibility=hidden", "-I" + CPP]
               + [os.path.join(CPP, s) for s in ("andopy_voxel.c", "andopy_voxel_model.c", "andopy_draw.c",
                                                  "andopy_surface.c", "andopy_belts.c")]
               + ["-o", LIB, "-lm"], check=True)
os.environ["ANDOPY_VOXEL_LIB"] = LIB
sys.path.insert(0, os.path.join(ROOT, "app", "src", "main", "python"))

import andopy_belts  # noqa: E402
from procibattle import factory as F  # noqa: E402

failures = []


def check(name, cond, detail=""):
    if not cond:
        failures.append(name)
        print("FAIL", name, detail)


def snapshot(f):
    return ([(p.kind, p.x, p.z, [list(it) for it in p.items], dict(p.inbox), list(p.outbox), dict(p.store))
             for p in f.pieces], dict(f.made), [c.to_dict() for c in f.carts])


def test_same():
    check("library loads", andopy_belts.available())
    a, b = F.demo(3, 9), F.demo(3, 9, belts=andopy_belts.Belts())
    same = True
    for k in range(1200):
        a.step(0.05)
        b.step(0.05)
        if k % 50 == 0 and snapshot(a) != snapshot(b):
            same = False
            print("differs at step", k)
            break
    check("the same items as in Python", same and snapshot(a) == snapshot(b))
    check("the works make bars", b.made.get("copper_bar", 0) > 0, b.made)


def test_changes():
    f = F.Factory(belts=andopy_belts.Belts())
    line = f.belt_line("belt", 0, 0, F.EAST, 4)
    check("the front steps first", [p for p in f.belt_order() if p.belt] == line[::-1])
    check("an item goes on", line[0].take("stone") and line[0].items == [["stone", 0.0]])
    check("a belt with an item at its start wants no more", not line[0].wants("coal"))
    for _ in range(60):
        f.step(0.1)
    check("it waits at the end of the line", line[3].items == [["stone", 1.0]], line[3].items)
    f.place("crate", 4, 0)
    for _ in range(10):
        f.step(0.1)
    check("then goes into a crate placed there", f.at(4, 0).store == {"stone": 1})
    line[2].take("coal")
    f.place("belt", 0, 1, F.NORTH)          # a change: the items stay where they were
    check("items keep their places when pieces change", line[2].items == [["coal", 0.0]], line[2].items)
    check("taking a belt away gives back its items", f.remove(2, 0) == {"coal": 1})
    line[1].items = [["copper_ore", 0.5], ["stone", 0.1]]
    check("items can be set", line[1].items == [["copper_ore", 0.5], ["stone", 0.1]])
    rows = f.belts.dump()
    check("a dump of every item", rows.shape == (2, 3) and f.belts.names[int(rows[0, 1])] == "copper_ore"
          and f.belts.belt(int(rows[0, 0])) is line[1], rows)
    g = F.Factory.from_dict(f.to_dict(), belts=andopy_belts.Belts())
    check("saved and loaded", g.at(1, 0).items == line[1].items)


def test_carts():
    f = F.Factory(belts=andopy_belts.Belts())
    for x in (0, 1):
        for z in (0, 1):
            f.deposits[(x, z)] = "copper_vein"
    f.place("drill", 0, 0, F.EAST)
    f.belt_line("belt", 2, 0, F.EAST, 3)       # to the rails
    for x in range(5, 12):
        f.place("rail", x, 0)
    f.place("crate", 12, 0)
    c = f.add_cart(5, 0, F.EAST)
    for _ in range(2400):
        f.step(0.05)
    check("a belt loads a cart that takes it to a crate", f.at(12, 0).store.get("copper_ore", 0) >= 6,
          (f.at(12, 0).store, c.cargo))


def timed(belts):
    f = F.Factory(belts=belts)
    for r in range(40):
        x0, z0, s = 0, r * 14, 12
        for k in range(s):
            f.place("belt", x0 + k, z0, F.EAST)
            f.place("belt", x0 + s, z0 + k, F.NORTH)
            f.place("belt", x0 + s - k, z0 + s, F.WEST)
            f.place("belt", x0, z0 + s - k, F.SOUTH)
    for p in f.pieces:
        p.take("stone")
        p.take("coal", 0.5)
    f.step(0.0)
    t = time.perf_counter()
    for _ in range(200):
        f.step(1 / 60)
    return time.perf_counter() - t, sum(len(p.items) for p in f.pieces), len(f.pieces)


def test_speed():
    py, n1, belts = timed(None)
    nat, n2, _ = timed(andopy_belts.Belts())
    print(f"{belts} belts, {n1} items, 200 steps: Python {py * 1000:.0f} ms, native {nat * 1000:.0f} ms "
          f"({py / max(nat, 1e-9):.1f}x)")
    check("loops keep their items", n1 == n2 and n1 >= belts, (n1, n2))
    check("native is faster", nat * 3 < py, (py, nat))


def main():
    for t in (test_same, test_changes, test_carts, test_speed):
        print("--", t.__name__)
        try:
            t()
        except Exception:
            traceback.print_exc()
            failures.append(t.__name__)
    print("FAILED: " + ", ".join(failures) if failures else "all belt tests passed")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
