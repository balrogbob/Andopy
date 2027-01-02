---
name: andopy-vr
summary: Virtual reality with andopy_gui.vr (OpenXR: Meta Quest on its own, SteamVR, Virtual Desktop) and hands, grabbing and throwing with andopy_gui.physics. Every gl.run game already works in a headset; read before making one feel at home there, adding things to pick up, levers or buttons, or exporting for a Quest.
---
# Games in a headset: `andopy_gui.vr` and `andopy_gui.physics`

Every game that runs with `gl.run()` works in a headset without a change:
- 2D games are on a big screen in front of the player, who points at it, or touches it. A grip moves the screen.
- A 3D game that looks through a `scene.Camera` is all round the player. Its HUD is on glasses that go with the head, a
  little low; in a cockpit ("riding") they stay on the glass before the seat. Its menus are on a screen that comes up
  when they're open. Menu + B puts it on the big screen, and back.
- The controllers are a gamepad to it (`andopy_gui.gamepad`): a game that knows gamepads knows them. Left hand: stick,
  X, Y, trigger (LT), grip (LB). Right hand: stick, A, B, trigger (RT), grip (RB). Menu is Start.

## Trying and starting
- On a PC: `andopy run --vr game.py`. `ANDOPY_VR=pretend` needs no headset and shows both eyes in the window.
- On a Quest: *Run in the headset* in Andopy's menu, or export with *For a VR headset* ticked.
- `print` can't be seen inside a headset. After an error the traceback is shown on a flat panel. For a headset write
  with `gl.run`, or `imgui`: a console or tkinter program somebody already has is only shown on a flat page that floats
  (a program that doesn't import `andopy_gui`), with a keyboard under it.

- `andopy hub --vr` (on a PC) is a house with a portal for every `.py` in the `vrworlds` folder. A program needs
  nothing special to be one: its docstring's first line, `"""Title: what it is."""`, is its sign. `gl.run()` makes
  it a place to visit; one that only prints has its words shown. Way back: Menu held, *Warp back to the hub*. Save in
  `stage.leaving` (a function) what mustn't be lost then.
- The hub's game room has arcade cabinets that run flat games by hand, with a real stick and buttons. A world of the
  player's own that uses `gl.run()` can be put on one too: the stick is a gamepad's left one, the buttons its A, B, X
  and Start, the screen 800 by 600. For a small game of that kind start from `andopy_gui.arcade`: its docstring shows how.
- A world that's walked about in should have a portal back too, by where the player starts: `andopy_gui.wayback`, below.

## Helping a 3D game along
```python
camera.kind = "inside"      # eyes of somebody on foot ("riding": a cockpit; "outside": looks on from afar)
camera.scale = 1.0          # the game's units in a metre of the player's
camera.hands = False        # the game draws arms of its own
camera.tall = 1.7           # how high the eyes are over the feet (1.6 unsaid): for the player's own body
ctl.update(playing=in_play)  # controls.Controls: False in menus, which come up on a screen of their own
```
The player's hands are dark gloves (or those they chose in the hub's mirror), or like the arms on the `fps/` model that a `Viewmodel` draws. To choose them:
`vr.stage(view).dress("skin", (0.5, 0.35, 0.25), sleeve=(0.1, 0.13, 0.24))`, also `"glove"`, `"suit"`, `"metal"`,
`"shell"`; or `dress(like=("skin_tan", "cloth_navy"))`.

A weapon drawn by `procgen.Viewmodel` is in the player's hand, and a long one can be held with both: a squeeze of the
other grip near its fore end, and it points from hand to hand (`stage.world.both`). A game that draws its own weapon
asks `stage.world.carry(1)` for where, and says where hands go on it with `stage.world.fits(hand, other)`.

It's worked out from the camera if you don't say. Turn with `camera` as ever: the head comes on top. Draw the world
once: the second eye is made from the same calls, so don't read pixels or make framebuffers per eye. Never tilt or
shake an `inside` camera, or take it from the player: that makes people sick.

**Sounds** played with `procgen.play(name, at=pos, camera=cam)` come from where they are, and stay there as the head
turns. Give `at` to everything that happens somewhere, and footsteps and engines to what moves (`ears.Steps`,
`ears.Hums`: see andopy-procgen): in a headset that's how you know what's behind you.

## Marks over things: reticles, name tags, target boxes
The HUD is only the middle of what a player sees, and not in the middle of it. So never put a crosshair at `w / 2,
h / 2`, nor cut marks off at the frame's edges. The same code does for a flat screen:
```python
cx, cy = scene.middle(w, h)                      # straight ahead, for a crosshair
S = scene.sights(f, camera.fov)                  # where marks may go: the frame, or all that a headset shows
at = procgen.project(camera, f, point)           # these two, and hud.marker(), know about it already
x, y, ahead = S.spot(v)                          # or from a view-space point (+X right, -Z ahead)
if S.seen(x, y, ahead): mark(x, y)               # S.per: pixels to a unit of the tangent, for a box's size
else: x, y, dx, dy = S.pin(x, y); arrow(x, y, dx, dy)      # out of sight: at the side, and which way
```
Draw them with ImGui's background or foreground draw list. Words and bars stay in the frame as they are.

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

### Taking things from afar: `andopy_gui.afar`
Point, squeeze the grip, and it flies to the hand; doors, drawers and levers (`andopy_gui.leaves`) go as the hand does,
from across the room. It's a great help to whoever can't reach or bend. What's really at the hand still comes first.
```python
world.afar = 5.0                       # metres: this game supports it (None, as it is to begin with: it doesn't)
body.carry = False                     # not this one, by hand or from afar
afar.starts = True                     # the game's about it: on from the start
```
Where it's supported the player finds a tick for it among the headset's options (`vr.likes()`), kept for each game: off
to begin with. Whoever hosts a game has it, and ticks whether guests may (`room.let("afar", True)` in `andopy_gui.net`).
For things that aren't in a `physics.World`: `far = stage.afar.reach(5.0)` and
`stage.afar.seek(hand, W, far, [(thing, place, size), ...])` give what a hand points at, `(thing, place)`, and show it.
The example `feathermoor.py` is all about it, and does the same with a look and a button on a flat screen.

### Touching people and creatures: `andopy_gui.handson`
The same sort of choice for the player ("Touch and take hold of people and creatures"), with the same rules for hosts.
The game says who's about, each frame, and what comes of it:
```python
hands = handson.Hands()
if handson.allowed():                                    # (it says that this game supports it, too)
    for e in hands.step(stage, W, [handson.Being(who, foot, a, b, radius)], dt):
        e.kind, e.who, e.side, e.place, e.speed          # "touch", "take", "let" (speed: for a throw)
    hands.foot(side)                                     # where the feet of whoever a hand holds would be now
    hands.drop(who)                                      # they've pulled loose
```
`W` goes from the seat to the places' axes; a `Being` is `radius` thick round the line from `a` to `b`. With `grab=False`
they're only touched: always so for children. `procibattle.touching` has rules for what they make of it, in towns, rooms
and fights; the space game has all of it (`Voyage.takes_hold = False` for a game that would rather not).

A first-person game with an `afoot.Feet` needn't work out the rest: a `Folk` knows how long they're held, pulls them
along, and carries and throws what's small:
```python
folk = handson.Folk(view, feet)                          # folk.close() on a new level
near = [handson.around(foe, foe.pos, foe.yaw, (wide, high, long), light=small, bites=small) for foe in ...]
for e in folk.step(dt, eye, near):                       # before feet.step(); folk.after() follows it
    e.kind                                               # also "tap" (USE), "loose", "bite" and "lands"
if folk.how(foe):                                        # "carry", "limb", "flies": skip its own mind this frame
    foe.pos = folk.place(foe, foe.pos, dt, push_out)     # push_out(p): p, out of the walls
```
`light` ones are picked up; `grab=False` is for bosses, giants and children. For creatures with physics of their own,
`folk.pull(who, pos)`, `folk.to(who)` and `folk.thrown(who)` give speeds and places (see `voxel_survival.py`).

## Wheels, sticks and levers to hold
```python
got = cab.by_hand(view)                # procgen.Cockpit, in the seat: {"steer": 0.4}, only what's held; {} otherwise
steer = got.get("steer", steer)
k = mech_cab.mech_sticks(view, t)      # a mech's two sticks, or None without a headset (andopy_gui.holds.MechSticks):
if k: ...                              # k.walk, k.turn, k.yaw, k.nod, k.side, k.pulls, k.weapon, k.mark, k.both
```
Call it every frame, before the seat's `draw`; the cab then moves its own wheel and shows the player's own hands. For
a cab of the game's own, `andopy_gui.holds` has the parts:
```python
from andopy_gui.holds import Holds, Wheel, Stick, Lever      # and Yoke, a plane's
from andopy_gui.scene import translate                       # places: metres from the eye, +X LEFT, +Y up, +Z ahead
holds = Holds([Wheel("steer", translate(0, -0.33, 0.45), 0.18), Lever("gear", translate(-0.3, -0.7, 0.4), 0.15)])
holds.keep(view)                       # each frame they're in the seat
holds.values                           # {"steer": 0.4}: right and ahead are positive
```
The grip takes hold. Meanwhile that hand's trigger and buttons are still the gamepad's; with `holds.quiet = "held"`
they aren't, and the game reads them itself: `[h.trigger for h in holds.of("steer")]`. A stick pressed in is a button
that needs no hand off the wheel (`"stick" in h.held`; `ls` and `rs` of the gamepad): a race car's handbrake, say.

Mechs, in every game with one: the left stick walks and turns all of it, the right one turns and tilts the body while
the legs go straight on. A trigger fires its own side; the first buttons step aside, and both at once are jump jets or
the mech's big weapon; the second ones choose weapons (right) and the next target (left); a stick pressed in
is `k.middle` (right: straight ahead again) or `k.cool` (left: coolant, a scan).

## A game made for headsets
```python
stage = vr.start(view)                 # None, with the reason in vr.why, if there's no headset
stage.scene = draw_world               # draw_world(eye) for each eye: eye.projection(near, far) @ eye.view
stage.panels = [vr.Panel(area=(0, 0, 640, 480), at=vr.place((0.4, -0.3, -0.6), tilt=-30), wide=0.4)]
hand = stage.hands[1]                  # 0 left, 1 right: hand.grip.p, hand.aim.ahead, hand.trigger, hand.held,
hand.busy = True                       # hand.pressed, hand.stick; busy: its trigger and grip are no gamepad's this frame
hand.buzz(0.5, 0.03)
```
`draw(frame)` still runs once a frame, for what's flat; a `Panel` shows a part of that anywhere: a screen in a cockpit
that a finger works, a floating window. Places are in metres from the player's head at rest: x right, y up, z back.
Wheels, throttles, sticks, buttons, dials, switches and screens to build with: `procibattle.hifi.controls`.

## Speed on a Quest
It has 14 ms for a frame, both eyes. A frame's Python work is what's scarce there: draw much in
few calls (andopy-gl and andopy-procgen say how), keep textures small, and leave out full-screen effects. If its GPU is late, Andopy draws
the eyes less sharp by itself (`stage.sharp`, 0.6 to 1). A game that leaves out what isn't in
its camera's view (`procgen` does) leaves out what neither eye sees, and the lens's corners aren't painted at all. `stage.samples = 2` before the first frame halves smoothing.

## Jumping and climbing: `andopy_gui.afoot`

A game seen from the player's own eyes gets a jump, and climbing by hand in a headset, from one `Feet`. A squeezed grip
holds on to whatever fingers could close over in the level (edges, ledges, rungs, beams, blocks' corners; not flat
walls), and then the hand stays and the player moves.

```python
from andopy_gui import afoot
feet = afoot.Feet(view, lambda: [level_model])   # what's to climb: models, or (corners, triangles), or a voxel World
feet.reset()                                     # whenever there's another level

def floor(p):                                    # how high the game's own floor is there, or None where it has none
    return 0.0 if walkable(p) else None

at = feet.step(dt, pos, ahead, want, ctl.jump(jump_btn), floor)      # each frame; want: the velocity you'd walk at
if at is not None:
    pos = at                                     # climbing, or off the game's floor: it's this that moves you
else:
    pos = walk(pos, want * dt)                   # as always
eye = pos + (0, 1.6 + feet.lift, 0)
```

`feet.jumped` and `feet.landed` (how hard) are for sounds, `feet.held` says the hands are busy holding on. `hops=False`
leaves jumping to a game that has it. With a `physics.World` of your own that has the hands in it already, use
`afoot.Climber(world, floor)` instead, before `world.step()`. Game Maker's first-person levels have all of it.

`feet.way` is the portal back to the hub. It stands behind where the player first steps after `feet.reset()`, wherever
`floor(p)` says there's room, and does nothing unless the hub opened the program. Only drawing it is left to the game:

```python
feet.way.draw(cam, f, lights)                    # with the world, BEFORE anything held in the hands; lights: procgen's,
                                                 # or 0..1 for how light it is
feet.way.at(pos, ahead, wayback.clear(push_out)) # after reset(), if floor() doesn't know of props that are in the way
```
`wayback.land(view, "fun", who, save)` leaves for the hub too, but into its fun hall, as somebody else if `who` is given
(`{"people", "parts", "role", "looks"}`, as the mirror has them); it does nothing but leave when there's no hub.

Without `Feet` (third person, say): `way = wayback.Way(view, save=save_game)`; `way.at(pos, ahead, floor, aside=True)`
when a level starts, `way.step(pos, ahead)` each frame, and `way.draw(cam, f, lights, first=False)`.

A cliff to climb, with holds, ledges and a bell: Game Maker's mode `"climb"` (andopy-maker), on `procibattle.crag`.
Endless rooms with handles, wheels, ladders and water to swim in: its mode `"backrooms"` (`maker/backrooms_hands.py`).

### Going where they point

A player may choose to get about by pointing (`vr.keep(blink=True)`, or `vr.likes()`); it's nothing you have to do
anything for (`andopy_gui.blink`): the game gets a left stick that walks to the spot, and the eyes are shown further on
a few times a second. A game that draws its world round the camera has to say where that is (`camera.at`, and `camera.axes` if it's a place that turns), and one
where the stick isn't for walking for a while (afloat, say) says `camera.blinks = False`.

### A hand that stays shut

A player who can't keep squeezing may choose that a hand keeps what it's taken till the next squeeze (`vr.keep(clasp=True)`,
or `vr.likes()`): `"grip"` then stays in `hand.held`. It's known by what a game says anyway while something's held:
`hand.keeps = True` each frame (`physics.World` and the rest do), or `hand.clasps = True` for what isn't carried.

### Something to type

Nothing to do: while any Dear ImGui text field (`imgui.input_text`) is being written in, a keyboard is up in front of
the player (`andopy_gui.typist`, `stage.board`), and what's typed on it goes into the field. A world with a keyboard of
its own calls `stage.board.rest()` each frame.

### Sharp words

If the player likes it so, the big panel (`stage.big`, `stage.menu` or `stage.glasses`, whichever is up) is shown by the
headset itself: it goes behind the eyes' pictures, which have a hole there (alpha 0). So what you draw in an eye after
the panels (`stage.after`) has to leave an alpha of 1 where it's solid.

### Swimming, and no weight at all

Arms that pull through water carry the player, on top of what the stick does:

```python
strokes = afoot.Strokes()
turn = stage.world.origin[:3, :3]
look = -(turn @ stage.head.R)[:, 2]
v = strokes.step(dt, stage.hands, turn, look, lambda q: eye[1] + q[1] < sea)   # m/s; q: a hand, from the eyes
if strokes.pulled: sound("swim_stroke", 0.4)
```

Where nothing weighs anything, make the `physics.World` with gravity `(0, 0, 0)` and the climber with
`afoot.Climber(world, tall=1.6, gravity=0)`: it moves the player all the time, in a headset or not (`step` always
gives a place). `want` is then the push of little jets (up and down too), `ahead` the way they look, and `jump` a kick
off from what's near. A Game Maker first-person level does all this with `environment["gravity"] = "none"`.

## Crouching and leaning: `andopy_gui.posture`
The view goes down and round corners by itself, and `afoot.Feet` is as low as the player. Leave the camera and the
player's place where they are, for somebody standing up; what's left is your rules:
```python
from andopy_gui import posture
eye = pos + (0, EYE, 0) + posture.head(view)     # where they really look from: for what sees them, and for their shots
if dist < 12 * posture.quiet(view) and clear(foe, eye):  # half as far while they crouch
    notice()
tall = 1.8 - posture.low(view)                   # what can hit them, and what they fit under
if roof_too_low:
    posture.hold(view, 0.8)                      # each frame there's no room to stand: at least so far down (metres)
```
All of it is 0 (`quiet`: 1) in a cockpit and seen from outside. On a flat screen the same rules go for a crouch by key
(Ctrl held, or Z to go down and to get up), in a game that asks for one each frame:
```python
speed *= posture.keys(view, ctl, dt)             # ctl: its controls.Controls; can=False: nothing to crouch for just now
                                                 # tap=crouch_btn.pressed: a touch screen's own button for it
camera.position = pos + (0, EYE - posture.sink(view), 0)     # lower: 0 in a headset, where the view goes down by itself
```
A player who sits (`vr.keep(seated=True)`, or the headset's options) has a standing player's eyes, and crouches
by pulling the right stick down: don't use that stick's up and down for something else in first person.

## Weapons worked by hand: `andopy_gui.handling`

For a `procgen.Viewmodel` of `fps/gun`, `fps/gear` or `fps/bow`: slides, handles and pumps to pull, bows to draw. Scopes
work without any of it.

```python
w = handling.of(view)                      # None: no headset, or the player would rather not
if w is not None:
    w.hold(hands, shots)                   # each frame: the Viewmodel, and the shots in it
    w.tell(say)                            # say("Pull its slide back"), the first few times
if w is not None and w.bow:
    if w.loosed:                           # how far it was drawn, up to 1, in the frame it's let go of
        shoot(speed * w.loosed)
elif trigger and (w is None or w.ready()):
    shoot(w.sighted if w else None)        # where a scope's line begins, if one's looked through; else None
    if w is not None:
        w.fired()
```

After a clip (`belt`'s "load") call `w.load()`; when a button has reloaded it, `w.load(True)`. Don't reload by yourself
when it's empty if `w.manual`: that's the player's to do.

## Swings, blocks and parries: `andopy_gui.blows`

```python
b = blows.of(view)                         # None: no headset, or the player would rather press a button
if b is not None and melee:
    b.hold(hands, rate=1.6)                # each frame: the Viewmodel; weight= if it isn't one it knows
    for foe, place, power in b.hits((f, f.pos, 0.35, 1.8) for f in foes):    # how wide and tall each is
        foe.hp -= damage * power           # 0.06 (tapping away) to 1.5 (as fast as it goes)
what = b.guard(foe.pos + (0, 1.2, 0))      # as their blow lands: "parry", "block" or None
hp -= damage * blows.LEFT[what]            # and after a parry, have the foe reel for blows.REELS seconds
dug = b.digs(solid)                        # the ground or wall it was swung into: (place, way, power), or None
what = b.stops(was, now)                   # each shot of theirs, each frame: where it was and is. "parry": send it back
```

Give the player half a second between the start of a foe's swing and its landing. The trigger stays the game's own blow.

Shots that land the moment they're fired can't be met: have them fly while `blows.of(view)` has a blade to meet them
with. The space game's rules do it with `land.ward` (`procibattle.warding`), which can be mixed into other rules.

## The player's own body: `andopy_gui.body`

Nothing to do for it: seen from the inside, looking down shows the player's own chest, arms (to their hands, or to the
weapon) and legs, which walk as `camera.position` moves. It's who they are in the hub, with a game's own hands and
sleeves if it has any (`Viewmodel`, `Stage.dress()`). What a game may say, on its `scene.Camera`:

```python
camera.tall = 1.7           # eyes over feet, standing
camera.sits = True          # on a chair
camera.sunk = 0.5           # the game has lowered the eyes by itself (a crouch of its own)
camera.at = x, y, z         # where they really are, if the world's drawn round a camera that stays at 0, 0, 0
camera.body = False         # none here
```

## Holsters and a belt: `andopy_gui.belt`

```python
from andopy_gui import belt
b = belt.of(view)                                # None without a headset, or on its big screen
if b is not None:                                # each frame the player's on their feet
    b.wear(hip_right=belt.Item("pistol", "Pistol", "gun"), pouch_1=belt.Item("medkit", "3 medkits", "use"),
           pouch_2=belt.Item("grenade", "2 grenades", "throw"), pouch_3=belt.Item("clip", "Reload", "load"))
    for e in b.events:
        if e[0] == "use": heal()                 # brought to the chest, or the trigger pulled
        elif e[0] == "throw": throw(e[4], e[5])  # from where, how fast
        elif e[0] == "load": reload()            # brought to the weapon in the other hand
        elif e[0] == "draw": arm(e[3].key)       # changes places with what was in the hand
    b.draw(r, model)                             # with the world: model(item) is a procgen.Static, or None
```
Places: `hip_right`, `hip_left`, `shoulder_right`, `shoulder_left`, `pouch_1` to `pouch_4` (left to right). Wear only
what there is: an item with none left isn't worn. `belt.Holsters` keeps which weapon is where. In Game Maker's
first-person levels the player's weapons are worn already, and a clip.

## On the wrist: `andopy_gui.wrist`

A display on the back of the player's arm (the left one, or as they've chosen in the headset's options, or none). It
lights up as they look at it:
```python
from andopy_gui import hud, imgui, wrist, wristmenu
w = wrist.of(view)                               # always there; without a headset the display isn't drawn
w.show(bars=[("Health", 0.6, (210, 60, 50))], lines=["Find the lift"],
       map=lambda dl, box: hud.radar(...))       # each frame there's something to show; box: (x0, y0, x1, y1)
w.say("The door's open")                         # a message there for a while
```
Drawn by `imgui.Renderer.render()`, so nothing more's needed. A **menu** is up to the game. Touch the display (or point
and pull the trigger, or hold Menu and press X or Y) and it opens over the arm, for the other hand to work; a grip takes
hold of it and leaves it in the air, and lowering the arm puts it away. On a screen `w.toggle()` opens it as a window.
```python
w.menu = wristmenu.Menu(open("wrist.menu").read(), title="Things",
                        does={"use": self.use, "save": self.save}, values=self.settings,
                        fills={"bag": lambda: [(i.name, lambda i=i: self.use(i)) for i in self.bag]})
```
The text is one line for each thing, and what's further in is a page:
```
# A note
Gold: {gold}
Bag:
    <- bag
    Drink a potion -> use potion
Options:
    Torch = torch
    Loudness = volume 0 to 10
    Pace = pace slow / normal / fast
Save the game -> save
```
`Words -> name more` calls `does["name"]("more")`; `= name` is a switch, `= name 0 to 10 by 2` a slider and
`= name a / b` a choice, on `values` (a dictionary, or any object's attributes); `<- name` is filled by the program with
`(words, function or None)` rows; `{name}` in words shows a value. `wristmenu.problems(text)` lists what can't be read,
`menu.missing()` what the program hasn't got, and `python -m andopy_gui.wristmenu FILE` edits one with buttons instead
of signs. Keep the menu something easy to reach, not the only way to a thing: hands and holsters come first.

## Doors, drawers and levers in a room: `andopy_gui.leaves`

```python
from andopy_gui.leaves import Leaves
leaves = Leaves(world)                           # one for a physics.World
door = leaves.add(boxes, base, "door", (0, 1, 0), (0.0, 1.6))              # shapes, where it is shut (4x4), axis, ends
drawer = leaves.add(boxes, base, "drawer", (0, 0, 1), (0.0, 0.4), slide=True)
leaves.step(dt); world.step(dt, eye); leaves.after()                       # each frame, in this order
draw(door_model, door.matrix)                    # door.share: 0 shut, 1 open; door.set(1.0); door.locked = True
```
Kinds: `door`, `lid`, `drawer`, `lever`. The grip takes hold, an open hand pushes, a shove swings on. What's loose in a
drawer goes along with it. In Game Maker's levels doors and furniture have this already.
