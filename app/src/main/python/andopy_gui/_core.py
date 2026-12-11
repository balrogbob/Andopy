"""The connection between Python GUI code and Andopy's window (GuiBridge.kt).

Commands are buffered and sent in batches; they run on Android's UI thread in
order. Requests (questions such as "how wide is this widget?") flush the
buffer and wait for the answer. User events (clicks, typing) arrive through
``next_event``. Every wait polls in short slices, so the console's Interrupt
button still works while a program waits.

This module knows nothing about tkinter: it is shared by the tkinter layer and
by Andopy's own UI toolkit.
"""

import heapq
import itertools
import json
import sys
import time
import traceback


class GuiUnavailable(RuntimeError):
    """No window can be shown here (for example in programs run through MCP)."""


_POLL_MS = 100
_MAX_PENDING = 2
_BATCH = 400

_connection = None
_test_bridge = None


def _find_bridge():
    if _test_bridge is not None:
        return _test_bridge
    try:
        from java import jclass
    except ImportError:
        return None
    try:
        return jclass("io.github.balrogbob.andopy.gui.GuiBridge").current()
    except Exception:
        return None


def available():
    """Whether a GUI can be shown in this process."""
    return _connection is not None or _find_bridge() is not None


def connection():
    """The shared Connection, or GuiUnavailable if there is no window to draw in."""
    global _connection
    if _connection is None:
        bridge = _find_bridge()
        if bridge is None:
            raise GuiUnavailable(
                "no display: GUI programs can only run from Andopy's editor "
                "(not over MCP or in a background process)")
        _connection = Connection(bridge)
    return _connection


class Connection:
    def __init__(self, bridge):
        self._bridge = bridge
        self._buffer = []
        self._ids = itertools.count(1)
        self._timers = []          # heap of (due, seq, timer_id, callback)
        self._timer_seq = itertools.count()
        self._cancelled = set()
        # Called with each event dict; the tkinter layer sets this.
        self.dispatch = None
        # Called with sys.exc_info() when a callback fails; None prints a traceback.
        self.report = None

    def new_id(self):
        return next(self._ids)

    # -- commands

    def send(self, cmd):
        self._buffer.append(cmd)
        if len(self._buffer) >= _BATCH:
            self.flush()

    def flush(self):
        if not self._buffer:
            return
        data = json.dumps(self._buffer, separators=(",", ":"), allow_nan=False, default=str)
        self._buffer = []
        # Back-pressure: don't run ahead of the screen by more than a couple of batches.
        while not self._bridge.awaitCapacity(_MAX_PENDING, _POLL_MS):
            pass
        self._bridge.post(data)

    def request(self, query):
        """Sends a question and waits for the answer (a dict)."""
        self.flush()
        rid = self._bridge.request(json.dumps(query, separators=(",", ":"), default=str))
        while True:
            answer = self._bridge.poll(rid, _POLL_MS)
            if answer is not None:
                return json.loads(str(answer))

    # -- timers

    def call_later(self, seconds, callback):
        timer_id = next(self._timer_seq)
        heapq.heappush(self._timers, (time.monotonic() + max(0.0, seconds), timer_id, callback))
        return timer_id

    def cancel(self, timer_id):
        self._cancelled.add(timer_id)

    def pending_timers(self):
        return [t[1] for t in self._timers if t[1] not in self._cancelled]

    def _run_due_timers(self):
        now = time.monotonic()
        ran = False
        while self._timers and self._timers[0][0] <= now:
            _, timer_id, callback = heapq.heappop(self._timers)
            if timer_id in self._cancelled:
                self._cancelled.discard(timer_id)
                continue
            ran = True
            self.run_callback(callback)
        return ran

    def _next_timer_delay(self):
        while self._timers and self._timers[0][1] in self._cancelled:
            self._cancelled.discard(heapq.heappop(self._timers)[1])
        if not self._timers:
            return None
        return max(0.0, self._timers[0][0] - time.monotonic())

    # -- events

    def run_callback(self, callback, *args):
        try:
            return callback(*args)
        except (KeyboardInterrupt, SystemExit):
            raise
        except BaseException:
            # Like Tk: report the error and keep the program running.
            if self.report is not None:
                try:
                    self.report(*sys.exc_info())
                    return None
                except (KeyboardInterrupt, SystemExit):
                    raise
                except BaseException:
                    pass
            print("Exception in Tkinter callback", file=sys.stderr)
            traceback.print_exc()
            return None

    def process(self, timeout):
        """Runs due timers and handles at most one event, waiting up to ``timeout`` seconds.

        Returns True if anything happened.
        """
        if self._run_due_timers():
            self.flush()
            return True
        delay = self._next_timer_delay()
        if delay is not None:
            timeout = min(timeout, delay)
        self.flush()
        raw = self._bridge.nextEvent(int(max(0.0, timeout) * 1000))
        if raw is None:
            return self._run_due_timers()
        event = json.loads(str(raw))
        if self.dispatch is not None:
            self.run_callback(self.dispatch, event)
        return True

    def process_pending(self, limit=10000):
        """Handles the events and due timers that are already waiting, without blocking."""
        for _ in range(limit):
            if not self.process(0):
                break
