"""What Bubbl can do, said and shown without AI: the catalog behind the "What I can do" window (searchable, with example
phrases and the shortcut key for each), saved answers ("what can you do", "how do I get an API key", "how do I ..."),
the support links, and the "Try it" tour: a few short live steps, each shown on the screen and waited for.
"""
import json
import os
from platforms import P
import re

REPO = "https://github.com/RandoTechNerd/Bubbl"
COFFEE = "https://buymeacoffee.com/randotechnerd"

# ---------------------------------------------------------------- the catalog: (category, what it covers, example phrases, keys)
CATALOG = [
    ("Practice", "Bubbl's own Test Pad: a safe window to try clicking, typing, dragging and the lens on.",
     ["open the test pad", "click Save As", "close the test pad"], "nothing to remember: say the button's name"),
    ("Awake and asleep", "After Hey Bubbl it stays awake a few minutes (a ring round the bubble) and takes requests without its name, then sleeps.",
     ["stay awake for 20 minutes", "go to sleep", "what do you keep and send"], "right-click the bubble: Stay awake after Hey Bubbl"),
    ("Pause and mute", "Pause stops everything until you bring it back; mute hears only Hey Bubbl, unmute. From the keyboard too, without interrupting the app you're in.",
     ["pause", "mute", "unmute"], "Ctrl twice = pause, Ctrl three times = mute; double-click the bubble"),
    ("Auto improve", "Feedback on what it just did, worked on (source version, with any AI it can use) or saved. Say auto improve, then what was wrong.",
     ["Bubbl auto improve, that took too long", "Bubbl auto improve, you should have clicked Save"], ""),
    ("Improve itself", "Changes to Bubbl's own code (source version), made by the AI you pick: Claude Code, Codex, OpenCode, Gemini CLI, T3 Code's tool, a local model or your AI key. Tested first, kept only after a yes.",
     ["improve yourself so the bubble is bigger", "use Codex to improve yourself", "what do you use to improve yourself", "undo your last change"], "Settings, Advanced: Improving itself"),
    ("About Bubbl", "Questions about Bubbl itself, answered from this copy: how it's set up, what it keeps, what it changed, why it did that, which parts it has.",
     ["how are you set up", "which AI are you using", "what do you keep about me", "what have you changed about yourself", "why did you do that"], ""),
    ("Modes", "AI or basic mode, and how it listens: Hey Bubbl or hold Ctrl (the default), wake phrase only, or push to talk only. Changed at once, by voice or the right-click menu.",
     ["AI mode", "are you in AI mode", "both mode", "push to talk mode", "switch to wake phrase"], "hold Ctrl and talk, no name needed; right-click: the first two lines"),
    ("Browser tabs", "Close, switch to and list the tabs in Chrome or Edge, by name or by number. No AI needed.",
     ["close the YouTube tab", "go to tab 2", "close the other tabs", "which tabs do I have"], "Ctrl+W, Ctrl+Tab, Ctrl+1 to 9"),
    ("Windows and apps", "Open, close, size and move windows; switch apps and desktops.",
     ["open Notepad", "close this window", "put this on the other monitor"], "Alt+F4, Win+Left/Right, Win+D, Alt+Tab, Win+Ctrl+Left/Right"),
    ("Mouse", "Click, double-click, right-click or hover on a named thing; scroll; drag; park the pointer.",
     ["double click the Save button", "drag that video onto the timeline", "park the mouse"], "say the button's name"),
    ("Browser", "Tabs, the address bar, back and forward, reload, bookmarks, history, downloads.",
     ["bring back that tab", "go to the third tab", "bookmark this page"], "Ctrl+T, Ctrl+W, Ctrl+Shift+T, Ctrl+L, Ctrl+D, Ctrl+H, Ctrl+J"),
    ("Numbers", "Sums and percents, the numbers on screen added up or averaged with the working shown, and Windows Calculator. No AI.",
     ["what's 3 plus 3", "add up the numbers in this line", "average these and divide by 20", "open the calculator and do 45 times 12"], "say type it to put the answer at the cursor"),
    ("Chat and prompts", "Dictate into Claude, ChatGPT or any chat box. Say send message at the end to send it. Never in mail.",
     ["type in the chat", "what is the tallest cactus, send message", "end of message", "Bubbl enter"], ""),
    ("Typing", "Type or dictate, with punctuation and symbols said aloud; Enter, Tab, Backspace.",
     ["type hello comma world", "type a hashtag", "new line without sending"], "Shift+Enter, Ctrl+Backspace, Tab, Esc"),
    ("Editing text", "Select, delete, copy, replace, move and capitalise words, sentences and paragraphs. No mouse.",
     ["delete the last word", "replace cactus with succulent", "move this sentence to the end"], "Ctrl+Z, Ctrl+Y"),
    ("Clipboard and formatting", "Copy, cut, paste (or as plain text), find, find and replace, bold, italic, underline.",
     ["paste as plain text", "find the word cactus", "make it bold"], "Ctrl+C/X/V, Ctrl+Shift+V, Ctrl+F, Ctrl+H, Ctrl+B/I/U"),
    ("Files", "File Explorer, your folders, new folder, rename, delete (asks first), zip, extract, save, open, print.",
     ["open my downloads", "make a new folder called invoices", "zip this folder"], "Win+E, Ctrl+S, Ctrl+Shift+S, Ctrl+O, F2"),
    ("System", "Volume, brightness, screenshots, Settings; lock, sleep, restart and Wi-Fi only after a yes.",
     ["turn it up a notch", "snip part of the screen", "switch the audio to my headphones"], "Win+Shift+S, Win+I, Win+L"),
    ("Media", "Play and pause, skip ahead or back, full screen, captions, speed, next video, your mic.",
     ["skip ahead 10 seconds", "turn on captions", "mute my mic"], "K, J, L, F, C, Shift+N"),
    ("Productivity", "Inbox, email, calendar events (saved after a yes), calls, a calculator answered right away.",
     ["create an event tomorrow at 3 pm called dentist", "what's 12 times 7", "open my inbox"], ""),
    ("Navigation", "The Start menu, searching your PC, zoom, top and bottom, page up and down.",
     ["search my computer for budget", "reset the zoom", "scroll to the bottom"], "Win, Ctrl+Plus/Minus/0, Ctrl+Home/End"),
    ("Email", "A new email filled in by voice: who it's to, subject, words, Cc, attach, read back. Sends only after a yes.",
     ["compose an email to sam at gmail dot com", "subject is lunch, no wait, make it dinner", "read it back"], ""),
    ("Notes, to-dos and sticky notes", "Quick notes and a to-do list in Documents\\Bubbl; sticky notes on the screen.",
     ["take a note, the meeting is Wednesday", "add milk to my to-do list", "make a sticky note that says call Sam"], ""),
    ("Marks and diagrams", "Circles, arrows, highlights and words drawn over the screen; simple flowcharts. Clicks go through.",
     ["circle the Save button", "flowchart: idea, then sketch, then print", "clear the screen"], ""),
    ("Pictures and video", "Pictures and short videos made from words (needs a Gemini key).",
     ["make me a picture of a cactus planter", "make a video of a cat surfing"], ""),
    ("BREPcode", "3D models: open, change sizes by voice, from a picture.",
     ["make the wall thicker", "make a BREPcode model from this picture"], ""),
    ("Reading and finding", "Read the page or comments, scroll at reading pace, find words or a comment.",
     ["scroll down slowly", "find the comment by Lisa", "read the comments"], ""),
    ("Ask anything (AI mode)", "Questions, explanations, writing and anything the rules don't cover.",
     ["what's the weather in Santa Fe", "write a paragraph about drainage holes", "remember that my printer is an A1 mini"], ""),
]


_MAC = ((r"\bWindows Calculator\b", "Calculator"), (r"\bFile Explorer\b", "Finder"), (r"\bThe Start menu, searching\b", "Spotlight, searching"), (r"\bNotepad\b", "TextEdit"), (r"\bnotepad\b", "note in TextEdit"),
        (r"\bin Chrome or Edge\b", "in Chrome"), (r"Documents\\Bubbl(?:\\(?=\w))?", lambda m: "Documents/Bubbl/" if m.group(0).endswith("\\") else "Documents/Bubbl"),
        (r"press alt F4, windows D", "press command S"), (r"press control shift T", "press command shift T"), (r"\bWin\+L\b", "locking the screen"), (r"\b(this|your|my) PC\b", r"\1 Mac"))
_MAC_KEYS = {"Alt+F4, Win+Left/Right, Win+D, Alt+Tab, Win+Ctrl+Left/Right": "Cmd+W, Cmd+Tab, Ctrl+Left/Right", "Ctrl+W, Ctrl+Tab, Ctrl+1 to 9": "Cmd+W, Ctrl+Tab, Cmd+1 to 9",
             "Ctrl+T, Ctrl+W, Ctrl+Shift+T, Ctrl+L, Ctrl+D, Ctrl+H, Ctrl+J": "Cmd+T, Cmd+W, Cmd+Shift+T, Cmd+L, Cmd+D, Cmd+Y", "Shift+Enter, Ctrl+Backspace, Tab, Esc": "Shift+Return, Option+Delete, Tab, Esc",
             "Ctrl+Z, Ctrl+Y": "Cmd+Z, Cmd+Shift+Z", "Ctrl+C/X/V, Ctrl+Shift+V, Ctrl+F, Ctrl+H, Ctrl+B/I/U": "Cmd+C/X/V, Cmd+F, Cmd+B/I/U", "Win+E, Ctrl+S, Ctrl+Shift+S, Ctrl+O, F2": "Cmd+S, Cmd+Shift+S, Cmd+O",
             "Win+Shift+S, Win+I, Win+L": "Cmd+Shift+4, Ctrl+Cmd+Q", "Win, Ctrl+Plus/Minus/0, Ctrl+Home/End": "Cmd+Space, Cmd+Plus/Minus/0, Cmd+Up/Down"}


def here(text):
    """A line of help in this computer's own words: written for Windows, said as the Mac says it on a Mac."""
    if P.name != "mac": return text
    if text in _MAC_KEYS: return _MAC_KEYS[text]
    for rx, to in _MAC: text = re.sub(rx, to, text)
    return text


def catalog():
    return [{"title": t, "what": here(w), "say": [here(x) for x in s], "keys": here(k)} for t, w, s, k in CATALOG]


def search(query):
    """Catalog entries whose words match every word of the query (titles, descriptions, phrases, keys)."""
    words = [x for x in re.findall(r"[a-z0-9+]+", (query or "").lower()) if x not in ("how", "do", "i", "the", "a", "to", "can", "you")]
    out = []
    for e in catalog():
        blob = " ".join([e["title"], e["what"], " ".join(e["say"]), e["keys"]]).lower()
        if all(w in blob or w.rstrip("s") in blob for w in words):
            out.append(e)
    return out


CATALOG_FILE = os.path.join(P.data_root(), "Bubbl", "catalog.json")


def write_catalog():
    """The catalog as a file the bubble's window reads (it runs in its own process)."""
    os.makedirs(os.path.dirname(CATALOG_FILE), exist_ok=True)
    with open(CATALOG_FILE, "w", encoding="utf-8") as f:
        json.dump({"entries": catalog(), "answers": [{"q": q, "a": here(a)} for q, a in TOP_HOWTO]}, f, indent=1)
    return CATALOG_FILE


# ---------------------------------------------------------------- saved answers (no AI)
KEYS = {
    "claude": ("Claude (Anthropic), the main AI", "https://console.anthropic.com/settings/keys",
               "Sign in at console.anthropic.com, open API keys, press Create key, copy it. Then open Bubbl's Settings, AI and API keys, and paste it into Main AI."),
    "gemini": ("Google Gemini, for pictures and video", "https://aistudio.google.com/apikey",
               "Sign in at aistudio.google.com with a Google account, press Create API key, copy it. Then open Bubbl's Settings, AI and API keys, and paste it into the Gemini key box. Press Test."),
    "cloudflare": ("Cloudflare, for the Jev and Clef decision models", "https://dash.cloudflare.com/profile/api-tokens",
                   "Sign in at dash.cloudflare.com, open My Profile, API Tokens, Create Token, use the Workers AI template, copy it. Your Account ID is on the dashboard's right side. Then open Bubbl's Settings, AI and API keys, Decision model, and paste both."),
}
KEY_Q = re.compile(r"^(?:how (?:do|can|would) i |where (?:do|can) i |help me )?(?:get|make|create|find|set up)(?: me)? (?:an? |the |my )?(?P<which>claude|anthropic|gemini|google|cloudflare|jev|clef|ai|openai)? ?(?:api )?(?:key|token)(?: for (?P<which2>\w+))?$|^(?:how (?:do|can) i )?(?:get|add|set up) (?:an? )?api key$", re.I)
WHAT = re.compile(r"^(?:what (?:can|else can) you do|what do you do|what are you able to do|show me what you can do|what can i (?:say|ask)(?: you)?|help|what are your (?:skills|features|commands)|(?:open|show)(?: me)? (?:the )?(?:tutorial|what you can do|help|list of commands|catalog))$", re.I)
TRY = re.compile(r"^(?:start|run|begin|do|show me|give me)?(?: the| a)? ?(?:try it|tutorial|tour|guided tour|walkthrough)(?: please)?$|^(?:teach|show) me how (?:to use|you work)(?: you| bubbl)?$", re.I)
MODES = re.compile(r"^what'?s the difference between (?:hard ?coded|basic|hardcoded) (?:mode )?and ai mode$|^(?:what is|what'?s) (?:hard ?coded|basic) mode$|^(?:what is|what'?s) ai mode$|^(?:do i need|why would i want) (?:an? )?(?:ai|api key)$", re.I)
SUPPORT = re.compile(r"^(?:how (?:can|do) i (?:help|support|donate to|contribute to|give back to|tip)(?: you| this| bubbl| the project| randotechnerd)?|can i (?:donate|support you|help)|(?:buy|get) you a coffee|support (?:the project|bubbl)|how do i support this|is there a way to support (?:you|this|bubbl))$", re.I)

MODES_ANSWER = ("Hardcoded mode (basic mode) runs on rules on this PC: keys, windows, typing and editing, email fields, notes, marks, "
                "volume and more. It's free, fast and needs no key. AI mode adds a model for anything the rules don't cover: questions, "
                "writing, explaining what's on screen, and remembering what you ask it to. Your key goes in Settings, AI and API keys. Say AI mode or basic mode to switch.")
WHAT_ANSWER = ("I work your PC by voice (say open the test pad to practise safely): windows and apps, the mouse, your browser, typing and editing text, email, notes and to-dos, "
               "files, volume and media, marks and diagrams on the screen, and, with keys, pictures, video and questions. "
               "The What I can do window lists every group with things to say. Say try it for a two minute tour.")
MODES_ANSWER, WHAT_ANSWER = here(MODES_ANSWER), here(WHAT_ANSWER)
SUPPORT_ANSWER = (f"Thank you! Bubbl is free. You can buy RandoTechNerd a coffee at {COFFEE}, star the project at {REPO}, "
                  "and send ideas or fixes there as issues or pull requests. Telling a friend helps too.")

TOP_HOWTO = [
    ("open an app", "Say open, and the app's name: open Notepad, open Calculator. Close it with close this window."),
    ("type or dictate", "Click into a box, then say type, and the words. Say comma, period and new line for punctuation. Or say dictate, and talk."),
    ("edit text", "Say select, delete or copy the last word, the second sentence or this paragraph. Replace cactus with succulent. Never mind undoes my last edit."),
    ("copy a comment", "On a YouTube video, say go to the comments, then copy the comment by, and the name. Then paste it into a new Notepad."),
    ("write an email", "Say compose an email to, and the address said like sam at gmail dot com. Then subject is, and the message says. Say read it back. Send it asks first."),
    ("take a note", "Say take a note, and what to write. Read my notes reads them back. They're in Documents\\Bubbl\\Notes.md."),
    ("make a to-do list", "Say add milk to my to-do list. What's on my list reads it. Check off milk ticks it."),
    ("make a sticky note", "Say make a sticky note that says, and the words. Show my sticky notes, and delete that sticky note (asks first)."),
    ("draw on the screen", "Say draw a big red circle here, circle the Save button, or point at the address bar. Clear the screen wipes it."),
    ("take video notes", "Say start video notes, then film. Say cut that, take that again, that's a highlight, or new chapter and its name. The notes land next to your video."),
    ("use the prompter", "Say pull up the Word document, and its name. Read, and it follows your voice. Put the prompter on the other screen moves it."),
    ("make a magic word", "Say when I say banana split, save a highlight. It counts while I'm taking video notes."),
    ("change the video keys", "Open Settings, Recording, Keyboard commands. Click one and press the keys you want."),
    ("make a diagram", "Say flowchart: idea, then sketch, then print. Add a box D after C, rename B to Build, save the diagram as a picture."),
    ("make a picture", "Add a Gemini key in Settings, AI and API keys. Then say make me a picture of, and what you want."),
    ("make a video", "With a Gemini key, say make a video of, and what you want. Bubbl says the price first unless you turned that off."),
    ("change your name", "Say call yourself, and a name. Or type it in Settings."),
    ("stop you talking", "Say be quiet, or turn off Speak replies out loud in Settings. Headphone mode on makes me talk you through everything."),
    ("connect earbuds", "Say connect my earbuds, or the device's name. Bluetooth itself only turns on or off after a yes."),
    ("change the volume", "Say turn it up a notch, volume down, set the volume to 30, or mute the sound."),
    ("schedule a message", "Say in 30 minutes, message, a name, saying, and the words. I read it back and ask once, then send it at that time. What do you have scheduled lists them."),
    ("find something on a page", "Say find the text that says, and the words, or find the comment by, and a name. I scroll there and stop with it in the middle."),
    ("set a timer", "Say set a timer for 10 minutes. Cancel the timer stops it."),
    ("improve you", "Say improve yourself so, and what you want. I change a copy of my code, test it, and ask you before I keep it. Needs my source version and an AI: a coding tool like Claude Code or Codex, a local model, or an AI key."),
    ("undo something", "Say undo that. Never mind undoes only my own last edit. Redo puts it back."),
    ("use the keyboard by voice", "Say press, and the keys: press control shift T, press alt F4, windows D. Risky ones like Win+L ask first."),
]
HOWTO = re.compile(r"^how (?:do|can) i (?P<what>.+?)(?: with you| using you| in bubbl)?$", re.I)


def howto(what):
    """The saved how-to answer that fits, or None."""
    w = what.lower().strip(" ?.")
    alias = {"flowchart": "diagram", "chart": "diagram", "earbuds": "earbuds", "headphones": "earbuds", "bluetooth": "earbuds", "notes": "note",
             "dictation": "dictate", "email": "email", "mail": "email", "keys": "keyboard", "shortcut": "keyboard", "shortcuts": "keyboard", "sound": "volume", "louder": "volume", "quieter": "volume"}
    verbs = {"make", "get", "use", "change", "set", "do", "have", "see", "put", "add", "start", "open", "write", "take", "find", "stop"}
    words = [alias.get(x, x) for x in re.findall(r"[a-z]+", w) if x not in ("a", "an", "the", "my", "to", "on", "in", "something", "do", "i", "you", "it", "from", "with", "for")]
    best = None
    for q, a in TOP_HOWTO:
        qw = set(re.findall(r"[a-z]+", q.lower())) - {"a", "an", "the", "to", "on", "something", "your", "you"}
        score = sum((0.4 if x in verbs else 1.0) for x in words if x in qw or x.rstrip("s") in qw)
        if score and (best is None or score > best[0]):
            best = (score, q, a)
    return (best[1], here(best[2])) if best and best[0] >= 1.0 else None


def key_answer(m):
    which = (m.group("which") or m.group("which2") or "").lower() if m else ""
    which = {"anthropic": "claude", "ai": "claude", "google": "gemini", "jev": "cloudflare", "clef": "cloudflare"}.get(which, which)
    if which in KEYS:
        name, url, steps = KEYS[which]
        return which, f"{name}: {steps}", url
    lines = [f"{name}: {url}" for name, url, _ in KEYS.values()]
    return "", "Which key? Claude is the main AI, Gemini makes pictures and video, Cloudflare runs the Jev and Clef decision models. " + " ".join(lines), None


# ---------------------------------------------------------------- the Try it tour
TRY_STEPS = [
    {"id": "testpad", "say": "open the test pad", "tell": "A safe place to practise. Say: open the test pad"},
    {"id": "notepad", "say": "open a new notepad", "tell": "Say: open a new notepad"},
    {"id": "type", "say": "type hello world", "tell": "Now say: type hello world"},
    {"id": "edit", "say": "replace world with Bubbl", "tell": "Change a word. Say: replace world with Bubbl"},
    {"id": "note", "say": "take a note buy milk", "tell": "Take a quick note. Say: take a note buy milk"},
    {"id": "circle", "say": "circle the File menu", "tell": "Mark the screen. Say: circle the File menu"},
    {"id": "ask", "say": "what's 12 times 7", "tell": "Ask something. Say: what's 12 times 7"},
    {"id": "picture", "say": "make me a picture of a cactus planter", "tell": "With a Gemini key: say make me a picture of a cactus planter", "needs": "image_key"},
]
TRY_STEPS = [{**s, "say": here(s["say"]), "tell": here(s["tell"])} for s in TRY_STEPS]
TOUR_SKIP = re.compile(r"^(?:skip|skip (?:it|this|this one|that|this step)|next(?: step)?|pass)$", re.I)
TOUR_STOP = re.compile(r"^(?:stop|end|quit|exit|cancel)(?: the)? (?:tour|tutorial|try it)$|^(?:that'?s enough|i'?m done|stop the tour)$", re.I)
