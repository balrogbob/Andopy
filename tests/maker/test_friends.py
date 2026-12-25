"""Tests maker games played with friends (andopy_gui.maker.together): each type is played between two programs, a host
and a guest, and both must come to the same thing; and what can go wrong in a game with friends.

Run: python tests/maker/test_friends.py [test names]  (exits nonzero on failure; needs what test_maker.py does)
"""
import json
import os
import random
import subprocess
import sys
import time
import traceback

from test_maker import WORK, busy, check, failures, harness, program, shot

STAGED = """
import os
from andopy_gui import gl, imgui
from andopy_gui.maker import project, %(mod)s
p = project.new(os.path.join(%(work)r, "%(name)s_friends"), preset="%(name)s")
view = gl.window(p.title)
ui = imgui.Renderer(view)
game = %(mod)s.%(cls)s(p, view, ui)
gl.run(view, game.frame)
"""
KINDS = {"lanternhook": ("table_play", "Tables"), "kettleford": ("tactics_play", "Skirmishes"),
         "larkspur": ("racing_play", "Racing"), "thistledown": ("platformer_play", "Platformer"),
         "starling": ("tower_play", "Defence")}


def online(k):
    """andopy_gui.net with its settings and its finding kept to this test. k: a number of the test's own."""
    from andopy_gui import net
    net._path = lambda: os.path.join(WORK, f"net{k}.json")
    net.FIND = 21000 + (os.getpid() * 7 + int(k)) % 20000
    net._settings.clear()
    net._settings.update(name="Wren", relay="", password="", address="")
    return net


def here(room):
    return "127.0.0.1:" + (room.addresses[0].split(":") + ["47611"])[1]


def until(cond, seconds=15.0):
    """Frames of a driver (yield from this) until cond() holds, in real time."""
    end = time.monotonic() + seconds
    while not cond():
        if time.monotonic() > end:
            return False
        time.sleep(0.004)
        yield
    return True


def source(name):
    mod, cls = KINDS[name]
    return program(f"friends_{name}.py", STAGED % {"work": WORK, "name": name, "mod": mod, "cls": cls})


def ready(game):
    """Until a stage is loaded and everybody's there."""
    yield from until(lambda: game.together and game.state != "loading" and not game.party.waiting, 90)


# ---------------------------------------------------------------- what each end does, by the name of the test

def play_table(game, seen, me):
    """Plays whatever is on the table with moves of its own, to the end or for a good while."""
    from procibattle import cardduel as D
    rng = random.Random(me)
    t = game.table
    seen["seats"], seen["kind"] = list(t.seats.values()), t.spec["kind"]
    long = 26

    def moves():
        return len(t.past) if t.spec["kind"] == "board" else t.g.turns if t.spec["kind"] == "track" else t.done

    def step():
        if t.spec["kind"] == "board":
            if t.mine() and not t.going and moves() < long:
                t.choose(rng.choice(t.g.moves()))
        elif t.spec["kind"] == "track":
            if t.can():
                t.roll() if t.g.dice is None else t.pick(rng.choice(t.g.moves()))
        elif t.mine() and not t.busy() and t.g.turn == 1:
            t.choose(D.think(t.g, "steady", 3))
        return t.result is not None or t.spec["kind"] == "board" and moves() >= long and not t.going
    yield from until(step, 90)
    d = t.g.to_dict()
    if t.spec["kind"] == "duel" and t.turned:
        d = dict(d, turn=3 - d["turn"], sides=d["sides"][::-1])
    seen["result"] = t.result and t.result[2]
    seen["end"] = json.loads(json.dumps({k: v for k, v in d.items() if k not in ("events", "log")}, default=str))
    seen["moves"] = moves()


def play_tactics(game, seen, me):
    """Each commands their own of the band as the computer would, by the orders the screen gives."""
    from procibattle import tactics as T
    f = game.fight
    f.opt["quick"] = True
    seen["mine"] = [u.id for u in game.battle.heroes() if f.mine(u)]
    tried = set()

    def step():
        b = game.battle
        if game.scene:
            game.scene.clear()
        if b.over or b.round >= 4:
            return True
        if b.side == 0 and not f.busy and not f.asked and not game.party.orders:
            u = next((u for u in b.heroes() if f.mine(u) and not u.done), None)
            if u is None:
                return False
            if (b.round, u.id) in tried:                        # one walk, then a blow if there's one, then enough
                for k in b.skills(u):
                    if not b.ready(u, k):
                        for c in sorted(b.targets(u, k)):
                            if sum(e.harm for e in b.preview(u, k, c) if e.unit is not None and e.unit.side) > 0:
                                f.order("act", u.id, None, k, c)
                                return False
                f.order("rest", u.id)
                return False
            tried.add((b.round, u.id))
            near = min((q.at for q in b.units if q.side == 1 and q.here), default=u.at,
                       key=lambda c: abs(c[0] - u.at[0]) + abs(c[1] - u.at[1]))
            to = min(sorted(b.reach(u)), key=lambda c: abs(c[0] - near[0]) + abs(c[1] - near[1]))
            if to != u.at:
                f.order("walk", u.id, to)
        return False
    yield from until(step, 90)
    yield from until(lambda: not f.busy, 5)
    b = game.battle
    seen["round"], seen["over"] = b.round, b.over
    seen["end"] = json.loads(json.dumps(T.Battle.to_dict(b)))


def play_racing(game, seen, me):
    """The computer drives everybody's car, a lap of the race."""
    m = game.meet
    m.autoplay = True
    seen["owner"], seen["names"] = list(m.owner), sorted(m.info[id(r)]["name"] for r in m.racers)
    far = [k for k, r in enumerate(m.racers) if r.far]
    yield from until(lambda: m.started and m.race.time > 6.0, 60)
    seen["at"] = [[round(float(v), 1) for v in (r.pos[0], r.pos[2])] for r in m.racers]
    seen["when"] = m.race.time
    seen["heard"] = all(not m.racers[k].lost for k in far)
    yield from until(lambda: m.over, 100)
    seen["over"], seen["order"] = m.over, [m.owner[m.racers.index(r)] for r in m.standings()]
    seen["times"] = [r.finished and round(r.finished, 1) for r in m.standings()]


def play_platformer(game, seen, me):
    """The planner plays both heroes."""
    run = game.run
    seen["lives"] = run.lives
    yield from until(lambda: run.time > 3 and game.others, 40)
    seen["other"] = {k: [o["x"], o["y"], o["row"]] for k, o in game.others.items()}
    yield from until(lambda: run.over, 110)
    seen["over"], seen["home"] = run.over, sorted(run.home)
    seen["got"], seen["left"] = dict(run.got), [len(run.coins), len(run.gems)]
    seen["grid"] = ["".join(r) for r in run.level.grid]


def play_tower(game, seen, me):
    """Both build, on pads from either end; the host calls the waves, and one battle is put wrong."""
    b = game.battle
    game.speed = 4 if me == 0 else 1
    pads = list(b.pads) if me == 0 else list(b.pads)[::-1]
    for spot in pads[:2]:
        kind = next(k for k in b.allowed if b.spots(k) is b.pads)
        game.place(kind, spot)
        yield from until(lambda: b.tower_at(spot), 5)
    yield from until(lambda: len(b.towers) == 4, 10)
    seen["built"] = len(b.towers)
    if me == 0:
        game.next_wave()
    yield from until(lambda: b.wave >= 1 and len(b.creeps) > 1, 20)
    if me:
        b.gold += 500                                       # astray: it's put right from the host's
        yield from until(lambda: b.gold < 500, 10)
        seen["mended"] = b.gold
    t = next(t for t in b.towers if t["pos"] == tuple(pads[0]))
    game.sel = t
    game.upgrade()
    game._aim(t, "last")
    yield from until(lambda: b.wave >= 2 and b.time > 45 or b.over, 60)
    seen["modes"] = sorted([t["id"], t["mode"]] for t in b.towers)
    seen["wave"] = b.wave
    if me == 0:
        game.party.order(["mark"])
    n = until(lambda: any(c[1][0] == "mark" for c in game.party.log) and not game.party.orders, 10)
    yield from n
    seen["log"] = len(game.party.log)


PLAYS = {"table": play_table, "tactics": play_tactics, "racing": play_racing, "platformer": play_platformer,
         "tower": play_tower}


def guest(k, name, how, address):
    """The other end, in a program of its own: joins, plays, and prints what it has seen."""
    net, seen = online(k), {}

    def play(view, g):
        game = g["game"]
        game.party.lobby.open(net.join(game.party.lobby.game, "Ada", address))
        game.state, game.watch = "lobby", True              # (the planner plays platformers)
        yield from ready(game)
        try:
            yield from PLAYS[how](game, seen, game.party.me)
        except Exception:
            seen["error"] = traceback.format_exc()
        yield from until(lambda: not game.together, 30)         # (the host takes us back to the lobby)
        seen["lobby"] = game.state
        seen["script errors"] = list(game.scripts.errors)

    r = harness.run(source(name), frames=10 ** 6, size=(480, 270), drive=play)
    print(json.dumps(dict(seen, run=r.error), default=str))


def pair(k, name, how, choice, picture=None):
    """A stage between two programs: (what the host saw, what the guest saw)."""
    net, seen, other = online(k), {}, []

    def play(view, g):
        game = g["game"]
        game.state, game.watch = "lobby", True
        yield
        game.party.lobby.open(net.host(game.party.lobby.game, "Wren", seats=4))
        yield from until(lambda: game.party.room.state == "open")
        with open(shot(f"friends{k}.log"), "w") as log:
            other.append(subprocess.Popen(
                [sys.executable, os.path.abspath(__file__), "guest", str(k), name, how, here(game.party.room)],
                env=dict(os.environ, ANDOPY_SAVES=os.path.join(WORK, f"saves{k}")), stdout=subprocess.PIPE,
                stderr=log, text=True))
        yield from until(lambda: len(game.party.room.people) == 2, 60)
        game.party.choice.update(choice)
        yield
        yield picture and picture.replace(".png", "_lobby.png")
        seen["why"] = game.party._why(game.party.room)
        game.party.deal()
        yield from ready(game)
        yield
        if picture:
            for _ in range(6):
                yield
            yield picture
        try:
            yield from PLAYS[how](game, seen, 0)
        except Exception:
            seen["error"] = traceback.format_exc()
        yield from until(lambda: False, 1.0)
        game.party.to_lobby()
        yield
        seen["lobby"], seen["script errors"] = game.state, list(game.scripts.errors)
        yield from until(lambda: len(game.party.room.people) == 1, 40)
        game.party.leave()

    want = Wanted(any=1)
    r = harness.run(source(name), frames=10 ** 6, size=(960, 540), save=want, drive=want.drive(play))
    try:
        out, _ = other[0].communicate(timeout=60)
    finally:
        other[0].kill()
    theirs = json.loads(out.strip().splitlines()[-1]) if out.strip() else {"error": "see its log"}
    seen["run"] = r.error
    for who, d in (("host", seen), ("guest", theirs)):
        check(f"friends {name} {choice}: the {who}'s program is fine", not d.get("error") and not d.get("run")
              and d.get("lobby") == "lobby" and not d.get("script errors"), d)
    return seen, theirs


class Wanted(dict):
    """harness.run's save, for a driver that yields the path of a picture when it wants one."""
    path = now = None

    def __contains__(self, n):
        self.now, self.path = self.path, None
        return self.now is not None

    def __getitem__(self, n):
        return self.now

    def drive(self, play):
        def run(view, g):
            for self.path in play(view, g):
                yield
        return run


def same(name, a, b, *keys):
    for key in keys:
        check(f"friends {name}: the same {key} at both ends", key in a and a[key] == b.get(key),
              (str(a.get(key))[:600], str(b.get(key))[:600]))


# ---------------------------------------------------------------- the tests

def test_friends_board():
    a, b = pair(1, "lanternhook", "table", {"stage": 0}, shot("friends_board.png"))
    same("board", a, b, "end", "moves", "seats")
    check("friends board: a good many moves were made", a.get("moves", 0) >= 12, a)
    check("friends board: it's drawn", busy(shot("friends_board.png")) > 10)


def test_friends_track():
    a, b = pair(2, "lanternhook", "table", {"stage": 1})
    same("track", a, b, "end", "seats")
    check("friends track: played to the end, a computer in the third place", a.get("seats", [0])[-1] is None
          and a.get("result") and b.get("result"), (a, b))


def test_friends_duel():
    a, b = pair(3, "lanternhook", "table", {"stage": 4}, shot("friends_duel.png"))
    same("duel", a, b, "end", "seats", "moves")
    check("friends duel: one wins, the other's told so", "You win!" in (a.get("result"), b.get("result"))
          and a.get("result") != b.get("result"), (a.get("result"), b.get("result")))


def test_friends_tactics():
    a, b = pair(4, "kettleford", "tactics", {"stage": 0, "level": "normal"}, shot("friends_tactics.png"))
    same("tactics", a, b, "end", "round")
    check("friends tactics: the band is shared out", a.get("mine") and b.get("mine")
          and not set(a["mine"]) & set(b["mine"]), (a.get("mine"), b.get("mine")))


def test_friends_racing():
    a, b = pair(5, "larkspur", "racing", {"stage": 0}, shot("friends_racing.png"))
    same("racing", a, b, "owner", "order")
    check("friends racing: they hear of each other's cars", a.get("heard") and b.get("heard"), (a, b))
    off = [abs(p - q) for x, y in zip(a.get("at", []), b.get("at", [])) for p, q in zip(x, y)]
    check("friends racing: the cars are where the others have them", off and max(off) < 12.0, (a, b))
    check("friends racing: the times are the same", len(a.get("times", [])) == len(b.get("times", [0])) and all(
        (p is None) == (q is None) and abs((p or 0) - (q or 0)) < 0.2 for p, q in zip(a["times"], b["times"])), (a, b))


def test_friends_platformer():
    a, b = pair(6, "thistledown", "platformer", {"stage": 0, "way": "together"}, shot("friends_platformer.png"))
    same("platformer", a, b, "over", "home", "got", "left", "grid")
    check("friends platformer: both come home, and see each other on the way", a.get("over") == "won"
          and len(a.get("home", [])) == 2 and a.get("other") and b.get("other"), (a, b))


def test_friends_platformer_race():
    a, b = pair(7, "thistledown", "platformer", {"stage": 1, "way": "race"})
    same("platformer race", a, b, "over", "home")


def test_friends_tower():
    a, b = pair(8, "starling", "tower", {"stage": 0}, shot("friends_tower.png"))
    same("tower", a, b, "built", "modes")
    check("friends tower: both build", a.get("built") == 4, (a, b))
    check("friends tower: a battle gone astray is put right", b.get("mended", 999) < 500, b)


TESTS = [test_friends_board, test_friends_track, test_friends_duel, test_friends_tactics, test_friends_racing,
         test_friends_platformer, test_friends_platformer_race, test_friends_tower]


def main():
    if sys.argv[1:2] == ["guest"]:
        guest(*sys.argv[2:])
        return
    for t in [t for t in TESTS if len(sys.argv) < 2 or t.__name__ in sys.argv[1:]]:
        print("--", t.__name__, flush=True)
        try:
            t()
        except Exception:
            traceback.print_exc()
            failures.append(t.__name__)
    print("FAILED: " + ", ".join(failures) if failures else "all friends tests passed")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
