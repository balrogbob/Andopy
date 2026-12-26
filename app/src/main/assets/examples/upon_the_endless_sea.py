"""Upon the Endless Sea: a whole galaxy to live in. Fly by Newton between worlds that are as big as worlds, trade, mine,
fight and own a fleet; dock at a station and walk about in it; land, and walk away over the hill. There are seven
peoples, who quarrel without you, and a road between the stars that nobody has used for eleven thousand years.
(procibattle's deepspace, universe, skirmish and outland for the rules, its hifi modules for the models. What's on the
screen, and the controls, are andopy_gui.maker's cosmos_game, cosmos_view and cosmos_menu, which the Game Maker's space
simulations share.) The models are detailed and it's meant for a PC; "Lighter picture" on the title is for the rest.

Begin as a pilot, with a ship and a berth, or as a settler in a town on a planet, and never leave it if you like.

In flight, keys and mouse: the mouse steers, W and S push ahead and back, A and D aside, R up and C down, Q and E roll,
Shift boosts. J is the stride drive, that carries you between worlds; N has the autopilot take you where the course
leads. The left button fires, the right one is the mining beam, G a missile, T picks a target, H held scans, F asks to
dock or land, U gets up from the seat, X turns flight assist off, V is the view, M the map, Tab the pages, Escape the
log. On foot: W A S D and the mouse, Space jumps (held: the jets), Shift runs, E uses, the left button shoots, the
right one cuts and digs (straight down, if you like), Q scans, B builds, X changes guns, L is the torch.
Touch: the left side moves, a drag looks or steers, and the buttons say what they do. A gamepad works all of it.
"""
import random
import zlib

from andopy_gui import awards, controls, gl, imgui, procgen, saves, scene
from andopy_gui.maker import cosmos_game, cosmos_tale
from procibattle import universe

# (the game was called Saltstar Meridian once: its saves and achievements still go by that)
BADGES = awards.Awards("saltstar_meridian", [
    awards.Award("dock", "Harbour Lights", "Dock at a station", icon="harbour"),
    awards.Award("land", "Boots on the Ground", "Land on a world", icon="down"),
    awards.Award("find", "What Was That?", "Find something adrift", icon="luck"),
    awards.Award("lore", "Old Words", "Read one of the old stones", icon="scroll"),
    awards.Award("kills", "Clear Lanes", "See off twenty ships", icon="sword", goal=20),
    awards.Award("jobs", "Reliable", "Do fifteen jobs", icon="quest", goal=15),
    awards.Award("species", "Naturalist", "Put twelve kinds of creature in the book", icon="favourite", goal=12),
    awards.Award("sites", "Off the Path", "Come upon twenty landmarks", icon="trophy", goal=20),
    awards.Award("systems", "Long Way Round", "See ten systems", icon="up", goal=10),
    awards.Award("ship", "A Small Fleet", "Own five ships", icon="chest", goal=5),
    awards.Award("crew", "All Hands", "Have fifty people in your crews", icon="chest", goal=50),
    awards.Award("found", "First Stone", "Build a station of your own", icon="trophy"),
    awards.Award("drawn", "Drawing Board", "Design a hull of your own", icon="scroll"),
    awards.Award("seize", "Under New Management", "Take a station with your marines", icon="chest"),
    awards.Award("storm", "After You, Captain", "Go through the door of a boarding pod yourself", icon="sword"),
    awards.Award("ramp", "An Inside Job", "Board a station from its own hangar, down the Marauder's ramp",
                 icon="shield"),
    awards.Award("pod", "Change of Command", "Go to another ship of yours by pod", icon="luck"),
    awards.Award("ordered", "By Remote", "Have something built where you aren't", icon="scroll"),
    awards.Award("claim", "Finders Keepers", "Claim a ship nobody's in", icon="chest"),
    awards.Award("realm", "Speaking for Somebody", "Found a people of your own", icon="scroll"),
    awards.Award("annex", "This Is Ours", "Make a system yours", icon="trophy"),
    awards.Award("cave", "Down There", "Go into a cave", icon="down"),
    awards.Award("dug", "Rabbit Hole", "Dig until there's a way down", icon="down"),
    awards.Award("tame", "Good With Animals", "Make a creature your own", icon="favourite"),
    awards.Award("mech", "Big Shoes", "Own a mech", icon="shield"),
    awards.Award("steal", "Finders, Drivers", "Take somebody else's mech or tank", icon="luck"),
    awards.Award("drop", "Mind the Crater", "Drop from orbit in a heavy mech", icon="down"),
    awards.Award("edge", "Thin Air", "Take a light mech to the edge of the sky", icon="up"),
    awards.Award("bombard", "Danger Close", "Have your own ship fire on the ground you're standing on", icon="sword"),
    awards.Award("front", "Between Two Fires", "Walk into somebody else's battle", icon="sword"),
    awards.Award("raise", "Site Foreman", "Put up a building with a builder", icon="torch"),
    awards.Award("clue", "It Says Here", "Learn what Genome Corp left behind", icon="scroll"),
    awards.Award("genome", "Nobody Made Another", "Find what Genome Corp lost", icon="shield"),
    awards.Award("karyon", "Somebody Left the Lights Off", "Come on the station Genome Corp lost", icon="quest"),
    awards.Award("module", "Room to Grow", "Build ten modules onto a Genome station", icon="torch", goal=10),
    awards.Award("home", "Make Yourself at Home", "Put something of your own in your apartment", icon="favourite"),
    awards.Award("leapt", "Taking the House", "Take a whole station to another system", icon="up"),
    awards.Award("wake", "It Was Never a Planet", "Wake the world that rings", icon="torch"),
    awards.Award("lance", "One Shot", "Fire the lance", icon="sword", secret=True),
    awards.Award("warp", "Taking the World", "Take a whole world to another system", icon="up", secret=True),
    awards.Award("prometheus", "The Prometheus", "Be given a ship there's only one of", icon="boss", secret=True),
    awards.Award("beat_grey", "Something Older", "See the last of the grey off", icon="trophy", secret=True),
    awards.Award("rebuilt", "Good as New, Nearly", "Bring a wreck back to life in a salvager's dock", icon="torch"),
    awards.Award("bribe", "It Fell Off", "Talk the police out of a pirate's ship", icon="chest"),
    awards.Award("drive", "Off the Road", "Drive the car that came from space", icon="luck"),
    awards.Award("skyshot", "Hard Shot", "Shoot a ship out of the sky from the ground", icon="luck"),
    awards.Award("titan", "Tall Order", "Fall out of orbit inside a colossus", icon="down"),
    awards.Award("base", "Kneel", "Make a base of a fallen colossus", icon="chest"),
    awards.Award("fist", "Bare Hands", "Punch a ship with a mech", icon="sword"),
    awards.Award("armour", "Dressed for It", "Wear power armour", icon="shield"),
    awards.Award("prototype", "One of One", "Have a ship there's only one of", icon="luck"),
    awards.Award("city", "Bright Lights", "See three of the great cities", icon="harbour", goal=3),
    awards.Award("lodging", "Latchkey", "Rent or buy a home in a city", icon="chest"),
    awards.Award("car", "Sunday Driver", "Buy a car", icon="gold"),
    awards.Award("joyride", "It Was Open", "Drive off in somebody else's car", icon="luck"),
    awards.Award("corner", "A Quiet Corner", "See a gang off its corner", icon="sword"),
    awards.Award("friend", "Somebody to Call", "See one of a city's people through their whole story",
                 icon="favourite"),
    awards.Award("shop", "Allow Twelve Hours", "Have something large sent on to a port", icon="quest"),
    awards.Award("augment", "Improvements", "Have something put in you that you weren't born with", icon="torch"),
    awards.Award("chromed", "Eight for Eight", "Fill every place there is for a cybernetic part", icon="luck"),
    awards.Award("borg", "All but the Brain", "Go through with a full conversion", icon="shield"),
    awards.Award("alley", "No Sign, No Questions", "Find a station's back alley surgeon", icon="quest", secret=True),
    awards.Award("rogue", "Industrial Relations", "Stop a robot of your own that's turned on you", icon="sword"),
    awards.Award("impostor", "Nobody We Know", "Stop something that only looked like a person", icon="sword",
                 secret=True),
    awards.Award("raced", "Round and Round", "Finish a race, or a run against the clock", icon="luck"),
    awards.Award("race", "First Past", "Win a race", icon="trophy"),
    awards.Award("flare", "Factor Fifty", "Win a race round a star", icon="torch"),
    awards.Award("grandprix", "Same Machine, Better Hands", "Win a Grand Prix", icon="trophy"),
    awards.Award("work", "Industry", "Own a factory", icon="torch"),
    awards.Award("money", "A Million", "Have a million credits", icon="gold", goal=1000000),
    awards.Award("tale", "The Meridian", "Open the old road", icon="trophy", secret=True)
])
COUNTED = {"kill": "kills", "job": "jobs", "species": "species", "site": "sites"}

view = gl.window("Upon the Endless Sea")
ui = imgui.Renderer(view)
ctl = controls.Controls(view)


def numbered(words):
    """A galaxy's number, of what's been typed: words will do as well."""
    words = words.strip()
    if words.isdecimal():
        return int(words) % 10**9
    return zlib.crc32(words.encode()) % 10**6 if words else random.randrange(1, 10000)


class Game(cosmos_game.Voyage):

    def __init__(self):
        super().__init__(view, ctl, cosmos_tale.MERIDIAN)
        self.slot = saves.Slot("saltstar_meridian")
        self.loader, self.start, self.seed = None, "pilot", str(random.randrange(1, 10000))
        self.light = False
        self.counts = {}

    def did(self, what, n=None):
        if what in COUNTED:
            self.counts = self.u.you.more.setdefault("counts", {})
            self.counts[what] = self.counts.get(what, 0) + 1
            BADGES.best(COUNTED[what], self.counts[what])
        elif what in ("systems", "ship", "money", "crew", "module", "city"):
            BADGES.best(what, n)
        elif what in BADGES.by_id:
            BADGES.unlock(what)

    def save(self):
        if self.committed:
            return  # (gone boarding yourself: what was saved as you left stands, till you're back)
        self.slot.write(self.to_dict(), f"{self.where()}, {self.u.system.name}, "
                        f"{cosmos_game.credits(self.u.you.money)} credits")

    def finished(self, by):
        self.slot.clear()

    def farewell(self, f):
        if imgui.button("To the title", (-1, 42)):
            self.stop_sounds()
            self.state = "title"

    def leaving(self):
        if self.committed:
            imgui.text_wrapped(f"Nothing's saved while you're {'racing' if self.race else 'boarding'}: "
                               "you'd go on from just before it.")
            if imgui.button("Quit to the title", (-1, 40)):
                self.stop_sounds()
                self.state = "title"
            return
        imgui.text_wrapped("The game is saved whenever you dock or land, and now and then between.")
        if imgui.button("Save, and quit to the title", (-1, 40)):
            self.save()
            self.stop_sounds()
            self.state = "title"

    def begin(self, u, start=None):
        self.pic.detail = self.pic.store.detail = self.pic.view.detail = 0.5 if self.light else 1.0
        self.loader = procgen.Loader(self.lay_out(u, start), "Upon the Endless Sea", budget=0.03)
        self.state = "loading"

    # -- each frame

    def title(self, f):
        self.window(f, "Upon the Endless Sea", 480)
        imgui.text_wrapped("Worlds as big as worlds, seven peoples who don't agree, and a road nobody remembers "
                           "building.")
        imgui.spacing()
        if self.slot.asking or not self.slot.exists():
            for name, s in cosmos_tale.MERIDIAN["starts"].items():
                if imgui.radio_button(s["title"], self.start == name):
                    self.start = name
                imgui.same_line()
                imgui.text_disabled("")
            imgui.new_line()
            imgui.text_wrapped(cosmos_tale.MERIDIAN["starts"][self.start]["text"])
            imgui.set_next_item_width(120)
            _, self.seed = imgui.input_text("The galaxy's number", self.seed)
            imgui.same_line()
            if imgui.small_button("Another"):
                self.seed = str(random.randrange(1, 10000))
            imgui.text_disabled("The same number is the same galaxy.")
        pick = saves.menu(self.slot, "Set out")
        if pick == "continue":
            d = self.slot.read()
            if d is not None:
                self.begin(universe.Universe.from_dict(d))
        elif pick == "new":
            self.begin(universe.Universe(numbered(self.seed)), self.start)
        _, self.light = imgui.checkbox("Lighter picture (for a slower machine)", self.light)
        cosmos_game.options(self)
        BADGES.menu()
        imgui.end()

    def draw(self, f):
        dt = min(f.dt, 0.05)
        ctl.update(playing=self.state == "play")
        if self.state == "loading":
            if not self.loader.run():
                self.loader.screen(f, ui, (0.02, 0.03, 0.06, 1))
                ctl.end_frame()
                return
            self.arrive()
            self.save()
        was = self.state
        out = was in ("play", "menu", "read", "slain")
        if out:
            self.frame_begin(dt)
            self.draw_world(f)
        else:
            scene.clear((0.02, 0.03, 0.06, 1))
        ui.new_frame(f)
        if out:
            self.hud(f)
        if was == self.state:  # (a key opens or shuts one page)
            {"title": self.title, "menu": self.menu, "read": self.read, "slain": self.end_page}.get(
                self.state, lambda f: None)(f)
        ui.render()
        ctl.end_frame()


game = Game()
gl.run(view, game.draw)
