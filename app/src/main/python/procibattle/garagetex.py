"""Atlas tiles of the garage layout (the vehicles kit) that no other atlas
has. Paint (metal-flake finishes in more colours and a matte olive), tyres
(a road tread's grooves and an off-road tread's blocks), metals (brushed
aluminium, a heat-blued exhaust, an engine's cooling fins, a bike chain, a
drilled brake disc, a chrome truck grille), the cab (pleated vinyl, a
number plate, a headlamp's reflector and a tail lamp's prisms) and the
trailers and bodies (ribbed aluminium sides, a reefer's riveted panels, a
tanker's polished shell with weld bands, a deck of planks on steel rails,
conspicuity tape, a mud flap, a dump bed's scraped paint, a refuse truck's
grimy green, a camper's fibreglass with a stripe and three invented
liveries: a freight line, an ice-cream van and a food truck). Needs numpy.

Each painter takes the tile size and a numpy Generator and returns an
n x n x 3 float image, u right and v down. Round parts (tyres, exhausts,
tanks) have u running round them.
"""

import numpy as np

from . import atlas
from .lettering import unblocked
from .noise import fbm, mix, rgb, shade, speckle
from .urbantex import _cov, _fill, _text, _xy

C = atlas.GARAGE_COLOURS


def _tone(n, rng, colour, low=0.9, high=1.06, period=4, grain=4):
    return shade(_fill(n, colour), low + (high - low) * fbm(n, rng, period, 4)) + speckle(n, rng, grain)[:, :, None]


def _flake(n, rng, colour):
    """Car paint: a soft clear-coat sheen down the panel and a fine metallic flake."""
    x, y = _xy(n)
    out = _tone(n, rng, colour, 0.94, 1.04, 3, 0)
    out = shade(out, 1.08 - 0.16 * y)  # lighter where the panel faces the sky
    flake = rng.random((n, n))
    out = out + ((flake > 0.93) * 22 - (flake < 0.05) * 10)[:, :, None]
    return np.clip(out, 0, 255)


def car_orange(n, rng):
    return _flake(n, rng, C["car_orange"])


def car_teal(n, rng):
    return _flake(n, rng, C["car_teal"])


def car_purple(n, rng):
    return _flake(n, rng, C["car_purple"])


def car_cream(n, rng):
    return _flake(n, rng, C["car_cream"])


def car_maroon(n, rng):
    return _flake(n, rng, C["car_maroon"])


def matte_olive(n, rng):
    """Flat military paint: no sheen, faint dust in the low spots."""
    out = _tone(n, rng, C["matte_olive"], 0.88, 1.04, 6, 6)
    dust = np.clip(fbm(n, rng, 5, 4) - 0.55, 0, 1) * 1.6
    return np.clip(mix(out, rgb((150, 140, 110)), dust * 0.5), 0, 255)


# --------------------------------------------------------------------------- tyres

def tyre_road(n, rng):
    """A road tyre's tread: four grooves round it (along u) and sipes across the ribs."""
    x, y = _xy(n)
    out = _tone(n, rng, C["tyre_road"], 0.9, 1.05, 6, 5)
    groove = np.zeros((n, n), bool)
    for g in (0.2, 0.4, 0.6, 0.8):
        groove |= np.abs(y - g) < 0.028
    sipe = (np.abs(((x * 24 + (y > 0.5) * 0.5) % 1) - 0.5) < 0.06) & ~groove & (np.abs(y - 0.5) < 0.38)
    out[sipe] *= 0.72
    out[groove] *= 0.42
    edge = np.minimum(y, 1 - y) < 0.06  # the shoulders roll off into the wall
    out[edge] *= 0.8
    return np.clip(out, 0, 255)


def tyre_knobby(n, rng):
    """An off-road tread: staggered rubber blocks with dark gaps between."""
    x, y = _xy(n)
    out = _tone(n, rng, C["tyre_knobby"], 0.9, 1.05, 6, 5) * 0.45
    rows = 3
    for r in range(rows):
        cy = (r + 0.5) / rows
        off = 0.5 * (r % 2)
        u = (x * 10 + off) % 1
        block = (np.abs(u - 0.5) < 0.3) & (np.abs(y - cy) < 0.12)
        lit = 1.0 + 0.25 * (0.5 - np.abs(u - 0.5)) - 0.4 * np.clip((y - cy) / 0.12, 0, 1)
        out = np.where(block[..., None], _fill(n, C["tyre_knobby"]) * lit[..., None], out)
    return np.clip(out + speckle(n, rng, 5)[:, :, None], 0, 255)


# --------------------------------------------------------------------------- metal

def brushed_alu(n, rng):
    """Brushed aluminium: fine streaks along u and a soft band of light."""
    x, y = _xy(n)
    streak = rng.random((n, 1)) * 0.1 + rng.random((n, n)) * 0.04
    out = _fill(n, C["brushed_alu"]) * (0.92 + streak)[..., None]
    out = shade(out, 1.0 + 0.12 * np.exp(-((y - 0.35) / 0.15) ** 2))
    return np.clip(out, 0, 255)


def exhaust_pipe(n, rng):
    """Chrome that heat has turned gold and blue towards the engine end (v = 0)."""
    x, y = _xy(n)
    out = _fill(n, C["exhaust_pipe"]) * (0.8 + 0.35 * np.exp(-((x - 0.3) / 0.12) ** 2))[..., None]
    heat = np.clip(1.0 - y * 1.6, 0, 1)
    tint = np.where((heat > 0.55)[..., None], rgb((120, 110, 200)), rgb((210, 170, 90)))
    out = mix(out, tint * (0.8 + 0.3 * np.exp(-((x - 0.3) / 0.12) ** 2))[..., None], (heat * 0.6)[..., None])
    return np.clip(out + speckle(n, rng, 3)[:, :, None], 0, 255)


def engine_fins(n, rng):
    """An air-cooled cylinder's fins: bright edges, dark gaps, along v."""
    x, y = _xy(n)
    k = (y * 10) % 1
    fin = np.clip(1 - np.abs(k - 0.35) / 0.3, 0, 1)
    out = _tone(n, rng, C["engine_fins"], 0.9, 1.05, 4, 4) * (0.35 + 0.8 * fin)[..., None]
    return np.clip(out, 0, 255)


def bike_chain(n, rng):
    """Chain along u: alternating plates with round pins."""
    x, y = _xy(n)
    out = _fill(n, (40, 40, 42)) + speckle(n, rng, 4)[:, :, None]
    u = (x * 8) % 1
    plate = (np.abs(y - 0.5) < 0.3) & (np.abs(u - 0.5) < 0.42)
    inner = (np.floor(x * 8) % 2) == 0
    col = np.where(inner[..., None], rgb(C["bike_chain"]), rgb(np.array(C["bike_chain"]) * 0.75))
    out = np.where(plate[..., None], col * (1.1 - 0.4 * np.abs(y - 0.4))[..., None], out)
    for cx in (0.08, 0.92):
        pin = np.hypot(u - cx, y - 0.5) < 0.1
        out[pin] = (190, 190, 186)
    return np.clip(out, 0, 255)


def disc_brake(n, rng):
    """A drilled brake disc: a polished ring with a hub, holes and machining rings."""
    x, y = _xy(n)
    r = np.hypot(x - 0.5, y - 0.5)
    a = np.arctan2(y - 0.5, x - 0.5)
    out = _fill(n, (30, 30, 32))
    ring = (r > 0.26) & (r < 0.49)
    disc = _fill(n, C["disc_brake"]) * (0.9 + 0.1 * np.sin(r * 140))[..., None]
    out = np.where(ring[..., None], disc, out)
    for k in range(18):
        for rr in (0.33, 0.42):
            ang = k * np.pi / 9 + rr * 2
            hole = np.hypot(x - 0.5 - rr * np.cos(ang), y - 0.5 - rr * np.sin(ang)) < 0.022
            out[hole] = (24, 24, 26)
    hub = r <= 0.26
    out[hub] = np.array(C["brushed_alu"], float) * 0.85
    for k in range(5):
        ang = k * np.pi * 2 / 5
        bolt = np.hypot(x - 0.5 - 0.16 * np.cos(ang), y - 0.5 - 0.16 * np.sin(ang)) < 0.03
        out[bolt] = (60, 60, 64)
    out[r > 0.49] = (30, 30, 32)
    del a
    return np.clip(out + speckle(n, rng, 3)[:, :, None], 0, 255)


def truck_grille(n, rng):
    """A big rig's grille: chrome vertical bars over a black mesh, a chrome surround."""
    x, y = _xy(n)
    out = _fill(n, (24, 24, 26)) + speckle(n, rng, 6)[:, :, None]
    mesh = ((x * 32) % 1 < 0.2) | ((y * 32) % 1 < 0.2)
    out[mesh] = (50, 50, 52)
    bar = ((x * 9) % 1) < 0.42
    shine = 150 + 90 * np.sin(((x * 9) % 1) / 0.42 * np.pi)
    out[bar] = np.stack([shine, shine, shine * 1.03], -1)[bar]
    frame = (np.minimum(x, 1 - x) < 0.05) | (np.minimum(y, 1 - y) < 0.05)
    out[frame] = (226, 228, 232)
    return np.clip(out, 0, 255)


# --------------------------------------------------------------------------- the cab

def seat_vinyl(n, rng):
    """Pleated vinyl: puffed tubes along v with stitched seams."""
    x, y = _xy(n)
    k = (x * 5) % 1
    puff = 0.75 + 0.35 * np.sin(k * np.pi)
    out = _tone(n, rng, C["seat_vinyl"], 0.95, 1.05, 4, 3) * puff[..., None]
    seam = np.abs(k - 0.0) < 0.04
    stitch = seam & ((y * 24) % 1 < 0.5)
    out[stitch] = np.array(C["seat_vinyl"], float) * 1.5
    return np.clip(out, 0, 255)


def number_plate(n, rng):
    """A plate: white with a thin border and made-up letters and digits."""
    x, y = _xy(n)
    out = _fill(n, C["number_plate"])
    border = (np.minimum(x, 1 - x) < 0.04) | (np.minimum(y, 1 - y) < 0.12)
    out[border] = (30, 30, 34)
    letters = "ABCDEFGHJKLMNPRSTVWXYZ"
    s = unblocked(lambda r: "".join(letters[r.integers(len(letters))] for _ in range(2)) + str(r.integers(10, 99))
                  + " " + "".join(letters[r.integers(len(letters))] for _ in range(3)), rng)
    _text(out, s, (20, 20, 24), 0.5, 0.5, 0.86, 0.5)
    return np.clip(out + speckle(n, rng, 3)[:, :, None], 0, 255)


def headlamp(n, rng):
    """A headlamp lens: a bright bulb in a ringed reflector."""
    x, y = _xy(n)
    r = np.hypot(x - 0.5, y - 0.5)
    out = _fill(n, C["headlamp"]) * (1.0 - 0.25 * r)[..., None]
    rings = (np.sin(r * 60) > 0.6) & (r > 0.12)
    out[rings] *= 0.88
    out = mix(out, rgb((255, 255, 250)), np.exp(-(r / 0.12) ** 2)[..., None])
    return np.clip(out, 0, 255)


def tail_lamp(n, rng):
    """A tail lamp: red prisms in a honeycomb, a brighter centre."""
    x, y = _xy(n)
    out = _fill(n, C["tail_lamp"])
    k = 10
    hx = (x * k + (np.floor(y * k) % 2) * 0.5) % 1
    hy = (y * k) % 1
    facet = 0.75 + 0.45 * (1 - np.hypot(hx - 0.5, hy - 0.5) * 1.6)
    out = out * facet[..., None]
    out = mix(out, rgb((255, 150, 140)), (np.exp(-np.hypot(x - 0.5, y - 0.5) ** 2 / 0.05) * 0.4)[..., None])
    return np.clip(out, 0, 255)


# --------------------------------------------------------------------------- trailers and bodies

def corrugated_alu(n, rng):
    """A trailer's ribbed aluminium side: vertical ribs (along v), a rivet rail top and bottom."""
    x, y = _xy(n)
    rib = 0.82 + 0.25 * np.sin(x * np.pi * 2 * 12)
    out = _tone(n, rng, C["corrugated_alu"], 0.94, 1.04, 4, 3) * rib[..., None]
    for ry in (0.04, 0.96):
        rail = np.abs(y - ry) < 0.035
        out[rail] = np.array(C["corrugated_alu"], float) * 0.85
        rivet = rail & ((x * 16) % 1 < 0.25)
        out[rivet] = (220, 222, 226)
    grime = np.clip(y - 0.6, 0, 1) * (0.5 + fbm(n, rng, 6, 3))
    return np.clip(mix(out, rgb((90, 84, 72)), grime[..., None] * 0.35), 0, 255)


def reefer_panel(n, rng):
    """A refrigerated trailer's smooth white panels joined by riveted seams."""
    x, y = _xy(n)
    out = _tone(n, rng, C["reefer_panel"], 0.95, 1.02, 3, 3)
    for sx in (0.0, 0.5, 1.0):
        seam = np.abs(x - sx) < 0.012
        out[seam] *= 0.8
        rivet = (np.abs(x - sx - 0.025) < 0.01) & ((y * 12) % 1 < 0.3)
        out[rivet] = (170, 172, 176)
    return np.clip(out, 0, 255)


def tanker_steel(n, rng):
    """A tanker's polished shell: bright reflections round it (along u), weld bands across it."""
    x, y = _xy(n)
    refl = 0.75 + 0.35 * np.exp(-((x - 0.25) / 0.08) ** 2) + 0.2 * np.exp(-((x - 0.7) / 0.05) ** 2)
    out = _fill(n, C["tanker_steel"]) * refl[..., None]
    for wy in (0.0, 0.5, 1.0):
        weld = np.abs(y - wy) < 0.018
        out[weld] *= 0.7
    return np.clip(out + speckle(n, rng, 3)[:, :, None], 0, 255)


def trailer_deck(n, rng):
    """A flatbed's deck: hardwood planks along v between steel rails."""
    x, y = _xy(n)
    k = (x * 6) % 1
    plank = np.floor(x * 6)
    out = _fill(n, C["trailer_deck"]) * (0.85 + 0.08 * np.sin(plank * 7.1))[..., None]
    out = shade(out, 0.9 + 0.15 * fbm(n, rng, 8, 3))
    out[k < 0.04] *= 0.55
    rail = np.minimum(x, 1 - x) < 0.04
    out[rail] = (70, 72, 76)
    bolt = (np.abs(k - 0.5) < 0.04) & ((y * 4) % 1 < 0.05)
    out[bolt] = (60, 60, 60)
    return np.clip(out, 0, 255)


def conspicuity_tape(n, rng):
    """Reflective red and white tape (blocks along u)."""
    x, y = _xy(n)
    red = ((x * 4) % 1) < 0.5
    out = np.where(red[..., None], rgb((210, 30, 36)), rgb((240, 240, 236))) * np.ones((n, n, 1))
    prism = ((x * 40 + y * 40) % 1) < 0.5
    out[prism] *= 0.92
    return np.clip(out, 0, 255)


def mud_flap(n, rng):
    """A rubber mud flap with a reflector and a made-up maker's name."""
    x, y = _xy(n)
    out = _tone(n, rng, C["mud_flap"], 0.9, 1.05, 6, 6)
    sag = 0.85 + 0.15 * np.sin(x * np.pi)
    out *= sag[..., None]
    refl = (np.abs(x - 0.5) < 0.35) & (np.abs(y - 0.18) < 0.06)
    out[refl] = (230, 60, 40)
    _text(out, "TREDLO", (170, 170, 170), 0.5, 0.75, 0.8, 0.14)
    return np.clip(out, 0, 255)


def dump_yellow(n, rng):
    """A dump bed's yellow, scraped bare and rusty where loads slide."""
    out = _tone(n, rng, C["dump_yellow"], 0.88, 1.04, 5, 6)
    x, y = _xy(n)
    scrape = (rng.random((1, n)) > 0.8) * np.clip(fbm(n, rng, 4, 3) * 2 - 0.9, 0, 1)
    out = mix(out, rgb((120, 100, 80)), scrape[..., None] if scrape.ndim == 2 else scrape)
    rust = np.clip(fbm(n, rng, 7, 4) - 0.62, 0, 1) * 3
    return np.clip(mix(out, rgb((140, 70, 30)), rust[..., None] * 0.6), 0, 255)


def refuse_green(n, rng):
    """A refuse truck's green: streaks of grime running down (along v)."""
    x, y = _xy(n)
    out = _tone(n, rng, C["refuse_green"], 0.9, 1.04, 4, 5)
    streak = np.clip(rng.random((1, n)) - 0.7, 0, 1) * 3.0 * y
    return np.clip(mix(out, rgb((70, 64, 50)), streak[..., None] * 0.6), 0, 255)


def camper_white(n, rng):
    """Fibreglass with a two-tone stripe a third of the way up."""
    x, y = _xy(n)
    out = _tone(n, rng, C["camper_white"], 0.96, 1.02, 3, 2)
    out[np.abs(y - 0.62) < 0.05] = (40, 110, 160)
    out[np.abs(y - 0.7) < 0.02] = (230, 140, 40)
    return np.clip(out, 0, 255)


def _livery(n, rng, base, band, name, ink, sub=None):
    x, y = _xy(n)
    out = _tone(n, rng, base, 0.97, 1.02, 3, 2)
    swoosh = np.abs(y - (0.72 - 0.25 * x + 0.06 * np.sin(x * 6))) < 0.07
    out[swoosh] = band
    _text(out, name, ink, 0.5, 0.27, 0.9, 0.18)      # above the swoosh, which rises to 0.38 at the right
    if sub:
        _text(out, sub, ink, 0.5, 0.9, 0.94, 0.085)
    return np.clip(out, 0, 255)


def livery_freight(n, rng):
    """An invented freight line's trailer side: a name and a swoosh."""
    return _livery(n, rng, C["livery_freight"], (200, 40, 40), "HAULWAY", (30, 50, 110), "COAST TO COAST")


def livery_icecream(n, rng):
    """An ice-cream van's side: pastel, a cone and a scalloped band."""
    x, y = _xy(n)
    out = _tone(n, rng, C["livery_icecream"], 0.97, 1.02, 3, 2)
    scallop = y < 0.12 + 0.05 * np.abs(np.sin(x * np.pi * 8))
    out[scallop] = (240, 120, 160)
    cone = (np.abs(x - 0.25) < 0.1 * (0.85 - y) / 0.35) & (y > 0.5) & (y < 0.85)
    out[cone] = (220, 170, 100)
    lattice = cone & (((x + y) * 30) % 1 < 0.2)
    out[lattice] = (180, 120, 60)
    for k, (cx, col) in enumerate(((0.21, (250, 220, 230)), (0.29, (150, 220, 190)), (0.25, (250, 200, 220)))):
        scoop = np.hypot(x - cx, y - (0.46 - 0.07 * (k == 2))) < 0.07
        out[scoop] = col
    _text(out, "FROSTY", (200, 60, 110), 0.68, 0.42, 0.5, 0.18)
    _text(out, "TREATS", (60, 140, 160), 0.68, 0.64, 0.5, 0.14)
    return np.clip(out, 0, 255)


def livery_food(n, rng):
    """A food truck's side: a chalk menu panel and a striped band."""
    x, y = _xy(n)
    out = _tone(n, rng, C["livery_food"], 0.96, 1.03, 3, 2)
    band = ((x * 10) % 1 < 0.5) & (y > 0.86)
    out[band] = (240, 240, 230)
    board = (np.abs(x - 0.5) < 0.38) & (np.abs(y - 0.45) < 0.32)
    out[board] = (40, 46, 44)
    _text(out, "GRILL", (240, 200, 80), 0.5, 0.24, 0.6, 0.14)
    for k in range(4):
        line = board & (np.abs(y - (0.42 + 0.08 * k)) < 0.012) & (np.abs(x - 0.5) < 0.3)
        out[line] = (220, 220, 210)
    return np.clip(out, 0, 255)


PAINTERS = {k: v for k, v in globals().items() if k in C}
_ = _cov
