"""Copy the procibattle asset generator into Andopy's bundled Python.

    python tools/sync_procibattle.py /path/to/procibattle

Copies the procibattle package (its Python modules only: not the command line, the web editor and
its local server, the engine demos or caches, none of which Andopy uses) to app/src/main/python/procibattle,
with procibattle's LICENSE (it has its own license, not Andopy's), and records the source commit in VERSION.
"""
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEST = os.path.join(ROOT, "app", "src", "main", "python", "procibattle")
SKIP_DIRS = {"__pycache__", "gui", "engine"}
SKIP_FILES = {"__main__.py"}


def main(src):
    pkg = os.path.join(src, "procibattle")
    if not os.path.isfile(os.path.join(pkg, "__init__.py")):
        sys.exit(f"{src} is not a procibattle checkout (no procibattle/__init__.py)")
    if os.path.isdir(DEST):
        shutil.rmtree(DEST)
    count = 0
    for folder, dirs, files in os.walk(pkg):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        out = os.path.join(DEST, os.path.relpath(folder, pkg))
        for name in sorted(files):
            if name.endswith(".py") and name not in SKIP_FILES:
                os.makedirs(out, exist_ok=True)
                shutil.copy2(os.path.join(folder, name), os.path.join(out, name))
                count += 1
    licence = os.path.join(src, "LICENSE")
    if not os.path.isfile(licence):
        sys.exit(f"{src} has no LICENSE: Andopy must ship procibattle's license with it")
    shutil.copy2(licence, os.path.join(DEST, "LICENSE"))
    try:
        rev = subprocess.run(["git", "-C", src, "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                             check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        rev = "unknown"
    with open(os.path.join(DEST, "VERSION"), "w", encoding="utf-8") as f:
        f.write(f"procibattle {rev}: https://github.com/balrogbob/Procibattle\n")
    print(f"copied {count} modules from {src} ({rev}) to {os.path.relpath(DEST, ROOT)}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
