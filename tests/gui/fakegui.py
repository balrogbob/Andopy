"""A stand-in for GuiBridge.kt so the tkinter layer can be exercised on a desktop Python."""

import json
import queue
import sys
import time

import os
sys.path.insert(0, os.environ.get("ANDOPY_TEST_PYTHON") or os.path.join(     # (a packed copy, as the app has it)
    os.path.dirname(os.path.abspath(__file__)), "..", "..", "app", "src", "main", "python"))

from andopy_gui import _core  # noqa: E402


class FakeBridge:
    def __init__(self):
        self.commands = []
        self.events = queue.Queue()
        self.requests = {}
        self.next = 0
        self.dialog_answers = []
        self.sizes = {}

    # -- GuiBridge API
    def post(self, data):
        for c in json.loads(data):
            self.commands.append(c)
            if c.get("op") == "pointer":     # Android grants pointer capture (or gives it up) at once
                self.events.put({"t": "mouse", "id": 0, "a": "lock", "v": bool(c.get("on", True))})

    def awaitCapacity(self, max_pending, timeout):
        return True

    def request(self, data):
        self.next += 1
        q = json.loads(data)
        self.requests[self.next] = self.answer(q)
        return self.next

    def poll(self, rid, timeout):
        return self.requests.pop(rid)

    def nextEvent(self, timeout):
        try:
            return json.dumps(self.events.get_nowait())
        except queue.Empty:
            time.sleep(min(timeout, 20) / 1000)
            return None

    # -- helpers
    def answer(self, q):
        kind = q["q"]
        if kind == "geom":
            w, h = self.sizes.get(q["id"], (100, 30))
            return json.dumps({"w": w, "h": h, "x": 0, "y": 0, "rx": 0, "ry": 0, "reqw": w, "reqh": h, "mapped": True})
        if kind == "screen":
            return json.dumps({"w": 800, "h": 1200})
        if kind == "textsize":
            n = max((len(l) for l in q["text"].split("\n")), default=0)
            return json.dumps({"w": n * 8.0, "h": 18.0 * (q["text"].count("\n") + 1), "ascent": 14, "descent": 4, "linespace": 18})
        if kind == "imgnew":
            return json.dumps({"w": q.get("w", 16) or 16, "h": q.get("h", 16) or 16})
        if kind == "imgload":
            return json.dumps({"w": 7, "h": 5})
        if kind == "imgcopy":
            return json.dumps({"w": 32, "h": 32})
        if kind == "dialog":
            v = self.dialog_answers.pop(0) if self.dialog_answers else None
            return json.dumps({"v": v})
        if kind == "popup":
            return json.dumps({"v": None})
        if kind == "nearest":
            return json.dumps({"v": 0})
        if kind == "imgget":
            return json.dumps({"c": 0xFFFF0000})
        return json.dumps({})

    def ops(self, op):
        return [c for c in self.commands if c.get("op") == op]


bridge = FakeBridge()
_core._test_bridge = bridge
