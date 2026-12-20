"""What the bubble shows, decided in one place (2026-12-19, the look chart the user approved).

Layer 1, the states: exactly one shows, the highest that is true wins.
  1 mic_off   the microphone crossed out, still (muted with "stop listening completely": nothing is heard)
  2 muted     the microphone crossed out, breathing; a pale ring when sound comes in
  3 paused    the amber bars, always; an amber ring only while there is sound
  4 working   the words it heard, then dots
  5 answer    the reply card (it shrinks back after a few seconds)
  6 hearing   a blue ring that pulses with the voice
  7 awake     a blue ring that empties as the awake time runs out
  8 asleep    dimmer, with a small z
  9 idle      the plain bubble
Layer 2, the moods (the fizz for sound, the wave for a voice, the tints, hop and shake) only colour and move the glass,
and only where the state allows them: never while paused, muted or with the microphone off. A state's sign is drawn
last and is never hidden or swapped out by a mood.
"""

ORDER = ("mic_off", "muted", "paused", "working", "answer", "hearing", "awake", "asleep", "idle")

VISUAL = {
    #           sign             breathes  ring on sound   moods  dim
    "mic_off": {"sign": "mic",   "breathe": False, "ring": None,    "moods": False, "dim": False},
    "muted":   {"sign": "mic",   "breathe": True,  "ring": "pale",  "moods": False, "dim": False},
    "paused":  {"sign": "bars",  "breathe": True,  "ring": "amber", "moods": False, "dim": False},
    "working": {"sign": "dots",  "breathe": False, "ring": None,    "moods": True,  "dim": False},
    "answer":  {"sign": "card",  "breathe": False, "ring": None,    "moods": True,  "dim": False},
    "hearing": {"sign": "pulse", "breathe": False, "ring": "blue",  "moods": True,  "dim": False},
    "awake":   {"sign": "timer", "breathe": False, "ring": None,    "moods": True,  "dim": False},
    "asleep":  {"sign": "z",     "breathe": False, "ring": None,    "moods": False, "dim": True},
    "idle":    {"sign": None,    "breathe": False, "ring": None,    "moods": True,  "dim": False},
}


def resolve(mic_off=False, muted=False, paused=False, working=False, answer=False, hearing=False, awake=False, asleep=False):
    """The one state to show: the highest that is true. mic_off counts only when muted (it is how muted is done)."""
    for name, on in (("mic_off", mic_off and muted), ("muted", muted), ("paused", paused), ("working", working), ("answer", answer),
                     ("hearing", hearing), ("awake", awake), ("asleep", asleep)):
        if on:
            return name
    return "idle"


def visual(state):
    return VISUAL.get(state, VISUAL["idle"])
