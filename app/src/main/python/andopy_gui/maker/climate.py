"""A maker level's climate: its air temperature, the snow, ice and glaze on its ground (andopy_surface,
worked out in native code), and what they do to the people on it. Game.climate is one of these for each
outdoor level (None indoors and in block worlds, which have their own snow).

- Deep snow slows walkers, units and foes (andopy_surface.drag); ice and glaze make them slide.
- Frozen water holds walkers (Level.step_to asks liquid(x, z)), and foes and units route across it
  (water_cells feeds Game's flow fields; they are made again as the ice changes): thick ice
  (andopy_surface.SUPPORT, 5 cm) safely; thin ice cracks under the player and gives way after a
  moment, dropping them into the icy water to swim (slowly, and freezing) to the shore or thicker
  ice. Open water stops walkers at its edge. Thin ice gives way under foes and units too
  (foes_on_ice), and icy water hurts them.
- Cold air, wind and blizzards chill the player: their warmth (0..100) drains below freezing and
  comes back under a roof, beside a fire or a warm light, or in mild air. At 0 it costs health. Very hot
  places (deserts, lava fields) do the same with heat.
- Blizzards whiten the view and frost creeps round its edges as the player freezes.

The level's environment says how: "temp" ("auto" or degrees C), "surface" ("auto", "on", "off": the
snow and ice), "hazards" ("auto", "on", "off": warmth and its damage). "auto" takes the temperature
from the level: a planet landing site's biome, a region's style (arctic, frozen, desert...), the weather.
Scripts can change game.climate.temp, read game.climate.at(pos) or player.warmth.
"""

import math
import random

import numpy as np

# air temperature (C) at a landing site, by its biome (procibattle.space.SURFACES)
BIOME_TEMP = {
    "deep_ocean": 12, "ocean": 14, "ice_sea": -18, "shore": 16, "grassland": 14, "forest": 11, "jungle": 29,
    "savanna": 27, "desert": 46, "tundra": -12, "snow": -16, "bare_rock": 2, "rust_dust": -28, "basalt": 34,
    "lava": 58, "toxic_sea": 33, "toxic_land": 36, "crystal": -9, "city_grid": 15, "crater_dust": -40,
}
# by a region's style (the variant of region/* levels)
STYLE_TEMP = {
    "temperate": 13, "autumn": 7, "highlands": 4, "coast": 14, "desert": 40, "arctic": -12, "swamp": 19,
    "barren": -4, "rust": -25, "volcanic": 36, "toxic": 33, "crystal": -9, "frozen": -20, "prehistoric": 26,
    "horror": 6, "cybernetic": 10, "robotic": 8, "humanoid": 14, "dust": 30,
    "jungle": 28, "wasteland": 34,
}
SKY_SUN = {"day": 1.0, "dawn": 0.4, "dusk": 0.35, "night": 0.0, "overcast": 0.35, "storm": 0.15}
SUIT = 15.0          # degrees a spacesuit keeps out, on planet landings
STEP = 0.5           # seconds of play between surface steps
THIN = 0.015         # metres of ice a walker can step onto (it holds only from SUPPORT)
GIVE = 1.2           # seconds thin ice holds the player
COLD, HOT = 0.0, 42.0


def level_temp(level, env):
    """The air temperature for a level and its environment (see the module's doc)."""
    t = env.get("temp", "auto")
    if t not in (None, "auto"):
        return float(t)
    meta = getattr(getattr(level, "model", None), "meta", {}) or {}
    weather = env.get("weather", "none")
    land = meta.get("landing") or {}
    if land.get("biome") in BIOME_TEMP:
        temp = float(BIOME_TEMP[land["biome"]])
    else:
        gen = (getattr(level, "spec", None) or {}).get("generator") or {}
        style = None
        if str(gen.get("asset", "")).startswith("region/"):     # left to its default: the ground it was built with
            style = gen.get("variant") or (meta.get("region") or {}).get("style")
        temp = float(STYLE_TEMP.get(style, 13))
    if weather in ("snow", "blizzard"):
        temp = min(temp, -4.0 if weather == "snow" else -12.0)
    elif weather in ("rain", "drizzle", "storm") and temp < 1.0:
        temp = 1.5 if weather != "storm" else temp   # sleet rather than snow, unless it is a storm's cold
    elif weather == "hail":
        temp = min(temp, 4.0)
    return temp


class Exposure:
    """Warmth for the player, shared by Climate and voxel_level.Ice: needs game, temp, hazards, cause."""

    def warm(self, player, t, dt):
        """Warms or chills the player for dt seconds in air that feels t C; hurts them at 0 warmth."""
        if t < COLD:
            player.warmth -= (COLD - t) * 0.08 * dt
            self.cause = "cold"
        elif t > HOT:
            player.warmth -= (t - HOT) * 0.08 * dt
            self.cause = "heat"
        elif COLD + 5.0 < t < HOT - 5.0:
            player.warmth += min(6.0, 1.0 + (t - COLD - 5.0) * 0.2) * dt
        player.warmth = float(np.clip(player.warmth, 0.0, 100.0))
        g = self.game
        if player.warmth <= 0.0:
            player.chill_t += dt
            if player.chill_t >= 1.0:
                player.chill_t = 0.0
                player.hurt(3.0, _Exposure(self.cause))
            if g.msg_t <= 0:
                g.say("You are freezing! Find shelter or a fire." if self.cause == "cold"
                      else "The heat is overwhelming! Find shade.", 2.5)
        elif player.warmth < 35.0 and not player.chill_warned:
            player.chill_warned = True
            g.say("You are getting cold. Find shelter or a fire." if self.cause == "cold"
                  else "The heat is getting to you. Find shade.", 3.0)
        if player.warmth > 60.0:
            player.chill_warned = False

    def frost(self, f, dl, imgui, player):
        """Frost (or a heat shimmer) round the edges of the view as warmth runs out."""
        w, h = f.width, f.height
        k = 1.0 - player.warmth / 100.0
        if k <= 0.25 or not self.hazards:
            return
        a = min(0.85, (k - 0.25) / 0.75)
        edge = (0.85, 0.93, 1.0) if self.cause == "cold" else (1.0, 0.5, 0.15)
        on, off = imgui.color_u32(*edge, a), imgui.color_u32(*edge, 0.0)
        b = min(w, h) * (0.12 + 0.25 * a)
        dl.add_rect_filled_multi_color((0, 0), (w, b), on, on, off, off)
        dl.add_rect_filled_multi_color((0, h - b), (w, h), off, off, on, on)
        dl.add_rect_filled_multi_color((0, 0), (b, h), on, off, off, on)
        dl.add_rect_filled_multi_color((w - b, 0), (w, h), off, on, on, off)


class Climate(Exposure):
    """The climate of the level game is in (see the module's doc)."""

    def __init__(self, game, level, env):
        self.game, self.level = game, level
        self.env = env
        self.weather = env.get("weather", "none")
        if self.weather == "none":
            self.weather = None
        meta = getattr(level.model, "meta", {}) or {}
        self.landing = meta.get("landing") or None
        self.temp = level_temp(level, env)
        self.sun = SKY_SUN.get(env.get("sky", "auto"), 0.8)
        self.suit = SUIT if self.landing else 0.0
        hz = env.get("hazards", "auto")
        self.hazards = hz == "on" or (hz == "auto" and level.outdoor and (self.temp < 4.0 or self.temp > HOT))
        self.surface = self.cover = None
        self.cause = "cold"
        self._acc, self._cache, self._heat = 0.0, {}, None
        self.thin_t, self.swimming = 0.0, False
        self._stamp, self._cells = None, {}
        sf = env.get("surface", "auto")
        if sf != "off" and level.outdoor and _available():
            import andopy_surface
            if sf == "on" or self.temp < 3.0 or self.weather in ("snow", "blizzard", "rain", "drizzle", "storm"):
                self.surface = andopy_surface.Surface.from_level(level, cell=1.0)
                self.cover = andopy_surface.Cover(self.surface, radius=70.0)
                self._prime()

    # ------------------------------------------------------------------ the ground
    def _prime(self):
        """Snow and ice already there when the level starts: weeks of winter on cold worlds."""
        s = self.surface
        if self.temp <= -3.0:
            for _ in range(24):          # six hours of snow, then a quiet night to settle it
                s.step(900.0, "snow", temp=self.temp, sun=0.0, speed=1.0)
            for _ in range(12):
                s.step(1800.0, None, temp=self.temp, sun=0.0, speed=1.0)
        elif self.temp <= 0.0:
            for _ in range(12):
                s.step(1800.0, None, temp=self.temp, sun=0.0, speed=1.0)

    def heat(self):
        """[(x, z, radius, degrees)]: warm lights of the level and its light entities (worked out once a
        surface step)."""
        if self._heat is not None:
            return self._heat
        out = []
        lights = [e.light() for e in self.game.entities if e.kind == "light" and e.alive] + list(self.level.lights)
        for pos, colour, reach in lights:
            c = np.asarray(colour, dtype=float)
            if len(c) >= 3 and c[0] > c[2] * 1.15:        # warm: fire, torches, lamps
                out.append((float(pos[0]), float(pos[2]), max(2.0, float(reach) * 0.6), 30.0))
        self._heat = out[:256]
        return self._heat

    def step(self, dt):
        self._acc += dt
        if self._acc < STEP:
            return
        self._heat = None
        if self.surface is None:
            self._acc = 0.0
            return
        self.surface.step(self._acc, self.weather, temp=self.temp, sun=self.sun, heat=self.heat())
        self._acc = 0.0
        self._cache.clear()

    def at(self, pos):
        """The ground under pos: Spot(depth, grip, ice, glaze, water), bare ground without a surface."""
        if self.surface is None:
            return None
        key = (int(pos[0] * 2), int(pos[2] * 2))
        spot = self._cache.get(key)
        if spot is None:
            if len(self._cache) > 512:
                self._cache.clear()
            spot = self._cache[key] = self.surface.at(float(pos[0]), float(pos[2]))
        return spot

    def liquid(self, x, z):
        """What is at (x, z) on water: None (no water), ("ice", level) that holds, ("thin", level) ice that
        cracks, ("water", level) open water."""
        spot = self.at((x, 0.0, z))
        if spot is None or spot.water is None:
            return None
        import andopy_surface
        kind = "ice" if spot.ice >= andopy_surface.SUPPORT else "thin" if spot.ice >= THIN else "water"
        return kind, spot.water

    def ice_stamp(self):
        """Changes when the ice that holds walkers has changed enough to route by (checked at most every
        five seconds of play), so the flow fields foes and units follow are made again."""
        s = self.surface
        if s is None:
            return None
        now = self.game.time
        if self._stamp is None or now - self._stamp[0] >= 5.0:
            import andopy_surface
            wet = s.water > s.ground
            held = (s.ice >= andopy_surface.SUPPORT) & wet
            key = hash(np.packbits(held).tobytes())
            if self._stamp is None or key != self._stamp[1]:
                self._cells.clear()
            self._stamp = (now, key)
        return self._stamp[1]

    def water_cells(self, coarse):
        """(ice, water): sets of coarse route cells (coarse metres square, as Game._flow_step keys them)
        that are frozen water walkers can cross (all their water holds) and open water they can't (mostly
        water, not frozen hard)."""
        got = self._cells.get(coarse)
        if got is not None:
            return got
        s = self.surface
        if s is None:
            return set(), set()
        import andopy_surface
        d, w = s.ground.shape
        X = s.origin[0] + np.arange(w) * s.cell
        Z = s.origin[1] + np.arange(d) * s.cell
        ci = np.floor(X / coarse).astype(int)[None, :].repeat(d, 0)
        cj = np.floor(Z / coarse).astype(int)[:, None].repeat(w, 1)
        wet = s.water > s.ground
        held = wet & (s.ice >= andopy_surface.SUPPORT)
        dry = np.isfinite(s.ground) & ~wet
        keys = np.stack([ci.ravel(), cj.ravel()], 1)
        uniq, inv = np.unique(keys, axis=0, return_inverse=True)
        inv = inv.ravel()
        n_wet = np.bincount(inv, wet.ravel(), len(uniq))
        n_held = np.bincount(inv, held.ravel(), len(uniq))
        n_dry = np.bincount(inv, dry.ravel(), len(uniq))
        ice = {tuple(k) for k in uniq[(n_wet > 0) & (n_held == n_wet)].tolist()}
        water = {tuple(k) for k in uniq[(n_wet - n_held > n_dry)].tolist()}
        got = self._cells[coarse] = (ice, water)
        return got

    def footing(self, pos, knee=0.5):
        """(speed factor, grip) for a walker at pos: deep snow slows (knee: its knee height in metres),
        ice and glaze have little grip, swimmers are slow."""
        if self.level.swimming(pos):
            return 0.4, 1.0
        spot = self.at(pos)
        if spot is None:
            return 1.0, 1.0
        import andopy_surface
        return andopy_surface.drag(spot.depth, knee), spot.grip

    def slide(self, vel, want, grip, dt):
        """Velocity vel eased toward want as the ground's grip allows (1: at once; on ice, slowly)."""
        k = min(1.0, 60.0 * grip * dt)
        return vel + (want - vel) * k

    # ------------------------------------------------------------------ the player
    def feels(self, pos):
        """What the air feels like at pos (C): with wind chill out in the open, warmer by fires and
        warm lights, under roofs, and in a suit on other worlds."""
        t = self.temp + self.suit
        sheltered = self.surface is not None and self.surface.sheltered_at(float(pos[0]), float(pos[2]))
        if sheltered:
            t += 12.0
        elif self.weather in ("blizzard", "snow", "storm"):
            t -= {"blizzard": 10.0, "snow": 3.0, "storm": 5.0}[self.weather]
        for x, z, r, deg in self.heat():
            d = math.hypot(x - float(pos[0]), z - float(pos[2]))
            if d < r * 1.5:
                t += deg * (1.0 - d / (r * 1.5)) ** 2 * 1.5
        return t

    def ice_under(self, player, dt):
        """Thin ice under the player cracks, then gives way; in the water they swim."""
        g, p = self.game, player
        w = self.liquid(float(p.pos[0]), float(p.pos[2]))
        on_thin = w is not None and w[0] == "thin" and abs(float(p.pos[1]) - (w[1] + 0.03)) < 0.2
        if on_thin and p.alive:
            before = self.thin_t
            self.thin_t += dt
            if int(before / 0.4) != int(self.thin_t / 0.4):        # it creaks and cracks
                g.play("footstep_gravel", 0.6, random.uniform(0.35, 0.5))
            if before == 0.0 and g.msg_t <= 0:
                g.say("The ice cracks under you!", 1.5)
            if self.thin_t >= GIVE:
                self.break_ice(p.pos, 1.6)
                p.pos = p.pos.copy()
                p.pos[1] = w[1] - 0.5
                p.vel = p.vel * 0.2
                g.play("splash", 0.9, random.uniform(0.85, 1.0))
                g.effect("splash", p.pos + np.array([0, 0.5, 0], dtype=np.float32), 1.6)
                g.say("The ice gives way! Swim for the shore.", 3.0)
        else:
            self.thin_t = 0.0
        swim = self.level.swimming(p.pos)
        if swim and not self.swimming and self.thin_t == 0.0:
            g.play("splash", 0.6)
        self.swimming = swim

    def foes_on_ice(self, entities, dt):
        """Thin ice under foes and units (enemy and unit entities) cracks and gives way too, sooner under
        big ones (a tank goes straight through); in icy water they swim slowly and the cold hurts them."""
        g = self.game
        for e in entities:
            if not e.alive or e.kind not in ("enemy", "unit"):
                continue
            x, z = float(e.pos[0]), float(e.pos[2])
            w = self.liquid(x, z)
            t0 = getattr(e, "_thin_t", 0.0)
            if w is not None and w[0] == "thin" and abs(float(e.pos[1]) - (w[1] + 0.03)) < 0.2:
                heavy = 8.0 if getattr(e, "tank", False) else max(0.5, e.scale)
                e._thin_t = t0 + dt * heavy
                if int(t0 / 0.4) != int(e._thin_t / 0.4):
                    g.play("footstep_gravel", 0.5, random.uniform(0.35, 0.5), at=e.pos)
                if e._thin_t >= GIVE:
                    e._thin_t = 0.0
                    self.break_ice(e.pos, 1.2 * max(1.0, e.scale) * (1.8 if getattr(e, "tank", False) else 1.0))
                    e.pos = e.pos.copy()
                    e.pos[1] = w[1] - 0.5
                    if getattr(e, "_vel", None) is not None:
                        e._vel = e._vel * 0.2
                    g.play("splash", 0.9, random.uniform(0.75, 0.95), at=e.pos)
                    g.effect("splash", e.pos + np.array([0, 0.5, 0], dtype=np.float32), 1.6 * max(1.0, e.scale))
                    e.say(f"The ice gives way under {e.name}!", 4.0)
                continue
            e._thin_t = 0.0
            if self.temp < 15.0 and self.level.swimming(e.pos):        # icy water: a hit every second
                e._chill = getattr(e, "_chill", 0.0) + dt
                if e._chill >= 1.0:
                    e._chill -= 1.0
                    e.hurt(max(1.0, (15.0 - self.temp) * 0.25))

    def break_ice(self, pos, radius):
        """Opens the ice (and drops its snow) within radius metres of pos."""
        s = self.surface
        if s is None:
            return
        self.game.company.order("ice", [float(v) for v in pos], float(radius))
        d, w = s.ground.shape
        X = s.origin[0] + np.arange(w) * s.cell
        Z = s.origin[1] + np.arange(d) * s.cell
        near = (X[None, :] - float(pos[0])) ** 2 + (Z[:, None] - float(pos[2])) ** 2 <= radius * radius
        near &= s.water > s.ground
        s.ice[near] = 0.0
        s.swe[near] = 0.0
        s.version += 1
        self._cache.clear()

    def expose(self, player, dt):
        """Warms or chills the player for dt seconds; hurts them at 0 warmth."""
        if not self.hazards or not player.alive:
            player.warmth = min(100.0, player.warmth + 10.0 * dt)
            return
        t = self.feels(player.pos)
        if self.swimming and self.temp < 15.0:
            t -= 15.0                     # icy water takes the heat out of you fast
            player.warmth -= (15.0 - self.temp) * 0.3 * dt
        self.warm(player, t, dt)

    def draw(self, r):
        if self.cover is not None:
            self.cover.draw(r)

    def overlay(self, f, dl, imgui, player):
        """Blizzard whiteout and frost (or a heat shimmer) round the edges as warmth runs out."""
        w, h = f.width, f.height
        exposed = self.surface is None or not self.surface.sheltered_at(float(player.pos[0]), float(player.pos[2]))
        if self.weather == "blizzard" and exposed:
            dl.add_rect_filled((0, 0), (w, h), imgui.color_u32(0.92, 0.94, 0.97, 0.22))
        self.frost(f, dl, imgui, player)


class _Exposure:
    def __init__(self, cause):
        self.name = "The cold" if cause == "cold" else "The heat"


_ok = []


def _available():
    if not _ok:
        try:
            import andopy_surface
            _ok.append(andopy_surface.available())
        except ImportError:
            _ok.append(False)
    return _ok[0]


def make(game, level, env):
    """The Climate for a level, or None where there is none (indoors without hazards, block worlds)."""
    level.liquid = None
    if getattr(level, "voxel", False) or type(level).__name__ == "VoxelLevel":
        return None
    c = Climate(game, level, env)
    if c.surface is not None and (c.surface.water > c.surface.ground).any():
        level.liquid = c.liquid
    return c if (c.surface is not None or c.hazards) else None
