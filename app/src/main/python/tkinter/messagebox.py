"""tkinter.messagebox for Andopy: standard message boxes shown as Android dialogs."""

import tkinter
from tkinter.commondialog import Dialog

__all__ = ["showinfo", "showwarning", "showerror", "askquestion", "askokcancel", "askyesno",
           "askyesnocancel", "askretrycancel"]

ERROR = "error"
INFO = "info"
QUESTION = "question"
WARNING = "warning"

ABORTRETRYIGNORE = "abortretryignore"
OK = "ok"
OKCANCEL = "okcancel"
RETRYCANCEL = "retrycancel"
YESNO = "yesno"
YESNOCANCEL = "yesnocancel"

ABORT = "abort"
RETRY = "retry"
IGNORE = "ignore"
CANCEL = "cancel"
YES = "yes"
NO = "no"

_BUTTONS = {
    OK: [OK],
    OKCANCEL: [OK, CANCEL],
    YESNO: [YES, NO],
    YESNOCANCEL: [YES, NO, CANCEL],
    RETRYCANCEL: [RETRY, CANCEL],
    ABORTRETRYIGNORE: [ABORT, RETRY, IGNORE],
}
_LABELS = {OK: "OK", CANCEL: "Cancel", YES: "Yes", NO: "No", RETRY: "Retry", ABORT: "Abort", IGNORE: "Ignore"}


class Message(Dialog):
    command = "tk_messageBox"

    def _show(self):
        o = self.options
        kind = o.get("type", OK)
        answers = _BUTTONS.get(kind, [OK])
        if CANCEL in answers:
            cancel = answers.index(CANCEL)
        elif NO in answers:
            cancel = answers.index(NO)
        else:
            cancel = 0
        app = tkinter._app()
        answer = app.request({
            "q": "dialog", "kind": "message",
            "title": str(o.get("title", "") or ""),
            "message": str(o.get("message", "") or ""),
            "detail": str(o.get("detail", "") or ""),
            "icon": str(o.get("icon", "")),
            "buttons": [_LABELS[a] for a in answers],
            "cancel": cancel,
        })
        index = answer.get("v")
        if index is None or not (0 <= int(index) < len(answers)):
            index = cancel
        return answers[int(index)]


def _show(title=None, message=None, _icon=None, _type=None, **options):
    if _icon and "icon" not in options:
        options["icon"] = _icon
    if _type and "type" not in options:
        options["type"] = _type
    if title:
        options["title"] = title
    if message:
        options["message"] = message
    res = Message(**options).show()
    return str(res)


def showinfo(title=None, message=None, **options):
    return _show(title, message, INFO, OK, **options)


def showwarning(title=None, message=None, **options):
    return _show(title, message, WARNING, OK, **options)


def showerror(title=None, message=None, **options):
    return _show(title, message, ERROR, OK, **options)


def askquestion(title=None, message=None, **options):
    return _show(title, message, QUESTION, YESNO, **options)


def askokcancel(title=None, message=None, **options):
    return _show(title, message, QUESTION, OKCANCEL, **options) == OK


def askyesno(title=None, message=None, **options):
    return _show(title, message, QUESTION, YESNO, **options) == YES


def askyesnocancel(title=None, message=None, **options):
    s = _show(title, message, QUESTION, YESNOCANCEL, **options)
    if s == CANCEL:
        return None
    return s == YES


def askretrycancel(title=None, message=None, **options):
    return _show(title, message, WARNING, RETRYCANCEL, **options) == RETRY
