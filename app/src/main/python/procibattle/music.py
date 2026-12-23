"""Procedural music: composition, a MIDI writer, and a small synthesizer that
renders the score to WAV. Needs numpy (the MIDI writer alone does not).

Adaptive layers: compose() writes ONE score in one key and tempo with
instrument tracks grouped by intensity. render_layers() mixes three loops
of identical length from it, so a game can crossfade between them as the
fighting heats up:

    calm      pad, plucked arpeggio, soft bass
    tension   + pulsing bass, low strings, toms and hi-hats
    battle    + brass melody, full drums, stabs

    song = music.compose(seed=3)
    music.write_midi(song, "theme.mid")
    for name, audio in music.render_layers(song).items():
        wavio.write_wav(f"music_{name}.wav", audio, music.RATE)   # stereo, loops seamlessly

Stingers for the end of a match: music.stinger("victory", song) / ("defeat", song).

Fantasy moods use the same machinery with their own instruments (harp, lute,
flute, fiddle, drone, bells, hand drums) and their own pair of layers:

    village       calm: harp, drone, bass        busy: + flute, lute, hand drum
    tavern (3/4)  quiet: lute, bass, hand drum   lively: + fiddle tune, shaker
    dungeon       calm: drone, bells             danger: + low strings, timpani, heartbeat drum
    exploration   calm: pad, harp, flute         tension: + strings, pulsing bass, hats

    song = music.compose_mood("tavern", seed=2)
    loops = music.render_layers(song)            # {'quiet': ..., 'lively': ...}

One note at a time, for an instrument a character plays (procibattle.kits.instruments names the voice in
each model's meta["music"]): music.note("piano", 64, 0.5) -> mono samples. VOICES adds piano, guitar,
an overdriven e_guitar, pluck_bass, organ, clarinet and mallet to the voices above; DRUMS lists the hits.
"""

import math
import random
import struct

RATE = 22050

SCALES = {
    "minor": [0, 2, 3, 5, 7, 8, 10], "dorian": [0, 2, 3, 5, 7, 9, 10], "phrygian": [0, 1, 3, 5, 7, 8, 10],
    "harmonic": [0, 2, 3, 5, 7, 8, 11], "major": [0, 2, 4, 5, 7, 9, 11], "mixolydian": [0, 2, 4, 5, 7, 9, 10],
}
NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

# chord progressions as scale degrees (0 = tonic), one chord per bar
PROGRESSIONS = {
    "minor": [[0, 5, 2, 6], [0, 3, 5, 4], [0, 6, 5, 6], [0, 5, 3, 4], [0, 3, 0, 4]],
    "major": [[0, 4, 5, 3], [0, 3, 4, 3], [0, 5, 3, 4], [0, 1, 4, 0]],
    "dark": [[0, 1, 0, 6], [0, 5, 1, 0], [0, 3, 1, 0], [0, 0, 5, 1]],  # leaning on the flat second
}

LAYERS = {"calm": ["pad", "arp", "bass_soft"],
          "tension": ["pad", "arp", "bass_pulse", "strings", "perc_light"],
          "battle": ["pad", "bass_drive", "strings", "lead", "stabs", "drums"]}

# General MIDI program numbers (0-based) for each track, and the MIDI channel
GM = {"pad": (89, 0), "arp": (46, 1), "bass_soft": (38, 2), "bass_pulse": (38, 2), "bass_drive": (38, 2),
      "strings": (48, 3), "lead": (61, 4), "stabs": (61, 5), "perc_light": (0, 9), "drums": (0, 9),
      "timpani": (47, 6), "lute": (24, 7), "flute": (73, 8), "fiddle": (40, 10), "drone": (109, 11),
      "bell": (14, 12), "harp": (46, 13), "hand_drum": (0, 9)}
DRUM_NOTES = {"kick": 36, "snare": 38, "hat": 42, "open_hat": 46, "tom_low": 45, "tom_high": 50, "crash": 49,
              "frame_low": 64, "frame_high": 63, "shaker": 70}

MOODS = {
    "village": {"scales": ["major", "mixolydian"], "tempos": [84, 92, 100], "beats": 4, "reverb": 0.25,
                "layers": {"calm": ["harp", "drone", "bass_soft"],
                           "busy": ["harp", "bass_soft", "flute", "lute", "hand_drum"]}},
    "tavern": {"scales": ["dorian", "mixolydian", "major"], "tempos": [120, 132, 144], "beats": 3, "reverb": 0.12,
               "layers": {"quiet": ["lute", "bass_soft", "hand_drum"],
                          "lively": ["lute", "bass_soft", "hand_drum", "fiddle"]}},
    "dungeon": {"scales": ["phrygian", "harmonic", "minor"], "tempos": [60, 66, 72], "beats": 4, "reverb": 0.45,
                "layers": {"calm": ["drone", "bell"],
                           "danger": ["drone", "bell", "strings", "timpani", "hand_drum"]}},
    "exploration": {"scales": ["dorian", "mixolydian", "major", "minor"], "tempos": [80, 88, 96], "beats": 4,
                    "reverb": 0.3, "layers": {"calm": ["pad", "harp", "flute"],
                                              "tension": ["pad", "harp", "strings", "bass_pulse", "perc_light"]}},
    "stealth": {"scales": ["phrygian", "minor", "harmonic"], "tempos": [96, 104, 112], "beats": 4, "reverb": 0.35,
                "layers": {"hidden": ["drone", "bell", "bass_soft"],
                           "wary": ["drone", "bell", "bass_pulse", "perc_light", "strings"],
                           "alert": ["bass_drive", "strings", "perc_light", "timpani", "stabs", "drums"]}},
    "boss": {"scales": ["harmonic", "phrygian"], "tempos": [132, 140, 150], "beats": 4, "reverb": 0.3,
             "layers": {"approach": ["drone", "strings", "timpani"],
                        "fight": ["strings", "bass_pulse", "timpani", "stabs", "drums"],
                        "fury": ["strings", "bass_drive", "timpani", "stabs", "drums", "lead", "perc_light"]}},
}


class Song:
    """A score: tracks of notes (start_beat, length_beats, midi_pitch or drum name, velocity 0..1)."""

    def __init__(self, tempo, key, scale, bars, beats_per_bar=4, seed=0):
        self.tempo, self.key, self.scale, self.bars = tempo, key, scale, bars
        self.beats_per_bar, self.seed = beats_per_bar, seed
        self.tracks = {}
        self.chords = []  # per bar: list of midi pitches of the chord
        self.mood, self.layers, self.reverb = "battle", LAYERS, 0.22

    @property
    def beats(self):
        return self.bars * self.beats_per_bar

    @property
    def seconds(self):
        return self.beats * 60.0 / self.tempo

    def add(self, track, start, length, pitch, velocity=0.8):
        self.tracks.setdefault(track, []).append((float(start), float(length), pitch, float(velocity)))

    def describe(self):
        return {"tempo": self.tempo, "key": NOTE_NAMES[self.key % 12], "scale": self.scale, "bars": self.bars,
                "seconds": round(self.seconds, 2), "tracks": {k: len(v) for k, v in self.tracks.items()},
                "mood": self.mood, "layers": {k: [t for t in v if t in self.tracks] for k, v in self.layers.items()}}


# --------------------------------------------------------------------------- composition

def _degree_pitch(song, degree, octave):
    sc = SCALES[song.scale]
    o, d = divmod(degree, len(sc))
    return 12 * (octave + o + 1) + song.key + sc[d]


def _chord(song, degree, octave=4, size=3):
    return [_degree_pitch(song, degree + 2 * i, octave) for i in range(size)]


RHYTHMS = {4: [[1, 1, 1, 1], [1.5, 0.5, 1, 1], [0.5, 0.5, 1, 2], [2, 1, 1], [1, 0.5, 0.5, 2], [3, 1], [1, 1, 2]],
           3: [[1, 1, 1], [2, 1], [1.5, 0.5, 1], [0.5, 0.5, 1, 1], [1, 0.5, 0.5, 1], [0.5, 0.5, 0.5, 0.5, 1]]}


def _melody_phrase(song, r, bars, start_bar, motif=None):
    """Four bars of melody built on chord tones with stepwise passing notes.
    Returns notes relative to start_bar and the motif (rhythm + contour) used."""
    rhythms = RHYTHMS[song.beats_per_bar]
    if motif is None:
        motif = [(r.choice(rhythms), [r.choice([-2, -1, 1, 2, 0]) for _ in range(4)]) for _ in range(bars)]
    notes = []
    sc_len = len(SCALES[song.scale])
    for b in range(bars):
        bar = start_bar + b
        chord_deg = song.progression[bar % len(song.progression)]
        rhythm, contour = motif[b]
        beat = 0.0
        deg = chord_deg + r.choice([0, 2, 4])  # start each bar on a chord tone
        for i, length in enumerate(rhythm):
            strong = beat == 0.0 or (song.beats_per_bar == 4 and beat == 2.0)
            if strong:  # snap to the nearest chord tone
                options = [chord_deg + k for k in (0, 2, 4, 7)]
                deg = min(options, key=lambda o: abs(o - deg))
            notes.append((bar * song.beats_per_bar + beat, length * 0.92, _degree_pitch(song, deg, 4),
                          0.85 if strong else 0.7))
            deg += contour[i % len(contour)]
            deg = max(-2, min(deg, sc_len + 5))
            beat += length
    if r.random() < 0.6:  # land the phrase on the tonic
        last = notes[-1]
        notes[-1] = (last[0], last[1], _degree_pitch(song, 0 if last[2] % 12 != song.key else 7, 4), last[3])
    return notes, motif


def compose(seed=0, scale=None, key=None, tempo=None, bars=16):
    """Compose an adaptive battle theme (see module docstring). bars is rounded up to 4."""
    r = random.Random(f"music-{seed}")
    scale = scale or r.choice(["minor", "dorian", "phrygian", "harmonic", "minor"])
    key = key if key is not None else r.randrange(12)
    if isinstance(key, str):
        key = NOTE_NAMES.index(key.upper())
    tempo = tempo or r.choice([92, 100, 108, 116, 120, 126])
    bars = max(4, (bars + 3) // 4 * 4)
    song = Song(tempo, key, scale, bars, seed=seed)
    family = "major" if scale in ("major", "mixolydian") else "minor"
    a = r.choice(PROGRESSIONS[family])
    b = r.choice(PROGRESSIONS[family])
    song.progression = (a * 2 + b + a) * (bars // 16 + 1)
    song.progression = song.progression[:bars]
    bpb = song.beats_per_bar

    for bar in range(bars):
        deg = song.progression[bar]
        chord = _chord(song, deg, 3)
        song.chords.append(chord)
        t0 = bar * bpb
        # pad: whole-bar chords, voiced in the middle register
        for p in _chord(song, deg, 4):
            song.add("pad", t0, bpb, p, 0.5)
        # arp: plucked chord tones in eighths, pattern fixed for the whole song
        if bar == 0:
            song.arp_pattern = r.choice([[0, 1, 2, 1], [0, 2, 1, 2], [0, 1, 2, 3], [2, 1, 0, 1], [0, 2, 3, 2]])
        tones = _chord(song, deg, 4, 4)
        for i in range(bpb * 2):
            song.add("arp", t0 + i * 0.5, 0.45, tones[song.arp_pattern[i % 4]], 0.55 if i % 2 else 0.7)
        root = _degree_pitch(song, deg, 2)
        song.add("bass_soft", t0, 2, root, 0.6)
        song.add("bass_soft", t0 + 2, 2, root if r.random() < 0.6 else root + 7, 0.5)
        for i in range(bpb * 2):  # tension: pulsing eighths
            song.add("bass_pulse", t0 + i * 0.5, 0.4, root, 0.75 if i % 2 == 0 else 0.55)
        for i in range(bpb * 4):  # battle: driving sixteenths with octave jumps
            song.add("bass_drive", t0 + i * 0.25, 0.22, root + (12 if i % 4 == 2 else 0), 0.8 if i % 4 == 0 else 0.6)
        # strings: sustained low voicing, the top voice moving per half bar
        for p in _chord(song, deg, 3)[:2]:
            song.add("strings", t0, bpb, p, 0.55)
        song.add("strings", t0, 2, _degree_pitch(song, deg + 4, 4), 0.5)
        song.add("strings", t0 + 2, 2, _degree_pitch(song, deg + (5 if r.random() < 0.5 else 2), 4), 0.5)
        # light percussion: hats and the odd tom
        for i in range(bpb * 2):
            song.add("perc_light", t0 + i * 0.5, 0.25, "hat", 0.35 if i % 2 else 0.5)
        if bar % 2 == 1:
            song.add("perc_light", t0 + 3, 0.5, "tom_low", 0.6)
            song.add("perc_light", t0 + 3.5, 0.5, "tom_low", 0.5)
        # full drums
        for beat in range(bpb):
            song.add("drums", t0 + beat, 0.5, "snare" if beat % 2 else "kick", 0.9 if beat % 2 else 1.0)
            song.add("drums", t0 + beat + 0.5, 0.25, "hat", 0.4)
        if r.random() < 0.35:
            song.add("drums", t0 + 2.5, 0.25, "kick", 0.8)
        if bar % 4 == 3:  # fill into the next phrase
            for i in range(4):
                song.add("drums", t0 + 3 + i * 0.25, 0.25, "tom_high" if i < 2 else "tom_low", 0.7 + i * 0.05)
        if bar % 8 == 0:
            song.add("drums", t0, 2, "crash", 0.7)
        # stabs: brass chord hits on the off-beats
        for hit in ([0, 1.5, 3] if bar % 2 == 0 else [0, 2.5]):
            for p in _chord(song, deg, 4):
                song.add("stabs", t0 + hit, 0.3, p, 0.6)

    _tune(song, r, "lead")
    return song


ENDINGS = {4: [[2, 2], [1, 1, 2], [3, 1]], 3: [[2, 1], [1, 1, 1], [3]]}


def _tune(song, r, track, transpose=0, velocity=1.0):
    """A melody in phrases A A' B A (four bars each) on the song's chords."""
    end = song.bars * song.beats_per_bar
    for start in range(0, song.bars, 16):
        phrase_a, motif_a = _melody_phrase(song, r, 4, start)
        varied = motif_a[:3] + [(r.choice(ENDINGS[song.beats_per_bar]), motif_a[3][1])]
        phrase_a2, _ = _melody_phrase(song, r, 4, start + 4, varied)
        phrase_b, _ = _melody_phrase(song, r, 4, start + 8)
        phrase_a3, _ = _melody_phrase(song, r, 4, start + 12, motif_a)
        for t, length, pitch, vel in phrase_a + phrase_a2 + phrase_b + phrase_a3:
            if t < end:
                song.add(track, t, length, pitch + transpose, vel * velocity)


def compose_mood(mood, seed=0, scale=None, key=None, tempo=None, bars=16):
    """Compose a looping fantasy piece for a place (see MOODS and the module docstring).
    render_layers() then gives that mood's two layers."""
    spec = MOODS[mood]
    r = random.Random(f"music-{mood}-{seed}")
    scale = scale or r.choice(spec["scales"])
    key = key if key is not None else r.randrange(12)
    if isinstance(key, str):
        key = NOTE_NAMES.index(key.upper())
    tempo = tempo or r.choice(spec["tempos"])
    bars = max(4, (bars + 3) // 4 * 4)
    bpb = spec["beats"]
    song = Song(tempo, key, scale, bars, beats_per_bar=bpb, seed=seed)
    song.mood, song.layers, song.reverb = mood, spec["layers"], spec["reverb"]
    family = ("dark" if mood in ("dungeon", "stealth", "boss")
              else "major" if scale in ("major", "mixolydian") else "minor")
    a, b = r.choice(PROGRESSIONS[family]), r.choice(PROGRESSIONS[family])
    song.progression = ((a * 2 + b + a) * (bars // 16 + 1))[:bars]
    tracks = {t for layer in spec["layers"].values() for t in layer}
    roll = r.choice([[0, 1, 2, 3, 4, 3, 2, 1], [0, 2, 1, 3, 2, 4, 3, 1], [4, 3, 2, 1, 0, 1, 2, 3]])

    for bar in range(bars):
        deg = song.progression[bar]
        song.chords.append(_chord(song, deg, 3))
        t0 = bar * bpb
        root = _degree_pitch(song, deg, 2)
        if "pad" in tracks:
            for p in _chord(song, deg, 4):
                song.add("pad", t0, bpb, p, 0.45)
        if "harp" in tracks:  # rolling eighths over two octaves
            tones = _chord(song, deg, 3, 5)
            for i in range(bpb * 2):
                song.add("harp", t0 + i * 0.5, 1.5, tones[roll[i % 8]], 0.6 if i % 2 else 0.75)
        if "drone" in tracks and bar % 4 == 0:  # tonic and fifth, held through the phrase
            for p in (_degree_pitch(song, 0, 2), _degree_pitch(song, 4, 2)):
                song.add("drone", t0, 4 * bpb, p, 0.5)
        if "bass_soft" in tracks:
            if bpb == 3:
                song.add("bass_soft", t0, 1, root, 0.7)
            else:
                song.add("bass_soft", t0, 2, root, 0.6)
                song.add("bass_soft", t0 + 2, 2, root + (7 if r.random() < 0.4 else 0), 0.5)
        if "lute" in tracks:
            if bpb == 3:  # oom-pa-pa: low root, then two strummed chords
                song.add("lute", t0, 1, root + 12, 0.75)
                for beat in (1, 2):
                    for i, p in enumerate(_chord(song, deg, 4)):
                        song.add("lute", t0 + beat + i * 0.04, 0.9, p, 0.55)
            else:  # strummed on beats one and three
                for beat in (0, 2):
                    for i, p in enumerate(_chord(song, deg, 3, 4)):
                        song.add("lute", t0 + beat + i * 0.05, 1.8, p, 0.5)
        if "bell" in tracks and r.random() < 0.5:
            song.add("bell", t0 + r.choice([0, 1, 2, 2.5]), 2, r.choice(_chord(song, deg, 5)), 0.5)
        if "strings" in tracks:
            low = 2 if mood == "dungeon" else 3
            for p in _chord(song, deg, low)[:2]:
                song.add("strings", t0, bpb, p, 0.5)
            song.add("strings", t0, bpb, _degree_pitch(song, deg + 4, low + 1), 0.45)
        if "timpani" in tracks and bar % 4 == 0:
            for i in range(8):  # a swelling roll into the phrase
                song.add("timpani", t0 + i * 0.125, 0.25, _degree_pitch(song, 0, 2), 0.3 + i * 0.07)
        if "bass_pulse" in tracks:
            for i in range(bpb * 2):
                song.add("bass_pulse", t0 + i * 0.5, 0.4, root, 0.65 if i % 2 == 0 else 0.45)
        if "perc_light" in tracks:
            for i in range(bpb * 2):
                song.add("perc_light", t0 + i * 0.5, 0.25, "hat", 0.3 if i % 2 else 0.45)
        if "bass_drive" in tracks:
            for i in range(bpb * 4):
                song.add("bass_drive", t0 + i * 0.25, 0.22, root + (12 if i % 4 == 2 else 0),
                         0.8 if i % 4 == 0 else 0.6)
        if "drums" in tracks:
            for beat in range(bpb):
                song.add("drums", t0 + beat, 0.5, "snare" if beat % 2 else "kick", 0.9 if beat % 2 else 1.0)
                song.add("drums", t0 + beat + 0.5, 0.25, "hat", 0.4)
            if bar % 4 == 3:
                for i in range(4):
                    song.add("drums", t0 + 3 + i * 0.25, 0.25, "tom_high" if i < 2 else "tom_low", 0.7 + i * 0.05)
            if bar % 8 == 0:
                song.add("drums", t0, 2, "crash", 0.7)
        if "stabs" in tracks:
            for hit in ([0, 1.5, 3] if bar % 2 == 0 else [0, 2.5]):
                for p in _chord(song, deg, 4):
                    song.add("stabs", t0 + hit, 0.3, p, 0.55)
        if "hand_drum" in tracks:
            if mood == "dungeon":  # slow heartbeat
                song.add("hand_drum", t0, 0.5, "frame_low", 0.8)
                song.add("hand_drum", t0 + 0.4, 0.5, "frame_low", 0.55)
            elif bpb == 3:
                song.add("hand_drum", t0, 0.5, "frame_low", 0.85)
                for beat in (1, 2):
                    song.add("hand_drum", t0 + beat, 0.5, "frame_high", 0.6)
                for i in range(6):
                    song.add("hand_drum", t0 + i * 0.5, 0.25, "shaker", 0.45 if i % 2 else 0.3)
            else:
                for beat, name, vel in ((0, "frame_low", 0.8), (1.5, "frame_high", 0.5), (2.5, "frame_high", 0.55),
                                        (3, "frame_low", 0.6)):
                    song.add("hand_drum", t0 + beat, 0.5, name, vel)

    if "flute" in tracks:
        _tune(song, r, "flute", transpose=12, velocity=0.9)
    if "fiddle" in tracks:
        _tune(song, r, "fiddle", transpose=12)
    if "lead" in tracks:
        _tune(song, r, "lead")
    return song


def stinger(kind, song=None, seed=0):
    """A short cue in the song's key and tempo: victory or defeat (2 bars plus a held chord); rise (one bar
    swelling into the next downbeat, for the music heating up), hit (a single accented chord) or alert
    (a sharp, clashing chord for being spotted)."""
    base = song or compose(seed)
    if kind in ("rise", "hit", "alert"):
        return _short_stinger(kind, base)
    if kind == "victory":
        s = Song(base.tempo, (base.key + (3 if base.scale not in ("major", "mixolydian") else 0)) % 12, "major", 3)
        prog = [0, 3, 4, 0]
    elif kind == "defeat":
        s = Song(max(60, base.tempo - 30), base.key, "minor", 3)
        prog = [0, 5, 3, 0]
    else:
        raise ValueError(f"stinger kind is one of {STINGERS}")
    s.seed = base.seed
    s.progression = prog
    for i, deg in enumerate(prog[:3]):
        t0 = i * 2 if i < 2 else 4
        length = 2 if i < 2 else 8
        for p in _chord(s, deg if i < 2 else prog[3], 4):
            s.add("stabs" if kind == "victory" else "strings", t0, length, p, 0.75)
        s.add("bass_soft", t0, length, _degree_pitch(s, deg if i < 2 else 0, 2), 0.7)
    melody = [(0, 0.5, 4), (0.5, 0.5, 4), (1, 1, 7), (2, 1, 5), (3, 1, 6), (4, 6, 7)] if kind == "victory" else \
        [(0, 1.5, 4), (1.5, 0.5, 3), (2, 2, 2), (4, 6, 0)]
    for start, length, deg in melody:
        s.add("lead", start, length, _degree_pitch(s, deg, 4), 0.85)
    s.add("timpani", 0, 1, _degree_pitch(s, 0, 2), 0.9)
    s.add("timpani", 4, 4, _degree_pitch(s, 0, 2), 1.0)
    s.add("drums" if kind == "victory" else "perc_light", 4, 4, "crash", 0.8)
    s.bars = 3
    s.loop = False
    return s


STINGERS = ("victory", "defeat", "rise", "hit", "alert")


def _short_stinger(kind, base):
    s = Song(base.tempo, base.key, base.scale, 2, base.beats_per_bar, seed=base.seed)
    s.progression = [0, 0]
    bpb = s.beats_per_bar
    tonic = _chord(s, 0, 4)
    if kind == "rise":                       # a bar-long crescendo landing on the next downbeat
        for i in range(bpb * 4):
            s.add("timpani", i * 0.25, 0.3, _degree_pitch(s, 0, 2), 0.25 + 0.7 * i / (bpb * 4))
        for k, p in enumerate(_chord(s, 4, 3)):
            for i in range(bpb * 2):
                s.add("strings", i * 0.5, 0.5, p + (12 if k == 2 and i >= bpb else 0), 0.2 + 0.6 * i / (bpb * 2))
        for p in tonic:
            s.add("stabs", bpb, 1.5, p, 0.85)
        s.add("drums", bpb, 2, "crash", 0.85)
        s.add("timpani", bpb, 2, _degree_pitch(s, 0, 2), 1.0)
    elif kind == "hit":
        for p in tonic:
            s.add("stabs", 0, 1.0, p, 0.9)
        s.add("timpani", 0, 2, _degree_pitch(s, 0, 2), 1.0)
        s.add("drums", 0, 2, "crash", 0.8)
    else:                                    # alert: the tonic against its flat second, high and short
        for p in (tonic[0] + 12, tonic[0] + 13, tonic[0] + 19):
            s.add("stabs", 0, 0.6, p, 0.9)
            s.add("strings", 0.5, 2.5, p, 0.6)
        s.add("timpani", 0, 1, _degree_pitch(s, 0, 2), 0.9)
        s.add("perc_light", 0, 1, "crash", 0.7)
    s.bars = 2
    s.loop = False
    return s


# --------------------------------------------------------------------------- MIDI

def _vlq(n):
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.append((n & 0x7F) | 0x80)
        n >>= 7
    return bytes(reversed(out))


def midi_bytes(song, tracks=None, ppq=480):
    """A Standard MIDI File (format 1) of the song's tracks."""
    names = [t for t in (tracks or list(song.tracks)) if t in song.tracks]

    def chunk(events):
        events.sort(key=lambda e: (e[0], e[1]))
        data, last = bytearray(), 0
        for tick, _, payload in events:
            data += _vlq(tick - last) + payload
            last = tick
        data += b"\x00\xff\x2f\x00"
        return b"MTrk" + struct.pack(">I", len(data)) + bytes(data)

    tempo_us = int(60_000_000 / song.tempo)
    meta = [(0, 0, b"\xff\x51\x03" + tempo_us.to_bytes(3, "big")),
            (0, 0, b"\xff\x58\x04" + bytes([song.beats_per_bar, 2, 24, 8])),
            (0, 0, b"\xff\x03" + _vlq(9) + b"procibatt")]
    chunks = [chunk(meta)]
    for name in names:
        program, ch = GM.get(name, (0, 0))
        title = name.encode()
        ev = [(0, 0, b"\xff\x03" + _vlq(len(title)) + title)]
        if ch != 9:
            ev.append((0, 0, bytes([0xC0 | ch, program])))
        for start, length, pitch, vel in song.tracks[name]:
            note = DRUM_NOTES[pitch] if isinstance(pitch, str) else int(pitch)
            on, off = int(round(start * ppq)), int(round((start + length) * ppq))
            v = max(1, min(127, int(vel * 127)))
            ev.append((on, 1, bytes([0x90 | ch, note, v])))
            ev.append((max(off, on + 1), 0, bytes([0x80 | ch, note, 0])))  # offs sort before ons at a tick
        chunks.append(chunk(ev))
    header = b"MThd" + struct.pack(">IHHH", 6, 1, len(chunks), ppq)
    return header + b"".join(chunks)


def write_midi(song, path, tracks=None):
    with open(path, "wb") as f:
        f.write(midi_bytes(song, tracks))


# --------------------------------------------------------------------------- synthesis

def _np():
    import numpy as np
    return np


def _hz(pitch):
    return 440.0 * 2 ** ((pitch - 69) / 12)


def _fft_lowpass(x, cutoff, order=2):
    np = _np()
    n = len(x)
    spec = np.fft.rfft(x)
    f = np.fft.rfftfreq(n, 1 / RATE)
    spec *= 1 / np.sqrt(1 + (f / cutoff) ** (2 * order))
    return np.fft.irfft(spec, n)


def _additive(freq, n, harmonic_amp, harmonic_decay=None, vibrato=0.0, detune=0.0, rng=None):
    """Sum of harmonics k=1..; amplitude a(k), each decaying at rate d(k) per second."""
    np = _np()
    t = np.arange(n) / RATE
    f = np.full(n, freq) * (1 + detune)
    if vibrato:
        f = f * (1 + vibrato * np.sin(2 * np.pi * 5.2 * t) * np.clip(t / 0.3, 0, 1))
    phase = np.cumsum(f) / RATE + (rng.random() if rng is not None else 0)
    out = np.zeros(n)
    k = 1
    while k * freq < RATE * 0.45 and k <= 24:
        a = harmonic_amp(k)
        if a:
            h = a * np.sin(2 * np.pi * k * phase)
            if harmonic_decay is not None:
                h *= np.exp(-harmonic_decay(k) * t)
            out += h
        k += 1
    return out


def _adsr(n, attack, decay, sustain, release):
    np = _np()
    t = np.arange(n) / RATE
    total = n / RATE
    e = np.where(t < attack, t / max(attack, 1e-4), sustain + (1 - sustain) * np.exp(-(t - attack) / max(decay, 1e-4)))
    return e * np.clip((total - t) / max(release, 1e-4), 0, 1)


def _voice(instrument, pitch, seconds, vel, rng):
    """Samples of one note (the release is included inside `seconds`)."""
    np = _np()
    f = _hz(pitch)
    if instrument == "pad":
        n = int((seconds + 0.6) * RATE)
        x = sum(_additive(f, n, lambda k: 1 / k, detune=d, rng=rng) for d in (-0.006, 0.0, 0.005)) / 3
        return x * _adsr(n, 0.5, 1.0, 0.85, 0.6) * vel * 0.5
    if instrument == "arp":
        n = int((seconds + 0.4) * RATE)
        x = _additive(f, n, lambda k: 1 / k ** 1.2, lambda k: 3 + k * 2.2)
        return x * _adsr(n, 0.003, 0.3, 0.0, 0.05) * vel * 0.6
    if instrument.startswith("bass"):
        n = int((seconds + 0.05) * RATE)
        bright = {"bass_soft": 0.6, "bass_pulse": 1.0, "bass_drive": 1.4}[instrument]
        x = _additive(f, n, lambda k: (1 / k) * (1 if k == 1 else bright), lambda k: (k - 1) * 9 / bright)
        x = np.tanh(x * (1 + bright)) / np.tanh(1 + bright)
        return x * _adsr(n, 0.005, 0.25, 0.7, 0.04) * vel * 0.7
    if instrument == "strings":
        n = int((seconds + 0.4) * RATE)
        x = sum(_additive(f, n, lambda k: 1 / k ** 1.1, vibrato=0.004, detune=d, rng=rng) for d in (-0.003, 0.003)) / 2
        return x * _adsr(n, 0.25, 0.8, 0.9, 0.4) * vel * 0.45
    if instrument in ("lead", "stabs"):
        n = int((seconds + 0.12) * RATE)
        t = np.arange(n) / RATE
        # brass: higher harmonics swell in after the attack (a filter envelope)
        x = np.zeros(n)
        k = 1
        while k * f < RATE * 0.45 and k <= 16:
            open_ = np.clip(t / (0.03 * math.sqrt(k)), 0, 1) * (0.55 + 0.45 * np.exp(-t * 3))
            x += (1 / k) * open_ ** (0.5 + 0.3 * k) * np.sin(2 * np.pi * k * f * t * (1 + 0.003 * np.sin(2 * np.pi * 5 * t)))
            k += 1
        x = np.tanh(x * 1.5)
        env = _adsr(n, 0.02 if instrument == "lead" else 0.008, 0.25, 0.75 if instrument == "lead" else 0.3, 0.1)
        return x * env * vel * (0.45 if instrument == "lead" else 0.3)
    if instrument == "harp":
        n = int((seconds + 1.2) * RATE)
        x = _additive(f, n, lambda k: 1 / k ** 1.6, lambda k: 1.2 + k * 0.9)
        return x * _adsr(n, 0.002, 2.0, 0.0, 0.3) * vel * 0.55
    if instrument == "lute":
        n = int((seconds + 0.3) * RATE)
        # plucked near the bridge: a comb in the harmonics, the upper ones dying fast
        x = _additive(f, n, lambda k: abs(math.sin(math.pi * k * 0.18)) / k, lambda k: 2.5 + k * 2.8)
        return x * _adsr(n, 0.002, 0.6, 0.0, 0.08) * vel * 0.6
    if instrument == "flute":
        n = int((seconds + 0.15) * RATE)
        x = _additive(f, n, lambda k: (1.0, 0.25, 0.12)[k - 1] if k <= 3 else 0, vibrato=0.006, rng=rng)
        breath = _fft_lowpass(rng.standard_normal(n), min(f * 3, 9000)) * 0.12
        return (x + breath) * _adsr(n, 0.06, 0.3, 0.8, 0.12) * vel * 0.45
    if instrument == "fiddle":
        n = int((seconds + 0.12) * RATE)
        x = _additive(f, n, lambda k: 1 / k, vibrato=0.007, rng=rng)
        bow = _fft_lowpass(rng.standard_normal(n), 5000) * 0.05
        return (x + bow) * _adsr(n, 0.05, 0.2, 0.85, 0.08) * vel * 0.35
    if instrument == "drone":
        n = int((seconds + 1.0) * RATE)
        t = np.arange(n) / RATE
        x = sum(_additive(f, n, lambda k: (1.0 if k % 2 else 0.45) / k ** 0.8, detune=d, rng=rng)
                for d in (-0.002, 0.002)) / 2
        return x * (0.85 + 0.15 * np.sin(2 * np.pi * 0.21 * t)) * _adsr(n, 1.2, 2.0, 0.9, 1.0) * vel * 0.4
    if instrument == "bell":
        n = int((seconds + 2.0) * RATE)
        t = np.arange(n) / RATE
        x = np.zeros(n)
        for ratio, amp, decay in ((0.5, 0.5, 0.9), (1.0, 1.0, 1.4), (1.19, 0.5, 2.0), (1.56, 0.35, 2.6),
                                  (2.0, 0.4, 3.2), (2.51, 0.25, 4.0), (3.01, 0.2, 5.0)):
            if f * ratio < RATE * 0.45:
                x += amp * np.sin(2 * np.pi * f * ratio * t + rng.random() * 6.283) * np.exp(-decay * t)
        return x * np.clip(t / 0.003, 0, 1) * vel * 0.3
    if instrument == "timpani":
        n = int((seconds + 1.0) * RATE)
        t = np.arange(n) / RATE
        fr = f * (1 + 0.15 * np.exp(-t * 20))
        x = np.sin(2 * np.pi * np.cumsum(fr) / RATE) * np.exp(-t * 1.6)
        x += 0.4 * np.sin(2 * np.pi * np.cumsum(fr * 1.5) / RATE) * np.exp(-t * 3)
        x += rng.standard_normal(n) * np.exp(-t * 40) * 0.3
        return x * vel * 0.8
    if instrument == "piano":
        n = int((seconds + 0.8) * RATE)
        t = np.arange(n) / RATE
        # struck strings: bright at first, upper partials (slightly sharp) dying faster; low notes ring longer
        x = np.zeros(n)
        ring = 0.8 + 3.0 * 2 ** (-(pitch - 48) / 24)
        k = 1
        while k * f < RATE * 0.45 and k <= 14:
            fk = k * f * math.sqrt(1 + 0.0004 * k * k)
            x += (1 / k ** 1.3) * np.sin(2 * np.pi * fk * t + rng.random() * 6.283) * np.exp(-t * (1 + k * 0.7) / ring)
            k += 1
        x += _fft_lowpass(rng.standard_normal(n), 3000) * np.exp(-t * 80) * 0.15  # the hammer
        release = np.clip((seconds + 0.8 - t) / 0.3, 0, 1)
        return x * np.clip(t / 0.002, 0, 1) * release * vel * 0.5
    if instrument in ("guitar", "e_guitar", "pluck_bass"):
        n = int((seconds + 0.4) * RATE)
        if instrument == "pluck_bass":
            x = _additive(f, n, lambda k: abs(math.sin(math.pi * k * 0.25)) / k ** 1.2, lambda k: 1.5 + k * 2.0)
            return np.tanh(x * 1.4) * _adsr(n, 0.004, 0.9, 0.35, 0.06) * vel * 0.65
        x = _additive(f, n, lambda k: abs(math.sin(math.pi * k * 0.13)) / k ** 0.9, lambda k: 1.0 + k * 1.6,
                      detune=0.0015, rng=rng)
        if instrument == "e_guitar":  # an overdriven amp
            x = _fft_lowpass(np.tanh(x * 6.0), 3200) * 0.8
            return x * _adsr(n, 0.003, 1.5, 0.6, 0.08) * vel * 0.4
        return x * _adsr(n, 0.002, 1.2, 0.0, 0.1) * vel * 0.55
    if instrument == "organ":
        n = int((seconds + 0.08) * RATE)
        # drawbars: the fundamental with an octave, a twelfth and two octaves up
        x = _additive(f, n, lambda k: {1: 1.0, 2: 0.6, 3: 0.45, 4: 0.35, 8: 0.15}.get(k, 0.0), vibrato=0.003, rng=rng)
        return x * _adsr(n, 0.01, 0.1, 1.0, 0.06) * vel * 0.35
    if instrument == "clarinet":
        n = int((seconds + 0.12) * RATE)
        x = _additive(f, n, lambda k: (1 / k) if k % 2 else 0.04 / k, vibrato=0.003, rng=rng)
        breath = _fft_lowpass(rng.standard_normal(n), min(f * 2, 6000)) * 0.04
        return (np.tanh(x * 1.3) + breath) * _adsr(n, 0.04, 0.2, 0.85, 0.1) * vel * 0.4
    if instrument == "mallet":  # a xylophone bar: a short, woody partial at four times the note
        n = int((seconds + 0.5) * RATE)
        t = np.arange(n) / RATE
        x = np.sin(2 * np.pi * f * t) * np.exp(-t * 7) + 0.4 * np.sin(2 * np.pi * f * 3.93 * t) * np.exp(-t * 18)
        return x * np.clip(t / 0.001, 0, 1) * vel * 0.55
    raise ValueError(instrument)


# every melodic voice _voice() plays, and every drum _drum() hits (for note() and the instruments kit)
VOICES = ["pad", "arp", "bass_soft", "bass_pulse", "bass_drive", "strings", "lead", "stabs", "harp", "lute", "flute",
          "fiddle", "drone", "bell", "timpani", "piano", "guitar", "e_guitar", "pluck_bass", "organ", "clarinet",
          "mallet"]
DRUMS = ["kick", "snare", "hat", "open_hat", "tom_low", "tom_high", "crash", "frame_low", "frame_high", "shaker"]


def note(voice, pitch=60, seconds=0.5, velocity=0.8, seed=0):
    """One note as mono float samples at RATE, for a game to play when a character plays an instrument:
    a VOICES name with a MIDI pitch (60 = middle C), or a DRUMS name (pitch is ignored). The sound
    rings on past `seconds` (a plucked or struck note's own decay). Needs numpy."""
    from .noise import rng_for
    rng = rng_for("note", voice, pitch, seed)
    if voice in DRUMS:
        x = _drum(voice, velocity, rng)
    elif voice in VOICES:
        x = _voice(voice, pitch, seconds, velocity, rng)
    else:
        raise ValueError(f"unknown voice {voice!r}: use one of {VOICES + DRUMS}")
    return x.astype("float32")


def _drum(name, vel, rng):
    np = _np()
    if name == "kick":
        n = int(0.4 * RATE)
        t = np.arange(n) / RATE
        f = 45 + 110 * np.exp(-t * 30)
        x = np.sin(2 * np.pi * np.cumsum(f) / RATE) * np.exp(-t * 9)
        x += rng.standard_normal(n) * np.exp(-t * 300) * 0.3
        return np.tanh(x * 1.5) * vel
    if name == "snare":
        n = int(0.3 * RATE)
        t = np.arange(n) / RATE
        body = np.sin(2 * np.pi * 190 * t) * np.exp(-t * 25)
        rattle = _fft_lowpass(rng.standard_normal(n), 6000) * np.exp(-t * 14) * 0.5
        return (body * 0.6 + rattle) * vel * 0.8
    if name in ("hat", "open_hat"):
        n = int((0.08 if name == "hat" else 0.35) * RATE)
        t = np.arange(n) / RATE
        w = rng.standard_normal(n)
        w = w - _fft_lowpass(w, 7000)
        return w * np.exp(-t * (60 if name == "hat" else 9)) * vel * 0.35
    if name.startswith("tom"):
        n = int(0.45 * RATE)
        t = np.arange(n) / RATE
        f0 = 95 if name == "tom_low" else 150
        f = f0 * (1 + 0.5 * np.exp(-t * 18))
        return np.sin(2 * np.pi * np.cumsum(f) / RATE) * np.exp(-t * 7) * vel * 0.8
    if name.startswith("frame"):  # a frame drum: a thumped skin with a little rattle
        n = int(0.5 * RATE)
        t = np.arange(n) / RATE
        f0 = 78 if name == "frame_low" else 185
        f = f0 * (1 + 0.25 * np.exp(-t * 30))
        x = np.sin(2 * np.pi * np.cumsum(f) / RATE) * np.exp(-t * (8 if name == "frame_low" else 16))
        slap = _fft_lowpass(rng.standard_normal(n), 2500) * np.exp(-t * 60) * (0.2 if name == "frame_low" else 0.5)
        return (x + slap) * vel * 0.8
    if name == "shaker":
        n = int(0.12 * RATE)
        t = np.arange(n) / RATE
        w = rng.standard_normal(n)
        w = w - _fft_lowpass(w, 4500)
        return w * np.clip(t / 0.015, 0, 1) * np.exp(-t * 35) * vel * 0.3
    if name == "crash":
        n = int(2.0 * RATE)
        t = np.arange(n) / RATE
        w = rng.standard_normal(n)
        w = w - _fft_lowpass(w, 3500)
        return w * np.exp(-t * 3.0) * vel * 0.2
    raise ValueError(name)


TRACK_MIX = {  # gain, pan (-1 left .. 1 right)
    "pad": (0.55, 0.0), "arp": (0.42, 0.35), "bass_soft": (0.7, 0.0), "bass_pulse": (0.6, 0.0),
    "bass_drive": (0.55, 0.0), "strings": (0.5, -0.3), "lead": (0.55, 0.1), "stabs": (0.42, -0.15),
    "perc_light": (0.55, 0.2), "drums": (0.75, 0.0), "timpani": (0.7, -0.1),
    "harp": (0.5, -0.3), "lute": (0.55, -0.25), "flute": (0.5, 0.25), "fiddle": (0.55, 0.3),
    "drone": (0.45, 0.0), "bell": (0.4, 0.4), "hand_drum": (0.65, 0.1),
}
CUTOFFS = {"pad": 1400, "strings": 2600, "drone": 1800, "fiddle": 4000}  # per-track lowpass (Hz)


def render_track(song, name, seed=0):
    """One track as a mono float array of the song's length plus a tail."""
    np = _np()
    from .noise import rng_for
    rng = rng_for("music", song.seed, seed, name)  # stable across runs (unlike hash())
    spb = 60.0 / song.tempo
    tail = 2.5
    out = np.zeros(int((song.seconds + tail) * RATE))
    cache = {}
    for start, length, pitch, vel in song.tracks.get(name, []):
        key = (pitch, round(length, 3), round(vel, 2))
        if key not in cache or isinstance(pitch, str):  # drums vary every hit
            if isinstance(pitch, str):
                cache[key] = _drum(pitch, vel, rng)
            else:
                inst = "timpani" if name == "timpani" else name
                cache[key] = _voice(inst, pitch, length * spb, vel, rng)
        x = cache[key]
        i = int(start * spb * RATE)
        j = min(i + len(x), len(out))
        out[i:j] += x[:j - i]
    if name in CUTOFFS:
        out = _fft_lowpass(out, CUTOFFS[name])
    return out


def mix(song, tracks, loop=True, reverb=0.22, seed=0):
    """Stereo mix of the named tracks. With loop=True the result is exactly the
    song's length and the reverb tail wraps onto the start (seamless loop)."""
    np = _np()
    from . import sfx

    length = int(song.seconds * RATE)
    stereo = None
    for name in tracks:
        if name not in song.tracks:
            continue
        x = render_track(song, name, seed)
        gain, pan = TRACK_MIX.get(name, (0.5, 0.0))
        lr = np.stack([x * gain * math.cos((pan + 1) * math.pi / 4), x * gain * math.sin((pan + 1) * math.pi / 4)], 1)
        stereo = lr if stereo is None else stereo + lr
    if stereo is None:
        return np.zeros((length, 2))
    rng = np.random.default_rng(seed)
    wet = np.stack([sfx.reverb(stereo[:, c], rng, size=0.5 + 0.1 * c, mix=reverb, tail=0.0) for c in (0, 1)], 1)
    out = wet[:stereo.shape[0]]
    if loop:
        tail = out[length:]
        out = out[:length].copy()
        out[:len(tail)] += tail[:length]
    out = np.tanh(out * 1.2)
    return out / max(np.abs(out).max(), 1e-9) * 0.85


def render_layers(song, seed=0):
    """The song's layers (for a battle theme {'calm', 'tension', 'battle'}) -> stereo loops of identical length."""
    return {name: mix(song, tracks, loop=True, reverb=song.reverb, seed=seed) for name, tracks in song.layers.items()}


def render_stinger(kind, song=None, seed=0):
    s = stinger(kind, song, seed)
    return mix(s, list(s.tracks), loop=False, reverb=0.3, seed=seed)
