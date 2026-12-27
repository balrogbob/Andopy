---
name: andopy-vr
summary: Virtual reality with andopy_gui.vr (OpenXR: Meta Quest on its own, SteamVR, Virtual Desktop) and hands, grabbing and throwing with andopy_gui.physics. Every gl.run game already works in a headset; read before making one feel at home there, adding things to pick up, levers or buttons, or exporting for a Quest.
---
# Games in a headset: `andopy_gui.vr` and `andopy_gui.physics`

Every game that runs with `gl.run()` works in a headset without a change:
- 2D games are on a big screen in front of the player, who points at it, or touches it. A grip moves the screen.
- A 3D game that looks through a `scene.Camera` is all round the player. Its HUD is on glasses, and its menus are on
  a screen that comes up when they're open. Menu + B puts it on the big screen, and back.
- The controllers are a gamepad to it (`andopy_gui.gamepad`): a game that knows gamepads knows them. Left hand: stick,
  X, Y, trigger (LT), grip (LB). Right hand: stick, A, B, trigger (RT), grip (RB). Menu is Start.

## Trying and starting
- On a PC: `andopy run --vr game.py`. `ANDOPY_VR=pretend` needs no headset and shows both eyes in the window.
- On a Quest: *Run in the headset* in Andopy's menu, or export with *For a VR headset* ticked.
- `print` can't be seen inside a headset. After an error the traceback is shown on a flat panel. tkinter windows and
  console programs can't be shown in there: use `gl.run`, or `imgui`.

## Helping a 3D game along
```python
camera.kind = "inside"      # eyes of somebody on foot ("riding": a cockpit; "outside": looks on from afar)
camera.scale = 1.0          # the game's units in a metre of the player's
camera.hands = False        # the game draws arms of its own
ctl.update(playing=in_play)  # controls.Controls: False in menus, which come up on a screen of their own
```
It's worked out from the camera if you don't say. Turn with `camera` as ever: the head comes on top. Draw the world
once: the second eye is made from the same calls, so don't read pixels or make framebuffers per eye. Never tilt or
shake an `inside` camera, or take it from the player: that makes people sick.

## Things to pick up, throw, push and turn
```python
from andopy_gui import physics as P
world = P.World(view=view)                       # view: in a headset, both hands are in it, with nothing more to do
world.fixed(P.Floor())
mug = world.free(P.fit(mesh.pos, mesh.idx), at=(0, 1.3, 0), mass=0.3)
switch = world.hinge(None, lever, at=p, axis=(1, 0, 0), ends=(-0.5, 0.5), snap=True)   # a wall switch
world.step(f.dt)                                 # every frame
draw(mesh, mug.matrix)
if switch.value > 0: lights_on()
for hit in world.hits: hurt(hit.b, hit.harm)     # thrown things do harm by weight and speed
```
The grip button takes hold and lets go (or throws). Touching only pushes: buttons and switches work with a finger,
while dials, levers and things to carry want the grip. Without a headset, use a `P.Grip` for picking things up.

## A game made for headsets
```python
stage = vr.start(view)                 # None, with the reason in vr.why, if there's no headset
stage.scene = draw_world               # draw_world(eye) for each eye: eye.projection(near, far) @ eye.view
stage.panels = [vr.Panel(area=(0, 0, 640, 480), at=vr.place((0.4, -0.3, -0.6), tilt=-30), wide=0.4)]
hand = stage.hands[1]                  # 0 left, 1 right: hand.grip.p, hand.aim.ahead, hand.trigger, hand.held,
hand.busy = True                       # hand.pressed, hand.stick; busy: no gamepad buttons from it this frame
hand.buzz(0.5, 0.03)
```
`draw(frame)` still runs once a frame, for what's flat; a `Panel` shows a part of that anywhere: a screen in a cockpit
that a finger works, a floating window. Places are in metres from the player's head at rest: x right, y up, z back.
Wheels, throttles, sticks, buttons, dials, switches and screens to build with: `procibattle.hifi.controls`.

## Speed on a Quest
It has 14 ms for a frame, both eyes. A frame's Python work is what's scarce there: draw much in
few calls (andopy-gl and andopy-procgen say how), keep textures small, and leave out full-screen effects. If its GPU is late, Andopy draws
the eyes less sharp by itself (`stage.sharp`, 0.6 to 1). `stage.samples = 2` before the first frame halves smoothing.
