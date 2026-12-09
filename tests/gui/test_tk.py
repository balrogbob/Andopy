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
    c.tag_raise(r)
    check("raise order", c.find_all()[-1] == r)
    c.delete("all")
    check("delete all", c.find_all() == ())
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


for test in [test_basic_app, test_grid_and_vars, test_text_widget, test_canvas_and_bindings,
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
    "cv", "imgdel", "imgput", "imgblank", "tapp", "tsee", "clip", "toast", "bell"}]
check("unknown ops " + repr(errors[:3]), not errors)
print("commands sent:", len(bridge.commands))
print("FAILURES:", failures)

import os as _os
_os._exit(1 if failures else 0)
