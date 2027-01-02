"""Tests maker games played with friends (andopy_gui.maker.together): each type is played between two programs, a host
and a guest, and both must come to the same thing; and what can go wrong in a game with friends.

Run: python tests/maker/test_friends.py [test names]  (exits nonzero on failure; needs what test_maker.py does)
Without names it runs them all, each in a program of its own, a few at a time.
"""
import json
import math
import os
import random
import subprocess
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from test_maker import EDIT, WORK, busy, check, failures, harness, program, shot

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
         "starling": ("tower_play", "Defence"), "village": ("runtime", "Game"), "claim": ("runtime", "Game"),
         "crypt": ("runtime", "Game"), "wintergate": ("strategy_play", "Battles"),
         "tallow": ("cosmos_play", "Voyages")}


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


SLOWEST = 240           # seconds a game may take: a busy machine draws a few frames a second, for both ends of it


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
    seen["in time"] = yield from until(step, SLOWEST)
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
    seen["in time"] = yield from until(step, SLOWEST)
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
        slow = lambda: time.sleep(0.4) or b.gold < 500      # (and it's a slow device, at two frames a second)
        end = b.time + 10                                   # the host tells its sum every 3 s of the battle's own time,
        yield from until(lambda: slow() or b.time > end, 120)   # which goes slower than ours if frames are few
        seen["mended"] = b.gold
    yield from both(game, "mended", 120)                    # (a host who's off by then can't put it right)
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


def spoil(rng, v):
    """v, a message as a game sends it, with something in it put wrong."""
    odd = [None, True, -1, 0, 1, 1e300, -7.5, "", "nonsense", "\u202e" * 50, [], {}, [[]], {"a": []}, 10 ** 30, "0", 3]
    if isinstance(v, (list, tuple, dict)) and v and rng.random() < 0.85:
        keys = list(v) if isinstance(v, dict) else range(len(v))
        k, out = rng.choice(list(keys)), dict(v) if isinstance(v, dict) else list(v)
        if rng.random() < 0.15:
            del out[k]
        else:
            out[k] = spoil(rng, v[k])
        return out
    return rng.choice(odd)


def moved(game):
    """How far a game has come, in whatever it counts."""
    for a, b in (("battle", "time"), ("run", "time"), ("meet", "clock")):
        if hasattr(getattr(game, a, None), b):
            return getattr(getattr(game, a), b)
    return game.time


def play_trouble(game, seen, me):
    """The guest talks nonsense, drops out, comes back, and leaves; the host talks nonsense too, and plays on."""
    import socket
    rng, party = random.Random(me), game.party
    said, asked, say, order = [], [], party.say, party.order
    party.say = lambda m, to=None, key=None: (said.append(m), say(m, to, key))
    party.order = lambda m: (asked.append(m), order(m))
    if hasattr(game, "meet"):
        game.meet.autoplay = True
    if getattr(game, "scene", None):                        # (what's said before a battle waits to be read)
        game.scene.clear()
    more = [["set", 1, "e1", {"alive": False, "line": 3}], ["give", 1, {"gold": 5, "item": "rope"}],
            ["flags", 1, {}, []],
            ["spawn", 1, "z/1", {"kind": "enemy", "pos": [1, 2, 3], "props": {}, "model": None}], ["door", 1, 0],
            ["exit", 0, "next"], ["ice", 1, [0, 0, 0], 2], ["dug", 1, [3, 4, 5]], ["fell", 1, "e1", 0],
            ["works", 1, "place", 3, 4, "belt", 0], ["build", "bow", [2, 3]], ["sell", 1], ["aim", 1, "last"],
            ["t", 3], ["act", 1, [2, 3], "strike", [4, 5]], ["walk", 1, [2, 3]], ["end"], {"left": 0}, ["coin", 1]]
    if party.hosting:                                       # (the host's orders are everybody's: only what it says)
        more = []
    yield from until(lambda: False, 2.0)
    party.say, party.order = say, order
    for k in range(240):
        if said:
            say(spoil(rng, rng.choice(said)))
        if more:
            order(spoil(rng, rng.choice(asked[-40:] + more)))
        if k % 6 == 0:
            yield
    yield from until(lambda: False, 2.0)
    seen["well"] = [game.together, game.state != "loading", len(party.here)]
    if me == 0:
        party.order(["mark"])
    yield from until(lambda: any(c == ["mark"] for w, c in party.log if w == 0), 30)
    if me:
        party.room._wire.sock.shutdown(socket.SHUT_RDWR)
        yield from until(lambda: party.room.people[0].away or party.room.state != "open", 5)
        yield from until(lambda: party.room.state == "open", 20)
        yield from until(lambda: False, 2.0)
        seen["back"] = [game.together, len(party.here)]
        game.party.to_lobby()
        return
    yield from until(lambda: party.here == [0], 40)
    if game.state in ("cleared", "dead"):                   # (nonsense can come out as "I've walked out of the exit",
        seen["after"] = game.state                          # which ends a level: the host presses the button under it)
        game.company.order("begin", game._next if game.state == "cleared" else game.index)
        yield from until(lambda: game.state == "play", 60)
    seen["alone"], was = [game.together, list(party.here)], moved(game)
    yield from until(lambda: False, 2.0)
    seen["on"] = moved(game) > was
    seen["state"] = getattr(game, "state", None)


def tell(game, word):
    """Says a word to the other end, and waits until it has said it too."""
    game.company.order("flags", {f"{word}{game.party.me}": 1}, [])
    yield from until(lambda: game.flags.get(f"{word}{1 - game.party.me}"), 40)


def beside(game, thing, off=1.0):
    game.player.pos = game.level.walk(thing.pos.copy(), (off, 0, 0))


WAVES = [[0, 1650, 0, 0, 0, 0, 1000], [250, 1900, 300, 0, 0, 0, 1000, 2], None]     # (presence.tell's)


def play_quest(game, seen, me):
    """Village Quest: each does some of it, and all of it is everybody's."""
    p, co = game.player, game.company
    other = next(iter(co.friends.values()))
    captain = next(e for e in game.entities if e.name == "Captain Hale")
    wolves = [e for e in game.entities if e.name == "Wolf"]
    yield from until(lambda: other.here, 20)
    from andopy_gui import presence
    if me:                                                  # the guest's in a headset, with a hand up
        presence.tell = lambda stage, feet, world=None: WAVES
        yield from tell(game, "waves")
    else:
        yield from until(lambda: other.seen.here, 10)
        at = [round(float(v), 2) for v in other.seen.hand(0)[:3, 3]]
        seen["waves"] = [other.seen.here, other.seen.shapes[0], at]
        yield from tell(game, "waves")
    if me:                                                  # the guest takes the quest
        beside(game, captain)
        game.use()
        seen["told"] = game.talking is not None
        game.talking = None
    yield from until(lambda: game.flags.get("quest"), 10)
    seen["quest"] = game.flags.get("quest")
    yield from tell(game, "quest")
    if me:                                                  # the wolves go for the guest, on the host's device
        beside(game, wolves[0], 5.0)
    p.health = p.max_health = 30.0
    yield from until(lambda: not (other if me == 0 else p).alive, 40)
    seen["down"] = [p.alive, other.alive]
    yield
    yield from until(lambda: p.alive and other.alive, 25)
    seen["up"] = [p.alive, other.alive, round(p.distance(other), 1) < 6.0]
    p.health = p.max_health = 5000.0
    yield from tell(game, "up")
    seen["wolves"] = [[round(float(v)) for v in e.pos[[0, 2]]] for e in wolves]
    gold = p.gold
    for k, e in enumerate(wolves):                          # two each
        if k % 2 == me:
            beside(game, e)
            while e.alive:
                game.harm(e, 15.0, p)
                yield from until(lambda: False, 0.05)
    yield from until(lambda: not any(e.alive for e in wolves), 20)
    seen["bounty"], gold = p.gold - gold, p.gold
    yield from tell(game, "wolves")
    seen["drops"] = sorted(e.key for e in game.entities if e.kind == "pickup")
    if me == 0:
        beside(game, captain)
        game.use()
        game.talking = None
    yield from until(lambda: game.flags.get("paid") and p.gold > gold, 10)
    held = [w for w in [p.weapon] + p.bag if w is not None and w["role"] == "melee" and w["rarity"] == "rare"]
    seen["pay"], seen["blade"] = p.gold - gold, [[w["name"], round(w["dps"], 1)] for w in held]
    yield from tell(game, "paid")
    if me:                                                  # and the guest leads the way down
        steps = next(e for e in game.entities if e.kind == "exit")
        p.pos = steps.pos.copy()
    yield from until(lambda: game.state == "cleared", 10)
    seen["cleared"] = game.state
    yield from until(lambda: False, 0.5)
    if me == 0:
        co.order("begin", game._next)
    yield from until(lambda: game.index == 1 and game.state == "play" and other.here, 60)
    seen["things"] = sorted(co.things)
    yield from tell(game, "crypt")
    chest = next(e for e in game.entities if e.kind == "chest")
    if me:
        chest.props["key"], gold = "", p.gold
        beside(game, chest)
        with co.acting(chest):
            chest.use(p)
    yield from until(lambda: chest.opened, 10)
    yield from tell(game, "chest")
    seen["purse"], seen["items"] = p.gold, len(p.items)
    lost = p.health = 0.0
    p.alive = False
    co.fell("The test got you.")
    yield from until(lambda: game.state == "dead", 15)
    seen["lost"] = [game.state, lost]
    yield from until(lambda: False, 0.5)
    if me == 0:
        co.order("begin", game.index)
    yield from until(lambda: game.state == "play" and p.alive, 60)
    seen["again"] = [game.state, p.alive, p.health]


def play_claim(game, seen, me):
    """A block world: what's dug, built and put in the machines by one is so for both."""
    from procibattle import factory as F
    p, co, w = game.player, game.company, game.works
    other = next(iter(co.friends.values()))
    yield from until(lambda: other.here, 30)
    x, z = (int(v) for v in p.pos[[0, 2]])
    grid = game.level.voxels
    for k in range(3):
        bx, bz = x + (4 + k if me else -4 - k), z + 3
        game.digging.dig(bx, grid.top(bx, bz) - 1, bz)
        yield
    yield from tell(game, "dug")
    game.project.data["factory"]["free"] = True
    p.yaw, w.choice = 0.0 if me else 180.0, "furnace" if me else "belt"
    seen["built"] = w.build() is not None
    yield from tell(game, "built")
    piece = next((q for q in w.factory.pieces if q.kind == "furnace"), None)
    if me == 0 and piece is not None:
        p.pack.add("coal", 3)
        from andopy_gui.maker import factory
        seen["put"] = factory.put_in(game, piece)
    yield from tell(game, "put")
    seen["coal"] = piece is not None and dict(piece.inbox)
    seen["pieces"] = sorted([q.kind, q.x, q.z, q.dir] for q in w.factory.pieces)
    seen["blocks"], seen["kinds"] = int(grid.ids.astype("int64").sum()), len(F.PIECES)
    yield from until(lambda: False, 2.0)
    foes = [e for e in game.entities if e.kind == "enemy"]
    seen["foes"] = [[e.key, e.alive] for e in foes]


def noted(war):
    """What each hundredth step of a battle comes to, as it's taken: a frame that catches up takes several."""
    marks, one = {}, war.one

    def step():
        one()
        if war.w.t % 100 == 0:
            marks[war.w.t] = war.w.mark()
    war.one = step
    return marks


def play_strategy(game, seen, me):
    """Both send their workers for a walk; the guest's battle is put wrong, and must be put right by the host's."""
    war, w = game.war, game.world
    marks = noted(war)
    seen["me"], seen["names"] = game.me, [s.name for s in w.sides]
    mine = w.of(game.me, "rigger")
    x, y = w.field.starts[game.me]
    war.send({"do": "order", "ids": [t.id for t in mine[:3]], "order": ["move", x + 6, y + 6]})
    yield from until(lambda: any(t.orders and t.orders[0][0] == "move" for t in mine[:3]), 10)
    seen["walks"] = [t.orders[0][0] for t in mine[:3] if t.orders]
    spoilt = False
    end = time.monotonic() + SLOWEST
    while war.w.t < 460 and time.monotonic() < end:
        w = war.w
        if me and w.t >= 120 and not spoilt:
            spoilt = True
            w.sides[0].ore += 500
        time.sleep(0.003)
        yield
    seen["marks"] = sorted(marks.items())
    yield from until(lambda: False, 1.0)


def both(game, word, seconds=60):
    """Waits until the other end has got this far too."""
    party = game.party
    party.order(["at", word])
    yield from until(lambda: any(w == 1 - party.me and c == ["at", word] for w, c in party.log), seconds)


def play_cosmos(game, seen, me):
    """On a deck together, then out in their ships; the guest does what the story asks, and gives the host money."""
    from procibattle import convoy
    helm, u, other = game.helm, game.u, convoy.FRIEND + 1 - me
    seen["galaxy"] = json.dumps({k: v for k, v in u.to_dict().items() if k in ("systems", "boards", "capital")})[:4000]
    helm._out()
    seen["deck"] = yield from until(lambda: game.company.shown, 30)
    if me:                                                      # (over to where the host stands, face to face)
        yield from until(lambda: False, 1.0)
        x, _, z, _ = game.company.shown[0]
        helm.deck.at = x, z + 3.5
        helm.deck.yaw = math.pi
    else:
        helm.deck.yaw = 0.0
        yield from until(lambda: math.dist(game.company.shown[1][:3:2], helm.deck.at) < 5, 20)
    store = helm.pic.store                                      # (whoever's there has to be made first)
    yield from until(lambda: all(k in store.models for k in game.company.wanted()), 60)
    yield from until(lambda: False, 1.0)
    seen["drawn"] = len(game.company.wanted()) == 2 and all(k in store.models for k in game.company.wanted())
    seen["where"] = [round(v, 1) for v in helm.deck.at], [round(v, 1) for v in game.company.shown[1 - me][:3:2]]
    if me:                                                      # the guest's in a headset, with a hand up
        game.company._hands = lambda dt: game.company.tell("hands", WAVES, key="hands")
    else:
        seen["waves"] = yield from until(lambda: 1 in game.company.seen and game.company.seen[1].here, 20)
        yield from until(lambda: False, 1.0)
    yield shot(f"friends_cosmos_deck{me}.png")
    yield from both(game, "deck")
    helm.open("Friends")
    was = u.time
    yield from until(lambda: False, 1.0)
    seen["menu goes on"] = u.time - was > 0.3
    yield shot(f"friends_cosmos_page{me}.png")
    helm.shut()
    yield from both(game, "page")
    helm._board()
    yield from until(lambda: game.company.friends[1 - me].pose is None, 20)
    helm._leave()
    sc = helm.sc
    seen["ship"] = yield from until(lambda: other in sc.movers, 60)
    if me:
        seen["gave"] = game.company.c.give(0, 500)
        game.company.c.send(["word", "Follow me"])
    else:
        seen["got"] = yield from until(lambda: any("500" in n[0] for n in helm.news), 40)
        seen["said"] = yield from until(lambda: ("Ada", "Follow me") in helm.lines, 40)
    yield from both(game, "given")
    seen["tag"] = [c.name for c in sc.contacts() if c.id == other and c.stand == "friend"] != []
    yield from until(lambda: False, 1.0)
    yield shot(f"friends_cosmos_space{me}.png")
    yield from both(game, "space")
    tale = helm.tale
    seen["stages"] = []
    for k in range(2, 5):                                       # (casting off was the first)
        yield from until(lambda: tale.state(u)["at"] == k - 1 and tale.job(u) is not None, 40)
        if me == k % 2:                                         # (by turns)
            yield from until(lambda: False, 1.5)
            g = tale.job(u)["goal"]
            u.note(g["type"], g["key"], g["n"])
        yield from until(lambda: tale.state(u)["at"] == k and tale.job(u) is not None, 40)
        seen["stages"].append([tale.state(u)["at"], tale.job(u)["title"], tale.job(u)["goal"]["key"]])
    seen["progress"] = list(game.company.progress())
    seen["time"] = u.time
    seen["party"] = game.party.time()
    yield from until(lambda: False, 1.5)


def play_cosmos_foot(game, seen, me):
    """On foot in the same town; then it's kept, and gone on with; then a race that the guest wins."""
    from procibattle import convoy
    from procibattle.deepspace import unit
    helm, other = game.helm, convoy.FRIEND + 1 - me
    L = helm.land
    seen["foot"] = [helm.mode, L.key]
    here = lambda: other in L.mobs                          # (who hasn't been heard for 6 s isn't, for a moment: so it
    seen["there"] = yield from until(here, 40)              # is where two programs draw a frame in some seconds)
    yield from until(lambda: False, 1.0)
    if me:
        yield from until(here, 20)
        there = unit(L.mobs[other].p)
        L.go_to(L.put_flat(there, 0.0, 4.0))
    yield from until(lambda: other in L.mobs and math.dist(L.mobs[other].p, L.p) < 6, 30)
    yield from until(lambda: False, 1.5)
    yield from until(here, 20)
    to = [q - p for p, q in zip(L.p, L.mobs[other].p)]
    L.ahead = unit(L._flat(to))
    yield from until(lambda: False, 1.0)
    yield from until(here, 20)
    seen["at"] = [round(float(v), 1) for v in L.p], [round(float(v), 1) for v in L.mobs[other].p]
    yield shot(f"friends_cosmos_foot{me}.png")
    yield from both(game, "foot")
    game.u.you.money = 1234.0 + me
    if me:
        game.company.send_mine()
    else:
        yield from until(lambda: "1" in game.company.yous, 20)
        seen["kept"] = game.company.keep()
        game._kept, game.party.choice["again"] = None, True
        game._kept = False
        game.party.deal()
    old = game.company
    yield from until(lambda: game.company is not old and game.state == "play", 60)
    yield from ready(game)
    seen["again"] = round(game.u.you.money), helm.mode, game.company.session, game.u.you.more["played"] > 1.0
    seen["there again"] = yield from until(lambda: other in helm.land.mobs, 40)
    old = game.company
    if me == 0:
        yield from until(lambda: False, 1.0)
        game.party.choice.update(again=False, way="race", stage=2)
        game.party.deal()
    yield from until(lambda: game.company is not old and game.state == "play", 60)
    yield from ready(game)
    seen["race"] = game.company.race, game.spec["goal"]
    if me:
        game.u.you.tally["jobs"] = 4
    yield from until(lambda: game.over, 40)
    seen["over"] = game.ended, game.company.lost_to()
    yield shot(f"friends_cosmos_over{me}.png")
    was = game.u.time
    yield from until(lambda: game.u.time > was + 0.3, 10)
    seen["goes on"] = game.u.time > was + 0.3


def play_loose(game, seen, me):
    """Lantern crypt: what lies about in it is moved by each of them, and something shoots at each of them."""
    from andopy_gui import physics
    from andopy_gui.maker import things
    co, p = game.company, game.player
    other = next(iter(co.friends.values()))
    for e in game.entities:
        if e.kind in ("enemy", "unit"):
            e.alive = e.visible = False
    p.health = p.max_health = 1000.0
    yield from until(lambda: other.here, 20)
    seen["closed"] = game.things.world is None
    yield from tell(game, "there")
    if me:                                                  # the guest's hands: as if in a headset
        things.Things.wanted = property(lambda self: True)
        yield from until(lambda: game.things.world is not None)

    def body(name):
        return next(q.body for q in game.things.loose if q.key == name)

    def moved(name, by):
        """One moves it, and both say where it has come to lie."""
        b = body(name)
        was = b.p.copy()
        if me == by:
            grip, m = physics.Grip(game.things.world), b.matrix
            grip.at(m, 1 / 60)
            grip.take(b)
            for _ in range(40):
                m[1, 3] = min(was[1] + 0.9, m[1, 3] + 0.04)
                grip.at(m, 1 / 60)
                yield from until(lambda: False, 0.02)
        else:
            seen[f"{name} lifted"] = yield from until(lambda: body(name).p[1] > was[1] + 0.6, 20)
        yield from tell(game, name + "up")
        if me == by:
            grip.drop()
        yield from until(lambda: b.asleep and not co.lying._said and not co.lying._mine, 30)
        yield from tell(game, name + "down")
        yield from until(lambda: False, 0.5)
        seen[name] = [round(float(v), 1) + 0.0 for v in b.p]
        seen[name + " turned"] = math.dist(b.p, was) > 0.02
    if me:                                                  # (the first thing opens the host's world)
        names = sorted(q.key for q in game.things.loose if 0.5 < q.body.mass < 20.0)[:2]
        co.order("flags", {"names": names}, [])
        game.flags["names"] = names
        b = body(names[0])
        b.go((0.0, 2.0, 0.0))
        co.lying._mine.add((0, 0, names[0]))
    yield from until(lambda: game.flags.get("names") and game.things.world is not None, 30)
    seen["on a screen"] = game.things.world is not None and game.things.world.hands is None
    yield from tell(game, "open")
    for by, name in enumerate(game.flags["names"]):
        yield from moved(name, 1 - by)
    # somebody shoots at the guest, who stands there; and then doesn't; and at the host
    if not me:
        at = next(q for q in ([game.level.walk(other.pos.copy(), (x * 5.0, 0, z * 5.0)) for x, z in (
            (1, 0), (-1, 0), (0, 1), (0, -1))]) if other.distance(q) > 4 and game.level.clear_line(other.pos, q))
        game.spawn("enemy", at, name="Shooter", health=500, damage=10, range=9.0, rate=99.0, speed=0.0, aggro=0.1)
    yield from until(lambda: any(e.name == "Shooter" for e in game.entities), 15)
    foe = next(e for e in game.entities if e.name == "Shooter")
    foe.cool, seen["darts"] = 1e9, []
    yield from tell(game, "foe")
    for k in range(3):
        aim, before = 1 if k < 2 else 0, p.health
        if not me:
            foe.strike(other if aim else p)
        got = yield from until(lambda: game.darts, 10)
        mine = got and game.darts[0]["at"] is None
        if k == 1 and me:                                   # aside
            v = game.darts[0]["vel"] / np.linalg.norm(game.darts[0]["vel"])
            p.pos = max((game.level.walk(p.pos, (1.2 * math.cos(a), 0, 1.2 * math.sin(a))) for a in range(7)),
                        key=lambda q: abs(float((q - p.pos)[0] * v[2] - (q - p.pos)[2] * v[0])))
        yield from until(lambda: not game.darts, 10)
        seen["darts"].append([got, mine, round(before - p.health)])
        yield from tell(game, f"shot{k}")
    from andopy_gui.homes import moving                     # nonsense
    row = co.lying._row((0, 0, game.flags["names"][0]), 0)
    for bad in (None, [5], [row[:4]], [[*row[:-1], 9]], [row] * (moving.ROWS + 1), [[0, 0, 7, *row[3:]]]):
        co.party.say(["lies", co.visit, bad])
    for bad in ([foe.key, 99, [0, 0, 0], [0, 0, 0], 1, 1], [foe.key, 0, ["a"], 0, 1, 1], ["none", 0], [[], {}]):
        co.party.say(["dart", co.visit, *bad])
    yield from tell(game, "nonsense")
    seen["after"] = [len(game.darts)] + [round(float(v), 1) + 0.0 for v in body(game.flags["names"][0]).p]


PLAYS = {"loose": play_loose, "trouble": play_trouble, "cosmos": play_cosmos, "foot": play_cosmos_foot,
         "quest": play_quest, "claim": play_claim, "table": play_table,
         "tactics": play_tactics, "racing": play_racing, "platformer": play_platformer,
         "tower": play_tower, "strategy": play_strategy}


def play_bringing(game, seen, me):
    """Village Quest, with what each had in a game of their own."""
    p = game.player
    seen["mine"] = p.gold, round(p.health), dict(game.flags)
    seen["fresh"] = game.saved.slot is None and len([e for e in game.entities if e.name == "Wolf" and e.alive])
    p.gold += 1000
    yield from both(game, "seen")


def own_quest(game, me):
    game.start_level(0)
    yield from until(lambda: game.state == "play", 90)
    game.player.gold, game.player.health = 111 * (me + 1), 20.0
    game.flags["well"] = me
    for e in game.entities:
        if e.name == "Wolf":
            e.alive = False
    game.saved.save()
    game.again()


def play_fleets(game, seen, me):
    """A galaxy that begins as the host's own, with the ships and money of both."""
    you = game.u.you
    seen["mine"] = you.money, [game.u.craft(you.ship).kind, *sorted(c.kind for c in you.ships)]
    seen["time"], seen["place"] = game.u.time > 5000, you.place
    you.money += 1000.0
    yield from both(game, "seen")


def own_voyage(game, me):
    from procibattle import universe as U
    game.go(0, None)
    yield from until(lambda: game.state == "play" and game.u is not None, 90)
    u, i = game.u, game.u.next
    u.next += 1
    u.you.ships.append(U.Craft(i, ("freighter", "gunship")[me], "league", "Mine", 0, u.you.place))
    u.you.money = 1111.0 * (me + 1)
    u.time += (6000, 0)[me]
    game.save()
    game.stopped()
    game.state = "title"


PLAYS.update(bringing=play_bringing, fleets=play_fleets)
OWN = {"bringing": own_quest, "fleets": own_voyage}     # what each does by themselves, before they meet


def kept(game):
    """What's in the game's own save, still."""
    slot = game.saved.slot if hasattr(game, "saved") else game.slot
    d = slot.read()
    return d["player"]["gold"] if "player" in d else d["state"]["u"]["you"]["money"]


def guest(k, name, how, address):
    """The other end, in a program of its own: joins, plays, and prints what it has seen."""
    net, seen = online(k), {}

    def play(view, g):
        game = g["game"]
        yield from OWN.get(how, lambda *_: ())(game, 1)
        game.party.lobby.open(net.join(game.party.lobby.game, "Ada", address))
        game.state, game.watch = "lobby", True              # (the planner plays platformers)
        yield from ready(game)
        try:
            yield from PLAYS[how](game, seen, game.party.me)
        except Exception:
            seen["error"] = traceback.format_exc()
        yield from until(lambda: not game.together, SLOWEST)    # (the host takes us back to the lobby)
        if how in OWN:
            seen["kept"] = kept(game)
        seen["lobby"] = game.state
        seen["script errors"] = list(game.scripts.errors)

    r = harness.run(source(name), frames=10 ** 6, size=(480, 270), drive=play)
    print(json.dumps(dict(seen, run=r.error), default=str))


def pair(k, name, how, choice, picture=None):
    """A stage between two programs: (what the host saw, what the guest saw)."""
    net, seen, other = online(k), {}, []

    def play(view, g):
        game = g["game"]
        yield from OWN.get(how, lambda *_: ())(game, 0)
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
        if hasattr(game, "_brought") and how in OWN:                                      # (what the guest brings is on its way)
            yield from until(lambda: game._brought, 30)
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
        if how in OWN:
            seen["kept"] = kept(game)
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
        check(f"friends {name} {choice}: the {who} played it to the end in time", d.get("in time", True),
              d.get("round"))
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
    same("tactics", a, b, "round", "over", "end")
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


def test_friends_strategy():
    a, b = pair(17, "wintergate", "strategy", {"stage": 5}, shot("friends_strategy.png"))
    check("friends strategy: each has a base", (a.get("me"), b.get("me")) == (0, 1) and a["names"] == b["names"]
          and a["names"][:2] == ["Wren", "Ada"], (a, b))
    check("friends strategy: their orders are followed", "move" in a.get("walks", ()) and "move" in b.get("walks", ()),
          (a, b))
    ours, theirs = dict(map(tuple, a.get("marks", ()))), dict(map(tuple, b.get("marks", ())))
    both = [t for t in ours if ours[t] == theirs.get(t)]
    check("friends strategy: the same battle, and put right when it isn't", 100 in both and 400 in both, (a, b))


def test_friends_cosmos():
    a, b = pair(19, "tallow", "cosmos", {"stage": 0, "way": "together", "duel": False}, shot("friends_cosmos.png"))
    same("cosmos", a, b, "galaxy", "stages", "progress")
    check("friends cosmos: they meet on the deck, where each says they are", a.get("deck") and b.get("deck") and all(
        abs(p - q) < 0.4 for x, y in ((a, b), (b, a)) for p, q in zip(x["where"][0], y["where"][1])), (a, b))
    check("friends cosmos: the guest's own hands are seen", a.get("waves"), a)
    check("friends cosmos: the models of whoever's there are made", a.get("drawn") and b.get("drawn"), (a, b))
    check("friends cosmos: and out in their ships, by name on the radar", a.get("ship") and b.get("ship")
          and a.get("tag") and b.get("tag"), (a, b))
    check("friends cosmos: time doesn't stop for a menu", a.get("menu goes on") and b.get("menu goes on"), (a, b))
    check("friends cosmos: money and words arrive", b.get("gave") and a.get("got") and a.get("said"), (a, b))
    check("friends cosmos: the story's one for both, whoever does the step", [s[0] for s in a.get("stages", ())]
          == [2, 3, 4] and a.get("progress", (0, 0))[0] == 4, (a, b))
    check("friends cosmos: one clock", all("party" in d for d in (a, b)) and abs(
        a["time"] - a["party"] - b["time"] + b["party"]) < 1.0, (a, b))
    for name in ("deck", "page", "space"):
        check(f"friends cosmos: friends_cosmos_{name}0.png is drawn", busy(shot(f"friends_cosmos_{name}0.png")) > 6)


def test_friends_cosmos_foot():
    a, b = pair(20, "tallow", "foot", {"stage": 1, "way": "together", "duel": False})
    check("friends cosmos: they meet in town, on their feet", a.get("there") and b.get("there") and a["foot"]
          == b["foot"] and a["foot"][0] == "foot" and all(abs(p - q) < 1.0 for x, y in ((a, b), (b, a)) for p, q in zip(
              x["at"][0], y["at"][1])), (a, b))
    check("friends cosmos: it's kept, and each has their own again", a.get("kept") and a.get("again") == (
        1234, "foot", 1, True) and b.get("again") == [1235, "foot", 1, True] and a.get("there again")
        and b.get("there again"), (a, b))
    check("friends cosmos: a race is the guest's, who was there first", a.get("over") == ("lost", "Ada")
          and b.get("over") == ["won", ""] and a.get("goes on") and b.get("goes on"), (a, b))


def test_friends_cosmos_kept():
    """A galaxy that was kept, dealt out again to people who sit elsewhere now, and one who's new."""
    from andopy_gui.maker import cosmos, cosmos_company, presets
    from andopy_gui.maker import project as proj
    st = proj.cosmos_settings(presets.make("tallow").data)
    spec = st["voyages"][0]
    d = cosmos.make(spec, st["peoples"]).to_dict()
    works = [w for p in d["places"] for w in p["works"]]
    works[0][2], works[1][2] = "you", "#1"
    mine, theirs = dict(d["you"], money=77.0), dict(d["you"], money=88.0)
    kept = {"u": cosmos_company.numbered(json.loads(json.dumps(d)), {}), "roll": ["Wren", "Ada"], "session": 2,
            "yous": {"Wren": cosmos_company.pack(mine), "Ada": cosmos_company.pack(theirs)}, "way": "together"}
    deal = dict(cosmos_company.dealt(kept, ["Ada", "Wren", "Pip"]), way="together", duel=False)
    cosmos_company.checked(deal, spec, st["peoples"])
    got = []
    for seat in range(3):
        u, new = cosmos_company.universe(deal, seat, spec, st["peoples"])
        got.append([u.you.money, new, [w[2] for p in u.to_dict()["places"] for w in p["works"]][:2]])
    check("friends kept: each has their own part and works again, wherever they sit", got == [
        [88.0, False, ["#1", "you"]], [77.0, False, ["you", "#0"]], [2500.0, True, ["#1", "#0"]]]
        and deal["session"] == 3, got)
    taken = []
    for bad in ({"u": "x"}, {"u": cosmos_company.pack({"seed": spec["seed"]})}, {"yous": {"9": "x"}}, {"roll": [1]},
                {"yous": {"0": cosmos_company.pack([1])}}, {"session": -1}, {"way": "z"}, {"duel": 1}):
        try:
            cosmos_company.checked(dict(deal, **bad), spec, st["peoples"])
            taken.append(bad)
        except (KeyError, TypeError, ValueError, IndexError, AttributeError, OverflowError):
            pass
    check("friends kept: nonsense is refused", not taken, taken)


def test_friends_quest():
    a, b = pair(9, "village", "quest", {"level": 0}, shot("friends_quest.png"))
    same("quest", a, b, "quest", "up", "bounty", "drops", "pay", "blade", "cleared", "things",
         "lost", "again")
    check("friends quest: the guest is told of it", b.get("told") and a.get("quest") is True, (a, b))
    check("friends quest: the wolves catch the guest, who gets up again", a.get("down") == [True, False]
          and b.get("down") == [False, True] and a.get("up") == [True, True, True], (a, b))
    off = [abs(p - q) for x, y in zip(a.get("wolves", []), b.get("wolves", [])) for p, q in zip(x, y)]
    check("friends quest: the wolves are in the same places", off and max(off) <= 4, off)
    check("friends quest: both are paid for all of it", a.get("bounty") == 16 and a.get("pay") == 50 and a["blade"],
          (a, b))
    check("friends quest: a chest is opened for both", a.get("purse") == b.get("purse") and a.get("items") == b.get(
        "items"), (a, b))
    check("friends quest: with nobody up it's lost, and begun again", a.get("lost", [0])[0] == "dead"
          and a.get("again", [0, 0])[1] is True, (a, b))
    check("friends quest: the guest's own hand is seen", a.get("waves") == [True, "point", [0.25, 1.9, 0.3]], a)
    check("friends quest: it's drawn", busy(shot("friends_quest.png")) > 10)


def test_friends_loose():
    a, b = pair(25, "crypt", "loose", {"level": 0})
    names = [k for k in a if k + " turned" in a]
    check("friends loose: two things were moved", len(names) == 2 and all(a[n + " turned"] or b[n + " turned"]
                                                                          for n in names), (a, b))
    same("loose", a, b, *names, "after")
    check("friends loose: each sees the other lift one", [d.get(n + " lifted") for d, n in zip((a, b), names)] ==
          [True, True], (a, b))
    check("friends loose: they're loose on a screen once one has moved", a.get("closed") and a.get("on a screen"), a)
    check("friends loose: a shot at the guest, one that's stepped aside of, and one at the host; all seen by both",
          a.get("darts") == [[True, False, 0], [True, False, 0], [True, True, 10]]
          and b.get("darts") == [[True, True, 10], [True, True, 0], [True, False, 0]], (a.get("darts"), b.get("darts")))


def test_friends_bringing():
    a, b = pair(23, "village", "bringing", {"level": 0, "bring": True})
    check("friends bringing: each has what they had, and what has happened is the host's", a.get("mine") == (
        111, 100, {"well": 0}) and b.get("mine") == [222, 100, {"well": 0}], (a, b))
    check("friends bringing: in a level that's new", a.get("fresh") and a["fresh"] == b.get("fresh"), (a, b))
    check("friends bringing: their own games are as they were", (a.get("kept"), b.get("kept")) == (111, 222), (a, b))


def test_friends_fleets():
    a, b = pair(24, "tallow", "fleets", {"stage": 0, "way": "together", "duel": False, "own": True, "bring": True})
    check("friends fleets: each has their own ships and money", a.get("mine", [0])[0] == 1111.0
          and b.get("mine", [0])[0] == 2222.0 and "freighter" in a["mine"][1][1:] and "gunship" in b["mine"][1][1:],
          (a, b))
    check("friends fleets: in the host's galaxy, as it was", a.get("time") and b.get("time")
          and a["place"] == b["place"], (a, b))
    check("friends fleets: their own games are as they were", (a.get("kept"), b.get("kept")) == (1111.0, 2222.0),
          (a, b))


def test_friends_claim():
    a, b = pair(10, "claim", "claim", {"level": 0})
    same("claim", a, b, "built", "pieces", "coal", "blocks", "foes")
    check("friends claim: a belt and a furnace, with the coal in it", len(a.get("pieces", [])) == 2
          and a.get("coal") == {"coal": 3}, (a, b))


def trouble(k, name, choice):
    a, b = pair(k, name, "trouble", choice)
    check(f"friends trouble {name}: nonsense changes nothing", a.get("well") == b.get("well") == [True, True, 2],
          (a, b))
    check(f"friends trouble {name}: the guest comes back after a dropped connection", b.get("back") == [True, 2], b)
    check(f"friends trouble {name}: the host plays on alone", a.get("alone") == [True, [0]] and a.get("on"), a)


def test_friends_trouble_table():
    trouble(11, "lanternhook", {"stage": 0})


def test_friends_trouble_tactics():
    trouble(12, "kettleford", {"stage": 0, "level": "normal"})


def test_friends_trouble_racing():
    trouble(13, "larkspur", {"stage": 0})


def test_friends_trouble_platformer():
    trouble(14, "thistledown", {"stage": 0, "way": "together"})


def test_friends_trouble_tower():
    trouble(15, "starling", {"stage": 0})


def test_friends_trouble_strategy():
    trouble(18, "wintergate", {"stage": 5})


def test_friends_trouble_cosmos():
    trouble(21, "tallow", {"stage": 2, "way": "together", "duel": False})


def test_friends_trouble_crypt():
    trouble(16, "crypt", {"level": 0})


def test_friends_setting():
    """The editor's switch, and which games can be played with friends."""
    from andopy_gui import imgui
    from andopy_gui.maker import company, presets, together
    seen, real = {}, imgui.checkbox

    def checkbox(label, on, *a):
        out = real(label, on, *a)
        if label.startswith("Friends"):
            seen["asked"] = seen.get("asked", 0) + 1
            return True, False
        return out

    def start(view, g):
        g["app"].open("crypt", "crypt")

    def look(view, g):
        g["app"].editor.tab = "Game"
        seen["before"] = together.wanted(g["app"].editor.project)
        imgui.checkbox = checkbox

    def looked(view, g):
        imgui.checkbox = real
        seen["after"] = together.wanted(g["app"].editor.project)

    try:
        harness.run(program("edit_friends.py", EDIT % {"games": os.path.join(WORK, "games_friends")}), frames=30,
                    size=(1000, 620), script={5: [start], 20: [look], 24: [looked]})
    finally:
        imgui.checkbox = real
    check("friends setting: the editor switches it off", seen.get("asked") and seen.get("before") is True
          and seen.get("after") is False, seen)
    can = {name: together.wanted(presets.make(name)) for name in ("crypt", "village", "claim", "skirmish", "bramble",
                                                                  "starling", "lanternhook", "stonewake", "tamarisk",
                                                                  "tallow")}
    check("friends setting: the modes that can be played together", can == dict(
        dict.fromkeys(can, True), skirmish=False, bramble=False, stonewake=False, tamarisk=False), can)
    for name in ("crypt", "claim"):
        p = presets.make(name)
        was = together.mark(p)
        p.data["editor"]["max_jump"] = 3.0
        same_ = together.mark(p) == was
        p.data["player"]["health"] = 1e6
        check(f"friends setting: only the same {name} finds the same {name}", same_ and together.mark(p) != was)
    from procibattle import gear
    w = gear.roll("sniper", "fantasy", 3, "legendary", seed=11)
    again = company.Company.weapon(json.loads(json.dumps(company.Company.recipe(w))))
    check("friends setting: a weapon arrives as it was", all(again[k] == w[k] for k in ("stats", "name", "model")))


TESTS = [test_friends_setting, test_friends_board, test_friends_track, test_friends_duel, test_friends_tactics,
         test_friends_racing, test_friends_platformer, test_friends_platformer_race, test_friends_tower,
         test_friends_strategy, test_friends_trouble_strategy, test_friends_cosmos, test_friends_cosmos_foot,
         test_friends_cosmos_kept, test_friends_trouble_cosmos,
         test_friends_quest, test_friends_claim, test_friends_trouble_table, test_friends_trouble_tactics,
         test_friends_trouble_racing, test_friends_trouble_platformer, test_friends_trouble_tower,
         test_friends_trouble_crypt, test_friends_bringing, test_friends_fleets, test_friends_loose]


def main():
    if sys.argv[1:2] == ["guest"]:
        guest(*sys.argv[2:])
        return
    if len(sys.argv) < 2:                       # (the libraries are built by now, by harness)
        def alone(t):
            r = subprocess.run([sys.executable, os.path.abspath(__file__), t.__name__], stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True)
            print(r.stdout, flush=True)
            return r.returncode and t.__name__
        with ThreadPoolExecutor(max(1, (os.cpu_count() or 2) * 3 // 4)) as pool:
            bad = [name for name in pool.map(alone, TESTS) if name]
        print("FAILED: " + ", ".join(bad) if bad else "all friends tests passed")
        sys.exit(1 if bad else 0)
    unknown = set(sys.argv[1:]) - {t.__name__ for t in TESTS}
    if unknown:
        sys.exit("no such test: " + ", ".join(sorted(unknown)))
    for t in [t for t in TESTS if t.__name__ in sys.argv[1:]]:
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
