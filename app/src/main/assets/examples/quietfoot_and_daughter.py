"""Quietfoot & Daughter: a sneaking game (procibattle's stealth module for the buildings, the people who watch them and
the business; its venue, security, character and pet kits for the art). What's on the screen, and the controls, are
andopy_gui.maker.night_view, which the Game Maker's stealth games share.

Ambrose Crake has half the town's treasures and none of the receipts. You are Odile Quietfoot, and your family takes
things back for their owners. Creep in at night, keep out of the yellow cones, find what you came for and get out by
the way you came. The dark hides you; so does anything waist-high while you creep. Nobody hears you creeping, but they
do hear you walk, and everybody hears you run. Come up behind a watchman and there's drowse powder; put him in a locker
before somebody trips over him. Pennies, smoke and a clockwork mouse do the rest.

Touch: the left thumb walks. Hold USE to do what it says: locks, safes, lockers, vents, lights. RUN is held, UPRIGHT
goes from creeping to walking and back. THROW takes aim with what's shown: tap the floor (or THROW again) to let go,
USE to think better of it; NEXT changes what's in your hand. Drag to turn the view, pinch to come closer.
Keys and mouse: W A S D walk, Shift runs, C is upright or creeping, F or Space is held to use, Q and E (or a drag with
the left button) turn the view, the wheel comes closer. 1 to 6 or Tab choose what to throw, the right button takes aim
and the left one throws; Escape is the menu.
A gamepad: the left stick walks, the right one turns the view (or aims), A is held to use, RT runs, X is upright or
creeping, B takes aim and throws, Y changes what's in your hand, Start is the menu.
"""
import math
import random

from andopy_gui import awards, controls, gl, imgui, procgen, rumble, saves, scene
from andopy_gui.maker import night_view as V
from procibattle import stealth as S

BADGES = awards.Awards("quietfoot_and_daughter", [
    awards.Award("first", "Open for Business", "Finish a job", icon="quest"),
    awards.Award("ghost", "Like a Draught", "Finish a job without anybody ever knowing", icon="shield"),
    awards.Award("gentle", "Let Them Work", "Finish five jobs without putting anybody to sleep", icon="like", goal=5),
    awards.Award("stow", "Tidy Up After Yourself", "Put ten sleepers away in lockers", icon="bag", goal=10),
    awards.Award("dog", "Good Dog", "Make friends with a guard dog", icon="favourite"),
    awards.Award("papa", "Family Business", "Bring your father home", icon="home"),
    awards.Award("coin", "Penny for Your Thoughts", "Send somebody to look at 25 pennies", icon="coin", goal=25),
    awards.Award("pick", "Skeleton Key", "Pick 20 locks", icon="unlock", goal=20),
    awards.Award("whisker", "By a Whisker", "Slip out of somebody's hands and still finish the job", icon="luck"),
    awards.Award("back", "Returned to Sender", "Give back 50 things", icon="treasure", goal=50),
    awards.Award("stars", "The Whole Firm Is Proud", "Three stars on all ten of the family's jobs", icon="trophy"),
    awards.Award("crown", "Crake's Comeuppance", "Finish the last of the family's jobs", icon="boss")])

view = gl.window("Quietfoot & Daughter")
ui = imgui.Renderer(view)
ctl = controls.Controls(view, lock=False)
ctl.pads.bind(V.PADS)


class Game(V.NightView):
    def __init__(self):
        super().__init__(view, ctl)
        self.state = "title"                                    # title, loading, shop, play, pause, caught, result
        self.slot = saves.Slot("quietfoot_and_daughter")
        self.firm = self.loader = self.result = self.tab = None

    # -- the shop

    def begin(self, firm):
        self.firm = firm
        self.load(self.open_up(), self.home, "Opening the shop")

    def load(self, steps, then, title):
        self.quiet()
        self.loader, self.then, self.state = procgen.Loader(steps, title), then, "loading"

    def open_up(self):
        for part, text in self.basics():
            yield part * 0.5, text
        self.clear_up()
        yield 0.5, "Putting the kettle on"
        V.rig("you")
        V.rig("papa")
        self.shop = [(V.prop(("modern/furniture", v, k)), at) for v, k, at in (
            ("desk", 1, (-1.3, 0, 0.2, 180)), ("sofa_2", 2, (2.2, 0, -1.7, 0)), ("bookshelf", 1, (-3.2, 0, -2.3, 0)),
            ("floor_lamp", 1, (3.4, 0, -1.7, 0)),
            ("armchair", 3, (2.9, 0, 0.5, 250)))]
        yield 1.0, "Ready"

    def home(self):
        self.state, self.fade, self.m, self.autopilot = "shop", 1.0, None, None
        self.jobs = self.firm.offers()
        if self.opt["music"]:
            self.tune = procgen.Music("tavern", 11, volume=0.10)
        self.save()

    def save(self):
        a = self.firm
        done = sum(1 for q in S.JOBS if q["key"] in a.stars)
        self.slot.write({"firm": a.to_dict(), "opt": dict(self.opt)},
                        f"night {a.nights + 1}, {done} of {len(S.JOBS)} family jobs, {a.money:,} crowns")

    # -- off to work

    def take(self, job):
        self.job = job
        self.load(self.break_in(job, lambda: self.firm.mission(job, self.opt["level"])), self.go_in,
                  f"{job['title']}, {job['place']}")

    def go_in(self):
        self.state = "play"
        self.inside()

    def did(self, what, n=1):
        if what == "dog":
            BADGES.unlock(what)
        else:
            BADGES.add(what)

    def leaving(self):
        if imgui.button("Give it up and go home", (-1, 36)):
            self.give_up()

    def finish(self):
        self.settle()

    def give_up(self):
        self.m.won, self.m.over, self.m.reason = False, True, "Another night, perhaps."
        self.settle()

    def settle(self):
        """The job's over, one way or another: what it was worth."""
        m, a = self.m, self.firm
        self.result = q = a.settle(m)
        if q["won"]:
            BADGES.unlock("first")
            if q["unseen"]:
                BADGES.unlock("ghost")
            if q["gentle"]:
                BADGES.add("gentle")
            if self.slipped:
                BADGES.unlock("whisker")
            if m.friend is not None:
                BADGES.unlock("papa")
            BADGES.best("back", a.count["returned"])
            if all(a.stars.get(j["key"]) == 3 for j in S.JOBS):
                BADGES.unlock("stars")
            if q["crowned"]:
                BADGES.unlock("crown")
        self.state = "result"
        self.save()

    # -- the shop, as it's drawn

    def draw_shop(self, f, dt):
        scene.clear((0.05, 0.045, 0.06, 1))
        r = procgen.renderer()
        a = 0.35 + 0.06 * math.sin(self.t * 0.2)
        side = 0.0 if self.tall else 1.5
        self.cam.target = (side * 1.15, -0.55 if self.tall else 0.9, -0.6)
        far = 7.6 if self.tall else 6.6
        self.cam.position = (math.sin(a) * far + side * 0.8, 2.9, math.cos(a) * far - 0.6)
        lights = procgen.Lights(sun=(0.16, 0.18, 0.28), ambient=(0.20, 0.19, 0.25))
        lights.points = [((-1.0, 1.9, 0.6), (1.7, 1.2, 0.65), 7.0), ((2.4, 1.7, -1.0), (1.0, 0.7, 0.4), 5.0)]
        r.begin(self.cam, f, lights, cull=False)
        slab = self.slab()
        r.draw(slab, scene.translate(0, -0.05, 0) @ scene.scale(9.0, 0.1, 6.0), None, (0.36, 0.24, 0.16, 1))
        r.draw(slab, scene.translate(0, 1.4, -2.75) @ scene.scale(9.0, 2.9, 0.1), None, (0.33, 0.38, 0.36, 1))
        r.draw(slab, scene.translate(0.3, 0.012, 0.2) @ scene.scale(4.0, 0.02, 2.6), None, (0.42, 0.16, 0.15, 1))
        r.draw(slab, scene.translate(0.15, 1.42, -2.55) @ scene.scale(2.9, 0.06, 0.34), None, (0.42, 0.28, 0.18, 1))
        for (q, _, _), (x, y, z, turn) in self.shop:
            q.draw(r, procgen.yaw_matrix(x, y, z, turn))
        you = self.people.get("shop") or self.people.setdefault("shop", V.Person("you"))
        you.step(dt, "idle")
        you.draw(r, 0.5, 0.5, 15)
        if "jail" in self.firm.stars:
            papa = self.people.setdefault("papa", V.Person("papa"))
            papa.step(dt, "idle")
            papa.draw(r, 1.7, -0.4, -20)
        k = 0                                                   # what's waiting for its owner, on the shelf
        for q in S.JOBS:
            for t in q["tasks"] if q["key"] in self.firm.stars else ():
                if t.get("item") and k < 14:
                    self.item(r, t["item"], -1.15 + 0.2 * k, 1.44, -2.55, 1.2)
                    k += 1

    def slab(self):
        if not hasattr(self, "_slab"):
            self._slab = scene.Mesh.cube()
        return self._slab

    # -- the menus

    def title(self, f):
        self.window(f, "Quietfoot & Daughter")
        imgui.text_wrapped("Things taken back for their owners. Discreet, reasonable, and never here when you knock.")
        pick = saves.menu(self.slot, "Open the shop")
        if pick == "continue":
            d = self.slot.read()
            if d is not None:
                self.opt.update(d.get("opt", {}))
                self.begin(S.Agency.from_dict(d["firm"]))
        elif pick == "new":
            self.begin(S.Agency(random.randrange(1, 100000)))
        self.options()
        BADGES.menu()
        imgui.end()

    def shop_window(self, f):
        a = self.firm
        title = f"Night {a.nights + 1}    {a.money:,} crowns###shop"
        if self.tall:
            self.window(f, title, f.width - 12, 0.5, 1.0, f.height * 0.60)
        else:
            self.window(f, title, max(380, f.width * 0.48), 1.0, 0.5, f.height - 12)
        if imgui.begin_tab_bar("shop"):
            for name, page in (("Letters", self.page_jobs), ("Satchel", self.page_satchel), ("Again", self.page_again),
                               ("Options", self.page_options)):
                flags = imgui.TabItemFlags_.set_selected if self.tab == name else 0
                if imgui.begin_tab_item(name, None, flags):
                    imgui.begin_child("page", (0, 0))
                    page(f)
                    imgui.end_child()
                    imgui.end_tab_item()
            self.tab = None
            imgui.end_tab_bar()
        imgui.end()

    def letter(self, job, n, again=False):
        """A job as it's offered: a button, and what the letter says."""
        stars = self.firm.stars.get(job.get("key"), 0)
        place = job["place"][0].upper() + job["place"][1:]
        family = "The family's own: " if job.get("key") and not again else ""
        if imgui.button(f"{family}{job['title']}   {'*' * stars}###job{n}", (-1, 42)):
            procgen.play("ui_confirm", 0.4)
            self.take(job)
        self.note(f"{job['client']}. {place}. {job['pay'] // (4 if again else 1):,} crowns.",
                  (0.95, 0.85, 0.6, 1))
        self.note(job["about"])
        folk = {}
        for kind in job["guards"]:
            folk[kind] = folk.get(kind, 0) + 1
        who = ", ".join(S.PEOPLE[q]["title"].lower() + (f" x{c}" if c > 1 else "") for q, c in folk.items())
        eyes = job.get("cameras", 0)
        self.note(f"About: {who}" + (f"; cameras: {eyes}" if eyes else "") + ("; beams" if job.get("beams") else ""))
        imgui.separator()

    def page_jobs(self, f):
        for n, job in enumerate(self.jobs):
            self.letter(job, n)

    def page_again(self, f):
        jobs = self.firm.again()
        if not jobs:
            self.note("Jobs you've done can be done better: one star for getting out, one for nobody knowing, one for "
                      "every little thing.")
        for n, job in enumerate(jobs):
            self.letter(job, 100 + n, True)

    def page_satchel(self, f):
        a = self.firm
        imgui.text("In the satchel")
        for name, q in S.GADGETS.items():
            n, room = a.kit.get(name, 0), a.room(name)
            self.buy(name, f"{q['title']}  {n}/{room}: {q['price']}", q, n < room)
        imgui.separator()
        imgui.text("For keeps")
        for name, q in S.UPGRADES.items():
            if name in a.upgrades:
                imgui.text_colored((0.6, 0.9, 0.65, 1), f"{q['title']}: yours")
                self.note(q["about"])
            else:
                self.buy(name, f"{q['title']}: {q['price']}", q, True)

    def buy(self, name, label, q, room):
        a = self.firm
        imgui.begin_disabled(not room or a.money < q["price"])
        if imgui.button(f"{label}###buy_{name}", (240, 34)) and a.buy(name):
            procgen.play("coin", 0.5)
            self.save()
        imgui.end_disabled()
        self.note(q["about"])

    def page_options(self, f):
        self.options()
        c = self.firm.count
        imgui.text_wrapped(f"Jobs done: {c['jobs']}, {c['ghosts']} of them without a trace. Things given back: "
                           f"{c['returned']}. People put to sleep: {c['slept']}.")
        self.note("The shop is saved after every job and every purchase.")
        if imgui.button("Shut up shop", (-1, 40)):
            self.save()
            self.quiet()
            self.state = "title"

    def result_window(self, f):
        q = self.result
        self.window(f, self.job["title"] + "###result", 420)
        if q["won"]:
            imgui.text_colored((1, 0.85, 0.4, 1), "Done   " + "*" * q["stars"])
            imgui.text_wrapped(q["reason"])
            for label, n in (("Pay", q["pay"]), ("For nobody ever knowing", q["bonus"]), ("From grateful owners",
                                                                                          q["extra"])):
                if n:
                    imgui.text(f"{label}: {n:,}")
            self.note(("Nobody saw a thing. " if q["unseen"] else "They'll be talking about it. ")
                      + ("Every little thing found. " if q["all"] else "Some little things are still there. ")
                      + f"It took {int(q['time'] // 60)}:{int(q['time'] % 60):02d}.")
            if q["crowned"]:
                imgui.text_wrapped("Crake is selling up, and the shop has never had so many letters. Papa has put the "
                                   "kettle on. There's always somebody else who wants something back.")
        else:
            imgui.text_colored((1, 0.6, 0.5, 1), q["reason"])
        on = imgui.button("Back to the shop", (-1, 44))
        imgui.set_item_default_focus()
        if on:
            self.load(self.open_up(), self.home, "Home again")
        imgui.end()

    # -- each frame

    def draw(self, f):
        dt = min(f.dt, 0.05)
        self.tall = f.width < f.height
        ctl.update(playing=self.state == "play")
        if self.state == "loading":
            if not self.loader.run():
                self.loader.screen(f, ui, (0.05, 0.055, 0.08, 1))
                ctl.end_frame()
                return
            self.then()
        was = self.state
        if was == "play":
            if "escape" in ctl.tapped:
                self.state = "pause"
                rumble.stop()
            else:
                self.play(f, dt)
        self.tick(dt)
        at_work = self.state in ("play", "pause", "caught", "result") and self.house is not None
        if at_work:
            self.draw_world(f, dt)
        elif self.state == "shop":
            self.draw_shop(f, dt)
        else:
            scene.clear((0.05, 0.055, 0.08, 1))
        ui.new_frame(f)
        if self.state == "play":
            self.hud(f)
        if at_work or self.state == "shop":
            self.curtain(f)
        if was == self.state:                                   # (a key opens or shuts one menu)
            {"title": self.title, "shop": self.shop_window, "pause": self.pause, "caught": self.caught,
             "result": self.result_window}.get(self.state, lambda f: None)(f)
        ui.render()
        ctl.end_frame()


game = Game()
gl.run(view, game.draw)
