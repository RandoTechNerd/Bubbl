"""Quick notes and a to-do list, by voice, by rules (no AI). They are the person's own: plain Markdown files they can open
anywhere, in Documents\\Bubbl (not Bubbl's memory, which is what Bubbl knows about them).

    "take a note, the meeting is Tuesday, no, Wednesday"   "note that ..."   "note to self ..."   "jot down ..."
    "read my notes"   "what did I note about the meeting"   "open my notes"   "delete the last note" (asks first)
    "add milk to my to-do list"   "put call mom on my list"   "what's on my list"   "check off milk"
    "clear finished items"   "remove milk from my list"

Notes.md:  "- 2026-12-18 02:41  The meeting is Wednesday."
To-do.md:  "- [ ] Milk" / "- [x] Milk"
"""
import os
import re
import time

import mailfields            # last_version: "Tuesday, no, Wednesday" -> "Wednesday"


def folder():
    return os.environ.get("BUBBL_NOTES_DIR") or os.path.join(os.path.expanduser("~"), "Documents", "Bubbl")


def notes_path():
    return os.path.join(folder(), "Notes.md")


def todo_path():
    return os.path.join(folder(), "To-do.md")


_LEAD = r"^(?:(?:ok|okay|alright|so|now|hey|please|can you|could you|will you|would you|bubbl|bubble|uh|um|and)[,.!]?\s+)*"
NOTE = re.compile(_LEAD + r"(?:(?:take|make|add|write|leave|save)(?: me)? (?:a |another |one more |a quick )?note(?: for me| to myself)?(?: (?:that|of|saying|about))?|note (?:that|this|down)|note to self"
                  r"|jot (?:this |that |it )?down(?: that)?|remember to|quick note)[:,]?\s+(?P<text>.+)$", re.I)
NOTE_READ = re.compile(_LEAD + r"(?:read|tell me|what are|what'?s in|go over|list)(?: me| back)? (?:my|the) (?:quick )?notes(?: to me| back| out loud)?$|^what did i (?:just )?note$", re.I)
NOTE_ABOUT = re.compile(_LEAD + r"(?:what did i (?:note|write down|jot down|say) (?:about|on|regarding)|find (?:my |the )?notes? (?:about|on)|search my notes for|do i have (?:a |any )?notes? (?:about|on))\s+(?P<q>.+)$", re.I)
NOTE_OPEN = re.compile(_LEAD + r"(?:open|show|pull up|bring up)(?: me)? (?:my|the) (?:quick )?notes(?: file)?(?: in notepad)?$", re.I)
NOTE_DEL = re.compile(_LEAD + r"(?:delete|remove|erase|scratch|undo|take back) (?:the |my )?(?:last|latest|newest|most recent) note$", re.I)
NOTE_WHERE = re.compile(_LEAD + r"where (?:are|do you keep|did you put) my notes$", re.I)

_LIST = r"(?:my |the )?(?:to-?do|to do|todo|task|shopping|grocery)? ?list"
TODO_ADD = re.compile(_LEAD + r"(?:add|put|stick|write)\s+(?P<item>.+?)\s+(?:to|on|onto|in)\s+" + _LIST + r"$|^(?:new|add a) (?:to-?do|to do|task)[:,]?\s+(?P<item2>.+)$", re.I)
TODO_READ = re.compile(_LEAD + r"(?:what'?s|what is|read|tell me what'?s|show me|read me) (?:on |in )?" + _LIST + r"$|^(?:what do i (?:have|need) to do|what'?s left to do)$", re.I)
TODO_DONE = re.compile(_LEAD + r"(?:(?P<sure>check off|cross off|tick off)|mark|i (?:finished|did|bought|got)|done with|finished)\s+(?P<item>.+?)(?P<sure2> as (?:done|finished|complete|completed))?(?: (?:on|from) " + _LIST + r")?$", re.I)
TODO_CLEAR = re.compile(_LEAD + r"(?:clear|remove|delete|clean up)(?: all)?(?: the| my)? (?:finished|done|completed|checked|crossed off) (?:items|things|tasks|ones|to-?dos)(?: (?:on|from) " + _LIST + r")?$", re.I)
TODO_REMOVE = re.compile(_LEAD + r"(?:remove|delete|take)\s+(?P<item>.+?)\s+(?:off|from)\s+" + _LIST + r"$", re.I)
TODO_OPEN = re.compile(_LEAD + r"(?:open|show|pull up) " + _LIST + r"(?: in notepad)?$", re.I)

NOT_NOTES = re.compile(r"\b(?:sticky|post-?it|notepad|onenote|word|email|e-mail)\b", re.I)      # those go to their apps


def parse(plain):
    p = plain.strip(" .!?")
    for kind, rx in (("note_read", NOTE_READ), ("note_about", NOTE_ABOUT), ("note_open", NOTE_OPEN), ("note_del", NOTE_DEL), ("note_where", NOTE_WHERE),
                     ("todo_read", TODO_READ), ("todo_clear", TODO_CLEAR), ("todo_remove", TODO_REMOVE), ("todo_open", TODO_OPEN), ("todo_add", TODO_ADD)):
        m = rx.match(p)
        if m:
            return kind, m
    m = TODO_DONE.match(p)
    if m and (m.group("sure") or m.group("sure2") or items_matching(m.group("item"))):     # "I got milk": only when milk is on the list
        return "todo_done", m
    m = NOTE.match(p)
    if m and not NOT_NOTES.search(p.split(m.group("text"))[0] if m.group("text") in p else ""):
        text = m.group("text").strip()
        if len(text.split()) >= 1 and not (re.match(r"^(?:in|into|on|to)\b", text, re.I) and NOT_NOTES.search(text)):
            return "note", m
    return None, None


def clean(text):
    t = mailfields.last_version(text).strip().strip("\"'")
    t = re.sub(r"\s+", " ", t)
    t = t[:1].upper() + t[1:]
    return t if re.search(r"[.!?]$", t) else t + "."


# ---------------------------------------------------------------- notes
def read_notes():
    try:
        with open(notes_path(), encoding="utf-8") as f:
            return [l.rstrip("\n") for l in f if l.startswith("- ")]
    except FileNotFoundError:
        return []


def _write_lines(path, head, lines):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(head + "\n\n" + "\n".join(lines) + ("\n" if lines else ""))
    os.replace(tmp, path)


NOTES_HEAD = "# My notes\n\nWritten by Bubbl when you say \"take a note\". Yours to edit."
TODO_HEAD = "# To-do\n\nBubbl adds to this when you say \"add ... to my to-do list\". [x] means done."


def add_note(text, when=None):
    line = f"- {time.strftime('%Y-%m-%d %H:%M', time.localtime(when) if when else time.localtime())}  {text}"
    _write_lines(notes_path(), NOTES_HEAD, read_notes() + [line])
    return line


def note_text(line):
    return re.sub(r"^- \d{4}-\d{2}-\d{2} \d{2}:\d{2}\s+", "", line)


def note_when(line):
    m = re.match(r"^- (\d{4}-\d{2}-\d{2}) (\d{2}):(\d{2})", line)
    if not m:
        return ""
    h, mi = int(m.group(2)), int(m.group(3))
    day = "today" if m.group(1) == time.strftime("%Y-%m-%d") else m.group(1)
    return f"{day} at {(h % 12) or 12}:{mi:02d} {'PM' if h >= 12 else 'AM'}"


def notes_about(q):
    words = [w for w in re.findall(r"[a-z0-9']+", q.lower()) if w not in ("the", "a", "an", "my", "about", "on", "of")]
    return [l for l in read_notes() if words and all(w in note_text(l).lower() or w.rstrip("s") in note_text(l).lower() for w in words)]


def drop_last_note():
    lines = read_notes()
    if not lines:
        return None
    _write_lines(notes_path(), NOTES_HEAD, lines[:-1])
    return lines[-1]


# ---------------------------------------------------------------- to-do
def read_todo():
    try:
        with open(todo_path(), encoding="utf-8") as f:
            return [l.rstrip("\n") for l in f if re.match(r"^- \[[ xX]\] ", l)]
    except FileNotFoundError:
        return []


def item_text(line):
    return line[6:].strip()


def done(line):
    return line[3] in "xX"


def todo_add(item):
    item = mailfields.last_version(item).strip().strip(" .")
    item = item[:1].upper() + item[1:]
    lines = read_todo()
    if any(item_text(l).lower() == item.lower() and not done(l) for l in lines):
        return item, False
    _write_lines(todo_path(), TODO_HEAD, lines + [f"- [ ] {item}"])
    return item, True


def items_matching(q):
    q = re.sub(r"^(?:the|my)\s+", "", (q or "").lower().strip(" ."))
    if not q:
        return []
    lines = read_todo()
    exact = [l for l in lines if item_text(l).lower() == q]
    return exact or [l for l in lines if q in item_text(l).lower() or q.rstrip("s") in item_text(l).lower()]


def todo_mark(q):
    hits = [l for l in items_matching(q) if not done(l)] or items_matching(q)
    if not hits:
        return None
    lines = read_todo(); i = lines.index(hits[0]); lines[i] = "- [x] " + item_text(hits[0])
    _write_lines(todo_path(), TODO_HEAD, lines)
    return item_text(hits[0])


def todo_clear():
    lines = read_todo(); keep = [l for l in lines if not done(l)]
    _write_lines(todo_path(), TODO_HEAD, keep)
    return len(lines) - len(keep)


def todo_remove(q):
    hits = items_matching(q)
    if not hits:
        return None
    lines = read_todo(); lines.remove(hits[0])
    _write_lines(todo_path(), TODO_HEAD, lines)
    return item_text(hits[0])


# ---------------------------------------------------------------- a new note in Notepad
NEW_PAGE = re.compile(_LEAD + r"(?:open|start|make|create|give me)(?: me| up)? (?:a )?(?:new|blank|fresh|empty) (?:notepad|text ?edit|text file|(?:note|page|document|file|window) in (?:notepad|text ?edit))(?: (?:page|note|window|document|file))?$", re.I)      # "open a new notepad": an empty page, nothing written yet
NEW_NOTE = re.compile(_LEAD + r"(?:open|start|make|create|give me)(?: me)? (?:a )?new (?:note|notepad|text file|note in notepad|text ?edit)(?: in (?:notepad|text ?edit))?(?:,| and| then)+ (?:write|type|say|put|dictate)[:,]?\s+(?P<text>.+)$", re.I)
SAVE_AS = re.compile(_LEAD + r"save (?:it|this|that|the note|this note|the file)(?: as| and call it| called| named)\s+(?!(?:an? )?(?:visio|word|pdf|powerpoint|excel|picture|image|png|jpe?g|diagram|drawing|presentation|spreadsheet|slide)s?\b)(?P<name>.+)$", re.I)


def safe_name(name):
    n = re.sub(r"[^\w .,()-]+", "", mailfields.last_version(name)).strip(" .")
    n = re.sub(r"\s+dot\s+(txt|md)$", r".\1", n, flags=re.I)
    return (n or "Note") + ("" if re.search(r"\.(txt|md)$", n, re.I) else ".txt")
