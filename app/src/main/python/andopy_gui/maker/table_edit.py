"""The editor's card and board game side (mode "table"): the Game tab's fields, the Tables tab (each table's kind,
its game and rules, who plays) and, on the right, the chosen table:

    a board    paint it: pieces of either side, holes and squares to reach; look at a piece to see where it may go.
               Painting one of the ready-made games makes it your own, with every rule to change: what each piece is
               called, looks like and does.
    a track    tap a space to choose what it does; or lay the path out, a cell at a time.
    patience   the cards as they'd be dealt, and a deal that's known to come out if you ask for one.
    a duel     every card of the game: tap one to change it, and to say how many are in each deck or whether it's
               the prize.

Play here plays the chosen table.
"""

import json

from andopy_gui import imgui
from andopy_gui.maker import project as proj
from andopy_gui.maker import stages_edit, table, table_play
from andopy_gui.maker.stages_edit import col, combo
from procibattle import cardduel as D
from procibattle import icons
from procibattle import patience as P
from procibattle import tablegames as T

ACROSS = 6          # cards side by side in the duel's view
RANGES = ("as far as it's clear", "one", "two", "three", "four", "five", "six")
TAKE_NAMES = {"yes": "may take there", "never": "never takes", "only": "only to take", "jump": "jumps and takes"}
ENDS = {"lose": "loses", "draw": "draws"}


class Designer(stages_edit.Canvas):
    """The editor's card and board game side (see the module doc)."""

    PART, STAGES, DEFAULTS = "table", "tables", proj.DEFAULTS_TABLE_TABLE
    KIND, TAB = "table", "Tables"
    SCRIPT = '''"""This game's hooks: the game is a maker.table_play.Tables, game.table the table being
played, and game.table.g its rules."""


def on_table(game, table):
    game.say(f"{table['name']}. Your move.")


def on_take(game, player, piece):
    if player == 1:
        game.flags["taken"] = game.flags.get("taken", 0) + 1


def on_table_won(game, stars):
    game.flags["won"] = game.flags.get("won", 0) + 1
'''

    def __init__(self, editor):
        super().__init__(editor)
        self.work = stages_edit.Worker(400)             # pictures, made off the window's thread
        self.deals = stages_edit.Worker()               # the search for a deal, which needn't wait for them
        self.tex, self.undrawn = {}, ""          # undrawn: why the view couldn't be, if it couldn't
        self._reset()

    def _reset(self):
        self.brush, self.player, self.letter = "look", 1, None
        self.looked, self.space, self.card = None, None, None
        self.laying, self._why, self.search = False, ("", ""), None
        self.asked = None                               # the deal from which a winnable one is being looked for

    def settings(self):
        return table.settings(self.ed.project)

    def chosen(self):
        super().chosen()
        self._reset()

    def picture(self, key, make):
        """A picture as a texture, or None while it's being made."""
        if key not in self.tex:
            img = self.work.ask(key, make)
            if img is None:
                return None
            self.tex[key] = table_play.Tex(img)
        return self.tex[key]

    def wrong(self):
        """What's wrong with the chosen table, or "" (worked out when it changes)."""
        spec = self.spec
        now = json.dumps([spec[spec["kind"]], spec["kind"], spec["seed"], self.st["cards"], self.st["deck"]],
                         default=str)
        if self._why[0] != now:
            why = table.check(self.st, spec) or next(iter(table.check_cards(self.st) if spec["kind"] == "duel" else ()),
                                                     "")
            self._why = (now, why)
        return self._why[1]

    # ------------------------------------------------------------------ the view
    def draw(self, f):
        spec = self.spec
        dl = imgui.get_background_draw_list()
        dl.add_rect_filled((self.ed.panel_w, 0), (f.width, f.height), col(*table_play.CLOTH[table.look_of(spec)]))
        try:
            getattr(self, "_draw_" + spec["kind"])(dl, f, spec)
            self.undrawn = ""
        except (ValueError, KeyError, IndexError, TypeError) as e:
            self.undrawn = f"{type(e).__name__}: {e}"

    def _fit(self, f, w, h, margin=0.86):
        if self.scale is None:
            self.fit(f, 0, 0, w, h, margin)
            self.centre[1] -= f.height * 0.04 / self.scale      # clear of the window at the top

    def _draw_board(self, dl, f, spec):
        rules, look = table.board_rules(spec), table.look_of(spec)
        cols, rows = int(rules["cols"]), int(rules["rows"])
        self._fit(f, cols, rows)
        key = ("board", look, json.dumps([rules["rules"], cols, rows, rules["holes"], rules["marks"], rules["flip"],
                                          rules["gravity"], rules["line"], rules["setup"], rules["check"]]))
        s = self.scale
        a, b = self.px(f, 0, 0), self.px(f, cols, rows)
        cell = 48
        if key not in self.tex:                 # (quick to make, so it's here at once)
            img, margin = table.board_image(rules, look, cell)
            self.tex = {k: v for k, v in self.tex.items() if k[0] != "board"}
            self.tex[key] = table_play.Tex(img)
            self.tex[key].margin = margin
        tex = self.tex[key]
        m = tex.margin * s / cell
        tex.draw(dl, (a[0] - m, a[1] - m), (b[0] + m, b[1] + m))
        if rules["rules"] == "move":
            for r, line in enumerate(rules["setup"]):
                for c, ch in enumerate(line[:cols]):
                    p = rules["pieces"].get(ch.upper())
                    if p is not None:
                        x, y = self.px(f, c + 0.5, r + 0.5)
                        self._piece(dl, p.get("art") or ("crowned" if p.get("royal") else "man"), ch.upper(),
                                    1 if ch.isupper() else 2, x, y, s, look)
        if self.brush == "look" and self.looked is not None and rules["rules"] == "move":
            self._draw_moves(dl, f, rules)

    def _piece(self, dl, art, letter, player, x, y, s, look):
        tint = table.badge(art, player)
        if tint:
            dl.add_circle_filled((x, y), s * 0.44, col(*tint, 0.85))
        tex = self.picture(("piece", art, player, look), lambda: table.kept_piece(art, player, look))
        if tex is None:
            c = table.TINTS[table.COLOURS[player - 1]]
            dl.add_circle_filled((x, y), s * 0.36, col(*c))
            table_play._text(dl, x, y, letter, s * 0.4)
            return
        k = s * (0.86 if table.is_flat(art) else 0.98) / max(tex.w, tex.h)
        w, h = tex.w * k, tex.h * k
        foot = y + (h / 2 if table.is_flat(art) else s * 0.42)
        tex.draw(dl, (x - w / 2, foot - h), (x + w / 2, foot))

    def _draw_moves(self, dl, f, rules):
        """Where the piece looked at may go at the start of the game."""
        g = T.BoardGame(rules)
        c, r = self.looked
        if not (0 <= c < g.cols and 0 <= r < g.rows) or not g.piece(g.cell(c, r)):
            return
        d = g.to_dict()
        d["turn"] = g.piece(g.cell(c, r))[0]
        g = T.BoardGame.from_dict(rules, d)
        x, y = self.px(f, c, r)
        dl.add_rect((x, y), (x + self.scale, y + self.scale), col(1, 0.85, 0.2), 0, thickness=3)
        for m in g.moves():
            if m.src == g.cell(c, r):
                x, y = self.px(f, m.dst % g.cols + 0.5, m.dst // g.cols + 0.5)
                dl.add_circle_filled((x, y), self.scale * 0.15, col(1, 0.35, 0.25) if m.taken else col(0.3, 0.9, 0.4))

    def _draw_track(self, dl, f, spec):
        rules = table.track_rules(spec)
        cols, rows = self._grid(spec, rules)
        self._fit(f, cols, rows)
        s = self.scale
        if self.laying:
            for c in range(cols + 1):
                dl.add_line(self.px(f, c, 0), self.px(f, c, rows), col(1, 1, 1, 0.18))
            for r in range(rows + 1):
                dl.add_line(self.px(f, 0, r), self.px(f, cols, r), col(1, 1, 1, 0.18))
        if len(rules["path"]) > 1:
            table_play.draw_track(dl, rules, lambda k: self.px(f, rules["path"][k][0] + 0.5, rules["path"][k][1] + 0.5),
                                  s, table.look_of(spec), None if self.laying else self.space)
        elif rules["path"]:
            x, y = self.px(f, *rules["path"][0])
            dl.add_rect_filled((x + 4, y + 4), (x + s - 4, y + s - 4), col(0.98, 0.85, 0.35), 5)

    def _grid(self, spec, rules):
        """The grid a track is laid out on: its own size, or enough for the path."""
        part = spec["track"]
        cols = max([int(part.get("cols", 8))] + [int(c) + 1 for c, _ in rules["path"]])
        rows = max([int(part.get("rows", 5))] + [int(r) + 1 for _, r in rules["path"]])
        return cols, rows

    def _draw_patience(self, dl, f, spec):
        rules = table.patience_rules(spec)
        key = json.dumps([rules, spec["seed"]])
        if self.search is None or self.search[0] != key:
            self.search = (key, P.Patience(rules, int(spec["seed"]) or 1))
        g, n = self.search[1], len(rules["deal"])
        tall = max(max((len(p) for p in g.piles), default=1) * 0.32 + 1.2, 3.0)
        self._fit(f, n * 1.1, tall + 1.7)
        style = self.st["suits"]
        x = 0.0
        for k in range(int(rules["cells"])):
            self._card(dl, f, x, 0.0, "", None)
            x += 1.1
        if g.stock:
            self._card(dl, f, x, 0.0, f"{len(g.stock)} left", (0.35, 0.2, 0.25))
        for k in range(g.homes):
            self._card(dl, f, (n - g.homes + k) * 1.1, 0.0, "home", None)
        for i, pile in enumerate(g.piles):
            for k, (c, up) in enumerate(pile):
                name = c.name(style)
                self._card(dl, f, i * 1.1, 1.7 + k * 0.32, name[:-1] if up else "", (0.97, 0.95, 0.9) if up else
                           (0.35, 0.2, 0.25), c if up else None)

    def _card(self, dl, f, x, y, text, colour, card=None):
        a, b, s = self.px(f, x, y), self.px(f, x + 1.0, y + 1.4), self.scale
        if colour is None:
            dl.add_rect(a, b, col(1, 1, 1, 0.35), s * 0.07, thickness=1.5)
            table_play._text(dl, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2, text, s * 0.2, col(1, 1, 1, 0.5), shade=False)
            return
        dl.add_rect_filled(a, b, col(*colour), s * 0.07)
        dl.add_rect(a, b, col(0, 0, 0, 0.5), s * 0.07)
        if card is None:
            table_play._text(dl, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2, text, s * 0.2, shade=False)
            return
        ink = (col(0.12, 0.12, 0.14), col(0.78, 0.12, 0.12), col(0.85, 0.42, 0.05), col(0.1, 0.4, 0.2))[card.suit]
        table_play._text(dl, a[0] + s * 0.2, a[1] + s * 0.16, text, s * 0.27, ink, shade=False)
        _suit(dl, a[0] + s * 0.52, a[1] + s * 0.16, s * 0.1, card.suit, ink)

    def _draw_duel(self, dl, f, spec):
        lib = table.library(self.st)
        called = table.names(lib)
        rows = -(-len(lib) // ACROSS)
        self._fit(f, ACROSS * 1.12, max(2, rows) * 1.68, 0.92)
        part = spec["duel"]
        mine, theirs = part.get("deck") or table.start_deck(self.st), table.foe_deck(self.st, spec)
        for i, (k, c) in enumerate(lib.items()):
            x, y = self.px(f, i % ACROSS * 1.12 + 0.56, i // ACROSS * 1.68 + 0.74)
            if not -self.scale < y < f.height + self.scale:
                continue
            w = self.scale
            tex = None if table.art_wrong(c["art"] or "") else self.picture(
                ("card", k, c["art"], c["kind"], c["seed"]), lambda c=c: table.kept_card(c))
            if k == self.card:
                dl.add_rect_filled((x - w / 2 - 5, y - w * 0.7 - 5), (x + w / 2 + 5, y + w * 0.7 + 5),
                                   col(1, 0.85, 0.25), 8)
            if tex is None:
                dl.add_rect_filled((x - w / 2, y - w * 0.7), (x + w / 2, y + w * 0.7), col(0.2, 0.2, 0.22), 6)
                table_play._text(dl, x, y, called[k], w * 0.1)
            else:
                table_play.draw_card(dl, c, tex, x, y, w, called)
            text = [f"{who} {deck[k]}" for who, deck in (("you", mine), ("foe", theirs)) if deck.get(k)]
            text += ["prize"] * (k in (part.get("prize") or []))
            table_play._text(dl, x, y + w * 0.78, "  ".join(text) or "-", w * 0.1, col(1, 0.95, 0.8))

    def overlay(self, f):
        self._begin_overlay(f)
        self.error = self.wrong() or self.undrawn
        getattr(self, "_over_" + self.spec["kind"])(self.spec)
        if self.error:
            imgui.push_text_wrap_pos(330 * self.ed.pad.scale)
            imgui.text_colored((1, 0.6, 0.5, 1), self.error)
            imgui.pop_text_wrap_pos()
        imgui.end()

    def _over_board(self, spec):
        rules = table.board_rules(spec)
        if rules["rules"] == "place":
            self.brush = "hole" if self.brush != "look" else "look"
            self.brush = self._choices(("look", "hole"), {"look": "Look", "hole": "Hole"}, self.brush, 5)
            return
        letters = list(rules["pieces"])
        if self.letter not in letters:
            self.letter = letters[0] if letters else None
        names = {"look": "Look", "piece": "Piece", "clear": "Clear", "hole": "Hole", "mark": "Reach"}
        self.brush = self._choices(tuple(names), names, self.brush, 5)
        if self.brush == "piece" and letters:
            self.player = self._choices((1, 2), {1: "yours", 2: "theirs"}, self.player, 2)
            imgui.set_next_item_width(180 * self.ed.pad.scale)
            _, self.letter = combo("##letter", self.letter, letters,
                                   [f"{k}  {rules['pieces'][k].get('name', '')}" for k in letters])
        elif self.brush == "look":
            imgui.text_disabled("Tap a piece to see where it may go.")

    def _over_track(self, spec):
        rules = table.track_rules(spec)
        changed, self.laying = imgui.checkbox("Lay out the path", self.laying)
        if changed and self.laying:
            table.own_track(spec)
        if self.laying:
            imgui.text_disabled("Tap cells to go on from the end; tap the end to take it off.")
            if imgui.button("Start again"):
                spec["track"].update(path=[], spaces={})
            return
        if self.space is None or self.space >= len(rules["path"]):
            imgui.text_disabled("Tap a space to say what it does.")
            return
        k, n = self.space, len(rules["path"])
        imgui.text(f"Space {k + 1} of {n}" + (": the start" if k == 0 else ": home" if k == n - 1 else ""))
        if k in (0, n - 1):
            return
        sp = dict(rules["spaces"].get(str(k)) or {})
        was = dict(sp)
        w = 190 * self.ed.pad.scale
        self._space_fields(sp, w, n)
        if sp != was:
            part = table.own_track(spec)
            part["spaces"] = dict(part["spaces"])
            if sp.get("do") or sp.get("text"):
                part["spaces"][str(k)] = sp
            else:
                part["spaces"].pop(str(k), None)

    def _space_fields(self, sp, w, n, cards=False):
        """What a space, or a card drawn on one, does (changes sp)."""
        options = [""] + [k for k in T.SPACES if not cards or k not in ("card", "safe")]
        imgui.set_next_item_width(w)
        changed, do = combo("##does", sp.get("do") or "", options, ["Nothing"] + [T.SPACES[k][0] for k in options[1:]])
        if changed:
            sp["do"] = do
            sp.pop("n", None)
            if do and T.SPACES[do][1]:
                sp["n"] = 3 if do != "to" else n // 2
        if do and T.SPACES[do][1]:
            imgui.set_next_item_width(w)
            at = 1 if do == "to" else 0         # spaces are counted from 1 on the board
            changed, v = imgui.input_int("to space" if at else "spaces", int(sp.get("n", 0)) + at)
            if changed:
                sp["n"] = min(n - 1, max(1 - at, v - at))
        imgui.set_next_item_width(w)
        changed, text = imgui.input_text("words", sp.get("text", ""))
        if changed:
            sp["text"] = text

    def _over_patience(self, spec):
        imgui.text(f"{sum(table.patience_rules(spec)['deal'])} cards dealt, "
                   + (f"deal {spec['seed']}" if spec["seed"] else "another deal each time"))

    def _over_duel(self, spec):
        mine = sum((spec["duel"].get("deck") or table.start_deck(self.st)).values())
        imgui.text(f"You: {mine} cards. {spec['foe'] or 'The computer'}: "
                   f"{sum(table.foe_deck(self.st, spec).values())}.")
        if imgui.button("New card"):
            self.new_card()
        if self.card is not None:
            imgui.same_line()
            if imgui.button("Copy it"):
                self.new_card(self.card)
            imgui.same_line()
            if imgui.button("Take it out"):
                self.remove_card(self.card)
        else:
            imgui.same_line()
            imgui.text_disabled("Tap a card to change it.")

    # ------------------------------------------------------------------ touch
    def press(self, x, y):
        if self.spec["kind"] == "board" and self.brush != "look":
            return self.paint(x, y)
        return False

    def drag(self, x, y):
        if self.brush in ("piece", "clear"):
            self.paint(x, y)

    def release(self, x, y, tap):
        if self.held or not tap:
            return
        spec = self.spec
        c, r = int(x // 1), int(y // 1)
        if spec["kind"] == "board":
            self.looked = (c, r)
        elif spec["kind"] == "track":
            path = [list(p) for p in table.track_rules(spec)["path"]]
            if self.laying:
                self.lay(c, r)
            else:
                self.space = path.index([c, r]) if [c, r] in path else None
        elif spec["kind"] == "duel":
            i = int(y // 1.68) * ACROSS + int(x // 1.12)
            keys = list(table.library(self.st))
            self.card = keys[i] if 0 <= x < ACROSS * 1.12 and 0 <= i < len(keys) else None

    def paint(self, x, y):
        """Puts what the brush has on the cell there. True if there is one."""
        spec, c, r = self.spec, int(x // 1), int(y // 1)
        rules = table.board_rules(spec)
        cols, rows = int(rules["cols"]), int(rules["rows"])
        if not (0 <= c < cols and 0 <= r < rows):
            return False
        if self.brush == "piece" and self.letter is None:
            return True
        part = self.own(spec)
        holes = [h for h in part["holes"] if h != [c, r]]
        if self.brush in ("hole", "mark"):
            key = "holes" if self.brush == "hole" else "marks"
            part[key] = [h for h in part[key] if h != [c, r]] if [c, r] in part[key] else part[key] + [[c, r]]
            if self.brush == "mark" and part["marks"]:
                part["goal"] = "reach"
            if self.brush == "mark" or part["rules"] == "place":
                return True
        rows_ = [list(line) for line in self._setup(part)]
        ch = "."
        if self.brush == "piece":
            ch = self.letter if self.player == 1 else self.letter.lower()
            part["holes"] = holes
        elif self.brush == "clear":
            part["holes"] = holes
        rows_[r][c] = ch
        part["setup"] = ["".join(line) for line in rows_]
        return True

    @staticmethod
    def _setup(part):
        """A board's setup, as many rows and columns as the board has."""
        cols, rows = int(part["cols"]), int(part["rows"])
        lines = [str(line).replace("#", ".")[:cols].ljust(cols, ".") for line in part["setup"][:rows]]
        return lines + ["." * cols] * (rows - len(lines))

    def own(self, spec):
        """The table's board, written out to be changed by hand."""
        if spec["board"].get("game") != "own" or "setup" not in spec["board"] or "holes" not in spec["board"]:
            old = table.board_rules(spec)["setup"]
            part = table.own_board(spec)
            for r, line in enumerate(old):              # holes drawn in the setup become holes of the list
                part["holes"] += [[c, r] for c, ch in enumerate(line) if ch == "#" and [c, r] not in part["holes"]]
            self.ed.say("This board is your own now: every rule can be changed.", 4.0)
        return spec["board"]

    def lay(self, c, r):
        """A tap on the grid while laying out a path: on from the end to a cell beside it, or the end taken off."""
        part = table.own_track(self.spec)
        cols, rows = self._grid(self.spec, part)
        path = [list(p) for p in part["path"]]
        if path and path[-1] == [c, r]:
            path.pop()
            part["spaces"] = {k: v for k, v in part["spaces"].items() if int(k) < len(path) - 1}
        elif not (0 <= c < cols and 0 <= r < rows) or [c, r] in path:
            return
        elif path and max(abs(path[-1][0] - c), abs(path[-1][1] - r)) > 1:
            self.ed.say("The path goes on to a cell beside its end.", 3.0)
            return
        else:
            path.append([c, r])
        part["path"] = path

    # ------------------------------------------------------------------ cards
    def own_cards(self):
        """The project's own list of cards (a copy of the starter set, the first time)."""
        st = self.st
        if not st["cards"]:
            st["deck"] = table.start_deck(st)
            st["cards"] = [dict(D.card(**c)) for c in table.STARTER]
        return st["cards"]

    def card_dict(self, k):
        """A card's own dict in the project, everything filled in, to be changed."""
        cs = self.own_cards()
        i = next(i for i, c in enumerate(cs) if c["id"] == k)
        full = D.card(**cs[i])
        cs[i].update({a: b for a, b in full.items() if a not in cs[i]})
        return cs[i]

    def new_card(self, like=None):
        cs = self.own_cards()
        used = {c["id"] for c in cs}
        k = next(f"card{i}" for i in range(1, 9999) if f"card{i}" not in used)
        made = json.loads(json.dumps(self.card_dict(like))) if like else D.card(name="New Card", cost=2, attack=2,
                                                                                health=2, art="")
        made.update(id=k, name=made["name"] + (" (copy)" if like else ""), seed=len(cs) + 1)
        cs.append(made)
        self.card = k

    def remove_card(self, k):
        """Takes a card out of the game, and out of every deck and prize."""
        cs = self.own_cards()
        if len(cs) < 2:
            return
        cs[:] = [c for c in cs if c["id"] != k]
        for c in cs:
            c["effects"] = [e for e in c.get("effects") or [] if e.get("card") != k]
        for deck in [self.st["deck"], self.st["spare"]] + [m["duel"].get(d) or {} for m in self.st["tables"]
                                                           for d in ("deck", "foe_deck")]:
            deck.pop(k, None)
        for m in self.st["tables"]:
            if k in (m["duel"].get("prize") or []):
                m["duel"]["prize"] = [p for p in m["duel"]["prize"] if p != k]
        self.card = None

    # ------------------------------------------------------------------ the panel
    def game_fields(self):
        _ = self.spec
        st = self.st
        imgui.separator_text("Cards and board games")
        _, st["unlock"] = imgui.checkbox("Each table opens the next", bool(st["unlock"]))
        _, st["suits"] = combo("Patience cards", st["suits"], ("classic", "fable"),
                               ["spades, hearts...", "leaves, moons, suns, crowns"])
        _, st["back"] = imgui.input_int("Backs' seed", int(st["back"]))
        _, st["build"] = imgui.checkbox("Players choose their duel deck", bool(st["build"]))
        if st["build"]:
            _, st["deck_size"] = imgui.slider_int("Fewest cards", int(st["deck_size"]), 5, 40)
        self._words()

    def stage_fields(self, spec):
        changed, kind = combo("Kind", spec["kind"], table.KINDS, [table.KIND_NAMES[k] for k in table.KINDS])
        if changed:
            spec["kind"] = kind
            self.chosen()
        getattr(self, "_fields_" + spec["kind"])(spec)
        imgui.separator_text("The table")
        _, spec["look"] = combo("Look", spec["look"], table.LOOKS)
        if spec["kind"] in ("board", "track"):
            _, spec["rival"] = combo("Against", spec["rival"], table.RIVALS, ["the computer", "a friend beside you"])
        if spec["kind"] != "patience" and (spec["rival"] == "computer" or spec["kind"] == "duel"):
            _, spec["foe"] = imgui.input_text("Rival's name", spec["foe"])
            if spec["kind"] != "track":
                _, spec["skill"] = combo("Skill", spec["skill"], table.SKILLS)
                _, spec["first"] = imgui.checkbox("The player begins", bool(spec["first"]))
        if spec["kind"] in ("board", "patience"):
            _, spec["undo"] = imgui.checkbox("Moves may be undone", bool(spec["undo"]))
        _, spec["intro"] = imgui.input_text("Opening words", spec["intro"])

    def _set(self, part, key, value, label, low, high):
        """A whole number of a part: a slider that writes it down only when it's changed."""
        changed, v = imgui.slider_int(label, int(value), low, high)
        if changed:
            part[key] = v
        return changed

    def _tick(self, part, key, value, label):
        changed, v = imgui.checkbox(label, bool(value))
        if changed:
            part[key] = v

    # ---- a board
    def _fields_board(self, spec):
        part = spec["board"]
        games = tuple(T.RULES) + ("own",)
        now = part.get("game", "draughts")
        changed, game = combo("Game", now, games, [T.RULE_NAMES[k] for k in T.RULES] + ["your own"])
        if changed and game != now:
            if game == "own":
                self.own(spec)
            else:
                spec["board"] = {"game": game}
                self.chosen()
            return
        if now != "own":
            imgui.text_disabled("Paint on it, or:")
            if imgui.button("Change the rules by hand"):
                self.own(spec)
            return
        self.own(spec)
        r = spec["board"]
        changed, v = combo("Players", r["rules"], ("move", "place"), ["move pieces", "put stones down"])
        if changed:
            r["rules"] = v
            if v == "place" and not r["line"]:
                r["line"] = 4
            if v == "move" and not r["pieces"]:
                r["pieces"] = {"M": {"name": "Man", "art": "man", "steps": [{"dirs": "forward", "range": 1,
                                                                            "take": "yes"}]}}
                r["setup"] = ["m" * r["cols"]] + ["." * r["cols"]] * (r["rows"] - 2) + ["M" * r["cols"]]
        a = self._set(r, "cols", r["cols"], "Columns", 3, 14)
        b = self._set(r, "rows", r["rows"], "Rows", 3, 14)
        if a or b:
            r["setup"] = self._setup(r)
            for key in ("holes", "marks"):
                r[key] = [h for h in r[key] if h[0] < r["cols"] and h[1] < r["rows"]]
            self.scale = None
        if r["rules"] == "place":
            self._set(r, "line", r["line"], "In a row wins", 0, 8)
            self._tick(r, "flip", r["flip"], "Stones caught between turn over")
            self._tick(r, "gravity", r["gravity"], "Stones fall to the bottom")
            return
        _, r["goal"] = combo("To win", r["goal"], T.GOALS, ["take them all, or the king", "reach the far side"])
        if r["goal"] == "reach" and r["marks"]:
            imgui.text_disabled("(the ringed squares, not the far side)")
        self._tick(r, "forced", r["forced"], "Taking is compulsory")
        self._tick(r, "chain", r["chain"], "Jumps go on into others")
        self._tick(r, "sandwich", r["sandwich"], "Caught between two is taken")
        self._tick(r, "check", r["check"], "Kings can't be left in check")
        _, r["stuck"] = combo("Who can't move", r["stuck"], tuple(ENDS), list(ENDS.values()))
        self._piece_fields(r)

    def _piece_fields(self, r):
        letters = list(r["pieces"])
        imgui.separator_text("The pieces")
        if letters:
            if self.letter not in letters:
                self.letter = letters[0]
            _, self.letter = combo("Piece", self.letter, letters,
                                   [f"{k}  {r['pieces'][k].get('name', '')}" for k in letters])
        if imgui.button("New piece"):
            k = next((c for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" if c not in letters), None)
            if k:
                r["pieces"][k] = {"name": f"Piece {k}", "art": "pawn",
                                  "steps": [{"dirs": "all", "range": 1, "take": "yes"}]}
                self.letter = k
        if not letters:
            return
        imgui.same_line()
        if imgui.button("Remove it") and len(letters) > 1:
            del r["pieces"][self.letter]
            for p in r["pieces"].values():
                if p.get("promote") == self.letter:
                    del p["promote"]
            r["setup"] = [line.replace(self.letter, ".").replace(self.letter.lower(), ".") for line in r["setup"]]
            return
        p = r["pieces"][self.letter]
        _, p["name"] = imgui.input_text("Its name", p.get("name", ""))
        p["art"] = self._art_field(p.get("art") or ("crowned" if p.get("royal") else "man"), table.PIECES)
        self._tick(p, "royal", p.get("royal", False), "Lose it and lose the game")
        others = [""] + [k for k in r["pieces"] if k != self.letter]
        changed, v = combo("Far row makes it", p.get("promote") or "", others,
                           ["nothing new"] + [r["pieces"][k].get("name", k) for k in others[1:]])
        if changed:
            p["promote"] = v
            if not v:
                del p["promote"]
        for i, s in enumerate(list(p["steps"])):
            imgui.push_id(i)
            own = not isinstance(s["dirs"], str)
            options = tuple(T.DIRS) + ("own",)
            changed, d = combo("Goes", "own" if own else s["dirs"], options,
                               [k.replace("_", " ") for k in T.DIRS] + ["your own leap"])
            if changed:
                s["dirs"] = [[1, 2], [-1, 2]] if d == "own" else d
            if d == "own" and not isinstance(s["dirs"], str):
                text = ", ".join(f"{a} {b}" for a, b in s["dirs"])
                changed, text = imgui.input_text("right forward", text)
                got = _leaps(text) if changed else None
                if got:
                    s["dirs"] = got
            reach = min(int(s.get("range", 1)), len(RANGES) - 1)
            changed, v = combo("How far", reach, range(len(RANGES)), RANGES)
            if changed:
                s["range"] = v
            changed, v = combo("And", s.get("take", "yes"), T.TAKES, [TAKE_NAMES[k] for k in T.TAKES])
            if changed:
                s["take"] = v
            if len(p["steps"]) > 1 and imgui.button("Forget this way"):
                p["steps"].remove(s)
            imgui.separator()
            imgui.pop_id()
        if imgui.button("Another way to go"):
            p["steps"].append({"dirs": "diagonal", "range": 1, "take": "yes"})

    def _art_field(self, art, pieces=()):
        """An art's name (see maker/table.py): chosen from a list, or typed. Returns it."""
        made = list(pieces) + [""] * (not pieces) + ["icon:" + k for k in sorted(icons.ICONS)] * (not pieces)
        own = art not in made
        options = made + [art if own else "characters/fantasy:guard"]
        names = [k.replace("icon:", "") or "an emblem" for k in made] + ["a model"]
        _, art = combo("Looks like", art, options, names)
        if art == options[-1]:
            _, art = imgui.input_text("Model", art)
            why = table.art_wrong(art)
            if why:
                imgui.text_colored((1, 0.6, 0.5, 1), why[:80])
        return art

    # ---- a track
    def _fields_track(self, spec):
        part, own = spec["track"], spec["track"].get("path") is not None
        rules = table.track_rules(spec) if not self.laying else dict(T.DEFAULTS_TRACK, **part)
        if own or self.laying:
            if imgui.button("Forget the layout by hand"):
                for k in ("path", "spaces", "cards"):
                    part.pop(k, None)
                self.laying = False
                self.chosen()
        else:
            changed, spec["seed"] = imgui.input_int("Seed", int(spec["seed"]))
            changed, v = combo("Shape", part.get("shape", "winding"), table.SHAPES, ["winding", "round the edge"])
            if changed:
                part["shape"] = v
            if (self._set(part, "cols", part.get("cols", 8), "Columns", 4, 14)
                    | self._set(part, "rows", part.get("rows", 5), "Rows", 3, 9)):
                self.scale = None
        self._set(part, "players", rules["players"], "Players", 2, 4)
        self._set(part, "tokens", rules["tokens"], "Tokens each", 1, 4)
        self._set(part, "dice", rules["dice"], "Dice", 1, 3)
        self._set(part, "sides", rules["sides"], "Sides", 2, 20)
        self._set(part, "enter", rules["enter"], "Throw to start", 0, 20)
        self._tick(part, "exact", rules["exact"], "Home by the exact number")
        self._tick(part, "knock", rules["knock"], "Landing on somebody sends them back")
        imgui.separator_text("The cards drawn")
        for i, c in enumerate(list(rules["cards"])):
            imgui.push_id(f"c{i}")
            new = dict(c)
            self._space_fields(new, 0.6 * self.ed.panel_w, len(rules["path"]) or 10, cards=True)
            gone = imgui.button("Take it out")
            imgui.separator()
            imgui.pop_id()
            if new != c or gone:
                part = part if self.laying else table.own_track(spec)
                part["cards"] = [dict(x) for x in part["cards"]]
                part["cards"][i:i + 1] = [] if gone else [new]
                break
        if imgui.button("Another card"):
            part = part if self.laying else table.own_track(spec)
            part["cards"] = list(part.get("cards") or []) + [{"text": "Good news", "do": "on", "n": 2}]

    # ---- patience
    def _fields_patience(self, spec):
        part = spec["patience"]
        changed, v = combo("Game", part.get("layout", "klondike"), tuple(P.LAYOUTS),
                           [P.LAYOUT_NAMES[k] for k in P.LAYOUTS])
        if changed:
            spec["patience"] = part = {"layout": v}
            self.chosen()
        r = table.patience_rules(spec)
        _, spec["seed"] = imgui.input_int("Deal", int(spec["seed"]))
        imgui.text_disabled("(0: another each time)")
        if not spec["seed"]:
            self._tick(part, "fair", part.get("fair", True), "Only deals that can be won, if one's soon found")
        key = ("fair", json.dumps(r), self.asked)
        if self.asked is not None:
            start = self.asked
            imgui.text("Looking for one...")
            got = self.deals.ask(key, lambda: P.fair_seed(r, start, tries=60) or 0)
            if got is not None:
                self.asked = None
                if got:
                    spec["seed"] = got
                self.ed.say(f"Deal {got} comes out." if got else "None was found soon: try another start, or easier "
                            "rules.", 4.0)
        elif imgui.button("Find a deal that can be won"):
            self.asked = int(spec["seed"]) + 1
        deal = r["deal"]
        changed, n = imgui.slider_int("Piles", len(deal), 3, 12)
        if changed:
            part["deal"] = (deal + [deal[-1]] * n)[:n]
            self.scale = None
        for key, label, options, names in (
                ("build", "Goes on the next up", P.BUILDS, ["the other colour", "the same suit", "the same colour",
                                                            "any suit"]),
                ("move", "Moves together", ("build", "suit", "any", "one"),
                 ["cards in order", "in order, of a suit", "anything on a card", "one, or by free spaces"]),
                ("empty", "An empty pile takes", ("king", "any", "none"), None),
                ("stock", "The stock goes", ("waste", "piles"), ["to a pile of its own", "on every pile"]),
                ("home", "Finished", P.HOMES, ["aces up to kings", "a king down to an ace", "one up or down"])):
            if r[key] in options:
                changed, v = combo(label, r[key], options, names)
                if changed:
                    part[key] = v
        self._set(part, "cells", r["cells"], "Free spaces", 0, 6)
        self._set(part, "draw", r["draw"], "Turned at a time", 1, 3)
        self._set(part, "passes", r["passes"], "Times through", 0, 5)
        self._set(part, "decks", r["decks"], "Packs", 1, 2)
        self._set(part, "face_up", min(r["face_up"], 12), "Face up in each pile", 1, 12)

    # ---- a duel
    def _fields_duel(self, spec):
        part, rules = spec["duel"], table.duel_rules(spec)
        _, spec["seed"] = imgui.input_int("Shuffle", int(spec["seed"]))
        imgui.text_disabled("(0: another each time)")
        for key, label, low, high in (("health", "Your health", 5, 60), ("foe_health", "Their health", 5, 60),
                                      ("energy_start", "Energy at first", 1, 10), ("energy_max", "Most energy", 1, 15),
                                      ("hand", "Cards at first", 1, 8), ("hand_max", "Most in the hand", 3, 10),
                                      ("row", "Room in a row", 1, 7)):
            self._set(part, key, rules[key], label, low, high)
        changed, own = imgui.checkbox("A deck lent for this duel", bool(part.get("deck")))
        if changed:
            part["deck"] = table.start_deck(self.st) if own else {}
        if self.card is None or self.card not in table.library(self.st):
            imgui.text_disabled("Tap a card on the right to change it.")
            return
        self._card_fields(spec, part)

    def _count(self, label, deck, k, most=6):
        """How many of a card there are in a deck (changed in place)."""
        changed, n = imgui.slider_int(label, int(deck.get(k, 0)), 0, most)
        if changed:
            deck[k] = n
            if not n:
                del deck[k]
        return changed

    def _card_fields(self, spec, part):
        k, st = self.card, self.st
        lib = table.library(st)
        imgui.separator_text(lib[k]["name"] or k)
        lent = bool(part.get("deck"))
        mine = part["deck"] if lent else table.start_deck(st)
        if self._count("In your deck", mine, k) and not lent:
            self.own_cards()
            st["deck"] = mine
        if not lent:
            self._count("Spare", st["spare"], k)
        theirs = table.foe_deck(st, spec)
        if self._count("In their deck", theirs, k):
            part["foe_deck"] = theirs
        prize = list(part.get("prize") or [])
        changed, on = imgui.checkbox("A prize for winning", k in prize)
        if changed:
            part["prize"] = prize + [k] if on else [p for p in prize if p != k]
        was = json.dumps(lib[k], sort_keys=True)
        c = json.loads(was)                             # changed here, and kept if it's different
        self._card_itself(c, lib)
        if json.dumps(c, sort_keys=True) != was:
            self.card_dict(k).update(c)

    def _card_itself(self, c, lib):
        _, c["name"] = imgui.input_text("Card's name", c["name"])
        changed, c["kind"] = combo("Sort", c["kind"], D.KINDS)
        if changed:
            if c["kind"] == "creature":
                c["health"] = max(1, c["health"])
            else:
                c["words"] = []
            if c["kind"] == "spell" and not c["effects"]:
                c["effects"] = [{"do": "damage", "n": 2, "to": "chosen"}]
            for e in c["effects"] if c["kind"] == "spell" else ():
                e["when"] = "play"
        _, c["cost"] = imgui.slider_int("Cost", int(c["cost"]), 0, 12)
        if c["kind"] == "creature":
            _, c["attack"] = imgui.slider_int("Attack", int(c["attack"]), 0, 12)
            _, c["health"] = imgui.slider_int("Health", int(c["health"]), 1, 15)
            for i, w in enumerate(D.WORDS):
                if i % 3:
                    imgui.same_line()
                changed, on = imgui.checkbox(w, w in c["words"])
                if changed:
                    c["words"] = c["words"] + [w] if on else [x for x in c["words"] if x != w]
        _, c["rarity"] = combo("Rarity", c["rarity"], D.RARITIES)
        c["art"] = self._art_field(c["art"] or "")
        for i, e in enumerate(list(c["effects"])):
            imgui.push_id(f"e{i}")
            self._effect_fields(c, e, lib)
            if imgui.button("Forget this"):
                c["effects"].remove(e)
            imgui.separator()
            imgui.pop_id()
        if imgui.button("Something it does"):
            c["effects"].append({"when": "play", "do": "heal", "n": 2, "to": "me"})

    def _effect_fields(self, c, e, lib):
        if c["kind"] != "spell":
            changed, v = combo("When", e.get("when", "play"), tuple(D.WHEN),
                               ["it's played", "it dies", "your turn starts", "it attacks"])
            if changed:
                e["when"] = v
        changed, do = combo("It does", e["do"], D.DO)
        if changed:
            e["do"] = do
            if do == "summon":
                e["card"] = next(k for k, x in lib.items() if x["kind"] == "creature")
            if do == "script":
                e.setdefault("name", "something")
            if do not in ("draw", "energy", "summon", "script"):
                e.setdefault("to", "chosen")
        if do not in ("destroy", "bounce", "ward", "freeze", "script"):
            changed, v = imgui.slider_int("Attack more" if do == "buff" else "How many", int(e.get("n", 1)), 0, 10)
            if changed:
                e["n"] = v
        if do == "buff":
            changed, v = imgui.slider_int("Health more", int(e.get("m", 0)), 0, 10)
            if changed:
                e["m"] = v
        if do == "summon":
            beasts = [k for k, x in lib.items() if x["kind"] == "creature"]
            _, e["card"] = combo("Which", e.get("card"), beasts, [lib[k]["name"] or k for k in beasts])
        elif do == "script":
            _, e["name"] = imgui.input_text("Its name (on_effect)", e.get("name", ""))
        elif do not in ("draw", "energy"):
            options = [t for t in D.TO if t not in D.AIMED or e.get("when", "play") == "play"]
            changed, v = combo("To", e.get("to"), options, [D.TO[t] for t in options])
            if changed or e.get("to") not in options:
                e["to"] = v


def _leaps(text):
    """[[right, forward], ...] from "1 2, -1 2", or None."""
    try:
        out = [[int(v) for v in pair.split()] for pair in text.split(",") if pair.strip()]
    except ValueError:
        return None
    return out if out and all(len(p) == 2 and p != [0, 0] for p in out) else None


def _suit(dl, x, y, r, suit, colour):
    """A small sign for a suit: enough to tell them apart in the editor."""
    if suit == 0:
        dl.add_triangle_filled((x, y - r), (x - r, y + r), (x + r, y + r), colour)
    elif suit == 1:
        dl.add_circle_filled((x, y), r, colour)
    elif suit == 2:
        dl.add_quad_filled((x, y - r), (x + r, y), (x, y + r), (x - r, y), colour)
    else:
        dl.add_rect_filled((x - r * 0.8, y - r * 0.8), (x + r * 0.8, y + r * 0.8), colour)
