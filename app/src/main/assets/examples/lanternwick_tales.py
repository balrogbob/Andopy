"""Lanternwick Tales: a short story game, made fresh from a seed each time (procibattle.story).

Every tale is a chain of quests: a theft, a cult, a missing heir or a feud between two houses. It has its own
people, places, a villain and their followers. Partway through, a choice sends the story one of two (or
three) ways, and each way has its own ending. Talk to people: their lines, offers and choices come from
generated dialogue trees with conditions, skill checks and bribes. Travel between the town, the wilds, a
hideout and a lair; fight, search and bring things home. Before a fight you can raise a ward: a blue bubble
that takes the blows until it breaks or fades, then needs a while to come back. The journal keeps track.
Everyone speaks a made-up language of the tale's own (procibattle.voices) in a voice that suits them, and
their words type out in time with it; the menu can switch that to short chirps, or to quiet.

Tap the buttons (or press 1-9 to answer in a conversation, space to hurry a line along, W to raise the ward).
"""
import math
import random

import numpy as np

from andopy_gui import awards, controls, gl, hud, imgui, pausing, prizes, procgen, rumble, saves, scene, talk
from procibattle import puzzles, shields, story, voices

CALLINGS = {  # hit points, might (fights), charm (persuading), gold, about
    "Sellsword": (120, 3, 0, 30, "Hits hard and takes a beating. Talks with coin, not words."),
    "Silver Tongue": (80, 1, 3, 60, "Few fights won, but most people tell you what you want to know."),
    "Wanderer": (100, 2, 1, 45, "A bit of everything."),
}
ARCS = ["any", "relic", "cult", "heir", "feud"]
PLACES = ["town", "wilds", "hideout", "lair"]
TINT = {"town": (1.0, 0.92, 0.8), "wilds": (0.85, 1.0, 0.85), "hideout": (0.62, 0.55, 0.5),
        "lair": (0.55, 0.42, 0.55)}
ABOUT = {"town": "Lamplight in the windows, and talk in the square.", "wilds": "Wind in the long grass.",
         "hideout": "A cold camp, and voices not far off.", "lair": "Dark, damp, and very quiet."}
SOUNDS = ("page_turn", "quest_complete", "coin", "sword_hit", "hurt", "level_up", "door_creak", "pickup", "fail")
REST = 10
WARD, WARD_TIME, WARD_COOL = 18, 90.0, 30.0   # what the ward soaks, how long it holds, and its rest (seconds)
CUPS = awards.Awards("lanternwick_tales", [
    awards.Award("end", "The End", "See a tale through", icon="book"),
    awards.Award("arcs", "Teller of Tales", "Finish a tale of all four kinds", icon="scroll", goal=4),
    awards.Award("callings", "Many Lives", "Finish a tale in every calling", icon="party", goal=len(CALLINGS)),
    awards.Award("endings", "Another Way Round", "Find six different endings", icon="quest", goal=6),
    awards.Award("ward", "Borrowed Skin", "Let your ward take 50 damage in one tale", icon="defence", goal=50),
    awards.Award("peace", "Hardly a Scuffle", "Finish a tale with no more than two fights", icon="favourite"),
    awards.Award("quests", "Good Neighbour", "Finish 40 quests", icon="like", goal=40)])
VOICES = ["speak", "blip", "off"]

view = gl.window("Lanternwick Tales")
ui = imgui.Renderer(view)
ctl = controls.Controls(view, lock=False)       # (it's all windows: keys, and a gamepad works them by itself)
ctl.pads.bind(menus={"y": ("w", "Ward")})       # its Y is the ward
tapped = ctl.tapped
slot, auto = saves.Slot("lanternwick_tales"), saves.Auto(5.0)      # the tale so far
pause = pausing.Pause(ctl, leave="Leave the tale", awards=CUPS,
                      how="Go from place to place, talk to people, and take on what they ask. The tale is saved as you "
                          "go. W raises your ward.")
game = {"state": "menu", "calling": 2, "arc": 0, "voices": 0, "seed": random.randrange(1000), "time": 0.0}
gpu = {}
KEPT = ("at", "hp", "calling", "tale_seed", "fights", "found", "warded")      # what a saved tale keeps of game


def sound(name, vol=0.6, pitch=1.0):
    procgen.play(name, vol, pitch)


def muted(text):
    """Grey text that wraps."""
    imgui.push_style_color(imgui.Col_.text, (0.62, 0.62, 0.6, 1))
    imgui.text_wrapped(text)
    imgui.pop_style_color()


def backdrop(place, seed):
    """A painted landscape for each place of a tale, tinted to suit it."""
    key = (place, seed)
    if key not in gpu:
        img = puzzles.picture(480, 300, seed * 7 + PLACES.index(place)).astype(np.float32)
        img = np.clip(img * np.array(TINT[place]) * (0.9 if place == "town" else 0.75), 0, 255)
        gpu[key] = procgen.image_texture(img.astype(np.uint8))
    return gpu[key]


# --------------------------------------------------------------------------- a tale

def begin(calling=None, arc=None, seed=None):
    """Starts a tale: calling (a CALLINGS name), arc (story.ARCS key, "any", or None for the menu's) and seed."""
    s = game
    calling = calling or list(CALLINGS)[s["calling"]]
    arc = arc if arc is not None else (None if s["arc"] == 0 else ARCS[s["arc"]])
    arc = None if arc == "any" else arc
    seed = s["seed"] if seed is None else seed
    hp, might, charm, gold, _ = CALLINGS[calling]
    ch = story.chain(seed, level=2, arc=arc)
    st = story.new_game(ch, gold=gold, stats={"charm": charm}, player="you")
    mode = VOICES[s["voices"]]
    tongue = talk.Voices(voices.Language(seed), voices.cast(ch, seed), mode) if mode != "off" else None
    s.update(state="play", ch=ch, st=st, at="town", hp=hp, max_hp=hp, might=might, calling=calling,
             tale_seed=seed, tale_arc=arc or "any", feed=hud.Feed(life=5.0, limit=5), box=talk.Dialogue(voices=tongue),
             ghost=hud.GhostBar(hp, hp),
             rng=random.Random(seed), ending=None, fights=0, found=[], warded=0, ward_hit=-9.0,
             ward=shields.Shield.spell(WARD, duration=WARD_TIME, cooldown=WARD_COOL))
    s["feed"].add(ch["hook"], (240, 230, 200))
    talk.news(st.journal)  # the first quest opening is no news
    if "music" not in gpu:
        gpu["music"] = procgen.Music("exploration", seed % 3)
    sound("page_turn")


def save_tale():
    s = game
    if s["state"] == "play" and not s["box"].open_now and s["ending"] is None:
        slot.write({**{k: s[k] for k in KEPT + ("tale_arc",)}, "story": s["st"].to_dict()}, s["ch"]["title"])


def go_on():
    """Takes up the saved tale: the same one begun again, with what was kept laid over it."""
    s, d = game, slot.read()
    if not d or d["calling"] not in CALLINGS:
        begin()
        return
    begin(d["calling"], d["tale_arc"], d["tale_seed"])
    s.update({k: d[k] for k in KEPT}, st=story.State.from_dict(d["story"]))
    s["ghost"] = hud.GhostBar(s["hp"], s["max_hp"])
    s["st"].journal.take_news()


def place_name(key):
    name = game["ch"]["places"][key]
    return name[:1].upper() + name[1:]


def where(name):
    """Where a cast member is: the place of their scene or of the quest objective that has you talk to
    them; otherwise the town."""
    for q in game["ch"]["quests"]:
        meet = q.get("meet")
        if meet and meet["who"] == name:
            return next(k for k, v in game["ch"]["places"].items() if v == q["objectives"][meet["when"]]["place"])
        for o in q["objectives"]:
            if o["type"] == "talk" and o["target"] == name:
                return next(k for k, v in game["ch"]["places"].items() if v == o["place"])
    return "town"


def news_for(name):
    """True when someone has something new for you: a quest to offer or take back, or their part in one."""
    st = game["st"]
    for q in game["ch"]["quests"]:
        state = st.journal.state_of(q["id"])
        if q["giver"] == name and state in ("available", "ready"):
            return True
        if state == "active":
            cur = current(q)
            if cur and cur["type"] == "talk" and cur["target"] == name:
                return True
    return False


def current(q):
    """A quest's objective under way (the first not yet done), or None."""
    live = game["st"].journal.quests[q["id"]]
    for o, p in zip(live["objectives"], live["progress"]):
        if p < o.get("count", 1):
            return o
    return None


def chores():
    """What there is to do here for the quests under way: [(label, kind, objective)]."""
    s = game
    here = s["ch"]["places"][s["at"]]
    out = []
    for q in s["st"].journal.active():
        o = current(q)
        if not o or o["place"] != here:
            continue
        need, have = o.get("count", 1), s["st"].journal.quests[q["id"]]["progress"][q["objectives"].index(o)]
        if o["type"] == "kill" and o.get("elite"):
            out.append((f"Face {o['elite']}", "boss", o))
        elif o["type"] == "kill":
            out.append((f"Fight ({have}/{need}): {o['label']}", "fight", o))
        elif o["type"] == "find":
            out.append((f"Search: {o['label']}", "search", o))
    return out


def travel(key):
    s = game
    if key == s["at"] or s["box"].open_now:
        return
    s["at"] = key
    st, here = s["st"], s["ch"]["places"][key]
    st.journal.notify("reach", here)
    st.journal.notify("escort", here)
    sound("door_creak" if key in ("hideout", "lair") else "page_turn", 0.5)


def raise_ward():
    """Raises the ward, if it's ready; True when it went up."""
    s = game
    if not s["ward"].cast():
        return False
    s["feed"].add("You trace a ward in the air; a blue bubble closes round you.", (150, 200, 255))
    return True


def hurt(amount, why):
    s = game
    ward = s["ward"]
    if ward.up and amount > 0:            # the ward takes what it can
        soaked = amount - ward.absorb(amount)
        amount -= soaked
        s["warded"] += soaked
        s["ward_hit"] = s["time"]
        CUPS.best("ward", int(s["warded"]))
        rumble.play("block")
        if amount <= 0:
            s["feed"].add("Your ward takes the blow." if ward.up else "Your ward takes the blow, and breaks.",
                          (150, 200, 255))
            return
        s["feed"].add(f"Your ward breaks, taking {soaked:.0f}.", (150, 200, 255))
    s["hp"] -= amount
    s["ghost"].set(max(0, s["hp"]))
    sound("hurt", 0.6)
    rumble.play("hurt")
    if s["hp"] <= 0:
        s["hp"] = 0
        prizes.death(lambda: carried_home(why), risen)


def carried_home(why):
    s = game
    lost = s["st"].gold // 2
    s["st"].gold -= lost
    s["hp"], s["at"] = s["max_hp"] // 2, "town"
    s["ghost"] = hud.GhostBar(s["hp"], s["max_hp"])
    s["feed"].add(f"{why} You wake in {place_name('town')}, {lost} gold lighter.", (235, 120, 100))
    sound("fail")


def risen():
    # bought back with a nickel (andopy_gui.prizes): up again, where you fell
    s = game
    s["hp"] = s["max_hp"]
    s["ghost"] = hud.GhostBar(s["hp"], s["max_hp"])


def chore(kind, o):
    """Does a chore: a fight with followers (one falls each time), a villain (might decides), a search."""
    s = game
    r, st = s["rng"], s["st"]
    if kind == "fight":
        s["fights"] += 1
        hurt(max(1, r.randint(4, 11) - s["might"]), "You were overwhelmed.")
        if s["state"] == "play":
            st.journal.notify("kill", o["target"])
            sound("sword_hit", 0.6, r.uniform(0.9, 1.1))
            rumble.play("strike")
    elif kind == "boss":
        s["fights"] += 1
        if r.random() < 0.4 + 0.12 * s["might"]:
            st.journal.notify("kill", o["elite"])
            sound("sword_hit", 0.8, 0.8)
            rumble.play("explosion", 0.7)
            s["feed"].add(f"{o['elite']} falls.", (250, 205, 90))
        else:
            hurt(r.randint(14, 26) - 2 * s["might"], f"{o['elite']} beat you.")
    elif kind == "search":
        st.journal.notify("find", o["target"])
        s["found"].append(o["label"])
        sound("pickup")


def speak(name):
    s = game
    if s["box"].open_now:
        return
    s["box"].open(story.Conversation(s["ch"]["talks"][name], s["st"], seed=s["rng"].randrange(10 ** 6)))


def rest():
    s = game
    if s["st"].gold >= REST and s["hp"] < s["max_hp"]:
        s["st"].gold -= REST
        s["hp"] = s["max_hp"]
        s["ghost"].set(s["hp"])
        sound("coin")
        s["feed"].add("A night at the inn. You wake rested.", (200, 220, 255))


def step(dt):
    s = game
    s["ghost"].step(dt)
    s["ward"].step(dt)
    for name, _ in s["ward"].pop_events():
        snd = s["ward"].sound(name)
        if snd:
            sound(snd, 0.6)
    if "w" in tapped and not s["box"].open_now:
        raise_ward()
    s["feed"].step(dt)
    for e in s["box"].take_events():
        if e.startswith("fight:"):
            hurt(game["rng"].randint(6, 14) - s["might"], "The fight went badly.")
            if s["state"] == "play":
                s["feed"].add(f"{e[6:]} draws steel. It's over quickly.", (235, 150, 120))
    for kind, _qid, _detail in talk.news(s["st"].journal, s["feed"]):
        if kind == "done":
            sound("quest_complete", 0.7)
            CUPS.add("quests")
        elif kind == "started":
            sound("page_turn", 0.5)
    if s["ending"] is None and not s["box"].open_now:
        s["ending"] = story.ending(s["ch"], s["st"])
        if s["ending"]:
            slot.clear()
            s["state"] = "ending"
            CUPS.unlock("end")
            CUPS.collect("arcs", s["ch"]["arc"])
            CUPS.collect("callings", s["calling"])
            CUPS.collect("endings", s["ending"]["title"])
            if s["fights"] <= 2:
                CUPS.unlock("peace")
            sound("level_up", 0.7)


# --------------------------------------------------------------------------- drawing

def panel_width(f):
    return min(360, f.width * (0.42 if f.width > f.height else 0.57))


def panel(f):
    s = game
    w = panel_width(f)
    imgui.set_next_window_pos((10, 10 if f.width > f.height else 76), imgui.Cond_.always)
    imgui.set_next_window_size((w, 0))
    imgui.set_next_window_bg_alpha(0.78)
    imgui.begin(f"{place_name(s['at'])}###place", None, imgui.WindowFlags_.no_collapse
                | imgui.WindowFlags_.no_resize | imgui.WindowFlags_.no_move | imgui.WindowFlags_.always_auto_resize)
    muted(ABOUT[s["at"]])
    busy = s["box"].open_now
    here = [c for c in s["ch"]["cast"].values() if where(c["name"]) == s["at"]]
    if here:
        imgui.separator()
    for c in here:
        mark = "  (!)" if news_for(c["name"]) else ""
        role = f", {c['role']}" if c["role"] else ""
        if imgui.button(f"Talk to {c['name']}{role}{mark}##{c['name']}", (-1, 34)) and not busy:
            speak(c["name"])
    jobs = chores()
    if jobs:
        imgui.separator()
    for k, (label, kind, o) in enumerate(jobs):
        if imgui.button(f"{label}##job{k}", (-1, 34)) and not busy:
            chore(kind, o)
    ward = s["ward"]
    if ward.up:
        muted(f"Your ward holds: {ward.value:.0f} to take, {ward.left:.0f} s left.")
    elif imgui.button("Raise a ward (W)" if ward.ready else f"Ward returns in {ward.cooldown_left:.0f} s##ward",
                      (-1, 34)) and not busy:
        raise_ward()
    if s["at"] == "town" and s["hp"] < s["max_hp"]:
        if imgui.button(f"Rest at the inn ({REST} gold)", (-1, 34)) and not busy:
            rest()
    imgui.separator()
    imgui.text("Go to:")
    for key in PLACES:
        if key != s["at"] and imgui.button(f"{place_name(key)}##go{key}", (-1, 30)) and not busy:
            travel(key)
    imgui.separator()
    imgui.text(f"{s['calling']}   Gold {s['st'].gold}   XP {s['st'].xp}")
    imgui.end()


def draw_play(f, dt):
    s = game
    w, h = f.width, f.height
    tex = backdrop(s["at"], s["tale_seed"])
    u = min(1.0, w / h / 1.6) / 2                             # the middle of the picture, unstretched
    imgui.get_background_draw_list().add_image(tex.id, (0, 0), (w, h), (0.5 - u, 1), (0.5 + u, 0))
    dl, wide = pause.draw_list(), w > h
    hud.text(dl, (w / 2, 22), (245, 235, 210), s["ch"]["title"], 22.0 if wide else 18.0, True)
    hud.bar(dl, (w / 2 - 110, 42, w / 2 + 110, 58), s["ghost"].fraction, s["ghost"].ghost_fraction,
            label=f"{max(0, s['hp'])} / {s['max_hp']}")
    draw_ward(dl, w / 2, 50)
    panel(f)
    talk.journal(s["st"].journal, (w - min(320, w * 0.36) - 10, 76), min(320, w * 0.36))
    hud.feed(dl, (w - 12, h * (0.5 if wide else 0.68)), s["feed"], 15.0,
             width=w - 48 - (panel_width(f) if wide else 0))
    s["box"].draw(f, dt, tapped)


def ward_art():
    """The ward's bubble (plain, and lit where a blow lands) as textures: made once, in GL."""
    if "ward" not in gpu:
        gpu["ward"] = {"plain": procgen.image_texture(shields.bubble_sprite(96)),
                      "lit": procgen.image_texture(shields.bubble_sprite(96, hit=(0.0, 0.5)))}
    return gpu["ward"]


def draw_ward(dl, cx, y, r=24):
    """The ward by the health bar (centred on cx, y): a hex bubble at its end while the ward is up, its
    charge under the bar, and a flash on each blow it takes."""
    s = game
    x = cx + 140
    ward, art = s["ward"], ward_art()
    since = s["time"] - s["ward_hit"]
    if ward.up:
        a = 0.6 + 0.15 * math.sin(s["time"] * 3.0)
        dl.add_image(art["plain"].id, (x - r, y - r), (x + r, y + r), (0, 1), (1, 0), hud.col((255, 255, 255), a))
        hud.bar(dl, (cx - 110, y + 14, cx + 110, y + 20), ward.fraction, colour=(80, 170, 255))
    if since < 0.8:
        dl.add_image(art["lit"].id, (x - r, y - r), (x + r, y + r), (0, 1), (1, 0),
                     hud.col((255, 255, 255), 1 - since / 0.8))


def draw_menu(f):
    s = game
    imgui.get_background_draw_list().add_image(backdrop("wilds", s["seed"]).id, (0, 0), (f.width, f.height),
                                               (0, 1), (1, 0))
    imgui.set_next_window_pos((f.width / 2, f.height / 2), imgui.Cond_.always, (0.5, 0.5))
    imgui.set_next_window_size((min(f.width - 40, 520), 0))
    imgui.begin("Lanternwick Tales", None, imgui.WindowFlags_.no_collapse | imgui.WindowFlags_.no_resize
                | imgui.WindowFlags_.no_move | imgui.WindowFlags_.always_auto_resize)
    imgui.text_wrapped("A story made fresh each time: people, places, a villain, and a choice that changes "
                       "how it ends.")
    imgui.separator()
    imgui.text("Your calling:")
    for k, (name, spec) in enumerate(CALLINGS.items()):
        if imgui.radio_button(f"{name}##c{k}", s["calling"] == k):
            s["calling"] = k
        muted("    " + spec[4])
    imgui.text("The tale:")
    for k, arc in enumerate(ARCS):
        if k:
            imgui.same_line()
        if imgui.radio_button(f"{arc}##a{k}", s["arc"] == k):
            s["arc"] = k
    imgui.text("Voices:")
    for k, mode in enumerate(VOICES):
        imgui.same_line()
        if imgui.radio_button(f"{mode}##v{k}", s["voices"] == k):
            s["voices"] = k
    imgui.text(f"Seed {s['seed']}")
    imgui.same_line()
    if imgui.button("New seed"):
        s["seed"] = random.randrange(1000)
    rumble.option()
    CUPS.menu()
    pick = saves.menu(slot, "Begin", 44) or ("return" in tapped and ("continue" if slot.exists() else "new"))
    if pick:
        go_on() if pick == "continue" else begin()
    imgui.end()


def to_menu():
    game["state"] = "menu"
    game["calling"] = list(CALLINGS).index(game["calling"])


def draw_ending(f):
    s = game
    w, h = f.width, f.height
    imgui.get_background_draw_list().add_image(backdrop("town", s["tale_seed"]).id, (0, 0), (w, h), (0, 1), (1, 0))
    imgui.set_next_window_pos((w / 2, h / 2), imgui.Cond_.always, (0.5, 0.5))
    imgui.set_next_window_size((min(w - 40, 540), 0))
    imgui.begin(f"{s['ending']['title']}###ending", None, imgui.WindowFlags_.no_collapse
                | imgui.WindowFlags_.no_resize | imgui.WindowFlags_.no_move | imgui.WindowFlags_.always_auto_resize)
    imgui.text_wrapped(s["ending"]["text"])
    imgui.separator()
    done = len(s["st"].journal.ids("done"))
    imgui.text(f"{done} quests done, {s['fights']} fights, {s['st'].gold} gold, {s['st'].xp} xp.")
    if s["warded"]:
        muted(f"Your ward took {s['warded']:.0f} damage for you.")
    muted("Another seed tells another tale; the same seed and other choices, another ending.")
    if imgui.button("Another tale", (-1, 40)):
        s["seed"] = random.randrange(1000)
        to_menu()
    imgui.end()


def draw(f):
    dt = min(f.dt, 0.05)
    ctl.update(playing=False)
    game["time"] += dt
    if "music" in gpu:
        gpu["music"].update()
    scene.clear((0.08, 0.07, 0.06, 1))
    ui.new_frame(f)
    if game["state"] == "menu":
        draw_menu(f)
    elif game["state"] == "play":
        paused = pause.step(not game["box"].open_now)
        if not paused:
            step(dt)
            if auto.due(dt):
                save_tale()
        draw_play(f, 0.0 if paused else dt)
        if game["state"] == "play" and not game["box"].open_now and pause.window(f) == "leave":
            save_tale()
            to_menu()
    else:
        draw_ending(f)
    ui.render()
    ctl.end_frame()


try:
    gl.run(view, draw)
finally:
    if "box" in game:
        save_tale()             # the window closed
