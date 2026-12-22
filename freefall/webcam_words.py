"""The words for the webcam hats: what each is called, and which one a phrase means. No Qt here, so Bubbl can read it cheaply."""
NAMES = {"wizard": "a wizard hat", "party": "a party hat", "crown": "a crown", "top": "a top hat", "propeller": "a propeller hat",
         "cowboy": "a cowboy hat", "santa": "a Santa hat", "duck": "a rubber duck"}
ORDER = list(NAMES)
GOOFY = ("wizard", "party", "propeller", "duck")
WORDS = {"wizard": "wizard", "wizards": "wizard", "witch": "wizard", "witches": "wizard", "magic": "wizard", "magical": "wizard", "party": "party", "birthday": "party",
         "crown": "crown", "king": "crown", "kings": "crown", "queen": "crown", "queens": "crown", "royal": "crown", "top": "top", "magician": "top", "magicians": "top", "fancy": "top",
         "propeller": "propeller", "beanie": "propeller", "helicopter": "propeller", "spinning": "propeller", "cowboy": "cowboy", "cowgirl": "cowboy", "western": "cowboy",
         "santa": "santa", "santas": "santa", "christmas": "santa", "xmas": "santa", "holiday": "santa", "duck": "duck", "ducky": "duck", "duckie": "duck"}
ANY = {"goofy", "silly", "funny", "random", "crazy", "ridiculous", "wacky", "weird", "fun", "dumb", "stupid", "goofball", "some", "any", "new", "different", "another", "other"}
PLAIN = {"big", "little", "small", "tiny", "huge", "giant", "nice", "cool", "cute", "red", "blue", "rubber", "gold", "golden", "tall", "pointy", "real", "really", "very", "super", "style", "type", "of", "a", "an", "the"}


def kind_of(words):
    """'a big wizard' -> 'wizard'; 'goofy' or nothing -> '' (any of them); a hat that isn't here -> None."""
    left = []
    for w in (words or "").lower().replace("'", "").split():
        if w in WORDS:
            return WORDS[w]
        if w not in ANY and w not in PLAIN:
            left.append(w)
    return None if left else ""
