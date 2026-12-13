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
}

LAYERS = {"calm": ["pad", "arp", "bass_soft"],
          "tension": ["pad", "arp", "bass_pulse", "strings", "perc_light"],
          "battle": ["pad", "bass_drive", "strings", "lead", "stabs", "drums"]}

# General MIDI program numbers (0-based) for each track, and the MIDI channel
GM = {"pad": (89, 0), "arp": (46, 1), "bass_soft": (38, 2), "bass_pulse": (38, 2), "bass_drive": (38, 2),
      "strings": (48, 3), "lead": (61, 4), "stabs": (61, 5), "perc_light": (0, 9), "drums": (0, 9),
      "timpani": (47, 6)}
DRUM_NOTES = {"kick": 36, "snare": 38, "hat": 42, "open_hat": 46, "tom_low": 45, "tom_high": 50, "crash": 49}


class Song:
    """A score: tracks of notes (start_beat, length_beats, midi_pitch or drum name, velocity 0..1)."""

    def __init__(self, tempo, key, scale, bars, beats_per_bar=4, seed=0):
        self.tempo, self.key, self.scale, self.bars = tempo, key, scale, bars
        self.beats_per_bar, self.seed = beats_per_bar, seed
        self.tracks = {}
        self.chords = []  # per bar: list of midi pitches of the chord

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
                "layers": {k: [t for t in v if t in self.tracks] for k, v in LAYERS.items()}}


# --------------------------------------------------------------------------- composition

def _degree_pitch(song, degree, octave):
    sc = SCALES[song.scale]
    o, d = divmod(degree, len(sc))
    return 12 * (octave + o + 1) + song.key + sc[d]


def _chord(song, degree, octave=4, size=3):
    return [_degree_pitch(song, degree + 2 * i, octave) for i in range(size)]


def _melody_phrase(song, r, bars, start_bar, motif=None):
    """Four bars of melody built on chord tones with stepwise passing notes.
    Returns notes relative to start_bar and the motif (rhythm + contour) used."""
    rhythms = [[1, 1, 1, 1], [1.5, 0.5, 1, 1], [0.5, 0.5, 1, 2], [2, 1, 1], [1, 0.5, 0.5, 2], [3, 1], [1, 1, 2]]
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
            strong = beat in (0.0, 2.0)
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

    # lead melody, phrases A A' B A
    for start in range(0, bars, 16):
        phrase_a, motif_a = _melody_phrase(song, r, 4, start)
        varied = motif_a[:3] + [(r.choice([[2, 2], [1, 1, 2], [3, 1]]), motif_a[3][1])]
        phrase_a2, _ = _melody_phrase(song, r, 4, start + 4, varied)
        phrase_b, _ = _melody_phrase(song, r, 4, start + 8)
        phrase_a3, _ = _melody_phrase(song, r, 4, start + 12, motif_a)
        for n in phrase_a + phrase_a2 + phrase_b + phrase_a3:
            if n[0] < bars * bpb:
                song.add("lead", *n)
    return song


def stinger(kind, song=None, seed=0):
    """A short victory or defeat cue (2 bars plus a held chord), in the song's key."""
    base = song or compose(seed)
    if kind == "victory":
        s = Song(base.tempo, (base.key + (3 if base.scale not in ("major", "mixolydian") else 0)) % 12, "major", 3)
        prog = [0, 3, 4, 0]
    elif kind == "defeat":
        s = Song(max(60, base.tempo - 30), base.key, "minor", 3)
        prog = [0, 5, 3, 0]
    else:
        raise ValueError("stinger kind is 'victory' or 'defeat'")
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
    if instrument == "timpani":
        n = int((seconds + 1.0) * RATE)
        t = np.arange(n) / RATE
        fr = f * (1 + 0.15 * np.exp(-t * 20))
        x = np.sin(2 * np.pi * np.cumsum(fr) / RATE) * np.exp(-t * 1.6)
        x += 0.4 * np.sin(2 * np.pi * np.cumsum(fr * 1.5) / RATE) * np.exp(-t * 3)
        x += rng.standard_normal(n) * np.exp(-t * 40) * 0.3
        return x * vel * 0.8
    raise ValueError(instrument)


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
}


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
    if name == "pad":
        out = _fft_lowpass(out, 1400)
    elif name == "strings":
        out = _fft_lowpass(out, 2600)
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
    """{'calm', 'tension', 'battle'} -> stereo loops of identical length."""
    return {name: mix(song, tracks, loop=True, seed=seed) for name, tracks in LAYERS.items()}


def render_stinger(kind, song=None, seed=0):
    s = stinger(kind, song, seed)
    return mix(s, list(s.tracks), loop=False, reverb=0.3, seed=seed)
