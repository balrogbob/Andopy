"""The editor's undo and redo: the project's data as it stood after each change, as JSON.

    h = History(project.data)
    h.settle(project.data)      # after each change has settled (a drag let go, a field left): one step
    h.undo(project.data)        # puts the data back a step, in place; True if there was one
    h.redo(project.data)

The data is changed in place, dict by dict, so what holds on to a part of it (the 2D RPG's and the space
game's designers) sees the change too.
"""

import json

LIMIT = 200


def _put(old, new):
    """Makes the dict old equal to new, keeping the dicts inside it that are in both."""
    for k in [k for k in old if k not in new]:
        del old[k]
    for k, v in new.items():
        if isinstance(v, dict) and isinstance(old.get(k), dict):
            _put(old[k], v)
        elif isinstance(v, list) and isinstance(old.get(k), list):
            old[k][:] = v
        else:
            old[k] = v


def _same(a, b):
    """Whether b is a as far as anyone would say: an editor's fields round their numbers (0.45 to
    0.44999998807907104) and write in the empty values and zeroes they start from."""
    if isinstance(a, dict) and isinstance(b, dict):
        return all(k in b and _same(v, b[k]) for k, v in a.items()) and not any(b[k] for k in b if k not in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(map(_same, a, b))
    if type(a) in (int, float) and type(b) in (int, float):
        return abs(a - b) <= 1e-6 * max(1e-3, abs(a), abs(b))
    return a == b


class History:
    def __init__(self, data):
        self.now = json.dumps(data)
        self.back, self.ahead = [], []

    def settle(self, data):
        """Records the data as a step if it has changed since the last. True if it had."""
        text = json.dumps(data)
        if text == self.now:
            return False
        if _same(json.loads(self.now), json.loads(text)):
            self.now = text
            return False
        self.back.append(self.now)
        del self.back[:-LIMIT]
        self.now, self.ahead = text, []
        return True

    def _go(self, data, frm, to):
        if not frm:
            return False
        to.append(self.now)
        self.now = frm.pop()
        _put(data, json.loads(self.now))
        return True

    def undo(self, data):
        self.settle(data)
        return self._go(data, self.back, self.ahead)

    def redo(self, data):
        if self.settle(data):
            return False
        return self._go(data, self.ahead, self.back)
