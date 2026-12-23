"""Ironvale Watch: command a titan, a walking fortress a hundred and forty metres tall. Start on its bridge
beside the command chair. Walk the decks and talk to the crew, and ride the turbolift between the bridge,
the war room, weapons control, the mess hall, the crew quarters, the medbay, the head and engineering.
Sit in the chair (F) to take the controls: the titan strides across the hills, seen from behind or from
its own bridge window, while walkers come over the ridges in waves. Get up (F) to stand on the bridge again.

Keys aboard: WASD walk, mouse look, F use (the lift's panel, the chair, the crew), Esc pause.
At the controls: W/S walk, A/D turn, Space fire, V chase or bridge view, F get up.
On a phone: the stick walks, USE uses; at the controls FIRE, VIEW and STAND.

The runtime is andopy_gui.maker.titan_play; the decks are procibattle's walkable/titan kit.
"""
from andopy_gui import gl, imgui
from andopy_gui.maker import titan_play

view = gl.window("Ironvale Watch")
ui = imgui.Renderer(view)
game = titan_play.Command(view, ui, titan="warden", seed=7)
gl.run(view, game.frame)
