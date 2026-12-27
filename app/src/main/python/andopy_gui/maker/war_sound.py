"""What a battle of procibattle.warfront sounds like: weapons and wrecks where they happen, the troops' answers, each
people's own voice that says how things stand, and music that follows the fighting.

    s = war_sound.Sounds(world, me)
    s.heard(e, view)                    # each of the world's events; view: (x, y, cells across) on the picture
    s.answer(kind, "move")              # somebody chosen, or given an order
    s.tell("poor")                      # the voice: see LINES
    s.story(who, text)                  # a mission's own words, one after another
    s.step(dt, danger); s.draw(f, pos, width)
"""
import collections
import random

from andopy_gui import procgen, talk
from andopy_gui.maker.war_art import SIN
from procibattle import voices
from procibattle.warfront import KINDS

SHOTS = {
    "bullet": "mg_burst", "beam": "ray", "blade": "energy_blade", "arc": "arc_weld", "bolt": "plasma_bolt",
    "rocket": "missile_launch", "shell": "cannon", "spit": "acid_spit", "spine": "burrow", "orb": "acid_spit"
}
LOUD = {
    "mg_burst": 0.35, "ray": 0.4, "energy_blade": 0.45, "arc_weld": 0.18, "plasma_bolt": 0.4, "missile_launch": 0.35,
    "cannon": 0.5, "acid_spit": 0.4, "flesh_hit": 0.4, "explosion": 0.8, "small_explosion": 0.6, "splatter": 0.5,
    "shield_hit": 0.3
}
TRICKS = {
    "surge": "buzz", "broadside": "missile_launch", "mire": "splatter", "mend": "heal", "step": "warp_in",
    "aegis": "shield_up", "unmake": "ray"
}
CRIES = {
    "nipper": "squeak", "tender": "squeak", "spitter": "hiss", "brute": "grunt", "lurch": "growl", "wisp": "screech",
    "gnat": "buzz", "bloat": "bellow", "leviathan": "roar"
}  # the Skarn's answers

LINES = {  # each people's own voice
    "compact": {
        "start": ["Boots down. Get those riggers digging.", "We have the ground. Let's keep it."],
        "poor": ["Not enough ore.", "We can't pay for that."], "gas": ["Not enough gas.", "The tanks are dry."],
        "supply": ["Not enough supply. Build a depot.", "Nowhere to put them. We need depots."
                   ], "built": ["Construction finished.",
                                "That's up and running."], "learnt": ["Research finished.", "The lab's done."],
        "base": ["The base is under attack!",
                 "They're hitting the base!"], "hurt": ["Our people are under fire.", "Contact! We're being hit."],
        "dry": ["That seam's worked out.",
                "The ore's gone there."], "win": ["The field is ours.", "That's all of them. Well done."],
        "lose": ["We've lost it. Fall back.",
                 "It's over."], "out": ["One of them is finished.", "That base is gone for good."]
    }, "skarn": {
        "start": ["We wake. We hunger.", "New ground. Soft ground."],
        "poor": ["More ore. The brood is hungry.", "We must feed first."], "gas": ["More gas. The glands are dry."],
        "supply": ["The brood is too many. Grow pods.", "No room to hatch. Grow pods."],
        "built": ["It is grown.", "It lives."], "learnt": ["We have changed.", "We are better now."],
        "base": ["They cut the heart's flesh!",
                 "The nest! They burn the nest!"], "hurt": ["The brood bleeds.",
                                                            "They bite us."], "dry": ["Nothing left to chew there."],
        "win": ["All of it is ours. All of it.",
                "We are fed."], "lose": ["We sleep. We will wake.",
                                         "The heart is still."], "out": ["One of them is silent."]
    }, "lattice": {
        "start": ["Core awake. The sum begins.",
                  "All motes counted. Proceed."], "poor": ["Ore: insufficient.", "The sum needs more ore."],
        "gas": ["Gas: insufficient."], "supply": ["Links exceeded. Raise a beacon.", "No beacon has room."],
        "built": ["Structure resolved.", "It is linked."], "learnt": ["A new term is known.", "Study complete."],
        "base": ["The core's links are failing.",
                 "Structures under attack."], "hurt": ["Terms are being removed.", "Shields are falling."],
        "dry": ["That seam is zero."], "win": ["The remainder is us.",
                                               "Solved."], "lose": ["Undefined.",
                                                                    "The sum is lost."], "out": ["One term cancelled."]
    }
}
PRIORITY = {
    "start": 2, "poor": 2, "gas": 2, "supply": 2, "built": 1, "learnt": 2, "base": 4, "hurt": 3, "dry": 1, "win": 5,
    "lose": 5, "out": 3, "story": 6
}
SAYS = {  # the troops' answers; a kind's own go with its people's
    "compact": {
        "select": ["Yes?", "Here.", "Ready.", "Go ahead."], "move": ["Moving.", "On our way.", "Right.", "Got it."],
        "attack": ["Weapons free.", "Engaging.", "On them.", "Here we go."]
    }, "rigger": {
        "select": ["What needs fixing?", "Tools are out."], "move": ["Mind the mud.", "Off I go."],
        "attack": ["With a torch? Fine."]
    }, "trooper": {"select": ["Trooper here.", "Standing by."], "move": ["Double time."], "attack": ["Put them down."]},
    "breacher": {"select": ["Who wants a door opened?"], "move": ["Coming through."], "attack": ["Up close, then."]},
    "lancer": {"select": ["Tube's loaded."], "move": ["Heavy, but moving."], "attack": ["Rocket away."]
               }, "medic": {"select": ["Who's hurt?"], "move": ["Stay with me."], "attack": ["I'll be behind you."]},
    "bastion": {"select": ["Big gun, small seat."], "move": ["Rolling."], "attack": ["Loading."]
                }, "kestrel": {"select": ["Engines warm."], "move": ["New heading."], "attack": ["Going in low."]},
    "paragon": {"select": ["The bridge is listening."], "move": ["Helm, take us there."],
                "attack": ["All batteries."]}, "lattice": {
                    "select": ["Listening.", "Linked.",
                               "State it."], "move": ["Accepted.", "Path found.", "It follows."],
                    "attack": ["Remove it.", "Subtracting.", "So be it."]
                }, "mote": {"select": ["Small, and willing."], "move": ["Going."], "attack": ["It will be brief."]},
    "shade": {"select": ["You see nothing."], "move": ["Unseen."], "attack": ["They won't know."]
              }, "monolith": {"select": ["We consider."], "move": ["We go."], "attack": ["We have decided."]}
}
VOICES = {
    "trooper": "man", "rigger": "woman", "breacher": "giant", "lancer": "woman", "medic": "woman", "skiff": "man",
    "strider": "woman", "bastion": "man", "warden": "woman", "kestrel": "woman", "paragon": "elder"
}
NAMES = {"compact": "Command", "skarn": "The brood", "lattice": "The core"}


class Sounds:

    def __init__(self, world, me=0, mode="speak", music=True):
        self.w, self.me = world, me
        self.people = world.sides[me].people
        self.radio = talk.Radio(mode=mode, gap=9.0, priority=PRIORITY)
        lang = voices.Language({"compact": 11, "skarn": 23, "lattice": 37}[self.people])
        kind = {"compact": "woman", "skarn": "giant", "lattice": "robot"}[self.people]
        self.voice = voices.Barks(voices.voice(kind, 3), lang, LINES[self.people], radio=self.people == "compact")
        self.lang, self.troops, self.cast = lang, {}, {}
        self.told = collections.deque()
        self.t, self.last = 0.0, {}
        self.rng = random.Random(9)
        self.music = None
        self.music_to(music)
        self.volume = 1.0

    # -- noises

    def play(self, name, volume=1.0, pitch=1.0, pan=0.0, rest=0.07):
        """A sound, unless it's only just been heard."""
        if self.volume <= 0 or self.t - self.last.get(name, -9) < rest:
            return
        self.last[name] = self.t
        procgen.play(name, volume=volume * self.volume, pitch=pitch * self.rng.uniform(0.94, 1.06), pan=pan,
                     seed=self.rng.randrange(3))

    def at(self, name, x, y, view, volume=None, pitch=1.0, rest=0.07):
        """A sound from a place: quieter the further it is from what's on the screen."""
        cx, cy, across = view
        dx, dy = (x - cx) / across * 2, (y * SIN - cy) / across * 2
        off = max(0.0, max(abs(dx), abs(dy) * 1.6) - 1)
        loud = (LOUD.get(name, 0.5) if volume is None else volume) * max(0.0, 1 - off * 1.4) * min(1.0, 34 / across)
        if loud > 0.03:
            self.play(name, loud, pitch, max(-0.8, min(0.8, dx * 0.7)), rest)

    def heard(self, e, view):
        w, what = self.w, e[0]
        t = w.things.get(e[1]) if len(e) > 1 and isinstance(e[1], int) else None
        if what == "shot":
            if t is not None and w.sees(self.me, t):
                name = SHOTS[e[3]]
                if t.spec["people"] == "skarn" and e[3] == "blade":
                    name = "flesh_hit"
                self.at(name, t.x, t.y, view, pitch=1.25 - 0.35 * min(1.2, t.spec["size"]))
        elif what == "burst":
            if w.lit(self.me, e[1], e[2]) and e[4] not in ("blade", "arc", "beam"):
                self.at("splatter" if e[4] in ("spit", "orb") else "small_explosion", e[1], e[2], view)
        elif what == "shield":
            if t is not None and w.sees(self.me, t):
                self.at("shield_hit", t.x, t.y, view, rest=0.25)
        elif what == "dead":
            _, id, kind, x, y, owner, by, _, _ = e
            spec = KINDS[kind]
            if w.lit(self.me, x, y) or owner == self.me:
                if not spec["unit"]:
                    self.at("splatter" if spec["people"] == "skarn" else "explosion", x, y, view, 0.9)
                elif spec["people"] == "skarn":
                    self.at("splatter", x, y, view)
                    self.at(CRIES[kind], x, y, view, 0.35, 0.8, rest=0.3)
                elif "machine" in spec["tags"]:
                    self.at("small_explosion", x, y, view)
                else:
                    self.at("death_cry", x, y, view, 0.35, rest=0.3)
        elif what == "trick" and t is not None and w.sees(self.me, t):
            if e[2] in TRICKS:
                self.at(TRICKS[e[2]], t.x, t.y, view, 0.5, rest=0.2)
        elif what == "mode" and t is not None and w.sees(self.me, t):
            self.at("burrow" if t.spec["people"] == "skarn" else "door_slam", t.x, t.y, view, 0.4, rest=0.2)
        elif what == "laid" and t is not None and t.owner == self.me:
            self.at({"compact": "build_complete", "skarn": "splatter", "lattice": "warp_in"}[self.people], t.x, t.y,
                    view, 0.4)
        elif what == "built" and t is not None and t.owner == self.me:
            self.play("build_complete", 0.5)
            self.tell("built")
        elif what == "made" and t is not None and t.owner == self.me:
            if t.spec["people"] == "skarn":
                self.at(CRIES[t.kind], t.x, t.y, view, 0.35, rest=0.4)
            else:
                self.at("ack_select", t.x, t.y, view, 0.3, rest=0.4)
        elif what == "learnt" and e[1] == self.me:
            self.play("level_up", 0.45)
            self.tell("learnt")
        elif what == "dry":
            if any(u.node == e[1] or u.orders and u.orders[0][:2] == ["gather", e[1]] for u in w.units(self.me)):
                self.tell("dry")
        elif what == "out" and e[1] != self.me and not w.over:
            self.tell("out")
        elif what == "over":
            mine = w.sides[self.me].team
            self.tell("win" if e[1] == mine else "lose")
        elif what == "say":
            self.story(e[1], e[2])
        elif what == "goal":
            self.play("quest_complete" if e[2] else "fail" if e[2] is False else "discovery", 0.5)

    # -- voices

    def tell(self, event, rest=None):
        """The people's own voice says how something stands."""
        self.radio.say(self.voice, event, NAMES[self.people], rest=rest)

    def answer(self, kind, event):
        """Somebody chosen or told something: words, or whatever the Skarn have."""
        spec = KINDS[kind]
        if not spec["unit"]:
            self.play("ui_hover", 0.3)
            return
        if spec["people"] == "skarn":
            self.play(CRIES[kind], 0.4, {"select": 1.0, "move": 1.1, "attack": 0.9}[event], rest=0.5)
            return
        b = self.troops.get(kind)
        if b is None:
            lines = {k: SAYS[spec["people"]][k] + SAYS.get(kind, {}).get(k, []) for k in ("select", "move", "attack")}
            sort = VOICES.get(kind, "robot" if spec["people"] == "lattice" else "man")
            b = self.troops[kind] = voices.Barks(voices.voice(sort, len(self.troops) + 1), self.lang, lines, radio=True)
        self.radio.say(b, event, spec["title"], answer=True)

    def story(self, who, text):
        """A mission's words: said in turn, over anything else."""
        self.told.append((who, text))

    # -- each frame

    def step(self, dt, danger=0.0):
        self.t += dt
        self.radio.update(dt)
        now = self.radio.now
        if self.told and (now is None or now["event"]
                          != "story") and not (self.radio._pending and self.radio._pending["event"] == "story"):
            who, text = self.told.popleft()
            if who not in self.cast:
                kind = "robot" if who in ("The core", "Lattice") else "giant" if "brood" in who.lower() else None
                self.cast[who] = voices.voice_for(who, kind) if kind else voices.voice_for(who)
            b = voices.Barks(self.cast[who], self.lang, {"story": [text]}, radio=True, moods={})
            if self.radio.mode == "off":
                self.radio.mode = "text"  # (a mission's words are shown, whatever else)
                self.radio.say(b, "story", who, answer=True)
                self.radio.mode = "off"
            else:
                self.radio.say(b, "story", who, answer=True)
        if self.music is not None:
            if danger > 0:
                self.music.threat(danger)
            self.music.update(dt)

    def music_to(self, on):
        """Music, or none."""
        if on and self.music is None:
            self.music = procgen.AdaptiveMusic("battle", 4, volume=0.28, intensity=0.05)
        elif not on and self.music is not None:
            self.music.stop()
            self.music = None

    def draw(self, f, pos, width):
        self.radio.draw(f, pos, width)

    def stop(self):
        self.radio.stop()
        self.told.clear()
        self.music_to(False)
