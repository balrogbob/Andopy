"""The window with the tools of a builder.Builder: beside the picture on a screen, on your left arm in a headset, and in
the Game Maker.

    p = Panel(builder)
    p.window((left, top, wide, high), size)   # in an ImGui frame; size: how high its letters are, in pixels
    p.window(..., done="Done")                # with a way out: whether it's been pressed
    Panel(builder, more=("House", draw))      # one page more, that's drawn by draw(size, wide)
"""
import numpy as np

from procibattle import hullparts, joinery

from andopy_gui import imgui
from andopy_gui.homes import brought
from andopy_gui.homes import builder as B

PARTS = (("wall", "Wall"), ("floor", "Floor"), ("roof", "Roof"), ("door", "Door"), ("window", "Window"),
         ("stairs", "Stairs"), ("column", "Column"), ("rail", "Rail"))
SHIP = (("chamber", "Room"), ("corridor", "Corridor"), ("airlock", "Airlock"), ("hatch", "Hatch"),
        ("hangar", "Hangar"), ("porthole", "Porthole"),
        ("crawlway", "Crawlway"), ("shaft", "Ladder"), ("lift", "Lift"), ("bulkhead", "Inner wall"),
        ("plating", "Outer wall"), ("window", "Window"), ("helm", "Helm"), ("console", "Console"), ("screen", "Panel"),
        ("seat", "Seat"), ("sleeper", "Sleeper"), ("bunk", "Bunk"), ("locker", "Locker"))
SHAPES = (("box", "Box"), ("ball", "Sphere"), ("can", "Cylinder"), ("pyramid", "Pyramid"), ("wedge", "Wedge"),
          ("prism", "Prism"), ("dome", "Dome"), ("torus", "Ring"), ("tube", "Pipe"))
HOWS = (("add", "Add"), ("cut", "Cut out"), ("join", "Join"), ("common", "Overlap"))
SAID = {"add": "It stands there by itself", "cut": "It's a hole in whatever's there",
        "join": "It's one with what it touches", "common": "Only what's in both is left"}
STUFF = (("paint", "Paint"), ("boards", "Boards"), ("brick", "Brick"), ("blocks", "Stone"), ("concrete", "Plaster"),
         ("tiles", "Tiles"), ("shingles", "Shingles"), ("glass", "Glass"), ("metal", "Metal"), ("cloth", "Cloth"),
         ("plating", "Hull plates"), ("composite", "Composite"), ("grille", "Grating"), ("tread", "Tread"),
         ("hazard", "Hazard stripes"), ("plant", "Leaves"), ("rock", "Rock"), ("shell", "Shell"), ("rubber", "Rubber"),
         ("lit", "Glowing"))
KINDS = {"door": joinery.DOORS, "window": joinery.WINDOWS, "roof": joinery.ROOFS,
         "hatch": hullparts.HATCHES, "porthole": hullparts.PORTS, "hangar": hullparts.HANGARS}
SIZES = {  # some that there's a button for: (its name, its fields)
    "hangar": (("Small ships", dict(size=(18.0, 8.0, 0.6))), ("Medium ships", dict(size=(44.0, 20.0, 0.9))),
               ("Cars, mechs", dict(size=(6.0, 5.0, 0.4)))),
    "porthole": (("Small", dict(size=(0.6, 0.6, 0.3), kind="round")),
                 ("Middling", dict(size=(1.2, 1.2, 0.3), kind="round")),
                 ("Large", dict(size=(2.0, 2.0, 0.3), kind="round")),
                 ("Wide", dict(size=(2.4, 1.1, 0.3), kind="wide")),
                 ("Very wide", dict(size=(5.0, 1.4, 0.3), kind="wide")),
                 ("Glass wall", dict(size=(6.0, 2.3, 0.3), kind="wall"))),
    "chamber": (("Small", dict(size=(6.0, 3.0, 5.0))), ("Hall", dict(size=(16.0, 6.0, 14.0))),
                ("Small hangar", dict(size=(24.0, 11.0, 34.0))), ("Medium hangar", dict(size=(54.0, 24.0, 96.0))))}
NUMBERS = {  # what else can be said of them: (field, its name, from, to)
    "roof": (("over", "Eaves", 0.0, 1.5), ("thick", "Thick", 0.05, 0.5)), "door": (("open", "Opens", -170.0, 170.0),),
    "pyramid": (("sides", "Sides", 3, 16),), "prism": (("sides", "Sides", 3, 16),), "can": (("top", "Top", 0.0, 2.0),),
    "tube": (("thick", "Thick", 0.02, 0.5), ("arc", "Round", 5.0, 360.0)), "torus": (("arc", "Round", 5.0, 360.0),),
    "lift": (("storey", "Floors", 2.5, 8.0),), "stairs": (("steps", "Steps", 2, 30),),
    "rail": (("every", "A bar each", 0.06, 1.0),)}


class Panel:
    """See the module's doc."""

    def __init__(self, builder, more=None):
        self.of, self.more, self.page = builder, more, "Build"
        self._kits, self._kit, self.packs = None, 0, brought.Packs()

    def window(self, at, size, done=None, title="Building"):
        F, C, b = imgui.WindowFlags_, imgui.Cond_, self.of
        imgui.push_font(imgui.get_font(), size / imgui.get_style().font_scale_dpi)
        imgui.set_next_window_pos(at[:2], C.always)
        imgui.set_next_window_size(at[2:], C.always)
        imgui.begin(title + "###builder", None, F.no_collapse | F.no_move | F.no_resize | F.no_saved_settings |
                    F.no_nav | F.no_docking)
        wide = imgui.get_content_region_avail()[0]
        pages = ["Build", "Change", "Colours", "Models"] + ([self.more[0]] if self.more else [])
        if self.page not in pages:
            self.page = pages[0]
        got = self._grid([(p, p) for p in pages], self.page, wide, size, len(pages), 1.9)
        self.page = got or self.page
        if got == "Change":
            b.pick_tool("size")
        imgui.separator()
        if imgui.begin_child("page", (0, -size * (4.4 if done is None else 6.8))):
            w = imgui.get_content_region_avail()[0]
            if self.more and self.page == self.more[0]:
                self.more[1](size, w)
            else:
                getattr(self, "_" + self.page.lower())(size, w)
        imgui.end_child()
        half = (wide - size * 0.4) / 2
        if imgui.button("Undo", (half, size * 2.0)):
            b.undo()
        imgui.same_line(0, size * 0.4)
        if imgui.button("Redo", (half, size * 2.0)):
            b.redo()
        n = len(b.b.steps)
        imgui.text_wrapped(b.words() or f"{b.b.name}: {n} step{'s' if n != 1 else ''}")
        out = done is not None and imgui.button(done, (-1, size * 2.0))
        imgui.end()
        imgui.pop_font()
        return out

    @staticmethod
    def _grid(rows, now, wide, size, along, high=2.0):
        """Buttons to choose one of: the one that's been pressed, or None."""
        out, w = None, (wide - size * 0.25 * (along - 1)) / along
        for i, (key, name, *_) in enumerate(rows):
            if i % along:
                imgui.same_line(0, size * 0.25)
            if key == now:
                imgui.push_style_color(imgui.Col_.button, (0.80, 0.52, 0.20, 1.0))
            if imgui.button(f"{name}##{key}", (w, size * high)):
                out = key
            if key == now:
                imgui.pop_style_color()
        return out

    # ------------------------------------------------------------------ what's put there
    def _build(self, size, wide):
        b = self.of
        got = self._grid(B.TOOLS, b.tool, wide, size, 3)
        if got:
            b.pick_tool(got)
        imgui.text_disabled(next(q[2] for q in B.TOOLS if q[0] == b.tool))
        now = b.kind if b.tool == "put" else None
        self.ship = {"House": False, "Ship": True, None: self.ship}[
            self._grid((("House", "House"), ("Ship", "Ship and base")), "Ship" if self.ship else "House", wide, size, 2,
                       1.8)]
        for rows in (SHIP if self.ship else PARTS, SHAPES):
            got = self._grid(rows, now, wide, size, 3 if rows is SHAPES else 4)
            if got:
                b.pick_kind(got)
            imgui.spacing()
        if b.tool == "put":
            if b.kind in joinery.PRIMITIVES:
                b.how = self._grid(HOWS, b.how, wide, size, 4, 1.8) or b.how
                imgui.text_disabled(SAID[b.how])
            if b.kind not in ("kit", "own"):
                got = self._about(b.kind, b.usual[b.kind], size, wide)
                if got:
                    b.usual[b.kind].update(got)
        self._lines(size, wide)

    def _lines(self, size, wide):
        """The grid, and how far it turns at once."""
        b = self.of
        imgui.align_text_to_frame_padding()
        imgui.text("Grid, cm")
        for g in B.GRIDS:
            imgui.same_line()
            if imgui.radio_button(f"{g * 100:.0f}" if g else "Off", b.grid == g):
                b.grid = g
        imgui.align_text_to_frame_padding()
        imgui.text("Turns")
        for a in B.ANGLES:
            imgui.same_line()
            if imgui.radio_button(f"{a}°", b.angle == a):
                b.angle = a

    def _about(self, name, now, size, wide):
        """What there is to say of a kind of step, as it is now (its fields): {field: what it's to be}."""
        out = {}
        if name in KINDS:
            got = self._grid([(k, k.capitalize()) for k in KINDS[name]], now.get("kind", KINDS[name][0]), wide, size, 4,
                             1.8)
            if got:
                out["kind"] = got
        for word, fields in SIZES.get(name, ()):
            if fields == {k: now.get(k) for k in fields}:
                break
        else:
            word = None
        if name in SIZES:
            got = self._grid([(w, w) for w, _ in SIZES[name]], word, wide, size, 3, 1.8)
            if got:
                out.update(dict(SIZES[name])[got])
                return out
        if "size" in now:
            v, big = list(now["size"]), name in ("chamber", "hangar")
            for i, (word, most) in enumerate((("Wide", 24.0), ("High", 12.0), ("Deep", 24.0))):
                most *= (4.0, 2.0, 4.0)[i] if big else 1.0
                imgui.set_next_item_width(wide * 0.62)
                changed, x = imgui.slider_float(word, v[i], 0.02, most, "%.2f m", imgui.SliderFlags_.logarithmic)
                if changed:
                    v[i] = round(x, 2)
                    out["size"] = tuple(v)
        spec = {q[0]: q[4] for q in joinery.SPEC[name]}
        for field, word, lo, hi in NUMBERS.get(name, ()):
            imgui.set_next_item_width(wide * 0.62)
            x = now.get(field, spec[field])
            if isinstance(lo, int):
                changed, x = imgui.slider_int(word, int(x), lo, hi)
            else:
                changed, x = imgui.slider_float(word, float(x), lo, hi, "%.2f" if hi < 90 else "%.0f°")
            if changed:
                out[field] = x if isinstance(lo, int) else round(x, 2)
        if name == "window":
            p = [int(q) for q in now.get("panes", (2, 2))]
            for i, word in enumerate(("Panes across", "Panes up")):
                imgui.set_next_item_width(wide * 0.62)
                changed, x = imgui.slider_int(word, p[i], 1, 8)
                if changed:
                    p[i] = x
                    out["panes"] = tuple(p)
        return out

    # ------------------------------------------------------------------ what's there
    def _change(self, size, wide):
        b = self.of
        if b.chosen is None or b.chosen >= len(b.b.steps):
            imgui.text_wrapped("Press something in the house, and it can be changed here")
            if b.tool != "size" and imgui.button("Choose something", (-1, size * 2.0)):
                b.pick_tool("size")
            return
        s = b.b.steps[b.chosen]
        imgui.text(B.name_of(s).capitalize())
        got = self._about(s.name, s.fields, size, wide)
        if got:
            b.change(**got)
        if "scale" in s.fields:
            imgui.set_next_item_width(wide * 0.62)
            changed, k = imgui.slider_float("Scale", float(np.mean(s["scale"])), 0.1, 10.0, "%.2f",
                                            imgui.SliderFlags_.logarithmic)
            if changed:
                b.change(scale=(round(k, 2),) * 3)
        if "how" in s.fields:
            got = self._grid(HOWS, s.how, wide, size, 4, 1.8)
            if got:
                b.change(how=got)
        turn = list(s["turn"])
        for i, word in enumerate(("Turned", "Tipped", "Rolled")):
            if i and s.name in B.SET:
                break
            imgui.set_next_item_width(wide * 0.62)
            changed, x = imgui.slider_float(word, turn[i], -180.0, 180.0, "%.0f°")
            if changed:
                turn[i] = round(x / 5.0) * 5.0 if b.grid else round(x, 1)
                b.change(turn=tuple(turn))
        if s.name not in B.SET and s.how == "add":
            is_ = s.label in b.b.props
            got = self._grid(((False, "Stands fast"), (True, "Can be taken")), is_, wide, size, 2, 1.8)
            if got is not None and got != is_:
                b.loose(got)
        by, w = b.grid or 0.05, (wide - size * 0.25 * 2) / 3
        for i, (word, do) in enumerate((("Down", lambda: b.raise_(-by)), ("Up", lambda: b.raise_(by)),
                                        ("Take away", b.remove))):
            if i:
                imgui.same_line(0, size * 0.25)
            if imgui.button(word, (w, size * 2.0)):
                do()
        if b.chosen is not None and s.name in ("wall", "floor", "door", "window", "column", "rail") and \
                imgui.button("Break it up into shapes", (-1, size * 2.0)):
            b.break_up()

    def _colours(self, size, wide):
        b, n = self.of, 6
        looks, w = b.b.colours, (wide - size * 0.25 * 5) / 6
        name = list(looks)[b.colour]
        if b.tool not in ("paint", "put"):
            b.pick_tool("paint")
        if b.kind in joinery.TRIMMED or b.tool == "paint":
            words = ("Outside", "Inside") if b.tool == "put" and b.kind in hullparts.HOLLOW else \
                ("The thing itself", "Its frame")
            got = self._grid(((False, words[0]), (True, words[1])), b.frame, wide, size, 2, 1.8)
            if got is not None:
                b.frame = got
        else:
            b.frame = False
        for i, (k, c) in enumerate(looks.items()):
            if i % n:
                imgui.same_line(0, size * 0.25)
            if k == name:
                imgui.push_style_var(imgui.StyleVar_.frame_border_size, max(2.0, size * 0.16))
                imgui.push_style_color(imgui.Col_.border, (1.0, 0.85, 0.5, 1.0))
            if imgui.color_button(k, (*c[1], 1.0), 0, (w, size * 1.9)):
                b.pick_colour(k)
                b.brush = b.b.number(k)
            if k == name:
                imgui.pop_style_color()
                imgui.pop_style_var()
        if b.tool != "paint" and imgui.button("Paint what's there with it", (-1, size * 1.9)):
            b.brush = b.b.number(name)
            b.pick_tool("paint")
        c = looks[name]
        glow, kinds = c[2] if len(c) > 2 else 0.0, [k for k, _ in STUFF]
        new, i = None, kinds.index(c[0]) if c[0] in kinds else 0
        for sign, by in (("<", -1), (">", 1)):
            if imgui.button(f"{sign}##stuff", (size * 2.2, size * 1.9)):
                k = kinds[(i + by) % len(kinds)]
                new = k, c[1], glow or 2.5 if k == "lit" else 0.0
            imgui.same_line()
        imgui.align_text_to_frame_padding()
        imgui.text(dict(STUFF).get(c[0], c[0].capitalize()))
        rgb = list(c[1])
        for k, word in enumerate(("Red", "Green", "Blue")):
            imgui.set_next_item_width(wide * 0.62)
            changed, v = imgui.slider_float(word, rgb[k], 0.0, 1.0, "%.2f")
            if changed:
                rgb[k] = v
                new = c[0], tuple(rgb), glow
        if glow:
            imgui.set_next_item_width(wide * 0.62)
            changed, v = imgui.slider_float("Glow", glow, 0.1, 10.0, "%.1f")
            if changed:
                new = c[0], c[1], v
        if new is not None:
            b.b.colour(name, *new)
            b.changed = True
        if len(looks) < joinery.MOST_COLOURS and imgui.button("Another colour like it", (-1, size * 1.9)):
            k = len(looks) + 1
            while f"colour {k}" in looks:
                k += 1
            b.b.colour(f"colour {k}", *c)
            b.pick_colour(f"colour {k}")

    def _models(self, size, wide):
        """What came with your own buildings, and procibattle's kits: chairs, lamps, crates."""
        from procibattle import registry
        if self._kits is None:
            self._kits = {}
            for a in registry.assets():
                self._kits.setdefault(a.kit, []).append(a.id)
            self._kit = list(self._kits).index("interiors") if "interiors" in self._kits else 0
        own = {f"From {n}": n for n in self.packs.names}
        kits = [*own, *self._kits]
        if list(own) != self._owns:                      # (a new one is what's looked at)
            new = [i for i, n in enumerate(own) if n not in self._owns]
            self._kit = new[0] if new and self._seen else self._kit + len(own) - len(self._owns)
            self._owns, self._seen = list(own), True
        if not kits:
            return imgui.text("There are none")
        for sign, by in (("<", -1), (">", 1)):
            if imgui.button(f"{sign}##kit", (size * 2.2, size * 1.9)):
                self._kit = (self._kit + by) % len(kits)
            imgui.same_line()
        kit = kits[self._kit % len(kits)]
        imgui.align_text_to_frame_padding()
        imgui.text(kit.replace("_", " ").capitalize())
        if kit in own:
            return self._own(own[kit], size)
        rows = [(n, n.split("/", 1)[-1].replace("_", " ")) for n in self._kits[kit]]
        if imgui.begin_child("kit", (0, 0)):
            b = self.of
            got = self._grid(rows, b.asset if b.tool == "put" and b.kind == "kit" else None,
                             imgui.get_content_region_avail()[0], size, 2)
            if got:
                try:
                    joinery._kit(got)
                    b.pick_kind("kit", got)
                except Exception as e:  # noqa: BLE001  (not every asset is a model)
                    b.say(f"{got}: {e}")
        imgui.end_child()

    _owns, _seen = [], False
    ship = False                                         # whether it's a ship's parts that are offered

    def _own(self, pack, size):
        """The things of one of your own packs."""
        if imgui.begin_child("own", (0, 0)):
            b = self.of
            rows = self.packs.things(pack)
            got = self._grid([(n, n.capitalize()) for n, _ in rows],
                             self._last if b.tool == "put" and b.kind == "own" else None,
                             imgui.get_content_region_avail()[0], size, 2)
            if got:
                try:
                    b.pick_own(got, self.packs.open(pack, got), dict(rows)[got])
                    self._last = got
                except Exception as e:  # noqa: BLE001  (it's a program of the player's own)
                    b.say(f"{got}: {e}")
        imgui.end_child()

    _last = None
