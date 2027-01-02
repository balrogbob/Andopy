"""Multitouch for GL views, the Android way: every finger is tracked on its own, and belongs to one
owner from the moment it lands until it lifts.

    from andopy_gui import gl, touch

    view = gl.window("Game")
    touches = touch.layer(view)                         # one layer per view, shared
    move = touches.stick((0, 0.4, 0.5, 1))              # virtual joystick in the lower-left
    look = touches.drag((0.5, 0, 1, 1))                 # drag to look, right half
    jump = touches.button((0.85, 0.75, 1, 1))           # a button region

    def draw(f):
        mx, my = move.value                             # -1..1 while held, (0, 0) otherwise
        dx, dy = look.take()                            # pixels moved since the last take()
        if jump.pressed: ...                            # True once per press

Owners are asked in order when a finger lands: Dear ImGui first (an imgui.Renderer on the view
claims fingers that land on its windows or while a popup is open), then regions in the order they
were made (but a button before any drag area it lies on, whichever was made first), then catch-all
handlers (OrbitCamera.attach, layer.on_touch). So one finger can hold an ImGui slider while two
others move and look.

Coordinates are pixels with (0, 0) at the view's top-left. Regions are (x0, y0, x1, y1) fractions
of the view (0..1), or a function (x, y, width, height) -> bool.

Debugging: layer.debug_draw() (inside an ImGui frame) draws every finger, its owner, and the
regions; layer.log = True prints each finger's down/up and owner.
"""

import math
import time

__all__ = ["layer", "TouchLayer", "Finger", "Region", "Stick", "Drag", "Button"]


class Finger:
    """One finger on the view. x, y, start_x, start_y in pixels; time and start_time in seconds."""

    __slots__ = ("id", "x", "y", "start_x", "start_y", "start_time", "time", "owner", "down", "cancelled",
                 "_px", "_py")

    def __init__(self, fid, x, y, t):
        self.id = fid
        self.x = self.start_x = self._px = x
        self.y = self.start_y = self._py = y
        self.time = self.start_time = t
        self.owner = None
        self.down = True
        self.cancelled = False

    @property
    def dx(self):
        """Distance from where the finger landed."""
        return self.x - self.start_x

    @property
    def dy(self):
        return self.y - self.start_y

    @property
    def duration(self):
        return self.time - self.start_time

    def __repr__(self):
        owner = getattr(self.owner, "name", None) or type(self.owner).__name__ if self.owner else None
        return f"<Finger {self.id} at ({self.x:.0f}, {self.y:.0f}) owner={owner}>"


class Region:
    """A part of the view that takes the fingers landing in it.

    fingers: the fingers it holds now. Callbacks on_down(finger), on_move(finger), on_up(finger).
    max_fingers limits how many it takes (others fall through to later owners)."""

    def __init__(self, layer, area, name=None, max_fingers=None, on_down=None, on_move=None, on_up=None):
        self.layer = layer
        self.area = area
        self.name = name or type(self).__name__.lower()
        self.max_fingers = max_fingers
        self.fingers = []
        self.enabled = True
        self._on_down, self._on_move, self._on_up = on_down, on_move, on_up

    def contains(self, x, y):
        w, h = self.layer.size
        if callable(self.area):
            return bool(self.area(x, y, w, h))
        x0, y0, x1, y1 = self.area
        return x0 * w <= x < x1 * w and y0 * h <= y < y1 * h

    def rect(self):
        """The region in pixels (x0, y0, x1, y1), or None for function regions."""
        if callable(self.area):
            return None
        w, h = self.layer.size
        x0, y0, x1, y1 = self.area
        return x0 * w, y0 * h, x1 * w, y1 * h

    @property
    def held(self):
        return bool(self.fingers)

    # -- owner protocol

    def claim(self, f):
        if not self.enabled or (self.max_fingers is not None and len(self.fingers) >= self.max_fingers):
            return False
        return self.contains(f.x, f.y)

    def finger_down(self, f):
        self.fingers.append(f)
        if self._on_down:
            self._on_down(f)

    def finger_move(self, f):
        if self._on_move:
            self._on_move(f)

    def finger_up(self, f):
        if f in self.fingers:
            self.fingers.remove(f)
        if self._on_up:
            self._on_up(f)


class Stick(Region):
    """A virtual joystick: centered where the finger lands. value is (x, y) in -1..1 (y down is
    positive), radius in Tk units (scaled to the screen); dead_zone is a fraction of the radius."""

    def __init__(self, layer, area, radius=60, dead_zone=0.1, **kw):
        kw.setdefault("max_fingers", 1)
        super().__init__(layer, area, **kw)
        self.radius = radius
        self.dead_zone = dead_zone
        self.pad_value = (0.0, 0.0)     # a gamepad's stick (andopy_gui.gamepad), read while no finger is on this one

    @property
    def radius_px(self):
        return self.radius * self.layer.scale

    @property
    def value(self):
        if not self.fingers:
            return self.pad_value
        f = self.fingers[0]
        r = self.radius_px or 1.0
        x, y = f.dx / r, f.dy / r
        n = math.hypot(x, y)
        if n < self.dead_zone:
            return (0.0, 0.0)
        if n > 1:
            x, y = x / n, y / n
        return (x, y)

    @property
    def center(self):
        return (self.fingers[0].start_x, self.fingers[0].start_y) if self.fingers else None


class Drag(Region):
    """Turns finger movement into deltas: take() returns (dx, dy) pixels moved since the last call
    (by all its fingers), for looking around or panning."""

    def __init__(self, layer, area, **kw):
        super().__init__(layer, area, **kw)
        self._dx = self._dy = 0.0
        self._pad = (0.0, 0.0)

    def pad_move(self, dx, dy):
        """A gamepad's look: as if a finger had moved this far."""
        self._pad = (self._pad[0] + dx, self._pad[1] + dy)

    def take_pad(self):
        """(dx, dy) of the gamepad's part, since the last call (take() has it too)."""
        d, self._pad = self._pad, (0.0, 0.0)
        return d

    def finger_move(self, f):
        self._dx += f.x - f._px
        self._dy += f.y - f._py
        super().finger_move(f)

    def take(self):
        px, py = self.take_pad()
        d = (self._dx + px, self._dy + py)
        self._dx = self._dy = 0.0
        return d


class Button(Region):
    """An on-screen button area: held while a finger is on it (or its gamepad button is down);
    pressed/released are True once per press/release (reading them clears them). amount: how far it is
    pressed, 0 to 1 (a gamepad's trigger part of the way; a finger all of it)."""

    def __init__(self, layer, area, **kw):
        super().__init__(layer, area, **kw)
        self._pressed = self._released = False
        self._pad_held, self.pad_amount = False, None

    @property
    def held(self):
        return bool(self.fingers) or self._pad_held

    @property
    def amount(self):
        if self.fingers or not self._pad_held or self.pad_amount is None:
            return float(self.held)
        return min(1.0, max(0.0, self.pad_amount))

    def pad_down(self):
        """Its gamepad button went down."""
        self._pressed = self._pad_held = True

    def pad_up(self):
        self._pad_held, self.pad_amount = False, None
        if not self.fingers:
            self._released = True

    def finger_down(self, f):
        self._pressed = True
        super().finger_down(f)

    def finger_up(self, f):
        super().finger_up(f)
        if not self.fingers:
            self._released = True

    @property
    def pressed(self):
        p, self._pressed = self._pressed, False
        return p

    @property
    def released(self):
        r, self._released = self._released, False
        return r


class _Handler:
    """A catch-all owner made from callbacks."""

    def __init__(self, name, claim, down, move, up):
        self.name = name
        self._claim, self._down, self._move, self._up = claim, down, move, up

    def claim(self, f):
        return self._claim(f) if self._claim else True

    def finger_down(self, f):
        if self._down:
            self._down(f)

    def finger_move(self, f):
        if self._move:
            self._move(f)

    def finger_up(self, f):
        if self._up:
            self._up(f)


class TouchLayer:
    """The fingers on one view, and who owns each. Use touch.layer(view) to get it."""

    def __init__(self, view):
        self.view = view
        self.fingers = {}          # id -> Finger, while down
        self._first = []           # owners asked first (Dear ImGui)
        self._regions = []
        self._last = []            # catch-all owners
        self.log = False
        self.taps = []             # (x, y) of short touches nobody owned, since the last take_taps()
        self.regions_on = True     # False: sticks, drags and buttons take no fingers (keyboard and mouse play)
        self.suspended = False     # True: no finger is taken at all (a locked mouse's clicks are the game's)
        view.bind("<Button-1>", self._down, add=True)
        view.bind("<B1-Motion>", self._move, add=True)
        view.bind("<ButtonRelease-1>", self._up, add=True)

    # -- view geometry

    @property
    def scale(self):
        s = getattr(self.view, "_scale", None)
        return float(s()) if callable(s) else 1.0

    @property
    def size(self):
        """The view's size in pixels (as of its last frame)."""
        size = getattr(self.view, "size_px", None)
        if size:
            return size
        try:
            return (self.view.winfo_width() * self.scale, self.view.winfo_height() * self.scale)
        except Exception:
            return (1.0, 1.0)

    def forget_presses(self):
        """Lets go of the presses and releases of buttons that nobody read (Controls.end_frame does this), so that a
        button pressed where it does nothing doesn't do it later."""
        for r in self._regions:
            if isinstance(r, Button):
                r._pressed = r._released = False

    # -- owners

    def region(self, area, **kw):
        """A Region (callbacks on_down/on_move/on_up get each Finger)."""
        return self._add(Region(self, area, **kw))

    def stick(self, area=(0, 0.4, 0.5, 1), radius=60, **kw):
        return self._add(Stick(self, area, radius=radius, **kw))

    def drag(self, area=(0.5, 0, 1, 1), **kw):
        return self._add(Drag(self, area, **kw))

    def button(self, area, **kw):
        """A Button. It's asked before the drag areas: in the middle of one, a tap is still the button's."""
        b = Button(self, area, **kw)
        k = next((i for i, r in enumerate(self._regions) if isinstance(r, Drag)), len(self._regions))
        self._regions.insert(k, b)
        return b

    def _add(self, r):
        self._regions.append(r)
        return r

    def bring_forward(self, r):
        """Region r is asked before the others from now on (they are asked in the order they were made)."""
        self._regions.remove(r)
        self._regions.insert(0, r)

    def remove(self, owner):
        for lst in (self._first, self._regions, self._last):
            if owner in lst:
                lst.remove(owner)

    def on_touch(self, down=None, move=None, up=None, claim=None, name="handler"):
        """A catch-all owner for fingers no region took: callbacks get each Finger."""
        h = _Handler(name, claim, down, move, up)
        self._last.append(h)
        return h

    def add_owner(self, owner, first=False):
        """Adds an object with claim(f), finger_down(f), finger_move(f), finger_up(f)."""
        (self._first if first else self._last).append(owner)
        return owner

    def owned_by(self, owner):
        return [f for f in self.fingers.values() if f.owner is owner]

    # -- events

    def _xy(self, e):
        s = self.scale
        return getattr(e, "fx", e.x) * s, getattr(e, "fy", e.y) * s

    def _time(self, e):
        ms = getattr(e, "ms", None)
        return ms / 1000.0 if isinstance(ms, (int, float)) else time.monotonic()

    def _down(self, e):
        if self.suspended and not getattr(e, "from_pad", False):     # (a hand in a headset still has its finger)
            return
        pads = getattr(self.view, "_gamepad", None)
        if pads is not None and not getattr(e, "from_pad", False):
            pads.used_other()
        x, y = self._xy(e)
        f = Finger(e.pointer, x, y, self._time(e))
        self.fingers[f.id] = f
        for owner in self._first + (self._regions if self.regions_on else []) + self._last:
            if owner.claim(f):
                f.owner = owner
                break
        if self.log:
            print(f"touch {f.id} down at ({x:.0f}, {y:.0f}) -> {_owner_name(f.owner)}")
        if f.owner is not None:
            f.owner.finger_down(f)

    def _move(self, e):
        f = self.fingers.get(e.pointer)
        if f is None:
            return
        f._px, f._py = f.x, f.y
        f.x, f.y = self._xy(e)
        f.time = self._time(e)
        if f.owner is not None:
            f.owner.finger_move(f)

    def _up(self, e):
        f = self.fingers.pop(e.pointer, None)
        if f is None:
            return
        f._px, f._py = f.x, f.y
        f.x, f.y = self._xy(e)
        f.time = self._time(e)
        f.down = False
        f.cancelled = bool(getattr(e, "cancelled", False))
        if self.log:
            print(f"touch {f.id} up at ({f.x:.0f}, {f.y:.0f}) after {f.duration:.2f}s ({_owner_name(f.owner)})")
        if f.owner is not None:
            f.owner.finger_up(f)
        elif f.duration < 0.3 and math.hypot(f.dx, f.dy) < 12 * self.scale:
            self.taps.append((f.x, f.y))

    def take_taps(self):
        """Short touches no owner took, since the last call: [(x, y), ...]."""
        t, self.taps = self.taps, []
        return t

    # -- debugging

    def debug_draw(self):
        """Draws regions and fingers with Dear ImGui's foreground draw list (call inside an ImGui frame)."""
        from andopy_gui import imgui
        dl = imgui.get_foreground_draw_list()
        s = self.scale
        for r in self._regions:
            rect = r.rect()
            if rect:
                col = imgui.color_u32(1, 1, 0, 0.6 if r.held else 0.25)
                dl.add_rect((rect[0], rect[1]), (rect[2], rect[3]), col, thickness=2 * s)
                dl.add_text((rect[0] + 4 * s, rect[1] + 4 * s), col, r.name)
            if isinstance(r, Stick) and r.held:
                cx, cy = r.center
                dl.add_circle((cx, cy), r.radius_px, imgui.color_u32(1, 1, 1, 0.5), thickness=2 * s)
        for f in self.fingers.values():
            col = imgui.color_u32(0.3, 1, 0.4, 0.8) if f.owner is not None else imgui.color_u32(1, 0.3, 0.3, 0.8)
            dl.add_circle_filled((f.x, f.y), 18 * s, col)
            dl.add_line((f.start_x, f.start_y), (f.x, f.y), col, 2 * s)
            dl.add_text((f.x + 22 * s, f.y - 8 * s), imgui.color_u32(1, 1, 1),
                        f"{f.id}: {_owner_name(f.owner)}")


def _owner_name(owner):
    if owner is None:
        return "nobody"
    return getattr(owner, "name", None) or type(owner).__name__


def layer(view):
    """The view's TouchLayer (made on first use; Dear ImGui and the cameras share it)."""
    tl = getattr(view, "_touch_layer", None)
    if tl is None:
        tl = TouchLayer(view)
        view._touch_layer = tl
    return tl
