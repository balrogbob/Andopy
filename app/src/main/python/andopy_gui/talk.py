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

The talk itself (who says what, conditions, effects, skill checks) is procibattle.story's: build trees with
story.parse() or take them from story.chain().
"""

NEWS = {"unlocked": ("New quest", (250, 205, 90)), "started": ("Quest started", (240, 240, 235)),
        "objective": ("Done", (140, 220, 140)), "ready": ("Return", (250, 205, 90)),
        "done": ("Quest complete", (120, 230, 120)), "failed": ("Quest failed", (235, 90, 80))}


def _imgui():
    from andopy_gui import imgui
    return imgui


class Dialogue:
    """A conversation box at the bottom of the screen. speed: characters a second as a line types out
    (0 shows lines whole). chosen holds the last option taken; events what the talk handed the game
    (event:... effects, "shop") since the last take_events()."""

    def __init__(self, speed=55.0, width=600):
        self.speed, self.width = speed, width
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

    def choose(self, i):
        """Takes option i (as the box shows them). Returns True if a skill check passed (or there was
        none)."""
        conv = self.conv
        if conv is None or self.typing:
            return False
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
        full = conv.text
        self.shown = min(len(full), self.shown + dt * self.speed) if self.speed > 0 else len(full)
        width = min(f.width - 24, self.width)
        im.set_next_window_pos((f.width / 2, f.height - 12), im.Cond_.always, (0.5, 1.0))
        im.set_next_window_size((width, 0))
        im.begin(f"{title or conv.speaker or 'Talk'}###talk", None, im.WindowFlags_.no_collapse
                 | im.WindowFlags_.no_resize | im.WindowFlags_.no_move | im.WindowFlags_.always_auto_resize)
        im.text_wrapped(full[:int(self.shown)])
        picked = None
        if self.typing:
            if im.is_window_hovered() and im.is_mouse_clicked(0) or {"space", "return"} & set(keys):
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
