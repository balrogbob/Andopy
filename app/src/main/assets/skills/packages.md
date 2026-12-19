---
name: packages
summary: Installing Python packages on Andopy: the user installs them from the pip screen (you can't), which native packages work (Chaquopy's wheels, or C packages built on the phone by Andopy's AndoC compiler), and what to do on ModuleNotFoundError.
---
# Packages on Andopy

## Who installs
You (the assistant) cannot install packages. When code needs a package that isn't in the
standard library, tell the user plainly, e.g.:

> This needs `requests`. Open **⋮ → Packages (pip)**, type `requests` and tap Install,
> then run the script again.

Say the exact pip name when it differs from the import name:
`import PIL` → `pillow`, `import cv2` → `opencv-python`, `import yaml` → `pyyaml`,
`import bs4` → `beautifulsoup4`, `import sklearn` → `scikit-learn`, `import dateutil` → `python-dateutil`.

If the user is connected through Andopy's MCP server instead, the `pip` tool can install
(e.g. args `["install", "requests"]`).

## What can be installed
- **Pure-Python packages** from PyPI always work: requests, rich, beautifulsoup4, pyyaml, sympy,
  networkx, tabulate, attrs, …
- **Packages with native code** install from a ready-built Android wheel when one exists. Andopy
  points pip at Chaquopy's package index automatically. Available there (Python 3.13 builds may lag;
  check the pip screen): numpy, pandas, pillow, matplotlib, scipy, scikit-learn, opencv,
  cryptography, lxml, and more.
- **Packages written in C** without an Android wheel are **built on the phone**: Andopy carries its own
  C compiler, AndoC, and pip uses it automatically when it only finds a source distribution
  (markupsafe's speedups, msgpack, small C extensions, Cython-generated C…). Tell the user it
  can take a while for a big package. The build doesn't install build dependencies by itself: if
  it fails on a missing module (e.g. `numpy` for a package that compiles against it), have the
  user install that first, then the package again.
- **Only C compiles.** Packages that need C++, Rust (maturin, setuptools-rust) or Fortran still need a
  ready-built wheel; without one, suggest a pure-Python alternative. A C build can also fail on code
  that needs headers or libraries Android doesn't have (e.g. X11, a system OpenSSL); read the error.
- Native libraries that come as separate packages (e.g. numpy's OpenBLAS) are found automatically.
- **Not available:** pygame (use tkinter for graphics and the built-in `andopy_audio` for sound), Kivy, PyQt/PySide, wxPython, tkinter from PyPI (Andopy has its own
  tkinter built in; see the andopy-gui guide), anything needing a desktop window system,
  CUDA/GPU packages.
- To speed up the user's **own** code with C, no package is needed: see the andopy-c guide
  (`andopy_cc.build`).

## Choosing packages for Andopy projects
- Prefer the standard library when it's enough (json, csv, sqlite3, urllib.request, random, …).
- For graphics/games use the built-in tkinter Canvas (+ numpy for pixel buffers), not pygame.
- For plots, matplotlib can render to a PNG (`plt.savefig("plot.png")`) which can then be shown in a
  tkinter `PhotoImage(file="plot.png")`. Use the "Agg" backend: `matplotlib.use("Agg")`.
- For HTTP use `requests` (pure Python) or `urllib.request` (built in). The app has internet access.

## Troubleshooting
- `ModuleNotFoundError` right after installing: check the import name vs the pip name.
- `ImportError: dlopen failed ... .so not found`: reinstall the package; if it persists the
  package's Android build is broken or missing a dependency — tell the user which one.
- A failed build from source: pip shows AndoC's error (file, line, message). A missing header or
  library usually means the package needs something Android lacks; C++ (`.cpp`, `g++` errors) means
  it can't be built here. Suggest an alternative rather than retrying.
- Big packages (scipy, opencv) take a while to download; that's normal.
