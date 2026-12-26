"""Game maker: make your own 3D games from generated levels, things you place, and Python scripts.

Pick a game to edit, or start one from a preset: Crypt Crawler (first person, down through a crypt, a cave
and a tomb), Village Quest (third person: a quest from the village captain, a merchant, wolves, and a crypt)
or Skirmish (commander: train an army and take the enemy HQ). Or start an empty one. If you're new to it, "Make your
first game" shows you the way, a step at a time.

In the editor:
  Game     title, play mode (first person, third person or commander), the player, export
  Level    the levels in order: what generates each one (dungeon, castle, tomb, building, ship, region,
           planet landing...), its seed and settings, the foes and loot placed for you, sky, weather, goal
  Things   what you place by hand: scenery, foes, people to talk to, pickups, chests, exits, lights, bases
  Scripts  Python that gives things their own behaviour, for example:

      from andopy_gui import maker

      class Shrine(maker.Prop):
          def use(self, by):                 # the player pressed USE beside it
              self.game.give(heal=50)
              self.say("You feel better.")

  and set a thing's script to "file.py:Shrine".

The view: drag to look around, two fingers to move and zoom, tap a thing to select it, drag it to move it.
Press Play to try your game at once; Stop (or Esc) comes back. Projects are kept in the workspace's games
folder (on a PC: ~/andopy_games; run `andopy maker`).
"""
from andopy_gui import maker

maker.edit()
