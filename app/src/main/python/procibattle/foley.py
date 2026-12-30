"""Fantasy and adventure sound effects, creature voices and ambient loops.

Needs numpy. Like sfx (whose building blocks this uses), every sound is
synthesized from oscillators and filtered noise, takes a seed (small
variations, so ten footsteps do not sound alike) and a pitch multiplier.
They are part of sfx.SOUNDS, so sfx.make("sword_swing") works, and the
ambient loops (names starting "amb_") are in sfx.LOOPING:

    from procibattle import sfx, wavio
    wavio.write_wav("steps.wav", sfx.make("footstep_stone", seed=3))
    wavio.write_wav("dungeon.wav", sfx.make("amb_dungeon"))   # loops seamlessly

Groups: combat (swings, hits, bows, blocks), footsteps on five surfaces,
doors, chests and levers, pickups (coins, potions, items), magic (casts,
bolts, fireballs, heals), shields and wards (shield_up, shield_hit,
shield_down for ships; ward_cast, ward_hit, ward_break for spells),
creatures (growls, howls, hisses, rattles,
squeaks, roars, grunts, bellows, screeches, honks and death cries),
work (picks on rock, chopping, digging, the anvil, quenching, bellows,
sawing, bubbling, pouring, grinding, snipping, milking, harvesting, crafting chimes)
and farm animals (moo, baa, cluck, snort), pets (bark, whine, meow, purr,
chirp, squawk), sports (ball_bounce, ball_kick, bat_crack, racket_hit,
puck_hit, whistle, net_swish, weights_clank), far futures (laser,
plasma_bolt, ray, energy_blade, arc_weld, acid_spit, splatter, warp_in, burrow), trains (chuff,
steam_whistle, diesel_horn, rail_joint, coupling, rail_squeal,
steam_hiss, crossing_bell, shovel_coal), platformer sounds (jump, stomp,
bump, spring, gem), table sounds (card_flip, card_slide, shuffle,
piece_tap, dice_roll, chips, match_chime), jingles, thunder (a close crack
and roll, and a far rumble), and ambient loops (dungeon, cave, forest, night,
rain, rain on a roof, wind, river, tavern, fire, battle, farm, forge, mine, a crowd at a match).
"""

import importlib

import numpy as np

from . import sfx as _sfx
from .sfx import (RATE, cannon, drive, env, exp_decay, explosion, gunshot, make_loop, mg_burst, noise, normalize,
                  osc, place, reverb)

AMBIENT_SECONDS = 12.0  # length of the ambient loops


# --------------------------------------------------------------------------- building blocks

def _n(seconds):
    return int(round(seconds * RATE))


def _t(seconds):
    return np.arange(_n(seconds)) / RATE


def spectral(x, gain):
    """Filter x in the frequency domain: gain(freqs in Hz) -> multiplier. Fast for long sounds."""
    spec = np.fft.rfft(x)
    return np.fft.irfft(spec * gain(np.fft.rfftfreq(len(x), 1 / RATE)), len(x))


def band(x, centre, width):
    """A soft band-pass (a Gaussian bump in the spectrum)."""
    return spectral(x, lambda f: np.exp(-0.5 * ((f - centre) / width) ** 2))


def low(x, cutoff, order=2):
    return spectral(x, lambda f: 1 / np.sqrt(1 + (f / cutoff) ** (2 * order)))


def high(x, cutoff, order=2):
    return spectral(x, lambda f: 1 - 1 / np.sqrt(1 + (f / cutoff) ** (2 * order)))


def ring(freqs, seconds, decays, amps=None, rng=None):
    """Inharmonic struck partials (metal, glass, bells): sines decaying at their own rates."""
    t = _t(seconds)
    amps = amps or [1.0] * len(freqs)
    out = np.zeros(len(t))
    for f, d, a in zip(freqs, decays, amps):
        ph = rng.random() if rng is not None else 0.0
        out += a * np.sin(2 * np.pi * (f * t + ph)) * np.exp(-t / d)
    return out


def swell(rng, seconds, hz, depth=0.8):
    """A slow random level between 1 - depth and 1 (gusts, crowds, breathing), changing about hz times a second."""
    x = low(rng.standard_normal(_n(seconds)), hz)
    x = x / (np.abs(x).max() + 1e-9)
    return 1 - depth + depth * (x * 0.5 + 0.5)


def whoosh(seconds, rng, low_hz, high_hz, peak=0.5, width=0.5):
    """Air moving past: noise through a band that sweeps up and back, swelling at `peak`."""
    n = _n(seconds)
    w = noise(seconds, rng)
    # sweep by blending a few fixed bands with moving weights: cheap and smooth
    centres = np.geomspace(low_hz, high_hz, 6)
    pos = np.clip(1 - np.abs(np.linspace(0, 1, n) - peak) / max(width, 1e-3), 0, 1)
    out = np.zeros(n)
    for k, c in enumerate(centres):
        weight = np.clip(1 - np.abs(pos * (len(centres) - 1) - k), 0, 1)
        out += band(w, c, c * 0.35) * weight
    return out * np.sin(np.pi * np.linspace(0, 1, n)) ** 2


# vowel formants (Hz) for voices: grunts, growls and crowd murmur
VOWELS = {"a": (800, 1150, 2900), "o": (450, 800, 2830), "u": (325, 700, 2530), "e": (400, 1600, 2700),
          "i": (300, 2200, 3000), "uh": (600, 1050, 2400), "rr": (350, 950, 1700)}


def voice(seconds, rng, pitch, vowel="uh", rough=0.3, glide=0.0, breath=0.2):
    """A buzzing source through vowel formants: grunts, growls, howls (pitch in Hz, glide in octaves)."""
    n = _n(seconds)
    f0 = pitch * 2 ** (glide * np.linspace(0, 1, n))
    jitter = 1 + rough * 0.08 * low(rng.standard_normal(n), 30)
    src = osc(f0 * jitter, shape="saw")
    if rough:  # growl: the voice flutters
        src *= 1 + rough * np.sin(2 * np.pi * np.cumsum(np.full(n, 28.0 + 10 * rng.random())) / RATE)
    src += noise(seconds, rng) * breath
    f1, f2, f3 = VOWELS[vowel]
    return band(src, f1, f1 * 0.18) + 0.6 * band(src, f2, f2 * 0.12) + 0.25 * band(src, f3, f3 * 0.1)


def _vary(rng, pitch, amount=0.06):
    return pitch * (1 + rng.uniform(-amount, amount))


# --------------------------------------------------------------------------- combat

def sword_swing(rng, pitch=1.0):
    p = _vary(rng, pitch)
    d = 0.42
    return normalize(whoosh(d, rng, 500 * p, 3500 * p, peak=0.55, width=0.45), 0.7)


def sword_hit(rng, pitch=1.0):
    p = _vary(rng, pitch)
    d = 1.1
    base = 520 * p
    metal = ring([base, base * 2.76, base * 5.40, base * 8.93, base * 1.5], d,
                 [0.35, 0.22, 0.12, 0.07, 0.25], [1.0, 0.6, 0.4, 0.25, 0.3], rng)
    clash = high(noise(d, rng), 2500) * exp_decay(d, 0.02)
    return normalize(reverb(drive(metal * 0.6 + clash * 1.2, 1.5), rng, 0.3, 0.2, 0.3))


def blunt_hit(rng, pitch=1.0):
    p = _vary(rng, pitch)
    d = 0.45
    thud = osc(np.geomspace(140 * p, 50 * p, _n(d))) * exp_decay(d, 0.07)
    smack = low(noise(d, rng), 1800 * p) * exp_decay(d, 0.02)
    return normalize(drive(thud + smack * 0.8, 2.0))


def flesh_hit(rng, pitch=1.0):
    p = _vary(rng, pitch)
    d = 0.3
    slap = band(noise(d, rng), 900 * p, 500) * exp_decay(d, 0.025)
    body = osc(np.geomspace(110 * p, 60 * p, _n(d))) * exp_decay(d, 0.05)
    return normalize(slap * 1.4 + body * 0.7)


def shield_block(rng, pitch=1.0):
    p = _vary(rng, pitch)
    d = 0.7
    wood = ring([180 * p, 410 * p, 730 * p], d, [0.09, 0.05, 0.03], [1.0, 0.5, 0.3], rng)
    knock = low(noise(d, rng), 2500) * exp_decay(d, 0.015)
    return normalize(reverb(wood + knock * 1.5, rng, 0.2, 0.15, 0.2))


def bow_shot(rng, pitch=1.0):
    p = _vary(rng, pitch)
    d = 0.6
    t = _t(d)
    string = osc(np.full(len(t), 110 * p), shape="triangle") * np.exp(-t / 0.12) * (1 + 0.3 * np.sin(2 * np.pi * 9 * t))
    flight = whoosh(d, rng, 1500 * p, 5000 * p, peak=0.35, width=0.5) * 0.6
    return normalize(low(string, 1200) + flight)


def arrow_hit(rng, pitch=1.0):
    p = _vary(rng, pitch)
    d = 0.4
    thunk = osc(np.geomspace(260 * p, 120 * p, _n(d))) * exp_decay(d, 0.04)
    wobble = band(noise(d, rng), 400 * p, 120) * exp_decay(d, 0.15) * (1 + np.sin(2 * np.pi * 22 * _t(d)))
    return normalize(thunk + wobble * 0.5)


def trap_spikes(rng, pitch=1.0):
    p = _vary(rng, pitch)
    d = 0.8
    shing = ring([1800 * p, 2600 * p, 3900 * p, 5200 * p], d, [0.18, 0.12, 0.08, 0.05], rng=rng)
    scrape = high(noise(d, rng), 3000) * env(d, 0.002, 0.08) * 0.8
    clunk = blunt_hit(rng, 0.7 * p)
    return normalize(place(d, (0.0, clunk * 0.7), (0.02, shing * 0.5 + scrape)))


# --------------------------------------------------------------------------- footsteps

def _step(rng, d, body_hz, crunch_hz, crunch, decay, pitch):
    p = _vary(rng, pitch, 0.1)
    heel = low(noise(d, rng), body_hz * p) * exp_decay(d, decay)
    toe = low(noise(d, rng), body_hz * p) * exp_decay(d, decay)
    grit = band(noise(d, rng), crunch_hz * p, crunch_hz * 0.6) * exp_decay(d, decay * 1.6) * crunch
    return normalize(place(d, (0.0, heel + grit), (rng.uniform(0.03, 0.06), (toe + grit) * 0.6)), 0.8)


def footstep_stone(rng, pitch=1.0):
    return _step(rng, 0.25, 900, 3500, 0.5, 0.018, pitch)


def footstep_wood(rng, pitch=1.0):
    p = _vary(rng, pitch)
    s = _step(rng, 0.3, 500, 1200, 0.3, 0.03, p)
    return normalize(s + ring([190 * p, 420 * p], 0.3, [0.05, 0.03], [0.5, 0.3], rng), 0.8)


def footstep_grass(rng, pitch=1.0):
    d = 0.3
    rustle = band(noise(d, rng), 4500 * pitch, 2500) * env(d, 0.01, 0.12) * (0.6 + 0.4 * rng.random())
    return normalize(_step(rng, d, 400, 3000, 0.2, 0.02, pitch) * 0.5 + rustle, 0.7)


def footstep_gravel(rng, pitch=1.0):
    d = 0.32
    grains = np.zeros(_n(d))
    for _ in range(40):  # many tiny clicks of stones
        i = int(rng.uniform(0, 0.2) * RATE)
        k = min(len(grains) - i, 60)
        grains[i:i + k] += rng.uniform(-1, 1) * np.exp(-np.arange(k) / 8)
    return normalize(_step(rng, d, 600, 2500, 0.3, 0.02, pitch) * 0.6 + high(grains, 1500) * 0.8, 0.8)


def footstep_water(rng, pitch=1.0):
    d = 0.45
    p = _vary(rng, pitch)
    splash = band(noise(d, rng), 1500 * p, 1200) * env(d, 0.005, 0.15)
    bubbles = sum(osc(np.geomspace(rng.uniform(500, 900) * p, rng.uniform(900, 1600) * p, _n(0.05)))
                  * np.exp(-_t(0.05) / 0.015) for _ in range(3))
    return normalize(place(d, (0.0, splash), (rng.uniform(0.05, 0.12), bubbles * 0.4)), 0.7)


# --------------------------------------------------------------------------- doors, chests, levers

def _creak(rng, seconds, pitch, rate_hz=(28, 60)):
    """Stick-slip friction: a train of tiny pulses whose rate drifts, through a woody resonance."""
    n = _n(seconds)
    rate = np.interp(np.linspace(0, 1, n), np.linspace(0, 1, 5), rng.uniform(*rate_hz, 5)) * pitch
    phase = np.cumsum(rate) / RATE
    pulses = (np.diff(np.floor(phase), prepend=0) > 0).astype(float)
    pulses = np.convolve(pulses, np.exp(-np.arange(80) / 12), mode="same")
    body = (band(pulses, 700 * pitch, 250) + 0.6 * band(pulses, 1500 * pitch, 400)
            + 0.3 * band(pulses, 2600 * pitch, 500))
    return body * np.sin(np.pi * np.linspace(0, 1, n)) ** 0.5


def door_creak(rng, pitch=1.0):
    p = _vary(rng, pitch)
    return normalize(reverb(_creak(rng, 1.3, p), rng, 0.4, 0.25, 0.4), 0.8)


def door_slam(rng, pitch=1.0):
    p = _vary(rng, pitch)
    d = 1.0
    boom = osc(np.geomspace(120 * p, 45 * p, _n(d))) * exp_decay(d, 0.12)
    crack = low(noise(d, rng), 3000) * exp_decay(d, 0.02)
    rattle = band(noise(d, rng), 2200, 600) * exp_decay(d, 0.08) * (1 + np.sin(2 * np.pi * 35 * _t(d))) * 0.3
    return normalize(reverb(drive(boom + crack + rattle, 1.8), rng, 0.6, 0.35, 0.8))


def gate_rattle(rng, pitch=1.0):
    d = 1.6
    out = np.zeros(_n(d))
    for k in range(14):  # chain links going over a winch
        hit = ring([rng.uniform(1100, 1500) * pitch, rng.uniform(2400, 3100) * pitch], 0.15, [0.04, 0.02], rng=rng)
        i = int((0.05 + k * 0.1 + rng.uniform(-0.02, 0.02)) * RATE)
        out[i:i + len(hit)] += hit[:len(out) - i] * rng.uniform(0.5, 1)
    grind = low(noise(d, rng), 400) * 0.4
    return normalize(reverb(out + grind, rng, 0.4, 0.2, 0.5))


def chest_open(rng, pitch=1.0):
    p = _vary(rng, pitch)
    latch = (ring([2100 * p, 3300 * p], 0.12, [0.02, 0.015], rng=rng)
             + high(noise(0.12, rng), 2000) * exp_decay(0.12, 0.01))
    creak = _creak(rng, 0.7, p * 1.3, (40, 80)) * 0.7
    return normalize(place(0.9, (0.0, latch), (0.15, creak)))


def lever(rng, pitch=1.0):
    p = _vary(rng, pitch)
    d = 0.6
    clunk = blunt_hit(rng, 0.8 * p)
    ratchet = np.zeros(_n(d))
    for k in range(5):
        i = int(k * 0.04 * RATE)
        c = ring([1600 * p, 2900 * p], 0.05, [0.01, 0.008], rng=rng)
        ratchet[i:i + len(c)] += c
    return normalize(place(d + 0.4, (0.0, ratchet), (0.22, clunk * 0.9)))


# --------------------------------------------------------------------------- pickups

def coin(rng, pitch=1.0):
    d = 0.9
    out = np.zeros(_n(d))
    for k in range(int(rng.integers(2, 5))):  # a few coins landing
        f = rng.uniform(3000, 4200) * pitch
        c = ring([f, f * 1.34, f * 2.1], 0.5, [0.12, 0.08, 0.05], [1.0, 0.6, 0.3], rng)
        i = int((k * rng.uniform(0.05, 0.09)) * RATE)
        out[i:i + len(c)] += c[:len(out) - i] * (1 - k * 0.15)
    return normalize(out, 0.7)


def pickup(rng, pitch=1.0):
    d = 0.35
    t = _t(d)
    up = osc(np.geomspace(600 * pitch, 1500 * pitch, len(t)), shape="triangle") * np.exp(-t / 0.12)
    sparkle = ring([2400 * pitch, 3600 * pitch], d, [0.1, 0.07], rng=rng) * 0.4
    return normalize(up + place(d, (0.08, sparkle)), 0.7)


def potion_drink(rng, pitch=1.0):
    d = 1.2
    out = np.zeros(_n(d))
    for k in range(3):  # three gulps
        g = 0.18
        gulp = band(noise(g, rng), rng.uniform(250, 350) * pitch, 120) * np.sin(np.pi * np.linspace(0, 1, _n(g))) ** 2
        glug = osc(np.geomspace(300 * pitch, 180 * pitch, _n(g))) * exp_decay(g, 0.05) * 0.5
        i = int((0.1 + k * 0.3) * RATE)
        out[i:i + _n(g)] += gulp + glug
    sigh = band(noise(0.35, rng), 1200, 800) * env(0.35, 0.05, 0.2) * 0.3
    return normalize(place(d + 0.3, (0.0, out), (1.05, sigh)), 0.7)


def equip(rng, pitch=1.0):
    d = 0.5
    rustle = band(noise(d, rng), 2500, 1500) * env(d, 0.01, 0.2) * 0.6
    clink = ring([1900 * pitch, 3100 * pitch, 4700 * pitch], 0.3, [0.06, 0.04, 0.03], rng=rng)
    return normalize(place(d, (0.0, rustle), (0.12, clink * 0.7)), 0.7)


def page_turn(rng, pitch=1.0):
    d = 0.45
    return normalize(high(noise(d, rng), 2500 * pitch) * env(d, 0.06, 0.25) * (0.7 + 0.3 * osc(17, d)), 0.6)


# --------------------------------------------------------------------------- magic

def _shimmer(rng, seconds, base, spread, pitch):
    t = _t(seconds)
    out = np.zeros(len(t))
    for _ in range(8):
        f = base * pitch * 2 ** rng.uniform(0, spread)
        out += np.sin(2 * np.pi * (f * t + rng.random())) * (0.5 + 0.5 * np.sin(2 * np.pi * rng.uniform(3, 9) * t))
    return out / 8


def spell_cast(rng, pitch=1.0):
    d = 1.0
    rise = _shimmer(rng, d, 500, 2.0, pitch) * np.linspace(0, 1, _n(d)) ** 1.5
    air = whoosh(d, rng, 800, 4000, peak=0.8, width=0.6) * 0.4
    return normalize(reverb(rise + air, rng, 0.6, 0.35, 0.8))


def magic_bolt(rng, pitch=1.0):
    p = _vary(rng, pitch)
    d = 0.7
    t = _t(d)
    zap = osc(np.geomspace(1800 * p, 400 * p, len(t)), shape="saw") * np.exp(-t / 0.25)
    zap = low(zap, 3500)
    fizz = high(noise(d, rng), 4000) * np.exp(-t / 0.15) * 0.3
    return normalize(reverb(zap + fizz, rng, 0.4, 0.25, 0.4))


def fireball(rng, pitch=1.0):
    d = 1.4
    roar = low(noise(d, rng, "brown"), 700 * pitch) * env(d, 0.15, 0.6)
    crackle = np.zeros(_n(d))
    for _ in range(50):
        i = int(rng.uniform(0, d - 0.01) * RATE)
        crackle[i:i + 40] += rng.uniform(-1, 1) * np.exp(-np.arange(40) / 5)[:len(crackle) - i]
    return normalize(drive(roar * 1.2 + high(crackle, 1500) * 0.6 + whoosh(d, rng, 300, 1500, 0.4, 0.5) * 0.5, 1.5))


def heal(rng, pitch=1.0):
    d = 1.6
    out = np.zeros(_n(d))
    for k, semis in enumerate([0, 4, 7, 12, 16]):  # a rising major arpeggio of bells
        f = 660 * pitch * 2 ** (semis / 12)
        b = ring([f, f * 2.0, f * 3.0], 0.9, [0.4, 0.2, 0.1], [1.0, 0.3, 0.1], rng)
        i = int(k * 0.09 * RATE)
        out[i:i + len(b)] += b[:len(out) - i]
    return normalize(reverb(out + _shimmer(rng, d, 1200, 1.0, pitch) * 0.2 * env(d, 0.3, 0.8), rng, 0.6, 0.4, 0.8))


def curse(rng, pitch=1.0):
    d = 1.4
    t = _t(d)
    low_drone = sum(osc(np.full(len(t), f * pitch), shape="saw") for f in (55, 58.3, 82.4)) / 3
    return normalize(reverb(low(low_drone, 600) * env(d, 0.3, 0.9) + voice(d, rng, 70 * pitch, "o", 0.5) * 0.3,
                            rng, 0.7, 0.4, 1.0))


def magic_explosion(rng, pitch=1.0):
    d = 1.8
    boom = low(noise(d, rng, "brown"), 400 * pitch) * exp_decay(d, 0.35)
    sparkle = _shimmer(rng, d, 1500, 1.5, pitch) * exp_decay(d, 0.5) * 0.5
    return normalize(reverb(drive(boom * 1.5, 2.0) + sparkle, rng, 0.7, 0.35, 0.8))


# --------------------------------------------------------------------------- shields and wards

def shield_up(rng, pitch=1.0):
    """A ship's shield coming up: a hum that sweeps up and settles, with a soft electric shimmer."""
    d = 1.0
    t = _t(d)
    f = 90 * pitch * (1 + 1.5 * (1 - np.exp(-t / 0.18)))
    hum = sum(osc(f * k, shape="sine") / k for k in (1, 2, 3)) * env(d, 0.05, 0.7)
    fizz = band(noise(d, rng), 3000 * pitch, 2500) * env(d, 0.02, 0.35) * 0.25
    return normalize(reverb(hum + fizz, rng, 0.3, 0.2, 0.4), 0.7)


def shield_hit(rng, pitch=1.0):
    """Something striking a ship's shield: a deep electric thrum with a sizzling crackle."""
    p = _vary(rng, pitch)
    d = 0.6
    t = _t(d)
    thrum = osc(np.geomspace(220 * p, 80 * p, len(t)), shape="saw")
    thrum = low(thrum * (0.6 + 0.4 * np.sin(2 * np.pi * 34 * t)), 1400) * np.exp(-t / 0.18)
    sizzle = high(noise(d, rng), 2500) * np.exp(-t / 0.08) * 0.45
    return normalize(reverb(drive(thrum * 1.3, 1.5) + sizzle, rng, 0.3, 0.2, 0.3))


def shield_down(rng, pitch=1.0):
    """A ship's shield collapsing: a falling whine that sputters out among crackles."""
    d = 1.3
    t = _t(d)
    whine = osc(np.geomspace(700 * pitch, 60 * pitch, len(t)), shape="saw")
    whine = low(whine, 2200) * np.exp(-t / 0.45) * (0.55 + 0.45 * np.sign(np.sin(2 * np.pi * (8 + 20 * t) * t)))
    crackle = np.zeros(len(t))
    for _ in range(40):
        i = int(rng.uniform(0, d * 0.8) * RATE)
        crackle[i:i + 60] += rng.uniform(-1, 1) * np.exp(-np.arange(60) / 8)[:len(crackle) - i]
    return normalize(reverb(whine + high(crackle, 2000) * 0.7, rng, 0.4, 0.25, 0.5))


def ward_cast(rng, pitch=1.0):
    """A shield spell forming: a rising choir-like shimmer that closes with a glassy bell."""
    d = 1.1
    rise = _shimmer(rng, d, 400, 1.5, pitch) * np.linspace(0, 1, _n(d)) ** 0.8 * env(d, 0.3, 0.9)
    bell = ring([990 * pitch, 1980 * pitch, 2970 * pitch], 0.8, [0.35, 0.18, 0.1], [1.0, 0.35, 0.15], rng)
    return normalize(reverb(place(d, (0, rise), (0.3, bell * 0.6)), rng, 0.6, 0.4, 0.8))


def ward_hit(rng, pitch=1.0):
    """A blow landing on a shield spell: a ringing glassy knock and a burst of blue flame."""
    p = _vary(rng, pitch)
    d = 0.8
    glass = ring([1320 * p, 2110 * p, 3170 * p], d, [0.25, 0.14, 0.08], [1.0, 0.5, 0.3], rng)
    flame = low(noise(d, rng, "brown"), 900) * env(d, 0.01, 0.25) * 1.2
    return normalize(reverb(glass * 0.7 + flame, rng, 0.5, 0.3, 0.5))


def ward_break(rng, pitch=1.0):
    """A shield spell shattering: a burst of breaking glass over a falling shimmer."""
    d = 1.2
    t = _t(d)
    shards = np.zeros(len(t))
    for _ in range(30):
        f = rng.uniform(1800, 5200) * pitch
        i = int(rng.uniform(0, 0.25) * RATE)
        b = ring([f, f * 1.47], 0.3, [0.06, 0.03], None, rng)
        shards[i:i + len(b)] += b[:len(shards) - i] * rng.uniform(0.3, 1.0)
    burst = high(noise(d, rng), 1500) * np.exp(-t / 0.06)
    fall = _shimmer(rng, d, 300, 1.0, pitch) * np.exp(-t / 0.4) * 0.4
    return normalize(reverb(shards * 0.5 + burst + fall, rng, 0.6, 0.35, 0.6))


# --------------------------------------------------------------------------- creatures and people

def growl(rng, pitch=1.0):
    p = _vary(rng, pitch)
    d = 1.2
    g = voice(d, rng, 75 * p, "rr", rough=0.9, glide=0.15, breath=0.5)
    return normalize(low(g, 1800) * env(d, 0.15, 0.9))


def roar(rng, pitch=1.0):
    p = _vary(rng, pitch)
    d = 1.8
    g = voice(d, rng, 60 * p, "a", rough=1.0, glide=-0.3, breath=0.7)
    return normalize(reverb(drive(low(g, 2500), 2.0) * env(d, 0.12, 1.2), rng, 0.8, 0.35, 1.0))


def howl(rng, pitch=1.0):
    p = _vary(rng, pitch)
    d = 2.4
    t = _t(d)
    f0 = 380 * p * (1 + 0.45 * np.sin(np.pi * np.clip(t / 1.6, 0, 1)) - 0.25 * np.clip(t - 1.6, 0, 1))
    tone = osc(f0 * (1 + 0.01 * np.sin(2 * np.pi * 5.5 * t)))
    tone = tone + 0.3 * osc(f0 * 2) + noise(d, rng) * 0.05
    return normalize(reverb(band(tone, 900 * p, 700) * env(d, 0.25, 1.5, release=0.4), rng, 0.9, 0.45, 1.5))


def hiss(rng, pitch=1.0):
    d = 0.9
    return normalize(band(noise(d, rng), 5000 * pitch, 2000) * env(d, 0.05, 0.5) * (1 + 0.3 * osc(31, d)), 0.7)


def rattle(rng, pitch=1.0):
    d = 0.8
    out = np.zeros(_n(d))
    for _ in range(int(rng.integers(10, 18))):  # dry bones knocking
        c = ring([rng.uniform(900, 1700) * pitch, rng.uniform(2200, 3400) * pitch], 0.06, [0.012, 0.008], rng=rng)
        i = int(rng.uniform(0, d - 0.07) * RATE)
        out[i:i + len(c)] += c * rng.uniform(0.4, 1)
    return normalize(out, 0.75)


def squeak(rng, pitch=1.0):
    d = 0.5
    out = np.zeros(_n(d))
    for k in range(int(rng.integers(2, 4))):
        s = 0.06
        chirp = osc(np.geomspace(rng.uniform(5000, 7000) * pitch, rng.uniform(3000, 4500) * pitch, _n(s)))
        i = int(k * rng.uniform(0.08, 0.14) * RATE)
        out[i:i + _n(s)] += chirp * np.sin(np.pi * np.linspace(0, 1, _n(s)))
    return normalize(out, 0.6)


def squelch(rng, pitch=1.0):
    d = 0.7
    out = np.zeros(_n(d))
    for _ in range(6):  # wet bubbles
        s = rng.uniform(0.04, 0.09)
        sweep = np.geomspace(rng.uniform(150, 250) * pitch, rng.uniform(400, 700) * pitch, _n(s))
        b = osc(sweep) * np.sin(np.pi * np.linspace(0, 1, _n(s)))
        i = int(rng.uniform(0, d - s) * RATE)
        out[i:i + len(b)] += b
    return normalize(out + low(noise(d, rng), 500) * env(d, 0.02, 0.3) * 0.5, 0.75)


def buzz(rng, pitch=1.0):
    d = 1.0
    t = _t(d)
    wings = osc(np.full(len(t), 190 * pitch) * (1 + 0.04 * np.sin(2 * np.pi * 3 * t)), shape="saw")
    return normalize(band(wings, 900 * pitch, 900) * env(d, 0.1, 0.8, release=0.2), 0.6)


def grunt(rng, pitch=1.0):
    p = _vary(rng, pitch, 0.1)
    d = 0.35
    v = voice(d, rng, 120 * p, rng.choice(["uh", "a", "u"]), rough=0.2, glide=-0.25)
    return normalize(v * env(d, 0.01, 0.2), 0.8)


def bellow(rng, pitch=1.0):
    """A huge animal's long, low call (a longneck's), rising then falling."""
    p = _vary(rng, pitch)
    d = 2.6
    g = voice(d, rng, 48 * p, "o", rough=0.5, glide=0.25, breath=0.4)
    return normalize(reverb(low(g, 1200) * env(d, 0.4, 1.6, release=0.5), rng, 1.0, 0.4, 1.4))


def screech(rng, pitch=1.0):
    """A shrill, rasping cry (raptors, skywings)."""
    p = _vary(rng, pitch)
    d = 0.8
    t = _t(d)
    f0 = 1300 * p * (1 + 0.35 * np.sin(np.pi * np.clip(t / d, 0, 1)))
    tone = osc(f0, shape="saw") * 0.6 + band(noise(d, rng), 2600 * p, 1800) * 0.6
    return normalize(band(tone, 2200 * p, 2400) * env(d, 0.03, 0.5, release=0.2), 0.8)


def honk(rng, pitch=1.0):
    """A hollow, resonant hoot through a crest, in two notes."""
    p = _vary(rng, pitch)
    d = 1.1
    out = np.zeros(_n(d))
    for k, (start, f) in enumerate(((0.0, 210), (0.45, 170))):
        s = 0.5
        n = _n(s)
        tone = osc(np.full(n, f * p)) + 0.5 * osc(np.full(n, f * 2.01 * p)) + 0.25 * osc(np.full(n, f * 3 * p))
        i = int(start * RATE)
        out[i:i + n] += band(tone, 500 * p, 500) * env(s, 0.04, 0.35, release=0.1)
    return normalize(reverb(out, rng, 0.6, 0.3, 0.8), 0.8)


def hurt(rng, pitch=1.0):
    p = _vary(rng, pitch, 0.1)
    d = 0.45
    return normalize(voice(d, rng, 160 * p, rng.choice(["a", "uh"]), rough=0.35, glide=-0.4, breath=0.3)
                     * env(d, 0.01, 0.25), 0.85)


def death_cry(rng, pitch=1.0):
    p = _vary(rng, pitch, 0.1)
    d = 1.1
    return normalize(reverb(voice(d, rng, 170 * p, "a", rough=0.5, glide=-0.9, breath=0.35) * env(d, 0.02, 0.7),
                            rng, 0.5, 0.25, 0.6), 0.85)


# --------------------------------------------------------------------------- jingles

def _bell(f, seconds, rng):
    return ring([f, f * 2.0, f * 3.01, f * 4.2], seconds, [0.5, 0.25, 0.12, 0.06], [1.0, 0.4, 0.2, 0.1], rng)


def _jingle(rng, semitones, step, pitch, base=523.25):
    total = step * len(semitones) + 1.2
    out = np.zeros(_n(total))
    for k, s in enumerate(semitones):
        b = _bell(base * pitch * 2 ** (s / 12), 1.0, rng)
        i = int(k * step * RATE)
        out[i:i + len(b)] += b[:len(out) - i]
    return normalize(reverb(out, rng, 0.5, 0.3, 0.6), 0.8)


def level_up(rng, pitch=1.0):
    return _jingle(rng, [0, 4, 7, 12, 7, 12, 16], 0.09, pitch)


def quest_complete(rng, pitch=1.0):
    return _jingle(rng, [0, 7, 4, 12], 0.16, pitch, 392.0)


def discovery(rng, pitch=1.0):
    return _jingle(rng, [0, 5, 9, 14], 0.14, pitch, 440.0)


def fail(rng, pitch=1.0):
    return _jingle(rng, [7, 6, 5, 0], 0.2, pitch, 261.6)


# --------------------------------------------------------------------------- ambient loops

def _events(seconds, rng, count, make):
    """Scatter `count` copies of make(rng) through a buffer of `seconds` (wrapping round the end)."""
    n = _n(seconds)
    out = np.zeros(n)
    for _ in range(count):
        x = make(rng)
        i = int(rng.uniform(0, seconds) * RATE)
        k = min(len(x), n)
        end = i + k
        if end <= n:
            out[i:end] += x[:k]
        else:  # wrap, so the loop has no gap where it joins
            out[i:] += x[:n - i]
            out[:end - n] += x[n - i:k]
    return out


def _loop(x):
    return normalize(make_loop(x, 0.5), 0.6)


def _drip(rng):
    d = 0.25
    f = rng.uniform(900, 1800)
    plink = osc(np.geomspace(f, f * 1.8, _n(d))) * exp_decay(d, 0.035)
    return plink * rng.uniform(0.2, 0.6)


def amb_dungeon(rng, pitch=1.0):
    s = AMBIENT_SECONDS + 0.5
    drone = low(noise(s, rng, "brown"), 120 * pitch) * 0.6
    air = band(noise(s, rng), 400, 250) * swell(rng, s, 0.3) * 0.15
    drips = reverb(_events(s, rng, 9, _drip), rng, 0.8, 0.5, 0.0)[:_n(s)]
    return _loop(drone + air + drips)


def amb_cave(rng, pitch=1.0):
    s = AMBIENT_SECONDS + 0.5
    gust = swell(rng, s, 0.2, 0.9)
    wind = (band(noise(s, rng), 350 * pitch, 120) + 0.5 * band(noise(s, rng), 620 * pitch, 150)) * gust
    drips = reverb(_events(s, rng, 6, _drip), rng, 0.9, 0.55, 0.0)[:_n(s)]
    return _loop(wind * 0.8 + drips + low(noise(s, rng, "brown"), 90) * 0.4)


def _bird(rng):
    kind = int(rng.integers(3))
    out = []
    for _ in range(int(rng.integers(2, 6))):
        d = rng.uniform(0.05, 0.14)
        f0 = rng.uniform(2500, 4500)
        if kind == 0:  # quick down-chirps
            f = np.geomspace(f0 * 1.4, f0, _n(d))
        elif kind == 1:  # trills
            f = f0 * (1 + 0.12 * np.sin(2 * np.pi * 35 * _t(d)))
        else:  # up-whistles
            f = np.geomspace(f0 * 0.7, f0 * 1.1, _n(d))
        out.append(osc(f) * np.sin(np.pi * np.linspace(0, 1, _n(d))))
        out.append(np.zeros(_n(rng.uniform(0.03, 0.1))))
    return np.concatenate(out) * rng.uniform(0.15, 0.45)


def amb_forest(rng, pitch=1.0):
    s = AMBIENT_SECONDS + 0.5
    gust = swell(rng, s, 0.25)
    leaves = band(noise(s, rng), 3500, 2500) * gust * 0.25
    birds = _events(s, rng, 14, _bird)
    return _loop(leaves + birds + low(noise(s, rng, "pink"), 300) * 0.1)


def amb_night(rng, pitch=1.0):
    s = AMBIENT_SECONDS + 0.5
    t = _t(s)
    crickets = np.zeros(len(t))
    for _ in range(5):  # each cricket chirps in pulses at its own rate
        f = rng.uniform(4000, 5200)
        rate = rng.uniform(2.0, 3.5)
        gate = (np.sin(2 * np.pi * rate * t + rng.uniform(0, 6)) > 0.3) * (np.sin(2 * np.pi * 30 * t) > 0)
        crickets += np.sin(2 * np.pi * f * t) * gate * rng.uniform(0.05, 0.15)

    def owl(r):
        hoot = [osc(np.full(_n(0.35), 400.0)) * np.sin(np.pi * np.linspace(0, 1, _n(0.35))), np.zeros(_n(0.25)),
                osc(np.full(_n(0.5), 380.0)) * np.sin(np.pi * np.linspace(0, 1, _n(0.5)))]
        return low(np.concatenate(hoot), 800) * 0.35

    return _loop(crickets + _events(s, rng, 1, owl) + low(noise(s, rng, "pink"), 250) * 0.1)


def amb_rain(rng, pitch=1.0):
    s = AMBIENT_SECONDS + 0.5
    hiss_ = band(noise(s, rng), 5000, 3500) * 0.5 + low(noise(s, rng, "pink"), 900) * 0.4

    def drop(r):
        return high(noise(0.03, r), 2000) * exp_decay(0.03, 0.004) * r.uniform(0.1, 0.4)

    return _loop(hiss_ + _events(s, rng, 260, drop))


def amb_rain_roof(rng, pitch=1.0):
    """Rain heard from under a roof: a muffled wash, drops drumming on the roof above, now and then a drip."""
    s = AMBIENT_SECONDS + 0.5
    wash = low(noise(s, rng, "pink"), 650) * 0.55 + band(noise(s, rng), 1400, 500) * 0.06

    def tap(r):
        d = 0.06
        f = r.uniform(160, 420) * pitch
        thud = osc(np.full(_n(d), f)) * exp_decay(d, 0.012) + low(noise(d, r), 900) * exp_decay(d, 0.006)
        return thud * r.uniform(0.05, 0.22)

    return _loop(wash + _events(s, rng, 340, tap) + _events(s, rng, 5, _drip) * 0.5)


def _rumble(rng, seconds, cutoff, rolls, attack):
    """Thunder's roll: brown noise under `cutoff` Hz, swelling `rolls` times as the sound comes in from
    different parts of the bolt, fading away."""
    body = low(noise(seconds, rng, "brown"), cutoff, order=3) + 0.35 * low(noise(seconds, rng, "pink"), cutoff * 2.5)
    t = _t(seconds)
    shape = np.zeros(len(t))
    for _ in range(rolls):
        at = rng.uniform(0.0, seconds * 0.55)
        width = rng.uniform(0.25, 0.9)
        shape += rng.uniform(0.4, 1.0) * np.exp(-0.5 * ((t - at) / width) ** 2)
    shape += np.exp(-t / (seconds * 0.3))
    fade = np.minimum(1.0, t / attack) * np.exp(-t / (seconds * 0.45))
    return body * shape * fade


def thunder(rng, pitch=1.0):
    """A bolt close by: a tearing crack, then a heavy roll that rumbles away over five seconds."""
    s = 5.5
    crack_len = 0.35
    crack = (high(noise(crack_len, rng), 900) * 0.7 + band(noise(crack_len, rng), 2600 * pitch, 1600) * 0.6)
    crack *= exp_decay(crack_len, 0.05) * (1 + 0.6 * np.sin(2 * np.pi * rng.uniform(25, 45) * _t(crack_len)))
    tear = band(noise(1.2, rng), 700 * pitch, 450) * exp_decay(1.2, 0.3) * swell(rng, 1.2, 18, 0.9)
    roll = _rumble(rng, s, 180 * pitch, 6, 0.08)
    roll *= 0.3 / (np.sqrt((roll[:_n(2.0)] ** 2).mean()) + 1e-9)       # the roll carries it, whatever the seed
    crack = normalize(crack, 0.9)
    tear = normalize(tear, 0.35)
    x = place(s, (0.0, drive(crack, 1.5)), (0.04, tear), (0.05, roll))
    return normalize(reverb(x, rng, size=0.9, mix=0.3, tail=1.5), 0.95)


def thunder_far(rng, pitch=1.0):
    """Thunder far off: no crack, a low roll that comes in slowly and grumbles on."""
    s = 6.5
    x = _rumble(rng, s, 110 * pitch, 5, 0.6) + 0.15 * band(noise(s, rng), 320 * pitch, 120) * swell(rng, s, 1.5)
    return normalize(reverb(x, rng, size=1.0, mix=0.35, tail=1.5), 0.7)


def amb_wind(rng, pitch=1.0):
    s = AMBIENT_SECONDS + 0.5
    gust = swell(rng, s, 0.15, 0.85)
    return _loop((band(noise(s, rng), 500 * pitch, 300) + 0.4 * band(noise(s, rng), 1200 * pitch, 500)) * gust)


def amb_river(rng, pitch=1.0):
    s = AMBIENT_SECONDS + 0.5
    rush = low(noise(s, rng, "pink"), 1500) * 0.5 + band(noise(s, rng), 2500, 1500) * 0.2

    def bubble(r):
        d = r.uniform(0.03, 0.08)
        sweep = np.geomspace(r.uniform(400, 900), r.uniform(900, 1800), _n(d))
        return osc(sweep) * np.sin(np.pi * np.linspace(0, 1, _n(d))) * r.uniform(0.05, 0.2)

    return _loop(rush + _events(s, rng, 120, bubble))


def amb_tavern(rng, pitch=1.0):
    s = AMBIENT_SECONDS + 0.5

    def murmur(r):  # a snatch of speech: a few syllables of formant blobs
        parts = []
        for _ in range(int(r.integers(3, 8))):
            d = r.uniform(0.08, 0.2)
            v = voice(d, r, r.uniform(100, 220), r.choice(list("aoeiu")), rough=0.05, glide=r.uniform(-0.2, 0.2))
            parts.append(v * np.sin(np.pi * np.linspace(0, 1, _n(d))))
            parts.append(np.zeros(_n(r.uniform(0.02, 0.08))))
        return low(np.concatenate(parts), 2500) * r.uniform(0.1, 0.3)

    def clink(r):
        f = r.uniform(2500, 3800)
        return ring([f, f * 1.5, f * 2.3], 0.3, [0.08, 0.05, 0.03], rng=r) * r.uniform(0.1, 0.3)

    crowd = _events(s, rng, 40, murmur)
    room = reverb(crowd + _events(s, rng, 10, clink), rng, 0.6, 0.4, 0.0)[:_n(s)]
    return _loop(room + low(noise(s, rng, "brown"), 200) * 0.15)


def amb_fire(rng, pitch=1.0):
    s = AMBIENT_SECONDS + 0.5
    base = low(noise(s, rng, "brown"), 300) * 0.6

    def pop(r):
        d = r.uniform(0.01, 0.04)
        return high(noise(d, r), 1200) * exp_decay(d, d / 4) * r.uniform(0.2, 0.9)

    return _loop(base + _events(s, rng, 160, pop) + band(noise(s, rng), 2000, 1500) * 0.05)


def amb_battle(rng, pitch=1.0):
    """Distant fighting for an RTS map: far-off guns and explosions under a low rumble."""
    s = AMBIENT_SECONDS + 0.5
    rumble = low(noise(s, rng, "brown"), 150) * 0.5

    def far(r):
        x = r.choice([gunshot, mg_burst, cannon, explosion])(r, pitch=r.uniform(0.8, 1.1))
        return low(x, 700) * r.uniform(0.15, 0.5)

    return _loop(rumble + _events(s, rng, 14, far))


# --------------------------------------------------------------------------- work: gathering, crafting, farm animals

def _thud(rng, d, hz, tau, amount=1.0):
    return low(noise(d, rng, "brown"), hz) * exp_decay(d, tau) * amount


def pick_rock(rng, pitch=1.0):
    """A pick biting into rock: a bright chink, a crunch and a little scatter of grit."""
    p = _vary(rng, pitch)
    d = 0.7
    f = 1700 * p
    chink = ring([f, f * 2.3, f * 3.9], d, [0.06, 0.04, 0.025], [1.0, 0.5, 0.3], rng)
    crunch = band(noise(d, rng), 1400 * p, 900) * exp_decay(d, 0.05)
    grit = _events(d, rng, 6, lambda r: high(noise(0.01, r), 3000) * r.uniform(0.1, 0.3))
    return normalize(chink * 0.5 + crunch + _thud(rng, d, 300, 0.06) + grit * exp_decay(d, 0.25), 0.85)


def rock_break(rng, pitch=1.0):
    """A rock splitting and tumbling apart."""
    p = _vary(rng, pitch)
    d = 1.0
    crack = high(noise(d, rng), 900 * p) * exp_decay(d, 0.04)
    bits = _events(d, rng, 14, lambda r: band(noise(0.04, r), r.uniform(600, 2200) * p, 500)
                   * exp_decay(0.04, 0.01) * r.uniform(0.2, 0.6))
    return normalize(crack + _thud(rng, d, 200, 0.18, 1.5) + bits * np.linspace(1, 0.2, _n(d)), 0.85)


def chop(rng, pitch=1.0):
    """An axe or sickle into wood or stalks: a dull knock with a woody ring."""
    p = _vary(rng, pitch)
    d = 0.4
    knock = ring([380 * p, 610 * p, 1050 * p], d, [0.05, 0.035, 0.02], [1.0, 0.6, 0.3], rng)
    return normalize(knock + band(noise(d, rng), 1800 * p, 1200) * exp_decay(d, 0.02) + _thud(rng, d, 250, 0.04), 0.85)


def dig(rng, pitch=1.0):
    """A hoe or spade into soil: a soft scrape and crumble."""
    p = _vary(rng, pitch)
    d = 0.45
    scrape = band(noise(d, rng), 900 * p, 700) * env(d, 0.03, 0.15)
    crumble = _events(d, rng, 10, lambda r: low(noise(0.02, r), 1500) * r.uniform(0.1, 0.4))
    return normalize(scrape + _thud(rng, d, 180, 0.05) + crumble * exp_decay(d, 0.2), 0.8)


def anvil(rng, pitch=1.0):
    """A hammer on an anvil: a clear, long ring over the strike."""
    p = _vary(rng, pitch, 0.03)
    d = 1.4
    f = 980 * p
    tone = ring([f, f * 2.51, f * 4.13, f * 6.2], d, [0.5, 0.3, 0.15, 0.08], [1.0, 0.5, 0.35, 0.2], rng)
    strike = high(noise(d, rng), 3000) * exp_decay(d, 0.006)
    return normalize(reverb(tone * 0.7 + strike, rng, 0.3, 0.2, 0.4), 0.85)


def quench(rng, pitch=1.0):
    """Hot metal plunged in water: a hiss that bubbles away."""
    p = _vary(rng, pitch)
    d = 1.4
    hissing = band(noise(d, rng), 4200 * p, 2500) * env(d, 0.01, 0.6)
    pops = _events(d, rng, 30, _blub)
    return normalize(hissing + pops * np.linspace(1, 0.3, _n(d)) * 0.5, 0.8)


def bellows(rng, pitch=1.0):
    """A forge bellows: a slow breath of air and a flare of the fire."""
    d = 1.2
    air = whoosh(d, rng, 200 * pitch, 900 * pitch, peak=0.45, width=0.6)
    return normalize(air + low(noise(d, rng, "brown"), 250) * np.sin(np.pi * np.linspace(0, 1, _n(d))) * 0.4, 0.7)


def saw(rng, pitch=1.0):
    """A handsaw: three rasping strokes."""
    p = _vary(rng, pitch)
    d = 1.2
    t = _t(d)
    stroke = np.abs(np.sin(np.pi * t * 2.5)) ** 0.7
    teeth = 1 + 0.6 * np.sin(2 * np.pi * (90 + 50 * stroke) * p * t)
    return normalize(band(noise(d, rng), 2600 * p, 1500) * stroke * teeth * env(d, 0.02, sustain=1, release=0.05), 0.8)


def _blub(r):
    d = r.uniform(0.03, 0.09)
    sweep = np.geomspace(r.uniform(250, 600), r.uniform(700, 1500), _n(d))
    return osc(sweep) * np.sin(np.pi * np.linspace(0, 1, _n(d))) * r.uniform(0.2, 0.7)


def bubble(rng, pitch=1.0):
    """A pot or flask bubbling (brewing, cooking)."""
    d = 1.5
    pot = _events(d, rng, int(rng.integers(14, 22)), _blub)
    return normalize(pot + low(noise(d, rng, "brown"), 200) * 0.15, 0.75)


def pour(rng, pitch=1.0):
    """Liquid poured from a jug or watering can: a rising gurgle over a splashy stream."""
    p = _vary(rng, pitch)
    d = 1.3
    t = _t(d)
    w = noise(d, rng)
    rise = t / d  # the pitch climbs as the vessel fills: blend a low band into a higher one
    stream = (band(w, 900 * p, 600) * (1 - rise) + band(w, 1500 * p, 800) * rise) * env(d, 0.08, sustain=1,
                                                                                        release=0.25)
    glug = _events(d, rng, 12, _blub)
    return normalize(stream + glug * 0.4, 0.75)


def grind(rng, pitch=1.0):
    """A pestle in a mortar: a gritty scraping round and round."""
    p = _vary(rng, pitch)
    d = 1.2
    t = _t(d)
    turn = 0.5 + 0.5 * np.sin(2 * np.pi * 1.6 * t) ** 2
    grit = band(noise(d, rng), 2000 * p, 1200) * (1 + 0.8 * (rng.random(_n(d)) > 0.97))
    return normalize(grit * turn * env(d, 0.05, sustain=1, release=0.1), 0.7)


def snip(rng, pitch=1.0):
    """Shears or a herb knife cutting: two quick metal snips."""
    p = _vary(rng, pitch)
    d = 0.45
    out = np.zeros(_n(d))
    for start in (0.0, 0.2):
        s = high(noise(0.08, rng), 4000 * p) * exp_decay(0.08, 0.012) + ring([5200 * p], 0.08, [0.02], rng=rng) * 0.3
        i = int(start * RATE)
        out[i:i + len(s)] += s
    return normalize(out, 0.75)


def milk(rng, pitch=1.0):
    """Milk squirting into a pail: short ringing streams."""
    p = _vary(rng, pitch)
    d = 0.9
    out = np.zeros(_n(d))
    for k in range(3):
        s = band(noise(0.12, rng), 3000 * p, 1500) * env(0.12, 0.01, 0.06)
        s += ring([1500 * p * (1 + 0.1 * k)], 0.12, [0.05], rng=rng) * 0.15
        i = int(k * 0.28 * RATE)
        out[i:i + len(s)] += s
    return normalize(out, 0.7)


def harvest(rng, pitch=1.0):
    """Pulling a crop: a rustle of leaves and a soft pop of earth."""
    p = _vary(rng, pitch)
    d = 0.5
    rustle = band(noise(d, rng), 3500 * p, 2500) * env(d, 0.05, 0.25)
    return normalize(rustle + _thud(rng, d, 220, 0.04, 1.2) * np.roll(env(d, 0.005, 0.1), _n(0.18)), 0.75)


def craft_done(rng, pitch=1.0):
    """A short, bright chime when something is made."""
    return _jingle(rng, [0, 7, 12], 0.07, pitch, 659.3)


def skill_up(rng, pitch=1.0):
    """A skill level gained: a warm rising arpeggio."""
    return _jingle(rng, [0, 4, 7, 11, 14], 0.08, pitch, 440.0)


def moo(rng, pitch=1.0):
    """A cow's long, low call."""
    p = _vary(rng, pitch, 0.1)
    d = 1.4
    v = voice(d, rng, 105 * p, "u", rough=0.15, glide=0.15, breath=0.15) * env(d, 0.15, 0.9, release=0.3)
    v += 0.6 * voice(d, rng, 105 * p, "o", rough=0.15, glide=0.15) * np.linspace(0, 1, _n(d)) * env(d, 0.15, 0.9)
    return normalize(reverb(low(v, 2000), rng, 0.6, 0.15, 0.4), 0.8)


def baa(rng, pitch=1.0):
    """A sheep's (or goat's, higher) wavering bleat."""
    p = _vary(rng, pitch, 0.1)
    d = 0.8
    v = voice(d, rng, 230 * p, "e", rough=0.9, glide=-0.1, breath=0.25)
    return normalize(v * env(d, 0.04, 0.5, release=0.15), 0.8)


def cluck(rng, pitch=1.0):
    """A hen's busy clucks."""
    p = _vary(rng, pitch, 0.1)
    d = 0.9
    out = np.zeros(_n(d))
    for k in range(int(rng.integers(3, 6))):
        s = voice(0.07, rng, 420 * p * rng.uniform(0.9, 1.15), "a", rough=0.1, glide=0.3) * env(0.07, 0.004, 0.04)
        i = int((k * 0.16 + rng.uniform(0, 0.03)) * RATE)
        out[i:i + len(s)] += s[:len(out) - i]
    return normalize(out, 0.8)


def snort(rng, pitch=1.0):
    """A hog's snuffling grunts."""
    p = _vary(rng, pitch, 0.1)
    d = 0.7
    out = np.zeros(_n(d))
    for k in range(int(rng.integers(2, 4))):
        s = voice(0.14, rng, 95 * p, "rr", rough=0.8, glide=-0.2, breath=0.6) * env(0.14, 0.01, 0.08)
        i = int(k * 0.2 * RATE)
        out[i:i + len(s)] += s[:len(out) - i]
    return normalize(out, 0.8)


def amb_farm(rng, pitch=1.0):
    """A farmyard: a breeze, now and then a hen, a sheep or a cow far off."""
    s = AMBIENT_SECONDS + 0.5
    air = band(noise(s, rng), 600, 400) * swell(rng, s, 0.2, 0.7) * 0.25

    def animal(r):
        return low(r.choice([cluck, cluck, baa, moo, snort])(r, pitch=r.uniform(0.9, 1.1)), 2500) * r.uniform(0.1, 0.3)

    return _loop(air + _events(s, rng, 7, animal) + _events(s, rng, 6, _bird) * 0.6)


def amb_forge(rng, pitch=1.0):
    """A working smithy: the roaring hearth, a bellows now and then, and the anvil."""
    s = AMBIENT_SECONDS + 0.5
    hearth = low(noise(s, rng, "brown"), 300) * 0.5 * swell(rng, s, 0.4, 0.4)
    strikes = _events(s, rng, 10, lambda r: anvil(r, r.uniform(0.95, 1.05)) * r.uniform(0.2, 0.45))
    return _loop(hearth + strikes + _events(s, rng, 3, lambda r: bellows(r) * 0.3))


def amb_mine(rng, pitch=1.0):
    """Deep in a mine: a hollow drone, drips, and picks working far down the tunnels."""
    s = AMBIENT_SECONDS + 0.5
    drone = band(noise(s, rng, "brown"), 90, 50) * 0.6
    picks = _events(s, rng, 12, lambda r: reverb(low(pick_rock(r), 1500), r, 0.8, 0.5, 0.3) * r.uniform(0.08, 0.25))
    return _loop(drone + picks + _events(s, rng, 8, _drip))


WORK_SOUNDS = {
    "pick_rock": pick_rock, "rock_break": rock_break, "chop": chop, "dig": dig, "anvil": anvil,
    "quench": quench, "bellows": bellows, "saw": saw, "bubble": bubble, "pour": pour, "grind": grind,
    "snip": snip, "milk": milk, "harvest": harvest, "craft_done": craft_done, "skill_up": skill_up,
    "moo": moo, "baa": baa, "cluck": cluck, "snort": snort,
    "amb_farm": amb_farm, "amb_forge": amb_forge, "amb_mine": amb_mine,
}


# --------------------------------------------------------------------------- platformer

def jump(rng, pitch=1.0):
    """A quick springy rise, for a jump."""
    d = 0.2
    t = _t(d)
    f = np.geomspace(260 * pitch, 720 * pitch * rng.uniform(0.95, 1.05), len(t))
    return normalize(osc(f, shape="triangle") * np.exp(-t / 0.09) * np.minimum(1, t / 0.004), 0.6)


def stomp(rng, pitch=1.0):
    """Landing on a foe: a soft squash and a low thump."""
    d = 0.3
    t = _t(d)
    thump = osc(np.geomspace(190 * pitch, 60 * pitch, len(t))) * np.exp(-t / 0.07)
    squish = _sfx.bandpass(noise(d, rng, "pink"), 300, 1800) * np.exp(-t / 0.05) * 0.5
    return normalize(thump + squish, 0.8)


def bump(rng, pitch=1.0):
    """A head on a block: a hollow wooden knock."""
    d = 0.25
    k = ring([310 * pitch, 520 * pitch, 870 * pitch], d, [0.06, 0.04, 0.025], [1.0, 0.6, 0.3], rng)
    click = _sfx.highpass(noise(0.02, rng), 1500) * 0.4
    return normalize(k + place(d, (0.0, click)), 0.8)


def spring(rng, pitch=1.0):
    """A coiled spring let go: a wobbling boing."""
    d = 0.55
    t = _t(d)
    f = 180 * pitch * (1 + 1.4 * np.exp(-t / 0.12)) * (1 + 0.08 * np.sin(2 * np.pi * 14 * t) * np.exp(-t / 0.3))
    return normalize(osc(f) * np.exp(-t / 0.18) + osc(f * 2.01) * np.exp(-t / 0.1) * 0.3, 0.7)


def gem(rng, pitch=1.0):
    """A rare find: a bright rising arpeggio with a shimmer."""
    events = []
    for k, semis in enumerate((0, 4, 7, 12, 16)):
        f = 1320 * pitch * 2 ** (semis / 12)
        events.append((k * 0.055, ring([f, f * 2.0, f * 3.01], 0.5, [0.16, 0.08, 0.05], [1.0, 0.35, 0.15], rng)))
    return normalize(place(0.85, *events), 0.65)


PLATFORM_SOUNDS = {"jump": jump, "stomp": stomp, "bump": bump, "spring": spring, "gem": gem}


def card_flip(rng, pitch=1.0):
    """A playing card turned over: a short papery snap."""
    d = 0.12
    t = _t(d)
    snap = _sfx.bandpass(noise(d, rng), 1800 * pitch, 6000 * pitch) * np.exp(-t / 0.018)
    flick = _sfx.highpass(noise(d, rng, "pink"), 900) * np.exp(-((t - 0.03) / 0.015) ** 2) * 0.5
    return normalize(snap + flick, 0.6)


def card_slide(rng, pitch=1.0):
    """A card slid across felt and set down."""
    d = 0.26
    t = _t(d)
    swish = _sfx.bandpass(noise(d, rng, "pink"), 500 * pitch, 3500 * pitch) * np.sin(np.pi * np.clip(t / 0.18, 0, 1))
    tap = _sfx.bandpass(noise(0.03, rng), 1200, 5000) * 0.6
    return normalize(swish * 0.6 + place(d, (0.18, tap)), 0.55)


def shuffle(rng, pitch=1.0):
    """A riffle shuffle: a burst of card flicks that speeds up, then the deck squared."""
    events, at = [], 0.0
    for k in range(26):
        at += 0.028 * (1 - k / 40) * rng.uniform(0.8, 1.2)
        events.append((at, card_flip(rng, pitch * rng.uniform(0.9, 1.2)) * 0.5))
    events.append((at + 0.12, bump(rng, pitch * 1.6) * 0.5))
    return normalize(place(at + 0.4, *events), 0.6)


def piece_tap(rng, pitch=1.0):
    """A wooden piece set down on a board: a bright click with a short body."""
    d = 0.14
    k = ring([1200 * pitch, 2300 * pitch, 3900 * pitch], d, [0.02, 0.012, 0.008], [1.0, 0.5, 0.3], rng)
    click = _sfx.highpass(noise(0.01, rng), 3000) * 0.5
    return normalize(k + place(d, (0.0, click)), 0.7)


def dice_roll(rng, pitch=1.0):
    """Dice thrown on a table: a clatter of knocks that settles."""
    events, at = [], 0.0
    for k in range(9):
        at += rng.uniform(0.03, 0.09) * (1 + k * 0.15)
        events.append((at, piece_tap(rng, pitch * rng.uniform(0.8, 1.3)) * (1 - k / 11)))
    return normalize(place(at + 0.2, *events), 0.65)


def chips(rng, pitch=1.0):
    """Poker chips clinked onto a stack."""
    events = []
    for k in range(4):
        f = 2600 * pitch * rng.uniform(0.9, 1.1)
        events.append((k * 0.045 * rng.uniform(0.8, 1.2),
                       ring([f, f * 1.58, f * 2.4], 0.2, [0.03, 0.02, 0.012], [1.0, 0.5, 0.3], rng) * (1 - k * 0.15)))
    return normalize(place(0.35, *events), 0.6)


def match_chime(rng, pitch=1.0):
    """Three in a row: a bright two-note chime (raise pitch for each cascade)."""
    events = []
    for k, semis in enumerate((0, 7)):
        f = 880 * pitch * 2 ** (semis / 12)
        events.append((k * 0.06, ring([f, f * 2.0, f * 3.0], 0.35, [0.14, 0.07, 0.04], [1.0, 0.3, 0.12], rng)))
    return normalize(place(0.45, *events), 0.6)


TABLE_SOUNDS = {"card_flip": card_flip, "card_slide": card_slide, "shuffle": shuffle, "piece_tap": piece_tap,
                "dice_roll": dice_roll, "chips": chips, "match_chime": match_chime}


# --------------------------------------------------------------------------- companion pets

def bark(rng, pitch=1.0):
    """A dog's bark: one or two short, rough, falling woofs (pitch up for a small dog's yap)."""
    p = _vary(rng, pitch, 0.08)
    out = np.zeros(_n(0.7))
    for k in range(int(rng.integers(1, 3))):
        d = 0.16
        v = voice(d, rng, 260 * p, rng.choice(["a", "o"]), rough=0.75, glide=-0.35, breath=0.25)
        i = int(k * 0.26 * RATE)
        out[i:i + len(v)] += v * env(d, 0.008, 0.1, release=0.04)
    return normalize(reverb(high(out, 120), rng, 0.3, 0.2, 0.3), 0.85)


def whine(rng, pitch=1.0):
    """A dog's thin, rising-then-falling whine through the nose."""
    p = _vary(rng, pitch)
    d = 0.9
    t = _t(d)
    f0 = 900 * p * (1 + 0.25 * np.sin(np.pi * t / d))
    tone = osc(f0 * (1 + 0.012 * np.sin(2 * np.pi * 7 * t))) + 0.2 * osc(f0 * 2)
    return normalize(band(tone, 1200 * p, 900) * env(d, 0.08, 0.6, release=0.2), 0.6)


def meow(rng, pitch=1.0):
    """A cat's meow: an "ee-ow" glide from bright to round."""
    p = _vary(rng, pitch)
    d = 0.7
    t = _t(d)
    f0 = 520 * p * (1 + 0.35 * np.sin(np.pi * np.clip(t / 0.45, 0, 1)) - 0.2 * np.clip((t - 0.45) / 0.25, 0, 1))
    tone = osc(f0, shape="saw") * 0.5 + osc(f0) * 0.5
    bright = band(tone, 2400 * p, 1600) * np.clip(1 - t / 0.35, 0, 1)
    round_ = band(tone, 900 * p, 700) * np.clip(t / 0.3, 0, 1)
    return normalize((bright + round_) * env(d, 0.04, 0.45, release=0.15), 0.75)


def purr(rng, pitch=1.0):
    """A cat's purr: a low buzz pulsing in and out with each breath (it loops)."""
    d = 2.0
    t = _t(d)
    pulses = 0.5 + 0.5 * np.sign(np.sin(2 * np.pi * 26 * pitch * t))
    rumble = low(noise(d, rng), 180 * pitch) * pulses
    breath = 0.65 + 0.35 * np.sin(2 * np.pi * t / d) ** 2
    return normalize(rumble * breath, 0.55)


def chirp(rng, pitch=1.0):
    """A small bird's chirps: quick rising whistles."""
    d = 0.6
    out = np.zeros(_n(d))
    for k in range(int(rng.integers(2, 5))):
        s = rng.uniform(0.04, 0.08)
        sweep = np.geomspace(rng.uniform(2600, 3400) * pitch, rng.uniform(4200, 5600) * pitch, _n(s))
        c = osc(sweep) * np.sin(np.pi * np.linspace(0, 1, _n(s)))
        i = int(k * rng.uniform(0.09, 0.14) * RATE)
        out[i:i + len(c)] += c
    return normalize(out, 0.6)


def squawk(rng, pitch=1.0):
    """A parrot's harsh squawk."""
    p = _vary(rng, pitch)
    d = 0.45
    t = _t(d)
    f0 = 700 * p * (1 - 0.2 * t / d)
    tone = osc(f0, shape="saw") * 0.6 + band(noise(d, rng), 2000 * p, 1500) * 0.5
    return normalize(drive(band(tone, 1600 * p, 1800), 1.6) * env(d, 0.01, 0.3, release=0.08), 0.8)


PET_SOUNDS = {"bark": bark, "whine": whine, "meow": meow, "purr": purr, "chirp": chirp, "squawk": squawk}


# --------------------------------------------------------------------------- sports

def ball_bounce(rng, pitch=1.0):
    """An inflated ball on a hard court: a hollow, ringing boing with a slap at the front."""
    p = _vary(rng, pitch)
    d = 0.35
    t = _t(d)
    body = osc(np.geomspace(240 * p, 180 * p, len(t))) * np.exp(-t / 0.05)
    shell = ring([620 * p, 1130 * p], d, [0.03, 0.02], [0.4, 0.2], rng)
    slap = _sfx.bandpass(noise(0.02, rng), 800, 4000) * 0.6
    return normalize(body + shell + place(d, (0.0, slap)), 0.85)


def ball_kick(rng, pitch=1.0):
    """A boot meeting a football: a deep, dull thump and a puff of air."""
    p = _vary(rng, pitch)
    d = 0.3
    t = _t(d)
    thump = osc(np.geomspace(150 * p, 70 * p, len(t))) * np.exp(-t / 0.045)
    puff = low(noise(d, rng, "pink"), 1400) * np.exp(-t / 0.03) * 0.7
    return normalize(thump + puff, 0.9)


def bat_crack(rng, pitch=1.0):
    """A wooden bat hitting the ball square: a sharp, bright crack with a woody ring."""
    p = _vary(rng, pitch)
    d = 0.4
    t = _t(d)
    crack = _sfx.bandpass(noise(d, rng), 1500 * p, 7000 * p) * np.exp(-t / 0.012)
    wood = ring([480 * p, 1220 * p, 2050 * p], d, [0.05, 0.03, 0.02], [0.6, 0.4, 0.25], rng)
    return normalize(reverb(crack + wood * 0.5, rng, 0.25, 0.25, 0.2), 0.9)


def racket_hit(rng, pitch=1.0):
    """A ball off a racket's strings: a tight pock with a twang."""
    p = _vary(rng, pitch)
    d = 0.25
    t = _t(d)
    pock = osc(np.geomspace(900 * p, 500 * p, len(t))) * np.exp(-t / 0.012)
    twang = osc(1600 * p * (1 + 0.01 * np.sin(2 * np.pi * 30 * t))) * np.exp(-t / 0.04) * 0.25
    return normalize(pock + twang + place(d, (0.0, _sfx.highpass(noise(0.008, rng), 3000) * 0.4)), 0.8)


def puck_hit(rng, pitch=1.0):
    """A stick slapping a puck on ice: a hard clack and the hiss of the slide."""
    p = _vary(rng, pitch)
    d = 0.6
    t = _t(d)
    clack = _sfx.bandpass(noise(d, rng), 1200 * p, 6000 * p) * np.exp(-t / 0.008)
    knock = ring([700 * p, 1900 * p], d, [0.02, 0.015], [0.5, 0.3], rng)
    slide = high(noise(d, rng), 4000) * np.exp(-t / 0.25) * 0.15
    return normalize(clack + knock + slide, 0.9)


def whistle(rng, pitch=1.0):
    """A referee's pea whistle: a shrill, warbling blast."""
    p = _vary(rng, pitch, 0.03)
    d = rng.uniform(0.45, 0.7)
    t = _t(d)
    trill = 1 + 0.06 * np.sign(np.sin(2 * np.pi * 38 * t))
    tone = osc(3100 * p * trill) + 0.15 * osc(6200 * p * trill)
    breath = high(noise(d, rng), 5000) * 0.12
    return normalize((tone + breath) * env(d, 0.01, d - 0.08, release=0.06), 0.7)


def net_swish(rng, pitch=1.0):
    """A ball dropping clean through a net: a soft, quick rustle."""
    d = 0.4
    t = _t(d)
    rustle = _sfx.bandpass(noise(d, rng), 2500 * pitch, 9000 * pitch) * np.sin(np.pi * np.clip(t / 0.3, 0, 1)) ** 2
    return normalize(rustle * (1 + 0.3 * np.sin(2 * np.pi * 25 * t)), 0.6)


def weights_clank(rng, pitch=1.0):
    """Iron plates set down on a rack: a heavy clank and a ringing rattle."""
    p = _vary(rng, pitch)
    d = 0.7
    out = ring([310 * p, 760 * p, 1470 * p, 2390 * p], d, [0.25, 0.15, 0.08, 0.05], [1.0, 0.6, 0.4, 0.2], rng)
    rattle = place(d, (0.06, ring([420 * p, 1010 * p], 0.4, [0.1, 0.05], [0.4, 0.2], rng)))
    out = out[:len(rattle)] + rattle[:len(out)]
    thud = osc(np.geomspace(110 * p, 60 * p, len(out))) * np.exp(-np.arange(len(out)) / RATE / 0.05)
    return normalize(out + thud, 0.85)


def amb_crowd(rng, pitch=1.0):
    """A crowd at a match: a steady roar of voices, rising in cheers now and then, and claps."""
    s = AMBIENT_SECONDS + 0.5
    murmur = band(noise(s, rng, "pink"), 700, 500) * (0.5 + 0.3 * swell(rng, s, 0.3, 0.6))
    cheer_env = np.zeros(_n(s))
    for _ in range(3):
        i, w = int(rng.uniform(0, s - 2.5) * RATE), _n(rng.uniform(1.5, 2.5))
        cheer_env[i:i + w] += np.sin(np.pi * np.linspace(0, 1, w)) ** 2
    cheers = band(noise(s, rng, "pink"), 1100, 700) * cheer_env * 0.8
    claps = _events(s, rng, 60, lambda r: _sfx.bandpass(noise(0.015, r), 1000, 5000) * r.uniform(0.05, 0.15))
    return _loop(murmur + cheers + claps)


SPORT_SOUNDS = {"ball_bounce": ball_bounce, "ball_kick": ball_kick, "bat_crack": bat_crack,
                "racket_hit": racket_hit, "puck_hit": puck_hit, "whistle": whistle, "net_swish": net_swish,
                "weights_clank": weights_clank, "amb_crowd": amb_crowd}


# --------------------------------------------------------------------------- far futures: rays, plasma, slime

def laser(rng, pitch=1.0):
    """A quick ray: a bright note falling fast."""
    p = _vary(rng, pitch)
    d = 0.28
    t = _t(d)
    f = 260 * p + 2400 * p * np.exp(-t / 0.035)
    x = (osc(f, shape="saw") * 0.5 + osc(f * 1.5) * 0.4) * np.exp(-t / 0.07)
    return normalize(low(x, 6500) + high(noise(d, rng), 5000) * np.exp(-t / 0.012) * 0.4, 0.8)


def plasma_bolt(rng, pitch=1.0):
    """A ball of plasma let go: a thump, and a fizz going after it."""
    p = _vary(rng, pitch)
    d = 0.55
    t = _t(d)
    body = osc(np.geomspace(520 * p, 90 * p, len(t)), shape="triangle") * np.exp(-t / 0.13)
    buzz = osc(180 * p + 60 * p * np.sin(2 * np.pi * 34 * t), shape="saw") * np.exp(-t / 0.1) * 0.35
    fizz = band(noise(d, rng), 3200 * p, 1800) * np.exp(-t / 0.16) * 0.7
    return normalize(reverb(low(body + buzz, 3000) + fizz, rng, 0.25, 0.15, 0.25), 0.85)


def energy_blade(rng, pitch=1.0):
    """A blade of light going past, and through."""
    p = _vary(rng, pitch)
    d = 0.42
    t = _t(d)
    pass_by = np.exp(-((t - 0.12) / 0.07) ** 2)
    hum = (osc(118 * p * (1 + 0.35 * pass_by), shape="saw") + osc(121 * p * (1 + 0.35 * pass_by), shape="saw")) * 0.4
    cut = high(noise(d, rng), 2600) * np.exp(-np.clip(t - 0.15, 0, None) / 0.06) * (t > 0.15) * 0.7
    return normalize(low(hum, 1800) * (0.2 + pass_by) * np.clip((d - t) / 0.1, 0, 1) + cut, 0.8)


def ray(rng, pitch=1.0):
    """A sweeping beam: it whines, holds and lets go."""
    p = _vary(rng, pitch, 0.03)
    d = 0.7
    t = _t(d)
    f = 640 * p * (1 + 0.25 * np.clip(t / 0.12, 0, 1)) * (1 + 0.012 * np.sin(2 * np.pi * 27 * t))
    x = osc(f, shape="square") * 0.25 + osc(f * 2.01) * 0.3 + osc(f / 4, shape="saw") * 0.3
    shape = np.clip(t / 0.03, 0, 1) * np.clip((d - t) / 0.3, 0, 1) ** 1.5
    sear = high(noise(d, rng), 4200) * 0.18
    return normalize(reverb((low(x, 5200) + sear) * shape, rng, 0.35, 0.2, 0.3), 0.8)


def arc_weld(rng, pitch=1.0):
    """A torch: crackling electricity."""
    d = 0.4
    x = np.zeros(_n(d))
    for _ in range(26):
        i = int(rng.uniform(0, d - 0.03) * RATE)
        n = _n(rng.uniform(0.004, 0.02))
        x[i:i + n] += noise(n / RATE, rng)[:n] * rng.uniform(0.3, 1.0)
    buzz = osc(100 * pitch, d, "saw") * 0.18
    return normalize((high(x, 1500) + low(buzz, 1200)) * env(d, 0.01, None, 1.0, 0.1), 0.6)


def acid_spit(rng, pitch=1.0):
    """Something wet, thrown hard."""
    p = _vary(rng, pitch, 0.1)
    d = 0.42
    t = _t(d)
    throat = osc(np.geomspace(330 * p, 120 * p, len(t)), shape="saw") * np.exp(-t / 0.05) * 0.5
    wet = band(noise(d, rng), 1500 * p, 900) * np.exp(-((t - 0.05) / 0.045) ** 2)
    hiss = high(noise(d, rng), 4500) * np.exp(-np.clip(t - 0.06, 0, None) / 0.12) * (t > 0.06) * 0.35
    return normalize((low(throat, 1600) + wet + hiss) * np.clip((d - t) / 0.08, 0, 1), 0.8)


def splatter(rng, pitch=1.0):
    """Flesh giving way: something bursts, and what was in it lands."""
    p = _vary(rng, pitch, 0.1)
    d = 0.8
    t = _t(d)
    burst = low(noise(d, rng, "pink"), 900 * p) * np.exp(-t / 0.07) * 1.3
    x = burst + osc(np.geomspace(160 * p, 50 * p, len(t))) * np.exp(-t / 0.06) * 0.6
    for _ in range(9):
        i = int(rng.uniform(0.05, d - 0.12) * RATE)
        f = rng.uniform(300, 900) * p
        drop = osc(np.geomspace(f, f * rng.uniform(1.5, 2.6), _n(0.05))) * env(0.05, 0.005, 0.03, 0.0)
        x[i:i + len(drop)] += drop * rng.uniform(0.1, 0.35)
    return normalize(x, 0.85)


def warp_in(rng, pitch=1.0):
    """Something arrives from nowhere: a rush drawn in, a note, and still air."""
    p = _vary(rng, pitch, 0.03)
    d = 1.1
    t = _t(d)
    rise = np.clip(t / 0.5, 0, 1) ** 3 * (t < 0.5) + (t >= 0.5) * np.exp(-(t - 0.5) / 0.16)
    rush = band(noise(d, rng), 1800 * p, 1500) * rise * 0.7
    f = p * np.where(t < 0.5, 220 + 660 * (t / 0.5) ** 2, 880)
    note = (osc(f) * 0.5 + osc(f * 1.5) * 0.3) * rise
    return normalize(reverb(rush + note, rng, 0.6, 0.35, 0.7), 0.8)


def burrow(rng, pitch=1.0):
    """Claws, going down through earth."""
    p = _vary(rng, pitch, 0.08)
    d = 0.9
    t = _t(d)
    earth = low(noise(d, rng, "brown"), 420 * p) * env(d, 0.05, None, 1.0, 0.35)
    x = earth * 1.2
    for k in range(7):
        i = int((0.04 + k * 0.11 + rng.uniform(0, 0.03)) * RATE)
        dig = _sfx.bandpass(noise(0.09, rng), 300 * p, 1800 * p) * env(0.09, 0.01, 0.05, 0.0)
        n = min(len(dig), len(x) - i)
        x[i:i + n] += dig[:n] * (1 - k * 0.1)
    return normalize(x * np.clip((d - t) / 0.2, 0, 1), 0.8)


FUTURE_SOUNDS = {"laser": laser, "plasma_bolt": plasma_bolt, "energy_blade": energy_blade, "ray": ray,
                 "arc_weld": arc_weld, "acid_spit": acid_spit, "splatter": splatter, "warp_in": warp_in, "burrow": burrow}


# --------------------------------------------------------------------------- trains

def chuff(rng, pitch=1.0):
    """One beat of a steam engine's exhaust: a soft hard-edged puff up the chimney."""
    p = _vary(rng, pitch, 0.03)
    d = 0.34
    t = _t(d)
    puff = np.clip(t / 0.012, 0, 1) * np.exp(-t / 0.075)
    air = _sfx.bandpass(noise(d, rng, "pink"), 220 * p, 1900 * p) * puff
    thump = osc(np.geomspace(120 * p, 58 * p, len(t))) * np.exp(-t / 0.05) * 0.5
    return normalize(air * 1.6 + thump, 0.85)


def steam_whistle(rng, pitch=1.0):
    """A steam engine's whistle: a chord that breathes in, wavers and falls away."""
    p = _vary(rng, pitch, 0.02)
    d = 1.7
    t = _t(d)
    shape = np.clip(t / 0.09, 0, 1) * np.clip((d - 0.12 - t) / 0.35, 0, 1)
    bend = 1 - 0.05 * np.exp(-t / 0.06) - 0.03 * np.clip((t - d + 0.5) / 0.4, 0, 1)
    waver = 1 + 0.004 * np.sin(2 * np.pi * 6 * t)
    chord = sum(osc(f * p * bend * waver) * a + osc(2 * f * p * bend * waver) * a * 0.22
                for f, a in ((523, 1.0), (622, 0.8), (784, 0.7), (932, 0.35)))
    breath = _sfx.bandpass(noise(d, rng), 900 * p, 5200 * p) * 0.55
    return normalize(reverb((chord * 0.5 + breath) * shape, rng, 0.5, 0.25, 0.5), 0.85)


def diesel_horn(rng, pitch=1.0):
    """A diesel's two-tone horn, high and then low."""
    p = _vary(rng, pitch, 0.02)
    d = 1.5
    t = _t(d)
    low = t > 0.62
    f = np.where(low, 311.0, 370.0) * p
    shape = np.clip(t / 0.03, 0, 1) * np.clip((d - 0.05 - t) / 0.12, 0, 1) * np.clip(np.abs(t - 0.62) / 0.03, 0.15, 1)
    x = osc(f, shape="saw") * 0.6 + osc(f * 1.26, shape="saw") * 0.4
    return normalize(reverb(_sfx.lowpass(x, 2600) * shape, rng, 0.4, 0.2, 0.5), 0.8)


def rail_joint(rng, pitch=1.0):
    """A bogie over a rail joint: clickety-clack."""
    p = _vary(rng, pitch, 0.05)

    def clack(k):
        c = ring([190 * p * k, 420 * p * k, 980 * p * k, 1720 * p * k], 0.16, [0.05, 0.035, 0.02, 0.012],
                 [1.0, 0.7, 0.35, 0.2], rng)
        return c + _sfx.lowpass(noise(0.16, rng), 1400) * np.exp(-_t(0.16) / 0.012) * 0.6
    return normalize(place(0.36, (0.0, clack(1.0)), (0.115, clack(0.94) * 0.85)), 0.8)


def coupling(rng, pitch=1.0):
    """Buffers meeting and a coupling dropped over its hook: a heavy clank, and an echo down the wagons."""
    p = _vary(rng, pitch)
    d = 0.8
    clank = ring([165 * p, 412 * p, 905 * p, 1610 * p, 2730 * p], 0.6, [0.18, 0.13, 0.08, 0.05, 0.03],
                 [1.0, 0.8, 0.5, 0.35, 0.2], rng)
    link = ring([720 * p, 1540 * p, 2480 * p], 0.3, [0.07, 0.05, 0.03], [0.5, 0.35, 0.2], rng)
    return normalize(place(d, (0.0, clank), (0.13, clank * 0.35), (0.3, link)), 0.85)


def rail_squeal(rng, pitch=1.0):
    """Brake blocks on steel tyres: a thin, dying squeal over a grind."""
    p = _vary(rng, pitch)
    d = 1.3
    t = _t(d)
    f = (1850 - 260 * t / d) * p * (1 + 0.012 * np.sin(2 * np.pi * 7 * t))
    shape = np.sin(np.pi * np.clip(t / d, 0, 1)) ** 0.7
    grind = _sfx.bandpass(noise(d, rng), 300 * p, 1500 * p) * 0.5
    return normalize((osc(f) * 0.5 + osc(f * 1.51) * 0.2 + grind) * shape, 0.6)


def steam_hiss(rng, pitch=1.0):
    """Steam let go from the cylinders."""
    d = 1.4
    t = _t(d)
    x = _sfx.highpass(noise(d, rng), 1400 * pitch) * np.clip(t / 0.05, 0, 1) * np.exp(-t / 0.5)
    return normalize(x, 0.55)


def crossing_bell(rng, pitch=1.0):
    """A level crossing's gong: ding, ding, ding, ding."""
    def ding(k):
        return ring([1175 * pitch * k, 2790 * pitch * k, 4310 * pitch * k], 0.45, [0.22, 0.10, 0.05], [1.0, 0.45, 0.2],
                    rng)
    return normalize(place(2.0, *((0.5 * k, ding(1.0 if k % 2 == 0 else 0.985)) for k in range(4))), 0.7)


def shovel_coal(rng, pitch=1.0):
    """A shovelful of coal: a scrape, a swing, and a rattle into the fire."""
    p = _vary(rng, pitch)
    scrape = _sfx.bandpass(noise(0.3, rng), 900 * p, 4200 * p) * np.sin(np.pi * np.linspace(0, 1, _n(0.3))) ** 2
    lumps = [(0.42 + rng.uniform(0, 0.22),
              ring([rng.uniform(300, 900) * p], 0.08, [0.02], [rng.uniform(0.2, 0.7)],
                                               rng)) for _ in range(12)]
    return normalize(place(0.8, (0.0, scrape * 0.7), *lumps), 0.7)


TRAIN_SOUNDS = {"chuff": chuff, "steam_whistle": steam_whistle, "diesel_horn": diesel_horn, "rail_joint": rail_joint,
                "coupling": coupling, "rail_squeal": rail_squeal, "steam_hiss": steam_hiss,
                "crossing_bell": crossing_bell, "shovel_coal": shovel_coal}


SOUNDS = {
    "sword_swing": sword_swing, "sword_hit": sword_hit, "blunt_hit": blunt_hit, "flesh_hit": flesh_hit,
    "shield_block": shield_block, "bow_shot": bow_shot, "arrow_hit": arrow_hit, "trap_spikes": trap_spikes,
    "footstep_stone": footstep_stone, "footstep_wood": footstep_wood, "footstep_grass": footstep_grass,
    "footstep_gravel": footstep_gravel, "footstep_water": footstep_water,
    "door_creak": door_creak, "door_slam": door_slam, "gate_rattle": gate_rattle, "chest_open": chest_open,
    "lever": lever, "coin": coin, "pickup": pickup, "potion_drink": potion_drink, "equip": equip,
    "page_turn": page_turn, "spell_cast": spell_cast, "magic_bolt": magic_bolt, "fireball": fireball, "heal": heal,
    "curse": curse, "magic_explosion": magic_explosion, "shield_up": shield_up, "shield_hit": shield_hit,
    "shield_down": shield_down, "ward_cast": ward_cast, "ward_hit": ward_hit,
    "ward_break": ward_break, "growl": growl, "roar": roar, "howl": howl, "hiss": hiss,
    "rattle": rattle, "squeak": squeak, "squelch": squelch, "buzz": buzz, "grunt": grunt, "bellow": bellow,
    "screech": screech, "honk": honk, "hurt": hurt,
    "death_cry": death_cry, "level_up": level_up, "quest_complete": quest_complete, "discovery": discovery,
    "fail": fail, "amb_dungeon": amb_dungeon, "amb_cave": amb_cave, "amb_forest": amb_forest,
    "amb_night": amb_night, "amb_rain": amb_rain, "amb_rain_roof": amb_rain_roof, "amb_wind": amb_wind,
    "amb_river": amb_river, "thunder": thunder, "thunder_far": thunder_far,
    "amb_tavern": amb_tavern, "amb_fire": amb_fire, "amb_battle": amb_battle,
    **WORK_SOUNDS, **PLATFORM_SOUNDS, **TABLE_SOUNDS, **PET_SOUNDS, **SPORT_SOUNDS, **FUTURE_SOUNDS,
    **TRAIN_SOUNDS,
}
LOOPING = {name for name in SOUNDS if name.startswith("amb_")}

# reached through sfx.make like the battle sounds
_sfx.SOUNDS.update(SOUNDS)
_sfx.LOOPING |= LOOPING

# the backrooms' sounds are built on these, and are added there (again: whichever is imported first)
importlib.import_module(".backrooms.sounds", __package__)
