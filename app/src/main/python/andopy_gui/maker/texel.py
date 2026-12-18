"""Texel splatting for maker games: the game's "look" setting ({"style": "texel", ...}, see project.py) draws a
3D level as pixel art whose pixels stay put as the camera moves (andopy_texel; Dylan Ebert's technique,
arXiv 2603.14587, reference implementation MIT licensed: https://github.com/dylanebert/texel-splatting).

The level's static mesh goes into an andopy_texel.Scene, and so do entities that stand still (props, exits,
stations: a plain model, not animated, no drawing of their own), kept in step as they move, change or go;
one that keeps changing is drawn as an actor instead. Their hit flashes tint their splats (Splatter.tint).
Creatures and people, doors and lids, effects, weather and the player's hands are drawn on top as actors,
posterized the same way (blocky if "blocky" is 2 to 4).
Splatting the still things matters beyond their look: a model drawn over the splats whose base sits at the
ground pokes through between them in stripes, since each splat lies a little off the true surface.
The probes take the level's sun, ambient and fog from the runtime's lights, and its placed lights nearest
the probe (with the player's lamp in dark levels, held at the probe so it doesn't recapture every frame).
First and third person only; other modes, block worlds and a missing native library fall back to standard.
"""

import numpy as np

from andopy_gui import procgen
from andopy_gui.maker import entities as ents

MODES = ("first_person", "third_person")
FLASH = (1.0, 0.45, 0.45)


def wanted(game):
    """Whether game (a maker Runtime) should draw its level with texel splatting."""
    look = game.project.data.get("look") or {}
    return (look.get("style") == "texel" and game.project.mode in MODES and game.level is not None
            and isinstance(getattr(game.level, "static", None), procgen.Static))


class TexelView:
    """One level's texel splats: render(game, frame, lights), then actors(...) for a renderer to draw the rest."""

    def __init__(self, level, look):
        import andopy_texel as tx
        self.tx, self.level, self.look = tx, level, dict(look)
        self.scene = tx.Scene()
        self.scene.add(level.static)
        lo, hi = level.bounds
        size = float(np.max(np.asarray(hi) - np.asarray(lo)))
        far = max(60.0, min(160.0, size * 1.2))
        self.splatter = tx.Splatter(self.scene, size=int(look.get("pixels", 128)), eye_size=40, far=far,
                                    outlines=bool(look.get("outlines", True)), eye=bool(look.get("eye", True)))
        self._sky_key = None
        self._props = {}       # id(entity): (entity, signature, scene id)
        self._changes = {}     # id(entity): times it changed (past CHANGES it is an actor for good)

    CHANGES = 3

    @staticmethod
    def still(game, e):
        """Whether entity e can go into the probes: a plain, unanimated model drawn by the base class."""
        return (e.visible and e.model and not e.animated and type(e).draw in (ents.Behaviour.draw, ents.Exit.draw)
                and e.kind not in ("enemy", "npc", "ally", "animal", "unit"))

    def sync_props(self, game):
        """Puts the still entities into the scene, and takes out (or puts back) any that moved, changed or went."""
        seen = set()
        for e in game.entities:
            k = id(e)
            if self._changes.get(k, 0) > self.CHANGES or not self.still(game, e):
                continue
            sig = (repr(e.model), tuple(np.round(np.asarray(e.pos, np.float64), 3)), round(float(e.yaw), 2),
                   e.scale, tuple(e.tint), e.team)
            seen.add(k)
            old = self._props.get(k)
            if old is not None and old[1] == sig:
                continue
            if old is not None:
                self.scene.remove(old[2])
                self._changes[k] = self._changes.get(k, 0) + 1
                if self._changes[k] > self.CHANGES:     # it keeps moving: an actor from now on
                    del self._props[k]
                    seen.discard(k)
                    continue
            thing = game.models.get(e.model, e.team, False)
            if not isinstance(thing, procgen.Static):
                self._changes[k] = self.CHANGES + 1
                self._props.pop(k, None)
                seen.discard(k)
                continue
            self._props[k] = (e, sig, self.scene.add(thing, e.matrix(), e.tint))
        for k in [k for k in self._props if k not in seen]:
            self.scene.remove(self._props.pop(k)[2])

    def marks(self, r):
        """Draws the splatted entities' marks (exit beacons) with actor renderer r."""
        for e, _sig, _handle in self._props.values():
            e.draw_marks(r)

    def splatted(self, e):
        """Whether entity e is drawn in the splats (so not as an actor)."""
        return id(e) in self._props

    def sync_lights(self, game, L):
        """Copies the runtime's lights into the probes' scene: sun, ambient, fog and the steady point lights."""
        S = self.scene.lights
        S.sun_dir, S.sun, S.ambient = tuple(L.sun_dir), tuple(L.sun), tuple(L.ambient)
        S.fog, S.fog_near, S.fog_far = tuple(L.fog), L.fog_near, L.fog_far
        origin = np.array(self.splatter.snap(game.cam.position), dtype=np.float32)
        lamp = []
        if self.level.dark:
            lamp = [(origin + np.array([0, 0.3, 0], np.float32), (0.75, 0.6, 0.45), 8.0)]
        placed = self.level.lights + [e.light() for e in game.entities if e.kind == "light" and e.alive]
        near = sorted(placed, key=lambda li: float(np.sum((np.asarray(li[0]) - origin) ** 2)))
        S.points = lamp + near[:8 - len(lamp)]
        key = id(game.sky)
        if key != self._sky_key:
            self._sky_key = key
            self.scene.sky = sky_colours(game)

    def render(self, game, f, L):
        """Clears the screen and draws the sky and the level's splats."""
        self.sync_lights(game, L)
        self.sync_props(game)
        for e, _sig, handle in self._props.values():
            if e.flash > 0:                                # a hit flash, as Behaviour.draw tints it
                self.splatter.tint(handle, FLASH)
        self.splatter.render(game.cam, f)

    def actors(self, game, f, L):
        """The actor renderer, begun with the runtime's lights (bolts and flashes included)."""
        r = self.splatter.actor_renderer()
        r.begin(game.cam, f, L)
        return r

    def pixelated(self, game, f):
        """A context giving a renderer for blocky actors, or None when they're drawn smooth."""
        k = int(self.look.get("blocky", 0) or 0)
        return self.splatter.pixelated(game.cam, f, k) if k >= 2 else None

    def delete(self):
        self.splatter.delete()


def sky_colours(game):
    """(zenith, horizon) for the splatted sky: from the level's procgen Sky, or its clear colour indoors."""
    if game.sky is not None:
        px = np.asarray(game.sky.pixels, dtype=np.float32)[..., :3] / 255.0
        h = len(px)
        return tuple(px[max(1, h // 12)].mean(0)), tuple(px[h // 2 - 1].mean(0))
    c = tuple(game.clear_colour()[:3])
    return c, c
