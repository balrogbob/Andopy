"""Headless tests for the tkinter-compatible toolkit, against a fake GUI bridge.

Run: python tests/gui/test_tk.py  (exits nonzero on failure)
"""
import threading
import time
import traceback

from fakegui import bridge

import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, font, filedialog, scrolledtext

failures = []


def check(name, cond):
    if not cond:
        failures.append(name)
        print("FAIL", name)


def test_basic_app():
    root = tk.Tk()
    root.title("Demo")
    var = tk.StringVar(value="hello")
    lbl = tk.Label(root, textvariable=var, font=("Arial", 16, "bold"), bg="lightblue")
    lbl.pack(pady=10)
    e = tk.Entry(root, width=30)
    e.pack(fill="x", padx=5)
    clicks = []
    b = tk.Button(root, text="Go", command=lambda: clicks.append(e.get()))
    b.pack(side=tk.LEFT)
    var.set("world")
    root.update()
    check("label text follows var", any(c["op"] == "cfg" and c["o"].get("text") == "world" for c in bridge.commands))
    # simulate typing and clicking
    bridge.events.put({"t": "text", "id": e._id, "v": "abc"})
    bridge.events.put({"t": "cmd", "id": b._id})
    root.update()
    check("entry mirrored", e.get() == "abc")
    check("button command", clicks == ["abc"])
    check("cget bg", lbl.cget("bg") == "lightblue")
    check("winfo_rgb", root.winfo_rgb("red") == (65535, 0, 0))
    root.destroy()


def test_grid_and_vars():
    root = tk.Tk()
    frm = ttk.Frame(root, padding=10)
    frm.grid()
    ttk.Label(frm, text="Hello World!").grid(column=0, row=0)
    ttk.Button(frm, text="Quit", command=root.destroy).grid(column=1, row=0)
    root.columnconfigure(0, weight=1)
    root.update()
    check("grid ops", len(bridge.ops("grid")) >= 3)
    iv = tk.IntVar()
    cb = tk.Checkbutton(root, text="opt", variable=iv)
    cb.grid(row=1, column=0, sticky="w")
    bridge.events.put({"t": "check", "id": cb._id, "v": True})
    root.update()
    check("checkbutton sets var", iv.get() == 1)
    rv = tk.StringVar(value="a")
    r1 = tk.Radiobutton(root, text="A", variable=rv, value="a")
    r2 = tk.Radiobutton(root, text="B", variable=rv, value="b")
    bridge.events.put({"t": "check", "id": r2._id, "v": True})
    root.update()
    check("radio sets var", rv.get() == "b")
    sc = tk.Scale(root, from_=0, to=10, orient=tk.HORIZONTAL)
    bridge.events.put({"t": "value", "id": sc._id, "v": 7.0})
    root.update()
    check("scale value", sc.get() == 7)
    lb = tk.Listbox(root)
    lb.insert(tk.END, "one", "two", "three")
    sel = []
    lb.bind("<<ListboxSelect>>", lambda ev: sel.append(lb.curselection()))
    bridge.events.put({"t": "sel", "id": lb._id, "v": [1]})
    root.update()
    check("listbox select", sel == [(1,)] and lb.get(1) == "two")
    cb2 = ttk.Combobox(root, values=["x", "y"])
    got = []
    cb2.bind("<<ComboboxSelected>>", lambda ev: got.append(cb2.get()))
    bridge.events.put({"t": "combo", "id": cb2._id, "v": 1})
    root.update()
    check("combobox", got == ["y"])
    sp = tk.Spinbox(root, from_=0, to=5)
    bridge.events.put({"t": "spin", "id": sp._id, "v": 1})
    root.update()
    check("spinbox step " + sp.get(), sp.get() == "1")
    root.destroy()


def test_text_widget():
    root = tk.Tk()
    t = tk.Text(root)
    t.insert("1.0", "line one\nline two")
    check("text get", t.get("1.0", "end") == "line one\nline two\n")
    check("text get line", t.get("2.0", "2.end") == "line two")
    t.insert("end", "\nthree")
    check("end-1c", t.get("end-1c") == "\n" and t.get("end-2c") == "e")
    t.delete("1.0", "1.5")
    check("delete", t.get("1.0", "1.end") == "one")
    check("index", t.index("end") == "4.0")
    t.config(state="disabled")
    t.insert("end", "nope")
    check("disabled insert ignored", "nope" not in t.get("1.0", "end"))
    st = scrolledtext.ScrolledText(root)
    st.pack()
    st.insert(tk.END, "hi")
    check("scrolledtext", st.get("1.0", "end-1c") == "hi")
    root.destroy()


def test_canvas_and_bindings():
    root = tk.Tk()
    c = tk.Canvas(root, width=200, height=200, bg="white")
    c.pack()
    r = c.create_rectangle(10, 10, 50, 50, fill="red", tags=("box",))
    l = c.create_line(0, 0, 100, 100, width=3)
    t = c.create_text(100, 100, text="Hi")
    c.move("box", 5, 5)
    check("move", c.coords(r) == [15, 15, 55, 55])
    check("bbox", c.bbox(r) is not None)
    check("find_withtag", c.find_withtag("box") == (r,))
    hits = []
    c.tag_bind("box", "<Button-1>", lambda e: hits.append(("item", e.x, e.y)))
    c.bind("<B1-Motion>", lambda e: hits.append(("drag", e.x, e.y)))
    keys = []
    root.bind("<Key>", lambda e: keys.append(e.keysym))
    root.bind("<Up>", lambda e: keys.append("UP!"))
    bridge.events.put({"t": "touch", "id": c._id, "a": "down", "x": 50, "y": 20, "rx": 20, "ry": 20})
    bridge.events.put({"t": "touch", "id": c._id, "a": "move", "x": 30, "y": 30, "rx": 30, "ry": 30})
    bridge.events.put({"t": "touch", "id": c._id, "a": "up", "x": 30, "y": 30, "rx": 30, "ry": 30})
    bridge.events.put({"t": "key", "id": root._id, "a": "down", "ch": "a"})
    bridge.events.put({"t": "key", "id": root._id, "a": "down", "sym": "Up"})
    root.update()
    check("item click " + repr(hits), hits[:1] == [("item", 50, 20)] and ("drag", 30, 30) in hits)
    check("keys " + repr(keys), keys == ["a", "UP!"])
    keys.clear()                       # a gamepad in a window with no GL view: the d-pad, A and B are keys
    pad = {"t": "pad", "id": root._id, "dev": 3}
    for ev in ({"a": "axes", "hx": 1.0}, {"a": "axes", "hx": 0.0, "lx": 0.5}, {"a": "down", "b": "a"},
               {"a": "up", "b": "a"}, {"a": "down", "b": "b"}, {"a": "down", "b": "x"}):
        bridge.events.put(dict(pad, **ev))
    root.update()
    check("gamepad keys " + repr(keys), keys == ["Right", "Return", "Escape"])
    state = root._app.pads[3]
    check("gamepad state " + repr(state), state["axes"]["lx"] == 0.5 and state["buttons"] == {"b", "x"})
    bridge.events.put(dict(pad, a="gone"))
    root.update()
    check("gamepad gone", not root._app.pads)
    c.tag_raise(r)
    check("raise order", c.find_all()[-1] == r)
    c.delete("all")
    check("delete all", c.find_all() == ())
    root.destroy()


def test_multitouch():
    root = tk.Tk()
    left = tk.Frame(root, width=100, height=100)
    right = tk.Frame(root, width=100, height=100)
    left.pack(side="left")
    right.pack(side="left")
    log = []
    for name, w in (("L", left), ("R", right)):
        w.bind("<ButtonPress-1>", lambda e, n=name: log.append((n, "down", e.pointer)))
        w.bind("<B1-Motion>", lambda e, n=name: log.append((n, "move", e.pointer)))
        w.bind("<ButtonRelease-1>", lambda e, n=name: log.append((n, "up", e.pointer)))
    ev = bridge.events.put
    ev({"t": "touch", "id": left._id, "a": "down", "p": 0, "x": 10, "y": 10, "rx": 10, "ry": 10})
    ev({"t": "touch", "id": right._id, "a": "down", "p": 1, "x": 20, "y": 20, "rx": 120, "ry": 20})
    ev({"t": "touch", "id": left._id, "a": "move", "p": 0, "x": 15, "y": 10, "rx": 15, "ry": 10})
    ev({"t": "touch", "id": right._id, "a": "up", "p": 1, "x": 20, "y": 20, "rx": 120, "ry": 20})
    ev({"t": "touch", "id": left._id, "a": "up", "p": 0, "x": 15, "y": 10, "rx": 15, "ry": 10})
    root.update()
    check("two fingers, two widgets " + repr(log), log == [
        ("L", "down", 0), ("R", "down", 1), ("L", "move", 0), ("R", "up", 1), ("L", "up", 0)])

    # Two fingers on two canvas items: each release goes to the item its own finger pressed.
    c = tk.Canvas(root, width=200, height=100)
    c.pack()
    a = c.create_oval(0, 0, 40, 40, fill="red", tags=("fire",))
    b = c.create_oval(100, 0, 140, 40, fill="blue", tags=("jump",))
    held = set()
    for tag in ("fire", "jump"):
        c.tag_bind(tag, "<ButtonPress-1>", lambda e, t=tag: held.add(t))
        c.tag_bind(tag, "<ButtonRelease-1>", lambda e, t=tag: held.discard(t))
    ev({"t": "touch", "id": c._id, "a": "down", "p": 0, "x": 20, "y": 20, "rx": 0, "ry": 0})
    ev({"t": "touch", "id": c._id, "a": "down", "p": 1, "x": 120, "y": 20, "rx": 0, "ry": 0})
    root.update()
    check("both items held " + repr(held), held == {"fire", "jump"})
    ev({"t": "touch", "id": c._id, "a": "up", "p": 0, "x": 120, "y": 20, "rx": 0, "ry": 0})
    root.update()
    check("finger 0 released its own item " + repr(held), held == {"jump"})
    ev({"t": "touch", "id": c._id, "a": "up", "p": 1, "x": 0, "y": 0, "rx": 0, "ry": 0})
    root.update()
    check("all released", held == set())
    root.destroy()


def test_menu_and_dialogs():
    root = tk.Tk()
    menubar = tk.Menu(root)
    filemenu = tk.Menu(menubar, tearoff=0)
    called = []
    filemenu.add_command(label="Open", command=lambda: called.append("open"))
    filemenu.add_separator()
    filemenu.add_command(label="Exit", command=root.quit)
    menubar.add_cascade(label="File", menu=filemenu)
    root.config(menu=menubar)
    bridge.events.put({"t": "menu", "id": root._id, "v": [0, 0]})
    root.update()
    check("menu invoke", called == ["open"])
    bridge.dialog_answers = [0, 1, "Bob", "42"]
    check("showinfo", messagebox.showinfo("T", "M") == "ok")
    check("askyesno", messagebox.askyesno("T", "Q") is False)
    check("askstring", simpledialog.askstring("T", "Name?") == "Bob")
    check("askinteger", simpledialog.askinteger("T", "Age?") == 42)
    f = font.Font(family="Courier", size=12)
    check("font measure", f.measure("abcd") == 32)
    om_var = tk.StringVar(value="a")
    om = tk.OptionMenu(root, om_var, "a", "b", "c")
    om["menu"].invoke(1)
    check("optionmenu", om_var.get() == "b")
    root.destroy()


def test_after_and_mainloop():
    root = tk.Tk()
    ticks = []

    def tick():
        ticks.append(1)
        if len(ticks) < 3:
            root.after(10, tick)
        else:
            root.destroy()

    root.after(10, tick)
    root.mainloop()
    check("after loop", len(ticks) == 3)


def test_photoimage():
    root = tk.Tk()
    img = tk.PhotoImage(width=4, height=4)
    img.put("#ff0000", (1, 1))
    img.put("{red green} {blue yellow}", to=(0, 0))
    img.put("black", to=(0, 0, 4, 4))
    root.update()
    check("imgput", len(bridge.ops("imgput")) == 3)
    lbl = tk.Label(root, image=img)
    lbl.pack()
    check("get pixel", img.get(0, 0) == (255, 0, 0))
    check("opaque pixel", img.transparency_get(0, 0) is False)
    img.transparency_set(1, 1, True)
    img.put("#ff000080 {} #00000000", to=(0, 0))
    root.update()
    put = bridge.ops("imgput")[-1]["rows"][0]
    check("rgba put " + repr(put), put == [0x80FF0000, 0, 0])
    img.put([[(1, 2, 3, 4)]])
    root.update()
    check("tuple rgba", bridge.ops("imgput")[-1]["rows"] == [[0x04010203]])
    # Fast frame swap: a PPM's size is read locally, so no round trip.
    ppm = b"P6\n# frame\n3 2\n255\n" + bytes(18)
    img.configure(data=ppm)
    root.update()
    load = bridge.ops("imgload")[-1]
    check("imgload op", load["id"] == img._id and "data" in load)
    check("ppm size", (img.width(), img.height()) == (3, 2))
    pam = b"P7\nWIDTH 4\nHEIGHT 6\nDEPTH 4\nMAXVAL 255\nTUPLTYPE RGB_ALPHA\nENDHDR\n" + bytes(96)
    img["data"] = pam
    check("pam size", (img.width(), img.height()) == (4, 6))
    img.configure(data=b"GIF89a....")
    check("other size asks", (img.width(), img.height()) == (7, 5))
    img.chroma_key("#ff00ff", tolerance=8)
    root.update()
    ck = bridge.ops("imgchroma")[-1]
    check("chroma " + repr(ck), ck["c"] == 0xFF00FF and ck["tol"] == 8)
    img.chroma_key(None)
    root.update()
    check("chroma off", bridge.ops("imgchroma")[-1]["c"] is None)
    root.update()
    check("trans op", bridge.ops("imgtrans")[-1] == {"op": "imgtrans", "id": img._id, "x": 1, "y": 1, "on": True})
    c = tk.Canvas(root)
    a = c.create_rectangle(0, 0, 9, 9, fill="#00ff0080", alpha=0.5)
    root.update()
    ci = bridge.ops("ci")[-1]["o"]
    check("alpha item " + repr(ci), ci["alpha"] == 0.5 and ci["fill"] == 0x8000FF00)
    c.create_oval(0, 0, 9, 9, fill="red", stipple="gray25")
    root.update()
    check("stipple alpha", bridge.ops("ci")[-1]["o"]["alpha"] == 0.25)
    c.create_line(0, 0, 9, 9)
    root.update()
    check("no alpha by default", "alpha" not in bridge.ops("ci")[-1]["o"])
    c.itemconfigure(a, alpha=2)
    root.update()
    check("alpha clamp", bridge.ops("co")[-1]["o"]["alpha"] == 1.0)
    check("alpha cget", c.itemcget(a, "alpha") == 2)
    root.destroy()


def test_turtle():
    import turtle
    t = turtle.Turtle()
    t.speed(0)
    for i in range(4):
        t.forward(50)
        t.left(90)
    t.color("red", "yellow")
    t.begin_fill()
    t.circle(30)
    t.end_fill()
    t.write("Hello", align="center", font=("Arial", 12, "normal"))
    screen = turtle.Screen()
    screen.bgcolor("lightgreen")
    pressed = []
    screen.onkey(lambda: pressed.append("up"), "Up")
    screen.listen()
    clicks = []
    screen.onclick(lambda x, y: clicks.append((x, y)))
    t.onclick(lambda x, y: clicks.append(("turtle", x, y)))
    cv = screen.getcanvas()._canvas
    bridge.events.put({"t": "key", "id": 1, "a": "down", "sym": "Up"})
    bridge.events.put({"t": "key", "id": 1, "a": "up", "sym": "Up"})
    bridge.events.put({"t": "touch", "id": cv._id, "a": "down", "x": 10, "y": 10, "rx": 0, "ry": 0})
    bridge.events.put({"t": "touch", "id": cv._id, "a": "up", "x": 10, "y": 10, "rx": 0, "ry": 0})
    screen.update()
    cv.update()
    check("turtle key " + repr(pressed), pressed == ["up"])
    check("turtle click " + repr(clicks), len(clicks) >= 1)
    check("turtle drew lines", len(bridge.ops("ci")) > 3)
    screen.ontimer(screen.bye, 50)
    turtle.mainloop()


for test in [test_basic_app, test_grid_and_vars, test_text_widget, test_canvas_and_bindings, test_multitouch,
             test_menu_and_dialogs, test_after_and_mainloop, test_photoimage, test_turtle]:
    try:
        test()
        print("ok  ", test.__name__)
    except Exception:
        failures.append(test.__name__)
        print("ERROR", test.__name__)
        traceback.print_exc()

errors = [c for c in bridge.commands if c.get("op") not in {
    "new", "cfg", "pack", "grid", "place", "forget", "porder", "rowcfg", "colcfg", "propagate", "del",
    "title", "show", "hide", "menubar", "focus", "track", "touch", "raise", "ci", "cc", "co", "cd", "cr",
    "cv", "imgdel", "imgput", "imgblank", "imgload", "imgchroma", "imgtrans", "tapp", "tsee", "clip", "toast", "bell"}]
check("unknown ops " + repr(errors[:3]), not errors)
print("commands sent:", len(bridge.commands))
print("FAILURES:", failures)

import os as _os
_os._exit(1 if failures else 0)
