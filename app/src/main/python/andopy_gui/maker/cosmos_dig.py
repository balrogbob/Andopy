"""Digging into the ground of a planet, in a space game: what's over you, where a camera fits, and rooms cut in the rock.

    game.roofed                                          # how far from the daylight you are, 0 to 1
    game.room_for(a, back)                               # a camera's place, so far from a, or as far as the rock lets it

The rules are procibattle.groundwork's, and planet_view draws it. A base that's begun under the rock has a hall cut for
it; the Bases page cuts more rooms, each at the end of a passage, the way you face."""
from andopy_gui import imgui
from procibattle.deepspace import add, size, unit


class Digger:
    """What cosmos_game.Voyage has of it."""

    roofed = 0.0

    def _feel_rock(self):
        """Each frame, before it's drawn."""
        L = self.land if self.mode == "foot" else None
        self.roofed = L.shut_in() if L is not None and L.delfs and L.cave is None else 0.0

    def room_for(self, a, back):
        L, far, most = self.land, 0.0, size(back)
        way = unit(back)
        while far < most and not L.solid(add(a, way, far + 0.35)) and not L.solid(
                add(add(a, way, far + 0.15), unit(a), -0.25)):
            far += 0.12
        return add(a, way, min(far, most))

    # ------------------------------------------------------------------ rooms
    def _may_cut(self):
        """Whether there's rock over you to cut rooms in."""
        L = self.land if self.mode == "foot" else None
        return L is not None and L.cave is None and L.mech is None and bool(L.delfs) and L.covered()

    def cut_room(self, what):
        """A hall where you stand ("hall"), or a passage and a room ahead of you ("room"). Whether it was."""
        L = self.land
        why = L.hall() if what == "hall" else L.room()
        if why:
            self.say(why)
            self.sound("ui_error", 0.3)
            return False
        self.sound("rock_break", 0.6, 0.6)
        self.note("The rock's cut, and carried off" if what == "hall" else "A passage, and a room at the end of it")
        self.save()
        return True

    def _rooms_page(self):
        """The top of the Bases page, under the rock."""
        from andopy_gui.maker.cosmos_menu import big
        big("In the rock")
        imgui.text_wrapped("A hall is cut round you where you stand, with a level floor. A room is cut ahead of you, the"
                           " way you face, at the end of a passage.")
        for what, name in (("hall", "Cut a hall here"), ("room", "Cut a passage and a room")):
            if imgui.button(name):
                self.shut()
                self.cut_room(what)
            imgui.same_line()
        imgui.new_line()
        imgui.separator()
