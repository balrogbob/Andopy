"""Who you are in the hub's mirror, and the room it's in: your head and hands move them, and what you choose there is
kept. Their hands are yours in every world that has none of its own to give you.

    me = Avatar()                             # as they were chosen: vr.settings()["avatar"]
    me.choose(people="aumbrel", role="officer"), me.other()   # made in a thread: there when it's done
    me.step(dt, feet, head, yaw, pitch, going, hands)                # each frame, in the house's axes
    me.rows()                                 # [(Thing, matrix, pose)]: for Place.draw's mirror
    me.window(at, size)                       # the choosing, in the ImGui frame
"""
import math
import random
import threading

import numpy as np

from andopy_gui import imgui, pieces, vr
from andopy_gui.maker import hifi_view
from andopy_gui.presence import SHAPES, STRAIGHT, crouch
from procibattle.hifi import people
from procibattle.hifi.geo import place

PEOPLES = (("human", "Human"), ("patched", "Masked wanderer"), ("aumbrel", "Aumbrel"), ("grown", "Grown, with a shell"),
           ("cut", "Cut crystal"), ("engine", "Engine folk"), ("robot", "Robot"))
PARTS = (("", "None"), ("cyborg", "New limbs"), ("wolf", "Showing through torn skin"))
CLOTHES = (("civilian", "Everyday"), ("crew", "Ship's crew"), ("engineer", "Engineer"), ("officer", "Officer"),
           ("pilot", "Pilot"), ("guard", "Guard"), ("trader", "Trader"), ("suit", "Space suit"),
           ("armour", "Power armour"))
FIRST = {"people": "human", "parts": "", "role": "civilian", "looks": 7}
METAL = ("metal", (0.42, 0.44, 0.47), (0.16, 0.17, 0.19))    # the hands of those who are built


class Avatar:
    """See the module's doc."""

    def __init__(self, mine=True):
        """mine: the player's own, whose choice is kept. (Somebody else's is told what it is: meet.py's.)"""
        self.mine = mine
        kept = vr.settings().get("avatar") if mine else None
        self.now = {k: (kept or {}).get(k, v) for k, v in FIRST.items()} if isinstance(kept, dict) else dict(FIRST)
        self.who, self.things, self.why = None, {}, ""   # things: {"body", ("l", "open")...: a Thing}
        self._new, self._making, self._made = None, None, None
        self.yaw, self.time, self.pace = 0.0, 0.0, 0.0
        self.matrix, self.pose, self.shapes = np.eye(4), None, ["open", "open"]
        self.worn, self._cut, self._cutting = {}, None, None     # {"outfit" or "avatar": a Thing}: pieces.py's
        self.shelf = None                                # (a pieces.Shelf: the hub's)
        self._still, self.fresh = 0.0, False             # fresh: they've other hands now (Stage.dress())

    # ------------------------------------------------------------------ choosing
    def choose(self, **what):
        self.now.update(what)
        self._still = 0.35                               # (somebody who goes through them doesn't wait for each)

    def become(self, who):
        """Somebody else, as a world has it (wayback.land), till back(): who they were is kept."""
        who = {k: who[k] for k in FIRST if isinstance(who.get(k), type(FIRST[k]))}
        if who and {**self.now, **who} != self.now:
            if not vr.settings().get("myself"):
                vr.keep(myself=dict(self.now))
            self.choose(**who)

    @property
    def myself(self):
        """Who they are, really, if they've come out of a world as somebody else."""
        was = vr.settings().get("myself")
        return was if isinstance(was, dict) else None

    def back(self):
        """Themselves again."""
        was = self.myself
        vr.keep(myself=None)
        if was:
            self.choose(**{k: was.get(k, v) for k, v in FIRST.items()})

    def other(self):
        """Somebody else altogether, but for their people."""
        self.choose(role=random.choice(CLOTHES)[0], looks=random.randrange(1, 1000))

    def _make(self, now):
        try:
            name = now["people"] + ("*" + now["parts"] if now["parts"] and now["people"] not in people.MADE else "")
            who = people.make(name, now["role"], int(now["looks"]), 1.0, hands="fine")
            parts = [who.handed(s) for s in SHAPES]
            arrays = {"body": parts[0]["body"]}
            arrays.update({(s, shape): p[s] for shape, p in zip(SHAPES, parts) for s in "lr"})
            self._new = now, who, arrays
        except Exception as e:  # noqa: BLE001  (a wrong word in the settings, say)
            self._new = now, None, f"{type(e).__name__}: {e}"

    def _ready(self, dt):
        """Has whoever's been chosen made, and puts them on the GPU when they are."""
        self._still = max(0.0, self._still - dt)
        if self._new is not None:
            now, who, arrays = self._new
            self._new = self._making = None
            self._made = now
            if who is None:
                self.why = arrays
            else:
                for t in self.things.values():
                    t.delete()
                self.who, self.why = who, ""
                self.things = {k: hifi_view.Thing(a) for k, a in arrays.items() if len(a["idx"])}
                if self.mine:
                    self._keep(now, who)
        if self._making is None and self._made != self.now and self._still == 0:
            self._making = threading.Thread(target=self._make, args=(dict(self.now),), daemon=True)
            self._making.start()

    def _keep(self, now, who):
        palm = who.palms.get("r")
        hands = [palm[0], palm[1], people.CLOTH[now["role"]][0]] if palm else METAL
        if now != vr.settings().get("avatar") or "hands" not in vr.settings():
            vr.keep(avatar=dict(now), hands=[hands[0], list(hands[1]), list(hands[2])])
            self.fresh = True

    def _clothes(self):
        """(when they were last changed, the outfit's name, the avatar's), or "" for none."""
        said = vr.settings()
        names = said.get("worn") if isinstance(said.get("worn"), dict) else {}
        return said.get("worn_times"), str(names.get("outfit") or ""), str(names.get("avatar") or "")

    def _piece(self, use, name):
        """One of them: a procibattle.clay.Piece."""
        return pieces.Shelf(self.shelf.where).open(name)

    def _wear(self):
        """Has what they've made for themselves in the workshop cut for whoever they are: in a thread, too."""
        if self.who is None or self.mine and self.shelf is None:
            return
        want = id(self.who), *self._clothes()
        if self._cutting is not None:
            if self._cutting[0].is_alive():
                return
            _, self._cut, got = self._cutting
            self._cutting = None
            for t in self.worn.values():
                t.delete()
            self.worn = {k: hifi_view.Thing(a) for k, a in got.items() if len(a["idx"])}
        if want == self._cut:
            return
        if not any(want[2:]):
            self._cut = want
            for t in self.worn.values():
                t.delete()
            self.worn = {}
            return
        got = {}

        def make(who=self.who):
            for use, name in zip(("outfit", "avatar"), want[2:]):
                if name:
                    try:
                        got[use] = pieces.body(self._piece(use, name), who)
                    except Exception:  # noqa: BLE001  (it's been thrown out, or spoilt: they've their own, then)
                        pass
        t = threading.Thread(target=make, daemon=True)
        self._cutting = t, want, got
        t.start()

    # ------------------------------------------------------------------ moving
    def step(self, dt, feet, head, yaw, pitch, going, hands=None, tall=1.65, sits=False):
        """feet: (x, z); head: their eyes, (x, y, z); yaw, pitch: which way those look (degrees); going: how fast they
        walk; hands: [(a 4x4 matrix, shape)] or None for each side; tall: how high the eyes are, standing;
        sits: on something."""
        self._ready(dt)
        self._wear()
        who = self.who
        if who is None:
            return
        self.time += dt
        turn = (yaw - self.yaw + 180.0) % 360.0 - 180.0  # a head turns a good way before the feet do
        most = 20.0 if going > 0.3 else 55.0
        if abs(turn) > most:
            self.yaw += (turn - math.copysign(most, turn)) * min(1.0, dt * 8.0)
            turn = (yaw - self.yaw + 180.0) % 360.0 - 180.0
        k = tall / who.eye[1]
        self.pace += (going - self.pace) * min(1.0, dt * 8.0)
        look = math.radians(turn), math.radians(max(-50.0, min(50.0, pitch)))
        clip = "sit" if sits else "walk" if self.pace > 0.3 else "idle"
        pose = np.array(who.pose(clip, self.time, self.pace / k if clip == "walk" else None, look))
        down = (tall - head[1]) / k
        if sits:                                         # (whatever they're on: their eyes are where they are)
            low = who.joint(who.pose("idle", 0.0), "head")[1] - who.joint(pose, "head")[1]
            pose[:, 1, 3] += low - down
        elif down > 0.03:
            pose = crouch(who, pose, down)
        way = np.array((math.sin(math.radians(self.yaw)), 0.0, math.cos(math.radians(self.yaw))))
        at = np.array((head[0], 0.0, head[2])) - way * who.eye[2] * k    # (they're under their eyes)
        self.matrix = place(at, self.yaw) @ np.diag([k, k, k, 1.0])
        back = np.linalg.inv(place(at, self.yaw))
        for i, (side, h) in enumerate(zip("lr", hands or (None, None))):
            self.shapes[i] = "open"
            if h is not None:
                m = back @ h[0]
                m[:3, 3] /= k
                pose = who.grasp(pose, side, m, STRAIGHT)
                self.shapes[i] = h[1] if h[1] in SHAPES else "fist"
        self.pose = pose

    def rows(self):
        if self.who is None or self.pose is None:
            return []
        if "avatar" in self.worn:                        # (somebody of their own making)
            return [(self.worn["avatar"], self.matrix, self.pose)]
        keys = ["body", *((s, shape) for s, shape in zip("lr", self.shapes))]
        return [(t, self.matrix, self.pose) for t in (*(self.things[k] for k in keys if k in self.things),
                                                      *self.worn.values())]

    # ------------------------------------------------------------------ the choosing of it
    def window(self, at, size, done=None):
        """In an ImGui frame: at (left, top, wide, high) in pixels, letters size high. done: what the way out's called,
        if it has one. Whether that's been pressed."""
        F = imgui.WindowFlags_
        imgui.push_font(imgui.get_font(), size / imgui.get_style().font_scale_dpi)
        imgui.set_next_window_pos(at[:2], imgui.Cond_.always)
        imgui.set_next_window_size(at[2:], imgui.Cond_.always)
        imgui.begin("Who you are###avatar", None, F.no_collapse | F.no_move | F.no_resize | F.no_saved_settings |
                    F.no_nav | F.no_docking)
        self._row("People", "people", PEOPLES, size)
        built = self.now["people"] in people.MADE
        imgui.begin_disabled(built)
        self._row("Machine parts", "parts", PARTS, size)
        imgui.end_disabled()
        self._row("Clothes", "role", CLOTHES, size)
        imgui.text("Looks")
        if imgui.button("<##looks", (size * 2.6, size * 2.2)):
            self.choose(looks=max(1, self.now["looks"] - 1))
        imgui.same_line()
        self._middle(f"No. {self.now['looks']}", size)
        if imgui.button(">##looks", (size * 2.6, size * 2.2)):
            self.choose(looks=self.now["looks"] + 1)
        imgui.dummy((0, size * 0.3))
        if imgui.button("Somebody else", (-1, size * 2.2)):
            self.other()
        if self.myself and imgui.button("Be yourself again", (-1, size * 2.2)):
            self.back()
        busy = self._made != self.now
        imgui.text_disabled("Getting changed..." if busy else self.why or "Kept. Those are your hands now")
        out = done is not None and imgui.button(done, (-1, size * 2.2))
        imgui.end()
        imgui.pop_font()
        return out

    def _middle(self, words, size):
        room = imgui.get_content_region_avail()[0] - size * 3.2
        x, _ = imgui.get_cursor_pos()
        imgui.align_text_to_frame_padding()
        imgui.set_cursor_pos_x(x + max(0.0, (room - imgui.calc_text_size(words)[0]) / 2))
        imgui.text(words)
        imgui.same_line(x + room + size * 0.3)

    def _row(self, title, key, some, size):
        """One thing to choose: on to the next, or back."""
        imgui.text(title)
        names = [k for k, _ in some]
        i = names.index(self.now[key]) if self.now[key] in names else 0
        for sign, by in (("<", -1), (">", 1)):
            if imgui.button(f"{sign}##{key}", (size * 2.6, size * 2.2)):
                self.choose(**{key: names[(i + by) % len(names)]})
            if by < 0:
                imgui.same_line()
                self._middle(some[i][1], size)

    def close(self):
        for t in (*self.things.values(), *self.worn.values()):
            t.delete()
        self.things, self.worn = {}, {}
