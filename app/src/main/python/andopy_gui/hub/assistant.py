"""The assistant on the hub's computer: it writes worlds with you, or changes them, by the Claude API and your own key.

    a = Assistant(shelf)                      # a worlds.Shelf: its folder is all the assistant can write to
    a.key = "..."                             # kept in a file only you can read; $ANTHROPIC_API_KEY will do as well
    a.look()                                  # which models there are: a.models, [(id, name)], once they've come
    a.ask("Make me a snow globe to stand in", "globe.py")        # goes on in a thread of its own; "globe.py": is open
    a.lines                                   # [Line(who, text)], as it's said: "you", "it", "does", "wrong"
    a.busy, a.stop()
    a.asks                                    # what it would like to do and may not without your word: a.answer(True)
    a.wrote                                   # names of files it has written since you last emptied this

Nothing's sent anywhere but to the API's own address, and nothing at all till something's asked.
"""
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request

from andopy_gui import gamepad
from andopy_gui.hub import worlds

URL = "https://api.anthropic.com"
VERSION = "2026-10-21"
FALLBACK = "server-side-fallback-2026-07-01"             # if a model won't, another may
MOST = 64000                                             # tokens of one answer
ROUNDS = 40                                              # answers with work in them, to one question
SECONDS = 25.0                                           # a world is tried for so long

SYSTEM = """You are the coding assistant on the computer in Andopy's hub: a house its user walks about in, usually \
in a VR headset, with a portal for each program in one folder. A program there is a "world": step through its portal \
and it runs. You write worlds with the user, and change them.

What a world is:
- One .py file in the folder, run with Python {python}, with Andopy's own modules (andopy_gui, andopy_voxel, \
procibattle and so on) and numpy. No other packages can be counted on, and there are no asset files: models, pictures \
and sound are generated, most of them by procibattle through andopy_gui.procgen.
- It opens with a docstring like \"\"\"Snow Globe: stand inside one and shake it.\"\"\" The part before the colon is \
the sign over its portal, and the rest is what's said to somebody standing before it.
- It draws with andopy_gui.gl: view = gl.window("Title"), then gl.run(view, draw). A 3D game that looks through a \
scene.Camera is all round the player in a headset with nothing more to do; camera.kind = "inside" is somebody's own \
eyes. Use andopy_gui.controls for the controls, so that it can be played with VR hands, a gamepad, or keys and mouse.
- Lengths are metres and +Y is up. Real sizes matter in a headset. Never move or turn the camera by itself there, and \
keep it at 72 frames a second: few draw calls, and no slow Python for each frame.

How to work:
- The guides tell how Andopy's modules are used. Read those a world needs before you write it (andopy-vr and \
andopy-scene for nearly any, andopy-procgen for models): don't guess at names. The worlds in the folder are \
examples too.
- write_file makes a new world or replaces one; edit_file changes a part. The user's old version is kept. Andopy's own \
examples can be read, and are copied when they're changed.
- After writing or changing a world, try it with try_world, and put right what it says. The user is asked first.
- Only the user can see how it looks. Ask for what you can't know, and take them at their word.

How to answer: briefly, in plain words; it's read on a screen in a headset. Don't repeat code you've written to a \
file. End with what to look for in the world.

The guides:
{guides}"""

NAME = {"type": "string", "description": "The file's name, such as snow_globe.py"}
TOOLS = [
    ("list_worlds", "The worlds in the folder: their files, titles, and what they are.", {}, ()),
    ("read_guide", "Reads one of the guides to Andopy's modules.", {"name": {"type": "string"}}, ("name",)),
    ("read_file", "Reads a world's program, with numbered lines: all of it, or from one line to another.",
     {"name": NAME, "first": {"type": "integer"}, "last": {"type": "integer"}}, ("name",)),
    ("write_file", "Writes a world's whole program, new or in the place of the old one.",
     {"name": NAME, "text": {"type": "string"}}, ("name", "text")),
    ("edit_file", "Changes a part of a world's program: old must be in it exactly once, spaces and all.",
     {"name": NAME, "old": {"type": "string"}, "new": {"type": "string"}}, ("name", "old", "new")),
    ("try_world", "Runs a world for a few seconds, unseen by the user, and says what it printed and whether it went "
     "wrong. The user is asked first.", {"name": NAME}, ("name",))]
KINDS = {"string": str, "integer": int}


class Line:
    """Something said: who ("you", "it", "does": what it's doing; "wrong"), text."""

    def __init__(self, who, text=""):
        self.who, self.text = who, text


class ApiError(RuntimeError):
    def __init__(self, text, status=0):
        super().__init__(text)
        self.status = status


def skills_folder():
    """Where Andopy's guides are here, or None."""
    here = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    spots = [os.environ.get("ANDOPY_SKILLS"), os.path.join(os.path.dirname(here), "assets", "skills")]
    try:
        import andopy_pc
        spots.append(os.path.join(os.path.dirname(andopy_pc.__file__), "skills"))
    except ImportError:
        pass
    return next((p for p in spots if p and os.path.isdir(p)), None)


def guides():
    """{name: (summary, text)} of them."""
    out, folder = {}, skills_folder()
    for file in sorted(os.listdir(folder)) if folder else ():
        if file.endswith(".md"):
            text = worlds._read(os.path.join(folder, file))
            m = re.match(r"---\n(.*?)\n---\n(.*)", text, re.S)
            about = re.search(r"^summary: *(.+)$", m[1], re.M) if m else None
            out[file[:-3]] = (about[1].strip() if about else "", m[2] if m else text)
    return out


def _kept():
    return os.path.join(os.path.dirname(gamepad._path()), "assistant.json")


class Assistant:
    """See the module's doc."""

    def __init__(self, shelf, url=None):
        import platform
        self.shelf, self.url = shelf, (url or URL).rstrip("/")
        self.lines, self.busy, self.asks, self.wrote = [], False, None, []
        self.models, self.why, self.looking = [], "", False
        self.messages = []                               # what's been said, as the API has it: only ever added to
        self.guides = guides()
        self.system = SYSTEM.format(python=platform.python_version(), guides="\n".join(
            f"- {name}: {about}" for name, (about, _) in self.guides.items()))
        self._stop, self._answer, self._heard = threading.Event(), None, threading.Event()
        self._plain, self._can, self._reply = set(), {}, None
        try:
            with open(_kept(), encoding="utf-8") as f:
                self._mine = dict(json.load(f))
        except (OSError, ValueError, TypeError):
            self._mine = {}

    # ------------------------------------------------------------------ the key, and the model
    @property
    def key(self):
        return self._mine.get("key") or os.environ.get("ANTHROPIC_API_KEY", "")

    @key.setter
    def key(self, key):
        self._keep(key=key.strip())
        self.models, self.why = [], ""

    @property
    def own_key(self):
        """Whether it's one that's kept here (and can be forgotten: key = "")."""
        return bool(self._mine.get("key"))

    @property
    def model(self):
        """The model's id: the one that was chosen, or the newest of the bigger ones."""
        ids = [i for i, _ in self.models]
        was = self._mine.get("model")
        return was if was in ids else next((i for i in ids if "opus" in i), ids[0] if ids else "")

    @model.setter
    def model(self, i):
        self._keep(model=i)

    def _keep(self, **what):
        self._mine.update(what)
        path = _kept()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(os.open(path + ".new", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            json.dump(self._mine, f)
        os.replace(path + ".new", path)

    def look(self):
        """Asks which models there are, in a thread."""
        if self.looking or self.busy or not self.key:
            return
        self.looking = True
        threading.Thread(target=self._look, daemon=True).start()

    def _look(self):
        try:
            self._models()
        except ApiError as e:
            self.why = str(e)
        finally:
            self.looking = False

    def _models(self):
        with self._send("/v1/models?limit=100") as r:
            data = json.load(r)["data"]
        self._can = {m["id"]: m for m in data}
        self.models, self.why = [(m["id"], m.get("display_name") or m["id"]) for m in data], ""

    # ------------------------------------------------------------------ talking to the API
    def _send(self, path, body=None, beta=None):
        """The answer to a request, open to be read. Tries again when it's worth it."""
        head = {"x-api-key": self.key, "anthropic-version": VERSION, "content-type": "application/json",
                "user-agent": "andopy-hub"}
        if beta:
            head["anthropic-beta"] = beta
        data = None if body is None else json.dumps(body).encode()
        for again in range(4):
            wait = 1.5 * 2 ** again
            try:
                return urllib.request.urlopen(urllib.request.Request(self.url + path, data, head), timeout=300)
            except urllib.error.HTTPError as e:
                with e:
                    text = e.read(20000).decode("utf-8", "replace")
                try:
                    said = json.loads(text)["error"]["message"]
                except (ValueError, KeyError, TypeError):
                    said = text[:300] or str(e.reason)
                if e.code not in (408, 409, 429, 500, 502, 503, 504, 529) or again == 3:
                    first = {401: "The key isn't one the API knows. ", 402: "There's something about the billing. ",
                             429: "That's more than your account may ask for just now. "}.get(e.code, "")
                    raise ApiError(first + said, e.code) from None
                try:
                    wait = min(30.0, float(e.headers.get("retry-after") or wait))
                except ValueError:
                    pass
            except OSError as e:                         # (URLError is one)
                if again == 3:
                    raise ApiError(f"The API can't be reached: {getattr(e, 'reason', e)}") from None
            if self._stop.wait(wait):
                raise ApiError("Stopped")

    def _body(self, model):
        can = self._can.get(model, {})
        caps = can.get("capabilities") or {}

        def has(*path):
            at = caps
            for p in path:
                at = (at or {}).get(p)
            return bool((at or {}).get("supported"))
        body = {"model": model, "max_tokens": min(MOST, can.get("max_tokens") or MOST), "stream": True,
                "system": [{"type": "text", "text": self.system, "cache_control": {"type": "ephemeral"}}],
                "tools": [{"name": n, "description": d, "eager_input_streaming": True, "input_schema": {
                    "type": "object", "properties": p, "required": list(r)}} for n, d, p, r in TOOLS],
                "messages": self.messages, "cache_control": {"type": "ephemeral"}}
        if has("thinking", "types", "adaptive"):
            body["thinking"] = {"type": "adaptive"}
        if has("effort", "medium"):
            body["output_config"] = {"effort": "medium"}
        return body

    def _one(self, model):
        """One answer: its content's blocks, and why it stopped."""
        body = self._body(model)
        if model not in self._plain:
            try:
                return self._read(self._send("/v1/messages", {**body, "fallbacks": "default"}, FALLBACK))
            except ApiError as e:
                if e.status != 400:
                    raise
            r = self._send("/v1/messages", body)         # (it has no other to go to: once more, without)
            self._plain.add(model)
            return self._read(r)
        return self._read(self._send("/v1/messages", body))

    def _read(self, r):
        """Takes in an answer as it comes."""
        blocks, parts, why, line = [], {}, None, None
        with r:
            try:
                for raw in r:
                    if self._stop.is_set():
                        raise ApiError("Stopped")
                    if not raw.startswith(b"data:"):
                        continue
                    e = json.loads(raw[5:])
                    kind = e.get("type")
                    if kind == "content_block_start":
                        n = e["index"]
                        while len(blocks) <= n:
                            blocks.append(None)
                        blocks[n], line = dict(e["content_block"]), None
                        parts[n] = []
                        if blocks[n]["type"] == "text":
                            line = self._say("it", blocks[n].get("text", ""))
                        elif blocks[n]["type"] == "tool_use":
                            line = self._say("does", _doing(blocks[n]["name"], {}))
                    elif kind == "content_block_delta":
                        b, d = blocks[e["index"]], e["delta"]
                        if d["type"] == "text_delta":
                            b["text"] += d["text"]
                            line.text = b["text"]
                        elif d["type"] == "thinking_delta":
                            b["thinking"] = b.get("thinking", "") + d["thinking"]
                        elif d["type"] == "signature_delta":
                            b["signature"] = b.get("signature", "") + d["signature"]
                        elif d["type"] == "input_json_delta":
                            parts[e["index"]].append(d["partial_json"])
                            if b["name"] in ("write_file", "edit_file"):
                                n = sum(map(len, parts[e["index"]]))
                                line.text = f"{_doing(b['name'], {})}: {n:,} letters so far"
                    elif kind == "content_block_stop":
                        b = blocks[e["index"]]
                        if b["type"] == "tool_use":
                            text = "".join(parts[e["index"]])
                            try:
                                b["input"] = json.loads(text) if text else b.get("input") or {}
                                if not isinstance(b["input"], dict):
                                    raise ValueError
                            except ValueError:
                                b["input"], b["_bad"] = {}, text
                            line.text = _doing(b["name"], b["input"])
                            b["_line"] = line
                    elif kind == "message_delta":
                        why = e["delta"].get("stop_reason") or why
                    elif kind == "error":
                        raise ApiError(e["error"].get("message") or "The API stopped in the middle of its answer")
            except (OSError, ValueError, KeyError, AttributeError) as e:
                raise ApiError(f"The answer broke off ({type(e).__name__})") from None
        if why is None:
            raise ApiError("The answer broke off")
        return [b for b in blocks if b is not None], why

    # ------------------------------------------------------------------ a question
    def ask(self, text, open_=None):
        """Asks it something. open_: the name of the file that's open on the computer."""
        if self.busy or not text.strip():
            return False
        self._say("you", text.strip())
        self.busy, self.asks = True, None
        self._stop.clear()
        at = f"(The file that's open: {open_})\n\n" if open_ else ""
        self._thread = threading.Thread(target=self._go, args=(at + text.strip(),), daemon=True)
        self._thread.start()
        return True

    def stop(self):
        self._stop.set()
        self._heard.set()

    def answer(self, yes):
        """What the user says to a.asks."""
        self._answer, self.asks = bool(yes), None
        self._heard.set()

    def new(self):
        """A new talk: the old one's forgotten."""
        if not self.busy:
            self.lines, self.messages = [], []

    def _say(self, who, text=""):
        self.lines.append(Line(who, text))
        return self.lines[-1]

    def _go(self, text):
        self.messages.append({"role": "user", "content": text})
        try:
            if not self.models:
                self._models()
            if not self.model:
                raise ApiError("The key has no models to ask")
            for _ in range(ROUNDS):
                if self._turn(*self._one(self.model)):
                    return
                if self._stop.is_set():
                    raise ApiError("Stopped")
            self._say("wrong", "It's been at it for a long time. Say \"go on\" if it should.")
        except ApiError as e:
            self._say("wrong", str(e))
        except Exception as e:  # noqa: BLE001  whatever it was, the computer goes on
            self._say("wrong", f"{type(e).__name__}: {e}")
        finally:
            self._tidy()
            self.busy, self.asks = False, None

    def _turn(self, blocks, why):
        """Takes an answer into the talk, and does what it asks for. Whether that was all."""
        calls = [b for b in blocks if b["type"] == "tool_use"] if why == "tool_use" else []
        if not calls:                                    # (one that was cut off may have half a call in it)
            blocks = [b for b in blocks if b["type"] != "tool_use"]
        if any(b["type"] != "thinking" for b in blocks):
            self.messages.append({"role": "assistant", "content": [
                {k: v for k, v in b.items() if not k.startswith("_")} for b in blocks]})
        if calls:
            self.messages.append({"role": "user", "content": [self._do(b) for b in calls]})
            return False
        if why == "refusal":
            self._say("wrong", "It won't help with that.")
        elif why == "max_tokens":
            self._say("wrong", "That was too long for one answer. Ask for it in smaller parts.")
        elif why not in ("end_turn", "stop_sequence", "pause_turn"):
            self._say("wrong", f"It stopped there ({why}).")
        return why != "pause_turn"

    def _tidy(self):
        """Takes back a question nobody answered, and a call with no result: the rest has been said."""
        while self.messages:
            m = self.messages[-1]
            half = m["role"] == "assistant" and any(b["type"] == "tool_use" for b in m["content"])
            if not half and (m["role"] == "assistant" or isinstance(m["content"], list)):
                return
            self.messages.pop()

    # ------------------------------------------------------------------ what it can do
    def _do(self, b):
        """Does one thing it asked for: the block that says how it went."""
        name, given = b["name"], b["input"]
        out = {"type": "tool_result", "tool_use_id": b["id"]}
        if "_bad" in b:
            return {**out, "is_error": True, "content": json.dumps({"INVALID_JSON": b["_bad"]})}
        try:
            if self._stop.is_set():
                raise ValueError("The user stopped you")
            tool = next((t for t in TOOLS if t[0] == name), None)
            if tool is None:
                raise ValueError(f"There's no tool {name!r}")
            for k in tool[3]:
                if k not in given:
                    raise ValueError(f"{k} is missing")
            for k, v in given.items():
                if k not in tool[2] or not isinstance(v, KINDS[tool[2][k]["type"]]) or isinstance(v, bool):
                    raise ValueError(f"{k} isn't right: {json.dumps(v)[:80]}")
            return {**out, "content": getattr(self, "_" + name)(**given) or "(nothing)"}
        except (ValueError, OSError) as e:
            if b.get("_line") is not None:
                b["_line"].text += f" (no: {e})"[:120]
            return {**out, "is_error": True, "content": str(e)}

    def _path(self, name, there=True):
        if name != os.path.basename(name) or not re.fullmatch(r"\w[\w\- ]*\.py", name):
            raise ValueError("A world is a .py file in the folder: letters, digits and _ in its name")
        path = os.path.join(self.shelf.folder, name)
        if there and not os.path.isfile(path):
            raise ValueError(f"There's no {name}")
        return path

    def _list_worlds(self):
        self.shelf.look()
        return "\n".join(f"{os.path.basename(w.path)} ({'the user' if w.own else 'an example'}'s): {w.title}: {w.about}"
                         for w in list(self.shelf.worlds))

    def _read_guide(self, name):
        if name not in self.guides:
            raise ValueError("The guides are: " + ", ".join(self.guides))
        return self.guides[name][1]

    def _read_file(self, name, first=1, last=None):
        lines = worlds._read(self._path(name)).split("\n")
        first = max(1, first)
        return "\n".join(f"{i}\t{t}" for i, t in enumerate(lines[first - 1:last], first))

    def _write_file(self, name, text):
        self._path(name, False)
        self.shelf.write(name, text, keep=True)
        self.wrote.append(name)
        try:
            compile(text, name, "exec")
        except (SyntaxError, ValueError) as e:
            return f"Written, but it's not Python yet: {e}"
        return f"Written: {len(text.splitlines())} lines"

    def _edit_file(self, name, old, new):
        text = worlds._read(self._path(name))
        n = text.count(old) if old else 0
        if n != 1:
            raise ValueError("That isn't in the file" if n == 0 else f"That's in the file {n} times: give more of it")
        return self._write_file(name, text.replace(old, new))

    def _try_world(self, name):
        path = self._path(name)
        self._heard.clear()
        self._answer, self.asks = None, f"Run {name} for a few seconds, to see whether it works?"
        while self._answer is None and not self._stop.is_set():
            self._heard.wait(0.5)
        self.asks = None
        if not self._answer:
            raise ValueError("The user said no")
        world = worlds.World(path, True, worlds._read(path))
        run = worlds.Run(world, vr=False, env={"ANDOPY_VR": "pretend", "ANDOPY_FRAMES": "240",
                                               "ANDOPY_UNSEEN": "1"})
        try:
            until = time.perf_counter() + SECONDS
            while not run.over and time.perf_counter() < until and not self._stop.wait(0.1):
                pass
            over = run.over
            if not over:
                run.stop()
            said, wrong = run.said[-6000:], run.error if over else ""
        finally:
            run.close()
        if wrong:
            return f"It went wrong:\n{wrong[-6000:]}"
        return ("It ran for 240 frames, and nothing went wrong." if over else
                f"Nothing went wrong in {SECONDS:.0f} seconds.") + (f" It printed:\n{said}" if said.strip() else "")


def _doing(name, given):
    """What a tool's at, in words."""
    n = given.get("name", "a world" if name != "read_guide" else "a guide")
    return {"list_worlds": "Looks at the worlds", "read_guide": f"Reads the guide {n}", "read_file": f"Reads {n}",
            "write_file": f"Writes {n}", "edit_file": f"Changes {n}", "try_world": f"Tries {n}"}.get(name, name)
