"""One frame being drawn (shared by the Android and desktop views)."""


class Frame:
    """One frame being drawn: its size in pixels, scale (pixels per Tk unit), time and dt in seconds."""

    def __init__(self, view, width, height, scale, t, dt, number):
        self.view = view
        self.width = width
        self.height = height
        self.scale = scale
        self.time = t
        self.dt = dt
        self.number = number

    @property
    def aspect(self):
        return self.width / self.height if self.height else 1.0
