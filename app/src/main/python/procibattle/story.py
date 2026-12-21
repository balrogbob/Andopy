"""Quest chains and dialogue trees: generated storylines of linked quests that branch on the player's
choices, the talk of everyone in them, and a small engine to run both in a game.

Dialogue

- A talk is a dict: {"id", "speaker", "start", "nodes": {id: node}}. A node has "text" (a line, a list
  of lines to pick from, or a list of {"if", "text"}: the first whose conditions hold), an optional
  "speaker", "do" (effects when you arrive), "options" and "next" (where a node with no options goes
  on to; None or "END" ends the talk). An option has "text",
  "next", and optionally "if" (conditions), "do" (effects), "once" (offered only until taken) and
  "check" ([stat, difficulty]) with "fail" (the node a failed check goes to).
- Conditions: "flag", "!flag", "gold>=50", "has:key", "has:herb>=3", "quest:id=active" (states
  separated by |), "quest:id!=done", "step:id>=1" (objectives done), "seen:node" (ever; "seen:talk/node"
  for one talk's), "now:node" (earlier in this talk), "rep:guild>=5",
  "stat:charm>=2" and "name>=3" for any number in State.vars.
- Effects: "set:flag", "unset:flag", "gold+50", "gold-20", "xp+30", "give:key", "give:arrow*20",
  "take:key", "start:id", "done:id", "fail:id", "notify:kind:target", "rep:guild+5", "var:name+1",
  "var:name=3", "event:anything" (handed to the game), "shop" (an event too) and "end".
- parse(script) reads talks written by hand (script(talk) writes one back); validate(talk) lists what's
  wrong with one; to_dot(talk) draws it with Graphviz.
- Conversation(talk, state) runs one: .speaker, .text, .options (with skill-check odds in their
  labels), .choose(i), .done.

Quests

- State holds flags, numbers, gold, items, reputation, stats and a Journal. A quest has "objectives"
  ({"type": kill|find|reach|talk|deliver|escort|collect, "target", "count", "place", "label"}),
  done in order, "rewards" ({"gold", "xp", "items"}), and when it opens: "requires" (all of these
  quests done), "requires_any" (one of them), "if" (conditions).
- Journal: quests go locked -> available -> active -> ready (objectives done: go back to the giver)
  -> done, or failed. notify("kill", "wolf") moves objectives on; log() gives lines for a quest panel.

Chains

- chain(seed, level, arc) builds a storyline (ARCS: relic, cult, heir, feud): a cast with roles, the
  places, five to seven quests with a choice in the middle that sends the story one of two (or three)
  ways, every cast member's talk (their quest offers, news and turn-ins, a witness to persuade or
  bribe, the choice itself), and endings that depend on what was chosen.
- walkthrough(chain, prefer) plays one through its talk, as a player would, and returns the log and
  the ending: a test that every branch can be finished.
- chart(chain) draws the chain's quests and branches as an image.
"""

import copy
import json
import random
import re

from . import rpg

END = "END"
STATES = ("locked", "available", "active", "ready", "done", "failed")


def _rng(*key):
    return random.Random("-".join(str(k) for k in key))


# --------------------------------------------------------------------------- conditions and effects

_CMP = re.compile(r"^(.*?)(>=|<=|!=|==|=|>|<)(-?\d+(?:\.\d+)?)$")
_OPS = {">=": lambda a, b: a >= b, "<=": lambda a, b: a <= b, ">": lambda a, b: a > b, "<": lambda a, b: a < b,
        "=": lambda a, b: a == b, "==": lambda a, b: a == b, "!=": lambda a, b: a != b}


def _conds(c):
    if c is None:
        return []
    if isinstance(c, str):
        return [p.strip() for p in c.split(";") if p.strip()]
    return list(c)


def _effects(e):
    return _conds(e)


class State:
    """Everything a story can test or change: flags, vars (numbers), gold, xp, items, rep, stats, seen
    nodes, options already taken, and a Journal. events collects "event:..." effects for the game."""

    def __init__(self, journal=None, gold=0, stats=None, items=None, player="traveller"):
        self.flags, self.vars, self.rep = set(), {}, {}
        self.gold, self.xp = int(gold), 0
        self.items = dict(items or {})
        self.stats = dict(stats or {})
        self.seen, self.used = set(), set()
        self.now = set()  # nodes visited in the talk going on now
        self.events = []
        self.player = player
        self.journal = journal if journal is not None else Journal()
        self.journal.state = self
        self.journal.refresh()

    # ----- conditions

    def test(self, cond):
        """True when every condition holds."""
        return all(self._atom(a) for a in _conds(cond))

    def _atom(self, a):
        if a.startswith("!"):
            return not self._atom(a[1:])
        if a.startswith("quest:"):
            body = a[6:]
            neg = "!=" in body
            qid, states = body.split("!=" if neg else "=", 1)
            hit = self.journal.state_of(qid) in states.split("|")
            return hit != neg
        if a.startswith("seen:"):
            return a[5:] in self.seen
        if a.startswith("now:"):
            return a[4:] in self.now
        m = _CMP.match(a)
        if m:
            name, op, num = m.group(1), m.group(2), float(m.group(3))
            return _OPS[op](self._number(name), num)
        if a.startswith("has:"):
            return self.items.get(a[4:], 0) > 0
        return a in self.flags

    def _number(self, name):
        if name == "gold":
            return self.gold
        if name == "xp":
            return self.xp
        if name.startswith("has:"):
            return self.items.get(name[4:], 0)
        if name.startswith("rep:"):
            return self.rep.get(name[4:], 0)
        if name.startswith("stat:"):
            return self.stats.get(name[5:], 0)
        if name.startswith("step:"):
            return self.journal.step_of(name[5:])
        return self.vars.get(name, 0)

    # ----- effects

    def apply(self, effects):
        """Applies effects; returns the events among them (and "end" if the talk should end)."""
        out = []
        for e in _effects(effects):
            got = self._effect(e)
            if got:
                out.append(got)
        self.journal.refresh()
        return out

    def _effect(self, e):
        if e in ("end", "shop"):
            if e == "shop":
                self.events.append("shop")
            return e
        kind, _, arg = e.partition(":")
        if kind == "set":
            self.flags.add(arg)
        elif kind == "unset":
            self.flags.discard(arg)
        elif kind in ("give", "take"):
            name, _, n = arg.partition("*")
            n = int(n or 1) * (1 if kind == "give" else -1)
            self.items[name] = max(0, self.items.get(name, 0) + n)
            if not self.items[name]:
                del self.items[name]
        elif kind == "start":
            self.journal.start(arg)
        elif kind == "done":
            self.reward(self.journal.complete(arg))
        elif kind == "fail":
            self.journal.fail(arg)
        elif kind == "notify":
            what, _, target = arg.partition(":")
            self.journal.notify(what, target)
        elif kind == "rep":
            m = re.match(r"^(.*?)([+-]\d+)$", arg)
            self.rep[m.group(1)] = self.rep.get(m.group(1), 0) + int(m.group(2))
        elif kind == "var":
            m = re.match(r"^(.*?)([+-]|=)(-?\d+(?:\.\d+)?)$", arg)
            name, op, num = m.group(1), m.group(2), float(m.group(3))
            num = int(num) if num == int(num) else num
            self.vars[name] = num if op == "=" else self.vars.get(name, 0) + (num if op == "+" else -num)
        elif kind == "event":
            self.events.append(arg)
            return e
        else:
            m = re.match(r"^(gold|xp)([+-])(\d+)$", e)
            if not m:
                raise ValueError(f"unknown effect {e!r}")
            n = int(m.group(3)) * (1 if m.group(2) == "+" else -1)
            if m.group(1) == "gold":
                self.gold = max(0, self.gold + n)
            else:
                self.xp += n
        return None

    def reward(self, rewards):
        if not rewards:
            return
        self.gold += int(rewards.get("gold", 0))
        self.xp += int(rewards.get("xp", 0))
        for it in rewards.get("items", []):
            name = it if isinstance(it, str) else it.get("variant", it.get("name", "item"))
            self.items[name] = self.items.get(name, 0) + 1

    def to_dict(self):
        return {"flags": sorted(self.flags), "vars": self.vars, "rep": self.rep, "gold": self.gold, "xp": self.xp,
                "items": self.items, "stats": self.stats, "seen": sorted(self.seen), "used": sorted(self.used),
                "player": self.player, "journal": self.journal.to_dict()}

    @classmethod
    def from_dict(cls, d):
        s = cls(Journal.from_dict(d.get("journal", {})), d.get("gold", 0), d.get("stats"), d.get("items"),
                d.get("player", "traveller"))
        s.flags, s.vars, s.rep, s.xp = set(d.get("flags", [])), dict(d.get("vars", {})), dict(d.get("rep", {})), \
            d.get("xp", 0)
        s.seen, s.used = set(d.get("seen", [])), set(d.get("used", []))
        s.journal.refresh()
        return s


# --------------------------------------------------------------------------- the journal

class Journal:
    """Quests and how far along each one is. state (a State, set by State itself) is what "if"
    conditions are tested against."""

    def __init__(self, quests=()):
        self.quests = {}
        self.order = []
        self.state = None
        self.news = []  # (kind, quest id, detail): unlocked, started, progress, objective, ready, done, failed
        for q in quests:
            self.add(q)

    def add(self, q):
        q = copy.deepcopy(q)
        q.setdefault("state", "locked")
        q.setdefault("objectives", [])
        q.setdefault("progress", [0] * len(q["objectives"]))
        q.setdefault("rewards", {})
        self.quests[q["id"]] = q
        self.order.append(q["id"])
        self.refresh()
        return q

    def state_of(self, qid):
        q = self.quests.get(qid)
        return q["state"] if q else "locked"

    def step_of(self, qid):
        q = self.quests.get(qid)
        if not q:
            return 0
        return sum(1 for o, p in zip(q["objectives"], q["progress"]) if p >= o.get("count", 1))

    def refresh(self):
        """Opens quests whose requirements are met; returns their ids."""
        opened = []
        for qid in self.order:
            q = self.quests[qid]
            if q["state"] != "locked":
                continue
            if any(self.state_of(r) != "done" for r in q.get("requires", [])):
                continue
            anyof = q.get("requires_any")
            if anyof and not any(self.state_of(r) == "done" for r in anyof):
                continue
            if q.get("if") and (self.state is None or not self.state.test(q["if"])):
                continue
            q["state"] = "available"
            opened.append(qid)
            self.news.append(("unlocked", qid, q.get("title", qid)))
        return opened

    def start(self, qid):
        q = self.quests[qid]
        if q["state"] in ("locked", "available"):
            q["state"] = "active"
            self.news.append(("started", qid, q.get("title", qid)))
            self._check(q)
        return q

    def notify(self, kind, target, count=1):
        """Something happened (kind: kill, find, reach, talk, deliver, escort, collect; target: what or
        who). Moves on the first unfinished objective of each active quest it matches. Returns the ids
        of the quests it moved."""
        moved = []
        for qid in self.order:
            q = self.quests[qid]
            if q["state"] != "active":
                continue
            for k, o in enumerate(q["objectives"]):
                need = o.get("count", 1)
                if q["progress"][k] >= need:
                    continue
                if o["type"] == kind and target in (o.get("target"), o.get("elite"), o.get("place")):
                    q["progress"][k] = min(need, q["progress"][k] + count)
                    self.news.append(("progress", qid, f"{o.get('label', kind)} {q['progress'][k]}/{need}"))
                    if q["progress"][k] >= need:
                        self.news.append(("objective", qid, o.get("label", kind)))
                    moved.append(qid)
                    self._check(q)
                break  # objectives go in order
        return moved

    def _check(self, q):
        if q["state"] == "active" and all(p >= o.get("count", 1) for o, p in zip(q["objectives"], q["progress"])):
            q["state"] = "ready"
            self.news.append(("ready", q["id"], q.get("title", q["id"])))
            if q.get("auto_complete"):
                self.complete(q["id"])

    def complete(self, qid):
        """Finishes a quest (ready, or active with force); returns its rewards for State.reward."""
        q = self.quests[qid]
        if q["state"] not in ("ready", "active"):
            return {}
        q["state"] = "done"
        q["progress"] = [o.get("count", 1) for o in q["objectives"]]
        self.news.append(("done", qid, q.get("title", qid)))
        if self.state is not None and q.get("on_done"):
            self.state.apply(q["on_done"])
        self.refresh()
        return q.get("rewards", {})

    def fail(self, qid):
        q = self.quests[qid]
        if q["state"] not in ("done", "failed"):
            q["state"] = "failed"
            self.news.append(("failed", qid, q.get("title", qid)))

    def ids(self, *states):
        return [qid for qid in self.order if self.quests[qid]["state"] in states]

    def available(self):
        return [self.quests[i] for i in self.ids("available")]

    def active(self):
        return [self.quests[i] for i in self.ids("active", "ready")]

    def log(self, states=("active", "ready")):
        """[(title, summary, [(label, have, need, done)], state)] for a quest panel: done objectives
        and the current one (later ones stay hidden)."""
        out = []
        for qid in self.ids(*states):
            q = self.quests[qid]
            lines = []
            for o, p in zip(q["objectives"], q["progress"]):
                need = o.get("count", 1)
                lines.append((o.get("label", o["type"]), p, need, p >= need))
                if p < need:
                    break
            if q["state"] == "ready" and q.get("giver"):
                lines.append((f"Return to {q['giver']}", 0, 1, False))
            out.append((q.get("title", qid), q.get("summary", ""), lines, q["state"]))
        return out

    def take_news(self):
        news, self.news = self.news, []
        return news

    def to_dict(self):
        return {"quests": [self.quests[i] for i in self.order]}

    @classmethod
    def from_dict(cls, d):
        j = cls()
        for q in d.get("quests", []):
            j.quests[q["id"]] = copy.deepcopy(q)
            j.order.append(q["id"])
        return j


# --------------------------------------------------------------------------- conversations

def odds(state, check):
    """The chance a skill check ([stat, difficulty]) succeeds: 50% at par, 15% a point either way."""
    stat, dc = check
    return max(0.05, min(0.95, 0.5 + 0.15 * (state.stats.get(stat, 0) - dc)))


class Conversation:
    """One talk being had. text and speaker are the current line; options the choices on offer, each
    {"text", "index", "odds"}; choose(i) takes one. A node with no options offers "Continue" (if it
    goes on) or "Goodbye". done once it ends; events holds what it handed the game."""

    def __init__(self, talk, state, seed=0):
        self.talk, self.state = talk, state
        self.rng = _rng("talk", talk.get("id", ""), seed)
        self.events = []
        self.node_id = None
        self.done = False
        self.history = []
        state.now = set()
        self._go(talk.get("start", "start"))

    def _go(self, nid):
        if nid in (None, END) or nid not in self.talk["nodes"]:
            self.node_id, self.done = None, True
            return
        self.node_id = nid
        node = self.talk["nodes"][nid]
        self.line = self._fill(self._pick(node.get("text", "")))
        self.state.seen.add(f"{self.talk.get('id', '')}/{nid}")
        self.state.seen.add(nid)
        self.state.now.add(nid)
        self.history.append((self.speaker, self.line))
        got = self.state.apply(node.get("do"))
        self.events += got
        if "end" in got:
            self.done = True

    def _pick(self, text):
        """A node's line: a string, a list to pick from, or a list of {"if", "text"} (the first whose
        conditions hold; its text may be a list too)."""
        if isinstance(text, list) and text and isinstance(text[0], dict):
            text = next((t["text"] for t in text if self.state.test(t.get("if"))), "")
        if isinstance(text, list):
            text = self.rng.choice(text) if text else ""
        return text

    def _fill(self, text):
        words = {"player": self.state.player, "gold": self.state.gold, **self.state.vars}
        return re.sub(r"\{(\w+)\}", lambda m: str(words.get(m.group(1), m.group(0))), text)

    @property
    def node(self):
        return self.talk["nodes"].get(self.node_id, {})

    @property
    def speaker(self):
        return self.node.get("speaker", self.talk.get("speaker", ""))

    @property
    def mood(self):
        """The current line's mood (portraits.MOODS): the node's, else the talk's, else "neutral"."""
        return self.node.get("mood", self.talk.get("mood", "neutral"))

    @property
    def text(self):
        return "" if self.done else self.line

    def _visible(self):
        out = []
        for k, o in enumerate(self.node.get("options", [])):
            if o.get("once") and self._key(k) in self.state.used:
                continue
            if self.state.test(o.get("if")):
                out.append((k, o))
        return out

    def _key(self, k):
        return f"{self.talk.get('id', '')}/{self.node_id}/{k}"

    @property
    def options(self):
        if self.done:
            return []
        vis = self._visible()
        if not vis:
            return [{"text": "Continue" if self.node.get("next") not in (None, END) else "Goodbye", "index": -1,
                     "odds": None}]
        out = []
        for k, o in vis:
            text = self._fill(o["text"])
            chance = odds(self.state, o["check"]) if o.get("check") else None
            if chance is not None:
                text = f"[{o['check'][0].title()} {round(chance * 100)}%] {text}"
            out.append({"text": text, "index": k, "odds": chance})
        return out

    def choose(self, i):
        """Takes the i-th of options. Returns True if a skill check passed (or there was none)."""
        opts = self.options
        if not opts:
            return False
        pick = opts[i]
        if pick["index"] < 0:
            self.history.append((self.state.player, pick["text"]))
            self._go(self.node.get("next"))
            return True
        o = self.node["options"][pick["index"]]
        self.history.append((self.state.player, self._fill(o["text"])))
        if o.get("once"):
            self.state.used.add(self._key(pick["index"]))
        if o.get("check") and self.rng.random() >= pick["odds"]:
            self._go(o.get("fail", self.node_id))
            return False
        got = self.state.apply(o.get("do"))
        self.events += got
        if "end" in got:
            self.done = True
            return True
        self._go(o.get("next", self.node.get("next")))
        return True


# --------------------------------------------------------------------------- talk scripts

def parse(script, talk_id="talk", speaker=""):
    """Reads a talk written by hand:

        @start                         a node (the first is where the talk starts)
        Mira: Well met, {player}. | Ah, a traveller.     a line (| between alternatives)
        Mira (angry): Get out.         a line with the speaker's mood (for portraits.MOODS)
        ~ worried                      the node's mood, without naming the speaker
        [if seen:start] Back again?    a line only when the conditions hold (the first that does)
        ! set:met; gold+5              effects on arriving
        > What do you sell? -> wares   an option
        > [if gold>=50] [do gold-50; give:map] Buy the map -> map
        > [once] [check charm 3 fail=cold] Ask about the mill -> mill
        -> start                       go on to another node (END ends the talk)
        # a comment
    """
    nodes, order, cur = {}, [], None
    for raw in script.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("@"):
            cur = {"text": [], "lines": [], "options": []}
            nid = line[1:].strip()
            nodes[nid] = cur
            order.append(nid)
            continue
        if cur is None:
            raise ValueError(f"line outside a node: {raw!r}")
        if line.startswith("->"):
            cur["next"] = line[2:].strip()
        elif line.startswith("!"):
            cur.setdefault("do", []).extend(_effects(line[1:]))
        elif line.startswith("~"):
            cur["mood"] = line[1:].strip()
        elif line.startswith(">"):
            cur["options"].append(_parse_option(line[1:].strip()))
        else:
            cond = None
            if line.startswith("[if "):
                tag, line = line[4:].split("]", 1)
                cond, line = _conds(tag), line.strip()
            m = re.match(r"^([A-Za-z][\w' .-]{0,40}?)(?:\s*\((\w+)\))?:\s+(.*)$", line)
            if m:
                cur["speaker"] = m.group(1).strip()
                if m.group(2):
                    cur["mood"] = m.group(2)
                line = m.group(3)
            alts = [t.strip() for t in line.split("|")]
            if cond is None:
                cur["text"] += alts
            else:
                cur["lines"].append({"if": cond, "text": alts[0] if len(alts) == 1 else alts})
    for node in nodes.values():
        plain = node["text"][0] if len(node["text"]) == 1 else node["text"]
        lines = node.pop("lines")
        node["text"] = lines + ([{"text": plain}] if plain else []) if lines else plain
        if not node["options"]:
            del node["options"]
    return {"id": talk_id, "speaker": speaker, "start": order[0] if order else "start", "nodes": nodes}


def _parse_option(s):
    opt = {}
    while s.startswith("["):
        tag, s = s[1:].split("]", 1)
        s = s.strip()
        word, _, rest = tag.strip().partition(" ")
        if word == "if":
            opt["if"] = _conds(rest)
        elif word == "do":
            opt["do"] = _effects(rest)
        elif word == "once":
            opt["once"] = True
        elif word == "check":
            bits = rest.split()
            opt["check"] = [bits[0], int(bits[1])]
            for b in bits[2:]:
                if b.startswith("fail="):
                    opt["fail"] = b[5:]
        else:
            raise ValueError(f"unknown option tag [{tag}]")
    text, arrow, target = s.rpartition("->")
    if not arrow:
        text, target = s, None
    opt["text"] = text.strip()
    if target is not None:
        opt["next"] = target.strip()
    return opt


def script(talk):
    """A talk as a script parse() reads back."""
    out = []
    nodes = talk["nodes"]
    first = talk.get("start", "start")
    for nid in [first] + [n for n in nodes if n != first]:
        node = nodes[nid]
        out.append(f"@{nid}")
        text = node.get("text", "")
        entries = text if isinstance(text, list) and text and isinstance(text[0], dict) else [{"text": text}]
        for k, e in enumerate(entries):
            t = " | ".join(e["text"]) if isinstance(e["text"], list) else e["text"]
            if node.get("speaker") and k == 0:
                t = f"{node['speaker']}" + (f" ({node['mood']})" if node.get("mood") else "") + f": {t}"
            out.append((f"[if {'; '.join(_conds(e['if']))}] " if e.get("if") else "") + t)
        if node.get("mood") and not node.get("speaker"):
            out.append(f"~ {node['mood']}")
        if node.get("do"):
            out.append("! " + "; ".join(node["do"]))
        for o in node.get("options", []):
            tags = ""
            if o.get("if"):
                tags += f"[if {'; '.join(_conds(o['if']))}] "
            if o.get("do"):
                tags += f"[do {'; '.join(o['do'])}] "
            if o.get("once"):
                tags += "[once] "
            if o.get("check"):
                tags += f"[check {o['check'][0]} {o['check'][1]}" + (f" fail={o['fail']}" if o.get("fail") else "") \
                    + "] "
            out.append(f"> {tags}{o['text']}" + (f" -> {o['next']}" if o.get("next") else ""))
        if node.get("next"):
            out.append(f"-> {node['next']}")
        out.append("")
    return "\n".join(out)


def validate(talk, quests=()):
    """Problems with a talk: options or nodes going nowhere, nodes nothing reaches, unknown quests in
    conditions or effects (when quests, their ids, are given), bad effects. [] when it's sound."""
    nodes = talk["nodes"]
    problems = []
    known = set(quests)
    start = talk.get("start", "start")
    if start not in nodes:
        problems.append(f"start node {start!r} is missing")
    reach, todo = set(), [start]
    while todo:
        nid = todo.pop()
        if nid in reach or nid not in nodes:
            continue
        reach.add(nid)
        node = nodes[nid]
        targets = [node.get("next")] + [o.get("next") for o in node.get("options", [])] + \
                  [o.get("fail") for o in node.get("options", [])]
        todo += [t for t in targets if t and t != END]
    for nid, node in nodes.items():
        if nid not in reach:
            problems.append(f"node {nid!r} can't be reached")
        for t in [node.get("next")] + [o.get("next") for o in node.get("options", [])] + \
                [o.get("fail") for o in node.get("options", [])]:
            if t and t != END and t not in nodes:
                problems.append(f"node {nid!r} goes to missing node {t!r}")
        bits = list(_effects(node.get("do")))
        for o in node.get("options", []):
            bits += _effects(o.get("do")) + _conds(o.get("if"))
            if o.get("check") and (len(o["check"]) != 2 or not isinstance(o["check"][1], (int, float))):
                problems.append(f"node {nid!r}: bad check {o['check']!r}")
        for b in bits:
            m = re.match(r"^!?(start|done|fail|quest|step):([^=!<>]+)", b)
            if known and m and m.group(2) not in known:
                problems.append(f"node {nid!r}: unknown quest {m.group(2)!r} in {b!r}")
        try:
            State(Journal()).apply([e for e in _effects(node.get("do"))
                                    if not e.startswith(("start:", "done:", "fail:", "notify:"))])
        except Exception as exc:  # noqa: BLE001
            problems.append(f"node {nid!r}: {exc}")
    return problems


def to_dot(talk):
    """A talk as a Graphviz graph."""
    def q(s):
        return '"' + str(s).replace('"', "'")[:60] + '"'
    out = [f"digraph {q(talk.get('id', 'talk'))} {{", "  node [shape=box, style=rounded, fontname=sans];"]
    for nid, node in talk["nodes"].items():
        text = node.get("text", "")
        while isinstance(text, (list, dict)) and text:
            text = text[0] if isinstance(text, list) else text.get("text", "")
        out.append(f"  {q(nid)} [label={q(nid + ': ' + str(text))}];")
        for o in node.get("options", []):
            if o.get("next"):
                out.append(f"  {q(nid)} -> {q(o['next'])} [label={q(o['text'])}];")
            if o.get("fail"):
                out.append(f"  {q(nid)} -> {q(o['fail'])} [label={q('fail: ' + o['text'])}, style=dashed];")
        if node.get("next"):
            out.append(f"  {q(nid)} -> {q(node['next'])};")
    out.append("}")
    return "\n".join(out)


# --------------------------------------------------------------------------- chains: the arcs
#  Each arc is a list of stages. A stage: key, title, giver (a cast key), objectives
#  [(type, target, count, place, label)], lines (offer, accept, progress, complete), and how it opens:
#  requires / requires_any (stage keys) and if (conditions on flags). "choice" puts the branch in the
#  turn-in: [(flag, the player's words, the giver's answer)]. "meet" gives a cast member a scene of
#  their own while the stage is under way (a witness to win over, a captive, a lieutenant).
#  Words in braces come from the cast and places: {patron}, {witness}, {villain}, {lieutenant},
#  {captive}, {town}, {lair}, {hideout}, {wilds}, {relic}, {minions}, {count}, {houseA}, {houseB}.

ARCS = {
    "relic": dict(
        title="The {relic_t}", roles=dict(patron="priest", witness="farmer", lieutenant=None),
        hook="{Relic} was stolen from the chapel of {town}, and {villain} means to use it.",
        stages=[
            dict(key="word", title="Word of a Theft", giver="patron",
                 objectives=[("talk", "witness", 1, "town", "Ask {witness} what they saw")],
                 offer="Someone broke into the chapel and took {relic}. {witness} was out late that night and "
                       "saw something, but won't say what. Will you ask?",
                 accept="Gently, mind. {witness} frightens easily.", progress="Has {witness} told you anything?",
                 complete="{hideout}? Then it's worse than I feared."),
            dict(key="road", title="Clear the Road", giver="patron", requires=["word"],
                 objectives=[("kill", "minion", "count", "wilds", "Drive off the {minions} in {wilds}")],
                 offer="The road to {hideout} runs through {wilds}, and {minions} are thick on it. Clear the way.",
                 accept="Go with the light.", progress="Is the road clear yet?",
                 complete="Well done. Now, to {hideout}."),
            dict(key="hideout", title="The Hideout", giver="patron", requires=["road"],
                 objectives=[("reach", "hideout", 1, "hideout", "Find the thieves' hideout, {hideout}"),
                             ("talk", "lieutenant", 1, "hideout", "Confront {lieutenant}")],
                 offer="The thieves keep a hideout in {hideout}. {lieutenant} leads them while {villain} is away. "
                       "Find out where {relic} went.",
                 accept="Be careful. They're desperate men.", progress="What happened at {hideout}?",
                 complete="So {villain} has it in {lair}. Then that's where this ends.",
                 meet=dict(who="lieutenant", when=1,
                           text="{lieutenant} backs against the wall, blade shaking. \"Wait! I only took the coin. "
                                "{villain} has {relic}, down in {lair}. I know the hidden way in.\"",
                           choices=[("spared", "Then show me the way, and live.",
                                     "\"You won't regret it. Meet me at the old stones outside {lair}.\""),
                                    ("slain", "You chose your side. Draw.",
                                     "{lieutenant} lunges, and falls. You'll have to find your own way in.")])),
            dict(key="ally", title="An Unlikely Ally", giver="patron", requires=["hideout"], **{"if": "spared"},
                 objectives=[("reach", "lair", 1, "lair", "Meet {lieutenant} at the old stones by {lair}"),
                             ("kill", "villain", 1, "lair", "Defeat {villain}")],
                 offer="You spared {lieutenant}? Then let them earn it. Take the hidden way into {lair}.",
                 accept="I'll pray you trusted the right person.", progress="Is {villain} still breathing?",
                 complete="{villain} is gone, and the hidden way kept you alive. Mercy has its uses."),
            dict(key="storm", title="Storm the Lair", giver="patron", requires=["hideout"], **{"if": "slain"},
                 objectives=[("kill", "minion", "count", "lair", "Cut through {villain}'s guard"),
                             ("kill", "villain", 1, "lair", "Defeat {villain}")],
                 offer="No hidden way, then. You'll have to go through the front of {lair}, and every guard there.",
                 accept="May your arm be strong.", progress="Is {villain} still breathing?",
                 complete="Through the front door! They'll sing about this one."),
            dict(key="home", title="Homecoming", giver="patron", requires_any=["ally", "storm"],
                 objectives=[("find", "relic", 1, "lair", "Recover {relic}")],
                 offer="{Relic} must still be in {lair}. Bring it home.",
                 accept="Bring it back to the chapel.", progress="Have you found {relic}?",
                 complete="{Relic}, home at last. {town} owes you more than gold.", final=True),
        ],
        endings=[("spared", "The Hidden Way",
                  "{lieutenant} stays in {town} and keeps the chapel's door. {Relic} is safe, and a thief "
                  "became a guard."),
                 ("slain", "Through the Front Door",
                  "{Relic} is home. They still tell of the night you broke {lair} open on your own.")]),
    "cult": dict(
        title="The {villain_kind} of {lair_t}", roles=dict(patron="guard", witness="beggar", captive="farmer"),
        hook="People are vanishing from {town}, and {villain}'s cult is behind it.",
        stages=[
            dict(key="vanish", title="The Vanishings", giver="patron",
                 objectives=[("talk", "witness", 1, "town", "Ask {witness} about the vanishings")],
                 offer="Three people gone this month, {captive} the latest. {witness} sleeps by the gate and sees "
                       "who comes and goes. Find out what they know.",
                 accept="Good. I'm short of men I can trust.", progress="Anything from {witness}?",
                 complete="Robed figures, heading for {hideout}. A cult, in my town."),
            dict(key="shrine", title="The Shrine", giver="patron", requires=["vanish"],
                 objectives=[("kill", "minion", "count", "hideout", "Scatter the {minions} at {hideout}"),
                             ("find", "idol", 1, "hideout", "Take the cult's idol")],
                 offer="Break up their shrine in {hideout}, and bring me whatever they worship.",
                 accept="Watch for their knives.", progress="Is the shrine broken?",
                 complete="So this is their idol. It's warm. Why is it warm?",
                 choice=[("destroyed", "Smash it. Now.", "You bring the hammer down and the idol cracks, "
                                                         "and something far away screams."),
                         ("kept", "Keep it. It may be useful.", "I don't like it, but it's your call. Keep it "
                                                                "close, and keep it covered.")]),
            dict(key="rescue", title="Bring {captive} Home", giver="patron", requires=["shrine"],
                 objectives=[("find", "captive", 1, "lair", "Find {captive} in {lair}"),
                             ("escort", "captive", 1, "town", "Bring {captive} back to {town}")],
                 offer="The cultists talked. {captive} is alive, in {lair}. Get them out.",
                 accept="Bring them home.", progress="Is {captive} safe?",
                 complete="{captive}, alive! Their family will want to thank you."),
            dict(key="rite", title="The Last Rite", giver="patron", requires=["rescue"], **{"if": "destroyed"},
                 objectives=[("kill", "villain", 1, "lair", "Stop {villain} before the last rite")],
                 offer="With the idol broken, {villain} is weak. Finish this.",
                 accept="End it.", progress="Does {villain} still preach?",
                 complete="It's over. The cult is broken.", final=True),
            dict(key="whisper", title="The Whispering Idol", giver="patron", requires=["rescue"], **{"if": "kept"},
                 objectives=[("reach", "wilds", 1, "wilds", "Follow the idol's whispers to {wilds}"),
                             ("kill", "villain", 1, "wilds", "Face {villain}, who comes for the idol")],
                 offer="That idol of yours whispers at night. {villain} will come for it. Choose where you fight.",
                 accept="Don't let it talk you into anything.", progress="Has {villain} come?",
                 complete="{villain} came for the idol, and found you instead.", final=True),
        ],
        endings=[("destroyed", "The Broken Idol", "The cult scatters without its god. {town} sleeps again."),
                 ("kept", "The Keeper", "{villain} is dead, but the idol still whispers in your pack. "
                                        "Some nights, you listen.")]),
    "heir": dict(
        title="The Missing Heir", roles=dict(patron="noble", witness="innkeeper", captive=None),
        hook="The heir of {town}, {captive}, has vanished, and {villain}'s band has a ransom note out.",
        stages=[
            dict(key="note", title="A Ransom Note", giver="patron",
                 objectives=[("talk", "witness", 1, "town", "Ask {witness} who was in the inn that night")],
                 offer="{captive} is gone, and this note asks a king's ransom. {witness} keeps the inn; ask who "
                       "was drinking there that night.",
                 accept="Quickly. Please.", progress="Well? Who took my child?",
                 complete="{villain}'s band. And they're camped in {wilds}."),
            dict(key="trail", title="The Trail", giver="patron", requires=["note"],
                 objectives=[("reach", "wilds", 1, "wilds", "Search {wilds}"),
                             ("kill", "minion", "count", "wilds", "Deal with {villain}'s scouts")],
                 offer="Search {wilds}. If you meet any of {villain}'s scouts, they won't be missed.",
                 accept="Find their camp.", progress="Any sign of the camp?",
                 complete="{hideout}. They're holding {captive} in {hideout}."),
            dict(key="camp", title="The Camp", giver="patron", requires=["trail"],
                 objectives=[("kill", "villain", 1, "hideout", "Defeat {villain}"),
                             ("talk", "captive", 1, "hideout", "Free {captive}")],
                 offer="End {villain} and free my child.",
                 accept="Bring {captive} home to me.", progress="Is my child safe?",
                 complete="Well?",
                 meet=dict(who="captive", when=1,
                           text="{captive} rubs their wrists. \"Thank you. But I wasn't taken, not really. I ran. "
                                "{villain} found me after. I can't go back to that house.\"",
                           choices=[("returned", "Your family is waiting. Come home.",
                                     "\"...If I must. Walk with me, then.\""),
                                    ("freed", "Then go. I'll tell them what I must.",
                                     "\"I won't forget this.\" They're gone into the trees.")])),
            dict(key="return", title="The Heir Returns", giver="patron", requires=["camp"], **{"if": "returned"},
                 objectives=[("escort", "captive", 1, "town", "Bring {captive} home to {town}")],
                 offer="You found them! Bring {captive} home.", accept="Hurry.", progress="Where are they?",
                 complete="My child, home! Name your reward.", final=True),
            dict(key="truth", title="A Hard Truth", giver="patron", requires=["camp"], **{"if": "freed"},
                 objectives=[("reach", "town", 1, "town", "Go back to {town} and tell {patron}")],
                 offer="Where is my child?", accept="Tell me.", progress="Tell me the truth.",
                 complete="Ran? From me? ...Then I've been a fool. Thank you for telling me.", final=True),
        ],
        endings=[("returned", "Home Again", "{captive} comes home. The house is quiet, and watchful."),
                 ("freed", "The Open Road", "{captive} is gone their own way. One day a letter comes, with no "
                                            "address, that just says thank you.")]),
    "feud": dict(
        title="Blood Between {houseA} and {houseB}", roles=dict(patron="noble", witness="merchant",
                                                               rival="guard"),
        hook="Two houses of {town}, {houseA} and {houseB}, are a breath away from open war.",
        stages=[
            dict(key="sides", title="Bad Blood", giver="patron",
                 objectives=[("talk", "witness", 1, "town", "Hear {witness} of {houseA}"),
                             ("talk", "rival", 1, "town", "Hear {rival} of {houseB}")],
                 offer="{houseA} and {houseB} will have blood in the streets by the month's end. Hear both "
                       "sides, {witness} and {rival}, before I lose my town.",
                 accept="Listen more than you speak.", progress="Have you heard them both?",
                 complete="Each says the other burned their barn. One of them is lying."),
            dict(key="ash", title="The Burned Barn", giver="patron", requires=["sides"],
                 objectives=[("reach", "wilds", 1, "wilds", "Look over the burned barns in {wilds}"),
                             ("kill", "minion", "count", "wilds", "Deal with the {minions} you find there")],
                 offer="Look at what's left of the barns in {wilds}. Ash remembers.",
                 accept="Go.", progress="What did you find?",
                 complete="{minions}, paid in coin from... I see.",
                 choice=[("sideA", "The coin came from {houseB}. Stand with {houseA}.",
                          "Then {houseA} it is. Heaven help us."),
                         ("sideB", "The coin came from {houseA}. Stand with {houseB}.",
                          "Then {houseB} it is. Heaven help us."),
                         ("peace", "The coin came from {villain}, not either house. Call them both here.",
                          "A third hand, stirring the pot? Then let's show them.")]),
            dict(key="forA", title="For {houseA}", giver="patron", requires=["ash"], **{"if": "sideA"},
                 objectives=[("kill", "villain", 1, "hideout", "Defeat {houseB}'s hired blade, {villain}")],
                 offer="{houseB} has hired {villain}. Strike first, at {hideout}.", accept="Go.",
                 progress="Is it done?", complete="{houseB} bends the knee. It's peace, of a kind.", final=True),
            dict(key="forB", title="For {houseB}", giver="patron", requires=["ash"], **{"if": "sideB"},
                 objectives=[("kill", "villain", 1, "hideout", "Defeat {houseA}'s hired blade, {villain}")],
                 offer="{houseA} has hired {villain}. Strike first, at {hideout}.", accept="Go.",
                 progress="Is it done?", complete="{houseA} bends the knee. It's peace, of a kind.", final=True),
            dict(key="truce", title="The Third Hand", giver="patron", requires=["ash"], **{"if": "peace"},
                 objectives=[("kill", "villain", 1, "lair", "Unmask and defeat {villain} in {lair}")],
                 offer="Bring me {villain}, and both houses will see who set them at each other.", accept="Go.",
                 progress="Is {villain} found?", complete="Both houses, at one table. I never thought I'd see it.",
                 final=True),
        ],
        endings=[("sideA", "The Rise of {houseA}", "{houseA} rules {town} now. {houseB} remembers."),
                 ("sideB", "The Rise of {houseB}", "{houseB} rules {town} now. {houseA} remembers."),
                 ("peace", "One Table", "{houseA} and {houseB} share a table, and an enemy: "
                                        "whoever paid {villain}.")]),
}

AGAIN = {"cheerful": ["Back again! Good to see you.", "There you are!"], "gruff": ["You again.", "What now?"],
         "nervous": ["Oh, it's you. Good.", "Back already?"], "pompous": ["Ah. You've returned.", "Yes, yes, what?"],
         "weary": ["Back, are you?", "Mm. You again."],
         "mysterious": ["As I foresaw, you return.", "The road brings you back."]}

MORE = {"cheerful": ["Anything else, friend?", "What else?"], "gruff": ["Anything else?", "Well? More?"],
        "nervous": ["Was there... something else?"], "pompous": ["Is there more?"], "weary": ["Anything else?"],
        "mysterious": ["There is more you would ask."]}

_TALK_KEYS = {"feud": dict(
    ask="Tell me your side of it.",
    reluctant="Why should {house} open its books to a stranger?",
    persuade="Because the other side is talking, and you're not.",
    bribe="For the trouble of telling it. ({cost} gold)",
    cold="Get out of my house.",
    reveal=""), "witness": dict(
    ask="About what you saw...",
    reluctant="I didn't see anything. I don't want trouble.",
    persuade="Nobody will know it came from you. Please.",
    bribe="Maybe this helps you remember? ({cost} gold)",
    cold="I said I don't know anything! Leave me be.",
    reveal="...All right. I saw them, heading for {where}. Now go, before someone sees us talking.")}


def _sub(text, words):
    out = re.sub(r"\{(\w+)\}", lambda m: str(words.get(m.group(1), m.group(0))), text)
    return out[:1].upper() + out[1:] if text.startswith("{") else out


def chain(seed=0, level=1, arc=None, town_name=None):
    """A storyline: {"title", "arc", "hook", "level", "cast": {key: {"name", "role", ...}}, "places",
    "quests" (for Journal), "talks" ({name: talk}), "endings" ([{"if", "title", "text"}]), "relic",
    "villain" (an rpg.enemy elite), "minion" (a foe variant)}. Quest ids are "<arc>_<seed>_<key>"."""
    r = _rng("chain", seed, level, arc)
    arc = arc or r.choice(sorted(ARCS))
    spec = ARCS[arc]
    here = town_name or rpg.town(r.randrange(10 ** 6))
    lair, hideout = rpg.dungeon(r.randrange(10 ** 6)), rpg.dungeon(r.randrange(10 ** 6))
    while hideout == lair:
        hideout = rpg.dungeon(r.randrange(10 ** 6))
    wilds = rpg.region(r.randrange(10 ** 6))
    foes = [v for v in rpg.foe_variants("fantasy") if v != "dark_knight"]
    if arc == "cult":
        minion, boss_kind = "cultist", "cultist"
    else:
        minion = r.choice(foes)
        boss_kind = r.choice(["dark_knight", "brigand", minion])
    villain = rpg.enemy(boss_kind, level + 2, elite=True, seed=r.randrange(10 ** 6))
    count = r.randint(3, 6)
    relic_kind = r.choice(["idol", "goblet", "crown", "ring", "tome"])
    relic = rpg.item(relic_kind, level, "rare", r.randrange(10 ** 6))
    cast = {}
    used = set()
    for key in ["patron"] + [k for k in spec["roles"] if k != "patron"]:
        role = spec["roles"][key]
        name = rpg.person(r.randrange(10 ** 6))
        while name in used or name.split()[0] in {u.split()[0] for u in used}:
            name = rpg.person(r.randrange(10 ** 6))
        used.add(name)
        cast[key] = {"key": key, "name": name, "role": role,
                     "personality": r.choice(rpg.PERSONALITIES), "variant": rpg.ROLES[role][0] if role else "rogue"}
    houses = [rpg.person(r.randrange(10 ** 6)).split()[-1] for _ in range(2)]
    while houses[1] == houses[0]:
        houses[1] = rpg.person(r.randrange(10 ** 6)).split()[-1]
    if arc == "feud":
        for key, h in (("witness", houses[0]), ("rival", houses[1])):
            first = cast[key]["name"].split()[0]
            cast[key]["name"] = f"{first} {h}"
    words = dict(town=here, lair=lair, lair_t=lair.replace("the ", "").title(), hideout=hideout, wilds=wilds,
                 villain=villain["name"], villain_kind=villain["kind"].title() if arc != "cult" else "Cult",
                 relic_t=relic["name"], minions=rpg._plural(rpg.DISPLAY.get(minion, rpg._title(minion))).lower(),
                 count=count, houseA=f"House {houses[0]}", houseB=f"House {houses[1]}")
    words["relic"], words["Relic"] = "the " + relic["name"], "The " + relic["name"]
    for key, c in cast.items():
        words[key] = c["name"]
    places = {"town": here, "lair": lair, "hideout": hideout, "wilds": wilds}
    targets = {"minion": minion, "villain": villain["variant"], "relic": relic_kind, "idol": "idol"}
    for key, c in cast.items():
        targets[key] = c["name"]
    places.update({k: v for k, v in places.items()})

    def qid(key):
        return f"{arc}_{seed}_{key}"

    quests = []
    for k, st in enumerate(spec["stages"]):
        objectives = []
        for kind, target, n, place, label in st["objectives"]:
            o = {"type": kind, "target": targets.get(target, places.get(target, target)),
                 "count": count if n == "count" else n, "place": places[place], "label": _sub(label, words)}
            if target == "villain":
                o["elite"] = villain["name"]
            if kind == "reach":
                o["target"] = places[target]
            objectives.append(o)
        final = st.get("final", False)
        gold = round((30 + 20 * level) * (2.5 if final else 1.0 + 0.2 * k) * r.uniform(0.9, 1.1))
        rewards = {"gold": gold, "xp": round(rpg.xp_to_next(level) * (0.7 if final else 0.35)), "items": []}
        if final:
            rewards["items"].append(rpg.random_item(level + 1, r.randrange(10 ** 6), luck=0.6))
        giver = cast[st["giver"]]["name"]
        q = {"id": qid(st["key"]), "key": st["key"], "title": _sub(st["title"], words), "arc": arc,
             "level": level, "giver": giver, "town": here, "place": objectives[0]["place"],
             "summary": objectives[0]["label"], "objectives": objectives, "rewards": rewards,
             "requires": [qid(x) for x in st.get("requires", [])],
             "lines": {n: _sub(st[n], words) for n in ("offer", "accept", "progress", "complete")},
             "final": final}
        if st.get("requires_any"):
            q["requires_any"] = [qid(x) for x in st["requires_any"]]
        if st.get("if"):
            q["if"] = st["if"]
        if st.get("choice"):
            q["choice"] = [{"flag": f, "text": _sub(a, words), "reply": _sub(b, words)} for f, a, b in st["choice"]]
        if st.get("meet"):
            m = st["meet"]
            q["meet"] = {"who": cast[m["who"]]["name"], "when": m["when"], "text": _sub(m["text"], words),
                         "choices": [{"flag": f, "text": _sub(a, words), "reply": _sub(b, words)}
                                     for f, a, b in m["choices"]]}
        quests.append(q)
    out = {"title": _sub(spec["title"], words), "arc": arc, "seed": seed, "level": level,
           "hook": _sub(spec["hook"], words), "cast": cast, "places": places, "words": words,
           "villain": villain, "minion": minion, "relic": relic, "quests": quests,
           "endings": [{"if": f, "title": _sub(t, words), "text": _sub(x, words)} for f, t, x in spec["endings"]]}
    out["talks"] = {c["name"]: _talk_for(out, c, r) for c in cast.values()}
    return out


def _talk_for(ch, who, r):
    """A cast member's talk: greeting, their quests (offer, news, turn-in with any choice), their own
    scene in someone else's quest, small talk and goodbye."""
    name, personality = who["name"], who["personality"]
    words = dict(ch["words"], name=name)
    nodes = {}
    greet = [_sub(t, words) for t in rpg._GREET[personality]]
    opts = []
    nodes["start"] = {"text": [{"if": ["now:start"], "text": MORE[personality]},
                               {"if": [f"!seen:{name}/start"], "text": greet}, {"text": AGAIN[personality]}],
                      "options": opts}
    for q in ch["quests"]:
        qi, key = q["id"], q["key"]
        if q["giver"] == name:
            nodes[f"{key}_offer"] = {"text": q["lines"]["offer"], "mood": "worried", "options": [
                {"text": "I'll do it.", "next": f"{key}_accept", "do": [f"start:{qi}"]},
                {"text": "Not now.", "next": "start"}]}
            nodes[f"{key}_accept"] = {"text": q["lines"]["accept"], "mood": "happy", "next": "start"}
            nodes[f"{key}_news"] = {"text": q["lines"]["progress"], "mood": "thinking", "options": [
                {"text": "I'm working on it.", "next": "start"}]}
            opts.append({"text": _offer_prompt(q), "next": f"{key}_offer", "if": [f"quest:{qi}=available"]})
            opts.append({"text": f"About {q['title']}...", "next": f"{key}_news", "if": [f"quest:{qi}=active"]})
            turn_in = {"text": q["lines"]["complete"], "mood": "happy", "options": []}
            if q.get("choice"):
                for c in q["choice"]:
                    nodes[f"{key}_{c['flag']}"] = {"text": c["reply"], "next": "start"}
                    turn_in["options"].append({"text": c["text"], "next": f"{key}_{c['flag']}",
                                               "do": [f"set:{c['flag']}", f"done:{qi}"]})
            else:
                turn_in["options"].append({"text": "Glad to help.", "next": "start", "do": [f"done:{qi}"]})
            nodes[f"{key}_done"] = turn_in
            opts.append({"text": "It's done.", "next": f"{key}_done", "if": [f"quest:{qi}=ready"]})
        meet = q.get("meet")
        if meet and meet["who"] == name:
            nodes[f"{key}_meet"] = {"text": meet["text"], "mood": "angry", "options": [
                {"text": c["text"], "next": f"{key}_{c['flag']}",
                 "do": [f"set:{c['flag']}", f"notify:talk:{name}"] + ([f"event:fight:{name}"] if c["flag"] == "slain"
                                                                     else [])}
                for c in meet["choices"]]}
            for c in meet["choices"]:
                nodes[f"{key}_{c['flag']}"] = {"text": c["reply"], "next": END}
            opts.insert(0, {"text": "We need to talk.", "next": f"{key}_meet",
                            "if": [f"quest:{qi}=active", f"step:{qi}>={meet['when']}",
                                   f"step:{qi}<{meet['when'] + 1}"]})
        for k, o in enumerate(q["objectives"]):
            if o["type"] == "talk" and o["target"] == name and not (meet and meet["who"] == name):
                _witness(nodes, opts, q, k, name, words, r)
    talk = rpg._ROLE_LINES.get(who["role"] or "", [])
    if talk:
        nodes["life"] = {"text": [_sub(t, dict(words, tavern=rpg.tavern(0), dungeon=ch["places"]["lair"],
                                                region=ch["places"]["wilds"])) for t in talk],
                         "options": [{"text": "I see.", "next": "start"}]}
        opts.append({"text": "What do you do here?", "next": "life", "once": True})
    nodes["bye"] = {"text": list(rpg._FAREWELL[personality]), "next": END}
    opts.append({"text": "Farewell.", "next": "bye"})
    for node in nodes.values():  # one-line lists as plain lines, as a script reads back
        text = node.get("text")
        if isinstance(text, list):
            for e in text:
                if isinstance(e, dict) and isinstance(e["text"], list) and len(e["text"]) == 1:
                    e["text"] = e["text"][0]
            if len(text) == 1 and not isinstance(text[0], dict):
                node["text"] = text[0]
    return {"id": name, "speaker": name, "start": "start", "nodes": nodes,
            "mood": PERSONALITY_MOOD.get(personality, "neutral")}


# how each personality looks when nothing in particular is going on
PERSONALITY_MOOD = {"cheerful": "happy", "gruff": "angry", "nervous": "worried", "pompous": "smug",
                    "weary": "sad", "mysterious": "thinking"}


def portraits(ch, size=128, style="realistic", moods=None, frame=True):
    """{name: {mood: RGBA portrait}} for every cast member: their character (characters/fantasy, by role)
    wearing each mood their talk uses, plus neutral (or every mood in `moods`). Needs numpy."""
    from . import portraits as P
    from . import registry, texgen

    folk = texgen.atlas_image(layout="folk", tile=64)
    kit = registry.get("characters/fantasy")
    out = {}
    for c in ch["cast"].values():
        name = c["name"]
        variant = c.get("variant") if c.get("variant") in kit.variants else "peasant"
        seed = sum(ord(k) * (i + 1) for i, k in enumerate(name)) % 9973
        model = kit.build(variant, seed, style=style, armed=False)
        talk = ch["talks"].get(name, {})
        want = moods or sorted({"neutral", talk.get("mood", "neutral")}
                               | {n["mood"] for n in talk.get("nodes", {}).values() if n.get("mood")})
        out[name] = {m: P.portrait(model, folk, m, size, frame=frame, seed=seed) for m in want}
    return out


def _offer_prompt(q):
    return {"talk": "You look worried.", "kill": "Need a sword?", "reach": "Anything I can do?",
            "find": "Lost something?", "escort": "What's wrong?"}.get(q["objectives"][0]["type"], "Need help?")


def _witness(nodes, opts, q, k, name, words, r):
    """Someone who knows something: persuade them (a charm check), pay them, or come back later."""
    qi, key = q["id"], q["key"]
    t = _TALK_KEYS.get(q["arc"], _TALK_KEYS["witness"])
    cost = 10 + 5 * q["level"]
    nxt = next((o for o in q["objectives"][k + 1:]), None)
    where = {"word": words["hideout"], "vanish": words["hideout"], "note": words["wilds"]}.get(key)
    if where is None and nxt is not None:
        where = nxt["place"]
    reveal = _sub(t["reveal"], dict(words, where=where or words["wilds"]))
    house = words["houseA"] if name.split()[-1] in words["houseA"] else words["houseB"]
    words = dict(words, house=house)
    if key == "sides":
        reveal = _sub(house + " never burned anything. Look at the barns in {wilds}, and look at who was paid.",
                      words)
    n = f"{key}_{k}"
    nodes[f"{n}_ask"] = {"text": _sub(t["reluctant"], words), "options": [
        {"text": _sub(t["persuade"], words), "check": ["charm", 2], "fail": f"{n}_cold", "next": f"{n}_reveal"},
        {"text": _sub(t["bribe"], dict(words, cost=cost)), "if": [f"gold>={cost}"], "do": [f"gold-{cost}"],
         "next": f"{n}_reveal"},
        {"text": "Never mind.", "next": "start"}]}
    nodes[f"{n}_cold"] = {"text": _sub(t["cold"], words), "options": [{"text": "...", "next": "start"}]}
    nodes[f"{n}_reveal"] = {"text": reveal, "do": [f"notify:talk:{name}"], "next": "start"}
    opts.insert(0, {"text": t["ask"], "next": f"{n}_ask",
                    "if": [f"quest:{qi}=active", f"step:{qi}>={k}", f"step:{qi}<{k + 1}"]})


def new_game(ch, gold=50, stats=None, player="traveller"):
    """A State with a Journal holding the chain's quests (the first one open)."""
    return State(Journal(ch["quests"]), gold, stats, player=player)


def ending(ch, state):
    """The chain's ending once its last quest is done ({"title", "text"}), else None."""
    if not any(state.journal.state_of(q["id"]) == "done" for q in ch["quests"] if q.get("final")):
        return None
    return next(({"title": e["title"], "text": e["text"]} for e in ch["endings"] if state.test(e["if"])), None)


# --------------------------------------------------------------------------- playing one through

def _path(talk, state, want, prefer=(), checks=True):
    """Options to choose from the start of a talk to an option whose effects include want; prefers
    options that set a flag in prefer. Breadth first over the options open now."""
    from collections import deque
    best = None
    seen = {talk["start"]}
    todo = deque([(talk["start"], [])])
    while todo:
        nid, path = todo.popleft()
        node = talk["nodes"].get(nid, {})
        vis = [(k, o) for k, o in enumerate(node.get("options", [])) if state.test(o.get("if"))]
        for pos, (k, o) in enumerate(vis):
            if o.get("check") and not checks:
                continue
            arrive = talk["nodes"].get(o.get("next"), {}).get("do")
            if any(e.startswith(want) for e in _effects(o.get("do")) + _effects(arrive)):
                p = path + [pos]
                if any(f"set:{f}" in _effects(o.get("do")) for f in prefer):
                    return p
                best = best or p
            elif o.get("next") and o["next"] not in seen and o["next"] != END:
                seen.add(o["next"])
                todo.append((o["next"], path + [pos]))
        if node.get("next") and not vis and node["next"] not in seen and node["next"] != END:
            seen.add(node["next"])
            todo.append((node["next"], path + [-1]))
    return best


def talk_to(ch, state, name, want, prefer=(), tries=6, seed=0):
    """Plays a cast member's talk to reach an option with effect want (e.g. "start:<id>"); retries
    after a failed check. Returns the lines spoken, or None if it can't be done."""
    talk = ch["talks"][name]
    for t in range(tries):
        path = (t > 0 and _path(talk, state, want, prefer, checks=False)) or _path(talk, state, want, prefer)
        if path is None:
            return None
        conv = Conversation(talk, state, seed=seed * 31 + t + 7 * len(state.seen))
        ok = True
        for pos in path:
            if pos == -1:
                conv.choose(0)
                continue
            if not conv.choose(pos):
                ok = False
                break
        if ok:
            return conv.history
    return None


def walkthrough(ch, prefer=(), seed=0, gold=60, stats=None, limit=60):
    """Plays a chain to its end through everyone's talk, as a player would: takes each quest, does its
    objectives (talking where an objective is a talk, choosing options that set a flag in prefer when
    there's a choice), turns it in. Returns {"done": [quest ids in order], "ending", "state", "lines"}."""
    state = new_game(ch, gold, stats or {"charm": 1})
    lines, done = [], []
    names = set(ch["talks"])
    for _ in range(limit):
        if ending(ch, state):
            break
        moved = False
        for q in state.journal.available():
            got = talk_to(ch, state, q["giver"], f"start:{q['id']}", prefer, seed=seed)
            if got:
                lines += got
                moved = True
        for q in list(state.journal.active()):
            if q["state"] == "ready":
                got = talk_to(ch, state, q["giver"], f"done:{q['id']}", prefer, seed=seed)
                if got:
                    lines += got
                    done.append(q["id"])
                    moved = True
                continue
            for o, p in zip(q["objectives"], q["progress"]):
                need = o.get("count", 1)
                if p >= need:
                    continue
                if o["type"] in ("talk", "escort", "deliver") and o["target"] in names and o["type"] == "talk":
                    got = talk_to(ch, state, o["target"], f"notify:talk:{o['target']}", prefer, seed=seed)
                    if got:
                        lines += got
                        moved = True
                else:
                    state.journal.notify(o["type"], o["target"], need - p)
                    moved = True
                break
        if not moved:
            break
    return {"done": done, "ending": ending(ch, state), "state": state, "lines": lines}


# --------------------------------------------------------------------------- pictures and files

def chart(ch, scale=2):
    """The chain's quests as a flow chart: a box per quest in columns by depth, lines from what each
    needs, the flag that opens a branch on its line, and the endings at the right."""
    import numpy as np

    from . import ui

    quests = {q["id"]: q for q in ch["quests"]}
    depth = {}

    def d(qi):
        if qi not in depth:
            q = quests[qi]
            before = q.get("requires", []) + q.get("requires_any", [])
            depth[qi] = 1 + max((d(b) for b in before), default=-1)
        return depth[qi]

    for qi in quests:
        d(qi)
    cols = {}
    for qi in quests:
        cols.setdefault(depth[qi], []).append(qi)
    endings = ch["endings"]
    ends_col = max(cols) + 1
    box_w, box_h, gap_x, gap_y = 120 * scale, 26 * scale, 56 * scale, 14 * scale
    rows = max(max(len(v) for v in cols.values()), len(endings))
    title = ui.text(ch["title"], scale + 1)
    top = title.shape[0] + 12 * scale
    w = (ends_col + 1) * (box_w + gap_x) + gap_x
    h = top + rows * (box_h + gap_y) + gap_y
    img = np.zeros((h, w, 4), np.uint8)
    img[...] = (30, 34, 40, 255)

    def paste(pic, x, y):
        ph, pw = pic.shape[:2]
        x, y = int(x), int(y)
        pw, ph = min(pw, w - x), min(ph, h - y)
        if pw <= 0 or ph <= 0:
            return
        a = pic[:ph, :pw, 3:4] / 255.0
        img[y:y + ph, x:x + pw, :3] = (pic[:ph, :pw, :3] * a + img[y:y + ph, x:x + pw, :3] * (1 - a)).astype(np.uint8)

    paste(title, gap_x, 6 * scale)
    where = {}
    for c, ids in cols.items():
        for k, qi in enumerate(ids):
            where[qi] = (gap_x + c * (box_w + gap_x),
                         top + k * (box_h + gap_y) + (rows - len(ids)) * (box_h + gap_y) / 2)
    for k, e in enumerate(endings):
        where[f"end:{k}"] = (gap_x + ends_col * (box_w + gap_x),
                             top + k * (box_h + gap_y) + (rows - len(endings)) * (box_h + gap_y) / 2)

    def line(x0, y0, x1, y1, colour):
        n = int(max(abs(x1 - x0), abs(y1 - y0))) + 1
        xs = np.linspace(x0, x1, n).astype(int)
        ys = np.linspace(y0, y1, n).astype(int)
        for t in range(-(scale // 2), scale // 2 + 1):
            ok = (ys + t >= 0) & (ys + t < h) & (xs >= 0) & (xs < w)
            img[ys[ok] + t, xs[ok], :3] = colour

    def link(a, b, label=None, colour=(150, 160, 175)):
        ax, ay = where[a]
        bx, by = where[b]
        x0, y0, x1, y1 = ax + box_w, ay + box_h / 2, bx, by + box_h / 2
        mid = (x0 + x1) / 2
        line(x0, y0, mid, y0, colour)
        line(mid, y0, mid, y1, colour)
        line(mid, y1, x1, y1, colour)
        if label:
            pic = ui.text(label, scale, colour=(250, 210, 90))
            paste(pic, mid - pic.shape[1] / 2, y1 - pic.shape[0] - 2)

    for qi, q in quests.items():
        for b in q.get("requires", []) + q.get("requires_any", []):
            link(b, qi, q.get("if") if b in q.get("requires", []) or not q.get("requires") else None)
        if q.get("final"):
            for k, e in enumerate(endings):
                if q.get("if") in (None, e["if"]) or not q.get("if"):
                    link(qi, f"end:{k}", colour=(110, 200, 120))

    def box(key, label, fill, edge):
        x, y = where[key]
        x, y = int(x), int(y)
        img[y:y + box_h, x:x + box_w, :3] = edge
        img[y + scale:y + box_h - scale, x + scale:x + box_w - scale, :3] = fill
        words = label.split()
        lines_, cur = [], ""
        limit = box_w // (6 * scale) - 1
        for wd in words:
            if len(cur) + len(wd) + 1 > limit and cur:
                lines_.append(cur)
                cur = wd
            else:
                cur = f"{cur} {wd}".strip()
        lines_.append(cur)
        lines_ = lines_[:2]
        th = 9 * scale
        y0 = y + (box_h - th * len(lines_)) / 2
        for k, s in enumerate(lines_):
            pic = ui.text(s[:limit], scale, outline=None)
            paste(pic, x + (box_w - pic.shape[1]) / 2, y0 + k * th + scale)

    for qi, q in quests.items():
        branch = bool(q.get("choice") or q.get("meet"))
        box(qi, q["title"], (70, 60, 40) if branch else (48, 56, 70), (230, 190, 90) if branch else (120, 140, 170))
    for k, e in enumerate(endings):
        box(f"end:{k}", e["title"], (40, 64, 46), (110, 200, 120))
    return img


def save(ch, folder, with_portraits=False, size=128):
    """Writes chain.json, a .talk script per cast member and chart.png to folder (and, with
    with_portraits, portraits/<name>_<mood>.png for the cast). Returns the paths."""
    import os

    from . import pngio

    os.makedirs(folder, exist_ok=True)
    paths = [os.path.join(folder, "chain.json")]
    with open(paths[0], "w") as fh:
        json.dump(ch, fh, indent=1, default=str)
    for name, talk in ch["talks"].items():
        p = os.path.join(folder, re.sub(r"\W+", "_", name).strip("_").lower() + ".talk")
        with open(p, "w") as fh:
            fh.write(f"# {name}: {ch['cast'][next(k for k, c in ch['cast'].items() if c['name'] == name)]['role']}\n")
            fh.write(script(talk))
        paths.append(p)
    p = os.path.join(folder, "chart.png")
    pngio.write_png(p, chart(ch))
    paths.append(p)
    if with_portraits:
        os.makedirs(os.path.join(folder, "portraits"), exist_ok=True)
        for name, faces in portraits(ch, size).items():
            for mood, img in faces.items():
                p = os.path.join(folder, "portraits", re.sub(r"\W+", "_", name).strip("_").lower() + f"_{mood}.png")
                pngio.write_png(p, img)
                paths.append(p)
    return paths
