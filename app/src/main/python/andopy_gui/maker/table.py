"""The card and board game mode's rules and art, without a window (mode "table"; maker/table_play.py plays it and
maker/table_edit.py edits it). The rules themselves are procibattle's tablegames, patience and cardduel.

A project's "table" part:

    tables     [table, ...]: played in turn, each worth up to three stars
    cards      [card, ...] for the duels (procibattle.cardduel.card; "art" is below), or [] for the starter set
    deck       {card id: how many} the player starts with; spare: {card id: how many} more to choose from
    deck_size  the fewest cards a deck may have; build: whether the player may change the deck between tables
    suits      "classic" or "fable": the patience cards; back: the seed of every card's back

A table is a dict with a "kind" and a part of the same name; whatever the part leaves out comes from what it names:

    board      {"game": one of tablegames.RULES, or "own"} and anything of tablegames.DEFAULTS to change
    track      {"shape": "winding" or "ring", "cols", "rows"} laid out from the table's seed; or by hand, with
               "path", "spaces" and "cards" (tablegames.DEFAULTS_TRACK); players, tokens, dice...
    patience   {"layout": one of patience.LAYOUTS} and anything of patience.DEFAULTS; "fair": only deals that are
               known to be winnable
    duel       {"foe_deck": {card id: how many}, "prize": [card id, ...]} and anything of cardduel.DEFAULTS; "deck"
               for a duel with a deck of its own rather than the player's

and for all of them: seed (0: another deal each time), skill ("easy", "steady" or "sharp"), rival ("computer", or
"friend": two take turns at the same screen; boards and tracks), foe (the rival's name), first (you begin), look (one
of LOOKS), undo (whether moves may be taken back) and intro.

Art, for a piece or a card, is one of PIECES ("pawn", "crowned", "stone", "meeple"...), a model ("creatures/beast:wolf",
with "@7" after it for its seed), an icon ("icon:potion"), or "" (a card has an emblem from its seed).
"""

import random

import numpy as np

from andopy_gui.maker import project as proj
from procibattle import cardduel as D
from procibattle import patience as P
from procibattle import tablegames as T

KINDS = ("board", "track", "patience", "duel")
KIND_NAMES = {"board": "Board game", "track": "Race along a track", "patience": "Patience", "duel": "Card duel"}
LOOKS = ("wood", "marble", "slate", "felt", "sand")
SHAPES = ("winding", "ring")
SKILLS = tuple(T.SKILLS)
RIVALS = ("computer", "friend")
CHESS = ("pawn", "rook", "knight", "bishop", "queen", "king")
PIECES = CHESS + ("man", "crowned", "stone", "meeple", "cube", "disc", "cone")
COLOURS = ("red", "blue", "green", "yellow")            # the players' on a track (and of pieces from other kits)
TINTS = {"red": (0.84, 0.25, 0.22), "blue": (0.25, 0.45, 0.88), "green": (0.25, 0.68, 0.32),
         "yellow": (0.93, 0.78, 0.22)}


def _c(id, name, cost, attack=0, health=0, art="", **kw):
    return dict({"id": id, "name": name, "cost": cost, "attack": attack, "health": health, "art": art}, **kw)


STARTER = [
    _c("rat", "Cellar Rat", 1, 1, 2, "creatures/beast:giant_rat"),
    _c("moth", "Lamp Bat", 1, 2, 1, "creatures/flyer:bat", words=["swift"], rarity="uncommon"),
    _c("goblin", "Toll Goblin", 2, 2, 3, "creatures/humanoid:goblin"),
    _c("wolf", "Moor Wolf", 2, 3, 2, "creatures/beast:wolf"),
    _c("guard", "Gate Guard", 3, 1, 5, "characters/fantasy:guard", words=["guard"]),
    _c("spider", "Loft Spider", 3, 1, 3, "creatures/bug:giant_spider", words=["venom"], rarity="uncommon"),
    _c("healer", "Bonesetter", 3, 2, 3, "characters/fantasy:healer",
       effects=[{"do": "heal", "n": 3, "to": "me"}]),
    _c("scribe", "Ferry Scribe", 3, 2, 2, "characters/fantasy:mage", effects=[{"do": "draw", "n": 1}]),
    _c("bear", "Bridge Bear", 4, 4, 5, "creatures/beast:bear"),
    _c("orc", "Orc Drummer", 4, 3, 3, "creatures/humanoid:orc", rarity="uncommon",
       effects=[{"do": "buff", "n": 1, "m": 0, "to": "all_friends"}]),
    _c("golem", "Quarry Golem", 5, 3, 8, "creatures/golem:stone", words=["guard"], rarity="rare"),
    _c("ogre", "Ogre of the Ford", 6, 7, 6, "creatures/humanoid:ogre", rarity="rare"),
    _c("spark", "Spark", 1, kind="spell", art="icon:torch", effects=[{"do": "damage", "n": 2, "to": "chosen"}]),
    _c("draught", "Strong Draught", 2, kind="spell", art="icon:potion",
       effects=[{"do": "buff", "n": 2, "m": 2, "to": "chosen_friend"}]),
    _c("hail", "Hailstones", 4, kind="spell", art="icon:bomb", rarity="uncommon",
       effects=[{"do": "damage", "n": 2, "to": "all_foes"}]),
    _c("lantern", "Old Lantern", 3, kind="relic", art="icon:torch", rarity="rare",
       effects=[{"when": "turn", "do": "damage", "n": 1, "to": "random_foe"}]),
]
STARTER_DECK = {"rat": 2, "goblin": 2, "wolf": 2, "guard": 2, "healer": 2, "scribe": 2, "bear": 2, "spark": 2,
                "moth": 1, "golem": 1, "ogre": 1, "draught": 1}


def settings(project):
    """The project's "table" part, defaults filled in."""
    return proj.table_settings(project)


# ------------------------------------------------------------------ what a table plays by
def board_rules(spec):
    """A board table's rules in full (tablegames.BoardGame takes them)."""
    part = dict(spec.get("board") or {})
    game = part.pop("game", "draughts")
    base = T.RULES.get(game, {}) if game != "own" else {}
    if game != "own" and game not in T.RULES:
        raise ValueError(f"no board game called {game!r}: use one of {sorted(T.RULES)}, or own")
    return T.full(dict(base, **part))


def own_board(spec):
    """Writes the rules out in full in the table, to be changed by hand. Returns the board part."""
    rules = board_rules(spec)
    rules["pieces"] = {k: dict(v, steps=[dict(s) for s in v["steps"]]) for k, v in rules["pieces"].items()}
    rules["holes"] = [list(h) for h in rules["holes"]]
    rules["marks"] = [list(h) for h in rules["marks"]]
    spec["board"] = dict(rules, game="own")
    return spec["board"]


def make_track(seed, shape="winding", cols=8, rows=5):
    """A track laid out from a seed: {"path", "spaces", "cards"}."""
    rng = random.Random(seed * 9973 + 3)
    path = T.ring(cols, rows) if shape == "ring" else T.winding(cols, rows)
    n, spaces = len(path), {}
    kinds = ["on"] * 5 + ["back"] * 4 + ["again"] * 2 + ["miss"] * 2 + ["card"] * 3 + ["safe"] * 2 + ["swap"]
    free = list(range(2, n - 1))
    for k in sorted(rng.sample(free, max(3, int(n * 0.36)))):
        do = rng.choice(kinds)
        spaces[str(k)] = {"do": do}
        if do in ("on", "back"):
            spaces[str(k)]["n"] = rng.randint(2, 4)
    for k in sorted(rng.sample([k for k in free if str(k) not in spaces and k > 4], 2)):
        far = rng.randint(max(6, n // 6), max(7, n // 3))
        to = k + far if rng.random() < 0.6 else k - far
        spaces[str(k)] = {"do": "to", "n": min(n - 3, max(1, to))}
    return {"path": path, "spaces": spaces, "cards": [
        {"text": "The wind's behind you", "do": "on", "n": 3}, {"text": "A stone in your shoe", "do": "back", "n": 2},
        {"text": "You nod off by the road", "do": "miss"}, {"text": "A lift on a cart", "do": "on", "n": 5},
        {"text": "You left the stove on", "do": "back", "n": 4}, {"text": "Second wind", "do": "again"},
        {"text": "Somebody waves. You wave back"}]}


def track_rules(spec):
    """A track table's rules in full (tablegames.TrackGame takes them)."""
    part = dict(spec.get("track") or {})
    shape, cols, rows = part.pop("shape", "winding"), part.pop("cols", 8), part.pop("rows", 5)
    if shape not in SHAPES:
        raise ValueError(f"a track's shape should be one of {SHAPES}")
    if part.get("path") is None:                    # ([]: one still to be laid by hand)
        if not 4 <= int(cols) <= 14 or not 3 <= int(rows) <= 9:
            raise ValueError("a track is laid out on 4 to 14 columns and 3 to 9 rows")
        part = dict(part, **make_track(int(spec.get("seed", 1)), shape, int(cols), int(rows)))
    return dict(T.DEFAULTS_TRACK, **part)


def own_track(spec):
    """Writes the track the seed makes out in the table, to be changed by hand. Returns the track part."""
    rules = track_rules(spec)
    kept = {k: v for k, v in (spec.get("track") or {}).items() if k in ("shape", "cols", "rows")}
    spec["track"] = dict(rules, **kept)
    return spec["track"]


def patience_rules(spec):
    """A patience table's rules in full (patience.Patience takes them)."""
    part = dict(spec.get("patience") or {})
    layout = part.pop("layout", "klondike")
    part.pop("fair", None)
    if layout not in P.LAYOUTS:
        raise ValueError(f"no patience called {layout!r}: use one of {sorted(P.LAYOUTS)}")
    return P.full(dict(P.LAYOUTS[layout], **part))


def library(st):
    """The duels' cards: {id: card}, in the project's order (the starter set if it has none)."""
    return {c["id"]: D.card(**c) for c in st.get("cards") or STARTER}


def names(lib):
    return {k: c["name"] or k.replace("_", " ").capitalize() for k, c in lib.items()}


def start_deck(st):
    return dict(st.get("deck") or (STARTER_DECK if not st.get("cards") else {}))


def duel_rules(spec):
    part = spec.get("duel") or {}
    return dict({k: part.get(k, v) for k, v in D.DEFAULTS.items()}, first=bool(spec.get("first", True)))


def foe_deck(st, spec):
    """The rival's deck: the table's, or the player's first one."""
    return dict((spec.get("duel") or {}).get("foe_deck") or start_deck(st))


def check(st, spec):
    """What's wrong with a table, or ""."""
    kind = spec.get("kind")
    try:
        if kind == "board":
            rules = board_rules(spec)
            g = T.BoardGame(rules)
            for k, p in rules["pieces"].items() if rules["rules"] == "move" else ():
                why = art_wrong(p.get("art") or "")
                if why:
                    return f"{p.get('name') or k}: {why}"
            if g.winner() is not None:
                return "the game is over before it starts: look at the setup and the goal"
        elif kind == "track":
            return T.check_track(track_rules(spec))
        elif kind == "patience":
            return P.check(patience_rules(spec))
        elif kind == "duel":
            lib = library(st)
            part, rules = spec.get("duel") or {}, duel_rules(spec)
            for deck, what in ((part.get("deck") or start_deck(st), "your deck"), (foe_deck(st, spec), "their deck")):
                why = D.check_decks(lib, deck, what)
                if why:
                    return why
            for k in part.get("prize") or []:
                if k not in lib:
                    return f"the prize {k!r} isn't a card"
            if min(int(rules["health"]), int(rules["foe_health"])) < 1 or not 1 <= int(rules["row"]) <= 7:
                return "a duel needs some health a side, and room for 1 to 7 cards in a row"
            if not 1 <= int(rules["hand"]) <= int(rules["hand_max"]) <= 10:
                return "a hand is 1 to 10 cards, and you can't start with more than you may hold"
        else:
            return f"kind should be one of {KINDS}"
    except (ValueError, TypeError, KeyError, IndexError) as e:
        return str(e)
    return ""


def check_cards(st):
    """Problems with the project's own cards (a list of strings)."""
    lib, out, seen = library(st), [], set()
    monsters = {k for k, c in lib.items() if c["kind"] != "spell"}
    for c in st.get("cards") or []:
        if c.get("id") in seen:
            out.append(f"two cards have the id {c['id']!r}")
        seen.add(c.get("id"))
        why = D.check_card(D.card(**c), monsters)
        if why:
            out.append(why)
        why = art_wrong(c.get("art") or "")
        if why:
            out.append(f"{c.get('name') or c.get('id')}: {why}")
    return out


# ------------------------------------------------------------------ pictures
def parse_art(art):
    """("icon", name), ("piece", name), ("model", asset, variant or None, seed) or None."""
    if not art:
        return None
    if art in PIECES:
        return "piece", art
    if art.startswith("icon:"):
        return "icon", art[5:]
    name, _, seed = art.partition("@")
    asset, _, variant = name.partition(":")
    return "model", asset, variant or None, int(seed) if seed.isdigit() else 0


def art_wrong(art):
    """What's wrong with an art's name, or ""."""
    from procibattle import icons, registry
    a = parse_art(art)
    if a is None or a[0] == "piece":
        return ""
    if a[0] == "icon":
        return "" if a[1] in icons.ICONS else f"no icon called {a[1]!r}"
    try:
        kinds = registry.get(a[1]).variants
    except (KeyError, ValueError, AttributeError, ImportError):
        return f"no model called {a[1]!r}"
    return "" if a[2] is None or a[2] in kinds else f"{a[1]} has no {a[2]!r}: use one of {list(kinds)}"


def _model(asset, variant, seed, size, azimuth, elevation, team="blue", **params):
    from procibattle import atlas, registry, render, texgen
    m = registry.build(asset, variant, seed, **params) if variant else registry.build(asset, seed=seed, **params)
    img = texgen.atlas_image("woodland", team, 64, layout=getattr(atlas.layout(m), "name", None)
                             or registry.get(asset).layout)
    return render.render(m, img, size, azimuth, elevation, supersample=2)


def _crop(img):
    """An image without the empty edge round it."""
    ys, xs = np.nonzero(img[..., 3] > 8)
    return img[ys.min():ys.max() + 1, xs.min():xs.max() + 1].copy() if len(ys) else img


def piece_image(art, player, look="wood", size=144):
    """A piece as it stands on the board (RGBA, cropped): its colour says whose it is."""
    a = parse_art(art) or ("piece", "disc")
    if a[0] == "icon":
        from procibattle import icons
        return _crop(icons.icon(a[1], size, "flat"))
    team = COLOURS[(player - 1) % 4]
    if a[0] == "model":
        return _crop(_model(a[1], a[2], a[3], size, 25.0, 28.0, "red" if player == 1 else "blue"))
    name, light = a[1], player == 1
    if name in CHESS:
        style = {"wood": "wood", "sand": "wood"}.get(look, "marble")
        return _crop(_model("tabletop/chess", name, 0, size, 35.0, 38.0, side="light" if light else "dark",
                            style=style))
    if name in ("man", "crowned"):
        return _crop(_model("tabletop/draughts", "man" if name == "man" else "king", 0, size, 20.0, 52.0,
                            side="light" if light else "dark"))
    if name == "stone":
        return _crop(_model("tabletop/stone", "black" if light else "white", 0, size, 0.0, 62.0))
    angles = (0.0, 20.0) if name == "meeple" else (25.0, 38.0)     # (a meeple is all outline: seen from in front)
    return _crop(_model("tabletop/piece", name, 0, size, *angles, colour=team))


def is_flat(art):
    """Whether a piece lies flat on the board (and says whose it is by its own colour: see badge)."""
    return art in ("man", "crowned", "stone", "disc")


def badge(art, player):
    """The colour to put under a piece that doesn't say whose it is, or None."""
    return None if art in PIECES else TINTS[COLOURS[(player - 1) % 4]]


def kept_piece(art, player, look="wood"):
    """piece_image, kept on disk once it's made."""
    from andopy_gui.jrpg2d import _cached
    return _cached(("table-piece", art, player, look, 144, 2), lambda: (piece_image(art, player, look), {}))[0]


def kept_card(c):
    """card_art, kept on disk once it's made."""
    from andopy_gui.jrpg2d import _cached
    return _cached(("table-art", c["id"], c.get("art"), c["kind"], c.get("seed"), 2), lambda: (card_art(c), {}))[0]


def card_art(c, tall=128):
    """The picture on a card (RGB, half as wide again as it's tall): its art before a dusk of the card's own
    colours. People and other tall things are shown from the waist up."""
    a = parse_art(c.get("art") or "")
    wide = int(tall * 1.56)
    rng = np.random.default_rng((int(c.get("seed", 0)) * 131 + sum(map(ord, c["id"]))) % (2 ** 31))
    hue = {"creature": (0.36, 0.42, 0.34), "spell": (0.30, 0.30, 0.52), "relic": (0.46, 0.38, 0.28)}[c["kind"]]
    base = np.clip(np.array(hue) + rng.uniform(-0.10, 0.10, 3), 0, 1)
    y, x = np.mgrid[0:tall, 0:wide] / (tall - 1.0)
    glow = np.exp(-((x - 0.78) ** 2 + (y - 0.42) ** 2) * 5.0)
    img = base[None, None, :] * (0.75 + 0.55 * glow[..., None] - 0.35 * y[..., None]) * 255
    for k in range(3):                          # hills, one behind another
        h = 0.62 + 0.11 * k + 0.05 * np.sin(x * rng.uniform(4, 9) + rng.uniform(0, 6)) + 0.02 * np.sin(x * 23 + k)
        cover = np.clip((y - h) * tall, 0, 1)[..., None]
        img = img * (1 - cover) + base[None, None, :] * (0.62 - 0.15 * k) * 255 * cover
    stands = False
    if a is None:
        from procibattle import emblems
        top = emblems.emblem(int(c.get("seed", 0)) + sum(map(ord, c["id"])), None, int(tall * 0.8))[0]
    elif a[0] == "icon":
        from procibattle import icons
        top = icons.icon(a[1], int(tall * 0.8))
    elif a[0] == "piece":
        top = piece_image(a[1], 1, size=int(tall * 0.85))
    else:
        top, stands = _crop(_model(a[1], a[2], a[3], int(tall * 1.8), 28.0, 12.0, "red")), True
        if top.shape[0] < top.shape[1] * 0.35:          # spread wings, side on: from above there's more to see
            top, stands = _crop(_model(a[1], a[2], a[3], int(tall * 1.8), 28.0, 62.0, "red")), False
        elif top.shape[0] > top.shape[1] * 1.3:
            full = (top[..., 3] > 8).sum(1)             # (from the head: a spear's tip may go off the top)
            head = int(np.argmax(full > 0.24 * full.max()))
            y0 = max(0, head - int(top.shape[0] * 0.05))
            top = _crop(top[y0:y0 + max(int((top.shape[0] - y0) * 0.6), top.shape[1])])
    h, w = top.shape[:2]
    k = min(tall * 0.92 / h, wide * 0.92 / w)
    if a is not None and a[0] == "model" or k < 1:
        from procibattle.cards import _resize
        top = _resize(top, max(1, int(w * k)), max(1, int(h * k)))
        h, w = top.shape[:2]
    x0, y0 = (wide - w) // 2, tall - h if stands else (tall - h) // 2
    alpha = top[..., 3:4] / 255.0
    part = img[y0:y0 + h, x0:x0 + w]
    img[y0:y0 + h, x0:x0 + w] = part * (1 - alpha) + top[..., :3] * alpha
    return np.clip(img, 0, 255).astype(np.uint8)


LOOK_COLOURS = {                                # light and dark squares, the frame, the lines
    "wood": ((222, 184, 135), (139, 90, 55), (84, 50, 30), (60, 36, 22)),
    "marble": ((226, 224, 218), (112, 122, 130), (62, 66, 74), (70, 74, 80)),
    "slate": ((128, 138, 146), (74, 82, 92), (38, 42, 50), (28, 32, 38)),
    "felt": ((56, 124, 78), (44, 104, 64), (92, 56, 34), (24, 66, 40)),
    "sand": ((226, 204, 152), (196, 164, 108), (120, 86, 54), (138, 108, 66)),
}


def board_image(rules, look="wood", cell=64):
    """A board's picture (RGBA): (image, margin), the cells cell pixels each inside a frame margin wide. Squares by
    turns where pieces move, one colour with lines where stones are placed."""
    from procibattle.noise import fbm
    cols, rows = int(rules["cols"]), int(rules["rows"])
    cell = max(24, min(cell, 960 // max(cols, rows)))
    m = cell // 3
    h, w = rows * cell + 2 * m, cols * cell + 2 * m
    light, dark, frame, line = (np.array(c, float) for c in LOOK_COLOURS[look])
    n = max(h, w)
    n2 = 1 << (n - 1).bit_length()
    rng = np.random.default_rng(cols * 31 + rows * 7 + LOOKS.index(look))
    grain = fbm(n2, rng, 2, 5, stretch=(1, 8) if look == "wood" else (1, 1))[:h, :w]
    fine = fbm(n2, rng, 32, 3)[:h, :w]
    y, x = np.mgrid[0:h, 0:w]
    c, r = (x - m) // cell, (y - m) // cell
    inner = (x >= m) & (y >= m) & (x < w - m) & (y < h - m)
    moving = rules["rules"] == "move"
    img = np.where(((c + r) % 2 == 0)[..., None], light, dark if moving else light * 0.94 + dark * 0.06)
    if not moving:
        img = np.broadcast_to(light if look == "felt" else light * 0.9, img.shape).copy()
        near = np.minimum((x - m) % cell, cell - 1 - (x - m) % cell)
        near = np.minimum(near, np.minimum((y - m) % cell, cell - 1 - (y - m) % cell))
        img = np.where((near < 1)[..., None], line, img)
    img = np.where(inner[..., None], img, frame)
    img = img * (0.86 + 0.2 * grain + 0.10 * fine)[..., None]
    out = np.zeros((h, w, 4), np.uint8)
    edge = np.minimum(np.minimum(x, w - 1 - x), np.minimum(y, h - 1 - y))
    lip = np.minimum(np.abs(x - m + 1), np.abs(w - m - x))
    lip = np.where((y >= m - 1) & (y <= h - m), lip, 99)
    lip2 = np.where((x >= m - 1) & (x <= w - m), np.minimum(np.abs(y - m + 1), np.abs(h - m - y)), 99)
    img = np.where((np.minimum(lip, lip2) < 1)[..., None], line * 0.7, img)
    img = np.where((edge < 2)[..., None], frame * 1.35, img)
    holes = {(int(a), int(b)) for a, b in rules.get("holes") or []}
    holes |= {(i, j) for j, row in enumerate(rules.get("setup") or []) for i, ch in enumerate(row) if ch == "#"}
    for a, b in holes:
        y0, x0 = m + b * cell, m + a * cell
        img[y0:y0 + cell, x0:x0 + cell] = frame * 0.55
        img[y0:y0 + 3, x0:x0 + cell] = frame * 0.3
        img[y0:y0 + cell, x0:x0 + 3] = frame * 0.3
    for a, b in rules.get("marks") or []:       # cells to reach: a ring
        cy, cx = m + (b + 0.5) * cell, m + (a + 0.5) * cell
        d = np.abs(np.hypot(x - cx, y - cy) - cell * 0.36)
        img = np.where((d < cell * 0.05)[..., None], np.array((226, 176, 60.0)), img)
    out[..., :3] = np.clip(img, 0, 255)
    out[..., 3] = 255
    return out, m


def look_of(spec):
    return spec.get("look") if spec.get("look") in LOOKS else "wood"
