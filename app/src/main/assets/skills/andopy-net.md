---
name: andopy-net
summary: Multiplayer games in Andopy with the built-in andopy_gui.net: rooms on the same Wi-Fi or over the internet through a small relay server, a ready-made lobby window, reconnection, a shared clock, and the patterns for turn-based and real-time games. Also several gamepads and split screen on one device. Read before making any game for more than one player.
---
# Playing together: `andopy_gui.net`

Built in (no install), standard library only, the same on Android and PC. One program hosts a room and is its referee;
up to `seats` people are in it. All the networking is on a thread of its own: nothing here waits.

```python
from andopy_gui import net

lobby = net.Lobby("mygame/1", "My Game", seats=4, options=choose)   # "mygame/1": change it when messages change
def draw(f):
    ...
    ui.new_frame(f)
    if state == "lobby":
        got = lobby.draw(f)              # name, games found, address, relay and codes, who's in, Start
        if got == "start":               # only the host gets this
            lobby.room.lock()            # no newcomers now
            deal = {"seed": 7, "order": list(lobby.room.people)}
            lobby.room.send(deal)
            begin(deal)
        elif got == "back":
            state = "title"
    ui.render()
    if lobby.room:
        for what, who, msg in lobby.room.events():      # every frame, in every state
            hear(what, who, msg)
```

`choose(room)` draws what the host may set (check `room.hosting`; guests may see it, not change it). Without the
window: `net.host(game, name, seats)`, `net.join(game, name, "192.168.1.20")`, `net.Finder(game).look()`.

- `room.send(msg)` to everybody else, `to=0` to the host, `to=n` to person n. JSON only, at most 256 KB. Lists come
  back for tuples, and dictionary keys are strings. You don't hear yourself: do your own part too.
- `room.send(msg, key="at")`: a newer one replaces an older one still waiting. For positions, 10 to 20 times a second.
- Events: `"msg"`, `"came"`, `"back"`, `"away"`, `"left"`, `"closed"` (then `room.why`). `room.people[who].name`.
- `room.me` (0 is the host), `room.hosting`, `room.state`, `room.now()` (one clock for everybody), `room.close()`.

Games made with `andopy_gui.maker` have all this already: read "Playing with friends" in the andopy-maker guide.

## Never trust a message

Anything can come from somebody else's program. Check the type, the range, and whose turn it is, in a `try` that drops
nonsense (`KeyError, TypeError, ValueError, IndexError, AttributeError`). Never `eval` or unpickle one, and never use one
as a file name. Seeds, sizes and counts need limits too: a "level of 10**9 rooms" hangs the program that builds it.

## Turn by turn

Everybody has the whole game and applies the same moves in the same order. A guest asks the host; the host checks the
move against the rules, plays it and tells everybody; guests play only what the host says. Number the moves
(`{"move": m, "n": len(history)}`), so that a late or doubled one is dropped. On `"came"` and `"back"` the host sends the
start and all the moves so far. `examples/parlour.py` does this in its class `Shared`; `andopy_gui.maker.together.Party`
does it for any game (`examples/harrowfen_banner.py`: `Party(self, None, 2, room=("name/1", "Title"))`).

Where physics decides (golf), don't rely on two machines getting the same floating-point result: send the shot so all see
it, then the shooter's own result, and settle on that (`Company` in `examples/larkmoor_links.py`).

## Live

Each program moves its own player at once and sends its state about 15 times a second with a key; the others move
it on from the last word (position plus velocity times its age) and ease towards that. The host moves whatever
no person plays. Start on a time, not on a message: the host sends `{"start": room.now() + 0.5}`. Send states
("laps: 2"), not changes ("another lap"), so that a lost connection does no harm. For cars this is ready-made:
`procibattle.racetrack.FarRacer` and `take_over` (`Paddock` in `examples/apexridge_racing.py`).

Somebody in a headset has a head and hands to show, and `andopy_gui.presence` shows them: `presence.tell(stage, feet)`
is a short list to send with the rest (None without a headset), and at the other end a `presence.Seen()` for each
friend takes it (`heard(row)`, which raises ValueError for nonsense, and `step(dt)` each frame) and `presence.pose(rig,
clip, t, seen)` gives a figure's parts for `rig.draw(r, m, placed=...)`, arms, head and bent knees and all.
`andopy_gui/maker/company.py` does it so.

A world that belongs to the host, where friends come and go: the host has the real one and sends what has changed (a
few cells five times a second, not the whole field); a guest has a copy that only shows it, moves its own machine at
once and asks for everything else (`andopy_gui/maker/farm_together.py`, for `examples/bramblecombe_farm.py`). When the
host puts somebody somewhere, count it: what they sent before that is out of date.

While others play on there is no pause: open the menu over the running game. When somebody has `"left"`, let a computer
player take their place, or end the game kindly.

A battle of hundreds (`andopy_gui/maker/war_match.py`, for `examples/skarnfall.py`) sends no states at all: everybody runs
the same rules, which use only seeded random numbers and `+ - * /` and `sqrt`, and the host puts all commands in one row
with a word to go on every fifth of a second. Each compares a number for the whole battle now and then, and one whose
battle has gone another way is sent the host's.

## The internet

`andopy_gui/relay.py` is a server in one file that needs only Python: `andopy relay --password "..."` on a PC, or
`python relay.py --password "..."` anywhere. It listens on TCP 47610, which others must be able to reach. Players type its
address and password, and find each other by a room's code. `--cert` and `--key` encrypt it (then `tls://` before the
address); without them say so, and never send anything private.

## Opened from the VR hub, with friends there

`andopy_gui.friends` brings friends from the hub into one game by itself: the host's `Lobby` opens a room, and a
guest's goes into it. All a game does is go to its lobby when it's asked to:

```python
if lobby.room is None and state != "lobby" and friends.wanted(lobby, playing=state == "play"):
    save()                               # a guest's own game is left for the host's, a few seconds after they're told
    state = "lobby"
```

It's False in a game that wasn't opened so. `friends.here()` has the names of those in this world, and
`friends.say("Over here")` is heard by all of them, whatever they're playing; words are shown over your game by themselves.

## One device

Turns need nothing special. For two at once, `gamepad.every(view)` gives a `State` for each gamepad
(`s.stick("l")`, `s.axes["rt"]`, `s.buttons`), always in the same order; let two sides of a keyboard do as well.
`scene.Pane(f, x, y, w, h)` is a part of the frame to draw in:

```python
for cam, x in zip(cams, (0, f.width / 2)):
    with scene.Pane(f, x, 0, f.width / 2, f.height) as pane:
        scene.clear(sky)
        r.begin(cam, pane)
        ...
        r.end()
```
