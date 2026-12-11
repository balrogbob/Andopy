"""tkinter.dialog: a simple modal dialog with a message and buttons."""

from tkinter.simpledialog import SimpleDialog

__all__ = ["Dialog", "DIALOG_ICON"]

DIALOG_ICON = "questhead"


class Dialog:
    def __init__(self, master=None, cnf={}, **kw):
        cnf = dict(cnf, **kw)
        self.num = SimpleDialog(master, text=cnf.get("text", ""), buttons=cnf.get("strings", ("OK",)),
                                default=cnf.get("default"), title=cnf.get("title")).go()

    def destroy(self):
        pass
