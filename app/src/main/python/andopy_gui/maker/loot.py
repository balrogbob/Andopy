"""Procedural weapon loot in a maker game (procibattle.gear): what the player carries, how a weapon fires,
what its element and legendary effect do, and where new weapons come from.

A pickup whose props have "weapon": {"role", "rarity", "seed", "era", "level"} is a weapon placed by
hand: it is rolled (make) when the level starts, at the level's era and level unless they are given.

The project's "loot" settings (project.py): {"on", "era", "drop_chance", "chest_chance", "luck", "start"}.
era "auto" follows each level (a dungeon drops crossbows and swords, a cyber megablock smart guns, an alien
village its people's own era); start is {"role", "era", "rarity"} for a weapon in hand at the start, or None.

The player holds one weapon (game.player.weapon, a gear.roll() dict, or None for the project's own attack)
and a bag of up to BAG more. Foes drop weapons, chests hold them, traders sell them. A weapon's numbers are
what they say: damage per pellet, attacks a second, magazine and reload, spread, range, projectile speed,
crits; its element (fire, acid, cryo burn over time, acid also weakens, cryo slows, shock arcs to a second
foe, void lands the hit again for half); legendaries their effect (vampire, split, endless, homing, frenzy,
nova). Scripts can call equip(game, gear.roll(...)) and take(game, weapon) too.
"""

import math
import random

import numpy as np

from andopy_gui import carried
from procibattle import gear

BAG = 6
TEAM = "blue"
DEFAULTS = {"on": True, "era": "auto", "drop_chance": 0.25, "chest_chance": 0.6, "luck": 0.0, "start": None}
SIZE = {"arrow": 0.05, "bolt": 0.05, "bullet": 0.04, "slug": 0.045, "plasma": 0.08}
KIT_WORDS = ("walkable", "region", "arena", "interior", "landing")


def settings(project):
    s = dict(DEFAULTS)
    s.update(project.data.get("loot") or {})
    return s


def on(game):
    return bool(settings(game.project).get("on")) and game.project.mode != "commander"


def era_for(game, index=None):
    """The gear era of a level: the project's loot era, or (auto) the level asset's."""
    era = settings(game.project).get("era", "auto")
    if era and era != "auto":
        return gear.era_of(era)
    spec = game.project.levels[game.index if index is None else index]
    gen = spec.get("generator", {})
    asset = gen.get("asset", "")
    kit, _, name = asset.partition("/")
    if asset == "region/alien":
        e = (gen.get("params") or {}).get("era") or game.project.data.get("contact", {}).get("era") or "tribal"
        return gear.era_of(e)
    return gear.era_of(name if kit in KIT_WORDS else kit, "fantasy")


def level_of(game):
    spec = game.spec
    return max(1, int(spec.get("encounters", {}).get("level", 1)) + game.index + game.player.level - 1)


def foes(game, me=None):
    for e in game.entities:
        if e is not me and e.alive and (e.kind == "enemy" or (e.kind in ("unit", "base") and
                                                              getattr(e, "team", "red") != TEAM)):
            yield e


# ------------------------------------------------------------------ carrying
def equip(game, w):
    """Puts w in the player's hands (the one held goes to the bag, if there's room)."""
    p = game.player
    if w in p.bag:
        p.bag.remove(w)
    if p.weapon is not None and p.weapon is not w:
        if len(p.bag) < BAG:
            p.bag.append(p.weapon)
    p.weapon = w
    p.ammo = w["stats"].get("magazine", 0)
    p.reload_t = 0.0
    game.play("equip", 0.7)
    game._safe(game.mode.weapon_changed)


def take(game, w, alone=False):
    """The player picks up w: into their hands if empty, else the bag. False if there's no room. With friends,
    each of them gets one too, unless alone."""
    p = game.player
    if not alone:
        game.company.gave(gear=game.company.recipe(w))
    if p.weapon is None:
        equip(game, w)
        game.say(f"You take up the {w['name']} ({w['rarity']}).")
        return True
    if len(p.bag) >= BAG:
        game.say(f"Your bag is full. Drop something for the {w['name']}.")
        return False
    p.bag.append(w)
    up = gear.better(w, p.weapon)
    game.say(f"{w['name']} ({w['rarity']} {w['kind'].lower()}), {'+' if up >= 0 else ''}{round(up * 100)}% DPS. "
             "In your bag (B).")
    game.play("pickup", 0.7)
    return True


def drop_from_bag(game, w):
    p = game.player
    if w in p.bag:
        p.bag.remove(w)
        with game.company.acting():          # (a friend may have it)
            spawn(game, p.pos + np.array([math.sin(math.radians(p.yaw)), 0, math.cos(math.radians(p.yaw))],
                                         dtype=np.float32) * 1.5, w, handed=True)


def spawn(game, pos, w, handed=False):
    """A weapon lying on the ground (a pickup with its model and a beacon of its rarity's colour). With friends it's
    this player's own, unless it's handed over: then whoever takes it has it."""
    return game.spawn("pickup", pos, name=w["name"], model=dict(w["model"]), gold=0, gear=w,
                      **({"handed": True} if handed else {"own": True}))


def roll(game, seed, rarity=None, boss=False, roles=None):
    s = settings(game.project)
    luck = float(s.get("luck", 0.0)) + (1.5 if boss else 0.0)
    race = game.project.data.get("contact", {}).get("race") if game.spec.get("generator", {}).get(
        "asset") == "region/alien" else None
    return gear.drop(level_of(game), seed, luck, era_for(game), roles=roles, race=race, rarity=rarity)


def make(game, role="pistol", rarity="common", seed=0, era="auto", level=None):
    """A weapon rolled for this game: era "auto" is the level's, level None the level's."""
    era = era_for(game) if era in (None, "auto") else gear.era_of(era)
    return gear.roll(role, era, max(1, int(level or level_of(game))), rarity, seed=int(seed))


def placed(game, pickup):
    """A hand-placed weapon pickup (props "weapon"): rolls it, and shows its model."""
    spec = pickup.props.get("weapon")
    if not isinstance(spec, dict) or pickup.props.get("gear"):
        return
    w = make(game, spec.get("role", "pistol"), spec.get("rarity", "common"), spec.get("seed", 0),
             spec.get("era", "auto"), spec.get("level"))
    pickup.props["gear"] = w
    pickup.model = dict(w["model"])


def start(game):
    """The project's starting weapon, if it has one (once, as the game starts)."""
    st = settings(game.project).get("start")
    if not on(game) or not st or game.player.weapon is not None:
        return
    st = {"role": st} if isinstance(st, str) else dict(st)
    era = st.get("era", "auto")
    era = era_for(game) if era in (None, "auto") else gear.era_of(era)
    equip(game, gear.roll(st.get("role", "pistol"), era, max(1, level_of(game)), st.get("rarity", "common"),
                          seed=int(st.get("seed", 1))))


def foe_died(game, foe):
    if not on(game) or foe.kind != "enemy":
        return
    boss = bool(foe.props.get("boss"))
    seed = sum(map(ord, foe.id or foe.name)) + 101 * game.index
    if boss or random.Random(seed).random() < float(settings(game.project).get("drop_chance", 0.25)):
        spawn(game, foe.pos.copy(), roll(game, seed, boss=boss))


def chest_weapon(game, chest):
    if not on(game):
        return None
    seed = sum(map(ord, chest.id or chest.name)) + 57 * game.index
    if random.Random(seed).random() < float(settings(game.project).get("chest_chance", 0.6)):
        return roll(game, seed, boss=bool(chest.props.get("key")))
    return None


# ------------------------------------------------------------------ fighting
def cooldown(game, base):
    """Seconds between attacks: the weapon's rate (sped up by frenzy), else the project's."""
    w = game.player.weapon
    if w is None:
        return base
    return 1.0 / (w["stats"]["rate"] * (1.0 + 0.15 * game.player.frenzy))


def reload(game):
    p, w = game.player, game.player.weapon
    if w is None or w["role"] == "melee" or p.reload_t > 0:
        return
    by_hand = _by_hand(game)
    if by_hand is not None and by_hand.open and p.ammo > 0:      # (a button does what a pull would)
        by_hand.load(True)
        game.play("lever", 0.5, 1.7)
        return
    if p.ammo >= w["stats"]["magazine"]:
        return
    p.reload_t = w["stats"]["reload"]
    game.play("lever", 0.5, 1.3)
    game._safe(game.mode.reloading)


def strike(game, e, power=1.0):
    """A blow of the weapon in hand lands on e. power: of one as the trigger has them."""
    w = game.player.weapon
    dmg, crit = _roll_damage(w)
    hit(game, e, dmg * power, w, crit)
    game.play("sword_hit", 0.7, random.uniform(0.9, 1.1), at=e.pos)
    game.rumble("strike")


def _by_hand(game):
    """In a headset: what's worked with the hands of the weapon in them (andopy_gui.handling), or None."""
    return getattr(game.mode, "handled", None)


def _roll_damage(w):
    s = w["stats"]
    d = random.uniform(*s["damage"]) * carried.strength()
    crit = random.random() < s["crit"]
    return (d * s["crit_mult"], True) if crit else (d, False)


def _sound(w):
    era, role, shot = w["era"], w["role"], w["stats"]["projectile"]
    if role == "launcher":
        return {"tribal": "bow_shot", "fantasy": "fireball", "western": "cannon", "scifi": "magic_explosion"}.get(
            era, "missile_launch")
    return {"arrow": "bow_shot", "bolt": "bow_shot", "plasma": "magic_bolt"}.get(shot, "gunshot")


def attack(game):
    """The player's attack with their weapon. False when they hold none (the project's attack goes)."""
    p, w = game.player, game.player.weapon
    if w is None:
        return False
    s = w["stats"]
    if p.reload_t > 0:
        return True
    yaw, pitch = math.radians(p.yaw), math.radians(p.pitch)
    if w["role"] == "melee":
        game.play("sword_swing", 0.7, random.uniform(0.9, 1.1))
        fwd = np.array((math.sin(yaw), 0, math.cos(yaw)), dtype=np.float32)
        for e in list(foes(game)):
            v = e.pos - p.pos
            d = float(math.hypot(v[0], v[2]))
            if d < s["reach"] + 0.4 * e.scale and (d < 0.6 or float(v[0] * fwd[0] + v[2] * fwd[2]) / d > 0.35):
                strike(game, e)
        return True
    by_hand = _by_hand(game)
    if s["magazine"] and p.ammo <= 0:
        if by_hand is None or not by_hand.manual:
            reload(game)
        return True
    if not (w["effect"] == "endless" and random.random() < 1 / 3):
        p.ammo -= 1
    game.rumble("shot", 0.6 if s["pellets"] < 3 else 1.0)
    aim = np.array((math.sin(yaw) * math.cos(pitch), math.sin(pitch), math.cos(yaw) * math.cos(pitch)),
                   dtype=np.float32)
    right = np.array((-math.cos(yaw), 0, math.sin(yaw)), dtype=np.float32)
    up = np.cross(right, aim)
    start_at = p.pos + np.array((0, 1.45, 0), dtype=np.float32) + p.head + right * 0.15 + aim * 0.9
    speed, drawn = max(8.0, s["speed"]), 1.0
    if by_hand is not None:
        by_hand.fired(p.ammo)
        if by_hand.sighted is not None:                  # (through its scope: where the cross is)
            start_at = np.array(by_hand.sighted, dtype=np.float32) + aim * 0.4
        if by_hand.bow:
            drawn = by_hand.loosed
            speed *= 0.35 + 0.65 * drawn
    pellets = s["pellets"] * (3 if w["effect"] == "split" else 1)
    el = s["element"]
    colour = tuple(c / 255 for c in (w["element_colour"] or (255, 225, 150) if s["projectile"] != "plasma"
                                     else w["element_colour"] or (120, 180, 255)))
    for k in range(pellets):
        cone = math.radians(s["spread"] + (6.0 if w["effect"] == "split" and k % 3 else 0.0))
        a, rr = random.uniform(0, 2 * math.pi), cone * math.sqrt(random.random())
        d = aim + right * math.cos(a) * math.tan(rr) + up * math.sin(a) * math.tan(rr)
        d = d / float(np.linalg.norm(d))
        dmg, crit = _roll_damage(w)
        game.bolts.append({"pos": start_at.copy(), "vel": d * speed, "life": s["range"] / speed + 0.15,
                           "damage": dmg * (0.3 + 0.7 * drawn), "crit": crit, "weapon": w, "colour": colour,
                           "size": 0.12 if w["role"] == "launcher" else SIZE.get(s["projectile"], 0.05)})
    game.play(_sound(w), 0.6 if el is None else 0.7, random.uniform(0.92, 1.08))
    if s["magazine"] and p.ammo <= 0 and (by_hand is None or not by_hand.manual):
        reload(game)
    return True


def steer(game, b, dt):
    """Homing shots turn towards the nearest foe ahead."""
    if b.get("weapon") is None or b["weapon"]["effect"] != "homing":
        return
    speed = float(np.linalg.norm(b["vel"]))
    best, bd = None, 18.0
    for e in foes(game):
        to = e.pos + np.array((0, 0.9 * e.scale, 0), dtype=np.float32) - b["pos"]
        d = float(np.linalg.norm(to))
        if d < bd and float(to @ b["vel"]) > 0:
            best, bd = to / max(d, 1e-3), d
    if best is not None:
        v = b["vel"] / speed + best * min(1.0, dt * 4.0)
        b["vel"] = v / float(np.linalg.norm(v)) * speed


def bolt_hit(game, b, target, at):
    """A weapon's shot lands: on target (or None, a wall); launchers burst."""
    w = b["weapon"]
    splash = w["stats"].get("splash", 0.0)
    if target is not None:
        hit(game, target, b["damage"], w, b.get("crit"))
    if splash:
        game.effect("explosion", at, splash * 0.8)
        game.play("small_explosion", 0.6, at=at)
        for e in list(foes(game, target)):
            d = float(np.linalg.norm(e.pos - at))
            if d < splash:
                hit(game, e, b["damage"] * (1.0 - 0.6 * d / splash), w, False, chain=False)


def hit(game, target, dmg, w, crit=False, chain=True):
    """dmg to target from weapon w, with its element, effects and the target's weakness."""
    st = getattr(target, "loot_status", None)
    if st and st.get("acid", {}).get("t", 0) > 0:
        dmg *= 1.0 + st["acid"].get("weaken", 0.0)
    was = target.alive
    if target.puppet:                        # its fall comes from the host's device: then killed()
        target._struck = (dmg, w)
    game.harm(target, dmg, game.player)
    if crit:
        game.effect("sparks", target.pos + np.array((0, 1.2 * target.scale, 0), dtype=np.float32), 1.2,
                    color=(1.0, 0.9, 0.3, 1.0))
    if w["effect"] == "vampire":
        p = game.player
        p.health = min(p.max_health, p.health + dmg * 0.06)
    el = w["stats"]["element"]
    if el and chain and target.alive and random.random() < el["chance"]:
        _element(game, target, dmg, w, el)
    if was and not target.alive:
        killed(game, target, dmg, w)


def _element(game, target, dmg, w, el):
    kind = el["kind"]
    colour = tuple(c / 255 for c in gear.ELEMENTS[kind]["colour"]) + (1.0,)
    at = target.pos + np.array((0, 1.0 * target.scale, 0), dtype=np.float32)
    game.effect("sparks", at, 1.0, color=colour)
    if kind == "shock":
        other = min(foes(game, target), key=lambda e: float(np.linalg.norm(e.pos - target.pos)), default=None)
        if other is not None and float(np.linalg.norm(other.pos - target.pos)) < 4.0:
            game.effect("sparks", other.pos + np.array((0, 1.0, 0), dtype=np.float32), 1.0, color=colour)
            hit(game, other, dmg * el.get("chain", 0.5), w, False, chain=False)
        return
    if kind == "void":
        hit(game, target, dmg * el.get("echo", 0.5), w, False, chain=False)
        return
    if target.puppet:                        # it burns on the host's device
        game.company.burn(target, kind, el["seconds"], el["damage"] / max(0.1, el["seconds"]), el.get("slow", 0.0))
        el = dict(el, damage=0.0, slow=0.0)
    st = target.__dict__.setdefault("loot_status", {})
    st[kind] = {"t": el["seconds"], "dps": el["damage"] / max(0.1, el["seconds"]), "slow": el.get("slow", 0.0),
                "weaken": el.get("weaken", 0.0), "weapon": w}


def killed(game, target, dmg, w):
    p = game.player
    if w["effect"] == "frenzy":
        p.frenzy, p.frenzy_t = min(5, p.frenzy + 1), 6.0
    if w["effect"] == "nova":
        game.effect("explosion", target.pos + np.array((0, 0.8, 0), dtype=np.float32), 3.0)
        game.play("magic_explosion", 0.6, at=target.pos)
        for e in list(foes(game, target)):
            if float(np.linalg.norm(e.pos - target.pos)) < 4.0:
                hit(game, e, max(dmg, 10.0), w, False, chain=False)


def tick(game, dt):
    """Reloads, frenzy wearing off, and burning, corroding and chilled foes."""
    p = game.player
    if p.reload_t > 0:
        p.reload_t -= dt
        if p.reload_t <= 0 and p.weapon is not None:
            p.reload_t, p.ammo = 0.0, p.weapon["stats"]["magazine"]
            if _by_hand(game) is not None:
                _by_hand(game).load(True)
    if p.frenzy_t > 0:
        p.frenzy_t -= dt
        if p.frenzy_t <= 0:
            p.frenzy = 0
    for e in game.entities:
        st = getattr(e, "loot_status", None)
        if not st:
            continue
        base = e.__dict__.setdefault("loot_speed", getattr(e, "speed", 0.0))
        slow = 0.0
        for kind, s in list(st.items()):
            s["t"] -= dt
            if s["t"] <= 0 or not e.alive:
                del st[kind]
                continue
            slow = max(slow, s["slow"])
            if s["dps"] > 0:
                was = e.alive
                game.harm(e, s["dps"] * dt, s.get("by", game.player))
                if was and not e.alive:
                    killed(game, e, s["dps"], s["weapon"])
        if hasattr(e, "speed"):
            e.speed = base * (1.0 - slow)


# ------------------------------------------------------------------ the HUD
def card_lines(w):
    return gear.card(w)
