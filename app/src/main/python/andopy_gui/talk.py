"""Dialogue and quest-journal widgets on Dear ImGui, for procibattle.story.

    from andopy_gui import talk
    from procibattle import story

    box = talk.Dialogue()                       # one per game
    box.open(story.Conversation(tree, state))   # when the player talks to someone
    # each frame, after ui.new_frame(f):
    box.draw(f, dt, keys)                       # the line types itself out; tap or a key shows it all,
                                                # then options are buttons (or keys 1-9)
    talk.journal(state.journal, (10, 10))       # the quests under way, objectives ticked off
    talk.news(state.journal, feed)              # "Quest started" etc. into a hud.Feed; returns the news

    box = talk.Dialogue(voices=talk.Voices(voices.Language(seed)))   # everyone speaks a made-up language,
                                                # and the text types out in time with their voice

    radio = talk.Radio()                        # barks: units answering orders, a tower, a pit wall
    tank = voices.Barks(voices.voice("man", 3), lang, radio=True)
    radio.say(tank, "move", "Tank", answer=True)   # an order taken: always answered
    radio.say(tank, "hurt", "Tank")             # under fire: once in a while, cutting off a lesser line
    radio.update(dt); radio.draw(f)             # each frame: plays what's ready, shows it as a subtitle

The talk itself (who says what, conditions, effects, skill checks) is procibattle.story's: build trees with
story.parse() or take them from story.chain().
"""
import threading
from concurrent.futures import ThreadPoolExecutor

NEWS = {"unlocked": ("New quest", (250, 205, 90)), "started": ("Quest started", (240, 240, 235)),
        "objective": ("Done", (140, 220, 140)), "ready": ("Return", (250, 205, 90)),
        "done": ("Quest complete", (120, 230, 120)), "failed": ("Quest failed", (235, 90, 80))}


def _imgui():
    from andopy_gui import imgui
    return imgui


class Voices:
    """Made-up speech for a Dialogue (procibattle.voices): each speaker says their lines in an invented
    language. lang: a voices.Language; cast: {speaker: Voice, a kind name ("elder"), or (Voice, mood)},
    for example voices.cast(chain); anyone else gets a voice from their name. mode: "speak" says whole
    lines (the text keeps time with them), "blip" chirps every few characters as the text types."""

    def __init__(self, lang=None, cast=None, mode="speak", volume=0.8, every=3):
        from procibattle import voices
        self._v = voices
        self.lang = lang or voices.Language(0)
        self.mode, self.volume, self.every = mode, volume, max(1, int(every))
        self.cast = {}
        for name, who in (cast or {}).items():
            if isinstance(who, str):
                who = (voices.voice_for(name, who), "calm")
            elif not isinstance(who, tuple):
                who = (who, "calm")
            self.cast[name] = who
        self.playing = None  # the andopy_audio Voice of the line being said
        self.where = None    # a function of the speaker: {"at", "camera", "reach"} for procgen.play_samples, or None
        self._lines = {}
        self._blips = {}
        self._count = 0

    def of(self, speaker):
        """(Voice, mood) for a speaker."""
        if speaker not in self.cast:
            self.cast[speaker] = (self._v.voice_for(speaker or "narrator"), "calm")
        return self.cast[speaker]

    def line(self, speaker, text):
        """The voices.Speech of a line (made once and kept for a while)."""
        key = (speaker, text)
        if key not in self._lines:
            if len(self._lines) > 48:
                self._lines.pop(next(iter(self._lines)))
            v, mood = self.of(speaker)
            self._lines[key] = self._v.speak(text, v, self.lang, mood=mood)
        return self._lines[key]

    def start(self, speaker, text):
        """Starts saying a line; returns its Speech (for timing) in "speak" mode, else None. Lines
        without a speaker (narration) stay silent."""
        self.stop()
        self._count = 0
        if not speaker or self.mode != "speak" or not text.strip():
            return None
        sp = self.line(speaker, text)
        from andopy_gui import procgen
        self.playing = procgen.play_samples(sp.audio, self.volume, **self._from(speaker))
        return sp

    def _from(self, speaker):
        return (self.where(speaker) if self.where is not None else None) or {}

    def typed(self, speaker, text, before, after):
        """In "blip" mode, chirps as letters before..after appear (call as text types out)."""
        if self.mode != "blip" or not speaker:
            return
        from andopy_gui import procgen
        for i in range(int(before), min(int(after), len(text))):
            if text[i].isalnum():
                if self._count % self.every == 0:
                    if speaker not in self._blips:
                        self._blips[speaker] = self._v.blips(self.of(speaker)[0], 6, self.lang)
                    bank = self._blips[speaker]
                    procgen.play_samples(bank[(self._count // self.every) % len(bank)], self.volume * 0.7,
                                         **self._from(speaker))
                self._count += 1

    def emote(self, speaker, kind):
        """Plays a wordless sound in the speaker's voice: laugh, sigh, gasp, hmm, yes, no, huh..."""
        from andopy_gui import procgen
        return procgen.play_samples(self._v.emote(kind, self.of(speaker)[0]), self.volume,
                                    **self._from(speaker))

    def stop(self):
        if self.playing is not None:
            try:
                self.playing.stop()
            except Exception:  # audio gone: nothing to stop
                pass
            self.playing = None


class Dialogue:
    """A conversation box at the bottom of the screen. speed: characters a second as a line types out
    (0 shows lines whole). voices: a Voices, so people speak (then the text keeps time with the voice).
    chosen holds the last option taken; events what the talk handed the game (event:... effects, "shop")
    since the last take_events()."""

    def __init__(self, speed=55.0, width=600, voices=None):
        self.speed, self.width = speed, width
        self.voices = voices
        self.speech = None  # the voices.Speech of the line being said
        self._t = 0.0
        self.conv = None
        self.shown = 0.0
        self._line = None
        self.chosen = None
        self.events = []

    @property
    def open_now(self):
        return self.conv is not None

    def open(self, conv):
        self.conv, self._line, self.shown, self.chosen = conv, None, 0.0, None
        self._take()

    def close(self):
        if self.conv is not None:
            self._take()
        self.conv = None
        self._hush()

    def _hush(self):
        self.speech = None
        if self.voices is not None:
            self.voices.stop()

    def _take(self):
        if self.conv is not None and self.conv.events:
            self.events += self.conv.events
            self.conv.events = []

    def take_events(self):
        out, self.events = self.events, []
        return out

    @property
    def typing(self):
        return self.conv is not None and self.shown < len(self.conv.text)

    def skip(self):
        """Shows the whole line at once."""
        if self.conv is not None:
            self.shown = float(len(self.conv.text))
            self._hush()

    def choose(self, i):
        """Takes option i (as the box shows them). Returns True if a skill check passed (or there was
        none)."""
        conv = self.conv
        if conv is None or self.typing:
            return False
        self._hush()
        ok = conv.choose(i)
        self.chosen = i
        self._take()
        if conv.done:
            self.conv = None
        return ok

    def draw(self, f, dt, keys=(), title=None):
        """Draws the box (if a talk is open): the speaker, the line so far, and once it's out the options.
        keys: keys pressed this frame (1-9 choose, space or return shows the line). Returns the index
        chosen this frame, or None."""
        conv = self.conv
        if conv is None:
            return None
        im = _imgui()
        if self._line != (conv.node_id, conv.text):
            self._line, self.shown = (conv.node_id, conv.text), 0.0 if self.speed > 0 else 1e9
            self._t = 0.0
            self.speech = self.voices.start(conv.speaker, conv.text) if self.voices is not None else None
        full = conv.text
        before = self.shown
        if self.speech is not None:
            self._t += dt
            self.shown = max(self.shown, float(self.speech.chars_at(self._t)))
        else:
            self.shown = min(len(full), self.shown + dt * self.speed) if self.speed > 0 else len(full)
        if self.voices is not None and self.shown > before:
            self.voices.typed(conv.speaker, full, before, self.shown)
        width = min(f.width - 24, self.width)
        im.set_next_window_pos((f.width / 2, f.height - 12), im.Cond_.always, (0.5, 1.0))
        im.set_next_window_size((width, 0))
        im.begin(f"{title or conv.speaker or 'Talk'}###talk", None, im.WindowFlags_.no_collapse
                 | im.WindowFlags_.no_resize | im.WindowFlags_.no_move | im.WindowFlags_.always_auto_resize)
        im.text_wrapped(full[:int(self.shown)])
        picked = None
        if self.typing:
            if im.is_window_hovered() and im.is_mouse_clicked(0) or {"space", "return"} & set(keys) \
                    or "a" in getattr(getattr(f.view, "_gamepad", None), "pressed", ()):
                self.skip()
            im.text_disabled("...")
        else:
            im.separator()
            for k, o in enumerate(conv.options):
                label = f"{k + 1}. {o['text']}" if len(conv.options) > 1 else o["text"]
                if o["odds"] is not None:
                    c = 0.35 + 0.6 * o["odds"]
                    im.push_style_color(im.Col_.text, (1.0, 0.55 + 0.4 * c, 0.4 + 0.3 * c, 1.0))
                if im.button(f"{label}##opt{k}", (-1, 34)) or str(k + 1) in keys:
                    picked = k
                if o["odds"] is not None:
                    im.pop_style_color()
        im.end()
        if picked is not None:
            self.choose(picked)
        return picked


def journal(j, pos=(10, 10), width=300, title="Journal", done=False):
    """A window listing the quests under way (and, with done=True, those finished): each one's title, then
    its objectives so far, ticked when done, with counts. Returns the number of quests shown."""
    im = _imgui()
    entries = j.log(("active", "ready") + (("done",) if done else ()))
    im.set_next_window_pos(pos, im.Cond_.always)
    im.set_next_window_size((width, 0))
    im.set_next_window_bg_alpha(0.72)
    im.begin(f"{title}###journal", None, im.WindowFlags_.no_collapse | im.WindowFlags_.no_resize
             | im.WindowFlags_.no_move | im.WindowFlags_.always_auto_resize | im.WindowFlags_.no_scrollbar)
    if not entries:
        im.text_disabled("Nothing under way.")
    for qtitle, _summary, lines, state in entries:
        colour = (0.55, 0.85, 0.55, 1) if state == "done" else (1.0, 0.85, 0.45, 1) if state == "ready" \
            else (1, 1, 1, 1)
        im.text_colored(colour, qtitle)
        if state == "done":
            continue
        for label, have, need, ok in lines:
            mark = "[x]" if ok else "[ ]"
            count = f" {have}/{need}" if need > 1 else ""
            if ok:
                im.text_disabled(f"  {mark} {label}{count}")
            else:
                im.text_wrapped(f"  {mark} {label}{count}")
    im.end()
    return len(entries)


def news(j, feed=None):
    """Moves the journal's news (quests opened, started, moved on, ready, done, failed) into a
    hud.Feed as lines, and returns the news [(kind, quest id, detail)] for sounds."""
    got = j.take_news()
    if feed is not None:
        for kind, _qid, detail in got:
            if kind == "progress":
                continue
            word, colour = NEWS.get(kind, ("", (240, 240, 235)))
            feed.add(f"{word}: {detail}" if word else detail, colour)
    return got


_POOL = None
_POOL_LOCK = threading.Lock()


def _pool():
    global _POOL
    with _POOL_LOCK:
        if _POOL is None:
            _POOL = ThreadPoolExecutor(max_workers=1, thread_name_prefix="barks")
        return _POOL


class Radio:
    """Plays barks (procibattle.voices.Barks: what units, crews and controllers say when something happens)
    one at a time, so a fight isn't a wall of voices.

    say(barks, event, speaker) picks one of the event's lines and plays it. A line still being said is only
    cut short by a more urgent one (PRIORITY: an attack on the base beats a unit's "Moving out"), and each
    speaker rests gap seconds before saying the same event again; answer=True (an order just given) skips
    the rest and wins a tie, as a unit always answers its orders. Lines new to a Barks are made on a worker
    thread, so a frame never waits; one not ready within `late` seconds is dropped. mode: "speak", "text"
    (subtitles only) or "off". now: {"speaker", "text", "event", "speech"} of the line being said (None when
    quiet); said: the last few (speaker, text) said, asked: the last few taken (said, or still to be)."""

    PRIORITY = {"select": 0, "move": 1, "done": 1, "ready": 1, "built": 1, "attack": 2, "kill": 2, "chatter": 0,
                "hurt": 3, "lost": 3, "base": 4, "win": 5, "lose": 5}

    def __init__(self, gap=6.0, volume=0.8, mode="speak", priority=None, late=1.5):
        self.gap, self.volume, self.mode, self.late = gap, volume, mode, late
        self.priority = dict(self.PRIORITY, **(priority or {}))
        self.t = 0.0
        self.now = None
        self.said, self.asked = [], []
        self._rest = {}
        self._pending = None
        self._voice = None

    def busy(self):
        """True while a line is being said or made."""
        return self.now is not None or self._pending is not None

    def _level(self):
        levels = [j["prio"] for j in (self.now, self._pending) if j is not None]
        return max(levels) if levels else None

    def say(self, barks, event, speaker="", answer=False, priority=None, rest=None, spot=None, **words):
        """Says one of barks' lines for event (words fill its {names}). rest: seconds before this speaker says
        this event again (default gap). spot: {"at", "camera", "reach"}, as procgen.play() has them, for somebody
        who's there. Returns True if it was taken."""
        if self.mode == "off":
            return False
        self._ready()
        prio = self.priority.get(event, 1) if priority is None else priority
        key = (speaker or id(barks), event)
        if not answer and self.t < self._rest.get(key, -1.0):
            return False
        level = self._level()
        if level is not None and (prio < level or (prio == level and not answer)):
            return False
        text = barks.line(event, **words)
        if text is None:
            return False
        self._rest[key] = self.t + (self.gap if rest is None else rest)
        mood = barks.moods.get(event, "calm")
        job = {"speaker": speaker, "text": text, "event": event, "prio": prio, "asked": self.t,
               "place": spot or {}}
        self.asked = (self.asked + [(speaker, text)])[-12:]
        self._pending = None
        if self.mode == "text":
            self._start(job, None)
        else:
            job["future"] = _pool().submit(barks.speak, text, mood)
            self._pending = job
            self._ready()
        return True

    def _ready(self):
        job = self._pending
        if job is not None and self.t - job["asked"] > self.late:  # too late now: it's dropped, made or not
            self._pending = None
            return
        if job is None or not job["future"].done():
            return
        self._pending = None
        try:
            sp = job["future"].result()
        except Exception:  # a line that can't be made is just not said
            return
        if self.t - job["asked"] <= self.late:
            self._start(job, sp)

    def _start(self, job, sp):
        from andopy_gui import procgen
        self.stop()
        seconds = sp.seconds if sp is not None else 0.8 + 0.055 * len(job["text"])
        if sp is not None and self.mode == "speak":
            self._voice = procgen.play_samples(sp.audio, self.volume, **job["place"])
        self.now = {"speaker": job["speaker"], "text": job["text"], "event": job["event"], "prio": job["prio"],
                    "speech": sp, "start": self.t, "until": self.t + seconds}
        self.said = (self.said + [(job["speaker"], job["text"])])[-12:]

    def update(self, dt):
        """Call each frame: plays lines once they're made, and ends the one being said."""
        self.t += dt
        self._ready()
        if self.now is not None and self.t >= self.now["until"] + 0.4:
            self.now = None
            self._voice = None

    def stop(self):
        """Cuts off the line being said."""
        if self._voice is not None:
            try:
                self._voice.stop()
            except Exception:  # audio gone: nothing to stop
                pass
        self._voice, self.now = None, None

    def draw(self, f, pos=None, width=None):
        """A subtitle for the line being said: who, and the words so far (in time with the voice). pos: its
        top centre (default near the bottom of the screen)."""
        now = self.now
        if now is None:
            return
        im = _imgui()
        text, sp = now["text"], now["speech"]
        shown = len(text) if sp is None else max(1, sp.chars_at(self.t - now["start"]))
        width = width or min(f.width - 40, 560)
        x, y = pos or (f.width / 2, f.height * 0.72)
        im.set_next_window_pos((x, y), im.Cond_.always, (0.5, 0.0))
        im.set_next_window_size((width, 0))
        im.set_next_window_bg_alpha(0.55)
        im.begin("###radio", None, im.WindowFlags_.no_decoration | im.WindowFlags_.no_inputs
                 | im.WindowFlags_.always_auto_resize | im.WindowFlags_.no_saved_settings)
        if now["speaker"]:
            im.text_colored((1.0, 0.85, 0.45, 1.0), f"{now['speaker']}:")
            im.same_line()
        im.text_wrapped(text[:shown])
        im.end()
