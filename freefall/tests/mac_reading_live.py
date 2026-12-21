"""Reading windows on a Mac (platforms/mac/ax.py), live: opens two windows of its own (one Qt, one plain AppKit, each in a
process of its own, since a process cannot read itself through Accessibility), reads them, and closes them. Nothing is
clicked or typed. Needs the Accessibility permission for the app running it. Skipped on anything but a Mac.
Run: python tests/mac_reading_live.py"""
import os, subprocess, sys, time
if sys.platform != "darwin":
    print("skipped: not a Mac"); sys.exit(0)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
from platforms.mac import windows as w, ax

QT = r'''
import sys
from PyQt6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QPushButton, QLineEdit, QCheckBox, QTabWidget, QListWidget,
                             QLabel, QRadioButton)
app = QApplication(sys.argv)
win = QWidget(); win.setWindowTitle("Bubbl Reading Check (Qt)"); win.resize(520, 560); win.move(240, 120); lay = QVBoxLayout(win)
lay.addWidget(QLabel("Hello from the reading check")); lay.addWidget(QPushButton("Save draft"))
e = QLineEdit(); e.setPlaceholderText("Search mail"); e.setText("quarterly report"); lay.addWidget(e)
pw = QLineEdit(); pw.setEchoMode(QLineEdit.EchoMode.Password); pw.setText("hunter2secret"); pw.setAccessibleName("Password"); lay.addWidget(pw)
lay.addWidget(QCheckBox("Remember me")); lay.addWidget(QRadioButton("Weekly"))
t = QTabWidget(); t.addTab(QLabel("one"), "Inbox"); t.addTab(QLabel("two"), "Archive"); lay.addWidget(t)
l = QListWidget(); l.addItems([f"Message number {i}" for i in range(200)]); lay.addWidget(l)
d = QPushButton("Disabled thing"); d.setEnabled(False); lay.addWidget(d)
win.show(); win.raise_(); win.activateWindow(); e.setFocus(); app.exec()
'''
NATIVE = r'''
from AppKit import *
app = NSApplication.sharedApplication(); app.setActivationPolicy_(NSApplicationActivationPolicyRegular)
win = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(NSMakeRect(300, 300, 420, 260), 15, NSBackingStoreBuffered, False)
win.setTitle_("Bubbl Reading Check (AppKit)"); v = win.contentView()
b = NSButton.alloc().initWithFrame_(NSMakeRect(20, 200, 140, 32)); b.setTitle_("Send now"); b.setBezelStyle_(1); v.addSubview_(b)
t = NSTextField.alloc().initWithFrame_(NSMakeRect(20, 160, 300, 24)); t.setPlaceholderString_("Subject"); t.setStringValue_("Lunch plans"); v.addSubview_(t)
s = NSSecureTextField.alloc().initWithFrame_(NSMakeRect(20, 120, 300, 24)); s.setStringValue_("hunter2secret"); v.addSubview_(s)
p = NSPopUpButton.alloc().initWithFrame_pullsDown_(NSMakeRect(20, 70, 200, 30), False); p.addItemsWithTitles_(["Monday", "Tuesday"]); v.addSubview_(p)
win.makeKeyAndOrderFront_(None); app.activateIgnoringOtherApps_(True); win.makeFirstResponder_(t); app.run()
'''

fails = []
def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{extra}]" if extra else "")); ok or fails.append(name)

def window(code, title):
    proc = subprocess.Popen([sys.executable, "-c", code])
    for _ in range(50):
        time.sleep(0.2)
        h = next((x for x in w.top() if w.title(x) == title), 0)
        if h:
            time.sleep(0.5); return proc, h
    proc.kill(); return None, 0

if not w.trusted():
    print("FAIL the app running this has no Accessibility permission (System Settings > Privacy & Security)"); sys.exit(1)
procs = []
try:
    proc, h = window(QT, "Bubbl Reading Check (Qt)"); procs.append(proc)
    check("the Qt window opened", bool(h))
    if h:
        got = ax.controls(h, False, set(), 0); by = {(e["role"], e["name"]): e for e in got}
        check("a button", ("button", "Save draft") in by)
        check("a text box, named by its placeholder, with its value", by.get(("edit", "Search mail"), {}).get("value") == "quarterly report")
        check("a check box and a radio button", ("checkbox", "Remember me") in by and ("radio", "Weekly") in by)
        check("tabs", ("tab", "Inbox") in by and ("tab", "Archive") in by)
        rows = [e for e in got if e["role"] == "listitem"]
        check("list rows, named by their words", rows and rows[0]["name"] == "Message number 0", rows[:1])
        check("only the rows on screen, not all 200", 3 < len(rows) < 40, len(rows))
        check("a disabled button is left out", ("button", "Disabled thing") not in by)
        check("the window's own buttons are named", ("button", "Close") in by and ("button", "Minimise") in by)
        check("never the password (Qt does not mark it)", not any("hunter2" in e["name"] + e["value"] or "Password" == e["name"] for e in got))
        check("plain words only when asked for", not any(e["role"] == "text" for e in got)
              and any(e["name"] == "Hello from the reading check" for e in ax.controls(h, True, set(), 0)))
        seen = set(); ax.controls(h, False, seen, 0)
        check("what is already taken is not given twice", ax.controls(h, False, seen, 0) == [])
        if w.foreground() == h:
            check("the panel with the keyboard", ax.focus_box(h) == by[("edit", "Search mail")]["rect"], ax.focus_box(h))
            check("the words in it", ax.focused_text() == "quarterly report", repr(ax.focused_text()))
    proc, h = window(NATIVE, "Bubbl Reading Check (AppKit)"); procs.append(proc)
    check("the AppKit window opened", bool(h))
    if h:
        got = ax.controls(h, False, set(), 0); by = {(e["role"], e["name"]): e for e in got}
        check("a native button", ("button", "Send now") in by)
        check("a native text box", by.get(("edit", "Subject"), {}).get("value") == "Lunch plans")
        check("a pop-up menu is a combobox with its choice", any(e["role"] == "combobox" and e["value"] == "Monday" for e in got), got)
        check("never the secure text field", not any("hunter2" in e["name"] + e["value"] or "\uf79a" in e["value"] for e in got))
        if w.foreground() == h:
            check("focused text in a native box", ax.focused_text() == "Lunch plans", repr(ax.focused_text()))
finally:
    for p in procs:
        if p: p.kill()
print("ALL PASS" if not fails else f"{len(fails)} FAILED: {fails}")
sys.exit(1 if fails else 0)
