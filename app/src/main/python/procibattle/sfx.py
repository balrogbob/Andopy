"""Synthesized sound effects: weapons, explosions, engines, UI and unit chirps, plus (from
foley.py) fantasy effects, footsteps, creature voices and ambient loops.

Needs numpy. Every sound is built from oscillators, filtered noise and
envelopes, so there are no sample files. Each takes a seed (small random
variations, so repeated shots do not sound identical) and a `pitch`
multiplier (a faction's "voice"); engine sounds loop seamlessly.

    from procibattle import sfx, wavio
    wavio.write_wav("boom.wav", sfx.make("explosion", seed=2))
"""


import importlib

import numpy as np

from .noise import rng_for

RATE = 22050


# --------------------------------------------------------------------------- building blocks

def _t(seconds):
    return np.arange(int(round(seconds * RATE))) / RATE


def osc(freq, seconds=None, shape="sine", phase=0.0):
    """Oscillator; `freq` may be a number or an array (a sweep) of per-sample Hz."""
    if np.isscalar(freq):
        freq = np.full(int(round(seconds * RATE)), float(freq))
    ph = phase + np.cumsum(freq) / RATE
    frac = ph % 1.0
    if shape == "sine":
        return np.sin(2 * np.pi * ph)
    if shape == "square":
        return np.where(frac < 0.5, 1.0, -1.0)
    if shape == "saw":
        return 2.0 * frac - 1.0
    if shape == "triangle":
        return 4.0 * np.abs(frac - 0.5) - 1.0
    raise ValueError(shape)


def noise(seconds, rng, colour="white"):
    n = int(round(seconds * RATE))
    w = rng.standard_normal(n)
    if colour == "white":
        return w / 3.0
    if colour == "brown":
        b = np.cumsum(w)
        b -= np.convolve(b, np.ones(256) / 256, mode="same")  # remove drift
        return b / (np.abs(b).max() + 1e-9)
    if colour == "pink":  # cheap approximation: sum of octave-lowpassed noise
        out = np.zeros(n)
        for k in range(6):
            out += lowpass(w, 8000 / (2 ** k))
        return out / (np.abs(out).max() + 1e-9)
    raise ValueError(colour)


def lowpass(x, cutoff):
    """One-pole low-pass; `cutoff` (Hz) may be an array for a sweep."""
    cutoff = np.broadcast_to(np.asarray(cutoff, dtype=float), x.shape)
    a = 1.0 - np.exp(-2 * np.pi * cutoff / RATE)
    out = np.empty_like(x)
    y = 0.0
    for i in range(len(x)):
        y += a[i] * (x[i] - y)
        out[i] = y
    return out


def lowpass2(x, cutoff):
    """Two cascaded one-pole low-passes (12 dB/octave): darker tails."""
    return lowpass(lowpass(x, cutoff), cutoff)


def darken(x, start_hz, end_hz):
    """Low-pass whose cutoff glides from start_hz to end_hz: the highs die first."""
    return lowpass2(x, np.geomspace(start_hz, end_hz, len(x)))


def highpass(x, cutoff):
    return x - lowpass(x, cutoff)


def bandpass(x, low, high):
    return lowpass(highpass(x, low), high)


def env(n_or_seconds, attack=0.005, decay=None, sustain=1.0, release=0.0, curve=4.0):
    """Envelope: linear attack, then exponential decay towards `sustain`, then a release."""
    n = int(round(n_or_seconds * RATE)) if isinstance(n_or_seconds, float) else int(n_or_seconds)
    t = np.arange(n) / RATE
    total = n / RATE
    decay = decay if decay is not None else total
    e = np.where(t < attack, t / max(attack, 1e-6), sustain + (1 - sustain) * np.exp(-(t - attack) * curve / decay))
    if release > 0:
        e *= np.clip((total - t) / release, 0, 1)
    return e


def exp_decay(seconds, tau):
    return np.exp(-_t(seconds) / tau)


def drive(x, amount=2.0):
    return np.tanh(x * amount) / np.tanh(amount)


def reverb(x, rng, size=0.3, mix=0.25, tail=1.0):
    """Small comb-filter reverb; extends the sound by `tail` seconds."""
    pad = np.concatenate([x, np.zeros(int(tail * RATE))])
    wet = np.zeros_like(pad)
    for d, g in ((0.0297, 0.78), (0.0371, 0.74), (0.0411, 0.72), (0.0437, 0.70)):
        delay = int(d * RATE * (0.5 + size))
        buf = pad.copy()
        for k in range(1, 12):  # unrolled feedback: k echoes at gain g^k
            shift = delay * k
            if shift >= len(pad):
                break
            buf[shift:] += pad[:-shift] * (g ** k)
        wet += buf
    wet /= 4
    return pad * (1 - mix) + wet * mix


def normalize(x, peak=0.9):
    m = np.abs(x).max()
    return x * (peak / m) if m > 0 else x


def place(total_seconds, *events):
    """Mix (start_seconds, samples) events into one buffer."""
    out = np.zeros(int(total_seconds * RATE))
    for start, s in events:
        i = int(start * RATE)
        j = min(len(out), i + len(s))
        if i < len(out):
            out[i:j] += s[:j - i]
    return out


def make_loop(x, fade=0.1):
    """Crossfade the end into the start so the sound loops without a click."""
    n = int(fade * RATE)
    head, body, tail = x[:n], x[n:-n], x[-n:]
    ramp = np.linspace(0, 1, n)
    return np.concatenate([tail * (1 - ramp) + head * ramp, body])


# --------------------------------------------------------------------------- sounds

def gunshot(rng, pitch=1.0):
    d = 0.35
    crack = noise(d, rng) * exp_decay(d, 0.012)
    body = lowpass(noise(d, rng), 2500 * pitch) * exp_decay(d, 0.05)
    thump = osc(np.linspace(180, 60, int(round(d * RATE))) * pitch, shape="sine") * exp_decay(d, 0.04)
    shot = darken(drive(crack * 0.8 + body * 1.4 + thump, 2.5), 9000, 1200)
    return normalize(reverb(shot, rng, 0.2, 0.2, 0.4))


def mg_burst(rng, pitch=1.0):
    shots = rng.integers(4, 7)
    gap = rng.uniform(0.07, 0.1)
    events = [(i * gap, gunshot(rng, pitch * rng.uniform(0.95, 1.05)) * rng.uniform(0.8, 1.0)) for i in range(shots)]
    return normalize(place(shots * gap + 0.8, *events))


def cannon(rng, pitch=1.0):
    d = 1.6
    n = int(round(d * RATE))
    boom = osc(np.geomspace(140, 35, n) * pitch, shape="sine") * exp_decay(d, 0.25)
    blast = lowpass(noise(d, rng, "white"), np.geomspace(6000, 300, n)) * exp_decay(d, 0.18)
    crack = noise(d, rng) * exp_decay(d, 0.008)
    shot = darken(drive(boom * 1.2 + blast * 1.6 + crack * 0.6, 3.0), 7000, 250)
    return normalize(reverb(shot, rng, 0.5, 0.3, 1.0))


def explosion(rng, pitch=1.0, size=1.0):
    d = 2.0 * size
    n = int(round(d * RATE))
    rumble = lowpass(noise(d, rng, "brown"), 400 * pitch) * env(n, 0.01, 0.8 * size, 0.0, curve=3)
    blast = lowpass(noise(d, rng), np.geomspace(5000, 200, n) * pitch) * exp_decay(d, 0.3 * size)
    sub = osc(np.geomspace(80, 25, n) * pitch, shape="sine") * exp_decay(d, 0.5 * size)
    crackle = np.zeros(n)
    for _ in range(int(25 * size)):
        i = rng.integers(int(0.05 * RATE), n - 400)
        crackle[i:i + 300] += noise(300 / RATE, rng) * exp_decay(300 / RATE, 0.003) * rng.uniform(0.2, 0.6)
    mix = drive(rumble * 1.5 + blast * 1.4 + sub, 2.0)
    mix = darken(mix, 5000 * pitch, 180) + crackle * exp_decay(d, 0.6 * size) * 0.5
    return normalize(reverb(mix, rng, 0.8, 0.3, 1.2 * size))


def blaster_muffled(rng, pitch=1.0):
    """Blasters answering one another, on the far side of a ship's hull."""
    d = 1.7
    n = int(round(d * RATE))
    x, t = np.zeros(n), 0.03
    while t < 1.15:
        k = 0.16
        m, i = int(round(k * RATE)), int(t * RATE)
        top = rng.uniform(420, 760) * pitch
        shot = osc(np.geomspace(top, top * 0.22, m), shape="square") * 0.5 + noise(k, rng) * 0.6
        x[i:i + m] += shot * exp_decay(k, 0.05) * rng.uniform(0.45, 1.0)
        t += rng.choice([0.09, 0.11, 0.13, 0.28])
    return normalize(reverb(lowpass2(x, 520 * pitch), rng, 0.6, 0.35, 0.5))


def blast_muffled(rng, pitch=1.0):
    """Something going off inside a hull: a thud, and the plates groaning after it."""
    d = 2.2
    n = int(round(d * RATE))
    thud = lowpass2(noise(d, rng), 380 * pitch) * exp_decay(d, 0.30) * 4.0
    sub = osc(np.geomspace(70, 28, n) * pitch, shape="sine") * exp_decay(d, 0.45) * 0.6
    wave = np.linspace(rng.uniform(95, 120), 70, n) * pitch
    groan = lowpass(osc(wave, shape="saw"), 300) * env(n, 0.25, 1.4, 0.0, curve=2) * 0.16
    return normalize(reverb(drive(thud + sub, 1.6) + groan, rng, 0.8, 0.3, 1.0))


def small_explosion(rng, pitch=1.0):
    return explosion(rng, pitch * 1.4, size=0.5)


def missile_launch(rng, pitch=1.0):
    d = 1.4
    n = int(round(d * RATE))
    whoosh = lowpass(noise(d, rng), np.geomspace(400, 5000, n) * pitch) * env(n, 0.05, 0.9, 0.2, release=0.4)
    hiss = highpass(noise(d, rng), 3000) * env(n, 0.02, 1.0, 0.4, release=0.5) * 0.5
    pop = lowpass(noise(d, rng), 800) * exp_decay(d, 0.05)
    return normalize(reverb(whoosh + hiss + pop * 1.5, rng, 0.4, 0.25, 0.6))


def ricochet(rng, pitch=1.0):
    d = 0.6
    n = int(round(d * RATE))
    whine = osc(np.geomspace(rng.uniform(2500, 3500), 900, n) * pitch, shape="sine") * exp_decay(d, 0.18)
    tick = noise(d, rng) * exp_decay(d, 0.006)
    return normalize(whine * 0.6 + tick)


def splash(rng, pitch=1.0):
    d = 1.0
    n = int(round(d * RATE))
    body = lowpass(noise(d, rng), np.geomspace(3000, 500, n) * pitch) * env(n, 0.01, 0.4, 0.0, curve=3)
    drops = np.zeros(n)
    for _ in range(30):
        i = rng.integers(int(0.1 * RATE), n - 600)
        f = rng.uniform(600, 1800) * pitch
        drops[i:i + 500] += osc(np.geomspace(f, f * 2, 500), shape="sine") * exp_decay(500 / RATE, 0.006) * 0.3
    return normalize(body + drops)


def _engine(rng, base, harmonics, rumble, seconds=2.0, wobble=0.03):
    n = int(round(seconds * RATE))
    t = np.arange(n) / RATE
    # whole cycles of the wobble so the loop point matches
    lfo = np.sin(2 * np.pi * t * (round(1.5 * seconds) / seconds))
    f = base * (1 + wobble * lfo)
    tone = sum(osc(f * h, shape="saw") * a for h, a in harmonics)
    rumble_noise = lowpass(noise(seconds, rng, "brown"), rumble)
    return f, tone, rumble_noise


def engine_tank(rng, pitch=1.0):
    f, tone, rum = _engine(rng, 32 * pitch, [(1, 1.0), (2, 0.5), (3, 0.25)], 180)
    clatter = (osc(f * 4, shape="square") > 0.9) * noise(len(f) / RATE, rng) * 0.4  # track clatter
    x = lowpass(drive(tone * 0.6 + rum * 1.2, 2.0), 900) + highpass(clatter, 1500) * 0.5
    return normalize(make_loop(x))


def engine_truck(rng, pitch=1.0):
    f, tone, rum = _engine(rng, 45 * pitch, [(1, 1.0), (2, 0.6), (4, 0.2)], 250, wobble=0.02)
    return normalize(make_loop(lowpass(drive(tone * 0.7 + rum, 1.8), 1200)))


def engine_prop(rng, pitch=1.0):
    f, tone, rum = _engine(rng, 70 * pitch, [(1, 1.0), (2, 0.7), (3, 0.4), (5, 0.2)], 400, wobble=0.015)
    blade = 0.6 + 0.4 * osc(f * 0.5, shape="sine")  # blade-pass throb
    return normalize(make_loop(lowpass(drive(tone * blade + rum * 0.5, 2.0), 2500)))


def engine_jet(rng, pitch=1.0):
    seconds = 2.0
    n = int(round(seconds * RATE))
    roar = lowpass(noise(seconds, rng), 1800 * pitch) * 1.2 + lowpass(noise(seconds, rng, "brown"), 300)
    whine = osc(np.full(n, 2400 * pitch), shape="sine") * 0.08 + osc(np.full(n, 3700 * pitch), shape="sine") * 0.04
    return normalize(make_loop(roar + whine))


def engine_boat(rng, pitch=1.0):
    f, tone, rum = _engine(rng, 28 * pitch, [(1, 1.0), (2, 0.4)], 150, wobble=0.04)
    water = bandpass(noise(len(f) / RATE, rng), 200, 1200) * (0.6 + 0.4 * np.sin(np.arange(len(f)) / RATE * 2 * np.pi * 1.5))
    return normalize(make_loop(lowpass(tone * 0.6 + rum, 600) + water * 0.4))


def engine_heli(rng, pitch=1.0):
    """A helicopter: the rotor's chop (blade slaps, about 5 a second each side) over a turbine whine."""
    seconds = 2.0
    n = int(round(seconds * RATE))
    t = np.arange(n) / RATE
    chop_rate = round(11 * pitch * seconds) / seconds  # whole slaps in the loop
    slap = np.maximum(0.0, np.sin(2 * np.pi * chop_rate * t)) ** 6
    thump = lowpass(noise(seconds, rng, "brown"), 220) * (0.25 + 1.6 * slap)
    whine = osc(np.full(n, 1900 * pitch), shape="sine") * 0.05 + lowpass(noise(seconds, rng), 2500) * 0.12
    return normalize(make_loop(drive(thump, 1.6) + whine))


def engine_outboard(rng, pitch=1.0):
    """An outboard motor: a high buzzy two-stroke with the water slapping the hull."""
    f, tone, rum = _engine(rng, 85 * pitch, [(1, 1.0), (2, 0.9), (3, 0.5), (5, 0.25)], 500, wobble=0.025)
    pops = 0.7 + 0.3 * osc(f * 0.5, shape="square")
    slap = 0.6 + 0.4 * np.sin(np.arange(len(f)) / RATE * 2 * np.pi * 2.0)
    water = bandpass(noise(len(f) / RATE, rng), 300, 1500) * slap
    return normalize(make_loop(lowpass(drive(tone * pops + rum * 0.3, 2.4), 3000) * 0.8 + water * 0.3))


def amb_sea(rng, pitch=1.0):
    """The open sea: long swells breaking and drawing back, with spray (a loop)."""
    seconds = 8.0
    n = int(round(seconds * RATE))
    t = np.arange(n) / RATE
    swell = (0.5 + 0.5 * np.sin(2 * np.pi * t / 4.0 - 1.2)) ** 3  # two breakers in the loop
    surf = lowpass(noise(seconds, rng), 900 * pitch) * swell + lowpass(noise(seconds, rng, "brown"), 160) * 0.8
    spray = highpass(noise(seconds, rng), 3000) * swell ** 2 * 0.2
    return normalize(make_loop(surf + spray, fade=0.5))


def _beep(freq, seconds, shape="square", attack=0.002, release=0.02):
    n = int(round(seconds * RATE))
    return osc(np.full(n, float(freq)), shape=shape) * env(n, attack, seconds, 1.0, release=release)


def engine_race(rng, pitch=1.0):
    """A racing engine at a steady high rev: a buzzy saw with strong even harmonics (play it at a pitch
    that follows the revs)."""
    f, tone, rum = _engine(rng, 110 * pitch, [(1, 1.0), (2, 0.8), (3, 0.35), (4, 0.3), (6, 0.12)], 600,
                           seconds=1.0, wobble=0.008)
    firing = 0.75 + 0.25 * osc(f * 0.5, shape="square")        # the cylinders' pulse
    return normalize(make_loop(lowpass(drive(tone * firing + rum * 0.4, 2.6), 3200), fade=0.05))


def tyre_squeal(rng, pitch=1.0):
    """Tyres sliding: a wavering squeal over a hiss (a loop; its volume follows the slide)."""
    seconds = 1.0
    n = int(round(seconds * RATE))
    t = np.arange(n) / RATE
    f = 1150 * pitch * (1 + 0.04 * np.sin(2 * np.pi * 7 * t) + 0.02 * np.sin(2 * np.pi * 13 * t))
    squeal = osc(f, shape="sine") * 0.5 + osc(f * 2.01, shape="sine") * 0.15
    hiss = bandpass(noise(seconds, rng), 1500, 5000) * 0.35
    return normalize(make_loop(squeal + hiss, fade=0.05))


def car_crash(rng, pitch=1.0):
    """A car hitting a barrier: a thump, crumpling metal and bits falling."""
    seconds = 1.1
    thump = lowpass(noise(seconds, rng, "brown"), 200 * pitch) * exp_decay(seconds, 0.12) * 1.6
    crunch = bandpass(noise(seconds, rng), 700 * pitch, 4000 * pitch) * exp_decay(seconds, 0.18)
    ring = sum(osc(np.full(len(crunch), rng.uniform(500, 1600) * pitch), shape="sine")
               for _ in range(3)) * exp_decay(seconds, 0.3) * 0.12
    bits = place(seconds, *[(rng.uniform(0.15, 0.9), _beep(rng.uniform(2000, 4500) * pitch, 0.02, "sine") * 0.2)
                            for _ in range(6)])
    x = drive(thump + crunch + ring + bits, 1.6)
    return normalize(x * env(len(x), 0.001, None, 1.0, release=0.25))


def start_beep(rng, pitch=1.0):
    """A start light coming on: a short low tone."""
    return normalize(_beep(440 * pitch, 0.28, "sine", release=0.08) * 0.8)


def start_go(rng, pitch=1.0):
    """The lights go out: a longer, higher tone."""
    return normalize(_beep(880 * pitch, 0.6, "sine", release=0.2) * 0.8)


def crowd_cheer(rng, pitch=1.0):
    """A grandstand cheering: a swell of voices and claps that dies away."""
    seconds = 2.5
    voices = bandpass(noise(seconds, rng), 300 * pitch, 2600 * pitch)
    swell = env(seconds, attack=0.25, decay=seconds - 0.25, sustain=0.0, release=0.0, curve=2.0)
    claps = place(seconds, *[(rng.uniform(0.0, 2.0), bandpass(noise(0.03, rng), 1000, 6000)
                              * exp_decay(0.03, 0.006) * 0.6) for _ in range(40)])
    return normalize(reverb(voices * swell + claps, rng, size=0.4, mix=0.3))


def amb_crowd(rng, pitch=1.0):
    """A crowd waiting in the stands: murmur, a loop."""
    seconds = 3.0
    t = np.arange(int(round(seconds * RATE))) / RATE
    murmur = bandpass(noise(seconds, rng), 250 * pitch, 1800 * pitch) * (0.7 + 0.3 * np.sin(2 * np.pi * t / seconds))
    return normalize(make_loop(murmur, fade=0.3)) * 0.8


def ui_click(rng, pitch=1.0):
    d = 0.05
    return normalize(bandpass(noise(d, rng), 1500, 6000) * exp_decay(d, 0.004) + _beep(1800 * pitch, d, "sine") * exp_decay(d, 0.008) * 0.5, 0.6)


def ui_hover(rng, pitch=1.0):
    return normalize(_beep(1200 * pitch, 0.04, "sine") * exp_decay(0.04, 0.01), 0.35)


def ui_confirm(rng, pitch=1.0):
    return normalize(place(0.25, (0, _beep(880 * pitch, 0.08, "triangle")), (0.09, _beep(1320 * pitch, 0.12, "triangle"))), 0.6)


def ui_error(rng, pitch=1.0):
    b = lowpass(_beep(180 * pitch, 0.12), 1500)
    return normalize(place(0.32, (0, b), (0.16, b)), 0.6)


def build_complete(rng, pitch=1.0):
    notes = [523.25, 659.25, 783.99, 1046.5]
    events = [(i * 0.09, _beep(f * pitch, 0.35, "triangle", release=0.25) * exp_decay(0.35, 0.15)) for i, f in enumerate(notes)]
    return normalize(reverb(place(0.75, *events), rng, 0.3, 0.3, 0.4), 0.7)


def alarm(rng, pitch=1.0):
    d = 2.0
    n = int(round(d * RATE))
    sweep = 600 + 300 * np.sin(2 * np.pi * np.arange(n) / RATE - np.pi / 2)
    return normalize(make_loop(lowpass(osc(sweep * pitch, shape="square"), 2500), 0.05), 0.7)


def _radio(x, rng):
    """Band-limit and add squelch so chirps sound like a field radio."""
    squelch = bandpass(noise(0.06, rng), 800, 4000) * exp_decay(0.06, 0.02) * 0.5
    body = drive(bandpass(x, 400, 3200), 2.5)
    return normalize(np.concatenate([squelch, body, squelch[::-1] * 0.6]), 0.7)


def _chirp(rng, pitch, pattern):
    events, t = [], 0.0
    for semis, dur in pattern:
        f = 660 * pitch * 2 ** ((semis + rng.uniform(-0.3, 0.3)) / 12)
        events.append((t, _beep(f, dur, "square")))
        t += dur + 0.02
    return _radio(place(t + 0.02, *events), rng)


def ack_select(rng, pitch=1.0):
    return _chirp(rng, pitch, [(0, 0.06), (7, 0.08)])


def ack_move(rng, pitch=1.0):
    return _chirp(rng, pitch, [(4, 0.05), (0, 0.05), (7, 0.09)])


def ack_attack(rng, pitch=1.0):
    return _chirp(rng, pitch, [(0, 0.04), (0, 0.04), (12, 0.12)])


def unit_lost(rng, pitch=1.0):
    return _chirp(rng, pitch, [(7, 0.1), (3, 0.1), (-2, 0.2)])


SOUNDS = {
    "gunshot": gunshot, "mg_burst": mg_burst, "cannon": cannon, "explosion": explosion,
    "blaster_muffled": blaster_muffled, "blast_muffled": blast_muffled,
    "small_explosion": small_explosion, "missile_launch": missile_launch, "ricochet": ricochet,
    "splash": splash, "engine_tank": engine_tank, "engine_truck": engine_truck, "engine_prop": engine_prop,
    "engine_jet": engine_jet, "engine_boat": engine_boat, "ui_click": ui_click, "ui_hover": ui_hover,
    "ui_confirm": ui_confirm, "ui_error": ui_error, "build_complete": build_complete, "alarm": alarm,
    "ack_select": ack_select, "ack_move": ack_move, "ack_attack": ack_attack, "unit_lost": unit_lost,
    "engine_race": engine_race, "tyre_squeal": tyre_squeal, "car_crash": car_crash, "start_beep": start_beep,
    "start_go": start_go, "crowd_cheer": crowd_cheer, "amb_crowd": amb_crowd, "engine_heli": engine_heli,
    "engine_outboard": engine_outboard, "amb_sea": amb_sea,
}
LOOPING = {"engine_tank", "engine_truck", "engine_prop", "engine_jet", "engine_boat", "alarm", "engine_race",
           "tyre_squeal", "amb_crowd", "engine_heli", "engine_outboard", "amb_sea"}

# fantasy and adventure sounds, creature voices and ambient loops: foley builds on
# the helpers above and adds its sounds to SOUNDS and LOOPING (whichever is imported first)
importlib.import_module(".foley", __package__)
importlib.import_module(".backrooms.sounds", __package__)


def make(name, seed=0, pitch=1.0):
    """Synthesize sound `name` -> float32 samples at sfx.RATE (22050 Hz)."""
    try:
        fn = SOUNDS[name]
    except KeyError:
        raise ValueError(f"unknown sound {name!r}: use one of {sorted(SOUNDS)}") from None
    return fn(rng_for("sfx", name, seed), pitch=pitch).astype(np.float32)
