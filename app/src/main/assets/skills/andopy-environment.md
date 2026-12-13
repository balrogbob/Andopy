---
name: andopy-environment
summary: Oddities of running Python inside an Android app that trip up desktop assumptions (files and paths, console I/O, no subprocess/multiprocessing, threads, network), what your tools can do (run, console, other files), and where skills live and how to add or write one.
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
- Sound: use Andopy's built-in `andopy_audio` module (see the andopy-audio skill); pygame.mixer,
  winsound and similar desktop libraries don't work.
- GPU graphics: OpenGL ES 3.0 through Andopy's `andopy_gui.gl` (see the andopy-gl skill); PyOpenGL,
  moderngl, glfw and pyglet don't work.
- 3D: Andopy's `andopy_gui.scene` (see the andopy-scene skill); panda3d, ursina and vpython
  don't work. Generated models for 3D games (units, characters, buildings, dungeons) come from the
  bundled procibattle generator through `andopy_gui.procgen` (see the andopy-procgen skill).
- Dear ImGui: Andopy's `andopy_gui.imgui` (see the andopy-imgui skill); pyimgui and imgui-bundle
  don't work.
- Performance: a phone CPU is slower than a desktop. Use numpy for per-pixel work; keep pure-Python
  inner loops small (thousands of operations per frame, not millions).
- Installing packages is the user's job: see the packages guide.

## You (the assistant) inside Andopy
- In the app's assistant panel you have:
  - the edit tools for the open file (read_file, edit_file, insert_text, write_file);
  - `read_file` with `path` to read another file (next to the open file freely; elsewhere the user is asked);
  - `create_file` for new files next to the open file or in its subfolders (modules, data, assets).
    Creating files elsewhere, or replacing an existing file, asks the user;
  - `run_file` to run the open file in the console (the user is asked; they can allow it for the whole
    chat), returning the exit status and the output's end;
  - `read_console` to see the newest run's output and status: use it first when the user says
    "it crashed" or "there's an error".
- A program that waits for `input()` or opens a window keeps running for the user after `run_file`
  returns; you can't type into it or tap its window. Check on it later with `read_console`.
  For quick checks, prefer code paths that finish on their own.
- Running a file stops any program that's already running in the console.
- For a multi-file project, create the extra modules with `create_file` next to the main script, so
  `import helpers` works (the script's folder is on sys.path).
- Through Andopy's MCP server, a client has workspace file tools, run_python and pip instead; GUI
  programs still have to be run by the user in the app.
- When unsure whether something works on Andopy, say so and suggest a small test.

## Skills (guides like this one)
- Andopy's own skills are built into the app. The user's skills live in the **`skills` folder of the
  workspace**: `Android/data/io.github.balrogbob.andopy/files/projects/skills` on the device storage
  (the exact path is in your system prompt). They appear in your skill list on the next message.
- Two forms:
  - `skills/<name>.md` — one Markdown file.
  - `skills/<name>/SKILL.md` plus any other files (Python helpers, data, templates). `read_skill`
    lists the folder's files; read one with `read_skill(name, file="helper.py")`.
- Start SKILL.md with front matter; the summary is what you see in every request, so make it say
  *when* to use the skill:
  ```
  ---
  name: sprite-tools
  summary: Helpers for loading sprite sheets into tkinter PhotoImages; use for any game with sprites.
  ---
  # Sprite tools
  ...
  ```
  (`description:` works in place of `summary:`, so skills written for other tools import unchanged.)
- **How the user adds one:** in the assistant panel, tap the light-bulb **Skills** button → *Add skill…*,
  then paste the text or *Choose a .md file*. For a skill with scripts, they create the folder with
  Andopy's file browser (or copy it in over USB / a file manager) and put SKILL.md and the scripts in it.
  The same screen shows and deletes skills.
- **Writing one for the user (in the app):** when they ask, use `write_skill_file` with `skill` (a
  lowercase-dashed name), `content`, and `path` (default `SKILL.md`; e.g. `helpers.py` for a script).
  Through the MCP server, use `write_file` on `skills/<name>/SKILL.md` instead.
- **Using a skill's scripts from a program:** the environment variable `ANDOPY_SKILLS` holds the
  skills folder's path (and `ANDOPY_WORKSPACE` the workspace's), so a script can do:
  ```python
  import os, sys
  sys.path.insert(0, os.path.join(os.environ["ANDOPY_SKILLS"], "sprite-tools"))
  import sprites  # skills/sprite-tools/sprites.py
  ```
  Or copy the helper into the project's folder, which is simpler to share.
