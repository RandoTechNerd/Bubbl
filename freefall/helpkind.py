"""What kind of help? Bubbl steers: a clear request is simply done, a question answered, "show me how" shown. A few things people
say fit more than one ("is there a way to make this bigger", "a budget tracker"). Then, and only then, it asks one short question:

    "Should I do it, show you how, or just answer?"
    "Should I make that in a window, do it in this app, or just answer?"     (something to make)

They say or click a pick. No answer: nothing is done. The same pick three times in a row, and it offers, once, to always do that;
the choice is also in Settings and in words ("default to steering", "always show me how", "ask me again"). A default only answers
the unclear cases. It never makes a click count as confirmed: risky ones still wait for a yes.

Rules only, no AI, and asked only where the request was on its way to the AI anyway. Heard without the wake phrase, it never asks:
that is another doubt ("did you mean me?"), settled elsewhere."""
import re
import time

import zoomer

KINDS = ("do", "show", "answer", "window")
OPEN_FOR = 45.0          # seconds an answer to the question is waited for, wake phrase or not (the same as any question of Bubbl's)
IN_A_ROW = 3             # the same pick this many times, and it offers to stop asking
SAID = {"do": "do it", "show": "show me how", "answer": "just answer", "window": "make a window"}
WILL = {"do": "I'll just do it", "show": "I'll show you how", "answer": "I'll just answer", "window": "I'll make it in a window"}

# ---- is it unclear?
_VERB = (r"(?:export|save|print|crop|resize|rotate|flip|enlarge|shrink|zoom|change|edit|format|align|center|centre|bold|underline|highlight|attach|share|merge|combine|split|convert|compress|zip|rename|move|copy|"
         r"duplicate|delete|remove|hide|unhide|show|insert|add|sort|filter|group|lock|unlock|freeze|undo|restore|recover|download|upload|sync|back up|mute|unmute|record|turn (?:on|off|up|down)|switch|set(?: up)?|"
         r"schedule|pin|unpin|bookmark|translate|make|select|link|embed|clear|clean up|organi[sz]e|speed up|disable|enable|automate|sign|number|wrap|replace)")
_THING = (r"\b(?:this|these|it|them|(?:the|my|a|an|all|every|two|both|some|all the|all my) (?:\w+ ){0,3}?(?:page|pages|tabs?|windows?|screens?|files?|folders?|photos?|pictures?|images?|videos?|slides?|deck|presentation|document|doc|spreadsheet|"
          r"sheet|table|cells?|rows?|columns?|chart|text|font|fonts?|headers?|footers?|margins?|links?|emails?|messages?|inbox|chat|notifications?|desktop|wallpaper|taskbar|dock|browser|bookmarks?|settings?|brightness|"
          r"volume|microphone|camera|keyboard|mouse|pointer|cursor|computer|laptop|pdfs?|app|apps|calendar|recording|screenshots?|menu|toolbar|sidebar|background|layers?|button|sentence|paragraph|word|words|line|lines|"
          r"title|caption|captions|subtitles|signature|draft|password|printer|bluetooth|wi-?fi))\b|\bdark mode\b|\blight mode\b|\bpage numbers\b|\btrack changes\b|\btable of contents\b")
_MAYBE = re.compile(rf"^(?:(?:so|and|hey|um+|well|ok|okay|also|but)[ ,]+)*(?:is there (?:(?:a|any|some|an easy|a quick|an easier|a better|a faster) )?(?:way|option|button|setting|shortcut)(?: for (?:me|us|you))?(?: that (?:i|we|you) (?:can|could))? (?:to|i can|i could|you can|we can)|"
                    rf"(?:is it|would it be) possible(?: for (?:me|you|us))? to|(?:can|could|may) (?:i|we)|(?:am i|are we) able to|(?:i|we) wonder if (?:i|we|you|there'?s a way to|it'?s possible to)(?: can| could)?|i'?m wondering if (?:i|we|you) (?:can|could)|"
                    rf"any way (?:to|i can|you can)|(?:what|how) about) (?:just |also |easily |quickly |maybe )?(?P<rest>.+)$")
_GERUND = re.compile(r"^(?:just )?(?:export|sav|print|cropp?|resiz|rotat|chang|edit|format|align|attach|shar|merg|combin|convert|renam|mov|copy|delet|remov|hid|insert|add|sort|filter|record|switch|turn|mak|translat|organi[sz])ing\b")
_MAKE = (r"(?:trackers?|counters?|calculators?|planners?|check ?lists?|to-?do lists?|dashboards?|score ?(?:boards?|keepers?)|quiz(?:zes)?|flash ?cards?|games?|widgets?|(?:little |simple )?apps?|stop ?watch|metronomes?|"
         r"soundboards?|whiteboards?|spinners?|randomi[sz]ers?|name pickers?|habit (?:trackers?|lists?)|budgets?|timetables?|countdowns?|tools?)")
_WANT_MADE = re.compile(rf"^(?:(?:so|and|um+|well|ok|okay|maybe|also)[ ,]+)*(?:(?:i|we)(?: really| just)? (?:need|want|could use|would like|'d like)|i'd like|it (?:would|'d) be (?:nice|great|cool|good|helpful) to have|what about|how about|maybe)? ?"
                        rf"(?:an?|some|some kind of|some sort of|my own) (?:\w+[ -]){{0,4}}?{_MAKE}(?: (?:for|to|that|with|of) .{{2,60}})?$")
_SOMETHING = re.compile(r"^(?:(?:so|and|um+|well|ok|okay)[ ,]+)*(?:(?:i|we)(?: really| just)? (?:need|want|could use|would like)|i'd like|it (?:would|'d) be (?:nice|great|cool|good|helpful) to have)? ?(?:something|a way|some way) (?:to|that) (?:keep|track|count|time|score|log|plan|calculate|pick|remember|see) .{2,60}$")
_NOUNS = re.compile(r"^(?:the |my )?(?:\w+ ){0,2}?(?:settings|options|preferences|margins|page numbers|header|footer|formatting|layout|table of contents|shortcuts|permissions|notifications|"
                    r"background|font(?: size)?|line spacing|captions|subtitles|signature|zoom level|pivot table)$")          # a mode said alone ("dark mode", "full screen") is an order
_CLEAR = re.compile(r"\b(?:show me|teach me|walk me|how (?:do|can|would|to)|tell me|explain|what (?:is|are|does|do)|why|for me|yourself|in a window|in brep ?code|please)\b")


def unclear(plain):
    """"app" (do it, show how, or answer), "make" (something to make) or "" when it is clear enough to go on without asking."""
    s = re.sub(r"\s+", " ", re.sub(r"[?!.\s]+$", "", (plain or "").lower().replace("\u2019", "'"))).strip()
    if not s or len(s.split()) > 22 or _CLEAR.search(s) or re.search(r"[.?!] ", s): return ""
    m = _MAYBE.match(s)
    if m:
        rest = m.group("rest")
        if re.match(rf"{_VERB}\b", rest) and re.search(_THING, rest) or _GERUND.match(rest) and re.search(_THING, rest): return "app"
        if re.search(rf"\b{_MAKE}$", rest) and re.match(r"(?:make|have|get|build|create|a|an)\b", rest): return "make"
        return ""
    if _WANT_MADE.match(s) or _SOMETHING.match(s): return "make"
    if len(s.split()) <= 5 and (_NOUNS.match(s) and not re.match(rf"(?:{_VERB}|open|close|exit|leave|enter|use|paste|toggle|start|stop|go|find|check|read|click)\b", s) or _GERUND.match(s) and re.search(_THING, s)): return "app"
    return ""


def question(what, window_open):
    if what == "make":
        return "Should I make that in a window, do it in this app, or just answer?" if window_open else "Should I make that in a window, or just answer?"
    return "Should I do it, show you how, or just answer?"


def choices(what, window_open):
    """The picks as buttons: (what the button says, what a click on it says to Bubbl)."""
    if what == "make": return [("Make a window", "make a window")] + ([("Do it here", "do it")] if window_open else []) + [("Just answer", "just answer")]
    return [("Do it", "do it"), ("Show me how", "show me how"), ("Just answer", "just answer")]


# ---- the pick
_SOFT = re.compile(r"^(?:(?:ok|okay|yes|yeah|yep|sure|um+|uh+|oh|please|just|maybe|i think|i guess|i'd like you to|i want you to|i'd say|can you|could you|you can|let's|let'?s just|go ahead and|the)\b[ ,.]*)+|(?:[ ,.]+(?:please|thanks|thank you|for me|this time|then|now|instead))+$")
_PICKS = {
    "do": r"do(?: it| that| this)?(?: here| in (?:this|the) app| yourself)?|you do it|go ahead|go for it|steer(?: it| me| that)?|click(?: it| on it| that| things)?|you click(?: it)?|drive|take over|make it happen|handle it|(?:the )?first(?: one)?|one|option one|number one",
    "show": r"show(?: me)?(?: how| it)?(?: to do it| it works| it's done)?|teach(?: me)?(?: how)?|how(?: to(?: do it)?)?|walk me through(?: it)?|guide me(?: through it)?|point(?: it out| at it)?|showing(?: me)?|(?:the )?second(?: one)?|two|option two|number two",
    "answer": r"answer(?: it| me| the question| that)?|the answer|(?:just )?tell me|explain(?: it)?|words|say it|talk(?: to me)?|a question|it was a question|(?:the )?(?:third|last)(?: one)?|three|option three|number three",
    "window": r"(?:make|build|open|use|do|put)?(?: me| it| that)?(?: in)? ?(?:a |its own |your )?(?:new )?windows?|(?:make|build)(?: it| that| one)?"}
_PICKS = {k: re.compile(rf"^(?:{v})$") for k, v in _PICKS.items()}
_NEITHER = re.compile(r"^(?:(?:no|nope|nah|neither|none|nothing|never ?mind|cancel|forget it|forget about it|leave it|skip it|stop|don'?t|none of (?:them|those|these)|not now)\b[ ,.]*)+(?:thanks|thank you|that's ok(?:ay)?)?$")
_YES = re.compile(r"^(?:(?:yes|yeah|yep|yup|sure|ok|okay|please|do|definitely|absolutely|of course|sounds good|go ahead|always|do that|please do|yes please)\b[ ,.!]*)+$")


def _norm(text):
    s = re.sub(r"\s+", " ", re.sub(r"[^a-z' ,.]", "", (text or "").lower().replace("\u2019", "'"))).strip(" ,.")
    return re.sub(r"^(?:hey |ok |okay )?(?:bubbl|bubble)\b[ ,]*", "", s)


def pick(text, what="app"):
    """(which one, times said in this breath) for an answer to the question; ("no", 1) for none of them; ("", 0) for something else."""
    s = _norm(text)
    if _NEITHER.match(s): return "no", 1
    if re.fullmatch(r"(?:yes|yeah|yep|yup|sure|ok|okay|please|yes please|go ahead|sounds good)", s): return ("window" if what == "make" else "do"), 1       # yes to the first thing offered
    parts = [p.strip() for p in re.split(r"[,.]+", s) if p.strip()] or [s]
    m = re.match(r"^((?:\w+)(?: \w+){0,2}?)(?: \1)+$", parts[0]) if len(parts) == 1 else None                  # "window window window"
    if m: parts = [m.group(1)] * (len(parts[0].split()) // len(m.group(1).split()))
    got = []
    for p in parts:
        p = _SOFT.sub("", _SOFT.sub("", p)).strip(" ,.") or p
        order = ("window", "do", "show", "answer") if what == "make" else ("do", "show", "answer", "window")
        k = next((k for k in order if _PICKS[k].match(p)), None)
        if what == "make" and re.fullmatch(r"(?:the )?(?:first|second)(?: one)?|one|two|option one|option two|number one|number two", p): k = "window" if re.search(r"first|one$", p) and "second" not in p else "do"
        if k: got.append(k)
        elif not re.fullmatch(r"(?:yes|yeah|yep|no|ok|okay|um+|uh+|please|just|sure|hmm+|oh)", p): return "", 0
    return (got[-1], got.count(got[-1])) if got else ("", 0)


# ---- the default, in their own words
_A = {"do": r"(?:steer(?:ing)?|do(?:ing)?(?: it| things| that)?|click(?:ing)?(?: things| it| stuff| buttons)?|driv(?:e|ing)|action|taking action)(?: things)?",
      "show": r"(?:show(?:ing)?(?: me)?(?: how| things| it| stuff| how to do (?:it|things))?|teach(?:ing)?(?: me)?(?: how)?|tutor(?:ing)?(?: mode)?|point(?:ing)?(?: things)? out)",
      "answer": r"(?:(?:just )?answer(?:ing|s)?(?: me| questions| it| my questions)?|telling me|tell me|talking|just talking)",
      "window": r"(?:(?:a |making (?:a )?|make (?:me )?(?:a |it (?:in )?a )?|build (?:me )?a |building (?:a )?|open(?:ing)? (?:a )?|us(?:e|ing) (?:a )?)?windows?)"}
_WHEN = r"(?:,? (?:when|if|whenever) (?:you're|you are|it's|it is|that's|i'm) (?:not sure|unsure|unclear|not clear|in doubt)(?: what i (?:want|mean))?|,? from now on|,? every time|,? all the time|,? for me|,? please|,? by default|,? as (?:my|the) default)*"
_SET = {k: re.compile(rf"^(?:(?:hey|ok|okay|so|please|from now on|you (?:should|can)|can you|could you|just|when (?:you're|it's) (?:not sure|unsure|unclear)|i said|i want you to)[ ,]+)*(?:default to {v}|always(?: just)? {v}|(?:set|change|make|switch)(?: my| the| your)? default (?:to )?(?:be )?{v}|"
                         rf"my default (?:is|should be) {v}|make {v} (?:my|the|your) default|i (?:just|only|always)(?: ever)? (?:want|need|like)(?: you| to use (?:you|it|this|bubbl))? (?:to |for )?{v}|i(?: just| only) use (?:you|it|this|bubbl) (?:to|for) {v}|stop asking(?: me)?(?: and|,)?(?: just)? {v}|"
                         rf"(?:don'?t|never) (?:ask|show me)(?: me)?(?: things| stuff)?(?:,| and)?(?: just)? {v}){_WHEN}(?:[,.] .*(?:don'?t|not) .*show.*)?$") for k, v in _A.items()}
_NO_SHOW = re.compile(r"^i (?:don'?t|do not|never) (?:use|need|want) (?:you|it|this|bubbl) to show me(?: things| stuff| how)?$")
_ASK_AGAIN = re.compile(r"^(?:(?:please|ok|okay|from now on|you can|just|go back to|start)[ ,]+)*(?:ask(?:ing)? me(?: again| (?:every|each) time(?: again)?| which(?: one)?(?: again)?| what i want(?: again)?)|always ask(?: me)?(?: which(?: one)?)?(?: again)?|default to asking(?: me)?|"
                        r"(?:clear|remove|forget|reset|turn off) (?:my|the) default|no default|stop (?:defaulting|assuming))$")
_WHAT_IS = re.compile(r"^(?:what(?:'s| is) my default(?: help| kind of help)?|what do you do when (?:it's unclear|you're not sure))$")


def default_in(text):
    """"do", "show", "answer", "window" or "ask" when someone sets what to do in the unclear cases, else ""."""
    s = _norm(text)
    if len(s.split()) > 22: return ""
    if _ASK_AGAIN.match(s): return "ask"
    for k, rx in _SET.items():
        if rx.match(s): return k
    parts = [p.strip() for p in re.split(r"[.,]+ ?", s) if p.strip()]             # "I just want to use you to click things. I don't use it to show me things."
    if len(parts) > 1 and any(_NO_SHOW.match(p) for p in parts[1:]):
        return next((k for k, rx in _SET.items() if rx.match(parts[0])), "")
    return "do" if _NO_SHOW.match(s) else ""


def handle(st, raw, command, save, load):
    """Before anything else reads the words: a pick, a yes or no to the offer, or a default being set."""
    now = time.monotonic(); unsure = getattr(st, "unsure", False)
    ask = getattr(st, "_kind_asked", None); offer = getattr(st, "_kind_offer", None)
    mine = lambda q: getattr(st, "asked", "") == q[:300]
    if ask and (now > ask["until"] or not mine(ask["q"])): ask = st._kind_asked = None
    if offer and (now > offer["until"] or not mine(offer["q"])): offer = st._kind_offer = None
    want = default_in(raw)
    if want and unsure and not ask and not offer and not re.search(r"\bdefault\b", raw, re.I): want = ""            # talk in the room about wanting things
    if want == "ask" and not load().get("unclear_help") and not ask and not re.search(r"\bdefault\b", raw, re.I): want = ""     # "ask me again" with nothing to undo is about something else
    if want:
        print(f"\n> {command}   (when it's unclear: {want})"); st._kind_offer = None
        save({"unclear_help": "" if want == "ask" else want, "help_offered": True, "help_picks": []})
        if ask and want != "ask":
            _close(st); run(st, ask, want); return True
        _close(st)
        st.say("Okay. I'll ask when it isn't clear what kind of help you want." if want == "ask" else f"Okay. When it isn't clear what kind of help you want, {WILL[want]}. Say \"ask me again\" to change that.", "happy")
        return True
    if _WHAT_IS.match(_norm(raw)):
        k = load().get("unclear_help"); print(f"\n> {command}   (which default)")
        st.say(f"When it isn't clear what kind of help you want, {WILL[k]}." if k in KINDS else "When it isn't clear what kind of help you want, I ask. You can say: default to steering, or default to showing me.", "heard"); return True
    if offer:
        s = _norm(raw)
        if _YES.match(s) or pick(raw)[0] == offer["kind"]:
            print(f"\n> {command}   (always: {offer['kind']})"); st._kind_offer = None; _close(st); save({"unclear_help": offer["kind"]})
            st.say(f"Okay. From now on {WILL[offer['kind']]} when it isn't clear. Say \"ask me again\" to change that.", "happy"); return True
        if _NEITHER.match(s):
            print(f"\n> {command}   (keep asking)"); st._kind_offer = None; _close(st)
            st.say("Okay, I'll keep asking. You can change that any time: say \"default to\" and which one.", "heard"); return True
        if not unsure: st._kind_offer = None; _close(st)
    if ask:
        k, times = pick(command.replace("\x01", ""), ask["what"])          # as it was heard: tidied, "window, window, window" loses one
        if k == "no":
            print(f"\n> {command}   (none of them)"); _close(st); st.say("Okay.", "heard"); return True
        if k:
            print(f"\n> {command}   (picked: {k})"); _close(st); _count(st, k, times, save, load); run(st, ask, k); return True
        if not unsure: _close(st)                        # a new request: the old one is dropped, and "do it" later on won't bring it back
    return False


def _close(st):
    st._kind_asked = None; zoomer.picks([])


def _count(st, k, times, save, load):
    """The same pick three times in a row, or said three times in one breath: offer to stop asking. Once, ever."""
    cfg = load()
    if cfg.get("help_offered"): return
    row = [p for p in cfg.get("help_picks") or [] if p == k][:IN_A_ROW] if (cfg.get("help_picks") or [k])[-1] == k else []
    row += [k] * max(1, times); save({"help_picks": row[-IN_A_ROW:]})
    if len(row) >= IN_A_ROW:
        save({"help_offered": True}); st._kind_after = (k, f"You keep picking \"{SAID[k]}\". Want me to always do that?")


def offered(st):
    """The offer is up: its buttons, and what is said next is the answer to it (not to the reply it came after)."""
    st.asked = st._kind_offer["q"]; zoomer.picks([("Yes, always", "yes"), ("Keep asking", "no")], ttl=OPEN_FOR)


def take_after(st):
    """The offer, to be said after the answer to this request; "" when there is none. It is listened for from now."""
    got = getattr(st, "_kind_after", None); st._kind_after = None
    if not got: return ""
    st._kind_offer = {"kind": got[0], "q": got[1], "until": time.monotonic() + OPEN_FOR + 20}
    return got[1]


def consider(st, command, plain, load):
    """In front of the AI: True when it asked (or, with a default, has done it that way)."""
    if st.unsure or getattr(st, "_kind_run", None) or getattr(st, "tutor", None) or getattr(st, "_own", False) or getattr(st, "_later", False): return False
    what = unclear(plain)
    if not what: return False
    is_open = bool(st.window()); q = question(what, is_open); default = load().get("unclear_help")
    job = {"command": command, "plain": plain, "what": what, "q": q, "until": time.monotonic() + OPEN_FOR + 15, "heard": getattr(st, "as_heard", command)}
    if default in KINDS:
        print(f"   (unclear what kind of help: {default}, their default)"); run(st, job, default); return True
    print(f"   (unclear what kind of help: asking)")
    st._kind_asked = job; st.say(q, "heard"); zoomer.picks(choices(what, is_open), ttl=OPEN_FOR); return True


HEADERS = {"do": "The words alone don't say what kind of help they want. They chose: do it for them now.\n",
           "show": "The words alone don't say what kind of help they want. They chose: show them how. point_out each control in order, with a short reason, and click, type and press nothing.\n",
           "answer": "The words alone don't say what kind of help they want. They chose: just answer. Answer in plain words with finish. Do nothing on the computer.\n",
           "window": "The words alone don't say what kind of help they want. They chose: make it in a window of yours, with build_window.\n"}
LOOKING = {"say", "read", "find", "wait"}


def refused(st, do):
    """Why this step may not be taken after the pick they made, or "". Kept here and not left to the AI."""
    k = getattr(st, "_kind_run", None)
    if k == "answer" and do not in LOOKING: return "refused: they asked for an answer only. Finish with the answer in words."
    if k == "show" and do not in LOOKING | {"point", "scroll", "window", "diagram"}: return "refused: they asked to be shown, not to have it done. Use point_out, then finish."
    return ""


def run(st, job, kind):
    """The request again, the way they picked."""
    command, plain = job["command"], job["plain"]
    st.as_heard = job["heard"]; st.unsure = False; st.said_send = False; st.approved_until = 0.0; st.approval = None; st.forced = None; st.yielded = False; st.acted = False
    st.page_note = False; st.page_given = None; st.step = 0; st.pointed = None; st.points = []; st._acts = []; st._seen = None
    st.tutor = "show" if kind == "show" else None; st.last_command = command; st.turn = [plain, []]; st.history.append(st.turn)
    careful, st._careful = getattr(st, "_careful", False), True              # the last thing heard was the pick: listening to it again would put it in the request's place
    st._kind_run = kind
    try:
        if st.args.dry_run: print(f"   (would {SAID[kind]}: {plain})"); return
        (st.build_page if kind == "window" else st.think)(command, plain, time.perf_counter())
    finally:
        st._kind_run = None; st._careful = careful; st.tutor = None
        tail = "" if st.yielded else take_after(st)
        if tail: st.say(tail, "heard"); offered(st)
