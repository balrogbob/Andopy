"""Ears for tests: what procgen would play, written down in place of played (no sound card, no library).

    with hearing.listen() as heard:
        ...                                             # the game goes on
        heard[-1].name, heard[-1].spot                  # (right, up, back, how loud, two ears) or None: no place
"""
import contextlib


class Voice:
    def __init__(self, name, volume=1.0, pan=0.0, pitch=1.0, loop=False, place=None):
        self.name, self.volume, self.pan, self.pitch, self.loop = name, volume, pan, pitch, loop
        self.spot, self.on = place, True

    def place(self, *spot):
        self.spot = spot

    def _busy(self):
        return self.on

    def stop(self):
        self.on = False

    def fade(self, volume, seconds):
        self.on = self.on and volume > 0


@contextlib.contextmanager
def listen():
    from andopy_gui import procgen
    heard = []

    class Sound:
        def __init__(self, name):
            self.name = name

        def play(self, **how):
            heard.append(Voice(self.name, **how))
            return heard[-1]

    class Audio:
        class Sound:
            @staticmethod
            def from_samples(data, rate=22050, channels=1):
                return Sound("samples")
    was = procgen.sound, procgen.audio
    procgen.sound, procgen.audio = lambda name, seed=0: Sound(name), lambda: Audio
    try:
        yield heard
    finally:
        procgen.sound, procgen.audio = was
