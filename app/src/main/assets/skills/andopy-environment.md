---
name: andopy-environment
summary: Oddities of running Python inside an Android app that trip up desktop assumptions: files and paths, console I/O, no subprocess/multiprocessing, threads, network, permissions, what the editor tools can and can't do.
---
# Andopy's environment: what differs from a desktop

## Files and paths
- The user's scripts live in Andopy's workspace (`Android/data/io.github.balrogbob.andopy/files/projects`).
  The working directory is the running script's folder, so `open("save.json")` reads/writes next to it.
- Other device folders (Downloads, DCIM) are generally not readable by path under Android's storage
  rules. To use a file from elsewhere, have the user copy it into the workspace (file browser or
  "Open with Andopy"), or use `tkinter.filedialog`, which browses the device.
- `~` / `HOME` is a private app folder, not the workspace.

## Console
- `print` and `input` work; `input()` blocks until the user types a line. ANSI colors are not
  guaranteed; keep output plain. No curses, no `getch`-style single-key input in the console
  (use a tkinter window and `bind` for real-time keys).
- `sys.argv` has no extra arguments; ask with `input()` instead.
- Long-running loops should print progress; the user can stop the program from the console.

## Processes and threads
- There is no shell. `subprocess` can't run `python`, `pip` or desktop commands; `sys.executable`
  isn't a usable interpreter. `os.system` is not useful.
- `multiprocessing` doesn't work; use `threading` or `concurrent.futures.ThreadPoolExecutor`.
- In tkinter programs, touch widgets only from the main thread; hand results back with `root.after(0, fn)`.
- `asyncio` works for network code.

## Platform
- CPython 3.13 (via Chaquopy) on ARM. The standard library is present: sqlite3, json, csv, urllib,
  ssl, zipfile, threading, random, math, datetime, etc.
- Internet works (http/https). There's no access to the camera, sensors, notifications or other
  Android APIs from Python in Andopy.
- Sound: no audio playback library is available; games should be silent (or use the `bell()` method).
- Performance: a phone CPU is slower than a desktop. Use numpy for per-pixel work; keep pure-Python
  inner loops small (thousands of operations per frame, not millions).
- Installing packages is the user's job: see the packages guide.

## You (the assistant) inside Andopy
- In the app's assistant panel, your edit tools act on the file open in the editor only
  (read_file, edit_file, insert_text, write_file). You can't create other files, run code, or see
  the console: ask the user to run the script and paste any error. For a multi-file project, tell
  the user which file to create and what to put in it.
- Through Andopy's MCP server, a client has workspace file tools, run_python and pip instead; GUI
  programs still have to be run by the user in the app.
- When unsure whether something works on Andopy, say so and suggest a small test.
