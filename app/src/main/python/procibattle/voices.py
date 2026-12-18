"""Made-up voices: invented languages spoken by synthesized voices, for dialogue without voice actors.

Needs numpy. A Language is a small invented phonology (its sounds, syllable shapes and word
lengths), so every English word gets a made-up word of its own that stays the same each time it is
said. A Voice is a speaker (pitch, vocal tract size, speed, roughness, breathiness...). speak() says
a line: the words become made-up words, the syllables are built from a buzzing source through
vowel formants with stops, hisses, hums and liquids between them, and the pitch follows the
punctuation (a question rises, a shout is high and loud, a list falls a little each time). The
result knows when each English character is reached, for typewriter text, and how open the mouth
is, for lip flaps.

    from procibattle import voices, wavio
    lang = voices.Language(seed=3)                 # or Language(style="harsh")
    lang.translate("Well met, traveller!")         # 'Hag drag, shäzkäbak!'
    elder = voices.voice("elder", seed=2)
    line = voices.speak("Is that you? Come in, come in.", elder, lang)
    wavio.write_wav("line.wav", line.audio)
    line.chars_at(0.8)                             # how much text to show 0.8 s in
    line.mouth(30)                                 # mouth openness per frame, 0..1
    wavio.write_wav("laugh.wav", voices.emote("laugh", elder))
    blips = voices.blips(voices.voice("sprite"))   # short chirps for typewriter text

Moods (calm, happy, angry, sad, scared, sly) change the pitch, speed, range and edge of a line.

Barks are short lines said when something happens in a game: Barks(voice, lang, radio=True).say("move")
speaks one of BARKS["move"] ("Moving out.", "On my way."...) over a radio; give lines of your own for a
pit wall, a harbour master or a control tower. radio(audio) makes any line sound like a handset.
Kinds of voice: child, woman, man, elder, giant, goblin, sprite, robot, ghost, beast; voice_for(name)
picks one from a name and keeps it, and cast(chain) voices everyone in a story.chain (their
personality sets their mood).
"""

import hashlib
import random
import re

import numpy as np

from .foley import band, high, low
from .noise import rng_for
from .sfx import RATE, bandpass, drive, env, exp_decay, noise, normalize, osc, reverb

# --------------------------------------------------------------------------- sounds

# vowel formants (F1, F2, F3) in Hz for an adult-sized vocal tract
VOWELS = {"a": (760, 1250, 2650), "e": (450, 1900, 2600), "i": (290, 2250, 3000), "o": (470, 850, 2600),
          "u": (330, 800, 2350), "y": (300, 1750, 2300), "ae": (650, 1700, 2500), "oe": (460, 1450, 2400)}
SPELL_VOWEL = {"ae": "ä", "oe": "ö", "y": "ü"}

# consonants: kind, then the details each kind needs
CONSONANTS = {
    "p": ("stop", 900, False), "t": ("stop", 4200, False), "k": ("stop", 2100, False),
    "b": ("stop", 800, True), "d": ("stop", 3600, True), "g": ("stop", 1900, True),
    "s": ("hiss", 6500, False), "sh": ("hiss", 3200, False), "f": ("hiss", 0, False), "th": ("hiss", 0, False),
    "h": ("breath", 0, False), "z": ("hiss", 6000, True), "v": ("hiss", 0, True),
    "m": ("nasal", 1100, True), "n": ("nasal", 1700, True), "ng": ("nasal", 2300, True),
    "l": ("liquid", (360, 1300, 2700), True), "r": ("liquid", (380, 1100, 1650), True),
    "w": ("liquid", (300, 700, 2200), True), "y": ("liquid", (280, 2200, 3000), True),
}
SPELL_CONSONANT = {"y": "j"}  # 'y' is a vowel in spelling

# language styles: consonants, vowels, syllable shapes (weighted), clusters, syllables per word
STYLES = {
    "soft": ("l m n s v w h f y t", "a e i o u", {"CV": 6, "V": 2, "CVn": 2}, [], (1, 3)),
    "harsh": ("k g r t d z b sh v h", "a o u ae", {"CVC": 5, "CV": 3, "CCVC": 2}, ["kr", "gr", "dr", "tr"], (1, 3)),
    "bright": ("t p s l n m k y", "i e a ae", {"CV": 7, "CVn": 2, "V": 1}, ["pl", "tl", "sk"], (1, 4)),
    "round": ("b m d g w l n h", "o u a oe", {"CV": 5, "CVm": 3, "V": 2}, ["bl", "gw"], (1, 3)),
    "hiss": ("s sh z th t k l v", "i e a y", {"CVC": 4, "CV": 4, "CCV": 2}, ["st", "sk", "sl"], (1, 3)),
    "sing": ("l n m r y v th s", "a e i o u", {"CV": 7, "V": 3, "CVl": 1}, ["th"], (2, 4)),
}

MOODS = {  # pitch x, speed x, range x, roughness +, loudness x
    "calm": (1.0, 1.0, 1.0, 0.0, 1.0), "happy": (1.12, 1.1, 1.5, 0.0, 1.05),
    "angry": (1.08, 1.15, 0.7, 0.35, 1.2), "sad": (0.9, 0.78, 0.55, 0.05, 0.8),
    "scared": (1.2, 1.3, 1.3, 0.15, 0.9), "sly": (0.95, 0.85, 1.2, 0.05, 0.85),
}


def _hash(*key):
    return int.from_bytes(hashlib.sha256("-".join(str(k) for k in key).encode()).digest()[:8], "little")


# --------------------------------------------------------------------------- languages

class Language:
    """An invented language: its sounds and how they make words. The same seed and style always give the
    same words, so a town's folk can say 'hello' the same way every day."""

    def __init__(self, seed=0, style=None):
        rnd = random.Random(_hash("lang", seed, style))
        self.seed = seed
        self.style = style or rnd.choice(sorted(STYLES))
        cons, vows, shapes, clusters, self.length = STYLES[self.style]
        cons, vows = cons.split(), vows.split()
        keep = max(5, len(cons) - rnd.randint(0, 2))  # each language drops a sound or two
        self.consonants = sorted(rnd.sample(cons, keep), key=cons.index)
        self.vowels = vows
        self.shapes = shapes
        self.clusters = [c for c in clusters if all(p in CONSONANTS for p in _split_cluster(c))]
        self.codas = [c for c in self.consonants if CONSONANTS[c][0] in ("nasal", "hiss", "liquid", "stop")]
        self._words = {}

    def __repr__(self):
        return f"Language(seed={self.seed!r}, style={self.style!r})"

    def _syllable(self, rnd, first):
        shape = rnd.choices(list(self.shapes), list(self.shapes.values()))[0]
        if shape.startswith("V") and not first and rnd.random() < 0.7:
            shape = "C" + shape  # vowels meeting inside a word blur, so mostly start with a consonant
        onset = []
        if shape.startswith("CC") and self.clusters:
            onset = _split_cluster(rnd.choice(self.clusters))
        elif shape.startswith("C"):
            onset = [rnd.choice(self.consonants)]
        vowel = rnd.choice(self.vowels)
        tail = shape.split("V", 1)[1]
        coda = []
        if tail == "C" and self.codas:
            coda = [rnd.choice(self.codas)]
        elif tail and tail in CONSONANTS:
            coda = [tail]
        return (tuple(onset), vowel, tuple(coda))

    def word(self, key, syllables=None):
        """The made-up word for `key` (any English word): a tuple of (onset, vowel, coda) syllables."""
        key = key.lower()
        cache = (key, syllables)
        if cache not in self._words:
            rnd = random.Random(_hash("word", self.seed, self.style, key))
            if syllables is None:
                lo, hi = self.length
                syllables = max(lo, min(hi, round(len(key) / 3.2 + rnd.uniform(-0.6, 0.6))))
            self._words[cache] = tuple(self._syllable(rnd, k == 0) for k in range(syllables))
        return self._words[cache]

    def spell(self, word):
        """Write a made-up word in letters."""
        out = []
        for onset, vowel, coda in word:
            out += [SPELL_CONSONANT.get(c, c) for c in onset]
            out.append(SPELL_VOWEL.get(vowel, vowel))
            out += [SPELL_CONSONANT.get(c, c) for c in coda]
        return "".join(out)

    def translate(self, text):
        """The line in this language, keeping capitals, numbers' places and punctuation."""
        def one(m):
            w = m.group(0)
            made = self.spell(self.word(w))
            return made.capitalize() if w[0].isupper() else made
        return re.sub(r"[A-Za-z0-9']+", one, text)

    def name(self, seed=0):
        """A name that sounds like it belongs to this language."""
        rnd = random.Random(_hash("name", self.seed, self.style, seed))
        return self.spell(self.word(f"name-{seed}", rnd.randint(2, 3))).capitalize()


def _split_cluster(c):
    return [c] if c in CONSONANTS else [ch for ch in c]


# --------------------------------------------------------------------------- voices

class Voice:
    """A speaker. pitch: Hz; size: vocal tract (formants divide by it: a child is about 0.8, a giant 1.4);
    speed: syllables a second; range: semitones of intonation; rough: grit and flutter (0..1);
    breath: air in the voice (0..1); vibrato: wobble depth in semitones; shape: 'saw' (a throat) or
    'square' (a machine); space: how much room echo (0 is dry)."""

    FIELDS = ("pitch", "size", "speed", "range", "rough", "breath", "vibrato", "shape", "space")

    def __init__(self, pitch=120.0, size=1.0, speed=5.5, range=4.0, rough=0.1, breath=0.15, vibrato=0.0,
                 shape="saw", space=0.0, kind="custom"):
        self.pitch, self.size, self.speed, self.range = pitch, size, speed, range
        self.rough, self.breath, self.vibrato, self.shape, self.space = rough, breath, vibrato, shape, space
        self.kind = kind

    def to_dict(self):
        d = {k: getattr(self, k) for k in self.FIELDS}
        d["kind"] = self.kind
        return d

    def __repr__(self):
        return (f"Voice({self.kind}: {self.pitch:.0f} Hz, size {self.size:.2f}, {self.speed:.1f}/s, "
                f"rough {self.rough:.2f})")


KINDS = {  # pitch, size, speed, range, rough, breath, vibrato, shape, space
    "child": (290, 0.78, 6.4, 6.0, 0.02, 0.12, 0.0, "saw", 0.0),
    "woman": (215, 0.88, 5.8, 5.0, 0.04, 0.18, 0.0, "saw", 0.0),
    "man": (118, 1.0, 5.4, 4.0, 0.08, 0.12, 0.0, "saw", 0.0),
    "elder": (140, 1.0, 4.3, 3.5, 0.25, 0.3, 0.4, "saw", 0.0),
    "giant": (68, 1.4, 3.6, 3.0, 0.35, 0.15, 0.0, "saw", 0.15),
    "goblin": (240, 0.85, 7.6, 7.0, 0.45, 0.25, 0.0, "saw", 0.0),
    "sprite": (520, 0.66, 8.2, 8.0, 0.0, 0.1, 0.3, "saw", 0.2),
    "robot": (105, 1.05, 5.2, 0.6, 0.0, 0.0, 0.0, "square", 0.05),
    "ghost": (170, 0.95, 3.6, 6.0, 0.05, 0.7, 0.6, "saw", 0.6),
    "beast": (85, 1.3, 4.6, 3.0, 0.7, 0.3, 0.0, "saw", 0.0),
}


def voice(kind="man", seed=0):
    """A voice of a kind, varied a little by seed (two men do not sound alike)."""
    if kind not in KINDS:
        raise ValueError(f"unknown voice {kind!r}: use one of {sorted(KINDS)}")
    pitch, size, speed, rng_, rough, breath, vib, shape, space = KINDS[kind]
    r = random.Random(_hash("voice", kind, seed))
    return Voice(pitch * 2 ** (r.uniform(-3, 3) / 12), size * r.uniform(0.95, 1.05), speed * r.uniform(0.9, 1.1),
                 rng_ * r.uniform(0.85, 1.15), min(1.0, rough * r.uniform(0.7, 1.3)),
                 min(1.0, breath * r.uniform(0.7, 1.3)), vib, shape, space, kind)


def voice_for(name, kind=None):
    """The same voice every time for a character's name; kind picks the sort (else one from the name)."""
    if kind is None:
        kind = random.Random(_hash("kind", name)).choice(["woman", "man", "man", "woman", "elder", "child"])
    return voice(kind, _hash("who", name) % 100000)


# a story personality's usual mood, and the kind of voice that suits a role
PERSONALITY_MOODS = {"cheerful": "happy", "gruff": "angry", "nervous": "scared", "pompous": "calm",
                     "weary": "sad", "mysterious": "sly"}
ROLE_KINDS = {"priest": "elder", "mage": "elder", "guard": "man", "blacksmith": "man", "innkeeper": "woman",
              "merchant": "woman", "farmer": "man", "hunter": "man"}


def cast(chain, seed=0):
    """Voices for a story.chain's cast, its villain and its minions: {name: (Voice, mood)}. A role picks the
    kind (a priest sounds older), the name varies it, and a personality picks the mood."""
    out = {}
    for who in chain.get("cast", {}).values():
        r = random.Random(_hash("cast", seed, who["name"]))
        kind = ROLE_KINDS.get(who.get("role")) or r.choice(["man", "woman"])
        if kind in ("man", "woman") and r.random() < 0.5:
            kind = "woman" if kind == "man" else "man"
        if kind == "elder" and r.random() < 0.3:
            kind = r.choice(["man", "woman"])
        out[who["name"]] = (voice_for(who["name"], kind), PERSONALITY_MOODS.get(who.get("personality"), "calm"))
    villain = chain.get("villain")
    if villain:
        out[villain["name"]] = (voice_for(villain["name"], "giant"), "angry")
    if chain.get("minion"):
        out[chain["minion"]] = (voice_for(chain["minion"], "goblin"), "angry")
    return out


# --------------------------------------------------------------------------- synthesis

def _n(seconds):
    return max(1, int(round(seconds * RATE)))


def _glottal(f0, v, rng, rough):
    """The buzzing source at per-sample pitch f0, with jitter, flutter and breath."""
    n = len(f0)
    if rough:
        jit = rng.standard_normal(n // 64 + 2)
        f0 = f0 * (1 + rough * 0.05 * np.interp(np.arange(n), np.arange(len(jit)) * 64, jit))
    if v.vibrato:
        f0 = f0 * 2 ** (v.vibrato / 12 * np.sin(2 * np.pi * 5.5 * np.arange(n) / RATE))
    src = osc(f0, shape=v.shape)
    if v.shape == "saw":
        src = low(src, 1800, 1)  # a throat's tilt: softer highs than a raw sawtooth
    if rough:  # flutter: the voice crackles
        src *= 1 + rough * 0.6 * np.sin(2 * np.pi * np.cumsum(np.full(n, 31.0)) / RATE + rng.random() * 6)
    return src + rng.standard_normal(n) * v.breath * 0.35


def _formants(x, formants, size, widths=(0.16, 0.11, 0.09), gains=(1.0, 0.55, 0.25)):
    out = np.zeros(len(x))
    for f, w, g in zip(formants, widths, gains):
        f = f / size
        if f < RATE / 2 - 200:
            out += g * band(x, f, max(60.0, f * w))
    return out


def _fade(x, ms=6):
    k = min(len(x) // 2, int(RATE * ms / 1000))
    if k > 1:
        ramp = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, k))
        x[:k] *= ramp
        x[-k:] *= ramp[::-1]
    return x


def _consonant(c, f0, v, rng, vowel_formants, rough):
    """One consonant at per-sample pitch f0 (its length)."""
    kind, detail, voiced = CONSONANTS[c]
    n = len(f0)
    hiss = rng.standard_normal(n)
    if kind == "stop":
        close = n // 2
        out = np.zeros(n)
        if voiced:  # a murmur through the closed mouth
            out[:close] = low(_glottal(f0[:close], v, rng, rough), 400) * 0.25
        decay = np.exp(-np.arange(n - close) / (RATE * 0.008))
        burst = band(hiss[close:], detail / v.size ** 0.5, detail * 0.35) * decay
        if not voiced:  # puff of air after p, t and k
            burst += _formants(hiss[close:], vowel_formants, v.size) * 0.4 * np.linspace(1, 0, n - close)
        out[close:] += burst * 0.9
        return out
    if kind == "hiss":
        if detail:
            out = band(hiss, detail, detail * 0.18) * (0.55 if detail > 5000 else 0.45)
        else:  # f, th, v: soft and wide
            out = high(hiss, 1400) * 0.12
        if voiced:
            out = out * 0.6 + low(_glottal(f0, v, rng, rough), 600) * 0.3
        return out * env(n, 0.012, release=0.01)
    if kind == "breath":
        return _formants(hiss, vowel_formants, v.size) * 0.3 * env(n, 0.015, release=0.01)
    if kind == "nasal":
        src = _glottal(f0, v, rng, rough)
        return low(src, 320) * 0.6 + band(src, detail / v.size, 160) * 0.12
    # liquids: a vowel-like glide with its own formants
    return _formants(_glottal(f0, v, rng, rough), detail, v.size) * 0.55


def _syllable(syl, f0a, f0b, seconds, v, rng, rough, loud):
    """Render one (onset, vowel, coda) syllable; pitch glides from f0a to f0b. Returns samples and the
    span (start, end) of its vowel."""
    onset, vowel, coda = syl
    vf = VOWELS[vowel]
    lens = {"stop": 0.07, "hiss": 0.09, "breath": 0.06, "nasal": 0.07, "liquid": 0.06}
    cons_t = sum(lens[CONSONANTS[c][0]] for c in onset + coda) * min(1.0, 5.5 / max(v.speed, 1))
    vowel_t = max(0.05, seconds - cons_t)
    n_total = _n(cons_t + vowel_t)
    f0 = np.geomspace(f0a, f0b, n_total)
    parts, at = [], 0
    for c in onset:
        k = _n(lens[CONSONANTS[c][0]] * min(1.0, 5.5 / max(v.speed, 1)))
        parts.append(_fade(_consonant(c, f0[at:at + k], v, rng, vf, rough)))
        at += k
    k = _n(vowel_t)
    seg = f0[at:at + k]
    if len(seg) < k:
        seg = np.full(k, f0b)
    vstart = sum(len(p) for p in parts)
    sound = _formants(_glottal(seg, v, rng, rough), vf, v.size) * env(k, 0.018, release=min(0.04, vowel_t / 3))
    parts.append(_fade(sound * loud))
    vend = vstart + k
    at += k
    for c in coda:
        k = _n(lens[CONSONANTS[c][0]] * min(1.0, 5.5 / max(v.speed, 1)))
        seg = f0[at:at + k] if at + k <= len(f0) else np.full(k, f0b)
        parts.append(_fade(_consonant(c, seg, v, rng, vf, rough)) * 0.8)
        at += k
    # overlap neighbouring parts a little so they run together
    ov = int(RATE * 0.006)
    total = sum(len(p) for p in parts) - ov * (len(parts) - 1)
    out = np.zeros(max(total, 1))
    pos, spans = 0, []
    for p in parts:
        out[pos:pos + len(p)] += p[:len(out) - pos]
        spans.append(pos)
        pos += len(p) - ov
    k_vowel = len(onset)
    v0 = spans[k_vowel]
    return out, (v0, v0 + (vend - vstart))


def _tokens(text):
    """Split a line into words and pauses: [('word', text, start, end) | ('pause', mark, start, end)]."""
    out = []
    for m in re.finditer(r"[A-Za-z0-9']+|\.\.\.|[,;:.!?\u2014-]", text):
        s = m.group(0)
        out.append(("word" if s[0].isalnum() or s[0] == "'" else "pause", s, m.start(), m.end()))
    return out


class Speech:
    """A spoken line: audio (float32 at sfx.RATE), the English text, the made-up words with their times,
    and the time each character is reached."""

    def __init__(self, text, audio, words, made, mood):
        self.text, self.audio, self.words, self.made, self.mood = text, audio, words, made, mood

    @property
    def seconds(self):
        return len(self.audio) / RATE

    def chars_at(self, t):
        """How many characters of the English text to show t seconds in (typewriter text that keeps time
        with the voice)."""
        shown = 0
        for w in self.words:
            if t >= w["end"]:
                shown = w["chars"][1]
            elif t > w["start"]:
                a, b = w["chars"]
                shown = a + int((b - a) * (t - w["start"]) / max(w["end"] - w["start"], 1e-6))
                break
            else:
                break
        else:
            shown = len(self.text)
        # punctuation straight after a finished word shows with it
        while shown < len(self.text) and self.text[shown] in ",.;:!?'\")" and t >= self._word_end_before(shown):
            shown += 1
        return min(shown, len(self.text))

    def _word_end_before(self, i):
        end = 0.0
        for w in self.words:
            if w["chars"][1] <= i:
                end = w["end"]
        return end

    def mouth(self, fps=30):
        """Mouth openness per frame (0 shut, 1 wide), from the loudness of the voice."""
        hop = max(1, int(RATE / fps))
        n = int(np.ceil(len(self.audio) / hop))
        pad = np.zeros(n * hop, np.float32)
        pad[:len(self.audio)] = self.audio
        rms = np.sqrt((pad.reshape(n, hop) ** 2).mean(axis=1))
        top = np.percentile(rms, 95) if n else 0
        return [float(x) for x in np.clip(rms / (top + 1e-9), 0, 1) ** 0.7] if top > 0 else [0.0] * n

    def to_dict(self):
        return {"text": self.text, "made": self.made, "mood": self.mood, "seconds": round(self.seconds, 3),
                "words": [{k: (round(x, 3) if isinstance(x, float) else x) for k, x in w.items()}
                          for w in self.words]}


def speak(text, v=None, lang=None, seed=0, mood="calm"):
    """Say an English line in a made-up language -> Speech. v: a Voice (default a man's), lang: a Language
    (default Language(0)), mood: one of MOODS."""
    v = v or voice("man")
    lang = lang or Language(0)
    if mood not in MOODS:
        raise ValueError(f"unknown mood {mood!r}: use one of {sorted(MOODS)}")
    pm, sm, rm, rough_add, loud = MOODS[mood]
    rng = rng_for("speak", text, seed, v.kind, v.pitch)
    rough = min(1.0, v.rough + rough_add)
    base = v.pitch * pm
    span = v.range * rm
    speed = v.speed * sm
    toks = _tokens(text)
    # group words into phrases ended by punctuation, so intonation follows each phrase
    phrases, cur = [], []
    for t in toks:
        if t[0] == "word":
            cur.append(t)
        else:
            if cur or t[1] in "!?":
                phrases.append((cur, t[1]))
            cur = []
    if cur:
        phrases.append((cur, "."))
    pieces, words, made = [], [], []
    clock = 0.0
    last = len(phrases) - 1
    for pi, (ws, mark) in enumerate(phrases):
        syls = []
        for wi, (_, w, a, b) in enumerate(ws):
            mw = lang.word(w)
            mm = lang.spell(mw)
            made.append(mm.capitalize() if w[0].isupper() else mm)
            for si, s in enumerate(mw):
                syls.append((s, wi, si == 0, (w, a, b)))
        total = max(1, len(syls))
        shout = mark == "!"
        for k, (s, wi, stressed, (w, a, b)) in enumerate(syls):
            x = k / max(1, total - 1)
            semis = span * (0.5 - x) * 0.6  # declination: each phrase drifts down
            if stressed:
                semis += span * 0.35
            if mark == "?" and k >= total - 2:
                semis += span * (0.9 if k == total - 1 else 0.4)
            if shout:
                semis += span * 0.6
            if mark in ".;" and pi == last and k == total - 1:
                semis -= span * 0.4
            semis += rng.uniform(-0.4, 0.4)
            f0a = base * 2 ** (semis / 12)
            glide = (span * 0.5 if mark == "?" and k == total - 1 else -span * 0.15)
            f0b = f0a * 2 ** (glide / 12)
            dur = rng.uniform(0.82, 1.18) / speed * (1.15 if stressed else 1.0) * (1.4 if k == total - 1 else 1.0)
            snd, (v0, v1) = _syllable(s, f0a, f0b, dur, v, rng, rough, loud * (1.25 if shout else 1.0)
                                      * (1.0 if stressed else 0.85))
            start = clock
            pieces.append((int(clock * RATE), snd))
            clock += len(snd) / RATE * 0.97
            if stressed:
                words.append({"word": w, "made": None, "chars": (a, b),
                              "start": start, "end": clock})
            else:
                words[-1]["end"] = clock
            if k < total - 1 and syls[k + 1][2]:
                clock += 0.035 / sm  # a breath of space between words
        if pi == last:
            break
        clock += {",": 0.16, ";": 0.22, ":": 0.2, "-": 0.12, "\u2014": 0.2, "...": 0.45}.get(mark, 0.3) / sm
    made_iter = iter(made)
    for w in words:
        w["made"] = next(made_iter)
    n = int(clock * RATE) + int(RATE * 0.05)
    out = np.zeros(max(n, 1))
    for at, snd in pieces:
        end = min(len(out), at + len(snd))
        out[at:end] += snd[:end - at]
    if v.space:
        out = reverb(out, rng, 0.5, v.space * 0.5, 0.6)
    out = normalize(out, 0.85 * min(1.0, loud)) if np.abs(out).max() > 0 else out
    return Speech(text, out.astype(np.float32), words, lang.translate(text), mood)


# --------------------------------------------------------------------------- blips and emotes

def blip(v=None, seed=0, lang=None):
    """A short chirp of the voice (about 60-90 ms): play one per few characters of typewriter text."""
    v = v or voice("man")
    lang = lang or Language(0)
    rng = rng_for("blip", seed, v.kind, v.pitch)
    rnd = random.Random(_hash("blip", seed))
    syl = ((), rnd.choice(lang.vowels), ())
    if rnd.random() < 0.6:
        voiced = [c for c in lang.consonants if CONSONANTS[c][0] in ("nasal", "liquid", "stop")] or lang.consonants
        syl = ((rnd.choice(voiced),), syl[1], ())
    f0 = v.pitch * 2 ** (rnd.uniform(-v.range, v.range) * 0.4 / 12)
    snd, _ = _syllable(syl, f0, f0 * 2 ** (-1 / 12), 0.075, v, rng, v.rough, 1.0)
    return normalize(snd * env(len(snd), 0.004, release=0.02), 0.7).astype(np.float32)


def blips(v=None, count=6, lang=None):
    """A few different blips for one voice, to cycle through so typing does not drone."""
    return [blip(v, k, lang) for k in range(count)]


EMOTES = ("laugh", "giggle", "sigh", "gasp", "hmm", "yes", "no", "huh", "ow", "cheer", "grumble", "scream")


def _hum(seconds, f0a, f0b, v, rng, vowel="uh", nasal=False, rough=None, shape=None):
    n = _n(seconds)
    f0 = np.geomspace(f0a, f0b, n)
    src = _glottal(f0, v, rng, v.rough if rough is None else rough)
    if nasal:
        return low(src, 340) * 0.8
    fmt = VOWELS.get(vowel, (600, 1100, 2450))  # 'uh' when not a listed vowel
    return _formants(src, fmt, v.size)


def _shaped(x, attack, release):
    return x * env(len(x), attack, release=release)


def emote(kind, v=None, seed=0):
    """A wordless sound: laugh, giggle, sigh, gasp, hmm, yes (mm-hm), no (uh-uh), huh, ow, cheer,
    grumble or scream, in the voice v."""
    if kind not in EMOTES:
        raise ValueError(f"unknown emote {kind!r}: use one of {list(EMOTES)}")
    v = v or voice("man")
    rng = rng_for("emote", kind, seed, v.kind, v.pitch)
    p = v.pitch
    parts = []  # (start seconds, samples)

    def add(t, x):
        parts.append((t, x))

    if kind in ("laugh", "giggle"):
        count, gap, lift = (5, 0.19, 4) if kind == "laugh" else (7, 0.12, 9)
        for k in range(count):
            f = p * 2 ** ((lift - k * 0.8 + rng.uniform(-0.5, 0.5)) / 12)
            d = gap * 0.6
            h = _consonant("h", np.full(_n(0.04), f), v, rng, VOWELS["a"], v.rough) * 1.6
            add(k * gap, np.concatenate([h, _hum(d, f, f * 0.94, v, rng, "a" if kind == "laugh" else "i")
                                         * env(_n(d), 0.01, release=0.05)]) * (1 - k * 0.08))
    elif kind == "sigh":
        d = 1.1
        air = _formants(rng.standard_normal(_n(d)), VOWELS["a"], v.size) * 0.35
        voiced = _hum(d, p * 1.1, p * 0.75, v, rng, "a", rough=v.rough + 0.2) * 0.35
        add(0, (air + voiced) * env(_n(d), 0.25, release=0.5))
    elif kind == "gasp":
        d = 0.32
        air = _formants(rng.standard_normal(_n(d)), VOWELS["ae"], v.size * 0.95)
        add(0, air * env(_n(d), 0.03, release=0.12) * 0.8 + _hum(d, p * 1.5, p * 1.7, v, rng, "ae") * 0.25
            * env(_n(d), 0.02, release=0.1))
    elif kind == "hmm":
        d = 0.7
        add(0, _hum(d, p, p * 2 ** (-2 / 12), v, rng, nasal=True) * env(_n(d), 0.05, release=0.2))
    elif kind == "yes":  # mm-hm: low then up
        add(0, _hum(0.22, p * 0.95, p * 0.9, v, rng, nasal=True) * env(_n(0.22), 0.03, release=0.06))
        h = _consonant("h", np.full(_n(0.05), p), v, rng, VOWELS["u"], v.rough)
        add(0.25, _shaped(np.concatenate([h, _hum(0.26, p * 1.12, p * 1.3, v, rng, nasal=True)]), 0.02, 0.08))
    elif kind == "no":  # uh-uh: up then down, with a catch between
        add(0, _hum(0.2, p * 1.15, p * 1.1, v, rng, "uh") * env(_n(0.2), 0.01, release=0.04))
        add(0.28, _hum(0.26, p * 0.95, p * 0.8, v, rng, "uh") * env(_n(0.26), 0.01, release=0.08))
    elif kind == "huh":
        h = _consonant("h", np.full(_n(0.06), p), v, rng, VOWELS["a"], v.rough)
        add(0, _shaped(np.concatenate([h, _hum(0.28, p * 0.95, p * 1.45, v, rng, "a")]), 0.01, 0.08))
    elif kind == "ow":
        d = 0.45
        add(0, _hum(d, p * 1.6, p * 1.05, v, rng, "a", rough=v.rough + 0.3) * env(_n(d), 0.008, release=0.25))
    elif kind == "cheer":
        d = 0.75
        y = _consonant("y", np.full(_n(0.06), p * 1.4), v, rng, VOWELS["e"], v.rough)
        add(0, np.concatenate([y, _hum(d, p * 1.4, p * 1.8, v, rng, "e") * env(_n(d), 0.02, release=0.3)]) * 1.2)
    elif kind == "grumble":
        for k in range(4):
            f = p * 0.85 * 2 ** (rng.uniform(-2, 1) / 12)
            d = rng.uniform(0.12, 0.2)
            add(k * 0.17, _hum(d, f, f * 0.95, v, rng, rng.choice(["o", "u"]), rough=v.rough + 0.4)
                * env(_n(d), 0.02, release=0.05) * 0.8)
    else:  # scream
        d = 1.0
        add(0, _hum(d, p * 2.6, p * 2.2, v, rng, "a", rough=v.rough + 0.5) * env(_n(d), 0.02, release=0.4) * 1.3)
    total = max(t + len(x) / RATE for t, x in parts)
    out = np.zeros(_n(total + 0.02))
    for t, x in parts:
        at = int(t * RATE)
        out[at:at + len(x)] += x[:len(out) - at]
    if v.space:
        out = reverb(out, rng, 0.5, v.space * 0.5, 0.6)
    return normalize(out, 0.85).astype(np.float32)


# --------------------------------------------------------------------------- pictures and files

# --------------------------------------------------------------------------- radio and barks

RADIO_LEAD = 0.07  # seconds of squelch before a radio line's voice starts


def radio(audio, seed=0, hiss=0.035, crunch=2.2, squelch=True):
    """A line as heard over a radio: band-limited to a handset's 400-3200 Hz, driven a little (crunch), with
    hiss under it and a squelch burst as the key goes down (RADIO_LEAD seconds) and up. Float32 audio in,
    float32 audio out, a little longer."""
    rng = rng_for("radio", seed, len(audio))
    x = np.asarray(audio, dtype=float)
    for _ in range(3):  # one-pole filters are gentle: a few in a row give a handset's narrow band
        x = bandpass(x, 450, 3000)
    body = drive(x / max(np.abs(x).max(), 1e-9), crunch)
    if hiss:
        body = body + bandpass(noise(len(body) / RATE, rng), 1500, 5000)[:len(body)] * hiss
    if squelch:
        burst = bandpass(noise(RADIO_LEAD, rng), 800, 4000) * exp_decay(RADIO_LEAD, 0.025) * 0.45
        body = np.concatenate([burst, body, burst[::-1] * 0.5])
    return normalize(body, 0.8).astype(np.float32)


# what units, crews and controllers say when something happens: {event: [lines]}
BARKS = {
    "select": ["Ready.", "Standing by.", "Orders?", "Yes, commander?", "Awaiting orders."],
    "move": ["Moving out.", "On my way.", "Understood, moving.", "Right away.", "Heading there now."],
    "attack": ["Engaging!", "Target sighted, attacking!", "Open fire!", "Going in!", "Weapons free!"],
    "done": ["In position.", "We're there.", "Holding here.", "Done, commander."],
    "hurt": ["We're taking fire!", "Under attack!", "Contact, we're hit!", "Need support here!"],
    "base": ["Our base is under attack!", "The base is taking fire!", "Enemy at the base!"],
    "lost": ["Unit lost.", "We lost one.", "Man down!"],
    "ready": ["Unit ready.", "Reporting for duty.", "Ready to roll."],
    "built": ["Construction complete.", "Building ready.", "It's up and running."],
    "kill": ["Target down!", "Got one!", "Enemy destroyed!"],
    "win": ["Victory! The enemy is beaten!"],
    "lose": ["We've lost the base. Fall back!"],
}
BARK_MOODS = {"attack": "angry", "hurt": "scared", "base": "angry", "lost": "sad", "kill": "happy",
              "win": "happy", "lose": "sad"}


class Barks:
    """Short lines someone says when something happens (an order taken, a fight, a job done), in a made-up
    language: say(event) picks one of the event's lines (never the same one twice running) and speaks it.
    lines: {event: [lines]} (default BARKS; a line may hold {words} filled from say()'s words), v: a
    Voice, lang: a Language, radio: heard over a radio (radio() on the audio, the text timed to match),
    moods: {event: mood} (default BARK_MOODS, else calm). Speeches are made once and kept."""

    def __init__(self, v=None, lang=None, lines=None, radio=False, moods=None, seed=0):
        self.v, self.lang = v or voice("man", seed), lang or Language(seed)
        self.lines = dict(BARKS if lines is None else lines)
        self.radio, self.seed = radio, seed
        self.moods = dict(BARK_MOODS if moods is None else moods)
        self._rng = random.Random(_hash("barks", seed))
        self._last = {}
        self._made = {}

    def line(self, event, **words):
        """One of the event's lines (not the last one said for it), filled in; None for an event it has no
        lines for."""
        pool = self.lines.get(event)
        if not pool:
            return None
        choices = [k for k in range(len(pool)) if k != self._last.get(event)] or [0]
        k = self._rng.choice(choices)
        self._last[event] = k
        return pool[k].format(**words) if words else pool[k]

    def speak(self, text, mood="calm"):
        """A Speech of a line in this voice (made once and kept), over the radio if radio."""
        key = (text, mood)
        if key not in self._made:
            if len(self._made) > 64:
                self._made.pop(next(iter(self._made)))
            sp = speak(text, self.v, self.lang, self.seed, mood)
            if self.radio:
                lead = RADIO_LEAD
                words = [dict(w, start=w["start"] + lead, end=w["end"] + lead) for w in sp.words]
                sp = Speech(sp.text, radio(sp.audio, self.seed), words, sp.made, sp.mood)
            self._made[key] = sp
        return self._made[key]

    def say(self, event, **words):
        """The Speech of one of the event's lines (None if it has none)."""
        text = self.line(event, **words)
        return None if text is None else self.speak(text, self.moods.get(event, "calm"))


def chart(lines, width=720, row=46):
    """A picture of spoken lines: a waveform row each, with the made-up text and word boundaries.
    `lines` is a list of (label, Speech)."""
    from . import ui
    height = 10 + row * len(lines)
    img = np.zeros((height, width, 3), np.float32)
    img[:] = (20, 22, 28)
    longest = max((s.seconds for _, s in lines), default=1.0)
    label_w = 70
    plot_w = width - label_w - 8

    def put_text(s, x, y, colour=(200, 200, 210)):
        g = ui.text(s, 1, colour, None)
        h, w = g.shape[:2]
        w = min(w, width - x)
        if w > 0 and y + h <= height:
            a = g[:h, :w, 3:4] / 255.0
            img[y:y + h, x:x + w] = img[y:y + h, x:x + w] * (1 - a) + g[:h, :w, :3] * a

    cols = [(90, 190, 240), (130, 220, 120), (240, 140, 60), (200, 140, 240), (230, 100, 120), (80, 220, 200),
            (240, 190, 70), (180, 180, 190), (150, 120, 230), (240, 110, 180)]
    for k, (label, sp) in enumerate(lines):
        y0 = 6 + k * row
        mid = y0 + 12 + (row - 18) // 2
        put_text(label[:10], 4, mid - 4)
        put_text(sp.made[:90], label_w, y0, (150, 155, 170))
        a = sp.audio
        cols_n = max(1, int(plot_w * sp.seconds / longest))
        edges = np.linspace(0, len(a), cols_n + 1).astype(int)
        c = np.array(cols[k % len(cols)], np.float32)
        half = (row - 22) // 2
        for x in range(cols_n):
            seg = a[edges[x]:max(edges[x] + 1, edges[x + 1])]
            h = int(min(1.0, float(np.abs(seg).max()) / 0.85) * half)
            img[mid - h:mid + h + 1, label_w + x] = c
        for w in sp.words:
            x = label_w + int(w["start"] / longest * plot_w)
            if x < width:
                img[mid - half - 1:mid + half + 2, x] = img[mid - half - 1:mid + half + 2, x] * 0.4 + 180 * 0.6
    return np.clip(img, 0, 255).astype(np.uint8)


DEMO = [("Well met, traveller! Is it you?", "calm"), ("Get out of my shop!", "angry"),
        ("I lost it... I lost everything.", "sad"), ("Ooh, a present, for me?", "happy")]


def save(folder, seed=0, kinds=None, style=None):
    """Write a set of voices to a folder: a line, blips and every emote per kind of voice, the language's
    words for each line, and a picture. Returns the file names."""
    import json
    import os

    from . import pngio, wavio
    os.makedirs(folder, exist_ok=True)
    lang = Language(seed, style)
    kinds = kinds or sorted(KINDS)
    files, rows, info = [], [], {"language": {"seed": seed, "style": lang.style, "consonants": lang.consonants,
                                              "vowels": lang.vowels}, "voices": {}, "lines": []}
    for k, kind in enumerate(kinds):
        v = voice(kind, seed)
        text, mood = DEMO[k % len(DEMO)]
        sp = speak(text, v, lang, seed, mood)
        name = f"{kind}_line.wav"
        wavio.write_wav(os.path.join(folder, name), sp.audio)
        files.append(name)
        rows.append((kind, sp))
        for e in EMOTES:
            name = f"{kind}_{e}.wav"
            wavio.write_wav(os.path.join(folder, name), emote(e, v, seed))
            files.append(name)
        for j, b in enumerate(blips(v, 4, lang)):
            name = f"{kind}_blip{j}.wav"
            wavio.write_wav(os.path.join(folder, name), b)
            files.append(name)
        info["voices"][kind] = v.to_dict()
        info["lines"].append({"voice": kind, **sp.to_dict()})
    pngio.write_png(os.path.join(folder, "voices.png"), chart(rows))
    with open(os.path.join(folder, "voices.json"), "w") as f:
        json.dump(info, f, indent=1, ensure_ascii=False)
    return files + ["voices.png", "voices.json"]
