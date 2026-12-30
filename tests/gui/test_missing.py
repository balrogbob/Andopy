"""Tests for andopy_missing: what a program that stopped at an import needs from pip, by pip's names.

    python tests/gui/test_missing.py
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PYTHON = os.path.join(HERE, "..", "..", "app", "src", "main", "python")
# Runs a program as the console does, and says what it would offer to install.
RUN = """
import sys
sys.path.insert(0, sys.argv[1])
import types
sys.modules["andopy_native"] = types.SimpleNamespace(install=lambda: None)
import andopy_runner as r
class Bridge:
    lines = [l + "\\n" for l in sys.argv[3:]] + [""]
    said = ""
    def write(self, text, is_err): Bridge.said += text
    def readLine(self, wait): return self.lines.pop(0)
out = sys.stdout
b = Bridge()
code = r.run_repl(b, "", "", ".") if sys.argv[2] == "-" else r.run_script(sys.argv[2], b, "", "")
print(code, "|", r.missing_packages(), "|", b.said.strip().splitlines()[-1:], file=out)
"""
FILES = {
    "all.py": "import os\nimport PIL.Image as im, zz_beta\nfrom bs4 import BeautifulSoup\nfrom helpers import web\n"
              "from google.cloud import storage\nimport zz_beta.more\nimport win32api\n",
    "helpers/__init__.py": "",
    "helpers/web.py": "import websocket\nfrom . import other\nfrom typing import TYPE_CHECKING\n"
                      "if TYPE_CHECKING:\n    import zz_types\n",
    "soft.py": "try:\n    import cv2\nexcept ImportError:\n    cv2 = None\ntry:\n    import zz_other\n"
               "except (ValueError, ImportError):\n    pass\nimport sklearn.svm\n",
    "asks.py": "import sys\ntry:\n    import serial\nexcept ImportError:\n    sys.exit('This needs pyserial')\n",
    "later.py": "print('hello')\ndef go():\n    import yaml\ngo()\n",
    "old.py": "import telnetlib, pkg_resources\n",
    "fine.py": "import json\nprint(json.dumps(1))\n",
    "wrong.py": "import zz_never_reached if 0 else 1\n",
    "breaks.py": "try:\n    import cv2\nexcept ImportError:\n    cv2 = None\n1 / 0\n",
    "own.py": "import helpers.gone\n",
    "name.py": "from json import nothing\n",
}
WANT = {
    "all.py": (1, "pillow zz_beta beautifulsoup4 google-cloud-storage websocket-client"),
    "soft.py": (1, "scikit-learn"),
    "asks.py": (1, "pyserial"),
    "later.py": (1, "PyYAML"),
    "old.py": (1, "standard-telnetlib setuptools<81"),
    "fine.py": (0, ""),
    "wrong.py": (1, ""),
    "breaks.py": (1, ""),
    "own.py": (1, ""),
    "name.py": (1, ""),
}


def main():
    bad = 0
    with tempfile.TemporaryDirectory() as d:
        for name, text in FILES.items():
            path = os.path.join(d, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)

        def run(*args):
            # -S: without what this computer has installed.
            got = subprocess.run([sys.executable, "-S", "-c", RUN, PYTHON, *args], cwd=d, capture_output=True,
                                 text=True)
            parts = got.stdout.split(" | ")
            return (int(parts[0]), parts[1].strip(), parts[2]) if len(parts) == 3 else (None, got.stdout, got.stderr)

        for name, want in WANT.items():
            got = run(os.path.join(d, name))
            ok = got[:2] == want
            bad += not ok
            print("ok  " if ok else "FAIL", name, got)
        got = run("-", "x = 1", "import cv2", "x")
        ok = got[1] == "opencv-python"
        bad += not ok
        print("ok  " if ok else "FAIL", "the interactive console", got)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
