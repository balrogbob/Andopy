"""Conveyor belts for procibattle.factory, stepped in native code (andopy_belts.c, built into
libandopy_voxel): a belt engine a Factory hands its belts to, so a works of thousands of belts keeps up.

    import andopy_belts
    from procibattle import factory
    f = factory.Factory(belts=andopy_belts.Belts())    # or andopy_belts.engine(): None without the library
    ...                                                # place pieces, step it: just as without an engine

It behaves item for item as procibattle steps belts in Python (the same factory gives the same items
either way). Belts hand items on to belts natively; when a machine is in front of a belt, the native
step asks Python (the belt's _hand_on) whether it takes the front item. f.belts.dump() gives every item
on every belt at once as numpy rows (belt, item, s), and f.belts.belt(k) / names[item] what they are,
for drawing.
"""

import ctypes

import numpy as np

CAP = 8          # the most items a belt holds


class BeltsError(RuntimeError):
    pass


class _Set(ctypes.Structure):
    _fields_ = [("n", ctypes.c_int), ("cap", ctypes.c_int), ("gap", ctypes.c_double),
                ("speed", ctypes.c_void_p), ("next", ctypes.c_void_p), ("order", ctypes.c_void_p),
                ("count", ctypes.c_void_p), ("item", ctypes.c_void_p), ("s", ctypes.c_void_p)]


HAND = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_int, ctypes.c_int)
_lib = None


def _load():
    global _lib
    if _lib is not None:
        return _lib
    from andopy_gui import _platform
    lib = _platform.load_library("andopy_voxel", "ANDOPY_VOXEL_LIB", BeltsError)
    S = ctypes.POINTER(_Set)
    I, D = ctypes.c_int, ctypes.c_double
    for name, res, args in (("ab_wants", I, [S, I]), ("ab_add", I, [S, I, I, D]), ("ab_step", I, [S, D, HAND]),
                            ("ab_dump", I, [S, ctypes.c_void_p, I])):
        fn = getattr(lib, name)
        fn.restype, fn.argtypes = res, args
    _lib = lib
    return lib


def available():
    """Whether the native library loads here."""
    try:
        _load()
        return True
    except (BeltsError, OSError, AttributeError):
        return False


def engine():
    """A Belts engine, or None if the library isn't here (the factory then steps its belts in Python)."""
    return Belts() if available() else None


class Belts:
    """A procibattle.factory belt engine (see procibattle.factory's module doc) in native code."""

    def __init__(self):
        self.lib = _load()
        self.f = None
        self.names, self.ids = [], {}
        self.order, self.index = [], {}
        self.dirty = True
        self._alloc(0)
        self._hand = HAND(self._on_hand)    # kept: ctypes must not free the callback

    # -------------------------------------------------------------- the arrays
    def _alloc(self, n):
        self.speed = np.zeros(max(n, 1), np.float64)
        self.next = np.full(max(n, 1), -2, np.int32)
        self.order_ix = np.arange(max(n, 1), dtype=np.int32)
        self.count = np.zeros(max(n, 1), np.int32)
        self.item = np.zeros(max(n, 1) * CAP, np.int32)
        self.s = np.zeros(max(n, 1) * CAP, np.float64)
        self.set = _Set(n, CAP, 0.3, self.speed.ctypes.data, self.next.ctypes.data, self.order_ix.ctypes.data,
                        self.count.ctypes.data, self.item.ctypes.data, self.s.ctypes.data)

    def _id(self, name):
        k = self.ids.get(name)
        if k is None:
            k = self.ids[name] = len(self.names)
            self.names.append(name)
        return k

    def _rebuild(self):
        from procibattle import factory as F
        f = self.f
        old = {p: self._get(k) for p, k in self.index.items()}
        belts = [p for p in f.belt_order() if p.belt]
        self.order = belts
        self.index = {p: k for k, p in enumerate(belts)}
        self._alloc(len(belts))
        self.set.gap = F.GAP
        for k, p in enumerate(belts):
            self.speed[k] = p.speed
            q = f.cells.get(F.ahead(p.x, p.z, p.dir))
            if q is None or q is p or (q.belt and q.dir == F.turn(p.dir, 2)):
                self.next[k] = -2
            elif q.belt:
                self.next[k] = self.index[q]
            else:
                self.next[k] = -1
            self._put(k, old.get(p, getattr(p, "_items", [])))
        self.dirty = False

    def _ready(self):
        if self.dirty:
            self._rebuild()

    def _get(self, k):
        c = int(self.count[k])
        return [[self.names[int(i)], float(s)] for i, s in zip(self.item[k * CAP:k * CAP + c],
                                                                self.s[k * CAP:k * CAP + c])]

    def _put(self, k, items):
        items = list(items)[:CAP]
        self.count[k] = len(items)
        for i, (name, s) in enumerate(items):
            self.item[k * CAP + i] = self._id(name)
            self.s[k * CAP + i] = float(s)

    def _on_hand(self, k, item):
        try:
            return 1 if self.order[k]._hand_on(self.names[item]) else 0
        except Exception:  # noqa: BLE001  an error can't cross into C: the item waits
            import traceback
            traceback.print_exc()
            return 0

    # -------------------------------------------------------------- the engine
    def attach(self, factory):
        self.f = factory
        self.dirty = True

    def changed(self):
        self.dirty = True

    def items(self, belt):
        self._ready()
        k = self.index.get(belt)
        return [] if k is None else self._get(k)

    def set_items(self, belt, items):
        self._ready()
        k = self.index.get(belt)
        if k is not None:
            self._put(k, items)

    def wants(self, belt):
        self._ready()
        k = self.index.get(belt)
        return k is not None and bool(self.lib.ab_wants(ctypes.byref(self.set), k))

    def add(self, belt, name, s=0.0):
        self._ready()
        k = self.index.get(belt)
        return k is not None and bool(self.lib.ab_add(ctypes.byref(self.set), k, self._id(name), float(s)))

    def step(self, dt):
        self._ready()
        if self.order:
            self.lib.ab_step(ctypes.byref(self.set), float(dt), self._hand)

    # -------------------------------------------------------------- for drawing
    def belt(self, k):
        return self.order[k]

    def dump(self):
        """Every item on every belt: an (n, 3) float array of rows (belt index, item id, s)."""
        self._ready()
        total = int(self.count[:len(self.order)].sum()) if self.order else 0
        out = np.zeros((max(total, 1), 3), np.float64)
        n = self.lib.ab_dump(ctypes.byref(self.set), out.ctypes.data, total) if total else 0
        return out[:n]
