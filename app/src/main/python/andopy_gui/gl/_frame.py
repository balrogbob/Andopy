"""One frame being drawn (shared by the Android and desktop views)."""
import sys


class Frame:
    """One frame being drawn: its size in pixels, scale (pixels per Tk unit), time and dt in seconds."""

    def __init__(self, view, width, height, scale, t, dt, number):
        self.view = view
        self.width = width
        self.height = height
        self.scale = scale
        self.time = t
        prizes = sys.modules.get("andopy_gui.prizes")
        # (hardly any time goes by while the player is asked something: never quite none, as games divide by it)
        self.dt = min(dt, 1e-4) if prizes is not None and prizes.frozen() else dt
        self.number = number

    @property
    def aspect(self):
        return self.width / self.height if self.height else 1.0
