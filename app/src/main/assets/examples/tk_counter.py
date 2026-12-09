# A small tkinter app: buttons, an entry, a list and a canvas you can draw on.
import tkinter as tk
from tkinter import messagebox

root = tk.Tk()
root.title("Tkinter demo")

count = tk.IntVar(value=0)

top = tk.Frame(root, padx=8, pady=8)
top.pack(fill="x")
tk.Label(top, text="Count:").pack(side="left")
tk.Label(top, textvariable=count, font=("Helvetica", 18, "bold")).pack(side="left", padx=8)
tk.Button(top, text="+1", command=lambda: count.set(count.get() + 1)).pack(side="left")
tk.Button(top, text="Reset", command=lambda: count.set(0)).pack(side="left", padx=4)

row = tk.Frame(root, padx=8)
row.pack(fill="x")
name = tk.Entry(row)
name.pack(side="left", fill="x", expand=True)
items = tk.Listbox(root, height=4)


def add():
    if name.get().strip():
        items.insert("end", name.get().strip())
        name.delete(0, "end")


tk.Button(row, text="Add", command=add).pack(side="left", padx=4)
items.pack(fill="x", padx=8, pady=4)
items.bind("<<ListboxSelect>>",
           lambda e: items.curselection() and messagebox.showinfo("Picked", items.get(items.curselection()[0])))

tk.Label(root, text="Draw with your finger:").pack(anchor="w", padx=8)
canvas = tk.Canvas(root, bg="white", height=220)
canvas.pack(fill="both", expand=True, padx=8, pady=8)
last = {}


def start(event):
    last["xy"] = (event.x, event.y)


def draw(event):
    x0, y0 = last.get("xy", (event.x, event.y))
    canvas.create_line(x0, y0, event.x, event.y, width=3, fill="navy", capstyle="round")
    last["xy"] = (event.x, event.y)


canvas.bind("<Button-1>", start)
canvas.bind("<B1-Motion>", draw)
tk.Button(root, text="Clear drawing", command=lambda: canvas.delete("all")).pack(pady=(0, 8))

root.mainloop()
