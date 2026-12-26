"""Pausing: one way to stop a game, in every game that wants it.

    from andopy_gui import pausing

    pause = pausing.Pause(ctl, how="Left thumb moves, right thumb looks.", leave="Leave the crypt")

    def draw(f):
        playing = game["state"] == "play"
        ctl.update(playing=playing and not pause.on)
        if playing and not pause.step():              # P, Esc, the gamepad's Start or the II button
            step(dt)
        draw_world(f)
        ui.new_frame(f)
        if playing:
            hud(f)
            if pause.window(f) == "leave":            # draws the II button, or the window while it's paused
                game["state"] = "menu"
        ...

Letting go of a locked mouse pauses too (Esc, or another window coming to the front), so nothing goes on
behind the player's back, and going on takes the mouse again. The window has Resume, how to play (text, or a
function giving it, asked each time: ctl.mouse says which controls to tell of), the controls, whatever a
game adds (more), its achievements, and a way out, which asks first if it's told what would be lost.
"""

from andopy_gui import controls, rumble

__all__ = ["Pause"]


class Pause:
    """area: the II button's place on the screen (fractions). keys: what pauses. how: how to play. leave: the
    way out's label (None: no way out). lost: what leaving loses, said before it's done ("" or None: just
    leave), or a function giving that. awards: the game's awards.Awards. more: a function drawing more of the
    window (it may return something for window() to return)."""

    def __init__(self, ctl, area=(0.91, 0.0, 1.0, 0.13), keys=("p", "escape"), how="", leave="Leave the game",
                 lost="", awards=None, more=None, title="Paused"):
        self.ctl, self.keys, self.how, self.leave = ctl, tuple(keys), how, leave
        self.lost, self.awards, self.more, self.title = lost, awards, more, title
        self.on = self.asking = False
        self._fresh = self._was_locked = False
        self.button = ctl.pad.button(area, name="pause")
        ctl.pad.bring_forward(self.button)          # over any stick or look area it lies on

    def open(self):
        self.on, self.asking, self._fresh = True, False, True
        rumble.stop()

    def close(self):
        self.on = self.asking = self._was_locked = False

    def release(self):
        """Lets go of its button on the screen: the game is over with."""
        self.close()
        self.ctl.pad.remove(self.button)

    def step(self, allowed=True):
        """Call each frame of play, after ctl.update(): whether it's paused (pausing it if the player just asked).
        allowed: False while Esc and the rest are somebody else's (an open bag, a talk)."""
        ctl = self.ctl
        if self.on:
            return True
        let_go = self._was_locked and not ctl.locked and ctl.playing and ctl.mouse
        self._was_locked = ctl.locked and allowed
        if allowed and (self.button.pressed or ctl.tap(*self.keys) or let_go):
            self.open()
        return self.on

    def draw_list(self):
        """Where to draw the game's own marks and gauges: over everything in play, under the window when paused."""
        from andopy_gui import imgui
        return imgui.get_background_draw_list() if self.on else imgui.get_foreground_draw_list()

    def window(self, f):
        """Call in the ImGui frame: the II button in play, the window when paused. "resume", "leave", what more()
        gave, or None."""
        from andopy_gui import imgui
        if not self.on:
            self._draw_button()
            return None
        ctl, s = self.ctl, self.ctl.pad.scale
        fresh, self._fresh = self._fresh, False      # the key that opened it doesn't shut it
        em = imgui.get_font_size()
        imgui.set_next_window_pos((f.width / 2, f.height / 2), imgui.Cond_.always, (0.5, 0.5))
        imgui.set_next_window_size((min(em * 30, f.width * 0.94), 0))
        imgui.set_next_window_size_constraints((0, 0), (f.width, f.height * 0.96))
        imgui.begin(f"{self.title}###paused", None, imgui.WindowFlags_.no_collapse | imgui.WindowFlags_.no_move
                    | imgui.WindowFlags_.no_resize)
        out = None
        if self.asking:
            imgui.text_wrapped(self._text(self.lost))
            if imgui.button("Stay", (-1, 44 * s)) or (not fresh and ctl.tap(*self.keys, "escape")):
                self.asking = False
            if imgui.button(f"{self.leave}###really", (-1, 40 * s)):
                out = "leave"
            imgui.end()
        else:
            go = imgui.button("Resume", (-1, 44 * s))
            imgui.set_item_default_focus()           # what a gamepad's A presses first
            if go or (not fresh and ctl.tap(*self.keys, "escape")):
                out = "resume"
            how = self._text(self.how)
            if how:
                imgui.text_wrapped(how)
            controls.option(ctl)
            if self.more is not None:
                out = self.more() or out
            if self.awards is not None:
                self.awards.menu(36 * s)
            if self.leave and imgui.button(self.leave, (-1, 38 * s)):
                if self._text(self.lost):
                    self.asking = True
                else:
                    out = "leave"
            imgui.end()
        if out:
            self.close()
        return out

    @staticmethod
    def _text(t):
        return (t() if callable(t) else t) or ""

    def _draw_button(self):
        from andopy_gui import imgui
        x0, y0, x1, y1 = self.button.rect()
        s, held = self.ctl.pad.scale, self.button.held
        x, y, r = (x0 + x1) / 2, (y0 + y1) / 2, min(20 * s, (x1 - x0) / 2, (y1 - y0) / 2)
        if not self.ctl.touch:
            if self.ctl.lock_wanted:
                return                              # there's no pointer to click it with: Esc frees the mouse
            imgui.set_next_window_pos((x, y), imgui.Cond_.always, (0.5, 0.5))
            imgui.push_style_var(imgui.StyleVar_.window_padding, (0, 0))
            imgui.begin("###pause_button", None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.no_move
                        | imgui.WindowFlags_.no_background | imgui.WindowFlags_.no_saved_settings
                        | imgui.WindowFlags_.no_nav | imgui.WindowFlags_.always_auto_resize)
            if imgui.invisible_button("II", (2 * r, 2 * r)):
                self.open()
            held = imgui.is_item_hovered()
            imgui.end()
            imgui.pop_style_var()
        dl = imgui.get_foreground_draw_list()
        dl.add_circle_filled((x, y), r, imgui.color_u32(0, 0, 0, 0.6 if held else 0.4))
        for side in (-1, 1):
            dl.add_rect_filled((x + side * r * 0.25 - r * 0.12, y - r * 0.42),
                               (x + side * r * 0.25 + r * 0.12, y + r * 0.42), imgui.color_u32(1, 1, 1, 0.9))
