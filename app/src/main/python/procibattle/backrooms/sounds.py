"""What the backrooms sound like: steps on carpet and wet concrete, lamps and pipes that hum, and who lives there,
always heard before they're seen. They're part of sfx.SOUNDS like all the others: sfx.make("hum_lamps") loops without
a seam.
"""
import numpy as np

from .. import sfx as _sfx
from ..foley import _drip, _events, _step, _vary, band, high, low, ring, swell, voice, whoosh
from ..sfx import RATE, drive, env, exp_decay, make_loop, noise, normalize, osc, reverb

LONG = 9.0                                      # seconds a hum goes on before it starts again


def _n(seconds):
    return int(round(seconds * RATE))


def _t(seconds):
    return np.arange(_n(seconds)) / RATE


def _wrap(x):
    return normalize(make_loop(x, 0.5), 0.75)


def _knocks(seconds, times, make):
    """Sounds made one after another: make(k) gives each."""
    out = np.zeros(_n(seconds))
    for k, t in enumerate(times):
        s = make(k)
        at = _n(t)
        s = s[:max(0, len(out) - at)]
        out[at:at + len(s)] += s
    return out


# -- steps ------------------------------------------------------------------------------------------------------------
def footstep_carpet(rng, pitch=1.0):
    d = 0.28
    thud = _step(rng, d, 230, 900, 0.15, 0.035, _vary(rng, pitch))
    brush = band(noise(d, rng), 2600 * pitch, 1500) * env(d, 0.02, 0.10, 0.0) * 0.12
    return normalize(low(thud, 900) + brush, 0.7)


def footstep_wet(rng, pitch=1.0):
    d = 0.42
    slap = _step(rng, d, 700, 2600, 0.5, 0.022, _vary(rng, pitch))
    splash = band(noise(d, rng), 3400 * pitch, 1700) * env(d, 0.008, 0.10, 0.0) * (0.5 + 0.5 * rng.random())
    return normalize(reverb(slap + splash * 0.7, rng, 0.8, 0.25, 0.4), 0.75)


def footstep_grit(rng, pitch=1.0):
    d = 0.30
    grit = band(noise(d, rng), 5000 * pitch, 2200) * (rng.random(_n(d)) < 0.05) * env(d, 0.004, 0.12, 0.0) * 2.0
    return normalize(reverb(_step(rng, d, 600, 2200, 0.4, 0.02, _vary(rng, pitch)) + grit, rng, 0.5, 0.2, 0.3), 0.72)


def footstep_tile(rng, pitch=1.0):
    d = 0.35
    p = _vary(rng, pitch)
    click = ring([1650 * p, 2900 * p], d, [0.010, 0.006], [0.4, 0.25], rng)
    return normalize(reverb(_step(rng, d, 1100, 4200, 0.35, 0.014, p) + click, rng, 0.9, 0.3, 0.4), 0.74)


# -- hums -------------------------------------------------------------------------------------------------------------
def _mains(rng, seconds, amps, base=50.0, drift=0.0):
    """The hum of what's plugged in: even harmonics of the mains, none of them quite steady."""
    t = _t(seconds)
    out = np.zeros(len(t))
    for k, a in amps:
        out += a * np.sin(2 * np.pi * (base * k * t + rng.random()) + drift * np.sin(2 * np.pi * 0.11 * t + k)) * \
            swell(rng, seconds, 0.7, 0.35)
    return out


def hum_lamps(rng, pitch=1.0):
    s = LONG + 0.5
    hum = _mains(rng, s, ((2, 1.0), (4, 0.65), (6, 0.35), (8, 0.18), (12, 0.12), (24, 0.05)), 60 * pitch)
    fizz = band(noise(s, rng), 5200, 900) * (0.6 + 0.4 * np.sin(2 * np.pi * 120 * _t(s))) * swell(rng, s, 2.0,
                                                                                                  0.5) * 0.25
    return _wrap(hum + fizz)


def hum_tubes(rng, pitch=1.0):
    s = LONG + 0.5
    hum = _mains(rng, s, ((2, 0.7), (4, 0.35), (10, 0.12)), 50 * pitch)
    air = low(noise(s, rng, "brown"), 140) * 0.9
    drips = reverb(_events(s, rng, 5, _drip), rng, 1.4, 0.7, 0.0)[:_n(s)]
    return _wrap(hum * 0.5 + air + drips * 0.7)


def hum_pipes(rng, pitch=1.0):
    s = LONG + 0.5
    rush = band(noise(s, rng), 420 * pitch, 180) * swell(rng, s, 0.4, 0.5)
    hiss = high(noise(s, rng), 3500) * swell(rng, s, 0.6, 0.9) * 0.12
    throb = _mains(rng, s, ((1, 0.6), (2, 0.4)), 41 * pitch) * (0.7 + 0.3 * np.sin(2 * np.pi * 1.0 * _t(s)))
    ticks = _knocks(s, np.sort(rng.uniform(0, s - 0.5, 5)),
                    lambda k: ring([1900 + 350 * k, 3300], 0.12, [0.02, 0.01], [0.3, 0.2], rng))
    return _wrap(rush * 1.2 + hiss + throb * 0.5 + ticks * 0.4)


def hum_machines(rng, pitch=1.0):
    s = LONG + 0.5
    t = _t(s)
    motor = _mains(rng, s, ((1, 0.9), (2, 0.8), (3, 0.4), (5, 0.2)), 33 * pitch, 0.6)
    beat = 0.72 + 0.28 * np.sin(2 * np.pi * 2.0 * t)
    far = band(noise(s, rng), 260, 110) * swell(rng, s, 0.3, 0.7)
    return _wrap(low(motor * beat, 420) + far * 0.8)


def hum_office(rng, pitch=1.0):
    s = LONG + 0.5
    air = band(noise(s, rng), 300 * pitch, 200) * swell(rng, s, 0.25, 0.3) + high(noise(s, rng), 5000) * 0.03
    return _wrap(air + _mains(rng, s, ((2, 0.10), (4, 0.06)), 50) * 0.8)


def hum_hotel(rng, pitch=1.0):
    """The quiet of thick carpet, and a dance band two floors down that's been playing the same four notes."""
    s = LONG + 0.5
    hush = low(noise(s, rng, "brown"), 200) * 0.6
    notes = [220.0, 261.6, 246.9, 196.0]
    tune = _knocks(s, np.arange(8) * s / 8, lambda k: osc(notes[k % 4] * pitch, 1.1, "triangle")
                   * env(1.1, 0.12, 0.8, 0.0))
    warble = 1 + 0.25 * np.sin(2 * np.pi * 0.9 * _t(s))
    return _wrap(hush + low(reverb(tune, rng, 1.2, 0.6, 0.0)[:_n(s)] * warble, 380) * 0.5)


# -- who lives there --------------------------------------------------------------------------------------------------
def chair_leg(rng, pitch=1.0):
    d = 0.30
    p = _vary(rng, pitch, 0.12)
    return normalize(ring([310 * p, 690 * p, 1240 * p], d, [0.05, 0.03, 0.015], [1, 0.6, 0.3], rng) +
                     _step(rng, d, 300, 1100, 0.2, 0.02, p), 0.75)


def hum_wrong(rng, pitch=1.0):
    """The lamps' hum, a little flat, from where there isn't a lamp."""
    d = 3.2
    f = 120 * pitch * 0.93 * 2 ** (0.035 * np.sin(2 * np.pi * 0.6 * _t(d) + rng.random() * 6))
    x = osc(f) + 0.6 * osc(f * 2.01) + 0.4 * osc(f * 3.03) + 0.2 * osc(f * 4.98)
    return normalize(drive(x, 1.6) * env(d, 0.9, 1.0, 1.0, 1.1), 0.7)


def paper_tear(rng, pitch=1.0):
    d = 0.95
    rip = band(noise(d, rng), 3200 * pitch, 1900) * (0.3 + 0.7 * (np.sin(2 * np.pi * np.cumsum(
        np.linspace(35, 120, _n(d))) / RATE) > 0))
    moan = voice(d, rng, 92 * pitch, "uh", 0.8, 0.7, 0.3)
    return normalize(rip * env(d, 0.05, 0.8, 0.1) + normalize(moan) * 0.6 * env(d, 0.15, 0.8, 0.2, 0.2))


def castor_squeak(rng, pitch=1.0):
    d = 0.55
    f = 1450 * _vary(rng, pitch, 0.14) * 2 ** (0.18 * np.sin(np.pi * _t(d) / d) + 0.02 * np.sin(2 * np.pi * 31 * _t(d)))
    x = osc(f, shape="triangle") + 0.4 * osc(f * 2.02)
    rumble = low(noise(d, rng, "brown"), 160) * 0.8
    return normalize(reverb(x * env(d, 0.10, 0.4, 0.0) * 0.6 + rumble * env(d, 0.05, 0.4, 0.2, 0.1), rng, 1.0, 0.4,
                            0.4), 0.7)


def wet_breath(rng, pitch=1.0):
    d = 2.2
    into = whoosh(1.0, rng, 350 * pitch, 1100 * pitch, 0.6)
    out = whoosh(1.2, rng, 180 * pitch, 700 * pitch, 0.35)
    x = np.concatenate([into, out])[:_n(d)]
    gurgle = x * (0.55 + 0.45 * np.sin(2 * np.pi * np.cumsum(18 + 9 * swell(rng, d, 3))[:len(x)] / RATE))
    return normalize(reverb(gurgle, rng, 0.9, 0.35, 0.3), 0.7)


def castor_rush(rng, pitch=1.0):
    d = 1.6
    roll = low(noise(d, rng, "brown"), 420) * env(d, 0.25, 1.2, 0.5, 0.4) * (1 + 0.4 * np.sin(2 * np.pi * 27 * _t(d)))
    howl = voice(d, rng, 120 * pitch, "o", 1.0, 0.6, 0.6) * env(d, 0.35, 1.2, 0.4, 0.5)
    shriek = osc(2100 * pitch * 2 ** (0.4 * _t(d) / d), shape="triangle") * env(d, 0.4, 0.9, 0.0) * 0.15
    return normalize(roll * 1.2 + normalize(howl) * 0.8 + shriek)


def _pipe(rng, p, d=0.9):
    return ring([410 * p, 880 * p, 1530 * p, 2410 * p], d, [0.28, 0.18, 0.10, 0.05], [1, 0.7, 0.5, 0.3], rng) + \
        _step(rng, d, 900, 3000, 0.3, 0.01, p) * 0.5


def pipe_tap(rng, pitch=1.0):
    return normalize(_pipe(rng, _vary(rng, pitch * 1.35, 0.10), 0.35), 0.62)


def pipe_knock(rng, pitch=1.0):
    """Three, and one more: as if somebody waited for an answer."""
    p = _vary(rng, pitch * 0.8)
    x = _knocks(2.3, (0.0, 0.26, 0.52, 1.25), lambda k: _pipe(rng, p * (0.94 if k == 3 else 1.0)))
    return normalize(reverb(x, rng, 1.4, 0.5, 0.5), 0.8)


def steam_shriek(rng, pitch=1.0):
    d = 1.5
    jet = high(noise(d, rng), 2200) * env(d, 0.05, 1.0, 0.3, 0.4)
    f = 1700 * pitch * 2 ** (0.5 * np.minimum(1, _t(d) * 3) + 0.02 * np.sin(2 * np.pi * 38 * _t(d)))
    return normalize(jet * 0.7 + (osc(f) + 0.5 * osc(f * 1.505)) * env(d, 0.12, 1.1, 0.2, 0.3) * 0.5)


def iron_step(rng, pitch=1.0):
    d = 0.72
    p = _vary(rng, pitch * 0.7)
    x = _step(rng, d, 380, 1500, 0.3, 0.03, p) + ring([170 * p, 393 * p, 811 * p], d, [0.14, 0.09, 0.04],
                                                      [0.8, 0.5, 0.3], rng)
    return normalize(reverb(x, rng, 1.1, 0.35, 0.4), 0.85)


def keys_jangle(rng, pitch=1.0):
    d = 1.2
    x = _knocks(d, np.sort(rng.uniform(0, 0.8, 14)), lambda k: ring(
        [rng.uniform(2600, 5200) * pitch, rng.uniform(5200, 8200) * pitch], 0.3, [0.06, 0.03], [0.7, 0.5], rng))
    return normalize(reverb(x, rng, 0.8, 0.3, 0.2), 0.65)


def gate_slam(rng, pitch=1.0):
    d = 1.8
    p = _vary(rng, pitch)
    x = ring([96 * p, 231 * p, 377 * p, 640 * p, 1130 * p], d, [0.6, 0.4, 0.3, 0.2, 0.1], [1, 0.9, 0.7, 0.5, 0.4], rng)
    clang = low(noise(d, rng), 2600) * exp_decay(d, 0.03)
    return normalize(reverb(drive(x + clang * 1.5, 1.7), rng, 1.6, 0.45, 0.6))


def chair_roll(rng, pitch=1.0):
    d = 1.0
    roll = low(noise(d, rng, "brown"), 300) * env(d, 0.12, 0.8, 0.0)
    tick = _knocks(d, np.cumsum(rng.uniform(0.06, 0.13, 8)),
                   lambda k: _step(rng, 0.08, 700, 2500, 0.3, 0.008, pitch)) * 0.25
    return normalize(roll + tick, 0.7)


def typing(rng, pitch=1.0):
    """Quick, and then not, and then the end of a line."""
    d = 2.6
    times = np.cumsum(rng.uniform(0.07, 0.17, 15))
    x = _knocks(d, times[times < 2.0], lambda k: _step(rng, 0.09, 1500, 4200, 0.4, 0.007, _vary(rng, pitch))
                * rng.uniform(0.6, 1))
    x += _knocks(d, (2.05, ), lambda k: ring([2350 * pitch, 4710 * pitch], 0.5, [0.2, 0.1], [0.5, 0.25], rng))
    return normalize(x, 0.6)


def drawer_slam(rng, pitch=1.0):
    d = 1.1
    slide = band(noise(0.35, rng), 900 * pitch, 500) * np.linspace(0.1, 0.6, _n(0.35))
    bang = low(noise(0.7, rng), 1900) * exp_decay(0.7, 0.03) + ring([143 * pitch, 322 * pitch, 701 * pitch], 0.7,
                                                                   [0.16, 0.10, 0.05], [1, 0.7, 0.4], rng)
    out = np.zeros(_n(d))
    out[:len(slide)] += slide
    out[len(slide):len(slide) + len(bang)] += drive(bang, 1.8)[:len(out) - len(slide)]
    return normalize(reverb(out, rng, 0.6, 0.25, 0.4))


def trolley_squeak(rng, pitch=1.0):
    d = 0.75
    f = 880 * _vary(rng, pitch, 0.05) * 2 ** (0.10 * np.sin(2 * np.pi * 1.4 * _t(d)))
    x = (osc(f, shape="triangle") + 0.5 * osc(f * 2.7)) * env(d, 0.18, 0.5, 0.0) * 0.5
    shake = _knocks(d, rng.uniform(0, 0.5, 5), lambda k: ring([3100, 4700], 0.12, [0.03, 0.02], [0.25, 0.2], rng))
    return normalize(x + shake * 0.5 + low(noise(d, rng, "brown"), 130) * 0.5, 0.65)


def desk_bell(rng, pitch=1.0):
    f = 2090 * pitch
    x = ring([f, f * 2.01, f * 2.99, f * 4.2], 2.4, [0.9, 0.5, 0.25, 0.1], [1, 0.5, 0.3, 0.2], rng)
    return normalize(reverb(x, rng, 1.0, 0.25, 0.4), 0.75)


def far_bell(rng, pitch=1.0):
    """Somebody rings for somebody, a long way down the corridor."""
    return normalize(low(reverb(desk_bell(rng, pitch * 0.94), rng, 2.2, 0.8, 0.8), 2600), 0.6)


def brass_cough(rng, pitch=1.0):
    d = 1.1
    p = 150 * pitch
    x = _knocks(d, (0.0, 0.34), lambda k: voice(0.45, rng, p * (1 - 0.12 * k), "uh", 0.9, -0.5, 0.9)
                * env(0.45, 0.02, 0.35, 0.0))
    horn = osc(np.linspace(311, 220, _n(d)) * pitch, shape="saw") * env(d, 0.1, 0.8, 0.0)
    return normalize(reverb(normalize(x) + low(horn, 1200) * 0.45, rng, 1.0, 0.35, 0.4))


# -- things -----------------------------------------------------------------------------------------------------------
def valve_turn(rng, pitch=1.0):
    d = 0.72
    f = 520 * _vary(rng, pitch) * 2 ** (0.5 * _t(d) / d + 0.03 * np.sin(2 * np.pi * 45 * _t(d)))
    grind = band(noise(d, rng), 1300 * pitch, 500) * (0.5 + 0.5 * np.sin(2 * np.pi * 33 * _t(d)))
    return normalize((osc(f, shape="saw") * 0.3 + grind) * env(d, 0.05, 0.6, 0.3, 0.15), 0.7)


def torch_click(rng, pitch=1.0):
    return normalize(_knocks(0.12, (0.0, 0.035), lambda k: ring([2700 * pitch, 5100 * pitch], 0.05, [0.006, 0.003],
                                                                None, rng)), 0.5)


def lamps_out(rng, pitch=1.0):
    """A whole hall of lamps, one row after another."""
    d = 2.6
    x = _knocks(d, 0.04 + 0.30 * np.arange(5), lambda k: (low(noise(0.9, rng), 900) * exp_decay(0.9, 0.06) + osc(
        np.geomspace(90, 38, _n(0.9)) * pitch) * exp_decay(0.9, 0.12)) * (1 - 0.14 * k))
    down = osc(np.geomspace(200, 30, _n(d)) * pitch) * exp_decay(d, 0.5) * 0.3
    return normalize(reverb(drive(x + down, 1.5), rng, 1.8, 0.4, 0.6))


def heartbeat(rng, pitch=1.0):
    d = 0.72
    return normalize(_knocks(d, (0.0, 0.21), lambda k: osc(np.geomspace(75, 38, _n(0.3)) * pitch)
                             * exp_decay(0.3, 0.07) *
                             (1 - 0.3 * k)), 0.85)


def anchor_hum(rng, pitch=1.0):
    """One note that doesn't move, in a place where everything does."""
    s = LONG + 0.5
    t = _t(s)
    x = sum(a * np.sin(2 * np.pi * round(f * LONG) / LONG * t) for f, a in
            ((196.0 * pitch, 1.0), (294.0 * pitch, 0.6), (392.0 * pitch, 0.35), (589.0 * pitch, 0.16)))
    return _wrap(x * (0.82 + 0.18 * np.sin(2 * np.pi * 4 / LONG * t)))


def anchor_set(rng, pitch=1.0):
    d = 2.2
    x = ring([196 * pitch, 294 * pitch, 392 * pitch, 784 * pitch], d, [1.1, 0.9, 0.7, 0.3], [1, 0.8, 0.6, 0.3], rng)
    return normalize(x * env(d, 0.12, 2.0, 0.2) + _step(rng, d, 200, 900, 0.2, 0.05, 1.0) * 0.6, 0.8)


def steam_jet(rng, pitch=1.0):
    s = LONG / 2 + 0.5
    return _wrap(high(noise(s, rng), 1800 * pitch) * swell(rng, s, 5, 0.25) + band(noise(s, rng), 700, 300) * 0.5)


def place_shift(rng, pitch=1.0):
    """Walls that aren't where they were, far off."""
    d = 3.4
    groan = voice(d, rng, 41 * pitch, "o", 0.5, -0.4, 0.4) * env(d, 0.9, 2.0, 0.4, 1.2)
    rumble = low(noise(d, rng, "brown"), 95) * env(d, 0.8, 2.0, 0.5, 1.2)
    return normalize(reverb(normalize(groan) * 0.5 + rumble, rng, 2.0, 0.6, 0.6), 0.75)


# -- the poolrooms, and the hall of balls -----------------------------------------------------------------------------
def hum_pools(rng, pitch=1.0):
    s = LONG + 0.5
    laps = _knocks(s, np.sort(rng.uniform(0, s - 1.2, 9)),
                   lambda k: whoosh(1.0, rng, 380, 950, 0.35) * rng.uniform(0.3, 0.8))
    drips = _events(s, rng, 5, _drip)
    air = band(noise(s, rng), 240 * pitch, 110) * swell(rng, s, 0.2, 0.4) * 0.5
    return _wrap(reverb(laps * 0.8 + drips * 0.6, rng, 2.4, 0.75, 0.0)[:_n(s)] + air)


def swim_stroke(rng, pitch=1.0):
    d = 1.1
    pull = whoosh(d, rng, 260 * pitch, 1300 * pitch, 0.4)
    bubbles = _knocks(d, rng.uniform(0.15, 0.8, 7),
                      lambda k: osc(np.geomspace(330, 760, _n(0.06)) * rng.uniform(0.7, 1.5)) *
                      env(0.06, 0.01, 0.04, 0.0)) * 0.25
    return normalize(reverb(normalize(pull) + bubbles, rng, 1.6, 0.45, 0.4), 0.7)


def pool_splash(rng, pitch=1.0):
    d = 1.5
    x = band(noise(d, rng), 1500 * pitch, 1100) * env(d, 0.01, 0.5, 0.0) + low(noise(d, rng), 380) * env(d, 0.01, 0.2,
                                                                                                         0.0)
    drops = _events(d, rng, 7, _drip)
    return normalize(reverb(x + drops * 0.3, rng, 2.2, 0.5, 0.5), 0.85)


def balls_wade(rng, pitch=1.0):
    """Hollow plastic, a great deal of it, getting out of the way."""
    d = 0.8
    x = _knocks(d, np.sort(rng.beta(1.6, 3.0, 22)) * 0.7, lambda k: ring(
        [rng.uniform(420, 900) * pitch, rng.uniform(1100, 2100) * pitch], 0.10, [0.016, 0.008], [1, 0.4], rng)
                * rng.uniform(0.3, 1))
    return normalize(x, 0.7)


def reed_sigh(rng, pitch=1.0):
    """Something long under the water breathes out."""
    d = 2.8
    x = voice(d, rng, 62 * pitch, "o", 0.25, 0.35, 0.8) * env(d, 0.9, 1.6, 0.3, 1.0)
    bubbles = _knocks(d, rng.uniform(0.4, 2.3, 16),
                      lambda k: osc(np.geomspace(170, 420, _n(0.09)) * rng.uniform(0.7, 1.4)) *
                      env(0.09, 0.02, 0.06, 0.0)) * 0.3
    return normalize(reverb(low(normalize(x), 700) + bubbles, rng, 2.4, 0.6, 0.6), 0.75)


SOUNDS = {f.__name__: f for f in (
    footstep_carpet, footstep_wet, footstep_grit, footstep_tile, hum_lamps, hum_tubes, hum_pipes, hum_machines,
                                  hum_office,
    hum_hotel, chair_leg, hum_wrong, paper_tear, castor_squeak, wet_breath, castor_rush, pipe_tap, pipe_knock,
                                  steam_shriek,
    iron_step, keys_jangle, gate_slam, chair_roll, typing, drawer_slam, trolley_squeak, desk_bell, far_bell,
                                  brass_cough,
    valve_turn, torch_click, lamps_out, heartbeat, anchor_hum, anchor_set, steam_jet, place_shift, hum_pools,
                                  swim_stroke,
    pool_splash, balls_wade, reed_sigh)}
LOOPING = {n for n in SOUNDS if n.startswith("hum_") and n != "hum_wrong"} | {"anchor_hum", "steam_jet"}

_sfx.SOUNDS.update(SOUNDS)
_sfx.LOOPING |= LOOPING
