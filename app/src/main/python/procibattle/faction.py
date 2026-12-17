"""Faction generator: one seed -> a complete, consistent side for an RTS.

A faction ties every other generator together: a name and commanders
(names), colours and camouflage (atlas), an emblem and flag (emblems), a
doctrine that shapes its roster and unit stats, named units and buildings
with their model seeds (units, buildings), a UI theme (ui), a voice pitch
for unit acknowledgements (sfx) and a musical identity (music).

    f = faction.generate(7)
    print(f.name, f.doctrine["name"], [u["name"] for u in f.roster])
    faction.export(f, "assets/factions")       # everything into one folder

generate() needs nothing but the standard library; export() needs numpy.

Stats are a starting point for balancing, not a finished balance: every
doctrine trades something away for what it gains (the product of its stat
multipliers stays close to 1).
"""

import json
import os
import random

from . import atlas, units
from .names import STYLES as NAME_STYLES, Names

# Base stats per unit. speed in m/s, range in map cells (4 m), cost in credits,
# build time in seconds, damage per shot, reload in seconds.
BASE_STATS = {
    ("tank", "light"): dict(hp=320, armour="medium", speed=7.5, damage=30, reload=1.6, range=6, cost=450, build=9),
    ("tank", "medium"): dict(hp=520, armour="heavy", speed=5.5, damage=55, reload=2.2, range=7, cost=750, build=13),
    ("tank", "heavy"): dict(hp=900, armour="heavy", speed=4.0, damage=95, reload=3.0, range=7, cost=1250, build=19),
    ("tank", "artillery"): dict(hp=340, armour="light", speed=4.0, damage=130, reload=5.0, range=15, cost=1050,
                                build=17),
    ("tank", "apc"): dict(hp=420, armour="medium", speed=6.5, damage=12, reload=0.4, range=5, cost=520, build=10,
                          carries=6),
    ("plane", "fighter"): dict(hp=260, armour="light", speed=24.0, damage=40, reload=1.2, range=8, cost=1000,
                               build=15, air=True),
    ("plane", "prop"): dict(hp=210, armour="light", speed=16.0, damage=22, reload=0.6, range=6, cost=600, build=10,
                            air=True),
    ("plane", "bomber"): dict(hp=520, armour="medium", speed=12.0, damage=220, reload=8.0, range=2, cost=1650,
                              build=23, air=True),
    ("boat", "patrol"): dict(hp=320, armour="light", speed=10.0, damage=28, reload=1.0, range=7, cost=600, build=10,
                             naval=True),
    ("boat", "destroyer"): dict(hp=1150, armour="heavy", speed=6.5, damage=85, reload=2.6, range=13, cost=1850,
                                build=26, naval=True),
    ("boat", "landing"): dict(hp=520, armour="medium", speed=6.5, damage=0, reload=0, range=0, cost=700, build=12,
                              naval=True, carries=4),
    ("boat", "submarine"): dict(hp=460, armour="medium", speed=6.0, damage=160, reload=6.0, range=9, cost=1350,
                                build=21, naval=True, stealth=True),
    ("soldier", "rifle"): dict(hp=60, armour="none", speed=2.6, damage=8, reload=0.9, range=5, cost=100, build=3),
    ("soldier", "rocket"): dict(hp=55, armour="none", speed=2.3, damage=45, reload=3.5, range=6, cost=260, build=5),
    ("soldier", "mg"): dict(hp=75, armour="none", speed=2.2, damage=6, reload=0.25, range=6, cost=190, build=4),
    ("soldier", "sniper"): dict(hp=45, armour="none", speed=2.5, damage=60, reload=4.0, range=11, cost=320, build=6),
    ("soldier", "officer"): dict(hp=85, armour="none", speed=2.7, damage=6, reload=1.0, range=5, cost=380, build=7,
                                 aura=True),
}
BRANCH = {"tank": "armour", "plane": "air", "boat": "navy", "soldier": "infantry"}

# Each doctrine's multipliers multiply to about 1: a gain is paid for elsewhere.
DOCTRINES = [
    {"name": "Iron Wall", "summary": "Thick armour and stubborn defence, slow to move.",
     "mult": {"hp": 1.18, "speed": 0.88, "cost": 1.0, "damage": 0.97}, "building_hp": 1.25, "music_tempo": -8},
    {"name": "Lightning War", "summary": "Fast strikes that hit before the enemy can react.",
     "mult": {"hp": 0.9, "speed": 1.16, "damage": 1.0, "cost": 0.98}, "building_hp": 0.95, "music_tempo": 10},
    {"name": "Precision Fire", "summary": "Long range and accurate guns, fragile up close.",
     "mult": {"range": 1.15, "damage": 1.06, "hp": 0.86, "cost": 1.04}, "building_hp": 1.0, "music_tempo": 0},
    {"name": "Human Wave", "summary": "Cheap, plentiful units that win by numbers.",
     "mult": {"cost": 0.82, "build": 0.85, "hp": 0.88, "damage": 0.92}, "building_hp": 0.95, "music_tempo": 6},
    {"name": "Combined Arms", "summary": "No weakness and no great strength: a balanced force.",
     "mult": {}, "building_hp": 1.0, "music_tempo": 0},
    {"name": "Shock Assault", "summary": "Hits hard and fast, but its guns are slow to reload.",
     "mult": {"damage": 1.2, "reload": 1.12, "hp": 0.94, "cost": 1.02}, "building_hp": 1.0, "music_tempo": 8},
]

MOTTOS = ["Steel before surrender", "We hold the line", "First in, last out", "Strength through unity",
          "Ever forward", "Fear no storm", "By fire and iron", "None shall pass", "Swift and silent",
          "Glory to the bold", "From the ashes, victory", "The sky is ours", "Duty without end",
          "Stand together", "No ground given", "Victory or nothing"]

NAME_STYLE_MUSIC = {  # naming style -> preferred scales
    "hard": ["phrygian", "harmonic"], "flowing": ["dorian", "minor"], "clipped": ["minor", "dorian"],
    "grand": ["harmonic", "minor", "mixolydian"], "frost": ["dorian", "phrygian"],
}

UI_STYLES = ["steel", "steel", "brass", "light"]


class Faction:
    def __init__(self, data):
        self.data = data
        self.__dict__.update(data)

    def to_json(self):
        return json.dumps(self.data, indent=1)


def _stats(kind, variant, mult, branch_bias):
    base = dict(BASE_STATS[(kind, variant)])
    m = dict(mult)
    # the faction's favoured branches are a little cheaper, the neglected ones dearer
    bias = branch_bias[BRANCH[kind]]
    m["cost"] = m.get("cost", 1.0) * (1.0 - (bias - 1.0) * 0.25)
    out = {}
    for k, v in base.items():
        if isinstance(v, bool) or isinstance(v, str):
            out[k] = v
        elif k == "carries":
            out[k] = v
        else:
            f = m.get(k, 1.0)
            val = v * f
            out[k] = int(round(val / 10.0) * 10) if k in ("hp", "cost") else round(val, 2)
    out["dps"] = round(out["damage"] / out["reload"], 1) if out.get("reload") else 0.0
    return out


def generate(seed=0, primary=None, name_style=None, scheme=None):
    """Generate a faction (no numpy needed). primary: team name or #rrggbb."""
    r = random.Random(f"faction-{seed}")
    name_style = name_style or r.choice(sorted(NAME_STYLES))
    names = Names(f"faction-{seed}", name_style)
    if primary is None:
        # bright enough to read as a team colour on a dark unit
        primary = r.choice([t for t, c in atlas.TEAMS.items() if t != "white" and 160 < sum(c) < 600])
    rgb = atlas.parse_colour(primary)
    scheme = scheme or r.choice(["woodland", "woodland", "desert", "arctic", "urban"])
    doctrine = dict(r.choice(DOCTRINES))

    # branch emphasis: one favoured, one neglected
    branches = ["armour", "air", "navy", "infantry"]
    r.shuffle(branches)
    bias = {b: 1.0 for b in branches}
    bias[branches[0]] = 1.3
    bias[branches[1]] = 1.1
    bias[branches[3]] = 0.75

    # roster: favoured branches keep more of their variants
    roster = []
    chosen = []
    for kind, (_, variants) in units.UNITS.items():
        b = bias[BRANCH[kind]]
        keep = max(2, min(len(variants), round(len(variants) * (0.55 + 0.35 * b))))
        first = variants[:1]  # every faction keeps the basic variant
        rest = variants[1:]
        r.shuffle(rest)
        picked = first + sorted(rest[:keep - 1], key=variants.index)
        chosen += [(kind, v) for v in picked]
    unit_names = names.roster(chosen)
    for (kind, variant), uname in zip(chosen, unit_names):
        roster.append({
            "kind": kind, "variant": variant, "name": uname, "role": names.unit_role(variant),
            "model_seed": r.randrange(1000), "stats": _stats(kind, variant, doctrine["mult"], bias),
            "hotkey": None,
        })
    used = set()
    for u in roster:  # hotkeys: first free letter of the unit's name
        for ch in (u["name"].split()[-1] + u["variant"] + "QWERTYUIOPASDFGHJKLZXCVBNM").upper():
            if ch.isalpha() and ch not in used:
                used.add(ch)
                u["hotkey"] = ch
                break

    from .buildings import BUILDINGS
    building_names = names.roster([("building", b) for b in BUILDINGS])
    structures = []
    for (b, (_, footprint)), bname in zip(BUILDINGS.items(), building_names):
        structures.append({"type": b, "name": bname.split(" ", 1)[-1] if r.random() < 0.5 else bname,
                           "footprint": list(footprint), "model_seed": r.randrange(1000),
                           "hp": int(round(250 * footprint[0] * footprint[1] ** 0.5 * doctrine["building_hp"], -1)),
                           "cost": int(round(150 * footprint[0] * footprint[1] + 200, -1))})

    music_scale = r.choice(NAME_STYLE_MUSIC[name_style])
    data = {
        "seed": seed, "name": names.faction(), "short_name": None, "motto": r.choice(MOTTOS),
        "name_style": name_style, "commanders": [names.commander() for _ in range(3)],
        "homeland": names.place(), "capital": names.place(),
        "colour": "#%02x%02x%02x" % tuple(rgb), "colour_rgb": list(rgb), "camo_scheme": scheme,
        "naval_scheme": "navy", "emblem_seed": r.randrange(10000),
        "doctrine": {"name": doctrine["name"], "summary": doctrine["summary"], "multipliers": doctrine["mult"],
                     "building_hp": doctrine["building_hp"]},
        "branch_bias": bias, "roster": roster, "buildings": structures,
        "ui_style": r.choice(UI_STYLES),
        "voice_pitch": round(r.uniform(0.82, 1.22), 2),
        "music": {"seed": r.randrange(10000), "scale": music_scale, "key": r.choice(
            ["C", "D", "E", "F", "G", "A", "B", "C#", "F#", "A#"]),
            "tempo": max(84, min(132, r.choice([96, 104, 112, 120]) + doctrine["music_tempo"]))},
    }
    words = [w for w in data["name"].replace("The ", "").split() if w[:1].isupper()]
    data["short_name"] = "".join(w[0] for w in words)[:4] if len(words) > 1 else words[0][:4].upper()
    data["roster_cost"] = sum(u["stats"]["cost"] for u in roster)
    return Faction(data)


def export(f, folder, tile=64, models=True, audio=True, ui_kit=True):
    """Write a faction's assets into folder/<short_name>_<seed>/:

    faction.json, emblem.png, flag.png, atlas (+ damaged), ui/ kit, portraits/
    and icons/ per unit and building, models/ (.glb), sfx/ voice lines and
    music/ (layers, stingers, MIDI). Returns the output folder."""
    from . import emblems, pngio, ui

    out = os.path.join(folder, f"{f.short_name}_{f.seed}".replace(" ", ""))
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "faction.json"), "w") as fh:
        fh.write(f.to_json())

    em, spec = emblems.emblem(f.emblem_seed, tuple(f.colour_rgb), 256)
    pngio.write_png(os.path.join(out, "emblem.png"), em)
    fl, _ = emblems.flag(f.emblem_seed, tuple(f.colour_rgb), 300, spec=spec)
    pngio.write_png(os.path.join(out, "flag.png"), fl)

    from . import damage, texgen
    at = texgen.atlas_image(f.camo_scheme, f.colour, tile)
    pngio.write_png(os.path.join(out, "atlas.png"), at)
    pngio.write_png(os.path.join(out, "atlas_damaged.png"), damage.damaged_atlas(at, 0.65))
    naval = texgen.atlas_image(f.naval_scheme, f.colour, tile)
    pngio.write_png(os.path.join(out, "atlas_naval.png"), naval)

    th = ui.theme(f.colour, f.ui_style)
    if ui_kit:
        ui.save_kit(os.path.join(out, "ui"), th, f.seed)

    if models:
        from . import buildings, mesh
        for sub in ("models", "portraits", "icons"):
            os.makedirs(os.path.join(out, sub), exist_ok=True)
        small_em = em[::4, ::4]
        png_land, png_naval = pngio.encode_png(at), pngio.encode_png(naval)
        for u in f.roster:
            model = units.build(u["kind"], u["variant"], u["model_seed"])
            tex, img = (png_naval, naval) if u["kind"] == "boat" else (png_land, at)
            stem = f"{u['kind']}_{u['variant']}"
            model.meta.update({"faction": f.name, "unit_name": u["name"], "stats": u["stats"]})
            mesh.export_glb(model, os.path.join(out, "models", f"{stem}.glb"), texture_png=tex)
            mesh.export_meta(model, os.path.join(out, "models", f"{stem}.json"))
            pngio.write_png(os.path.join(out, "portraits", f"{stem}.png"), ui.portrait(model, img, 96, th))
            for state in ("normal", "hover", "disabled"):
                suffix = "" if state == "normal" else f"_{state}"
                pngio.write_png(os.path.join(out, "icons", f"{stem}{suffix}.png"),
                                ui.build_icon(model, img, 64, th, hotkey=u["hotkey"], emblem_img=small_em,
                                              state=state))
        for b in f.buildings:
            model = buildings.build(b["type"], b["model_seed"])
            model.meta.update({"faction": f.name, "building_name": b["name"]})
            stem = f"building_{b['type']}"
            mesh.export_glb(model, os.path.join(out, "models", f"{stem}.glb"), texture_png=png_land)
            mesh.export_meta(model, os.path.join(out, "models", f"{stem}.json"))
            pngio.write_png(os.path.join(out, "icons", f"{stem}.png"),
                            ui.build_icon(model, at, 64, th, emblem_img=small_em))

    if audio:
        from . import music, sfx, wavio
        os.makedirs(os.path.join(out, "sfx"), exist_ok=True)
        for name in ("ack_select", "ack_move", "ack_attack", "unit_lost", "build_complete", "alarm"):
            for v in range(3 if name.startswith("ack") else 1):
                path = os.path.join(out, "sfx", f"{name}_{v}.wav" if name.startswith("ack") else f"{name}.wav")
                wavio.write_wav(path, sfx.make(name, f.seed * 10 + v, f.voice_pitch), sfx.RATE)
        os.makedirs(os.path.join(out, "music"), exist_ok=True)
        m = f.music
        song = music.compose(m["seed"], m["scale"], m["key"], m["tempo"])
        music.write_midi(song, os.path.join(out, "music", "theme.mid"))
        for layer, audio_ in music.render_layers(song).items():
            wavio.write_wav(os.path.join(out, "music", f"{layer}.wav"), audio_, music.RATE)
        for kind in ("victory", "defeat"):
            wavio.write_wav(os.path.join(out, "music", f"{kind}.wav"), music.render_stinger(kind, song), music.RATE)
    return out


def card(f, width=640, tile=64):
    """A one-image summary of a faction (flag, emblem, name, doctrine, unit portraits)."""
    import numpy as np

    from . import emblems, texgen, ui

    th = ui.theme(f.colour, f.ui_style)
    height = 300
    bg, border = ui.panel(128, 128, th, "panel")
    img = ui.nine_slice(bg, border, width, height).astype(float)
    img[:, :, 3] = 255

    outline = None if f.ui_style == "light" else (10, 10, 12)

    def label(s, scale, colour):
        return ui.text(s, scale, colour=colour, outline=outline)

    def paste(src, x, y):
        h, w = src.shape[:2]
        h, w = min(h, img.shape[0] - y), min(w, img.shape[1] - x)
        a = src[:h, :w, 3:4] / 255.0
        img[y:y + h, x:x + w, :3] = img[y:y + h, x:x + w, :3] * (1 - a) + src[:h, :w, :3] * a

    em, spec = emblems.emblem(f.emblem_seed, tuple(f.colour_rgb), 112)
    paste(em, 16, 16)
    fl, _ = emblems.flag(f.emblem_seed, tuple(f.colour_rgb), 96, spec=spec)
    paste(fl, 24, 140)
    x0 = 150
    paste(label(f.name.upper()[:36], 2, th["text"]), x0, 20)
    paste(label(f'"{f.motto.upper()}"', 1, th["metal"]), x0, 44)
    paste(label(f"DOCTRINE: {f.doctrine['name'].upper()}", 1, th["text"]), x0, 62)
    best = max(f.branch_bias, key=f.branch_bias.get)
    paste(label(f"STRENGTH: {best.upper()}   CAMO: {f.camo_scheme.upper()}", 1, th["text"]), x0, 76)
    paste(label(f"LEADER: {f.commanders[0].upper()[:40]}", 1, th["text"]), x0, 90)
    at = texgen.atlas_image(f.camo_scheme, f.colour, tile)
    naval = texgen.atlas_image(f.naval_scheme, f.colour, tile)
    picks = []
    for kind in ("soldier", "tank", "plane", "boat"):
        picks += [u for u in f.roster if u["kind"] == kind][:2]
    for i, u in enumerate(picks[:8]):
        model = units.build(u["kind"], u["variant"], u["model_seed"])
        p = ui.portrait(model, naval if u["kind"] == "boat" else at, 56, th)
        x, y = x0 + (i % 8) * 60, 112
        paste(p, x, y)
        paste(label(u["name"].split()[-1].upper()[:9], 1, th["text"]), x, y + 60)
    rows = [f"{u['name'][:22]:<22} {u['stats']['hp']:>5} HP {u['stats']['cost']:>5}$" for u in f.roster[:8]]
    for i, line in enumerate(rows[:6]):
        paste(label(line.upper(), 1, th["metal"]), x0, 190 + i * 14)
    return np.clip(img, 0, 255).astype(np.uint8)
