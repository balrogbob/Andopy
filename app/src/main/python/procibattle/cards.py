"""Playing cards: the deck, drawn faces and backs, cards for your own card game, and patience (Klondike).

    from procibattle import cards as K
    deck = K.deck(seed=1)                          # 52 shuffled Cards (rank 1..13, suit 0..3)
    face = K.card_face(12, 1)                      # the queen of hearts, RGBA 120x168
    back = K.card_back(seed=4)
    sheet, info = K.deck_sheet(80, figures=True)   # every face and a back on one sheet; info["cards"]["QH"]
    art = K.game_card("Ember Drake", "Deals 3 to each foe.", cost=5, stats=(4, 6), seed=2)
    game = K.Klondike(seed=3)                      # deal, draw(), move(src, dst), hint(), won()

Two suit styles: "classic" (spades, hearts, diamonds, clubs) and "fable" (suns, moons, leaves, crowns).
With figures=True the jacks, queens and kings show rendered portraits of fantasy characters; otherwise a big
letter and crown. Everything is drawn from signed distance shapes and the built-in pixel font. Needs numpy.
"""

import random

import numpy as np

from . import ui

RANKS = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"]
SUITS = {"classic": ["spade", "heart", "diamond", "club"], "fable": ["sun", "moon", "leaf", "crown"]}
LETTERS = {"classic": "SHDC", "fable": "SMLC"}
INK = {"spade": (24, 24, 30), "club": (24, 24, 30), "heart": (200, 30, 44), "diamond": (200, 30, 44),
       "sun": (214, 140, 16), "moon": (40, 70, 160), "leaf": (36, 128, 60), "crown": (120, 40, 140)}
FIGURES = {11: ["archer", "rogue", "guard", "herder"], 12: ["mage", "cleric", "healer", "apothecary"],
           13: ["knight", "barbarian", "merchant", "blacksmith"]}
PAPER = (250, 247, 238)


class Card:
    """rank 1 (ace) .. 13 (king), 0 for a joker; suit 0..3. red: hearts and diamonds (or moons and suns),
    for the alternating-colour rule of patience."""
    __slots__ = ("rank", "suit")

    def __init__(self, rank, suit):
        self.rank, self.suit = rank, suit

    @property
    def red(self):
        return self.suit in (1, 2)

    def name(self, style="classic"):
        if self.rank == 0:
            return f"JK{self.suit}"
        return RANKS[self.rank - 1] + LETTERS[style][self.suit]

    def __repr__(self):
        return self.name()

    def __eq__(self, other):
        return isinstance(other, Card) and (self.rank, self.suit) == (other.rank, other.suit)

    def __hash__(self):
        return hash((self.rank, self.suit))


def deck(seed=None, jokers=0):
    """52 cards (and jokers), shuffled by the seed (in order with seed None)."""
    out = [Card(r, s) for s in range(4) for r in range(1, 14)] + [Card(0, i) for i in range(jokers)]
    if seed is not None:
        random.Random(f"deck-{seed}").shuffle(out)
    return out


def parse(name, style="classic"):
    """"QH" -> Card(12, 1)."""
    return Card(RANKS.index(name[:-1]) + 1, LETTERS[style].index(name[-1]))


# --------------------------------------------------------------------------- drawing helpers

def _union(*ds):
    return np.minimum.reduce(ds)


def _suit_sd(kind, x, y):
    """Signed distance of a suit shape in a unit box (x, y in -1..1, y down)."""
    c = ui.sd_circle
    if kind == "heart":
        return _union(c(x, y, -0.45, -0.32, 0.5), c(x, y, 0.45, -0.32, 0.5),
                      ui.sd_polygon(x, y, [(-0.93, -0.15), (0.93, -0.15), (0, 0.95)]))
    if kind == "spade":
        return _union(c(x, y, -0.45, 0.18, 0.47), c(x, y, 0.45, 0.18, 0.47),
                      ui.sd_polygon(x, y, [(-0.91, 0.04), (0, -0.98), (0.91, 0.04)]),
                      ui.sd_polygon(x, y, [(0, 0.2), (0.32, 0.97), (-0.32, 0.97)]))
    if kind == "diamond":
        return ui.sd_polygon(x, y, [(0, -1), (0.74, 0), (0, 1), (-0.74, 0)])
    if kind == "club":
        return _union(c(x, y, 0, -0.5, 0.4), c(x, y, -0.48, 0.1, 0.4), c(x, y, 0.48, 0.1, 0.4),
                      c(x, y, 0, 0, 0.2), ui.sd_polygon(x, y, [(0, 0.0), (0.3, 0.97), (-0.3, 0.97)]))
    if kind == "sun":
        return _union(c(x, y, 0, 0, 0.5), ui.sd_polygon(x, y, ui._star(0, 0, 1.0, 0.55, 8)))
    if kind == "moon":
        return np.maximum(c(x, y, 0, 0, 0.92), -c(x, y, 0.42, -0.25, 0.72))
    if kind == "leaf":
        blade = np.maximum(c(x, y, -0.55, 0.1, 1.05), c(x, y, 0.55, -0.1, 1.05))
        return _union(blade, ui.sd_box(x, y, 0.2, 0.85, 0.07, 0.17))
    if kind == "crown":
        return ui.sd_polygon(x, y, [(-0.95, -0.6), (-0.5, 0.0), (0, -0.85), (0.5, 0.0), (0.95, -0.6),
                                    (0.78, 0.65), (-0.78, 0.65)])
    if kind == "star":
        return ui.sd_polygon(x, y, ui._star(0, 0, 1.0, 0.42, 5))
    raise ValueError(f"unknown suit {kind!r}")


def suit_symbol(kind, size=32, colour=None, flip=False, outline=None):
    """A suit shape (see SUITS) as RGBA, size x size, upside down with flip."""
    y, x = (np.mgrid[0:size, 0:size] + 0.5) / size * 2.1 - 1.05
    if flip:
        y = -y
    d = _suit_sd(kind, x, y) * size / 2.1
    img = ui._new(size, size)
    if outline:
        ui._over(img, outline, ui._cov(d - max(1.0, size / 24)))
    ui._over(img, colour or INK.get(kind, (20, 20, 20)), ui._cov(d))
    return ui._done(img)


def _paste(img, src, x, y):
    """Composite RGBA uint8 src over the float canvas img at (x, y) (top-left), clipped."""
    h, w = src.shape[:2]
    H, W = img.shape[:2]
    x, y = int(round(x)), int(round(y))
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x0 >= x1 or y0 >= y1:
        return
    s = src[y0 - y:y1 - y, x0 - x:x1 - x].astype(float)
    a = s[..., 3] / 255.0
    d = img[y0:y1, x0:x1]
    out_a = a + d[..., 3] * (1 - a)
    wn = a / np.maximum(out_a, 1e-6)
    d[..., :3] = d[..., :3] * (1 - wn[..., None]) + s[..., :3] * wn[..., None]
    d[..., 3] = out_a


def _resize(src, w, h):
    """Box-filtered resize of an RGBA uint8 image (premultiplied, so edges stay clean)."""
    H, W = src.shape[:2]
    a = src[..., 3:4].astype(float) / 255
    pre = np.concatenate([src[..., :3] * a, a * 255], 2)
    ys = np.linspace(0, H, h + 1)
    xs = np.linspace(0, W, w + 1)
    iy = np.clip(((ys[:-1, None] + (ys[1:, None] - ys[:-1, None]) * (np.arange(3) + 0.5) / 3)).astype(int), 0, H - 1)
    ix = np.clip(((xs[:-1, None] + (xs[1:, None] - xs[:-1, None]) * (np.arange(3) + 0.5) / 3)).astype(int), 0, W - 1)
    out = pre[iy[:, :, None, None], ix[None, None, :, :]].mean((1, 3))
    alpha = out[..., 3:4] / 255
    rgb = out[..., :3] / np.maximum(alpha, 1e-6)
    return np.clip(np.concatenate([rgb, out[..., 3:4]], 2), 0, 255).astype(np.uint8)


def _wrap(text, width):
    lines = []
    for para in str(text).split("\n"):
        line = ""
        for word in para.split():
            if line and len(line) + 1 + len(word) > width:
                lines.append(line)
                line = word
            else:
                line = f"{line} {word}" if line else word
        lines.append(line)
    return lines


def _blank(w, h, paper=PAPER, edge=(60, 60, 70), radius=None):
    img = ui._new(w, h)
    x, y = ui._grid(w, h)
    r = radius if radius is not None else w * 0.07
    d = ui.sd_box(x, y, w / 2, h / 2, w / 2 - 0.5, h / 2 - 0.5, r)
    ui._over(img, edge, ui._cov(d))
    ui._over(img, paper, ui._cov(d + max(1.0, w / 110)))
    return img, x, y, d


# --------------------------------------------------------------------------- faces

PIPS = {
    1: [(0.5, 0.5)],
    2: [(0.5, 0), (0.5, 1)],
    3: [(0.5, 0), (0.5, 0.5), (0.5, 1)],
    4: [(0, 0), (1, 0), (0, 1), (1, 1)],
    5: [(0, 0), (1, 0), (0.5, 0.5), (0, 1), (1, 1)],
    6: [(0, 0), (1, 0), (0, 0.5), (1, 0.5), (0, 1), (1, 1)],
    7: [(0, 0), (1, 0), (0.5, 0.25), (0, 0.5), (1, 0.5), (0, 1), (1, 1)],
    8: [(0, 0), (1, 0), (0.5, 0.25), (0, 0.5), (1, 0.5), (0.5, 0.75), (0, 1), (1, 1)],
    9: [(0, 0), (1, 0), (0, 1 / 3), (1, 1 / 3), (0.5, 0.5), (0, 2 / 3), (1, 2 / 3), (0, 1), (1, 1)],
    10: [(0, 0), (1, 0), (0.5, 1 / 6), (0, 1 / 3), (1, 1 / 3), (0, 2 / 3), (1, 2 / 3), (0.5, 5 / 6), (0, 1),
         (1, 1)],
}

_portraits = {}


def _figure(rank, suit, size, seed=0):
    """A rendered portrait of a fantasy character for a face card (cached)."""
    key = (rank, suit, size, seed)
    if key not in _portraits:
        from . import registry, texgen
        variant = FIGURES[rank][suit % 4]
        asset = "characters/fantasy"
        m = registry.build(asset, variant, seed + rank * 7 + suit)
        team = ["blue", "red", "green", "yellow"][suit % 4]
        atlas = texgen.atlas_image("woodland", team, 64, layout=registry.get(asset).layout)
        th = ui.theme(team, "brass")
        _portraits[key] = ui.portrait(m, atlas, size, th, azimuth=20.0, elevation=8.0, seed=seed)
    return _portraits[key]


def _index(rank, kind, w, colour):
    """The corner index: rank over a small suit, RGBA."""
    s = max(1, int(round(w / 55)))
    label = ui.text(RANKS[rank - 1] if rank else "*", s, colour, outline=None)
    sym = suit_symbol(kind, max(6, int(w * 0.11)), colour)
    out = np.zeros((label.shape[0] + sym.shape[0] + s * 2, max(label.shape[1], sym.shape[1]), 4), np.uint8)
    out[:label.shape[0], (out.shape[1] - label.shape[1]) // 2:][:, :label.shape[1]] = label
    oy = label.shape[0] + s * 2
    out[oy:oy + sym.shape[0], (out.shape[1] - sym.shape[1]) // 2:][:, :sym.shape[1]] = sym
    return out


def card_face(rank, suit, w=120, h=None, style="classic", figures=True, seed=0):
    """A card face as RGBA (w x h, h defaults to 7/5 of w): corner indices, pips in the usual places, a big
    suit on an ace, and for jacks, queens and kings a framed portrait (figures=True) or a letter and crown.
    rank 0 draws a joker (suit picks its colour)."""
    h = h or int(round(w * 1.4))
    kind = SUITS[style][suit % 4]
    colour = INK[kind]
    img, x, y, _ = _blank(w, h)
    if rank == 0:
        return _joker(img, x, y, w, h, suit)
    idx = _index(rank, kind, w, colour)
    mx, my = int(w * 0.05), int(w * 0.06)
    _paste(img, idx, mx, my)
    _paste(img, idx[::-1, ::-1], w - mx - idx.shape[1], h - my - idx.shape[0])
    ix0, iy0, ix1, iy1 = w * 0.24, h * 0.14, w * 0.76, h * 0.86
    if rank == 1:
        s = int(w * 0.46)
        _paste(img, suit_symbol(kind, s, colour), (w - s) / 2, (h - s) / 2)
        if style == "classic" and suit == 0:       # the traditional fancy ace: a ring round the spade
            d = np.abs(ui.sd_circle(x, y, w / 2, h / 2, s * 0.62)) - max(1.0, w / 90)
            ui._over(img, colour, ui._cov(d))
    elif rank <= 10:
        s = int(w * (0.2 if rank < 9 else 0.18))
        up = suit_symbol(kind, s, colour)
        down = suit_symbol(kind, s, colour, flip=True)
        for px, py in PIPS[rank]:
            cx = ix0 + px * (ix1 - ix0)
            cy = iy0 + py * (iy1 - iy0 - s) + s / 2
            _paste(img, down if py > 0.5 else up, cx - s / 2, cy - s / 2)
    else:
        fx0, fy0, fx1, fy1 = w * 0.2, h * 0.13, w * 0.8, h * 0.87
        d = ui.sd_box(x, y, (fx0 + fx1) / 2, (fy0 + fy1) / 2, (fx1 - fx0) / 2, (fy1 - fy0) / 2, w * 0.03)
        tint = np.array(colour, float) * 0.25 + np.array(PAPER, float) * 0.75
        ui._over(img, tint, ui._cov(d))
        ui._over(img, colour, ui._cov(np.abs(d) - max(0.6, w / 150)))
        fw = int(fx1 - fx0 - w * 0.06)
        if figures:
            p = _figure(rank, suit, 96, seed)
            p = _resize(p, fw, fw) if fw != 96 else p
            _paste(img, p, (w - fw) / 2, fy0 + w * 0.04)
            _paste(img, p[::-1, ::-1], (w - fw) / 2, fy1 - w * 0.04 - fw)
        else:
            s = max(2, int(w / 22))
            big = ui.text(RANKS[rank - 1], s, colour, outline=None)
            _paste(img, big, (w - big.shape[1]) / 2, h / 2 - big.shape[0] - h * 0.02)
            _paste(img, big[::-1, ::-1], (w - big.shape[1]) / 2, h / 2 + h * 0.02)
            cw = int(w * 0.3)
            crown = suit_symbol("crown", cw, (214, 170, 40), outline=(60, 40, 10))
            if rank == 11:
                crown = suit_symbol("star", cw, (214, 170, 40), outline=(60, 40, 10))
            _paste(img, crown, (w - cw) / 2, fy0 + h * 0.03)
            _paste(img, crown[::-1, ::-1], (w - cw) / 2, fy1 - h * 0.03 - cw)
        s = int(w * 0.14)
        _paste(img, suit_symbol(kind, s, colour, outline=PAPER), fx0 + w * 0.02, fy0 + w * 0.02)
        _paste(img, suit_symbol(kind, s, colour, flip=True, outline=PAPER), fx1 - w * 0.02 - s, fy1 - w * 0.02 - s)
    return ui._done(img)


def _joker(img, x, y, w, h, suit):
    colour = [(200, 30, 44), (24, 24, 30), (40, 70, 160), (36, 128, 60)][suit % 4]
    s = int(w * 0.5)
    _paste(img, suit_symbol("star", s, (230, 180, 40), outline=colour), (w - s) / 2, (h - s) / 2)
    sc = max(1, int(w / 60))
    for i, ch in enumerate("JOKER"):
        g = ui.text(ch, sc, colour, outline=None)
        _paste(img, g, w * 0.06, h * 0.05 + i * g.shape[0] * 1.15)
        _paste(img, g[::-1, ::-1], w * 0.94 - g.shape[1], h * 0.95 - (i + 1) * g.shape[0] * 1.15)
    return ui._done(img)


BACKS = ["lattice", "rings", "stripes", "stars"]


def card_back(seed=0, w=120, h=None, primary=None, pattern=None):
    """A card back: a white border round a pattern (lattice, rings, stripes or stars) in the seed's colours,
    with an emblem in the middle."""
    from . import emblems
    h = h or int(round(w * 1.4))
    rng = random.Random(f"back-{seed}")
    spec = emblems.design(seed, primary)
    a = np.array(spec["primary"], float)
    b = np.array(spec["secondary"], float)
    if abs(a - b).sum() < 120:
        b = a * 0.5
    pattern = pattern or rng.choice(BACKS)
    img, x, y, _ = _blank(w, h, paper=(250, 250, 250))
    m = w * 0.07
    inner = ui.sd_box(x, y, w / 2, h / 2, w / 2 - m, h / 2 - m, w * 0.04)
    u, v = (x - w / 2) / w, (y - h / 2) / w
    k = rng.choice((10, 12, 14))
    if pattern == "lattice":
        t = np.minimum(np.abs(((u + v) * k) % 1 - 0.5), np.abs(((u - v) * k) % 1 - 0.5))
        mix = (t < 0.12).astype(float)
    elif pattern == "rings":
        r = np.hypot(u, v * 0.9) * k
        mix = ((r % 1) < 0.35).astype(float)
    elif pattern == "stripes":
        mix = ((((u * 0.7 + v) * k) % 1) < 0.45).astype(float)
    else:
        cu, cv = (u * k * 0.7) % 1 - 0.5, (v * k * 0.7) % 1 - 0.5
        ang = np.arctan2(cv, cu)
        mix = (np.hypot(cu, cv) < 0.2 + 0.12 * np.cos(ang * 5)).astype(float)
    col = a[None, None] * (1 - mix[..., None]) + b[None, None] * mix[..., None]
    ui._over_rgb(img, col, ui._cov(inner))
    ui._over(img, spec["metal"], ui._cov(np.abs(inner + w * 0.03) - max(0.6, w / 160)))
    es = int(w * 0.42)
    em, _ = emblems.emblem(seed, primary, es, spec=spec)
    _paste(img, em, (w - es) / 2, (h - es) / 2)
    return ui._done(img)


def deck_sheet(w=80, style="classic", figures=True, back_seed=0, jokers=0, seed=0):
    """Every card on one sheet: 13 columns (ace to king) by 4 suit rows, then a row with the jokers and a
    back. info: {"size": [w, h], "cards": {name: [x, y, w, h]}, "back": [x, y, w, h], "style"}."""
    h = int(round(w * 1.4))
    sheet = np.zeros((5 * h, 13 * w, 4), np.uint8)
    info = {"size": [w, h], "cards": {}, "style": style}
    for s in range(4):
        for r in range(1, 14):
            sheet[s * h:(s + 1) * h, (r - 1) * w:r * w] = card_face(r, s, w, h, style, figures, seed)
            info["cards"][Card(r, s).name(style)] = [(r - 1) * w, s * h, w, h]
    for j in range(jokers):
        sheet[4 * h:5 * h, j * w:(j + 1) * w] = card_face(0, j, w, h, style)
        info["cards"][Card(0, j).name(style)] = [j * w, 4 * h, w, h]
    sheet[4 * h:5 * h, 12 * w:13 * w] = card_back(back_seed, w, h)
    info["back"] = [12 * w, 4 * h, w, h]
    return sheet, info


# --------------------------------------------------------------------------- cards for your own game

FRAMES = {"common": (150, 150, 156), "uncommon": (70, 150, 90), "rare": (60, 110, 210), "epic": (150, 70, 200),
          "legend": (226, 160, 40)}
KINDS = {"creature": (120, 80, 50), "spell": (60, 70, 140), "relic": (110, 110, 120), "land": (60, 110, 60)}


def game_card(title, text="", cost=None, stats=None, art=None, kind="creature", rarity="common", seed=0,
              w=180, h=None, colour=None):
    """A card for a card game of your own: a frame (its colour by kind, its edge by rarity), the title, a
    cost gem, the picture (art: an RGBA image, or an emblem made from the seed), a box of rules text (wrapped
    to fit) and stats (attack, health) in the bottom corners. RGBA, w x h (h defaults to 7/5 of w)."""
    from . import emblems
    h = h or int(round(w * 1.4))
    base = np.array(colour or KINDS.get(kind, (100, 100, 100)), float)
    edge = FRAMES.get(rarity, FRAMES["common"])
    img, x, y, d = _blank(w, h, paper=tuple(base), edge=(20, 20, 24), radius=w * 0.05)
    ui._over(img, edge, ui._cov(np.abs(d + w * 0.025) - w * 0.012))
    # a faint grain over the frame
    grain = ui._noise(h, w, seed, 7.0)
    img[..., :3] = np.clip(img[..., :3] + grain[..., None] * (img[..., 3:4] > 0.5), 0, 255)
    m = w * 0.06
    sc = max(1, int(w / 90))
    # title bar
    tb = ui.sd_box(x, y, w / 2, m + h * 0.045, w / 2 - m, h * 0.045, w * 0.02)
    ui._over(img, (236, 228, 206), ui._cov(tb))
    ui._over(img, (40, 34, 30), ui._cov(np.abs(tb) - 0.6))
    room = w - 2 * m - w * 0.06 - (w * 0.14 if cost is not None else 0)
    ts = sc
    while ts > 1 and len(str(title)) * 6 * ts > room:
        ts -= 1
    t = ui.text(str(title)[:int(room / (6 * ts))], ts, (30, 26, 22), outline=None)
    _paste(img, t, m + w * 0.04 + (w * 0.14 if cost is not None else 0), m + h * 0.045 - t.shape[0] / 2)
    # picture
    ay0, ay1 = m + h * 0.1, h * 0.55
    aw, ah = int(w - 2 * m), int(ay1 - ay0)
    ab = ui.sd_box(x, y, w / 2, (ay0 + ay1) / 2, aw / 2, ah / 2, 1.0)
    if art is None:
        sky = np.array(emblems.design(seed)["secondary"], float)
        grad = (y - ay0) / max(1, ah)
        back = sky * (1.15 - 0.5 * grad[..., None])
        ui._over_rgb(img, np.clip(back, 0, 255), ui._cov(ab))
        es = int(min(aw, ah) * 0.85)
        em, _ = emblems.emblem(seed, None, es)
        _paste(img, em, (w - es) / 2, (ay0 + ay1) / 2 - es / 2)
    else:
        a = np.asarray(art)
        if a.shape[2] == 3:
            a = np.concatenate([a, np.full(a.shape[:2] + (1,), 255, np.uint8)], 2)
        H, W = a.shape[:2]
        k = max(aw / W, ah / H)                      # cover the window, cropping the middle
        cw, ch = int(round(aw / k)), int(round(ah / k))
        crop = a[(H - ch) // 2:(H - ch) // 2 + ch, (W - cw) // 2:(W - cw) // 2 + cw]
        _paste(img, _resize(crop, aw, ah), m, ay0)
    ui._over(img, (24, 20, 18), ui._cov(np.abs(ab) - 0.8))
    # kind line and text box
    kl = ui.text(kind.upper(), sc, (240, 232, 210), outline=(20, 18, 16))
    _paste(img, kl, m + 2, ay1 + h * 0.012)
    by0 = ay1 + h * 0.012 + kl.shape[0] + h * 0.01
    r = w * 0.085
    by1 = h - m - (r * 1.3 if stats else h * 0.04)
    bx = ui.sd_box(x, y, w / 2, (by0 + by1) / 2, w / 2 - m, (by1 - by0) / 2, w * 0.02)
    ui._over(img, (238, 232, 214), ui._cov(bx))
    ui._over(img, (60, 50, 40), ui._cov(np.abs(bx) - 0.6))
    bs = max(1, int(w / 160))
    cols = int((w - 2 * m - 8) / (6 * bs))
    for i, line in enumerate(_wrap(text, cols)[:int((by1 - by0 - 6) / (9 * bs))]):
        if not line:
            continue                            # a card with nothing to say
        g = ui.text(line, bs, (34, 30, 26), outline=None)
        _paste(img, g, m + 5, by0 + 4 + i * 9 * bs)
    # cost and stats
    if cost is not None:
        cg = ui.sd_circle(x, y, m + r * 0.9, m + h * 0.045, r)
        ui._over(img, (40, 90, 200), ui._cov(cg))
        ui._over(img, (230, 236, 250), ui._cov(np.abs(cg) - 0.9))
        g = ui.text(cost, sc * 2 if w >= 140 else sc, (255, 255, 255), outline=(10, 20, 60))
        _paste(img, g, m + r * 0.9 - g.shape[1] / 2, m + h * 0.045 - g.shape[0] / 2)
    if stats:
        for i, (val, col) in enumerate(zip(stats, ((200, 150, 40), (190, 40, 40)))):
            cx = m + r * 0.9 if i == 0 else w - m - r * 0.9
            cy = h - m - r * 0.3
            sd = ui.sd_polygon(x, y, ui._star(cx, cy, r * 1.05, r * 0.8, 8)) if i == 0 else \
                ui.sd_circle(x, y, cx, cy, r * 0.95)
            ui._over(img, col, ui._cov(sd))
            ui._over(img, (20, 16, 14), ui._cov(np.abs(sd) - 0.8))
            g = ui.text(val, sc * 2 if w >= 140 else sc, (255, 255, 255), outline=(20, 16, 14))
            _paste(img, g, cx - g.shape[1] / 2, cy - g.shape[0] / 2)
    gem = ui.sd_polygon(x, y, [(w / 2, h - m - w * 0.05), (w / 2 + w * 0.035, h - m - w * 0.015),
                               (w / 2, h - m + w * 0.02), (w / 2 - w * 0.035, h - m - w * 0.015)])
    ui._over(img, edge, ui._cov(gem))
    return ui._done(img)


# --------------------------------------------------------------------------- patience (Klondike)

class Klondike:
    """Klondike patience. tableau: 7 piles of [card, face_up]; stock and waste: lists of Cards (the top is
    the end); foundations: 4 lists (one per suit, ace upward). Places are ("waste",), ("found", i) and
    ("tab", i, k) (k: the first card moved from pile i; a destination tab place ignores k).
    move(src, dst) does a legal move and turns up the card it uncovers; draw() turns over draw cards from
    the stock (or puts the waste back when it's empty); moves() lists the legal ones; hint() picks a good
    one (or "draw"); auto() moves what can go up to the foundations; won() when all 52 are up."""

    def __init__(self, seed=0, draw=1):
        self.seed, self.draw_count = seed, draw
        cards = deck(seed)
        self.tableau = []
        for i in range(7):
            pile = [[cards.pop(), False] for _ in range(i + 1)]
            pile[-1][1] = True
            self.tableau.append(pile)
        self.stock, self.waste = cards, []
        self.foundations = [[] for _ in range(4)]
        self.passes, self.moves_made = 0, 0
        self.history = []

    # rules
    @staticmethod
    def stacks(card, onto):
        """Can card go on onto in the tableau (one lower, the other colour)?"""
        return onto.rank == card.rank + 1 and onto.red != card.red

    def founds(self, card, i):
        f = self.foundations[i]
        return card.suit == i and card.rank == (f[-1].rank + 1 if f else 1)

    def cards_at(self, src):
        if src[0] == "waste":
            return [self.waste[-1]] if self.waste else []
        if src[0] == "found":
            f = self.foundations[src[1]]
            return [f[-1]] if f else []
        pile = self.tableau[src[1]]
        k = src[2] if len(src) > 2 else len(pile) - 1
        if k < 0 or k >= len(pile) or not pile[k][1]:
            return []
        return [c for c, _ in pile[k:]]

    def legal(self, src, dst):
        moving = self.cards_at(src)
        if not moving or src[:2] == dst[:2]:
            return False
        if dst[0] == "found":
            return len(moving) == 1 and self.founds(moving[0], dst[1])
        if dst[0] == "tab":
            pile = self.tableau[dst[1]]
            if not pile:
                return moving[0].rank == 13
            return pile[-1][1] and self.stacks(moving[0], pile[-1][0])
        return False

    def move(self, src, dst):
        if not self.legal(src, dst):
            return False
        moving = self.cards_at(src)
        flipped = False
        if src[0] == "waste":
            self.waste.pop()
        elif src[0] == "found":
            self.foundations[src[1]].pop()
        else:
            pile = self.tableau[src[1]]
            del pile[len(pile) - len(moving):]
            if pile and not pile[-1][1]:
                pile[-1][1] = True
                flipped = True
        if dst[0] == "found":
            self.foundations[dst[1]].append(moving[0])
        else:
            self.tableau[dst[1]].extend([c, True] for c in moving)
        self.moves_made += 1
        self.history.append(("move", src, dst, len(moving), flipped))
        return True

    def draw(self):
        if self.stock:
            n = min(self.draw_count, len(self.stock))
            for _ in range(n):
                self.waste.append(self.stock.pop())
            self.history.append(("draw", n))
        elif self.waste:
            self.stock = self.waste[::-1]
            self.waste = []
            self.passes += 1
            self.history.append(("recycle",))
        else:
            return False
        return True

    def undo(self):
        """Takes back the last move or draw."""
        if not self.history:
            return False
        h = self.history.pop()
        if h[0] == "draw":
            for _ in range(h[1]):
                self.stock.append(self.waste.pop())
        elif h[0] == "recycle":
            self.waste = self.stock[::-1]
            self.stock = []
            self.passes -= 1
        else:
            _, src, dst, n, flipped = h
            if dst[0] == "found":
                moving = [self.foundations[dst[1]].pop()]
            else:
                pile = self.tableau[dst[1]]
                moving = [c for c, _ in pile[len(pile) - n:]]
                del pile[len(pile) - n:]
            if src[0] == "waste":
                self.waste.append(moving[0])
            elif src[0] == "found":
                self.foundations[src[1]].append(moving[0])
            else:
                pile = self.tableau[src[1]]
                if flipped:
                    pile[-1][1] = False
                pile.extend([c, True] for c in moving)
            self.moves_made -= 1
        return True

    def sources(self):
        out = [("waste",)] if self.waste else []
        for i, pile in enumerate(self.tableau):
            for k, (_, up) in enumerate(pile):
                if up:
                    out.append(("tab", i, k))
        out += [("found", i) for i in range(4) if self.foundations[i]]
        return out

    def moves(self):
        dsts = [("found", i) for i in range(4)] + [("tab", j) for j in range(7)]
        return [(s, d) for s in self.sources() for d in dsts if self.legal(s, d)]

    def hint(self):
        """A good next move as (src, dst), or "draw" (or None when the stock and waste are spent and
        nothing moves). Prefers foundations, then moves that turn up a hidden card or empty a pile for a king,
        then the waste; it never shuffles a pile back and forth."""
        best, score = None, -1e9
        low = min((len(f) for f in self.foundations), default=0)
        for s, d in self.moves():
            moving = self.cards_at(s)
            c = moving[0]
            sc = 0.0
            if d[0] == "found":
                sc = 100 - c.rank + (30 if c.rank <= low + 2 else 0)
            elif s[0] == "found":
                continue                                    # taking back from a foundation: only when stuck
            elif s[0] == "tab":
                pile = self.tableau[s[1]]
                hidden = s[2] > 0 and not pile[s[2] - 1][1]
                if s[2] == 0:
                    if c.rank == 13:
                        continue                            # a king that's already at the bottom: pointless
                    sc = 40
                elif hidden:
                    sc = 60 + sum(1 for _, up in pile if not up)
                else:
                    # a move inside face-up cards only helps if the card it frees can go up
                    below = pile[s[2] - 1][0]
                    if not any(self.founds(below, i) for i in range(4)):
                        continue
                    sc = 30
                if d[0] == "tab" and not self.tableau[d[1]] and s[2] == 0:
                    continue
            else:                                           # from the waste
                sc = 35 if d[0] == "tab" else 0
                if d[0] == "tab" and not self.tableau[d[1]]:
                    sc = 25
            if sc > score:
                best, score = (s, d), sc
        if best:
            return best
        if self.stock or self.waste:
            return "draw"
        return None

    def auto(self):
        """Moves every card that can go to a foundation (as many times as it can); returns how many moved."""
        n = 0
        while True:
            for s in [("waste",)] + [("tab", i, len(p) - 1) for i, p in enumerate(self.tableau) if p]:
                c = self.cards_at(s)
                if c and self.move(s, ("found", c[0].suit)):
                    n += 1
                    break
            else:
                return n

    def won(self):
        return all(len(f) == 13 for f in self.foundations)

    def play(self, limit=2000, passes=3):
        """Plays by hint() until it wins, runs out of moves or has gone through the stock `passes` times
        without a move; returns won()."""
        last_moves, last_pass = -1, 0
        for _ in range(limit):
            if self.won():
                return True
            h = self.hint()
            if h is None:
                return False
            if h == "draw":
                if not self.stock and self.passes > last_pass:
                    if self.moves_made == last_moves:
                        return False
                    last_moves, last_pass = self.moves_made, self.passes
                if self.passes >= passes + last_pass + 1:
                    return False
                self.draw()
            else:
                self.move(*h)
        return self.won()

    def to_dict(self):
        return {"seed": self.seed, "draw": self.draw_count,
                "tableau": [[[c.name(), up] for c, up in p] for p in self.tableau],
                "stock": [c.name() for c in self.stock], "waste": [c.name() for c in self.waste],
                "foundations": [[c.name() for c in f] for f in self.foundations]}
