"""The people worth knowing in a cyber city, and what comes of knowing them: for procibattle.citywork.

    TALES["dispatch"]        # .door (where they're to be found), .role, .hello, .perk, .then (whom they know),
    .chapters Chapter(title, text, legs, pay, after)

`text` is what they ask, `after` what they say when it's done. A leg is what's to be done next, in words of its own:

    ("go", where, words)                  be there                  ("meet", where, who, words, what they say)
    ("take", where, words, guards)        fetch something           ("clear", where, words, how many)
    ("car", where, words, kind)           get into a certain car    ("bring", where, words)    leave it there
    ("ride", where, words)                somebody gets in          ("drive", where, words)    and out, there
    ("hold", where, words, seconds, waves)  keep it from them       ("lose", words, heat)      shake the police off
    a dict at the end may say "time" (seconds for that leg) and "gang" (0 to 2: whose they are; default whoever's near)

`where` is a kind of cybercity block ("market", "park" ...), "door:" and a kind of door, "den:" and whose, or "home":
where the one who asks is. {me} is whoever asks, {gang0} to {gang2} the gangs, {city} the city. Standard library only.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Chapter:
    title: str
    text: str
    legs: tuple
    pay: int
    after: str


@dataclass(frozen=True)
class Tale:
    door: str
    role: str
    trade: str  # what they are, in a word or two
    hello: str
    perk: tuple  # (what citywork makes of it, in words)
    then: str  # whom they send you to, when they've got to know you
    friend: str  # what they say when it's all done
    chapters: tuple


C = Chapter
TALES = {
    "dispatch": Tale(
        "office", "crew", "Dispatcher", "You've a ship's walk. Good. My riders all think the kerb is the edge of the "
        "world.", ("couriers", "What you order from the shops here reaches the harbour in three hours, not twelve"),
        "wheels", "Your crates go to the front of the line. Don't tell the others there's a front.", (
            C("The four o'clock", "It's a sealed tube, it's late, and the rider who had it has discovered he has a "
              "mother. Market to the hospital. Three minutes.",
              (("take", "market", "Pick up the tube"), ("go", "door:clinic", "Take it to the hospital", {"time": 200})),
              650, "Two minutes and something. I'd put your name on the board, but then they'd all want one."),
            C("Return to sender", "A parcel came back this morning with nobody's name on it. It ticks. It's a clock, "
              "I've looked. But somebody wanted me to wonder. Take it back to where it was posted.",
              (("meet", "works", "a night clerk", "Ask who posted it",
                "Tall fellow, paid cash, smelled of the canal. He went off to the square."),
               ("go", "plaza", "Look for him in the square"), ("clear", "plaza", "He's brought friends", 3)), 1100,
              "{gang0}, then. They want a share of every parcel that crosses their street. I've been waiting for them "
              "to ask."),
            C("The long way round", "If I can't go down their street I'll go over it. There's a lifter for sale by the "
              "Yards, paid for already. Bring it here before they hear that I have it.",
              (("car", "works", "Get the lifter", "lifter"), ("bring", "home", "Bring it to dispatch", {"time": 300})),
              1500, "She's ugly. I love her. That's forty parcels an hour that {gang0} will only ever see the bottom "
              "of."),
            C("Lights out", "They've found out where we load. I need ten more minutes, and I haven't anyone else who "
              "wouldn't run.",
              (("hold", "home", "Keep them off the loading bay", 75, 3),), 2400,
              "Every parcel went. One of the riders wants to know if you're married. I said you were a ship's captain, "
              "and it comes to the same."),
            C("Dead letter", "One thing more, and it isn't business. This letter's nine years old. I was meant to "
              "carry it myself, the week I stopped riding. She still lives here. I looked.",
              (("go", "villas", "Take the letter up to the Terraces"),
               ("meet", "villas", "a woman at the gate", "Give her the letter",
                "Oh. I know that hand. ... No, there's no answer. Tell them that I kept the light on for a year, "
                "though. Tell them that."), ("go", "home", "Go back")), 2000,
              "A year. ... Well. I'd have been in time, then, for most of it. Thank you, Captain. The board's yours "
              "whenever you want it."))),
    "doctor": Tale(
        "clinic", "crew", "Night surgeon", "Sit down. You're not bleeding? Then stand up, that chair is for people who "
        "are.", ("doctor", "The hospitals here patch you up for nothing"), "garden",
        "You're on the list. It's the short one, of people I'd get out of bed for.", (
            C("Out of "
              "plasma", "The van with tonight's plasma stopped answering in the wrong part of town. I don't care "
              "about the van.", (("take", "den:1", "Get the cold box out of the van", 3),
                                 ("go", "home", "Bring it to the hospital", {"time": 280})), 900,
              "Still cold. Four people will have a long and tedious old age because of this. They'll never write."),
            C("House call", "There's a man in the Stacks who won't come in. He says that hospitals are where people "
              "die, and I haven't been able to fault the arithmetic. Drive him.",
              (("ride", "flats", "Pick him up (you need a car)"), ("drive", "home", "Drive him to the hospital")), 1000,
              "Appendix. He asked me if you were taken. I said it was the car he liked."),
            C("Bad batch", "I've had six in since midnight with the same grey tongue. Somebody's selling chalk and "
              "engine cleaner as painkillers. Find me where it's made, and make them stop.",
              (("meet", "market", "a stallkeeper", "Ask about the grey pills",
                "I don't sell those! ... They come from the Yards. A shed with a new lock on it. You didn't have it "
                "from "
                "me."), ("clear", "works", "Close the kitchen down", 5), ("take", "works", "Take a sample")), 1900,
              "Chalk, engine cleaner, and sugar, to make it kind. I'll have an antidote by breakfast."),
            C("The "
              "antidote", "It works, and it won't keep: an hour out of the cold and it's lemonade. Two clinics, one "
              "of you. I'd start with the further one.",
              (("go", "mega", "To the megabuilding's clinic", {"time": 170}),
               ("go", "market", "To the tent in the market", {"time": 170})), 1700,
              "All six walked out. One stole a blanket. I consider that a good sign."),
            C("Whose "
              "hands", "The man who cooked it is upstairs, in bed nine. Somebody shot him. Now {gang1} are coming "
              "to finish it, and I took an oath, damn it. It didn't have exceptions.",
              (("hold", "home", "Keep them out of the hospital", 80, 4),), 2600,
              "He'll live. He'll live in a cell, but he'll live. I've been asked why. I said it was the paperwork."))),
    "wheels": Tale(
        "cars", "engineer", "Mechanic", "Don't lean on that one. It isn't finished being stolen.",
        ("fence", "The car dealers here give you seven tenths of what a taken car's worth"), "detective",
        "Bring me anything with a steering wheel. Bring me the wheel, I'm not proud.", (
            C("Parts is parts", "I need a saloon. Not a particular saloon. Well, a particular one. It's blue and it "
              "belongs to a man who was rude to my sister.",
              (("car", "towers", "Take the saloon", "saloon"), ("bring", "home", "Bring it to the garage")), 900,
              "That's the one! Look, he's left his lunch. This just gets better."),
            C("Test "
              "pilot", "I've done something to this skimmer and I'd like to know what. Take it round by the park and "
              "the port. If it starts to hum, get out.",
              (("car", "home", "Get into the skimmer", "skimmer"), ("go", "park", "Round by the park", {"time": 120}),
               ("go", "port", "Now the landing field", {"time": 110}), ("bring", "home", "And back", {"time": 150})),
              1300, "It hummed? What note? ... That's fine, then. If it had been a B flat, I'd have sent flowers."),
            C("Hauler blues", "{gang2} took a hauler of mine with eleven engines on it. They can keep the hauler. No, "
              "they can't. Get me the hauler.",
              (("clear", "den:2", "Clear them off it", 5), ("car", "den:2", "Get into the hauler", "hauler"),
               ("bring", "home", "Bring it home")), 2100,
              "Nine engines. They've sold two. I know who to, and I'm going to charge him for fitting them."),
            C("Hot metal", "Somebody's going to have to sit in a patrol car for me. Not for long. I only want to hear "
              "what they say on the radio about me.",
              (("car", "door:police", "Borrow a patrol car", "patrol"), ("lose", "Lose the police", 2.0),
               ("bring", "home", "Bring it to the garage")), 2600,
              "Listen to this. 'Suspect is short and extremely annoying.' My own cousin's on dispatch! I'll never be "
              "short to her again."),
            C("The sister", "It's my sister. The rude man, remember? He's found out where she lives. She won't leave "
              "without the cat. Fetch her, would you? In something quick.",
              (("ride", "flats", "Pick up the mechanic's sister, and the cat"),
               ("drive", "port", "Drive them to the landing field", {"time": 260}),
               ("clear", "port", "He's sent somebody after them", 4)), 2800,
              "She's off to the coast. The cat's got its own seat. Captain, anything on wheels, any time: you bring it "
              "here and I'll never ask."))),
    "bar": Tale(
        "bar", "trader", "Barkeeper", "First one's the house's. After that you have to tell me something.",
        ("truce 0", "One of the gangs lets you walk down its streets"), "arms",
        "They know your face down there now. They still won't like it, but they'll nod.", (
            C("Closing "
              "time", "Those four in the corner of the lot haven't bought anything since spring, and nobody else "
              "comes in while they're out there. I've asked nicely. I've run out of nicely.",
              (("clear", "home", "Clear the lot", 4),), 800,
              "Listen to that. Somebody's laughing. I'd forgotten that it echoes in here."),
            C("Old friends", "One of the ones you moved along was a boy I used to know. He's not a boy now, he runs "
              "{gang0}. I want to talk to him, and he won't come here. Take him this glass. He'll know it.",
              (("meet", "den:0", "a doorman", "Hand the glass over",
                "Where'd you get this? ... Wait here. ... He says the park. He says come alone, so naturally he "
                "won't."),
               ("meet", "park", "a man in a long coat", "Hear him out",
                "She kept the glass. All right. Tell her I'll think about it. And tell her the roof still leaks, I had "
                "somebody look.")), 1200, "He had somebody look at my roof. That's him all over. He'd rob you and then "
              "fix the door."),
            C("Bottled up", "He'll sit down with the other two if somebody shows that they can hold a street for one "
              "night without its burning. He means mine. He means you.",
              (("hold", "home", "Hold the street", 80, 3),), 2000,
              "Not one window. The other two sent flowers. They sent the same flowers. I think it was the same stall."),
            C("The table", "They're meeting in the square. There's a fourth party who does well out of their being at "
              "each other's throats, and he knows the hour. Get there before he does.",
              (("go", "plaza", "Get to the square", {"time": 160}),
               ("clear", "plaza", "Stop the fourth party", 6, {"gang": 1})), 2700,
              "They shook hands over the bodies, I hear. It isn't how I'd have catered it."),
            C("One on the "
              "house", "He's asked me to dinner. Forty years. I need a bottle from the Terraces, and somebody "
              "to tell me not to go.",
              (("take", "villas", "Fetch the bottle"), ("go", "home", "Take it back, unshaken")), 1500,
              "You didn't tell me not to go. ... No. Good. {gang0} won't trouble you any more, Captain. I put it in "
              "the "
              "conditions, before the soup."))),
    "detective": Tale(
        "police", "guard", "Detective", "If it's about a car, there's a form. If it's about that car, sit down.",
        ("lawyer", "Fines are half as much, and the police lose interest sooner"), "",
        "There's a note on your file. It says 'ask me first'. It's in my handwriting, so nobody can read it.", (
            C("Off the "
              "books", "I've got a case that isn't one. Three people have moved out of the same flat in a month, "
              "and not one of them took their shoes. Go and look. I can't: I'd need a reason.",
              (("go", "flats", "Look at the flat from the yard"),
               ("meet", "flats", "a neighbour", "Ask the neighbour",
                "They don't move out, love. They get collected. Van with no plates. It goes off towards the old "
                "blocks.")), 800, "Collected. That's a word I'd hoped not to hear. Leave it with me, and don't."),
            C("No plates", "The van's back. My lot have been told to look the other way tonight, and by whom is the "
              "interesting part. I haven't told you anything.",
              (("car", "den", "Get into the van", "van"), ("lose", "Lose the police: they've been told to stop it",
                                                           2.0),
               ("bring", "home", "Bring it to the station")), 1800,
              "Six blankets, one shoe, and a delivery slip from an office in Midtown. People this careful shouldn't "
              "keep receipts."),
            C("Paper "
              "trail", "The office on the slip belongs to someone who has dinner with my chief. There's a man who "
              "used to keep their books. He'll only talk in a moving car. I think he saw it in a film.",
              (("ride", "towers", "Pick up the bookkeeper"),
               ("drive", "park", "Drive him round to the park while he talks")), 1600,
              "He says they're not killed. They're sold. As crew. For ships that don't ask. You'd know about ships."),
            C("Crew wanted", "There's a consignment waiting in the Yards for a shuttle that lands at midnight. If I go "
              "by the front door it'll be empty when I get there. So I'm going to be late. You're not.",
              (("clear", "works", "Free them", 7), ("hold", "works", "Keep them safe till the police come", 50, 2)),
              3000,
              "Eleven people. One of them asked where his shoes were. I had them in the boot of my car. I'd had them "
              "for "
              "a month."),
            C("The "
              "chief", "My chief resigned this morning, for his health. He's making for the landing field, and he's "
              "an hour ahead of the warrant. I don't want him hurt. I want him slow.",
              (("car", "towers", "Get into his glider before he does", "glider"),
               ("bring", "home", "Leave it outside the station", {"time": 240}),
               ("meet", "port", "the chief", "Give him the news",
                "Where's my car? ... Ah. I see. Tell the detective ... no. Tell them it was a good case.")), 3400,
              "They offered me the job. I said that I'd need a better chair. If you ever have trouble in this city, "
              "say "
              "my name slowly."))),
    "landlady": Tale(
        "mega", "civilian", "Landlady", "Wipe your feet. I own four hundred doors in this building and I know the "
                                        "sound "
        "of every one.", ("landlord", "Homes in the city cost a quarter less, to rent or to buy"), "bar",
        "Any door you like, dear. Not nine. We don't let nine.", (
            C("Rent "
              "day", "Floor sixty is behind. He's not a bad boy, he's just stopped opening the door. He goes to the "
              "park when he's low. Go and see that he's eaten.",
              (("meet", "park", "a young man on a bench", "Talk to him",
                "She sent you? About the rent? ... About whether I'd eaten. ... Tell her I'll come up tonight. I'll "
                "bring the rent. Some of it."),), 500, "He came up. He'd lost his job a month ago. He's doing my "
              "boilers now, and he's dreadful at it."),
            C("The lift committee", "The lifts want a part, and the firm says six weeks. The same part's on a shelf in "
              "the Yards, and they say that isn't theirs either. So it's nobody's, isn't it?",
              (("take", "works", "Take the part that's nobody's", 2), ("go", "home", "Bring it back")), 900,
              "Listen. ... That's the lifts. Oh, I could kiss somebody. Not you, dear, you've oil on you."),
            C("An "
              "offer", "A gentleman wants to buy the building. I said no. He said he'd wait. Then the water went off, "
              "and somebody painted the lobby. Go and ask him to wait somewhere else.",
              (("meet", "towers", "a gentleman's secretary", "Ask for the gentleman",
                "He isn't in. He's never in. But his associates are, just behind you, and they'd like a word."),
               ("clear", "towers", "Have a word", 5)), 1700,
              "He's written to apologise. He's enclosed a cheque for the paint. I've cashed the cheque and framed the "
              "letter."),
            C("Moving day", "The family in forty is off to the colonies tonight, all their lives in one van. The last "
              "van that left here got as far as the second corner.",
              (("car", "home", "Get into the van", "van"), ("go", "market", "By way of the market: it's busier"),
               ("clear", "market", "They were waiting there too", 4), ("bring", "port", "Get it to the landing field")),
              2300, "They sent a picture from orbit. The little one's holding it upside down. You can still see that "
                    "it's "
              "us."),
            C("Number "
              "nine", "You've never asked about nine. Nobody does, it's a thing I like about you. My husband went "
              "out for lamp oil and I've kept it as it was. This week somebody sent me his coat. From the condemned "
              "blocks.",
              (("clear", "den:1", "Get into the old block", 6), ("take", "den:1", "Look through what's there"),
               ("meet", "home", "the landlady", "Tell her what you found",
                "His watch. ... So he got as far as that, then. He was on his way home, look, it's the right "
                "direction. "
                "He was on his way home.")), 2600,
              "We'll let nine in the spring. To somebody young, who'll leave the lights on. You have your pick of the "
              "others, dear."))),
    "arms": Tale(
        "guns", "guard", "Gunsmith", "Everything in here works. If you want one that's pretty, there's a shop for "
                                     "that, "
        "and they'll bury you with it.", ("arms", "Weapons cost a fifth less in this city"), "landlady",
        "Trade price for you. I've written it on the back of the till, so it's law.", (
            C("Sighting in", "I don't sell to people I haven't seen shoot. There's a corner two streets off where I'd "
              "like it to be quieter, and I've a good window.",
              (("clear", "den", "Make it quieter", 4),), 900,
              "You pull a little to the left. So does everyone who means it."),
            C("Bad pennies", "Somebody's selling rifles with my mark on them, and they burst. A girl lost two fingers. "
              "I want the crate, and I want whoever stamped it to know that I've got it.",
              (("take", "market", "Take the crate of bad rifles", 3), ("go", "home", "Bring it to the shop")), 1300,
              "Look at that. They've spelled my mark wrong. I'm not sure that isn't what hurts."),
            C("Proof", "The stamps are cut at a shop in the Yards, by a man I taught. I'd like to talk to him, and "
                       "he'd "
              "like not to. Drive him here. He'll come if he thinks you're a customer.",
              (("ride", "works", "Pick up the engraver"), ("drive", "home", "Drive him to the shop")), 1400,
              "He cried. He owes money to {gang2}, and they've got him cutting stamps to pay it. I've given him his "
              "old "
              "bench back."),
            C("Paid in full", "They'll come for him tonight. I could close the shutters, but I've never closed the "
              "shutters.",
              (("hold", "home", "Hold the shop", 85, 4, {"gang": 2}),), 2600,
              "Thirty-one holes in the front. He's engraved a number by each. He says that it's a feature."),
            C("The good one", "I made one good rifle in my life and I sold it when I was hungry. It's been in a "
              "collection on the Terraces for twenty years, behind glass. It's never been fired since. That's not "
              "stealing, that's a rescue.",
              (("take", "villas", "Rescue the rifle"), ("lose", "Lose the police", 3.0),
               ("go", "home", "Bring it to the shop")), 3000,
              "There you are, old girl. ... I'm going to fire it once, off the roof, at nothing. Then I'll put it back "
              "myself. Trade price, Captain. Always."))),
    "garden": Tale(
        "food", "engineer", "Gardener", "That's an oak. It's from Earth. It doesn't do anything, before you ask.",
        ("garden", "Meals, medkits and filters cost half as much here"), "dispatch",
        "There's a bench with your name on it. It's a small name. The bench is small.", (
            C("Seed stock", "Forty acorns came in on the noon ship, and customs has had them ever since, in a warm "
              "office. They'll sprout in there. They'll hate it.",
              (("meet", "port", "a customs clerk", "Ask for the acorns",
                "The nuts? Thank goodness. One of them's opened and I've been afraid to touch it. Sign here."),
               ("go", "park", "Take them to the park", {"time": 220})), 600,
              "Thirty-nine and one hero. I'll put that one by the water, where it can see itself."),
            C("Something in the pond", "The fish are dying at the edge nearest the Yards. Water runs downhill, even in "
              "{city}. Follow it up and see who's at the top.",
              (("go", "works", "Follow the pipe to the Yards"),
               ("meet", "works", "a foreman", "Ask what they're tipping",
                "We tip what we're told to tip. Take it up with them... they're right there. Oh, dear."),
               ("clear", "works", "Take it up with them", 4)), 1300,
              "It's running clear. I saw a newt. I know it's only a newt. I had to sit down."),
            C("Night bloom", "There's a cherry on the Terraces that flowers one night in a year, and it's tonight, and "
              "it's behind a wall that belongs to a bank. I only want a cutting.",
              (("take", "villas", "Take a cutting"), ("go", "park", "Get it into water", {"time": 230})), 1100,
              "It'll be ten years before it flowers. I'll be eighty. I've put it where I can see it from the bench."),
            C("The surveyors", "There are pegs in the lawn. Someone's sold the park. You can't sell a park, there's a "
              "paper that says so, and it's in an office with a guard on it.",
              (("take", "towers", "Get the deed", 4), ("go", "plaza", "Take it to the clerk in the square")), 1900,
              "It says 'in perpetuity'. I had to look it up. It's the best word I ever read."),
            C("Under the oak", "They'll come with the machines tonight, before the clerk's stamp is dry. It's one "
              "night. In the morning it's a park for ever.",
              (("hold", "park", "Keep the machines off till morning", 90, 4),), 2800,
              "Look, it's getting light. Children in an hour. They'll never know there was a night. That's what it's "
              "for."))),
}
# those you can hear of at the city's gates, so to say; the others are friends' friends
FIRST = ("dispatch", "doctor", "arms")

__all__ = ["Chapter", "FIRST", "TALES", "Tale"]
