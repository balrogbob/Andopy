"""Lettering on textures: the rules painted words follow, made-up names, and small print.

Painters draw real words (STOP, HOTEL, FIRE STATION), made-up names (shops, ships, schools), codes
(registrations, numbers) and pseudo-text (lines of small print that read as writing without being
read). This module holds what they share and what `procibattle.audit.text_report` checks:

    from procibattle import lettering
    lettering.made_up_name(rng)              # "ZOBEL": pronounceable, never a blocked word
    lettering.classify("FIRE STATION")       # "words"  (or "name", "code", "number", "jumble")
    lettering.contrast((255, 255, 255), (196, 30, 36))     # WCAG contrast ratio, here 5.3
    lettering.small_print(img, (0.1, 0.2, 0.9, 0.6), (40, 40, 44), rng, lines=4)

The rules, at the tile size games use (TILE, 64 px):
  - text is at least READABLE_PX tall (the 5 x 7 font anti-aliased; CRISP_PX and up it is pixel-sharp);
    anything smaller is small print, drawn as pseudo-text rather than as letters too small to read
  - its contrast with what lies under it is at least MIN_CONTRAST
  - it stays inside its tile, off other text, and clear of lines and edges (a 1 px ring round it
    stays mostly the colour of its ground: MAX_CROWD)
  - it is upper case (the font has no lower case) and uses only the font's glyphs
  - each word is a real word from WORDS, a made-up name that can be said, a number or a code;
    never a jumble of letters, and never a real brand, trademark or rude word (BLOCKED)
"""

import re

import numpy as np

TILE = 64             # the tile size the rules are measured at (andopy's atlases)
READABLE_PX = 5       # smallest cap height (px at TILE) for letters
CRISP_PX = 7          # the 5 x 7 font at 1:1 or more: no blur
MIN_CONTRAST = 3.0    # WCAG ratio for large text
PSEUDO_CONTRAST = 1.4  # small print is texture: it only has to show
MAX_CROWD = 0.35      # share of any side of the 1 px ring round a string that may be a line or an edge

SYLLABLES = ["ZO", "KA", "LU", "MI", "RO", "VEX", "NOR", "TA", "QUI", "BEL", "OX", "DY", "FIZ", "GRO", "SOL",
             "MAR", "KEN", "TRI", "ELO", "PIX", "ORA", "NU", "SIM", "VA", "LO", "TEM", "DRA", "PEL", "SAR"]

# Real words the painters write. Spelled in British English, as the rest of procibattle is.
WORDS = set("""
A ABC AIR AMBULANCE AND ARENA ASSAYER BAIT BAKERY BANK BARBER BOOKS BUILD CAFE CARD CENTRE CHURCH CLINIC
COACH COAST COLLEGE COMING CONSTRUCT CREAM DEF DEPT DINER DOCK ELEMENTARY ELEMENTS ELM EMERGENCY EXIT
FEED FIELD FIRE FIRST FLOWERS FOODS FREIGHT FROSTY FUEL GEN GO GRILL GROCER GROCERY GROUP GUEST HALL
HARBOUR HARDWARE HIGH HILL HOME HOSPITAL HOTEL ICE KING LAKE LINE LIVE LIVERY MAIN MEDICAL
MIDDLE MILL MOBILE MOTEL NEW NO NOODLES OAK OPEN PARK PERIOD PHARMACY POLICE POST REWARD RESCUE RIVER
SAFETY SALE SALOON SCHOOL SEED SHERIFF SONS SOON ST STADIUM STATION STOP STORE TAXI TICKETS TO TOWN
TOYS TREATS WANTED WIN WORKS WOW X Y Z
AHEAD ANCHOR AUTO BAR BUILDING CINEMA COLA FIZZ FUTURE GULL HOMES HOOPLA HOT KEEL KEEP LAUNDRY LUCKY MARKET
JUNIOR INFIRMARY FIREHOUSE OFFICE OFFICES OUT PHASE PIZZA RECORDS RENEWAL SALT SITE SPORT TAILOR TECH TIDE TWO BRINE ROPE
""".split())

# Invented names written into the painters as they are (not made by made_up_name).
NAMES = set("DUNKO GRABBO HAULWAY TOSSA TREDLO WINNA".split())

# Words whose British and American spellings both turn up: always write the first.
SPELLINGS = {"CENTRE": "CENTER", "HARBOUR": "HARBOR", "COLOUR": "COLOR", "THEATRE": "THEATER",
             "TYRES": "TIRES", "METRE": "METER", "GREY": "GRAY"}

# Real brands, trademarks and rude words that made-up names must never spell. Short ones (four
# letters or fewer) are matched as whole words, longer ones anywhere in a name.
BLOCKED = set("""
ACME ADIDAS AMAZON APPLE ARCO ASDA ATARI AUDI AVIS BAYER BIC BMW BOEING BOSCH BP CANON CASIO CHEVRON CISCO
CITGO COKE COLT CONOCO CREST DELL DISNEY DODGE DUNLOP ESSO EXXON FANTA FEDEX FERRARI FIAT FORD FUJI
GAP GE GOOGLE GUCCI GULF HERTZ HONDA HP IBM IKEA INTEL JEEP KFC KIA KODAK LEGO LEVI LEXUS LIDL MARS MAZDA
MOBIL NESTLE NIKE NINTENDO NISSAN NOKIA OPEL PEPSI PEUGEOT PHILIPS PRADA PUMA RENAULT ROLEX SAAB SAMSUNG
SEGA SHELL SONY SPRITE SUBARU SUNOCO TACO TARGET TESCO TESLA TEXACO TOYOTA TWIX UBER VISA VOLVO XEROX
YAMAHA ZARA OXO BIRO TIPEX
ARSE BUM CRAP DAMN DICK FAG FUK FUCK HELL JIZZ KKK NAZI PISS POO POOP PORN SEX SHIT SLUT TIT TITS TWAT WANK
""".split())

_VOWELS = set("AEIOUY")


def contrast(fg, bg):
    """WCAG 2 contrast ratio of two sRGB colours (0-255): 1 (none) to 21 (black on white)."""
    def lum(c):
        c = np.clip(np.asarray(c, float)[:3], 0, 255) / 255.0
        c = np.where(c <= 0.03928, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
        return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
    a, b = sorted((lum(fg), lum(bg)))
    return (b + 0.05) / (a + 0.05)


def ink(colour, under, ratio=MIN_CONTRAST):
    """`colour`, darkened (or lightened, on a dark ground) just enough to stand `ratio` out from `under`."""
    c = np.asarray(colour, float)[:3]
    dark = contrast((0, 0, 0), under) >= contrast((255, 255, 255), under)
    for t in np.linspace(0.0, 1.0, 41):
        out = c * (1 - t) if dark else c + (255 - c) * t
        if contrast(out, under) >= ratio:
            return tuple(int(round(v)) for v in out)
    return (0, 0, 0) if dark else (255, 255, 255)


def pronounceable(word):
    """A made-up name a reader can say: a vowel in every run of four letters, no letter three
    times running, no more than three consonants together."""
    w = re.sub(r"[^A-Z]", "", word.upper())
    if not w:
        return False
    if not any(c in _VOWELS for c in w):
        return False
    if re.search(r"(.)\1\1", w):
        return False
    return not re.search(r"[^AEIOUY]{4}", w)


def blocked(text):
    """The blocked word `text` contains (a brand, trademark or rude word), or None. Short blocked
    words count as whole words; longer ones also inside a made-up name (not inside a real word)."""
    tokens = set(re.findall(r"[A-Z]+", text.upper()))
    squashed = " ".join(w for w in tokens if w not in WORDS)     # real words (MOBILE) are not names
    for b in BLOCKED:
        if b in tokens or (len(b) > 4 and b in squashed):
            return b
    return None


def made_up_name(rng, syllables=None, limit=7, pool=SYLLABLES):
    """An invented name of two or three whole syllables (no more than `limit` letters), never one
    that spells a blocked word."""
    for _ in range(64):
        k = int(rng.integers(2, 4)) if syllables is None else int(syllables)
        name = ""
        for _ in range(k):
            s = pool[int(rng.integers(len(pool)))]
            if len(name) + len(s) > limit and len(name) >= 3:
                break
            name += s
        if not blocked(name) and pronounceable(name):
            return name
    raise RuntimeError("no name found")  # pragma: no cover


def unblocked(make, rng, tries=64):
    """make(rng) again until what it makes spells no blocked word (for random codes and plates)."""
    for _ in range(tries):
        s = make(rng)
        if not blocked(s):
            return s
    raise RuntimeError("only blocked words made")  # pragma: no cover


_NUMBER = re.compile(r"^[$]?[0-9][0-9.,:]*[%C]?$|^[0-9]+ ?[-+=/ ] ?[0-9]+([-+=/][0-9]+)?$")
_CODE_TOKEN = re.compile(r"^[A-Z0-9]{1,4}$")


def classify(text):
    """What a painted string is: "mark" (one letter, digit or sign), "number" (99, 1.99, 02:33, $500, 4 - 4), "words" (every word in
    WORDS), "code" (registrations and marks such as VF-2439, HW26 ZPZ, C25, NO 37), "name" (made-up
    names a reader can say, alone or among real words) or "jumble" (none of these)."""
    t = text.strip().upper()
    if len(t) == 1:
        return "mark"          # a letter, digit or sign on its own: P, A, !, 3
    if _NUMBER.match(t.replace(" ", "")) or _NUMBER.match(t):
        return "number"
    tokens = [w for w in re.split(r"[ &+!?'-]+", t) if w]
    if tokens and all(w in WORDS for w in tokens):
        return "words"
    if any(c.isdigit() for c in t) or re.match(r"^[A-Z]{2}-[A-Z0-9]{3}$", t):
        if all(_CODE_TOKEN.match(w) or w in WORDS for w in tokens):
            return "code"
    if tokens and all(w in WORDS or pronounceable(w) for w in tokens):
        return "name"
    return "jumble"


# --------------------------------------------------------------------------- small print

def small_print(img, box, colour, rng, lines=None, line_px=None, align="left", heading=False):
    """Lines of pseudo-text in `box` (u0, v0, u1, v1 in tile units): words as short strokes with an
    even x-height and word gaps, ragged at the end of each line, the last line short. It reads as
    writing at any size without pretending to be letters. heading=True makes the first line bolder
    and centred. line_px: the stroke height in px (default: what fits `lines`)."""
    from . import urbantex
    n = img.shape[0]
    u0, v0, u1, v1 = box
    x0, x1 = int(round(u0 * n)), int(round(u1 * n))
    y0, y1 = int(round(v0 * n)), int(round(v1 * n))
    height = max(1, y1 - y0)
    if line_px is None:
        line_px = max(1, int(round(height / ((lines or 4) * 2.0))))
    pitch = max(line_px + 1, int(round(line_px * 2.0)))
    count = lines or max(1, height // pitch)
    count = min(count, max(1, (height + pitch - line_px) // pitch))
    c = np.asarray(colour, float)[:3]
    under = img[y0:y1, x0:x1].reshape(-1, 3)
    under = np.median(under, axis=0) if len(under) else None        # what the print lies on
    if under is not None:
        c = np.asarray(ink(c, under, PSEUDO_CONTRAST + 0.2), float)
    word_gap = max(1, int(round(line_px * 0.9)))
    drawn = []
    for i in range(count):
        top = y0 + i * pitch
        if top + line_px > y1:
            break
        width = x1 - x0
        last = i == count - 1
        end = x0 + int(width * (rng.uniform(0.35, 0.65) if last else rng.uniform(0.82, 1.0)))
        if heading and i == 0:
            end = x0 + int(width * rng.uniform(0.45, 0.7))
        span = end - x0
        start = x0 + (width - span) // 2 if (align == "centre" or (heading and i == 0)) else x0
        x = start
        h = line_px + (1 if heading and i == 0 else 0)
        first = True
        while x < start + span or first:
            wl = int(rng.integers(max(2, line_px * 2), max(3, line_px * 6) + 1))
            wl = max(1, min(wl, start + span - x))
            if wl >= 2 or first:
                img[top:top + h, x:x + wl] = img[top:top + h, x:x + wl] * 0.15 + c * 0.85
                drawn.append((x, top, wl, h))
            x += wl + word_gap
            first = False
    if urbantex._logging[0]:
        urbantex.TEXT_LOG.append({"kind": "pseudo", "box": (x0, y0, x1 - x0, y1 - y0), "line_px": line_px, "pitch": pitch,
                           "lines": count, "words": len(drawn), "colour": tuple(c),
                           "under": under, "tile": n})
    return img


def fine_text(img, s, colour, cx, cy, max_w, max_h, rng):
    """Small figures and labels (chart soundings, numbers on dice): the real text when the tile is big
    enough for it to be read (READABLE_PX tall in its pixels), otherwise a speck of small print the
    width the text would take, so a 64 px tile is not covered in unreadable letters."""
    from .ui import FONT_H, FONT_W
    from .urbantex import _text
    n = img.shape[0]
    w = len(s) * (FONT_W + 1) - 1
    scale = min(max_w * n / w, max_h * n / FONT_H)
    if FONT_H * scale >= READABLE_PX:
        return _text(img, s, colour, cx, cy, max_w, max_h)
    tw, th = w * scale / n, max(FONT_H * scale, 1.0) / n
    return small_print(img, (cx - tw / 2, cy - th / 2, cx + tw / 2, cy + th / 2 + 1.0 / n), colour, rng,
                       lines=1, line_px=max(1, int(round(FONT_H * scale * 0.6))))


# --------------------------------------------------------------------------- invented scripts

_GRID = [(i % 3 / 2, i // 3 / 2) for i in range(9)]
_LINKS = [(a, b) for a in range(9) for b in range(a + 1, 9)
          if max(abs(_GRID[a][0] - _GRID[b][0]), abs(_GRID[a][1] - _GRID[b][1])) == 0.5]


def rune(x, y, cx, cy, size, rng, aspect=0.7):
    """Signed distance (tile units) to an invented letter `size` tall centred on (cx, cy): a stem and
    two to four strokes between neighbouring points of a 3 x 3 grid. Subtract a half-width to stroke it."""
    from .ui import sd_segment
    w, h = size * aspect, size
    stem = int(rng.integers(3))                         # left, middle or right upright
    picks = [(stem, stem + 3), (stem + 3, stem + 6)]
    for k in rng.choice(len(_LINKS), int(rng.integers(2, 5)), replace=False):
        picks.append(_LINKS[int(k)])
    d = np.full(np.shape(x), 9.0)
    for a, b in picks:
        (ax, ay), (bx, by) = _GRID[a], _GRID[b]
        d = np.minimum(d, sd_segment(x, y, cx + (ax - 0.5) * w, cy + (ay - 0.5) * h,
                                     cx + (bx - 0.5) * w, cy + (by - 0.5) * h))
    return d
