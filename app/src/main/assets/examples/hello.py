# Welcome to Andopy, a free and open-source Python IDE for Android.
#
# Tap the green ▶ button to run this file.
# Open the ☰ menu to browse your files, or the ⋮ menu for the
# interactive Python console and the package installer (pip).

import platform
import sys

print("Hello from Python", platform.python_version())
print("Running on", sys.platform)

name = input("What's your name? ")
print(f"Nice to meet you, {name}!")
