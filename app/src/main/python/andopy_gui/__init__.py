"""Andopy's GUI support.

GUI programs written with ``tkinter`` (and ``turtle``, which is built on it) run
in Andopy's own window: Andopy ships a tkinter that draws with Android widgets.

This package holds what tkinter is built on, and is where Andopy's own,
Android-first UI toolkit will grow. For now it offers a few small helpers that
tkinter has no equivalent for.
"""

from andopy_gui._core import GuiUnavailable, available, connection

__all__ = ["GuiUnavailable", "available", "connection", "toast"]


def toast(text):
    """Shows ``text`` briefly in a small popup at the bottom of the screen."""
    from andopy_gui import _platform
    if _platform.desktop():  # Andopy for PC: no toasts, so a line on the console
        print(f"[{text}]")
        return
    c = connection()
    c.send({"op": "toast", "text": str(text)})
    c.flush()
