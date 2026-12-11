"""Base class for the standard dialogs."""

__all__ = ["Dialog"]


class Dialog:
    command = None

    def __init__(self, master=None, **options):
        self.master = master
        self.options = options
        if not master and options.get("parent"):
            self.master = options["parent"]

    def _fixoptions(self):
        pass

    def _fixresult(self, widget, result):
        return result

    def show(self, **options):
        for k, v in options.items():
            self.options[k] = v
        self._fixoptions()
        return self._fixresult(self.master, self._show())

    def _show(self):
        return None
