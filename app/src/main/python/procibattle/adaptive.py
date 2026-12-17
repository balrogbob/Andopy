"""Adaptive music: stems that fade in and out with the action, kept in time by a conductor.

music.compose() and music.compose_mood() write a score whose instrument tracks are grouped into layers,
from quiet to busy (calm, tension, battle; hidden, wary, alert...). Here each track becomes a stem: a
stereo loop of the same length as every other, mixed so the stems add up to the layers. A Score gives
each stem the range of intensity (0 to 1) it plays over, with a short fade at each end, so instead of
three fixed mixes a game gets a smooth climb: the pulsing bass creeps in, the strings join, the drums
kick in, and the soft bass drops out as the driving one takes over.

The Conductor turns what happens in a game into that intensity and keeps musical time:

    score = adaptive.Score(music.compose_mood("stealth", seed=4))
    stems = adaptive.render_stems(score)               # {track: stereo loop}, all the same length
    band = adaptive.Conductor(score)
    band.set(0.1)                                      # the resting level: sneaking about
    band.threat(0.9)                                   # spotted: up to the alert layer, held a while
    events = band.step(dt, clock=voice.position)       # beats, bars, layer changes, stingers
    for track, gain in band.gains().items(): ...       # set each stem's volume

Changes wait for the next beat (or bar) so they land in time; the intensity rises quickly and falls
slowly, and a threat holds it up for a few seconds before it eases back to the resting level. Climbing
into the top layer plays a "hit" stinger on that beat; stinger(kind) queues any other (music.STINGERS)
for the next bar line, such as a "rise" a bar ahead of a boss's entrance. danger() turns a few game
facts into an intensity.

render_adaptive() plays the whole thing offline along an intensity curve (for a trailer, a preview or a
game without a mixer), and chart() draws what it did.
"""

import math

import numpy as np

from . import music

RATE = music.RATE


def _smooth(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def _clamp(x):
    return min(1.0, max(0.0, float(x)))


class Score:
    """A song's tracks as stems with intensity ranges. Layer k of n sits at intensity k / (n - 1); a stem
    fades in halfway between the layer before its first and that layer, and out halfway past its last.
    fade: the width of each fade, in intensity."""

    def __init__(self, song, fade=0.16):
        self.song = song
        self.layers = list(song.layers)
        n = len(self.layers)
        self.levels = {name: (k / (n - 1) if n > 1 else 0.0) for k, name in enumerate(self.layers)}
        self.stems = []
        for tracks in song.layers.values():
            for t in tracks:
                if t in song.tracks and t not in self.stems:
                    self.stems.append(t)
        self.ranges = {}
        lv = [self.levels[name] for name in self.layers]
        for t in self.stems:
            ks = [k for k, name in enumerate(self.layers) if t in song.layers[name]]
            first, last = ks[0], ks[-1]
            start = None if first == 0 else (lv[first - 1] + lv[first]) / 2
            end = None if last == n - 1 else (lv[last] + lv[last + 1]) / 2
            self.ranges[t] = (start, end)
        gap = 1.0 / max(1, n - 1)
        self.fade = min(float(fade), gap * 0.9)

    @property
    def seconds(self):
        return self.song.seconds

    @property
    def beat_seconds(self):
        return 60.0 / self.song.tempo

    @property
    def bar_seconds(self):
        return self.beat_seconds * self.song.beats_per_bar

    def gain(self, stem, intensity):
        """How loud one stem plays at an intensity (0..1)."""
        start, end = self.ranges[stem]
        g = 1.0
        w = self.fade
        if start is not None:
            g *= _smooth((intensity - start) / w + 0.5)
        if end is not None:
            g *= 1.0 - _smooth((intensity - end) / w + 0.5)
        return g

    def gains(self, intensity):
        return {t: self.gain(t, intensity) for t in self.stems}

    def layer_at(self, intensity):
        """The name of the layer nearest an intensity."""
        n = len(self.layers)
        return self.layers[int(round(_clamp(intensity) * (n - 1)))] if n > 1 else self.layers[0]

    def level(self, layer):
        """The intensity where a layer plays exactly as composed."""
        return self.levels[layer]

    def to_dict(self):
        s = self.song
        return {"mood": s.mood, "seed": s.seed, "tempo": s.tempo, "key": music.NOTE_NAMES[s.key % 12],
                "scale": s.scale, "bars": s.bars, "beats_per_bar": s.beats_per_bar, "seconds": round(s.seconds, 3),
                "layers": {k: self.levels[k] for k in self.layers},
                "stems": {t: list(self.ranges[t]) for t in self.stems}, "fade": self.fade}


def _wrap_loop(x, length):
    out = x[:length].copy()
    tail = x[length:]
    out[:len(tail)] += tail[:length]
    return out


def render_stems(score, seed=0):
    """Every stem as a float32 stereo loop of the song's exact length (the reverb tail wraps round to the
    start). They share one level, so any layer's stems add up to about 0.85 at their peak."""
    from . import sfx
    song = score.song
    length = int(song.seconds * RATE)
    stems = {}
    for k, name in enumerate(score.stems):
        x = music.render_track(song, name, seed)
        gain, pan = music.TRACK_MIX.get(name, (0.5, 0.0))
        lr = np.stack([x * gain * math.cos((pan + 1) * math.pi / 4),
                       x * gain * math.sin((pan + 1) * math.pi / 4)], 1)
        rng = np.random.default_rng([seed, k])
        wet = np.stack([sfx.reverb(lr[:, c], rng, size=0.5 + 0.1 * c, mix=song.reverb, tail=0.0)
                        for c in (0, 1)], 1)[:len(lr)]
        stems[name] = _wrap_loop(wet, length)
    peak = 1e-9
    for name in score.layers:
        tracks = [t for t in song.layers[name] if t in stems]
        if tracks:
            peak = max(peak, float(np.abs(sum(stems[t] for t in tracks)).max()))
    every = float(np.abs(sum(stems.values())).max()) if stems else 0.0
    norm = 0.85 / max(peak, every * 0.75)
    return {t: (v * norm).astype(np.float32) for t, v in stems.items()}


def render_stingers(score, kinds=music.STINGERS, seed=0):
    """The stingers in the score's key and tempo, as stereo arrays (not loops)."""
    return {k: music.render_stinger(k, score.song, seed).astype(np.float32) * 0.8 for k in kinds}


def danger(near=0, attacking=0, spotted=False, health=1.0, boss=False):
    """An intensity from what a player faces: near (enemies close enough to worry about), attacking (ones
    fighting now), spotted (seen, or hunted), health (0..1: low health adds urgency), boss."""
    x = 0.4 * min(1.0, near / 3.0)
    if spotted:
        x = max(x, 0.5)
    if attacking:
        x = max(x, 0.75 + 0.25 * min(1.0, (attacking - 1) / 3.0))
    if boss:
        x = max(x, 0.9)
    if x > 0:
        x += 0.12 * (1.0 - _clamp(health))
    return _clamp(x)


class Conductor:
    """Keeps musical time and steers the intensity (see the module doc). rise and fall: how fast the
    intensity moves, per second; hold: seconds a threat() holds before it eases back down at decay per
    second; quantize: "beat", "bar" or None (when a new target takes effect); stingers: play a "hit"
    when the music climbs into the top layer."""

    def __init__(self, score, intensity=0.0, rise=0.9, fall=0.15, hold=4.0, decay=0.08, quantize="beat",
                 stingers=True):
        if quantize not in ("beat", "bar", None):
            raise ValueError("quantize is 'beat', 'bar' or None")
        self.score = score
        self.rest = self.target = self.intensity = _clamp(intensity)
        self.rise, self.fall, self.hold, self.decay = float(rise), float(fall), float(hold), float(decay)
        self.quantize, self.auto_stingers = quantize, stingers
        self.time = 0.0                 # seconds of music played, counting on through the loops
        self._clock = None
        self._threat, self._held = 0.0, 0.0
        self._queue = []                # (kind, when: "bar" or "beat")
        self.layer = score.layer_at(self.intensity)

    # ---- what the game says
    def set(self, intensity):
        """The resting intensity: where the music settles when nothing is happening."""
        self.rest = _clamp(intensity)

    def threat(self, intensity, hold=None):
        """Something dangerous: lift the music to at least this, hold it there (hold seconds, default the
        conductor's), then let it ease back down."""
        x = _clamp(intensity)
        if x >= self._threat:
            self._threat = x
        self._held = max(self._held, self.hold if hold is None else float(hold))

    def calm(self):
        """Drop any threat now (the fight is won): the music eases down to the resting level."""
        self._threat, self._held = 0.0, 0.0

    def stinger(self, kind, at="bar"):
        """Queue a stinger (music.STINGERS) for the next bar line (or beat)."""
        if kind not in music.STINGERS:
            raise ValueError(f"unknown stinger {kind!r}: use one of {music.STINGERS}")
        self._queue.append((kind, at))

    @property
    def wanted(self):
        return max(self.rest, self._threat)

    @property
    def beat(self):
        return int(self.time / self.score.beat_seconds)

    @property
    def bar(self):
        return int(self.time / self.score.bar_seconds)

    def gains(self):
        return self.score.gains(self.intensity)

    # ---- running
    def step(self, dt, clock=None):
        """Advance dt seconds (or to clock: the playing loop's position, in seconds, which keeps the
        conductor in step with the audio). Returns the events: beat, bar, loop, layer and stinger dicts,
        each with its time t."""
        sc = self.score
        if clock is not None:
            clock = float(clock) % sc.seconds
            if self._clock is None:                     # the first clock: take up its place in the loop
                if self.time == 0.0:
                    self.time = clock
                advance = 0.0
            else:
                advance = (clock - self._clock) % sc.seconds
                if advance > sc.seconds / 2:            # the clock stepped back a hair: hold still
                    advance = 0.0
            self._clock = clock
        else:
            advance = max(0.0, float(dt))
        events = []
        t0, t1 = self.time, self.time + advance
        beats = range(int(t0 / sc.beat_seconds) + 1, int(t1 / sc.beat_seconds) + 1) if advance > 0 else ()
        if self._held > 0:
            self._held = max(0.0, self._held - advance)
        elif self._threat > 0:
            self._threat = max(0.0, self._threat - self.decay * advance)
        if self.quantize is None:
            self._retarget(events, t1)
        for b in beats:
            t = b * sc.beat_seconds
            events.append({"type": "beat", "beat": b, "t": t})
            on_bar = b % sc.song.beats_per_bar == 0
            if on_bar:
                events.append({"type": "bar", "bar": b // sc.song.beats_per_bar, "t": t})
                loops = int(round(t / sc.seconds, 6))
                if abs(loops * sc.seconds - t) < 1e-6:
                    events.append({"type": "loop", "loop": loops, "t": t})
            if self.quantize == "beat" or (self.quantize == "bar" and on_bar):
                self._retarget(events, t)
            for item in list(self._queue):
                if item[1] == "beat" or on_bar:
                    events.append({"type": "stinger", "kind": item[0], "t": t})
                    self._queue = [q for q in self._queue if q is not item]
        rate = self.rise if self.target > self.intensity else self.fall
        step = rate * advance
        self.intensity += max(-step, min(step, self.target - self.intensity))
        layer = sc.layer_at(self.intensity)
        if layer != self.layer:
            events.append({"type": "layer", "layer": layer, "from": self.layer, "t": t1})
            self.layer = layer
        self.time = t1
        return events

    def _retarget(self, events, t):
        new = self.wanted
        if self.auto_stingers and len(self.score.layers) > 1:
            top = self.score.layers[-1]
            if self.score.layer_at(new) == top and self.score.layer_at(self.target) != top \
                    and not any(k == "hit" for k, _ in self._queue):
                self._queue.append(("hit", "beat"))
        self.target = new


def render_adaptive(score, curve, seconds=None, stems=None, stingers=None, seed=0, block=0.05, **conductor):
    """Plays a score offline along an intensity curve: a function t -> intensity, or [(t, intensity)]
    steps (each holding until the next), or [(t, "threat", x)] / [(t, "stinger", kind)] events among
    them. Returns {"audio": stereo float32, "history": [(t, wanted, intensity, gains)], "events": [...]}.
    stems/stingers: from render_stems/render_stingers (made here if not given)."""
    stems = stems if stems is not None else render_stems(score, seed)
    seconds = float(seconds if seconds is not None else score.seconds * 2)
    stings = stingers if stingers is not None else render_stingers(score, seed=seed)
    band = Conductor(score, **conductor)
    n = int(seconds * RATE)
    loop = int(score.seconds * RATE)
    out = np.zeros((n, 2), np.float32)
    history, events = [], []
    steps = None if callable(curve) else sorted(curve, key=lambda e: e[0])
    done = 0
    prev = band.gains()
    t = 0.0
    while t < seconds - 1e-9:
        if callable(curve):
            band.set(curve(t))
        else:
            while done < len(steps) and steps[done][0] <= t + 1e-9:
                e = steps[done]
                if e[1] == "calm":
                    band.calm()
                elif len(e) == 2:
                    band.set(e[1])
                elif e[1] == "threat":
                    band.threat(e[2])
                elif e[1] == "stinger":
                    band.stinger(e[2])
                done += 1
        dt = min(block, seconds - t)
        evs = band.step(dt)
        events.extend(evs)
        gains = band.gains()
        i0, i1 = int(t * RATE), min(n, int((t + dt) * RATE))
        if i1 > i0:
            ramp = np.linspace(0.0, 1.0, i1 - i0, endpoint=False, dtype=np.float32)[:, None]
            idx = np.arange(i0, i1) % loop
            for name, x in stems.items():
                g0, g1 = prev.get(name, 0.0), gains.get(name, 0.0)
                if g0 > 1e-4 or g1 > 1e-4:
                    out[i0:i1] += x[idx] * (g0 + (g1 - g0) * ramp)
        for e in evs:
            if e["type"] == "stinger" and e["kind"] in stings:
                s = stings[e["kind"]]
                j = int(e["t"] * RATE)
                k = min(n, j + len(s))
                if k > j:
                    out[j:k] += s[:k - j]
        history.append((t + dt, band.wanted, band.intensity, gains))
        prev = gains
        t += dt
    peak = float(np.abs(out).max()) if n else 0.0
    if peak > 0.98:
        out = np.tanh(out / peak * 1.2) * (0.95 / math.tanh(1.2))
    return {"audio": out, "history": history, "events": events}


def chart(score, result, width=640, height=None):
    """A picture of render_adaptive's run: the wanted (thin) and actual (thick) intensity with the layer
    levels, then a row per stem shaded by its gain, bar lines, and stinger marks."""
    from . import ui
    hist = result["history"]
    rows = score.stems
    top = 90
    row = 14
    height = height or top + 16 + row * len(rows) + 8
    img = np.zeros((height, width, 3), np.float32)
    img[:] = (20, 22, 28)
    total = hist[-1][0] if hist else 1.0
    label_w = 86
    plot_w = width - label_w - 8

    def x_of(t):
        return label_w + t / total * (plot_w - 1)

    def put_text(s, x, y, colour=(200, 200, 210)):
        g = ui.text(s, 1, colour, None)
        h, w = g.shape[:2]
        w = min(w, width - x)
        if w > 0:
            a = g[:h, :w, 3:4] / 255.0
            img[y:y + h, x:x + w] = img[y:y + h, x:x + w] * (1 - a) + g[:h, :w, :3] * a

    for name, lv in score.levels.items():
        y = int(top - 6 - lv * (top - 16))
        img[y, label_w:label_w + plot_w] = (52, 56, 66)
        put_text(name[:12], 4, max(0, y - 3))
    for e in result["events"]:
        if e["type"] == "bar":
            x = int(x_of(e["t"]))
            if x < width:
                img[top + 8:height - 4, x] = (34, 37, 45)
    for (t, want, inten, _), nxt in zip(hist, hist[1:]):
        for val, thick, col in ((want, 0, (120, 130, 150)), (inten, 1, (250, 200, 80))):
            x0, x1 = int(x_of(t)), int(x_of(nxt[0]))
            y = int(top - 6 - val * (top - 16))
            img[max(0, y - thick):y + thick + 1, x0:max(x0 + 1, x1)] = col
    cols = [(90, 190, 240), (130, 220, 120), (240, 140, 60), (200, 140, 240), (230, 100, 120), (80, 220, 200),
            (240, 190, 70), (180, 180, 190), (150, 120, 230), (240, 110, 180)]
    for k, name in enumerate(rows):
        y0 = top + 12 + k * row
        put_text(name[:13], 4, y0 + 3)
        c = np.array(cols[k % len(cols)], np.float32)
        for (t, _, _, gains), nxt in zip(hist, hist[1:]):
            g = gains.get(name, 0.0)
            if g > 0.01:
                x0, x1 = int(x_of(t)), int(x_of(nxt[0]))
                img[y0:y0 + row - 3, x0:max(x0 + 1, x1)] = img[y0:y0 + row - 3, x0:max(x0 + 1, x1)] * (1 - g) + c * g
    for e in result["events"]:
        if e["type"] == "stinger":
            x = int(x_of(e["t"]))
            img[4:height - 4, max(0, x - 1):x + 1] = (250, 250, 250)
            put_text(e["kind"].upper(), min(width - 40, x + 3), 4, (250, 250, 250))
    return np.clip(img, 0, 255).astype(np.uint8)
