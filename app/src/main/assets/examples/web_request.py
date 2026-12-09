"""Fetches JSON from the internet using only the standard library.

To use third-party packages such as `requests`, open the ⋮ menu,
choose "Packages (pip)" and install them.
"""

import json
import urllib.request

url = "https://pypi.org/pypi/pip/json"
with urllib.request.urlopen(url, timeout=15) as response:
    data = json.load(response)

info = data["info"]
print("Package:", info["name"])
print("Latest version:", info["version"])
print("Summary:", info["summary"])
