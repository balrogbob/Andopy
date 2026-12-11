---
name: packages
summary: Installing Python packages on Andopy: the user installs them from the pip screen (you can't), wheels only, which native packages work (numpy, pandas, pillow…), and what to do on ModuleNotFoundError.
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
- pip on Android installs **wheels only**; it cannot build from source (no compiler on the device).
- **Pure-Python packages** from PyPI always work: requests, rich, beautifulsoup4, pyyaml, sympy,
  networkx, tabulate, attrs, …
- **Packages with native code** need an Android build. Andopy points pip at Chaquopy's package
  index automatically. Available there (Python 3.13 builds may lag; check the pip screen):
  numpy, pandas, pillow, matplotlib, scipy, scikit-learn, opencv, cryptography, lxml, and more.
  If pip says "no matching distribution", there's no Android build: suggest a pure-Python alternative.
- Native libraries that come as separate packages (e.g. numpy's OpenBLAS) are found automatically.
- **Not available:** pygame (use tkinter for graphics and the built-in `andopy_audio` for sound), Kivy, PyQt/PySide, wxPython, tkinter from PyPI (Andopy has its own
  tkinter built in; see the andopy-gui guide), anything needing a desktop window system,
  CUDA/GPU packages, and packages that only ship source distributions with C code.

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
- Big packages (scipy, opencv) take a while to download; that's normal.
