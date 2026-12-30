"""What earlier wanderers wrote down and left lying about. Every one is made up, and so is everybody who signs one.

    text(level, which)      # one of the level's own notes, or of those that can lie anywhere
"""

ANYWHERE = (
    "If you're reading this, sit down for a minute. Drink something. You've got longer than you think.  - Odile",
    "Rule one: don't run unless you have to. Rule two: when you have to, run.",
    "I drew a map. When I came back the map was right and the rooms were wrong.  - T. Marrable",
    "Marks on the wall in thick black are mine. The thin ones aren't. I don't know whose they are.  - Wen",
    "Went to sleep by the pillar. Woke by the same pillar. Different room.",
    "The brass thing with the blue weight keeps a place where it is. If you find one, don't let go of it.  - Prosper",
    "Things change when nobody's looking, and never while you are. So look.",
    "Throw something. They go to the noise. Then go the other way.  - Ines K.",
    "Day 4, or day 40. My watch agrees with both.",
    "You can hide in the lockers. Hold your breath anyway.",
    "They don't know where you are. They only know what you sound like.  - Bertil",
    "Torch batteries last if you let your eyes get used to it. I know. I know. Try, though.",
    "I counted my steps out and I counted them back. There were more going back.",
    "Someone has been watering a plant here. There isn't a plant.",
)

LEVEL = {
    "yellow": (
        "It hums. Listen for the hum that's out of tune, and don't walk towards it.  - Odile",
        "There's a piece of wall that doesn't quite join the floor. I leaned on it. Don't be afraid of it.",
        "I thought it was a folding screen. Then I remembered I'd walked past it twice.  - Wen",
        "Four hundred and six rooms and not one chair. Then I saw where the chair legs went.",
        "The carpet's damp all the way through. I've stopped asking with what.",
    ),
    "garage": (
        "When the lamps go, stop. Count to sixty. It can't see much better than you can.  - Ines K.",
        "It's got wheels, whatever it is. You'll hear them. One squeaks.",
        "No cars. No ramps. Nobody ever painted a number on a bay.  - Bertil",
        "Puddles are loud. Walk round them.",
        "The heap of tarpaulin by the pillar wasn't there when I sat down to write thi",
    ),
    "tunnels": (
        "Turn three wheels and the pressure's enough for the hatch. I got two.  - Prosper",
        "Three knocks and then one more. Don't knock back.",
        "Steam goes away if you shut the wheel nearest it. Otherwise find another way round.",
        "It listens through the pipes. Don't touch the pipes.  - Halloran",
        "Warm in here. That's the best I can say.",
    ),
    "bricks": (
        "Three big switches, then the lift. The lamp over the lift door tells you.  - T. Marrable",
        "It has a lamp for a head. If you can see the light on the wall, it can't see you yet. Move.",
        "Every gate has a key somewhere. It has the others.  - Wen",
        "It locked the gate behind me, very politely.",
        "I polished one brick so I'd know it again. Now they're all polished.",
    ),
    "offices": (
        "I looked out of the window. Don't look for long. It starts to look like weather.  - Halloran",
        "Third drawer down: batteries. Second drawer down: my handwriting. I've never been here.",
        "If you can hear typing, somebody's working late. Let them.  - Ines K.",
        "Minutes of the last meeting: nobody present. Nobody absent. Agreed to meet again.",
        "The chair was facing the desk. Now it's facing me.",
    ),
    "hotel": (
        "Ring the bell at the desk. Then don't be at the desk.  - Prosper",
        "Room 412 is next to room 187, across from room 412.",
        "He'll carry your bags whether you've got any or not. Stay off the carpet if you hear the wheel.  - Odile",
        "The bed was turned down and there was a mint on the pillow. I did not eat the mint.",
        "I've had the same tune in my head for a week. I think it's in the floor.",
    ),
    "pools": (
        "The water's clean. I drank it, I swam in it, I slept beside it. I'd have stayed.  - Bertil",
        "Where it's dark at the bottom, go round.",
        "Someone left a radio. It isn't plugged into anything, and it was warm.",
        "The sun comes in at the round window at any time of day. I waited. It doesn't move.  - Odile",
    ),
    "playrooms": (
        "I could hear a party. I've been following it for hours.  - Wen",
        "Look for the slide with a light in it. The others go up.",
        "Don't lie down in them. It's comfortable, that's the trouble.",
    ),
}


def text(level, which=0):
    """See the module's doc: the same number always gives the same note."""
    own = LEVEL.get(level, ())
    if own and which % 3:
        return own[which // 3 % len(own)]
    return ANYWHERE[which // 3 % len(ANYWHERE)]
