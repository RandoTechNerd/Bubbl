"""Quick notes and the to-do list (quicknotes.py) on real files, in a scratch folder: written, read, searched, checked
off, cleared. Run: python tests\\notes_check.py"""
import os, sys, tempfile, shutil
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
tmp = tempfile.mkdtemp(prefix="bubbl_notes_"); os.environ["BUBBL_NOTES_DIR"] = tmp
import quicknotes as q
fails = total = 0
def check(name, ok, got=""):
    global fails, total
    total += 1; print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"   got {got!r}")); fails += 0 if ok else 1
try:
    check("notes live in the folder asked for", q.notes_path().startswith(tmp) and q.todo_path().startswith(tmp))
    k, m = q.parse("take a note, the meeting is Tuesday, no, Wednesday"); t = q.clean(m.group("text"))
    check("a correction keeps only the right day", t == "The meeting is Wednesday.", t)
    q.add_note(t); q.add_note(q.clean("the printer needs blue filament"))
    lines = q.read_notes()
    check("two notes written, dated", len(lines) == 2 and lines[0].startswith("- 20") and "Wednesday" in lines[0], lines)
    check("the file reads as Markdown with a heading", open(q.notes_path(), encoding="utf-8").read().startswith("# My notes"))
    check("what did I note about the meeting", len(q.notes_about("the meeting")) == 1 and "Wednesday" in q.notes_about("the meeting")[0])
    check("a word that isn't there finds nothing", q.notes_about("plumber") == [])
    gone = q.drop_last_note(); check("delete the last note takes only the last", "printer" in gone and len(q.read_notes()) == 1)
    check("note time is said in words", "today at" in q.note_when(q.read_notes()[0]))
    for said in ("add milk to my to-do list", "put call mom on my list", "add milk to my list"):
        k, m = q.parse(said); q.todo_add(m.group("item") or m.group("item2"))
    check("the to-do file uses checkbox lines", open(q.todo_path(), encoding="utf-8").read().count("- [ ] ") == 2)
    check("to-do: two items, no duplicate milk", [q.item_text(l) for l in q.read_todo()] == ["Milk", "Call mom"], q.read_todo())
    check("check off milk", q.todo_mark("milk") == "Milk" and q.done(q.read_todo()[0]))
    check("'I got milk' is a check-off once milk is on the list", q.parse("I got milk")[0] == "todo_done")
    check("clear finished items removes only done ones", q.todo_clear() == 1 and [q.item_text(l) for l in q.read_todo()] == ["Call mom"])
    check("remove call mom from my list", q.todo_remove("call mom") == "Call mom" and q.read_todo() == [])
    check("checking off something not there says no", q.todo_mark("eggs") is None)
    check("save names are safe", q.safe_name("cactus plan") == "cactus plan.txt" and q.safe_name("notes dot md") == "notes.md" and q.safe_name("a/b:c") == "abc.txt")
finally:
    shutil.rmtree(tmp, ignore_errors=True)
print(f"\n{total - fails} of {total} passed"); sys.exit(1 if fails else 0)
