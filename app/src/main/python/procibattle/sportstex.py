"""Atlas tiles of sports grounds, stadiums and pools (the "sports" layout)
that no other layout has: mown turf, a baseball infield's dirt, a clay
tennis court, rink ice, blue and green hard courts, pool water, a pool's
lining and its lane-line tiles, stadium seats, a crowd (cut-out), a big
screen, advertising boards (four invented brands, one per band: see
AD_BANDS), team crests (four invented teams, one per quarter: see
CREST_QUADS), the dasher boards of a rink, the yard numbers of a
football field (one per band: see NUMBER_BANDS), white netting (cut-out),
padding, a stadium's name board (four invented grounds: see SIGN_BANDS),
beach-volleyball sand, and the sports equipment's ball skins (pebbled
orange and leather, white, tennis felt, bowling resin), black rubber,
grip tape, a gym mat's vinyl and a racket's strings (cut-out). Needs numpy.

Each painter takes the tile size and a numpy Generator and returns an
n x n x 3 float image (u right, v down), or n x n x 4 for cut-outs.
Names are made up from syllables; no real teams, leagues, brands or logos.
"""

import numpy as np

from . import atlas
from .lettering import made_up_name, small_print
from .malltex import _rgba
from .noise import fbm, mix, rgb, shade, speckle, value_noise_aniso, worley
from .urbantex import _fill, _text, _xy

S = atlas.SPORTS_COLOURS
AD_BANDS = [(0.0, i / 4, 1.0, (i + 1) / 4) for i in range(4)]
SIGN_BANDS = AD_BANDS
CREST_QUADS = [(0.0, 0.0, 0.5, 0.5), (0.5, 0.0, 1.0, 0.5), (0.0, 0.5, 0.5, 1.0), (0.5, 0.5, 1.0, 1.0)]
NUMBERS = ["10", "20", "30", "40", "50"]
NUMBER_BANDS = [(0.3, i / 5, 0.7, (i + 1) / 5) for i in range(5)]
TEAM_COLOURS = [((30, 60, 130), (250, 200, 50)), ((150, 20, 30), (245, 245, 240)), ((20, 100, 60), (240, 240, 240)),
                ((60, 30, 100), (240, 150, 40))]
GROUND_WORDS = ["FIELD", "PARK", "ARENA", "STADIUM"]
_AD_COLOURS = [((220, 30, 40), (255, 255, 255)), ((20, 40, 100), (250, 210, 60)), ((30, 150, 90), (250, 250, 250)),
               ((250, 140, 20), (30, 30, 40))]


def _base(n, name):
    return _fill(n, S[name])


def _rect(x, y, x0, y0, x1, y1):
    return (x >= x0) & (x < x1) & (y >= y0) & (y < y1)


def _name(rng, k=2, limit=7):
    return made_up_name(rng, k, limit)


def _star(x, y, cx, cy, r):
    ang = np.arctan2(y - cy, x - cx)
    return np.hypot(x - cx, y - cy) < r * (0.55 + 0.45 * np.cos(ang * 5))


def turf(n, rng):
    """Mown grass: two stripes of light and dark (the mower's passes),
    fine blades. Tiles side by side make a striped pitch."""
    x, y = _xy(n)
    out = shade(_base(n, "turf"), 0.9 + 0.18 * fbm(n, rng, 8, 3))
    out = np.where((x < 0.5)[..., None], shade(out, 1.1), shade(out, 0.92))
    blades = value_noise_aniso(n, 2, n // 3, rng)
    return np.clip(shade(out, 0.88 + 0.22 * blades) + speckle(n, rng, 6)[:, :, None], 0, 255)


def infield_dirt(n, rng):
    """A baseball infield's raked clay: reddish brown, rake lines, a few
    darker damp patches and pebbles."""
    x, y = _xy(n)
    out = shade(_base(n, "infield_dirt"), 0.88 + 0.2 * fbm(n, rng, 4, 4))
    rake = np.abs(np.sin(y * np.pi * 24 + 2 * fbm(n, rng, 2, 2))) > 0.9
    out[rake] *= 0.92
    out = np.where((rng.random((n, n)) > 0.985)[..., None], rgb((120, 100, 90)), out)
    return np.clip(out + speckle(n, rng, 12)[:, :, None], 0, 255)


def clay_court(n, rng):
    """Crushed brick on a tennis court: orange-red, swept smooth, scuffs."""
    out = shade(_base(n, "clay_court"), 0.92 + 0.12 * fbm(n, rng, 5, 4))
    scuff = fbm(n, rng, 3, 3, stretch=(1, 4)) > 0.68
    out[scuff] *= 1.08
    return np.clip(out + speckle(n, rng, 9)[:, :, None], 0, 255)


def rink_ice(n, rng):
    """Rink ice: white with a faint blue cast, skate marks and a sheen."""
    x, y = _xy(n)
    out = shade(_base(n, "rink_ice"), 0.96 + 0.06 * fbm(n, rng, 3, 4))
    for _ in range(14):
        a, b = rng.random(2)
        ang = rng.uniform(0, np.pi)
        d = np.abs((x - a) * np.sin(ang) - (y - b) * np.cos(ang))
        along = np.abs((x - a) * np.cos(ang) + (y - b) * np.sin(ang))
        out[(d < 0.003) & (along < rng.uniform(0.1, 0.4))] = (200, 214, 226)
    return np.clip(out, 0, 255)


def _hard_court(n, rng, name):
    out = shade(_base(n, name), 0.94 + 0.08 * fbm(n, rng, 6, 3))
    grit = rng.random((n, n))
    out = np.where((grit > 0.93)[..., None], shade(out, 1.1), out)
    return np.clip(out + speckle(n, rng, 5)[:, :, None], 0, 255)


def court_blue(n, rng):
    """An acrylic hard court, blue: smooth with a fine sandy grit."""
    return _hard_court(n, rng, "court_blue")


def court_green(n, rng):
    """An acrylic hard court, green (the run-off round a blue court, or a
    whole outdoor court)."""
    return _hard_court(n, rng, "court_green")


def pool_water(n, rng):
    """Pool water seen from above: bright blue with the wavy light lines
    (caustics) of the sun on the bottom."""
    x, y = _xy(n)
    out = shade(_base(n, "pool_water"), 0.92 + 0.12 * fbm(n, rng, 2, 3))
    f = fbm(n, rng, 4, 4)
    caustic = np.abs(np.sin(f * np.pi * 10)) > 0.9
    out = mix(out, rgb((220, 250, 255))[0, 0], (caustic * 0.55)[..., None])
    return np.clip(out, 0, 255)


def pool_lining(n, rng):
    """Small pale blue mosaic tiles with white grout (pool walls and floors)."""
    x, y = _xy(n)
    k = 8
    fx, fy = (x * k) % 1.0, (y * k) % 1.0
    tone = rng.random((k, k))[np.minimum((y * k).astype(int), k - 1), np.minimum((x * k).astype(int), k - 1)]
    out = shade(_base(n, "pool_lining"), 0.92 + 0.12 * tone)
    out[(fx < 0.07) | (fy < 0.07)] = (226, 236, 238)
    return out


def lane_lines(n, rng):
    """A pool floor tile with a lane's dark stripe down the middle (u across
    the lane, v along it): the stripe tiles end to end."""
    x, y = _xy(n)
    out = pool_lining(n, rng)
    out[np.abs(x - 0.5) < 0.08] = (30, 40, 70)
    return out


def stadium_seats(n, rng):
    """A row of tip-up seats seen from the front and above: two seats per
    tile (u along the row), backs at the top, seat pans below, the
    concrete tread in front."""
    x, y = _xy(n)
    out = shade(_fill(n, (150, 150, 146)), 0.9 + 0.1 * fbm(n, rng, 4, 3))
    seat = S["stadium_seats"]
    for cx in (0.25, 0.75):
        back = _rect(x, y, cx - 0.2, 0.05, cx + 0.2, 0.45)
        pan = _rect(x, y, cx - 0.21, 0.45, cx + 0.21, 0.66)
        out[back] = seat
        out[back & (y < 0.09)] = shade(rgb(seat), 1.25)[0, 0]
        out[pan] = shade(rgb(seat), 0.78)[0, 0]
        out[_rect(x, y, cx - 0.02, 0.66, cx + 0.02, 0.72)] = (60, 60, 64)
    out[y > 0.9] = (120, 120, 116)
    return np.clip(out + speckle(n, rng, 4)[:, :, None], 0, 255)


def crowd(n, rng):
    """Spectators from the front, cut out: four heads and shoulders across
    the tile in mixed shirts, some arms up, scarves in team colours; the
    gaps between them are see-through."""
    x, y = _xy(n)
    out = _fill(n, (60, 60, 60))
    mask = np.zeros((n, n), bool)
    skins = [(240, 200, 170), (200, 150, 110), (150, 100, 70), (100, 70, 50), (230, 180, 150)]
    for k in range(4):
        cx = 0.125 + 0.25 * k + rng.uniform(-0.03, 0.03)
        top = rng.uniform(0.08, 0.2)
        shirt = TEAM_COLOURS[int(rng.integers(4))][int(rng.integers(2))] if rng.random() < 0.6 else \
            tuple(int(c) for c in rng.integers(40, 230, 3))
        body = (np.abs(x - cx) < 0.1 * np.clip((y - top - 0.18) / 0.12 + 0.6, 0.6, 1.0)) & (y > top + 0.2)
        head = np.hypot((x - cx) / 0.055, (y - top - 0.1) / 0.075) < 1
        hair = head & (y < top + 0.07)
        out[body] = shirt
        out[head] = skins[int(rng.integers(len(skins)))]
        out[hair] = tuple(int(c) for c in rng.choice([(40, 30, 20), (90, 60, 30), (200, 170, 100), (20, 20, 20)]))
        mask |= body | head
        if rng.random() < 0.35:
            side = rng.choice([-1, 1])
            arm = (np.abs(x - (cx + side * 0.09)) < 0.025) & (y > top - 0.06) & (y < top + 0.3)
            out[arm] = shirt
            mask |= arm
    return _rgba(np.clip(out, 0, 255), mask)


def jumbotron(n, rng):
    """A stadium's big screen: a frame of lights round a picture of the
    pitch, the two teams' crests and a score."""
    x, y = _xy(n)
    out = _fill(n, (14, 14, 18))
    pic = _rect(x, y, 0.04, 0.06, 0.96, 0.7)
    out[pic] = (60, 140, 70)
    out[pic & (np.abs(x - 0.5) < 0.004)] = (240, 240, 240)
    out[pic & (np.abs(np.hypot(x - 0.5, (y - 0.38) * 1.6) - 0.12) < 0.004)] = (240, 240, 240)
    for k in range(5):
        px, py = rng.uniform(0.15, 0.85), rng.uniform(0.15, 0.6)
        out[np.hypot(x - px, y - py) < 0.018] = TEAM_COLOURS[k % 2][0]
    (a, _), (b, _) = TEAM_COLOURS[0], TEAM_COLOURS[1]
    out[_rect(x, y, 0.04, 0.74, 0.3, 0.95)] = a
    out[_rect(x, y, 0.7, 0.74, 0.96, 0.95)] = b
    _text(out, f"{int(rng.integers(0, 5))} - {int(rng.integers(0, 5))}", (250, 250, 250), 0.5, 0.845, 0.34, 0.15)
    _text(out, _name(rng, 1, 3), (250, 250, 250), 0.17, 0.845, 0.24, 0.1)
    _text(out, _name(rng, 1, 3), (250, 250, 250), 0.83, 0.845, 0.24, 0.1)
    dots = ((x * 64) % 1 < 0.15) | ((y * 64) % 1 < 0.15)
    out[dots] *= 0.8
    return out


def ad_board(n, rng):
    """Four perimeter advertisements, one per band (AD_BANDS): an invented
    brand name and a slogan word on its own colours, a simple mark."""
    x, y = _xy(n)
    out = _fill(n, (30, 30, 30))
    for i, (u0, v0, u1, v1) in enumerate(AD_BANDS):
        bg, fg = _AD_COLOURS[i]
        region = (y >= v0) & (y < v1)
        out[region] = bg
        cy = (v0 + v1) / 2
        out[region & (np.hypot(x - 0.1, (y - cy) * 1.2) < 0.07)] = fg
        out[region & (np.hypot(x - 0.1, (y - cy) * 1.2) < 0.035)] = bg
        _text(out, _name(rng), fg, 0.48, cy, 0.5, 0.15)
        small_print(out, (0.76, cy - 0.05, 0.96, cy + 0.05), fg, rng, lines=2)     # the strapline
    return out


def team_crest(n, rng):
    """Four invented team crests, one per quarter (CREST_QUADS): a shield in
    the team's colours with a star or a stripe and the team's initials."""
    x, y = _xy(n)
    out = _fill(n, (240, 240, 236))
    for i, (u0, v0, u1, v1) in enumerate(CREST_QUADS):
        bg, fg = TEAM_COLOURS[i]
        lx, ly = (x - u0) / (u1 - u0), (y - v0) / (v1 - v0)
        inside = (lx >= 0) & (lx < 1) & (ly >= 0) & (ly < 1)
        width = 0.42 * np.clip((0.95 - ly) / 0.45, 0, 1)
        shield = inside & (np.abs(lx - 0.5) < width) & (ly > 0.06)
        rim = inside & (np.abs(lx - 0.5) < width + 0.04) & (ly > 0.03) & (ly < 0.98) & ~shield
        out[rim] = fg
        out[shield] = bg
        if i % 2:
            out[shield & (np.abs(lx - ly * 0.6 - 0.2) < 0.07)] = fg
        else:
            out[shield & _star(lx, ly, 0.5, 0.33, 0.14)] = fg
        ty = v0 + 0.64 * (v1 - v0)
        out[shield & (np.abs(y - ty) < 0.07)] = bg      # a plain band for the name, off the stripe and star
        _text(out, _name(rng)[:3], fg, (u0 + u1) / 2, ty, 0.26, 0.1)
    return out


def rink_boards(n, rng):
    """The dasher boards round a rink: white, a yellow kick plate along the
    bottom, a band of small invented adverts, scuffed by pucks."""
    x, y = _xy(n)
    out = shade(_base(n, "rink_boards"), 0.96 + 0.05 * fbm(n, rng, 3, 3))
    out[y > 0.86] = (240, 200, 40)
    out[_rect(x, y, 0, 0.0, 1, 0.06)] = (200, 200, 196)
    for k in range(2):
        bg, fg = _AD_COLOURS[int(rng.integers(4))]
        x0 = 0.02 + 0.5 * k
        out[_rect(x, y, x0, 0.28, x0 + 0.46, 0.62)] = bg
        _text(out, _name(rng, 2, 6), fg, x0 + 0.23, 0.45, 0.42, 0.2)     # a margin inside the panel
    for _ in range(40):
        px, py = rng.random(), rng.uniform(0.6, 0.86)
        out[np.hypot(x - px, (y - py) * 2) < 0.006] = (40, 40, 44)
    return np.clip(out, 0, 255)


def yard_numbers(n, rng):
    """A football field's yard numbers, white, cut out (the turf shows
    round them): one number per band (NUMBER_BANDS), 10 to 50."""
    out = _fill(n, (70, 140, 60))
    for i, (u0, v0, u1, v1) in enumerate(NUMBER_BANDS):
        _text(out, NUMBERS[i], (250, 250, 250), 0.5, (v0 + v1) / 2, 0.36, 0.17)
    return _rgba(out, out[..., 0] > 200)


def net_white(n, rng):
    """White netting (goals, the tennis and volleyball nets), cut out: a
    square mesh of cord with knots."""
    x, y = _xy(n)
    k = 10
    fx, fy = (x * k) % 1.0, (y * k) % 1.0
    cord = (fx < 0.12) | (fy < 0.12)
    out = shade(_base(n, "net_white"), 0.9 + 0.1 * fbm(n, rng, 4, 2))
    return _rgba(out, cord)


def padding(n, rng):
    """Vinyl padding (outfield walls, goal posts, gym walls): stitched
    panels of a deep blue with a soft sheen."""
    x, y = _xy(n)
    out = shade(_base(n, "padding"), 0.9 + 0.1 * fbm(n, rng, 2, 3))
    seams = (np.abs(x - 0.5) < 0.006) | (x < 0.006) | (np.abs(y - 0.5) < 0.004)
    out[seams] = (18, 30, 70)
    return np.clip(out, 0, 255)


def stadium_sign(n, rng):
    """Four grounds' name boards, one per band (SIGN_BANDS): an invented name
    over FIELD, PARK, ARENA or STADIUM, a crest at the left."""
    x, y = _xy(n)
    out = _fill(n, (20, 20, 24))
    for i, (u0, v0, u1, v1) in enumerate(SIGN_BANDS):
        bg, fg = TEAM_COLOURS[i]
        region = (y >= v0) & (y < v1)
        out[region] = bg
        out[region & ((y - v0 < 0.012) | (v1 - y < 0.012))] = fg
        cy = (v0 + v1) / 2
        out[region & _star(x, y, 0.1, cy, 0.07)] = fg
        _text(out, _name(rng), fg, 0.58, cy - 0.047, 0.7, 0.095)     # clear of the rules and each other
        _text(out, GROUND_WORDS[i], fg, 0.58, cy + 0.055, 0.7, 0.08)
    return out


def beach_sand(n, rng):
    """Soft, pale sand of a beach-volleyball court: footprints and ripples."""
    x, y = _xy(n)
    out = shade(_base(n, "beach_sand"), 0.9 + 0.14 * fbm(n, rng, 6, 4))
    for _ in range(6):
        px, py = rng.random(2)
        out[np.hypot((x - px) / 0.03, (y - py) / 0.05) < 1] *= 0.9
    return np.clip(out + speckle(n, rng, 8)[:, :, None], 0, 255)


# --------------------------------------------------------------------------- the racing kit's

def race_kerb(n, rng):
    """A kerb's red and white blocks: u across the kerb, v along the track (one red and one white block
    per tile, 1 m each); ridges across it, rubbed dark where tyres run over it."""
    x, y = _xy(n)
    out = np.where((y < 0.5)[..., None], np.array(S["race_kerb"], float), np.array((236, 236, 232), float))
    out = out * (0.92 + 0.08 * np.cos(y * np.pi * 8)[..., None])
    out = shade(out, 0.9 + 0.12 * fbm(n, rng, 8, 3))
    out[x > 0.8] *= 0.8
    return np.clip(out + speckle(n, rng, 6)[:, :, None], 0, 255)


def chequer(n, rng):
    """A chequered flag's black and white squares, 8 by 8 (the start line, flags, the gantry)."""
    x, y = _xy(n)
    on = ((np.floor(x * 8) + np.floor(y * 8)) % 2) == 0
    out = np.where(on[..., None], np.array((240, 240, 236), float), np.array((24, 24, 26), float))
    return np.clip(out + speckle(n, rng, 4)[:, :, None], 0, 255)


def armco(n, rng):
    """A crash barrier from the side: two galvanised W-beam rails (u along, v down), bolts, posts below."""
    x, y = _xy(n)
    out = shade(_fill(n, (70, 74, 70)), 0.9 + 0.1 * fbm(n, rng, 4, 3))
    for top in (0.08, 0.5):
        band = (y >= top) & (y < top + 0.34)
        wave = 0.85 + 0.25 * np.cos((y - top) / 0.34 * 2 * np.pi * 2)
        steel = shade(_fill(n, S["armco"]), 0.92 + 0.1 * fbm(n, rng, 16, 3)) * wave[..., None]
        out = np.where(band[..., None], steel, out)
        bolt = band & (np.hypot((x % 0.25) - 0.125, y - top - 0.17) < 0.018)
        out[bolt] = (110, 112, 112)
    post = (np.abs((x % 0.5) - 0.25) < 0.04) & (y > 0.84)
    out[post] = (96, 98, 100)
    return np.clip(out + speckle(n, rng, 6)[:, :, None], 0, 255)


def tyre_wall(n, rng):
    """Stacked tyres from the side: four rows of treads, a belt of red and white straps round the front."""
    x, y = _xy(n)
    out = shade(_fill(n, S["tyre_wall"]), 0.85 + 0.2 * fbm(n, rng, 8, 3))
    rows = (y * 4) % 1
    out[(rows < 0.08) | (rows > 0.92)] *= 0.5
    tread = (np.abs(((x * 16 + np.floor(y * 4) * 0.5) % 1) - 0.5) < 0.12) & (rows > 0.15) & (rows < 0.85)
    out[tread] *= 0.7
    strap = np.abs(y - 0.5) < 0.05
    out[strap] = np.where(((x * 6) % 1 < 0.5)[strap][:, None], np.array((200, 40, 36), float),
                          np.array((230, 230, 226), float))
    return np.clip(out + speckle(n, rng, 6)[:, :, None], 0, 255)


def carbon(n, rng):
    """Carbon fibre: a fine twill weave catching the light."""
    x, y = _xy(n)
    k = 16
    cell = (np.floor(x * k) + np.floor(y * k)) % 2
    along = np.where(cell == 0, (x * k) % 1, (y * k) % 1)
    out = _fill(n, S["carbon"]) * (0.8 + 0.4 * np.sin(along * np.pi))[..., None]
    return np.clip(out + speckle(n, rng, 3)[:, :, None], 0, 255)


def track_dirt(n, rng):
    """A rally stage's packed dirt: two darker ruts along v where wheels run, loose stones between."""
    x, y = _xy(n)
    out = shade(_base(n, "track_dirt"), 0.85 + 0.25 * fbm(n, rng, 6, 4))
    for cx in (0.27, 0.73):
        rut = np.exp(-((x - cx) / 0.08) ** 2)
        out *= (1 - 0.18 * rut)[..., None]
    stones = speckle(n, rng, 18) > 14
    out[stones] = (176, 160, 140)
    return np.clip(out + speckle(n, rng, 8)[:, :, None], 0, 255)


def race_numbers(n, rng):
    """Racing numbers 1 to 9, a black number on a white roundel in each cell of a 3 x 3 grid
    (NUMBER_ROUNDELS[k] is number k + 1's (u0, v0, u1, v1))."""
    x, y = _xy(n)
    out = _fill(n, (30, 30, 34))
    for k, (u0, v0, u1, v1) in enumerate(NUMBER_ROUNDELS):
        cx, cy = (u0 + u1) / 2, (v0 + v1) / 2
        out[np.hypot(x - cx, y - cy) < (u1 - u0) * 0.47] = (240, 240, 236)
        _text(out, str(k + 1), (20, 20, 24), cx, cy, (u1 - u0) * 0.5, (v1 - v0) * 0.6)
    return out


# --------------------------------------------------------------------------- sports equipment

def _pebbled(n, rng, name, depth=0.16):
    """A grained ball skin: small raised pebbles catching the light."""
    f1, _, _ = worley(n, 18, rng)
    bumps = np.clip(1 - f1 * 1.6, 0, 1)
    return shade(_base(n, name), 0.86 + depth * bumps + 0.06 * fbm(n, rng, 4, 3))


def ball_orange(n, rng):
    """A basketball's pebbled orange rubber (the black seams are the model's)."""
    return np.clip(_pebbled(n, rng, "ball_orange") + speckle(n, rng, 4)[:, :, None], 0, 255)


def ball_leather(n, rng):
    """Brown pebbled leather: gridiron balls, medicine balls, gloves."""
    return np.clip(_pebbled(n, rng, "ball_leather", 0.22) + speckle(n, rng, 5)[:, :, None], 0, 255)


def ball_white(n, rng):
    """Smooth white ball leather with a faint grain and scuffs."""
    out = shade(_base(n, "ball_white"), 0.95 + 0.06 * fbm(n, rng, 6, 4))
    scuff = fbm(n, rng, 6, 3, stretch=(1, 3)) > 0.8
    out[scuff] *= 0.97
    return np.clip(out + speckle(n, rng, 3)[:, :, None], 0, 255)


def felt_yellow(n, rng):
    """A tennis ball's fuzzy yellow-green felt: soft, fibrous noise."""
    out = shade(_base(n, "felt_yellow"), 0.88 + 0.16 * fbm(n, rng, 16, 3))
    return np.clip(out + speckle(n, rng, 14)[:, :, None], 0, 255)


def bowling_swirl(n, rng):
    """Polished resin swirled with lighter veins, a glossy highlight band."""
    x, y = _xy(n)
    warp = fbm(n, rng, 3, 4)
    vein = np.abs(np.sin((x + y + 1.8 * warp) * np.pi * 3)) ** 6
    out = mix(_base(n, "bowling_swirl"), rgb((120, 150, 220)), vein * 0.55)
    return np.clip(shade(out, 0.92 + 0.12 * (1 - y)), 0, 255)


def rubber_black(n, rng):
    """Matt black rubber: weight plates, pucks, handles. Fine grain, no shine."""
    out = shade(_base(n, "rubber_black"), 0.9 + 0.2 * fbm(n, rng, 10, 3))
    return np.clip(out + speckle(n, rng, 6)[:, :, None], 0, 255)


def grip_tape(n, rng):
    """Gritty black grip tape: skateboard decks, wrapped handles."""
    out = shade(_base(n, "grip_tape"), 0.85 + 0.15 * fbm(n, rng, 8, 2))
    grit = rng.random((n, n)) > 0.9
    out[grit] = (70, 70, 74)
    return np.clip(out, 0, 255)


def foam_mat(n, rng):
    """A gym mat's vinyl over foam: a soft sheen and a stitched border."""
    x, y = _xy(n)
    out = shade(_base(n, "foam_mat"), 0.92 + 0.08 * fbm(n, rng, 3, 3) + 0.06 * (1 - y))
    edge = (np.minimum(np.minimum(x, 1 - x), np.minimum(y, 1 - y)) < 0.03)
    out[edge] *= 0.8
    return np.clip(out, 0, 255)


def string_bed(n, rng):
    """A racket's strings, cut out: a tight square weave of pale nylon."""
    x, y = _xy(n)
    k = 14
    fx, fy = (x * k) % 1.0, (y * k) % 1.0
    cord = (fx < 0.16) | (fy < 0.16)
    over = ((np.floor(x * k) + np.floor(y * k)) % 2 == 0)
    out = shade(_base(n, "string_bed"), np.where(over & (fx < 0.16), 1.0, 0.85))
    return _rgba(out, cord)


def _paint(name):
    def painter(n, rng):
        x, y = _xy(n)
        out = shade(_base(n, name), 1.05 - 0.15 * y + 0.04 * fbm(n, rng, 4, 2))
        return np.clip(out, 0, 255)
    painter.__name__ = name
    painter.__doc__ = f"Glossy {name.split('_')[1]} race paint, lighter at the top."
    return painter


NUMBER_ROUNDELS = [(c / 3, r / 3, (c + 1) / 3, (r + 1) / 3) for r in range(3) for c in range(3)]
RACE_PAINTS = ["race_red", "race_blue", "race_green", "race_orange", "race_purple", "race_silver", "car_white",
               "car_yellow", "car_black"]
_PAINTERS = [_paint(p) for p in RACE_PAINTS[:6]]

PAINTERS = {f.__name__: f for f in (
    turf, infield_dirt, clay_court, rink_ice, court_blue, court_green, pool_water, pool_lining, lane_lines,
    stadium_seats, crowd, jumbotron, ad_board, team_crest, rink_boards, yard_numbers, net_white, padding,
    stadium_sign, beach_sand, race_kerb, chequer, armco, tyre_wall, carbon, track_dirt, race_numbers, *_PAINTERS,
    ball_orange, ball_leather, ball_white, felt_yellow, bowling_swirl, rubber_black, grip_tape, foam_mat,
    string_bed)}
