---
name: andopy-maker
summary: Andopy's game maker (andopy_gui.maker): 3D games as a folder with game.json (play mode, player, generated levels, placed things) and Python scripts that subclass maker.Prop, Npc, Enemy, Exit... Read before writing or changing a maker game's scripts or game.json, or when asked to make a game with the game maker.
---
# The game maker: `andopy_gui.maker`

A maker game is a folder: `game.json` (what the game is) and `scripts/*.py` (behaviour). The editor is
`game_maker.py` in the examples (on a PC: `andopy maker FOLDER`); `maker.play(folder)` plays a game, and
the editor's Export writes a standalone folder whose `main.py` does just that. Don't write a game loop,
camera, HUD or level loader: the maker has them. Write scripts and edit `game.json`.

```python
from andopy_gui.maker import project
p = project.new("games/mine", preset="crypt")     # presets: crypt, village, skirmish, contact (or None)
p = project.load("games/mine")
lv = p.levels[0]
p.add_entity(lv, "chest", (2, 0, 3), name="Old chest", gold=40, key="")
p.save()                                          # validates first (project.validate(data) lists problems)
```

The `contact` preset (First Contact, third person) is set on an alien world: its first level's
generator is `region/alien` (variant: the race, furrian, horror, cybernetic, robotic or humanoid; params
`era` tribal/modern/scifi/space, `world`, `size`), a chunk of that race's village built their way. Its
spots (`spot:temple:0`, `spot:trader:0`, `spot:resident:k`, `spot:guard:0`, also hall, market,
landmark, port) place the elder, trader and folk, whose models are `alien/species` refs
(`procibattle.alien.model_ref(sp, world, caste=...)`); the beasts are the world's hunters. To set it on
another world: `presets.contact(race="robotic", era="space", world=7)` gives the game.json dict.

## game.json

- `mode`: `"first_person"`, `"third_person"` or `"commander"` (top-down; you order units about).
- `player`: `{"model": {asset, variant, seed}, "health", "speed", "attack": {"kind": "bolt"|"melee",
  "damage", "rate", "range"}, "viewmodel"}`.
- `army` (commander mode): `[{"name", "model", "count", "health", "damage", "range", "speed", "cost"}]`.
- `levels`: played in order. Each level has:
  - `name`
  - `generator`: `{"asset", "variant", "seed", "params"}`, any level asset (`project.LEVEL_ASSETS`:
    dungeon/dungeon, castle/castle, tomb/tomb, walkable/mall, arena/interior, region/medieval,
    landing/site, ...). `params` are the asset's registry params.
  - `encounters`: `{"on", "level", "difficulty", "density"}`. Foes, loot, keys and locked doors are
    placed by procibattle.
  - `environment`: `{"sky", "weather", "dark"}`, each `"auto"` or a name.
  - `goal`: `"exit"`, `"objectives"`, `"all_foes"` or `"none"`.
  - `entities`: the things placed by hand.
- `scripts`: `["scripts/things.py", ...]`.
- `editor`: the editor's own settings, no effect on the game: `{"keep_height": false, "max_jump": 1.5}`
  (when on, dragging a thing never moves it more than max_jump metres up or down).

An entity has these fields:
- `id` (unique in its level), `name`, `kind`.
- `model`: `{asset, variant, seed}`, or None.
- `pos`: `[x, y, z]` in metres, y up.
- `yaw`: degrees about y; 0 faces +z.
- `scale`
- `props`: settings for its kind.
- `script`: `"file.py:Class"`, or empty.
- `anchor`: empty, `"start"`, `"far"`, `"centre"` or `"spot:<name>:<k>"`. With an anchor, `pos` is an offset
  from that point.

Positions are put on the nearest floor when the level is played.

Each kind has these props (`project.ENTITY_KINDS` has the defaults):
- `prop`: solid
- `enemy`: health, damage, speed, range, aggro, gold, boss
- `npc`: role, lines, generated, shop
- `pickup`: gold, heal, key, item
- `chest`: gold, key, items
- `exit`: to (`"next"`, `"win"` or a level name)
- `light`: color, range
- `base`: team, health, trains, every
- `unit`: team, health, damage, range, speed
- `start`

## Scripts

A thing whose script is `"things.py:Shrine"` is made with class `Shrine` from `scripts/things.py`.
Subclass the built-in kind and override hooks. Module-level functions are game hooks.

```python
from andopy_gui import maker

class Shrine(maker.Prop):
    def start(self):                  # once, when the level starts
        self.used = False
    def use(self, by):                # the player pressed USE (F) within self.reach (2.2 m)
        if not self.used:
            self.used = True
            self.game.give(heal=60)
            self.game.play("level_up")
            self.say("You feel better.")

class Gate(maker.Exit):
    def touched(self, by):            # something walked into it (within self.radius)
        if self.game.flags.get("lever"):
            super().touched(by)       # Exit: go to props["to"]
        else:
            self.say("It's shut.", every=3.0)

class Hermit(maker.Npc):
    def use(self, by):
        self.talk("Take this.", [("Thanks", lambda: self.game.give(gold=10)), ("No", None)])

def on_start(game): game.say("Find the lever.")
def on_level(game, level): ...        # each level (level.name, level.floor(pos), level.anchor("far"))
def on_update(game, dt): ...          # every frame
def on_won(game): ...
```

Behaviour hooks: `start()`, `update(dt)`, `use(by)`, `touched(by)`, `hurt(amount, by)`, `died()`. Their
fields are `game`, `id`, `name`, `kind`, `props` (a copy), `pos` (numpy), `yaw`, `health`, `alive`,
`visible`, `clip` and `team`. Their helpers are:
- `say(text, every=None)`
- `talk(text, options)`
- `remove()`
- `distance(other)`
- `face(point)`
- `walk_toward(point, speed, dt)`, which follows the floor and goes round walls.

`Enemy` adds `awake`, `wake()` and `strike(target)`.

`game` has these:
- `say(text)`
- `dialogue(who, text, options)`
- `give(gold=, heal=, key=, item=)`
- `spawn(kind, pos, name=, model=, **props)`, which returns the behaviour.
- `spawn_unit(army_name, team, near=None, count=1)`
- `drop_pickup(pos, **props)`
- `play(sound, volume, pitch, at=pos)`, with procibattle sounds such as coin, door_creak, sword_hit,
  level_up, explosion and amb_*.
- `effect(name, pos, size)`: explosion, smoke, sparks, fire, impact, dust, debris, splash.
- `exit_to(level_name or "next" or "win")`, `win(text)` and `lose(text)`.
- `flags`: a dict kept across levels, for quest state.
- `player`: health, max_health, gold, keys (a set), items, pos, yaw, alive.
- `entities`
- `level`, with floor, walk, path, anchor, can_stand, clear_line and bounds.
- `objectives`
- `time`
- `key_names`: `{key id: shown name}`.

Script errors don't stop the game. They are listed in a window, and in the editor's Scripts tab.
