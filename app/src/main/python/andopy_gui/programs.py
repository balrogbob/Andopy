"""Other programs' windows on this computer: their pictures as they change, and keys and a mouse for them. For the TV in
the hub's game room (hub/tv.py), or a program of your own.

    from andopy_gui import programs
    for w in programs.windows():              # those that can be shown: w.id, w.title, w.name (its program)
        print(w)
    c = programs.Capture(w.id)                # takes its picture, in a thread, until c.stop()
    a = c.take()                              # a new one: (height, width, 4) uint8, blue first, or None; good till
                                              # the next take()
    p = programs.Player(w.id)                 # plays it
    p.focus(); p.keys({"up", "z"}); p.point(0.5, 0.5); p.button(0, True); p.release()

Only the window that's asked for is ever looked at. Keys and clicks go to whatever is in front, so nothing is sent
unless that's the window itself. On Windows it's Windows' own capture (10, version 1903, or later; an older way
where there's none), on Linux X11's, on a Mac its window list's: macOS asks first whether this program may see the
screen, and use the keyboard. A film that's protected against being copied shows as black.
"""
import ctypes
import math
import os
import sys
import threading
import time
from ctypes import byref, c_int, c_long, c_uint, c_uint32, c_ulong, c_void_p

import numpy as np

__all__ = ["Window", "Capture", "Player", "windows", "can", "KEYS"]

# keys by name: (scan code, whether it's one of the grey ones; X11's keysym)
KEYS = {"escape": (0x01, 0, 0xff1b), "backspace": (0x0e, 0, 0xff08), "tab": (0x0f, 0, 0xff09),
        "enter": (0x1c, 0, 0xff0d), "ctrl": (0x1d, 0, 0xffe3), "shift": (0x2a, 0, 0xffe1),
        "right shift": (0x36, 0, 0xffe2),
        "alt": (0x38, 0, 0xffe9), "space": (0x39, 0, 0x20), "up": (0x48, 1, 0xff52), "left": (0x4b, 1, 0xff51),
        "right": (0x4d, 1, 0xff53), "down": (0x50, 1, 0xff54), "home": (0x47, 1, 0xff50), "end": (0x4f, 1, 0xff57),
        "delete": (0x53, 1, 0xffff)}
for _first, _row in ((0x02, "1234567890"), (0x10, "qwertyuiop"), (0x1e, "asdfghjkl"), (0x2c, "zxcvbnm")):
    KEYS.update({_c: (_first + _i, 0, ord(_c)) for _i, _c in enumerate(_row)})
KEYS.update({f"f{_i + 1}": (0x3b + _i if _i < 10 else 0x4d + _i, 0, 0xffbe + _i) for _i in range(12)})
BIG = 2600 * 1500                                        # more pixels than this are fetched half as often


class Window:
    """A window: id, title, and name, its program's. menu: it's a menu, a list or a hint, over another of its own."""

    def __init__(self, id_, title, name="", menu=False):
        self.id, self.title, self.name, self.menu = id_, title, name, menu

    def __repr__(self):
        return f"<Window {self.id:#x} {self.title!r} of {self.name or '?'}>"


# --------------------------------------------------------------------------- Windows
def _guid(text):
    a = text.replace("-", "").replace("_", "")
    v = bytes.fromhex(a)
    return (ctypes.c_ubyte * 16)(*v[3::-1], *v[5:3:-1], *v[7:5:-1], *v[8:])


class _Size(ctypes.Structure):
    _fields_ = [("w", ctypes.c_int32), ("h", ctypes.c_int32)]


class _Rect(ctypes.Structure):
    _fields_ = [(k, ctypes.c_int32) for k in ("x0", "y0", "x1", "y1")]


class _Mapped(ctypes.Structure):
    _fields_ = [("data", c_void_p), ("row", c_uint32), ("depth", c_uint32)]


class _Mouse(ctypes.Structure):
    _fields_ = [("dx", ctypes.c_int32), ("dy", ctypes.c_int32), ("data", c_uint32), ("flags", c_uint32),
                ("time", c_uint32), ("extra", c_void_p)]


class _Key(ctypes.Structure):
    _fields_ = [("vk", ctypes.c_uint16), ("scan", ctypes.c_uint16), ("flags", c_uint32), ("time", c_uint32),
                ("extra", c_void_p)]


class _Input(ctypes.Structure):
    class _Of(ctypes.Union):
        _fields_ = [("mouse", _Mouse), ("key", _Key)]
    _fields_ = [("type", c_uint32), ("of", _Of)]


class _Com:
    """A COM object: its methods by their places in its table."""

    def __init__(self, p):
        self.p = p

    def call(self, n, kinds, *args):
        table = ctypes.cast(self.p, ctypes.POINTER(ctypes.POINTER(c_void_p))).contents
        r = ctypes.WINFUNCTYPE(c_long, c_void_p, *kinds)(table[n])(self.p, *args)
        if r < 0:
            raise OSError(f"{r & 0xffffffff:#010x}")
        return r

    def tell(self, n, kinds, *args):
        """A method that gives nothing back."""
        table = ctypes.cast(self.p, ctypes.POINTER(ctypes.POINTER(c_void_p))).contents
        ctypes.WINFUNCTYPE(None, c_void_p, *kinds)(table[n])(self.p, *args)

    def get(self, n, kinds=(), *args):
        """A method that gives an object, last of what it takes."""
        out = c_void_p()
        self.call(n, (*kinds, c_void_p), *args, byref(out))
        return _Com(out) if out.value else None

    def ask(self, iid):
        return self.get(0, (c_void_p,), _guid(iid))

    def free(self):
        if self.p:
            self.tell(2, ())                             # (how many hold it still)
            self.p = None


class _Win:
    """How it's done on Windows."""
    ITEM, POOL = "Windows.Graphics.Capture.GraphicsCaptureItem", "Windows.Graphics.Capture.Direct3D11CaptureFramePool"

    def __init__(self):
        self.usage = None                                # COM's word that it stays
        W = ctypes.WinDLL
        self.user, self.gdi, self.kernel, self.dwm = W("user32"), W("gdi32"), W("kernel32"), W("dwmapi")
        u, H = self.user, c_void_p
        self.each = ctypes.WINFUNCTYPE(c_int, H, H)
        for f, result, takes in (
                (u.EnumWindows, c_int, (self.each, H)), (u.IsWindowVisible, c_int, (H,)), (u.IsWindow, c_int, (H,)),
                (u.IsIconic, c_int, (H,)), (u.GetWindowTextW, c_int, (H, ctypes.c_wchar_p, c_int)),
                (u.GetClassNameW, c_int, (H, ctypes.c_wchar_p, c_int)), (u.GetWindow, H, (H, c_uint)),
                (u.GetWindowLongW, c_long, (H, c_int)), (u.GetWindowThreadProcessId, c_uint32, (H, c_void_p)),
                (u.GetForegroundWindow, H, ()), (u.SetForegroundWindow, c_int, (H,)),
                (u.BringWindowToTop, c_int, (H,)), (u.GetAncestor, H, (H, c_uint)),
                (u.ShowWindow, c_int, (H, c_int)), (u.GetClientRect, c_int, (H, c_void_p)),
                (u.ClientToScreen, c_int, (H, c_void_p)), (u.WindowFromPoint, H, (_Size,)),
                (u.SendInput, c_uint, (c_uint, c_void_p, c_int)), (u.GetSystemMetrics, c_int, (c_int,)),
                (u.GetDC, H, (H,)), (u.ReleaseDC, c_int, (H, H)), (u.PrintWindow, c_int, (H, H, c_uint)),
                (self.gdi.CreateCompatibleDC, H, (H,)), (self.gdi.SelectObject, H, (H, H)),
                (self.gdi.DeleteObject, c_int, (H,)), (self.gdi.DeleteDC, c_int, (H,)),
                (self.gdi.CreateDIBSection, H, (H, H, c_uint, c_void_p, H, c_uint32)),
                (self.kernel.OpenProcess, H, (c_uint32, c_int, c_uint32)), (self.kernel.CloseHandle, c_int, (H,)),
                (self.kernel.QueryFullProcessImageNameW, c_int, (H, c_uint32, ctypes.c_wchar_p, c_void_p)),
                (self.dwm.DwmGetWindowAttribute, c_long, (H, c_uint32, c_void_p, c_uint32))):
            f.restype, f.argtypes = result, takes

    # ------------------------------------------------------------------ which there are
    def pid(self, w):
        n = c_uint32()
        self.user.GetWindowThreadProcessId(w, byref(n))
        return n.value

    def program(self, pid):
        h = self.kernel.OpenProcess(0x1000, 0, pid)      # (no more than what it's called)
        if not h:
            return ""
        text, n = ctypes.create_unicode_buffer(1024), c_uint32(1024)
        ok = self.kernel.QueryFullProcessImageNameW(h, 0, text, byref(n))
        self.kernel.CloseHandle(h)
        return os.path.splitext(text.value.replace("\\", "/").rsplit("/", 1)[-1])[0] if ok else ""

    def there(self):
        return []                                        # (it's known whose each is)

    def windows(self, of=None, before=()):
        out, u = [], self.user

        def one(w, _):
            text, kind = ctypes.create_unicode_buffer(400), ctypes.create_unicode_buffer(100)
            u.GetWindowTextW(w, text, 400)
            u.GetClassNameW(w, kind, 100)
            style, hidden = u.GetWindowLongW(w, -20), c_uint32()
            self.dwm.DwmGetWindowAttribute(w, 14, byref(hidden), 4)       # (on another desktop, or asleep)
            if of is not None:
                if self.pid(w) in of and u.IsWindowVisible(w) and not hidden.value and self.client(w)[2] > 1:
                    menu = kind.value == "#32768" or not text.value or style & 0x80 and not style & 0x100
                    out.append(Window(w, text.value, "", bool(menu)))
            elif u.IsWindowVisible(w) and text.value and not hidden.value and not style & 0x80 and \
                    (not u.GetWindow(w, 4) or style & 0x40000) and kind.value not in ("Progman", "WorkerW") and \
                    self.pid(w) != os.getpid():
                out.append(Window(w, text.value, self.program(self.pid(w))))
            return 1
        keep = self.each(one)
        u.EnumWindows(keep, None)
        return out

    def state(self, w):
        return "closed" if not self.user.IsWindow(w) else "hidden" if self.user.IsIconic(w) else "there"

    def client(self, w):
        """(x, y, width, height) of what's inside its frame, on the screen."""
        r, p = _Rect(), _Size()
        self.user.GetClientRect(w, byref(r))
        self.user.ClientToScreen(w, byref(p))
        return p.w, p.h, r.x1, r.y1

    # ------------------------------------------------------------------ its picture
    def pictures(self, c):
        """Until c's stopped: c.put(address, bytes to a row, (left, top, right, bottom)) for each."""
        why = None
        try:
            combase = ctypes.WinDLL("combase")
            if self.usage is None:                       # COM stays for good: were ours the last thread to leave it,
                self.usage = c_void_p()                  # Windows would unload the capture's own code, whose threads
                combase.CoIncrementMTAUsage(byref(self.usage))      # may still be in it; and that's a crash
            combase.RoInitialize(1)
            free = []
            try:
                return self._modern(c, combase, free)
            finally:
                for q in reversed(free):
                    try:
                        q.free()
                    except OSError:
                        pass
                combase.RoUninitialize()
        except (OSError, AttributeError) as e:           # (an older Windows, or a window it won't do)
            why = e
        if c.running and self.state(c.id) != "closed":
            c.why = f"({why})"
            self._plain(c)

    def _factory(self, combase, name, iid):
        s, out = c_void_p(), c_void_p()
        combase.WindowsCreateString.argtypes = ctypes.c_wchar_p, c_uint32, c_void_p
        combase.RoGetActivationFactory.argtypes = c_void_p, c_void_p, c_void_p
        combase.WindowsDeleteString.argtypes = c_void_p,
        combase.WindowsCreateString(name, len(name), byref(s))
        r = combase.RoGetActivationFactory(s, _guid(iid), byref(out))
        combase.WindowsDeleteString(s)
        if r < 0:
            raise OSError(f"{name}: {r & 0xffffffff:#010x}")
        return _Com(out)

    def _modern(self, c, combase, free):
        """Windows.Graphics.Capture, on a Direct3D 11 device of its own."""
        def keep(q):
            free.append(q)
            return q
        d3d, V, U, Z = ctypes.WinDLL("d3d11"), c_void_p, c_uint32, _Size
        for kind in (1, 5):                              # the graphics card's, or one that's all software
            dev, ctx = c_void_p(), c_void_p()
            r = d3d.D3D11CreateDevice(None, kind, None, 0x20, None, 0, 7, byref(dev), None, byref(ctx))
            if r >= 0:
                break
        else:
            raise OSError(f"no Direct3D 11: {r & 0xffffffff:#010x}")
        dev, ctx = keep(_Com(dev)), keep(_Com(ctx))
        dxgi, given = keep(dev.ask("54ec77fa-1377-44e6-8c32-88fd5f44c84c")), c_void_p()
        d3d.CreateDirect3D11DeviceFromDXGIDevice.argtypes = V, V
        r = d3d.CreateDirect3D11DeviceFromDXGIDevice(dxgi.p, byref(given))
        if r < 0:
            raise OSError(f"no device for it: {r & 0xffffffff:#010x}")
        device = keep(keep(_Com(given)).ask("a37624ab-8d5f-4650-9d3e-9eae3d9bc670"))
        make = keep(self._factory(combase, self.ITEM, "3628e81b-3cac-4c60-b7f4-23ce0e0c3356"))
        item = keep(make.get(3, (V, V), c.id, _guid("79c3f95b-31f7-4ec2-a464-632ef5d30760")))
        size = Z()
        item.call(7, (V,), byref(size))
        pools = keep(self._factory(combase, self.POOL, "589b103f-6bbc-5df5-a991-02e28b3b66d5"))
        pool = keep(pools.get(6, (V, c_int, c_int, Z), device.p, 87, 2, size))
        session = keep(pool.get(10, (V,), item.p))
        for iid, n in (("f2cdd966-22ae-5ea1-9596-3a289344c3be", 7),):     # no yellow line round it, if we may
            try:
                more = keep(session.ask(iid))
                more.call(n, (ctypes.c_ubyte,), 0)
            except OSError:
                pass
        session.call(6, ())
        copy, copied = None, None
        try:
            while c.running:
                frame = pool.get(7)
                if frame is None:
                    if self.state(c.id) == "closed":
                        return
                    time.sleep(0.003)
                    continue
                parts = [frame]
                try:
                    now = Z()
                    frame.call(8, (V,), byref(now))
                    surface = frame.get(6)
                    parts.append(surface)
                    access = surface.ask("a9b3d012-3df2-4ee3-b8d1-8695f457d3c1")
                    parts.append(access)
                    tex = access.get(3, (V,), _guid("6f15aaf2-d208-4e89-9ab4-489535d34f9c"))
                    parts.append(tex)
                    how = (U * 11)()
                    tex.tell(10, (V,), how)
                    if copied != (how[0], how[1]):
                        if copy is not None:
                            copy.free()
                        copied = how[0], how[1]
                        how[2], how[3], how[7], how[8], how[9], how[10] = 1, 1, 3, 0, 0x20000, 0
                        copy = dev.get(5, (V, V), how, None)
                    ctx.tell(47, (V, V), copy.p, tex.p)
                    m = _Mapped()
                    ctx.call(14, (V, U, U, U, V), copy.p, 0, 1, 0, byref(m))
                    w, h = min(copied[0], now.w), min(copied[1], now.h)
                    try:
                        c.put(m.data, m.row, self._inside(c.id, w, h))
                    finally:
                        ctx.tell(15, (V, U), copy.p, 0)
                    if (now.w, now.h) != (size.w, size.h) and now.w > 0 and now.h > 0:
                        size = Z(now.w, now.h)
                        pool.call(6, (V, c_int, c_int, Z), device.p, 87, 2, size)
                finally:
                    for q in reversed(parts):
                        q.free()
                c.wait()
        finally:
            if copy is not None:
                copy.free()
            for q in (session, pool):                    # (they go on until they're closed)
                try:
                    q.ask("30d5a829-7fa4-4026-83bb-d75bae4ea99e").call(6, ())
                except OSError:
                    pass

    def _inside(self, w, wide, high):
        """Where, in a picture of all of a window, what's inside its frame is."""
        r = _Rect()
        if self.dwm.DwmGetWindowAttribute(w, 9, byref(r), 16) < 0:
            return 0, 0, wide, high
        x, y, cw, ch = self.client(w)
        x0, y0 = max(0, x - r.x0), max(0, y - r.y0)
        if cw < 8 or ch < 8 or x0 >= wide - 8 or y0 >= high - 8:
            return 0, 0, wide, high
        return x0, y0, min(wide, x0 + cw), min(high, y0 + ch)

    def _plain(self, c):
        """The older way: the window's asked to draw itself."""
        u, gdi, at, bits, bmp, size = self.user, self.gdi, None, c_void_p(), None, None
        screen = u.GetDC(None)
        at = gdi.CreateCompatibleDC(screen)
        try:
            while c.running and self.state(c.id) != "closed":
                _, _, w, h = self.client(c.id)
                if w > 7 and h > 7 and self.state(c.id) == "there":
                    if size != (w, h):
                        head = (ctypes.c_int32 * 10)(40, w, -h, 1 | 32 << 16)
                        new = gdi.CreateDIBSection(screen, head, 0, byref(bits), None, 0)
                        gdi.SelectObject(at, new)
                        if bmp:
                            gdi.DeleteObject(bmp)
                        bmp, size = new, (w, h)
                    if u.PrintWindow(c.id, at, 3):
                        c.put(bits.value, w * 4, (0, 0, w, h))
                c.wait()
        finally:
            gdi.DeleteDC(at)
            if bmp:
                gdi.DeleteObject(bmp)
            u.ReleaseDC(None, screen)

    # ------------------------------------------------------------------ playing it
    def front(self, w):
        f = self.user.GetForegroundWindow()
        return bool(f) and (f == w or self.user.GetAncestor(f, 3) == w)

    def focus(self, w):
        if self.user.IsIconic(w):
            self.user.ShowWindow(w, 9)
        self._mouse(1, 0, 0)                             # (only who had the last word may choose what's in front)
        self.user.SetForegroundWindow(w)
        self.user.BringWindowToTop(w)

    def _send(self, *inputs):
        a = (_Input * len(inputs))(*inputs)
        self.user.SendInput(len(inputs), a, ctypes.sizeof(_Input))

    def _mouse(self, flags, dx=0, dy=0, data=0):
        i = _Input(0)
        i.of.mouse = _Mouse(dx, dy, data & 0xffffffff, flags, 0, None)
        self._send(i)

    def key(self, name, down):
        code, grey, _ = KEYS[name]
        i = _Input(1)
        i.of.key = _Key(0, code, 8 | grey | (0 if down else 2), 0, None)
        self._send(i)

    def type(self, c):
        data = c.encode("utf-16-le")
        for up in (0, 2):
            for i in range(0, len(data), 2):
                a = _Input(1)
                a.of.key = _Key(0, data[i] | data[i + 1] << 8, 4 | up, 0, None)
                self._send(a)

    def nudge(self, dx, dy):
        self._mouse(1, dx, dy)

    def point(self, x, y):
        x0, y0, w, h = (self.user.GetSystemMetrics(n) for n in (76, 77, 78, 79))
        self._mouse(0xc001, int((x - x0 + 0.5) * 65536 / max(1, w)), int((y - y0 + 0.5) * 65536 / max(1, h)))

    def over(self, w, x, y):
        """Whether what's at a place on the screen is the window's own."""
        q = self.user.WindowFromPoint(_Size(x, y))
        return bool(q) and self.pid(q) == self.pid(w)

    def button(self, n, down):
        self._mouse(((2, 4), (8, 16), (32, 64))[n][0 if down else 1])

    def wheel(self, y):
        self._mouse(0x800, data=int(y * 120))


# --------------------------------------------------------------------------- Linux, with X11
class _XImage(ctypes.Structure):
    _fields_ = [("width", c_int), ("height", c_int), ("xoffset", c_int), ("format", c_int), ("data", c_void_p),
                ("byte_order", c_int), ("bitmap_unit", c_int), ("bitmap_bit_order", c_int), ("bitmap_pad", c_int),
                ("depth", c_int), ("row", c_int), ("bits", c_int)]


class _XLook(ctypes.Structure):
    _fields_ = [("x", c_int), ("y", c_int), ("w", c_int), ("h", c_int), ("border", c_int), ("depth", c_int),
                ("visual", c_void_p), ("root", c_ulong), ("kind", c_int), ("bits", c_int), ("win", c_int),
                ("store", c_int), ("planes", c_ulong), ("pixel", c_ulong), ("under", c_int), ("colours", c_ulong),
                ("installed", c_int), ("state", c_int), ("all", c_long), ("yours", c_long), ("not_", c_long),
                ("override", c_int), ("screen", c_void_p)]


class _XClient(ctypes.Structure):
    _fields_ = [("client", c_ulong), ("what", c_uint)]


class _XOwner(ctypes.Structure):
    _fields_ = [("of", _XClient), ("size", c_long), ("value", c_void_p)]


class _X:
    """How it's done with X11."""

    def __init__(self):
        L = ctypes.CDLL
        self.x, self.comp, self.test = L("libX11.so.6"), None, L("libXtst.so.6")
        try:
            self.comp = L("libXcomposite.so.1")
        except OSError:                                  # (then a window that's behind another shows that one, too)
            pass
        try:
            self.res = L("libXRes.so.1")
            self.res.XResQueryClientIds.argtypes = c_void_p, c_long, c_void_p, c_void_p, c_void_p
            self.res.XResGetClientPid.argtypes = (c_void_p,)
            self.res.XResClientIdsDestroy.argtypes = c_long, c_void_p
        except (OSError, AttributeError):                # (then only a window that says itself whose it is)
            self.res = None
        x, D, W, P = self.x, c_void_p, c_ulong, c_void_p
        x.XInitThreads()
        for f, result, takes in (
                (x.XOpenDisplay, D, (ctypes.c_char_p,)), (x.XCloseDisplay, c_int, (D,)),
                (x.XDefaultRootWindow, W, (D,)),
                (x.XQueryTree, c_int, (D, W, P, P, P, P)), (x.XFree, c_int, (P,)), (x.XSync, c_int, (D, c_int)),
                (x.XGetWindowAttributes, c_int, (D, W, P)), (x.XInternAtom, W, (D, ctypes.c_char_p, c_int)),
                (x.XGetWindowProperty, c_int, (D, W, W, c_long, c_long, c_int, W, P, P, P, P, P)),
                (x.XGetImage, ctypes.POINTER(_XImage), (D, W, c_int, c_int, c_uint, c_uint, c_ulong, c_int)),
                (x.XDestroyImage, c_int, (P,)), (x.XFreePixmap, c_int, (D, W)), (x.XRaiseWindow, c_int, (D, W)),
                (x.XGetInputFocus, c_int, (D, P, P)), (x.XSetInputFocus, c_int, (D, W, c_int, c_ulong)),
                (x.XTranslateCoordinates, c_int, (D, W, W, c_int, c_int, P, P, P)),
                (x.XKeysymToKeycode, ctypes.c_ubyte, (D, c_ulong)),
                (x.XkbKeycodeToKeysym, c_ulong, (D, ctypes.c_ubyte, c_int, c_int)), (x.XSetErrorHandler, P, (P,)),
                (self.test.XTestFakeKeyEvent, c_int, (D, c_uint, c_int, c_ulong)),
                (self.test.XTestFakeButtonEvent, c_int, (D, c_uint, c_int, c_ulong)),
                (self.test.XTestFakeMotionEvent, c_int, (D, c_int, c_int, c_int, c_ulong)),
                (self.test.XTestFakeRelativeMotionEvent, c_int, (D, c_int, c_int, c_ulong))):
            f.restype, f.argtypes = result, takes
        if self.comp is not None:
            self.comp.XCompositeRedirectWindow.argtypes = D, W, c_int
            self.comp.XCompositeUnredirectWindow.argtypes = D, W, c_int
            self.comp.XCompositeNameWindowPixmap.restype, self.comp.XCompositeNameWindowPixmap.argtypes = W, (D, W)
        self.quiet = ctypes.CFUNCTYPE(c_int, D, P)(lambda d, e: 0)
        x.XSetErrorHandler(ctypes.cast(self.quiet, P))   # (a window that has just gone is no reason to end)
        self.d = self.open()
        self.root = x.XDefaultRootWindow(self.d)

    def open(self):
        d = self.x.XOpenDisplay(None)
        if not d:
            raise OSError("there's no X11 display")
        return d

    def _read(self, w, name):
        """A property: bytes, or numbers."""
        kind, bits, n, left, data = c_ulong(), c_int(), c_ulong(), c_ulong(), c_void_p()
        atom = self.x.XInternAtom(self.d, name.encode(), 0)
        if self.x.XGetWindowProperty(self.d, w, atom, 0, 4096, 0, 0, byref(kind), byref(bits), byref(n), byref(left),
                                     byref(data)) or not data.value:
            return None
        out = list(ctypes.cast(data, ctypes.POINTER(c_ulong))[:n.value]) if bits.value == 32 else \
            ctypes.string_at(data, n.value)
        self.x.XFree(data)
        return out

    def _look(self, w, d=None):
        a = _XLook()
        return a if self.x.XGetWindowAttributes(d or self.d, w, byref(a)) else None

    def there(self):
        """All there are on the screen, whosesoever they are."""
        r, p, kids, n = c_ulong(), c_ulong(), c_void_p(), c_uint()
        self.x.XQueryTree(self.d, self.root, byref(r), byref(p), byref(kids), byref(n))
        ids = list(ctypes.cast(kids, ctypes.POINTER(c_ulong))[:n.value]) if kids.value else []
        if kids.value:
            self.x.XFree(kids)
        return ids

    def windows(self, of=None, before=()):
        ids = self._read(self.root, "_NET_CLIENT_LIST") if of is None else None
        if not isinstance(ids, list):                    # nobody looks after the windows: all there are
            ids = self.there()
        out = []
        for w in ids:
            a, title = self._look(w), self._read(w, "_NET_WM_NAME") or self._read(w, "WM_NAME")
            pid = (self._read(w, "_NET_WM_PID") or [0])[0]
            if of is not None:                           # (one that's in somebody's frame is a child of that)
                if w in before:
                    continue
                pid = self.pid(w)
                w, title, pid = (w, title, pid) if pid in of or title else self._framed(w, of)
                a = self._look(w)                        # (one that's nobody's, and new, will be its)
                if a is not None and a.state == 2 and a.kind == 1 and (pid in of or not pid) and a.w > 1 and a.h > 1:
                    title = title.decode("utf-8", "replace") if isinstance(title, bytes) else ""
                    out.append(Window(w, title, "", bool(a.override) or not title))
                continue
            if a is None or a.kind != 1 or not isinstance(title, bytes) or not title or pid == os.getpid():
                continue
            kind = self._read(w, "WM_CLASS")
            name = kind.split(b"\0")[0].decode("utf-8", "replace") if isinstance(kind, bytes) else ""
            out.append(Window(w, title.decode("utf-8", "replace"), name))
        return out

    def pid(self, w):
        """Whose a window is: as it says (Tk's don't), or as the server knows; 0 if neither."""
        said = self._read(w, "_NET_WM_PID")
        if said or self.res is None:
            return said[0] if said else 0
        ask, n, out = _XClient(w, 2), c_long(), c_void_p()
        if self.res.XResQueryClientIds(self.d, 1, byref(ask), byref(n), byref(out)) or not out.value:
            return 0
        pids = [self.res.XResGetClientPid(out.value + i * ctypes.sizeof(_XOwner)) for i in range(n.value)]
        self.res.XResClientIdsDestroy(n, out)
        return max([0, *pids])

    def _framed(self, w, of):
        """What's in a frame that a window manager has put round it: (window, title, pid)."""
        r, p, kids, n = c_ulong(), c_ulong(), c_void_p(), c_uint()
        if self.x.XQueryTree(self.d, w, byref(r), byref(p), byref(kids), byref(n)) and kids.value:
            ids = list(ctypes.cast(kids, ctypes.POINTER(c_ulong))[:n.value])
            self.x.XFree(kids)
            for k in ids:
                title = self._read(k, "_NET_WM_NAME") or self._read(k, "WM_NAME")
                if self.pid(k) in of or title:
                    return k, title, self.pid(k)
        return w, None, self.pid(w)

    def state(self, w, d=None):
        a = self._look(w, d)
        return "closed" if a is None else "there" if a.state == 2 else "hidden"

    def client(self, w):
        a, x, y, kid = self._look(w), c_int(), c_int(), c_ulong()
        if a is None:
            return 0, 0, 1, 1
        self.x.XTranslateCoordinates(self.d, w, self.root, 0, 0, byref(x), byref(y), byref(kid))
        return x.value, y.value, a.w, a.h

    def pictures(self, c):
        d, x, size, pix = self.open(), self.x, None, 0
        if self.comp is not None:
            self.comp.XCompositeRedirectWindow(d, c.id, 0)
        try:
            while c.running:
                a = self._look(c.id, d)
                if a is None:
                    return
                if a.state == 2:
                    if self.comp is not None and size != (a.w, a.h):
                        if pix:
                            x.XFreePixmap(d, pix)
                        pix, size = self.comp.XCompositeNameWindowPixmap(d, c.id), (a.w, a.h)
                    b = a.border if pix else 0
                    i = x.XGetImage(d, pix or c.id, b, b, a.w, a.h, 0xffffffff, 2)
                    if i:
                        q = i.contents
                        if q.bits == 32:
                            c.put(q.data, q.row, (0, 0, q.width, q.height))
                        x.XDestroyImage(i)
                else:
                    size = None
                c.wait()
        finally:
            if pix:
                x.XFreePixmap(d, pix)
            if self.comp is not None:
                self.comp.XCompositeUnredirectWindow(d, c.id, 0)
            x.XCloseDisplay(d)

    def front(self, w):
        now, how = c_ulong(), c_int()
        self.x.XGetInputFocus(self.d, byref(now), byref(how))
        return now.value == w or self._above(now.value, w)

    def _above(self, w, top):
        """Whether top is over w in the tree: a window's focus is often a child's."""
        for _ in range(8):
            if w in (0, 1, self.root):
                return False
            r, p, kids, n = c_ulong(), c_ulong(), c_void_p(), c_uint()
            if not self.x.XQueryTree(self.d, w, byref(r), byref(p), byref(kids), byref(n)):
                return False
            if kids.value:
                self.x.XFree(kids)
            w = p.value
            if w == top:
                return True
        return False

    def focus(self, w):
        self.x.XRaiseWindow(self.d, w)
        self.x.XSetInputFocus(self.d, w, 2, 0)
        self.x.XSync(self.d, 0)

    def key(self, name, down):
        self.test.XTestFakeKeyEvent(self.d, self.x.XKeysymToKeycode(self.d, KEYS[name][2]), int(down), 0)
        self.x.XSync(self.d, 0)

    def type(self, c):
        """A letter: with Shift, where the keyboard has it so. What isn't on it can't be typed."""
        sym = ord(c) if ord(c) < 0x100 else 0x1000000 | ord(c)
        code = self.x.XKeysymToKeycode(self.d, sym)
        if not code:
            return
        shift = self.x.XKeysymToKeycode(self.d, KEYS["shift"][2])
        up = self.x.XkbKeycodeToKeysym(self.d, code, 0, 0) != sym
        for k, down in ((shift, 1),) * up + ((code, 1), (code, 0)) + ((shift, 0),) * up:
            self.test.XTestFakeKeyEvent(self.d, k, down, 0)
        self.x.XSync(self.d, 0)

    def nudge(self, dx, dy):
        self.test.XTestFakeRelativeMotionEvent(self.d, dx, dy, 0)
        self.x.XSync(self.d, 0)

    def point(self, x, y):
        self.test.XTestFakeMotionEvent(self.d, -1, x, y, 0)
        self.x.XSync(self.d, 0)

    def over(self, w, x, y):
        kid, at = c_ulong(), self.root
        px, py = c_int(), c_int()
        for _ in range(12):                              # down the tree, to what's on top there
            self.x.XTranslateCoordinates(self.d, self.root, at, x, y, byref(px), byref(py), byref(kid))
            if kid.value == w:
                return True
            if not kid.value:
                return False
            at = kid.value
        return False

    def button(self, n, down):
        self.test.XTestFakeButtonEvent(self.d, (1, 3, 2)[n], int(down), 0)
        self.x.XSync(self.d, 0)

    def wheel(self, y):
        for down in (1, 0):
            self.test.XTestFakeButtonEvent(self.d, 4 if y > 0 else 5, down, 0)
        self.x.XSync(self.d, 0)


# --------------------------------------------------------------------------- macOS
class _Point(ctypes.Structure):
    _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]


class _Box(ctypes.Structure):
    _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double), ("w", ctypes.c_double), ("h", ctypes.c_double)]


class _Mac:
    """How it's done on a Mac: Core Graphics' list of windows, and its events. A window's shown with its title bar."""
    # its own numbers for the keys
    CODES = {"escape": 53, "backspace": 51, "tab": 48, "enter": 36, "ctrl": 59, "shift": 56, "right shift": 60,
             "alt": 58, "space": 49, "up": 126, "left": 123, "right": 124, "down": 125, "home": 115, "end": 119,
             "delete": 117}
    CODES.update(zip("asdfhgzxcv", range(10)), b=11, q=12, w=13, e=14, r=15, y=16, t=17, o=31, u=32, i=34, p=35, l=37,
                 j=38, k=40, n=45, m=46)
    CODES.update(zip("1234567890", (18, 19, 20, 21, 23, 22, 26, 28, 25, 29)))
    CODES.update(zip((f"f{i}" for i in range(1, 13)), (122, 120, 99, 118, 96, 97, 98, 100, 101, 109, 103, 111)))
    FLAGS = {"shift": 0x20000, "right shift": 0x20000, "ctrl": 0x40000, "alt": 0x80000}

    def __init__(self):
        at = "/System/Library/Frameworks/%s.framework/%s"
        self.cg = ctypes.CDLL(at % (("CoreGraphics", ) * 2))
        self.cf = ctypes.CDLL(at % (("CoreFoundation", ) * 2))
        ctypes.CDLL(at % (("AppKit", ) * 2))
        self.objc = ctypes.CDLL("/usr/lib/libobjc.dylib")
        g, f, P, U = self.cg, self.cf, c_void_p, c_uint32
        for fn, result, takes in (
                (g.CGWindowListCopyWindowInfo, P, (U, U)), (g.CGWindowListCreateImage, P, (_Box, U, U, U)),
                (g.CGRectMakeWithDictionaryRepresentation, ctypes.c_bool, (P, P)),
                (g.CGImageGetDataProvider, P, (P,)), (g.CGDataProviderCopyData, P, (P,)),
                (g.CGImageRelease, None, (P,)),
                (g.CGImageGetWidth, ctypes.c_size_t, (P,)), (g.CGImageGetHeight, ctypes.c_size_t, (P,)),
                (g.CGImageGetBytesPerRow, ctypes.c_size_t, (P,)), (g.CGImageGetBitsPerPixel, ctypes.c_size_t, (P,)),
                (g.CGEventCreate, P, (P,)), (g.CGEventGetLocation, _Point, (P,)), (g.CGEventPost, None, (U, P)),
                (g.CGEventCreateKeyboardEvent, P, (P, ctypes.c_uint16, ctypes.c_bool)),
                (g.CGEventSetFlags, None, (P, ctypes.c_uint64)),
                (g.CGEventKeyboardSetUnicodeString, None, (P, c_ulong, P)),
                (g.CGEventCreateMouseEvent, P, (P, U, _Point, U)),
                (g.CGEventSetIntegerValueField, None, (P, U, ctypes.c_int64)),
                (g.CGEventCreateScrollWheelEvent2, P, (P, U, U, ctypes.c_int32, ctypes.c_int32, ctypes.c_int32)),
                (f.CFArrayGetCount, c_long, (P,)), (f.CFArrayGetValueAtIndex, P, (P, c_long)),
                (f.CFDictionaryGetValue, P, (P, P)), (f.CFNumberGetValue, ctypes.c_bool, (P, c_long, P)),
                (f.CFStringCreateWithCString, P, (P, ctypes.c_char_p, U)),
                (f.CFStringGetCString, ctypes.c_bool, (P, ctypes.c_char_p, c_long, U)),
                (f.CFDataGetBytePtr, P, (P,)), (f.CFRelease, None, (P,)),
                (self.objc.objc_getClass, P, (ctypes.c_char_p,)), (self.objc.sel_registerName, P, (ctypes.c_char_p,))):
            fn.restype, fn.argtypes = result, takes
        self.names = {n: f.CFStringCreateWithCString(None, b"kCGWindow" + n.encode(), 0x08000100) for n in
                      ("Number", "OwnerPID", "Layer", "Name", "OwnerName", "Bounds", "IsOnscreen", "Alpha")}
        self.held, self.mouse = 0, 0                     # Shift and the like; the button that's down, and one
        try:
            ask, may = g.CGRequestScreenCaptureAccess, g.CGPreflightScreenCaptureAccess
        except AttributeError:                           # (before 10.15 nobody was asked)
            return
        ask.restype = may.restype = ctypes.c_bool
        if not may():
            ask()
            raise OSError("allow it in System Settings, Privacy & Security, both under Screen Recording and under "
                          "Accessibility, and start this again")

    # ------------------------------------------------------------------ which there are
    def _list(self, how=1 | 16, w=0):
        """[{what's known of a window}], from the front to the back: all on the screen, or (how: 8) just w."""
        f, out = self.cf, []
        all_ = self.cg.CGWindowListCopyWindowInfo(how, w)
        if not all_:
            return out
        for i in range(f.CFArrayGetCount(all_)):
            d, one = f.CFArrayGetValueAtIndex(all_, i), {}
            for n, key in self.names.items():
                v = f.CFDictionaryGetValue(d, key)
                if n in ("Name", "OwnerName"):
                    text = ctypes.create_string_buffer(1024)
                    one[n] = text.value.decode("utf-8", "replace") if v and f.CFStringGetCString(
                        v, text, 1024, 0x08000100) else ""
                elif n == "Bounds":
                    one[n] = _Box()
                    if v:
                        self.cg.CGRectMakeWithDictionaryRepresentation(v, byref(one[n]))
                elif n == "IsOnscreen":
                    one[n] = bool(v)
                else:
                    number = ctypes.c_double(1.0 if n == "Alpha" else 0.0)
                    if v:
                        f.CFNumberGetValue(v, 13, byref(number))         # (as a double)
                    one[n] = number.value if n == "Alpha" else int(number.value)
            out.append(one)
        f.CFRelease(all_)
        return out

    def there(self):
        return []                                        # (it's known whose each is)

    def windows(self, of=None, before=()):
        out = []
        for q in self._list():
            title, box = q["Name"], q["Bounds"]
            if box.w < 2 or box.h < 2 or q["Alpha"] <= 0.0:
                continue
            if of is not None:
                if q["OwnerPID"] in of and q["Layer"] >= 0:
                    out.append(Window(q["Number"], title, q["OwnerName"], q["Layer"] > 0 or not title))
            elif q["Layer"] == 0 and title and q["OwnerPID"] != os.getpid():
                out.append(Window(q["Number"], title, q["OwnerName"]))
        return out

    def state(self, w):
        q = self._list(8, w)
        return "closed" if not q else "there" if q[0]["IsOnscreen"] else "hidden"

    def client(self, w):
        q = self._list(8, w)
        b = q[0]["Bounds"] if q else _Box(0, 0, 1, 1)
        return int(b.x), int(b.y), max(1, int(b.w)), max(1, int(b.h))

    def pictures(self, c):
        g, f, all_of_it = self.cg, self.cf, _Box(math.inf, math.inf, 0, 0)
        while c.running:
            state = self.state(c.id)
            if state == "closed":
                return
            i = g.CGWindowListCreateImage(all_of_it, 8, c.id, 1 | 16) if state == "there" else None
            if i:                                        # (no shadow round it, and a dot to a point)
                data = g.CGDataProviderCopyData(g.CGImageGetDataProvider(i))
                if data:
                    if g.CGImageGetBitsPerPixel(i) == 32:
                        c.put(f.CFDataGetBytePtr(data), g.CGImageGetBytesPerRow(i),
                              (0, 0, g.CGImageGetWidth(i), g.CGImageGetHeight(i)))
                    f.CFRelease(data)
                g.CGImageRelease(i)
            c.wait()

    # ------------------------------------------------------------------ played
    def front(self, w):
        return next((q["Number"] == w for q in self._list() if q["Layer"] == 0 and q["Alpha"] > 0.0), False)

    def _tell(self, to, what, result, *args):
        """Objective-C's way of asking: args: (its type, the value)."""
        call = ctypes.CFUNCTYPE(result, c_void_p, c_void_p, *(t for t, _ in args))(("objc_msgSend", self.objc))
        return call(to, self.objc.sel_registerName(what), *(v for _, v in args))

    def focus(self, w):
        q = self._list(8, w)
        app = q and self._tell(self.objc.objc_getClass(b"NSRunningApplication"),
                               b"runningApplicationWithProcessIdentifier:", c_void_p, (c_int, q[0]["OwnerPID"]))
        if app:
            self._tell(app, b"activateWithOptions:", ctypes.c_bool, (c_ulong, 3))

    def _post(self, e):
        if e:
            self.cg.CGEventPost(0, e)
            self.cf.CFRelease(e)

    def key(self, name, down):
        flag = self.FLAGS.get(name, 0)
        self.held = self.held | flag if down else self.held & ~flag
        e = self.cg.CGEventCreateKeyboardEvent(None, self.CODES[name], bool(down))
        self.cg.CGEventSetFlags(e, self.held)
        self._post(e)

    def type(self, c):
        """A letter, whether the keyboard has it or not."""
        text = c.encode("utf-16-le")
        for down in (True, False):
            e = self.cg.CGEventCreateKeyboardEvent(None, 0, down)
            self.cg.CGEventSetFlags(e, 0)
            self.cg.CGEventKeyboardSetUnicodeString(e, len(text) // 2, ctypes.create_string_buffer(text))
            self._post(e)

    def _where(self):
        e = self.cg.CGEventCreate(None)
        p = self.cg.CGEventGetLocation(e)
        self.cf.CFRelease(e)
        return p

    def _move(self, x, y, dx=0, dy=0):
        kind, n = ((5, 0), (6, 0), (7, 1), (27, 2))[self.mouse]          # (it's dragged, with a button down)
        e = self.cg.CGEventCreateMouseEvent(None, kind, _Point(x, y), n)
        for field, v in ((4, dx), (5, dy)):
            self.cg.CGEventSetIntegerValueField(e, field, v)
        self._post(e)

    def nudge(self, dx, dy):
        p = self._where()
        self._move(p.x + dx, p.y + dy, dx, dy)

    def point(self, x, y):
        p = self._where()
        self._move(x, y, int(x - p.x), int(y - p.y))

    def over(self, w, x, y):
        for q in self._list():                           # (from the front; the Dock's own is as big as the screen)
            b = q["Bounds"]
            if q["Alpha"] > 0.0 and q["OwnerName"] not in ("Dock", "Window Server") and \
                    b.x <= x < b.x + b.w and b.y <= y < b.y + b.h:
                return q["Number"] == w
        return False

    def button(self, n, down):
        kind = ((1, 2), (3, 4), (25, 26))[n][0 if down else 1]
        self.mouse = n + 1 if down else 0
        self._post(self.cg.CGEventCreateMouseEvent(None, kind, self._where(), n))

    def wheel(self, y):
        self._post(self.cg.CGEventCreateScrollWheelEvent2(None, 1, 1, 1 if y > 0 else -1, 0, 0))


# --------------------------------------------------------------------------- what the rest uses
_way, _why = None, ""


def _how():
    """This computer's way, or None."""
    global _way, _why
    if _way is None and not _why:
        try:
            if sys.platform == "win32":
                _way = _Win()
            elif sys.platform.startswith("linux") and "ANDROID_DATA" not in os.environ:
                _way = _X()
            elif sys.platform == "darwin":
                _way = _Mac()
            else:
                _why = "It's for programs on Windows, Linux or a Mac"
        except (OSError, AttributeError) as e:
            _why = f"This computer can't: {e}"
    return _way


def can():
    """Why other programs can't be shown here: "" if they can."""
    _how()
    return _why


def windows():
    """The windows there are, by their titles: not this program's own."""
    h = _how()
    return sorted(h.windows(), key=lambda w: w.title.lower()) if h is not None else []


def program_of(id_):
    """The pid of the program a window is of."""
    h = _how()
    return h.pid(id_) if h is not None and hasattr(h, "pid") else 0


def family(pid):
    """A program and all that it has started, and those: their pids."""
    of = {}
    try:
        if sys.platform == "win32":
            of = _parents()
        else:
            for n in os.listdir("/proc"):
                if n.isdigit():
                    try:
                        with open(f"/proc/{n}/stat", "rb") as f:
                            of[int(n)] = int(f.read().rsplit(b")", 1)[1].split()[1])
                    except (OSError, IndexError, ValueError):
                        pass                             # (it has just gone)
    except OSError:
        pass
    out, new = {pid}, {pid}
    while new:
        new = {k for k, p in of.items() if p in new and k not in out}
        out |= new
    return out


def _parents():
    """(on Windows) Which program started which: {pid: its parent's}."""
    class Entry(ctypes.Structure):
        _fields_ = [("size", c_uint32), ("n", c_uint32), ("pid", c_uint32), ("heap", ctypes.c_size_t),
                    ("module", c_uint32), ("threads", c_uint32), ("parent", c_uint32), ("base", c_long),
                    ("flags", c_uint32), ("file", ctypes.c_wchar * 260)]
    k, out = ctypes.WinDLL("kernel32"), {}
    k.CreateToolhelp32Snapshot.restype = c_void_p
    k.CreateToolhelp32Snapshot.argtypes = c_uint32, c_uint32
    k.Process32FirstW.argtypes = k.Process32NextW.argtypes = c_void_p, c_void_p
    k.CloseHandle.argtypes = (c_void_p,)
    shot, e = k.CreateToolhelp32Snapshot(2, 0), Entry()
    e.size = ctypes.sizeof(e)
    more = k.Process32FirstW(shot, byref(e))
    while more:
        out[e.pid] = e.parent
        more = k.Process32NextW(shot, byref(e))
    k.CloseHandle(shot)
    return out


def there():
    """What's on the screen before a program's started, for windows_of()."""
    h = _how()
    return set(h.there()) if h is not None else set()


def windows_of(pid, before=()):
    """The windows of a program that we've started, and of what that has started: menus and the like, too. before: what
    there() was when it started."""
    h = _how()
    return h.windows(family(pid), before) if h is not None else []


class Capture:
    """A window's picture, over and over. state: "there", "hidden" (it's minimised) or "closed"; why: what went wrong;
    most: so many pictures a second."""

    def __init__(self, id_, most=60.0):
        self.id, self.most, self.running, self.why = id_, most, True, ""
        self.count, self._way, self._next = 0, _how(), 0.0
        if self._way is None:
            raise OSError(can())
        self._lock, self._room, self._new, self._read = threading.Lock(), [None, None, None], None, None
        self._thread = threading.Thread(target=self._go, name="window", daemon=True)
        self._thread.start()

    def _go(self):
        try:
            self._way.pictures(self)
        except Exception as e:  # noqa: BLE001  (it's a picture less, not the end)
            self.why = str(e)
        self.running = False

    @property
    def state(self):
        return self._way.state(self.id) if self.running else "closed"

    def put(self, data, row, box):
        """(the thread's) A picture that's at an address, so many bytes to a row; box: the part of it that's wanted."""
        x0, y0, x1, y1 = box
        if not data or x1 <= x0 or y1 <= y0:
            return
        all_ = np.ctypeslib.as_array(ctypes.cast(data, ctypes.POINTER(ctypes.c_ubyte)), (y1, row))
        with self._lock:
            i = next(i for i in range(3) if i not in (self._new, self._read))
        a = self._room[i]
        if a is None or a.shape[:2] != (y1 - y0, x1 - x0):
            a = self._room[i] = np.empty((y1 - y0, x1 - x0, 4), np.uint8)
        np.copyto(a.reshape(y1 - y0, -1), all_[y0:y1, x0 * 4:x1 * 4])
        with self._lock:
            self._new, self.count = i, self.count + 1

    def wait(self):
        """(the thread's) Until it's time for another."""
        a = self._room[self._new] if self._new is not None else None
        rate = self.most / 2 if a is not None and a.shape[0] * a.shape[1] > BIG else self.most
        now = time.perf_counter()
        self._next = max(self._next + 1 / rate, now)
        time.sleep(max(0.001, self._next - now))

    def take(self):
        """The newest picture, if there's been one since."""
        with self._lock:
            if self._new is None:
                return None
            self._read, self._new = self._new, None
            return self._room[self._read]

    def stop(self):
        self.running = False
        self._thread.join(1.0)


class Player:
    """Keys and a mouse for a window, while it's the one in front."""

    def __init__(self, id_):
        self.id, self._way, self.held, self.down, self._left = id_, _how(), set(), set(), [0.0, 0.0]
        if self._way is None:
            raise OSError(can())

    @property
    def front(self):
        """Whether it has the keyboard: if not, nothing's sent."""
        return self._way.front(self.id)

    def focus(self):
        """Brings it to the front."""
        self._way.focus(self.id)

    def keys(self, held):
        """These are held, and no others (KEYS has their names)."""
        held = set(held) if self.front else set()
        for k in self.held - held:
            self._way.key(k, False)
        for k in held - self.held:
            self._way.key(k, True)
        self.held = held

    def nudge(self, dx, dy):
        """The mouse goes so many pixels, which needn't be whole ones."""
        x, y = self._left[0] + dx, self._left[1] + dy
        n = int(x), int(y)
        self._left = [x - n[0], y - n[1]]
        if any(n) and self.front:
            self._way.nudge(*n)

    def _spot(self, u, v):
        x, y, w, h = self._way.client(self.id)
        return x + int(min(1.0, max(0.0, u)) * (w - 1)), y + int(min(1.0, max(0.0, v)) * (h - 1))

    def point(self, u, v):
        """The mouse goes to a place in it, 0 to 1 from the left and the top."""
        if self.front:
            self._way.point(*self._spot(u, v))
            self._at = u, v

    _at = None

    def button(self, n, down):
        """A mouse button: 0 left, 1 right, 2 middle. A click that would land on something else over it isn't made."""
        if down and (not self.front or self._at is not None and not self._way.over(self.id, *self._spot(*self._at))):
            return
        if down != (n in self.down):
            self._way.button(n, down)
            self.down ^= {n}

    def wheel(self, y):
        if self.front:
            self._way.wheel(y)

    def release(self):
        """Lets go of everything."""
        for k in self.held:
            self._way.key(k, False)
        for n in self.down:
            self._way.button(n, False)
        self.held, self.down, self._at = set(), set(), None


class Own(Player):
    """The same for a program we've started ourselves, whichever of its windows has the keyboard: ids, all of them."""

    def __init__(self, id_):
        super().__init__(id_)
        self.ids = [id_]

    @property
    def front(self):
        return any(self._way.front(i) for i in self.ids)

    def point(self, id_, u, v):
        """The mouse goes to a place in one of its windows."""
        if self.front:
            x, y, w, h = self._way.client(id_)
            self._at = x + int(min(1.0, max(0.0, u)) * (w - 1)), y + int(min(1.0, max(0.0, v)) * (h - 1))
            self._way.point(*self._at)

    def button(self, n, down):
        if down and (not self.front or self._at is None or not any(self._way.over(i, *self._at) for i in self.ids)):
            return
        if down != (n in self.down):
            self._way.button(n, down)
            self.down ^= {n}

    def type(self, text):
        """Letters, as if they were typed."""
        for c in text:
            if self.front:
                self.tap("enter") if c == "\n" else self.tap("tab") if c == "\t" else self._way.type(c)

    def tap(self, name, ctrl=False):
        """A key, pressed and let go (KEYS has their names)."""
        if self.front and name in KEYS:
            held = (["ctrl"] if ctrl else []) + [name]
            for k in held:
                self._way.key(k, True)
            for k in reversed(held):
                self._way.key(k, False)
