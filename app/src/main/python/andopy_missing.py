"""What a program that stopped at an import needs from pip.

    andopy_missing.note(error, "game.py")     # the exception it ended with: remembers what's missing
    andopy_missing.packages()                 # ["pillow", "requests"], by pip's names; [] if it wasn't that

All that the program and its own modules import is looked at, so that what's missing comes at once, and not one by one.
"""
import ast
import importlib.util
import os
import sys

__all__ = ["PACKAGES", "note", "package", "packages", "wanted"]

# What's imported: what pip calls it, where that's another name. (Small and capital letters, "-" and "_" are the same
# to pip.) Some of these names belong to something else on PyPI, as serial, jwt, magic, docx and fitz do.
PACKAGES = {
    # pictures, video, sound
    "PIL": "pillow", "Image": "pillow", "ImageDraw": "pillow", "ImageTk": "pillow", "cv2": "opencv-python",
    "skimage": "scikit-image", "fitz": "pymupdf", "cairo": "pycairo", "ffmpeg": "ffmpeg-python", "vlc": "python-vlc",
    "speech_recognition": "SpeechRecognition", "rtmidi": "python-rtmidi", "OpenGL": "PyOpenGL", "Imath": "OpenEXR",
    "stl": "numpy-stl", "barcode": "python-barcode", "mpl_toolkits": "matplotlib", "pylab": "matplotlib",
    "wx": "wxPython", "gi": "PyGObject", "Xlib": "python-xlib", "pyray": "raylib",
    # numbers and learning
    "sklearn": "scikit-learn", "skopt": "scikit-optimize", "skbio": "scikit-bio", "surprise": "scikit-surprise",
    "umap": "umap-learn", "community": "python-louvain", "llama_cpp": "llama-cpp-python", "faiss": "faiss-cpu",
    "imblearn": "imbalanced-learn", "talib": "TA-Lib", "osgeo": "GDAL", "Bio": "biopython", "OCC": "pythonocc-core",
    "ot": "POT", "pywt": "PyWavelets", "z3": "z3-solver", "pysat": "python-sat", "spellchecker": "pyspellchecker",
    "MeCab": "mecab-python3",
    # the web
    "bs4": "beautifulsoup4", "BeautifulSoup": "beautifulsoup4", "websocket": "websocket-client",
    "socketio": "python-socketio", "engineio": "python-engineio", "socks": "PySocks", "sockshandler": "PySocks",
    "dns": "dnspython", "whois": "python-whois", "nmap": "python-nmap", "OpenSSL": "pyOpenSSL", "jwt": "PyJWT",
    "jose": "python-jose", "seleniumwire": "selenium-wire", "rest_framework": "djangorestframework",
    "corsheaders": "django-cors-headers", "environ": "django-environ", "crispy_forms": "django-crispy-forms",
    "debug_toolbar": "django-debug-toolbar", "django_filters": "django-filter", "multipart": "python-multipart",
    "newspaper": "newspaper3k", "readability": "readability-lxml", "googlesearch": "googlesearch-python",
    "wikipediaapi": "Wikipedia-API",
    # talking to services
    "telegram": "python-telegram-bot", "telebot": "pyTelegramBotAPI", "discord": "discord.py", "slack": "slackclient",
    "facebook": "facebook-sdk", "github": "PyGithub", "gitlab": "python-gitlab", "git": "GitPython",
    "atlassian": "atlassian-python-api", "nio": "matrix-nio", "googleapiclient": "google-api-python-client",
    "apiclient": "google-api-python-client", "google.auth": "google-auth", "google.oauth2": "google-auth",
    "google.protobuf": "protobuf", "google.genai": "google-genai", "google.generativeai": "google-generativeai",
    "google.cloud.storage": "google-cloud-storage", "google.cloud.bigquery": "google-cloud-bigquery",
    "google.cloud.firestore": "google-cloud-firestore", "google.cloud.vision": "google-cloud-vision",
    "google.cloud.speech": "google-cloud-speech", "google.cloud.texttospeech": "google-cloud-texttospeech",
    "google.cloud.translate": "google-cloud-translate", "google.cloud.pubsub_v1": "google-cloud-pubsub",
    "google.cloud.pubsub": "google-cloud-pubsub", "google.api_core": "google-api-core", "grpc": "grpcio",
    "grpc_tools": "grpcio-tools", "azure.storage.blob": "azure-storage-blob", "azure.identity": "azure-identity",
    "azure.cosmos": "azure-cosmos", "azure.core": "azure-core",
    # files and documents
    "yaml": "PyYAML", "ruamel.yaml": "ruamel.yaml", "docx": "python-docx", "pptx": "python-pptx", "odf": "odfpy",
    "pdfminer": "pdfminer.six", "fpdf": "fpdf2", "magic": "python-magic", "frontmatter": "python-frontmatter",
    "snappy": "python-snappy", "umsgpack": "u-msgpack-python", "bson": "pymongo", "dotenv": "python-dotenv",
    "decouple": "python-decouple",
    # databases
    "MySQLdb": "mysqlclient", "mysql": "mysql-connector-python", "psycopg2": "psycopg2-binary", "gridfs": "pymongo",
    "memcache": "python-memcached", "playhouse": "peewee",
    # secrets
    "Crypto": "pycryptodome", "Cryptodome": "pycryptodomex", "nacl": "PyNaCl", "argon2": "argon2-cffi",
    "gnupg": "python-gnupg", "sha3": "pysha3",
    # hardware
    "serial": "pyserial", "usb": "pyusb", "usb1": "libusb1", "hid": "hidapi", "bluetooth": "PyBluez",
    "smbus": "smbus-cffi", "RPi": "RPi.GPIO", "board": "Adafruit-Blinka", "busio": "Adafruit-Blinka",
    "digitalio": "Adafruit-Blinka", "adafruit_dht": "adafruit-circuitpython-dht", "can": "python-can",
    "paho": "paho-mqtt", "zmq": "pyzmq", "kasa": "python-kasa", "miio": "python-miio", "cups": "pycups",
    "escpos": "python-escpos",
    # everything else
    "attr": "attrs", "dateutil": "python-dateutil", "slugify": "python-slugify", "past": "future",
    "daemon": "python-daemon", "crontab": "python-crontab", "progressbar": "progressbar2", "cpuinfo": "py-cpuinfo",
    "pynvml": "nvidia-ml-py", "mpu6050": "mpu6050-raspberrypi", "zope.interface": "zope.interface",
    "speedtest": "speedtest-cli", "webview": "pywebview",
    # written for an older Python, whose own these were
    "distutils": "setuptools", "pkg_resources": "setuptools<81", "imp": "zombie-imp", "audioop": "audioop-lts",
    "cgi": "legacy-cgi", "cgitb": "legacy-cgi", "aifc": "standard-aifc", "asynchat": "standard-asynchat",
    "asyncore": "standard-asyncore", "chunk": "standard-chunk", "crypt": "standard-crypt",
    "imghdr": "standard-imghdr", "mailcap": "standard-mailcap", "nntplib": "standard-nntplib",
    "pipes": "standard-pipes", "smtpd": "standard-smtpd", "sndhdr": "standard-sndhdr", "sunau": "standard-sunau",
    "telnetlib": "standard-telnetlib", "uu": "standard-uu", "xdrlib": "standard-xdrlib",
}
# These are for Windows alone, or need more of a system than Android has: pip can't bring them.
NEVER = {"win32api", "win32con", "win32gui", "win32com", "win32clipboard", "win32file", "win32process", "win32event",
         "win32service", "win32serviceutil", "win32print", "win32ui", "pythoncom", "pywintypes", "winerror", "wmi",
         "winsound", "winreg", "msvcrt", "comtypes", "pywinauto", "kivy", "kivymd", "tkinter", "turtle", "_tkinter",
         "google", "azure", "java", "android", "jnius", "machine", "micropython", "utime", "bpy", "gimpfu", "maya",
         "unreal",
         # (Python 2's)
         "Tkinter", "ttk", "tkMessageBox", "tkFileDialog", "Queue", "ConfigParser", "StringIO", "cStringIO", "cPickle",
         "urllib2", "urlparse", "httplib", "commands", "HTMLParser", "Cookie", "cookielib", "thread", "__builtin__"}
MOST = 200                                               # so many of the program's own files are looked at
_found = []


def package(name):
    """What pip calls the one that has this module ("google.cloud.storage"), or "" if it can't bring it."""
    parts = name.split(".")
    for n in range(len(parts), 0, -1):
        got = PACKAGES.get(".".join(parts[:n]))
        if got:
            return got
    return "" if parts[0] in NEVER or parts[0] in sys.stdlib_module_names else parts[0]


def _here(name):
    """Whether a module can be imported."""
    if name in sys.modules:
        return sys.modules[name] is not None
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, AttributeError, ValueError):    # (its package isn't there, or is a plain module)
        return False
    except Exception:  # noqa: BLE001  (it's there: something in it goes wrong)
        return True


_SOFT = {"ImportError", "ModuleNotFoundError", "Exception", "BaseException"}


def _softened(node):
    """Whether a try: goes on without what's imported in it."""
    for h in node.handlers:
        kinds = [h.type] if not isinstance(h.type, ast.Tuple) else h.type.elts
        if any(k is None or getattr(k, "id", getattr(k, "attr", "")) in _SOFT for k in kinds):
            return True
    return False


def _imports(tree):
    """The modules that code can't do without: those in a try: that it has an answer for are left out."""
    out, todo = [], [tree]
    while todo:
        node = todo.pop()
        if isinstance(node, ast.Import):
            out += [(a.lineno, a.col_offset, a.name) for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0 and node.module:
                out += [(a.lineno, a.col_offset, node.module + ("" if a.name == "*" else "." + a.name))
                        for a in node.names]
        elif isinstance(node, (ast.Try, getattr(ast, "TryStar", ast.Try))) and _softened(node):
            todo += node.orelse + node.finalbody
        elif isinstance(node, ast.If) and "TYPE_CHECKING" in ast.dump(node.test):
            todo += node.orelse
        else:
            todo += ast.iter_child_nodes(node)
    return [name for _, _, name in sorted(out)]


def _own(folder, name):
    """The file in the program's own folder that has a module, or None."""
    parts = name.split(".")
    for n in range(len(parts), 0, -1):
        at = os.path.join(folder, *parts[:n])
        for path in (at + ".py", os.path.join(at, "__init__.py")):
            if os.path.isfile(path):
                return path
    return None


def wanted(path, folder=None):
    """The modules that a program, and its own beside it, import and that aren't here: their names, in order."""
    folder = folder or os.path.dirname(os.path.abspath(path))
    todo, seen, out = [os.path.abspath(path)], set(), []
    while todo and len(seen) < MOST:
        file = todo.pop(0)
        if file in seen:
            continue
        seen.add(file)
        try:
            with open(file, "rb") as f:
                names = _imports(ast.parse(f.read()))
        except (OSError, SyntaxError, ValueError, RecursionError):
            continue
        for name in names:
            top = name.split(".")[0]
            own = _own(folder, name)
            if own or os.path.isdir(os.path.join(folder, top)):
                if own:
                    todo.append(own)
                continue
            whole = next((p for p in PACKAGES if "." in p and (name + ".").startswith(p + ".")), None)
            if (not _here(top) or whole and not _here(whole)) and name not in out:
                out.append(name)
    return out


def note(error, path=None, folder=None):
    """Remembers what a program that ended with this exception needs: nothing, if it wasn't for want of a module."""
    global _found
    seen, e = set(), error
    while e is not None and id(e) not in seen and not isinstance(e, ModuleNotFoundError):
        seen.add(id(e))                                  # (it may have said so in its own words, and stopped)
        e = e.__cause__ or e.__context__
    if not isinstance(e, ModuleNotFoundError) or not e.name:
        return
    _found = []
    folder = folder or (os.path.dirname(os.path.abspath(path)) if path else "")
    top = e.name.split(".")[0]
    names = wanted(path, folder) if path else []
    if not (folder and (_own(folder, top) or os.path.isdir(os.path.join(folder, top)))) and \
            (not _here(top) or e.name in PACKAGES) and e.name not in names:
        names.insert(0, e.name)
    for name in names:
        p = package(name)
        if p and p.lower() not in [q.lower() for q in _found]:
            _found.append(p)


def packages():
    """What note() has found."""
    return list(_found)
