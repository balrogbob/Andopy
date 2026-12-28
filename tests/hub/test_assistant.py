"""Tests the hub's assistant against a stand-in for the API: xvfb-run -a python tests/hub/test_assistant.py"""
import json
import os
import shutil
import stat
import sys
import tempfile
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
KEPT = tempfile.mkdtemp(prefix="andopy-hub-")
os.environ.update(XDG_CONFIG_HOME=os.path.join(KEPT, "config"), HOME=KEPT)
os.environ.pop("ANTHROPIC_API_KEY", None)
sys.path.insert(0, os.path.join(ROOT, "pc"))
import andopy_pc  # noqa: E402

andopy_pc.setup()
from andopy_gui.hub import assistant, worlds  # noqa: E402

failures, asked, answers = [], [], []


def check(name, cond, detail=""):
    if not cond:
        failures.append(name)
        print("FAIL", name, detail)


class Api(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def _give(self, code, data, kind="application/json"):
        self.send_response(code)
        self.send_header("content-type", kind)
        self.send_header("retry-after", "0")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.headers["x-api-key"] != "k-1":
            return self._give(401, b'{"type":"error","error":{"type":"authentication_error","message":"invalid key"}}')
        caps = {"thinking": {"supported": True, "types": {"adaptive": {"supported": True}}},
                "effort": {"supported": True, "medium": {"supported": True}}}
        self._give(200, json.dumps({"data": [
            {"id": "small-1", "display_name": "Small", "max_tokens": 9000, "capabilities": None},
            {"id": "big-opus-1", "display_name": "Big", "max_tokens": 128000, "capabilities": caps}]}).encode())

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        asked.append((body, self.headers.get("anthropic-beta")))
        code, blocks, why = answers.pop(0)
        if code != 200:
            return self._give(code, b'{"type":"error","error":{"type":"x","message":"no such luck"}}')
        out = [{"type": "message_start", "message": {}}]
        for i, b in enumerate(blocks):
            text = b.get("text") or b.get("raw") or json.dumps(b.get("input", {}))
            empty = {**b, "text": ""} if b["type"] == "text" else {"type": "thinking", "thinking": ""} \
                if b["type"] == "thinking" else {"type": "tool_use", "id": b["id"], "name": b["name"], "input": {}}
            out.append({"type": "content_block_start", "index": i, "content_block": empty})
            for k in range(0, len(text), 11):
                d = {"type": "text_delta", "text": text[k:k + 11]} if b["type"] == "text" else \
                    {"type": "input_json_delta", "partial_json": text[k:k + 11]}
                if b["type"] != "thinking":
                    out.append({"type": "content_block_delta", "index": i, "delta": d})
            if b["type"] == "thinking":
                out.append({"type": "content_block_delta", "index": i,
                            "delta": {"type": "signature_delta", "signature": "sig"}})
            out.append({"type": "content_block_stop", "index": i})
        if why:
            out.append({"type": "message_delta", "delta": {"stop_reason": why}})
        self._give(200, "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in out).encode(),
                   "text/event-stream")


def text(s):
    return {"type": "text", "text": s}


def call(n, tool, **given):
    return {"type": "tool_use", "id": f"t{n}", "name": tool, "input": given}


THINK = {"type": "thinking"}


def new():
    folder = tempfile.mkdtemp(prefix="andopy-worlds-")
    a = assistant.Assistant(worlds.Shelf(folder, fill=False), URL)
    a.key = "k-1"
    del asked[:], answers[:]
    return a


def wait(a, yes=None, most=60):
    until = time.time() + most
    while a.busy and time.time() < until:
        if a.asks and yes is not None:
            a.answer(yes)
        time.sleep(0.01)
    check("it's done", not a.busy)


def test_a_world_is_written():
    a = new()
    prog = '"""Snow Globe: shake it."""\nprint("it snows")\n'
    answers[:] = [(200, [THINK, text("I'll look first."), call(1, "read_guide", name="andopy-vr"),
                         call(2, "list_worlds")], "tool_use"),
                  (200, [call(3, "write_file", name="globe.py", text=prog)], "tool_use"),
                  (200, [call(4, "edit_file", name="globe.py", old="snows", new="snowed")], "tool_use"),
                  (200, [call(5, "try_world", name="globe.py")], "tool_use"), (200, [text("Shake it.")], "end_turn")]
    check("asked", a.ask("a snow globe", "other.py"))
    check("not twice at once", not a.ask("and more"))
    wait(a, True)
    check("the bigger model", asked[0][0]["model"] == "big-opus-1" and asked[0][0]["thinking"] == {"type": "adaptive"})
    check("another may answer", asked[0][0]["fallbacks"] == "default" and asked[0][1] == assistant.FALLBACK)
    check("the guides are in it", "andopy-procgen: " in asked[0][0]["system"][0]["text"])
    now = worlds._read(os.path.join(a.shelf.folder, "globe.py"))
    check("written, and changed", now == prog.replace("snows", "snowed"))
    check("the old one's kept", len(os.listdir(os.path.join(a.shelf.folder, ".bin"))) == 1)
    said = [b["content"] for m in asked[-1][0]["messages"] if m["role"] == "user" and isinstance(m["content"], list)
            for b in m["content"]]
    check("it read the guide", "andopy_gui.vr" in said[0], said[0][:80])
    check("it tried it", "it snowed" in said[-1], said[-1])
    for (b, _), (c, _) in zip(asked, asked[1:]):         # what's been said is never changed
        check("only added to", c["messages"][:len(b["messages"])] == b["messages"] and c["system"] == b["system"] and
              c["tools"] == b["tools"])
    check("it's told", [q.who for q in a.lines] == ["you", "it", "does", "does", "does", "does", "does", "it"],
          [(q.who, q.text) for q in a.lines])
    check("which files", a.wrote == ["globe.py", "globe.py"])
    check("the thought's sent back as it was", asked[1][0]["messages"][1]["content"][0] ==
          {"type": "thinking", "thinking": "", "signature": "sig"}, asked[1][0]["messages"][1])


def test_what_it_may_not():
    a = new()
    answers[:] = [(200, [call(1, "write_file", name="../out.py", text="x"), call(2, "read_file", name="nothing.py"),
                         call(3, "write_file", name="a.py"), {**call(4, "write_file"), "raw": '{"name": "a.py", "te'},
                         call(5, "write_file", name="mine.py", text="x = 1\n")], "tool_use"),
                  (200, [call(6, "try_world", name="mine.py")], "tool_use"), (200, [text("Well.")], "end_turn")]
    a.ask("try")
    wait(a, False)
    r = asked[1][0]["messages"][-1]["content"]
    check("only in the folder, and only as it should be", [b.get("is_error", False) for b in r] ==
          [True, True, True, True, False], r)
    check("half a call is sent back", "INVALID_JSON" in r[3]["content"])
    check("nothing's outside", not os.path.exists(os.path.join(os.path.dirname(a.shelf.folder), "out.py")))
    check("and not run unless you say so", "said no" in asked[2][0]["messages"][-1]["content"][0]["content"])


def test_when_it_goes_wrong():
    a = new()
    answers[:] = [(529, [], ""), (400, [], ""), (200, [text("Hello.")], "end_turn"), (200, [text("Hel")], None),
                  (200, [text("Again."), call(1, "write_file", name="a.py", text="1")], "max_tokens"),
                  (400, [], ""), (200, [], "refusal")]
    a.ask("hi")
    wait(a)
    check("again if it's busy", a.lines[-1].text == "Hello.")
    check("and plainly if it must be", "fallbacks" not in asked[2][0])
    a.ask("hi again")
    wait(a)
    check("broken off", a.lines[-1].who == "wrong" and len(a.messages) == 2, a.messages)
    a.ask("write")
    wait(a)
    check("cut off: nothing's written", not a.wrote and len(a.messages) == 4 and "too long" in a.lines[-1].text)
    a.ask("no")
    wait(a)
    check("what it said is there", "no such luck" in a.lines[-1].text and len(a.messages) == 4)
    a.ask("no")
    wait(a)
    check("it won't", "won't" in a.lines[-1].text and len(a.messages) == 4)
    a.key = "wrong"
    a.ask("hi")
    wait(a)
    check("a wrong key", "isn't one" in a.lines[-1].text, a.lines[-1].text)
    if os.name == "posix":
        check("nobody else reads the key", stat.S_IMODE(os.stat(assistant._kept()).st_mode) == 0o600)
    check("it isn't shown", "wrong" not in "".join(q.text for q in a.lines))


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", 0), Api)
    URL = f"http://127.0.0.1:{server.server_port}"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    for name, t in list(globals().items()):
        if name.startswith("test_") and (not sys.argv[1:] or name in sys.argv[1:]):
            try:
                t()
            except Exception:  # noqa: BLE001
                failures.append(name)
                traceback.print_exc()
            print("--", name)
    shutil.rmtree(KEPT, ignore_errors=True)
    print("FAILED: " + ", ".join(failures) if failures else "all assistant tests passed")
    sys.exit(bool(failures))
