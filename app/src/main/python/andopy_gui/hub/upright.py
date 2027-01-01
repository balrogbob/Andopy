"""An arcade cabinet's shape, for the hub's game room: nothing's drawn or loaded here (hub/arcade.py plays on it).

    upright.solid(colour, second)             # a hifi Solid: its foot's middle at 0, its front to +z
    upright.PANEL, SCREEN, SIGN               # matrices, from each of those (its middle, +z or +y out of it) to it
    upright.BUTTONS                           # {gamepad button: (what's on it, colour, x, z on the panel, radius)}
"""
import numpy as np

from procibattle.hifi.geo import Solid, place

WIDE = 0.74
SIDE = ((-0.42, 0.0), (0.27, 0.0), (0.27, 0.78), (0.47, 0.90), (0.47, 0.985), (0.16, 1.075), (0.04, 1.60),
        (0.27, 1.68), (0.27, 1.90), (-0.42, 1.90))                     # its sides, (z, y)
# what's solid of it, (y from, to, z from, to): it keeps whoever stands there off, and lets their hands at the panel
HARD = ((0.0, 0.72, -0.42, 0.42), (0.72, 1.90, -0.42, -0.02), (1.68, 1.90, -0.02, 0.27))
PANEL = place((0, 1.034, 0.295), pitch=16.2)             # the stick and the buttons: +y out of it, +z to the player
DEEP = 0.33
SCREEN = place((0, 1.335, 0.104), pitch=-12.9)
GLASS = 0.60, 0.45                                       # how wide and high that is
SIGN = place((0, 1.79, 0.262))
BOARD = 0.67, 0.20
STICK = (-0.19, 0.012)                                   # where it comes out of the panel (x, z)
TALL, LEAN = 0.085, 17.0                                 # from there to its ball; degrees it goes, each way
BUTTONS = {"x": ("X", (0.20, 0.45, 1.00), 0.035, -0.028, 0.0235), "y": ("Y", (1.00, 0.78, 0.12), 0.120, -0.044, 0.0235),
           "rb": ("RB", (0.95, 0.95, 0.98), 0.205, -0.044, 0.0235),
           "a": ("A", (0.15, 0.80, 0.35), 0.035, 0.052, 0.0235),
           "b": ("B", (0.95, 0.20, 0.20), 0.120, 0.036, 0.0235), "rt": ("RT", (0.75, 0.35, 1.0), 0.205, 0.036, 0.0235),
           "start": ("START", (1.0, 1.0, 1.0), -0.285, -0.115, 0.0145),
           "games": ("GAMES", (1.0, 0.62, 0.20), 0.285, -0.115, 0.0145)}
DARK, BLACK = ("composite", (0.045, 0.045, 0.055)), ("rubber", (0.02, 0.02, 0.025))
STEEL = ("metal", (0.62, 0.63, 0.66))


def _side(s, x, out, look):
    """One face of a side: x, which way it faces (out), its looks."""
    a = np.array(SIDE)
    m = np.array((-0.08, 0.95))
    for p, q in zip(a, np.roll(a, -1, 0)):
        t = [(x, m[1], m[0]), (x, p[1], p[0]), (x, q[1], q[0])]
        n = np.cross(np.subtract(t[1], t[0]), np.subtract(t[2], t[0]))
        s.add(t if n[0] * out > 0 else t[::-1], [(out, 0, 0)] * 3, look, [[0, 1, 2]])


def _stripes(s, x, out, colours):
    """What's painted on a side: bands that sweep up from its foot to the sign, and a sun behind them."""
    x = x + out * 0.0012

    def face(points, look, lift):
        p = [(x + out * lift, y, z) for z, y in points]
        n = np.cross(np.subtract(p[1], p[0]), np.subtract(p[2], p[0]))
        s.quads([p if n[0] * out > 0 else p[::-1]], look)
    a = np.linspace(0, 2 * np.pi, 33)
    for t, u in zip(a, a[1:]):
        face([(-0.12, 1.36), (-0.12 + 0.17 * np.cos(t), 1.36 + 0.17 * np.sin(t)),
              (-0.12 + 0.17 * np.cos(u), 1.36 + 0.17 * np.sin(u)), (-0.12, 1.36)], ("paint", colours[1]), 0.0)
    path = [(0.20, 0.10), (0.12, 0.62), (-0.06, 1.02), (-0.24, 1.34), (-0.33, 1.80)]
    for i, look in enumerate((colours[1], colours[2], colours[1])):
        d = 0.075 * i
        for (z0, y0), (z1, y1) in zip(path, path[1:]):
            w0, w1 = (0.052 * (0.45 + 0.55 * (1 - y / 1.9)) for y in (y0, y1))
            k0, k1 = (d * (0.45 + 0.55 * (1 - y / 1.9)) for y in (y0, y1))
            face([(z0 - k0, y0), (z0 - k0 - w0, y0), (z1 - k1 - w1, y1), (z1 - k1, y1)], ("paint", look),
                 0.0008 * (i + 1))


def solid(colour=(0.40, 0.09, 0.14), second=(0.95, 0.62, 0.20), third=(0.96, 0.92, 0.82)):
    """The cabinet, without what moves or shines: the stick, the buttons, the picture and the sign."""
    s, w, t = Solid(), WIDE / 2, 0.022
    for q in (-1, 1):
        _side(s, q * w, q, ("paint", colour))
        _side(s, q * (w - t), -q, BLACK)
        _stripes(s, q * w, q, (colour, second, third))
        rim = [(q * (w - t / 2), y, z) for z, y in SIDE]
        s.tube([*rim, rim[0]], t / 2 + 0.002, ("paint", second), 8, smooth=False)
    k = w - t
    looks = {2: ("paint", colour), 4: ("composite", (0.06, 0.06, 0.075)), 5: BLACK, 6: BLACK}
    a = [((z * 0.985 - 0.004), y) for z, y in SIDE]      # (what's between the sides is a little further in)
    for i, ((z0, y0), (z1, y1)) in enumerate(zip(a, a[1:] + a[:1])):
        s.quads([[(-k, y0, z0), (k, y0, z0), (k, y1, z1), (-k, y1, z1)]], looks.get(i, DARK))
    d = SCREEN                                           # the frame round the glass, and the glass's dark back
    gw, gh = GLASS
    s.box((gw + 0.02, gh + 0.02, 0.004), BLACK, 0, (0, 0, -0.004), matrix=d)
    for q in (-1, 1):
        s.box((0.035, gh + 0.05, 0.03), DARK, 0.008, (q * (gw / 2 + 0.018), 0, 0.004), matrix=d)
        s.box((gw + 0.07, 0.030, 0.03), DARK, 0.008, (0, q * (gh / 2 + 0.015), 0.004), matrix=d)
    s.box((BOARD[0] + 0.02, 0.012, 0.02), STEEL, 0.004, (0, BOARD[1] / 2 + 0.006, 0.0), matrix=SIGN)
    s.box((BOARD[0] + 0.02, 0.012, 0.02), STEEL, 0.004, (0, -BOARD[1] / 2 - 0.006, 0.0), matrix=SIGN)
    s.box((0.36, 0.42, 0.012), BLACK, 0.006, (0, 0.42, 0.268))               # the coin door
    for q in (-1, 1):
        s.box((0.13, 0.17, 0.012), DARK, 0.006, (q * 0.08, 0.50, 0.276))
        s.box((0.008, 0.05, 0.004), STEEL, 0, (q * 0.08, 0.53, 0.283))
        s.box((0.045, 0.045, 0.006), ("lit", (1.0, 0.45, 0.15), 1.1), 0.003, (q * 0.08, 0.46, 0.283))
        s.box((0.20, 0.006, 0.03), STEEL, 0, (q * 0.17, 1.640, 0.158))
    s.lathe([(0.0, 0.004), (0.036, 0.004), (0.040, 0.0), (0.040, -0.004)], BLACK, 24,
            PANEL @ place((STICK[0], 0.0, STICK[1])))
    for what, c, x, z, r in BUTTONS.values():
        s.lathe([(r + 0.003, 0.005), (r + 0.006, 0.004), (r + 0.008, -0.002)], BLACK, 20, PANEL @ place((x, 0.0, z)))
    return s


def stick():
    """The stick: its foot at 0, up +y."""
    s = Solid()
    s.tube([(0, -0.02, 0), (0, TALL - 0.01, 0)], 0.0055, STEEL, 10)
    s.lathe([(0.0, 0.018), (0.011, 0.012), (0.017, 0.004), (0.019, 0.0)], BLACK, 16)
    s.ball(0.0235, ("paint", (0.85, 0.05, 0.06)), (0, TALL, 0), 14, 20)
    return s
