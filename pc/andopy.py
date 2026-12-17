"""Run Andopy programs on a PC straight from a checkout, without installing:

    python pc/andopy.py run app/src/main/assets/examples/rts_skirmish.py

(see pc/andopy_pc/__main__.py; installed with pip, the same is the `andopy` command)."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from andopy_pc.__main__ import main  # noqa: E402

main()
