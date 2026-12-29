"""The plain text of a wrist menu (andopy_gui.wristmenu): read, written again, and what's wrong with one; and what its
editor does to the lines.

    python tests/gui/test_wristmenu.py
"""
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "app", "src", "main", "python"))

from andopy_gui import wristmenu as wm  # noqa: E402

failures = []


def check(name, ok, detail=""):
    print("ok  " if ok else "FAIL", name, "" if ok else detail)
    if not ok:
        failures.append(name)


EXAMPLE = wm.__doc__.split("\n\n")[1]
EXAMPLE = "\n".join(line[4:] for line in EXAMPLE.splitlines()) + "\n"


def shape(page):
    return [(r.kind, r.words, r.name, r.more, r.low, r.high, r.by, r.ways, shape(r)) for r in page.rows]


def test_reading():
    p = wm.parse(EXAMPLE)
    check("every kind of line", [r.kind for r in wm.every(p)] ==
          ["note", "text", "page", "fill", "do", "page", "yes", "range", "choice", "page", "text", "do"],
          [r.kind for r in wm.every(p)])
    rows = {r.words: r for r in wm.every(p)}
    r = rows["Drink a potion"]
    check("a button, and what with", (r.name, r.more) == ("use", "potion"), r)
    r = rows["Loudness"]
    check("a slider", (r.name, r.low, r.high) == ("volume", 0.0, 10.0), r)
    check("one of several", rows["Pace"].ways == ["slow", "normal", "fast"])
    check("just as they are", "These words are shown just as they are -> see?" in rows)
    check("written as it was", wm.dump(p) == EXAMPLE, wm.dump(p))
    check("tabs are as good", shape(wm.parse("A:\n\tB -> b\n\tC:\n\t\tD -> d\nE -> e")) ==
          shape(wm.parse("A:\n    B -> b\n    C:\n        D -> d\nE -> e")))


def test_what_is_wrong():
    for text, line in (("A -> \n", 1), ("A:\nB = 7 to 3\n", 2), ("A = v 9 to 1", 1), ("A = v one", 1),
                       ("<- two words", 1), ("One\n    Two", 2), ("A:\n    B\n  C\n", 3), (":", 1), ("A = v a / / b", 1)):
        got = wm.problems(text)
        check(f"wrong: {text!r}", [w.line for w in got] == [line], got)
        try:
            wm.parse(text)
            check("and it's raised", False)
        except wm.Wrong as e:
            check("and it's raised", e.line == line and str(e).startswith(f"line {line}:"))
    m = wm.Menu("A -> a\nB = b\n<- c\nD -> d", {"d": print}, {"x": 1})
    check("what a program hasn't got", [n for n, _ in m.missing()] == [1, 2, 3], m.missing())


def test_values():
    class Player:
        gold, health = 12, 7.5

    m = wm.Menu("Bag:\n    A", values=Player())
    check("values in words", m.words("{gold} gold, {health:.2f}, {nothing}") == "12 gold, 7.50, ?")
    m.set("gold", 3)
    check("set", m.values.gold == 3)
    m.at = ["Bag"]
    check("a page", m.here.words == "Bag" and m.back() and not m.back() and m.here is m.page)
    m.at = ["Gone"]
    check("one that isn't there any more", m.here is m.page and m.at == [])


def test_editor():
    rnd = random.Random(4)
    words = ["Save", "a -> b", "x = y", "# no", '"quoted"', "Ends with:", "<- in", "{gold}", " spaces ", "A = b c / d"]
    bad = 0
    for n in range(300):
        e = wm.Editor(EXAMPLE if n % 2 else "")
        for _ in range(rnd.randrange(1, 14)):
            every = list(wm.every(e.page))
            e.chosen = rnd.choice(every + [None])
            what = rnd.random()
            if what < 0.45 or e.chosen is None:
                e.add(rnd.choice(list(wm.KINDS)))
            elif what < 0.6:
                e.remove()
            elif what < 0.85:
                had = len(every)
                e.move(rnd.choice((-1, 1)))
                bad += len(list(wm.every(e.page))) != had
            elif e.chosen.kind != "fill":
                e.chosen.words = rnd.choice(words)
                e._changed()
            again = wm._parse(e.text)
            bad += bool(again[1]) or [r.kind for r in wm.every(again[0])] != [r.kind for r in wm.every(e.page)]
            bad += wm.dump(again[0]) != e.text
            if bad:
                check("the editor's lines are always a menu", False, (e.text, again[1]))
                return
    check("the editor's lines are always a menu", True)
    e = wm.Editor("A:\n    B -> b\nC -> c\n")
    e.chosen = e.page.rows[1]
    e.move(-1)
    check("up, into the page above", e.text == "A:\n    B -> b\n    C -> c\n", e.text)
    e.move(-1)
    e.move(-1)
    check("and out over it", e.text == "C -> c\nA:\n    B -> b\n", e.text)


for name, fn in list(globals().items()):
    if name.startswith("test_"):
        fn()
print(f"\n{len(failures)} failure(s): {', '.join(failures)}" if failures else "\nall wrist menu tests passed")
sys.exit(bool(failures))
