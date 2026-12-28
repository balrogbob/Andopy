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
        if self.path == "/v1/models" and "x-api-key" not in self.headers:            # (asked as OpenAI's is)
            if self.headers["authorization"] not in (None, "Bearer k-2"):
                return self._give(401, b'{"error":{"message":"bad key"}}')
            return self._give(200, b'{"object":"list","data":[{"id":"home-1"},{"id":"home-2"}]}')
        if self.headers["x-api-key"] != "k-1":
            return self._give(401, b'{"type":"error","error":{"type":"authentication_error","message":"invalid key"}}')
        caps = {"thinking": {"supported": True, "types": {"adaptive": {"supported": True}}},
                "effort": {"supported": True, "medium": {"supported": True}}}
        self._give(200, json.dumps({"data": [
            {"id": "small-1", "display_name": "Small", "max_tokens": 9000, "capabilities": None},
            {"id": "big-opus-1", "display_name": "Big", "max_tokens": 128000, "capabilities": caps}]}).encode())

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        if self.path == "/v1/chat/completions":
            asked.append((body, self.headers.get("authorization")))
            code, out = answers.pop(0)
            return self._give(code, out.encode(), "text/event-stream" if code == 200 else "application/json")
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
    a.service, a.key = "claude", "k-1"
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


def chunks(*deltas, why="stop", end=True):
    """An answer of a server that's asked as OpenAI's is."""
    out = [{"choices": [{"index": 0, "delta": d}]} for d in deltas]
    out += [{"choices": [{"index": 0, "delta": {}, "finish_reason": why}]}, {"choices": [], "usage": {}}]
    return 200, "".join(f"data: {json.dumps(e)}\n\n" for e in out) + "data: [DONE]\n\n" * end


def calls(*made, ids=True):
    """Its calls, in pieces."""
    for i, (tool, given) in enumerate(made):
        yield {"tool_calls": [{"index": i, **({"id": f"c{i}"} if ids else {}), "type": "function",
                               "function": {"name": tool, "arguments": ""}}]}
        given = json.dumps(given)
        for k in range(0, len(given), 9):
            yield {"tool_calls": [{"index": i, "function": {"arguments": given[k:k + 9]}}]}


def test_a_server_of_ones_own():
    a = new()
    a.service, a.address = "open", URL.split("://")[1] + "/v1/chat/completions"
    check("the address", a.address == URL + "/v1", a.address)
    check("no key's needed, and Claude's isn't sent", a.ready and not a.key and not a.own_key)
    prog = '"""Pond: quiet."""\nprint("a frog")\n'
    answers[:] = [chunks({"role": "assistant", "content": "<thi"}, {"content": "nk>hm</think>I'll "},
                         {"content": "look."}, *calls(("read_guide", {"name": "andopy-vr"}),
                                                      ("read_file", {"name": "no.py"})), why="tool_calls"),
                  chunks(*calls(("write_file", {"name": "pond.py", "text": prog}), ids=False), why="stop"),
                  chunks({"content": "There's a frog."}, end=False)]
    a.ask("a pond")
    wait(a)
    check("written", worlds._read(os.path.join(a.shelf.folder, "pond.py")) == prog)
    check("said", [q.text for q in a.lines if q.who == "it"] == ["I'll look.", "There's a frog."], a.lines)
    body, auth = asked[-1]
    check("asked as it should be", body["model"] == "home-1" and auth is None and body["stream"] and
          body["tools"][0]["type"] == "function" and "system" not in body, (body["model"], auth))
    m = body["messages"]
    check("the talk", [q["role"] for q in m] == ["system", "user", "assistant", "tool", "tool", "assistant", "tool"], m)
    check("each result has its call", [c["id"] for c in m[2]["tool_calls"]] == [q["tool_call_id"] for q in m[3:5]] and
          m[5]["tool_calls"][0]["id"] == m[6]["tool_call_id"] and m[4]["content"].startswith("Error: "))
    check("the thinking isn't said again", m[2]["content"] == "I'll look.")
    a.key, a.model = "k-2", "home-9"
    answers[:] = [(400, '{"error":"this template has no tools"}'), chunks({"content": "Only words, then."}),
                  chunks({"content": "x"}, why="length")]
    a.ask("more")
    wait(a)
    check("without tools", "tools" not in asked[-1][0] and "only talk" in a.lines[-2].text, a.lines[-3:])
    check("the key, and the model that was typed", asked[-1][1] == "Bearer k-2" and asked[-1][0]["model"] == "home-9")
    a.ask("and more")
    wait(a)
    check("cut off", "too long" in a.lines[-1].text and "tools" not in asked[-1][0], a.lines[-1])
    a.service = "claude"
    check("each has its own key, and its own talk", a.key == "k-1" and not a.lines and not a.messages)
    a.service = "open"
    check("kept", (a.key, a.model, a.address) == ("k-2", "home-9", URL + "/v1"))
    a.address = "http://127.0.0.1:9/v1"
    check("a key goes to its own server only", a.key == "" and a.model == "")
    a.ask("anybody?")
    wait(a)
    check("nobody's there", "Nothing answers" in a.lines[-1].text, a.lines[-1])
    a.address = "http://[nonsense"
    a.ask("anybody?")
    wait(a)
    check("an address that isn't one", a.lines[-1].who == "wrong", a.lines[-1])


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
