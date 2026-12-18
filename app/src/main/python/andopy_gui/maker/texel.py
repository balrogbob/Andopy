"""Texel splatting for maker games: the game's "look" setting ({"style": "texel", ...}, see project.py) draws a
3D level as pixel art whose pixels stay put as the camera moves (andopy_texel; Dylan Ebert's technique,
arXiv 2603.14587, reference implementation MIT licensed: https://github.com/dylanebert/texel-splatting).

The level's static mesh goes into an andopy_texel.Scene; doors and lids, entities, effects, weather and the
player's hands are drawn on top as actors, posterized the same way (entities blocky if "blocky" is 2 to 4).
The probes take the level's sun, ambient and fog from the runtime's lights, and its placed lights nearest
the probe (with the player's lamp in dark levels, held at the probe so it doesn't recapture every frame).
First and third person only; other modes, block worlds and a missing native library fall back to standard.
"""

import numpy as np

from andopy_gui import procgen

MODES = ("first_person", "third_person")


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
