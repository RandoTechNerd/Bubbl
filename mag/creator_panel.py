"""Settings, Recording: the switch, OBS, what shows in the video, the keyboard commands and the magic words."""
import re

from PyQt6.QtCore import QEvent, Qt, QTimer
from PyQt6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

import creator_words as W
from mag import hotkeys, offcamera
from mag.base import ff_load, ff_save

SMALL = "color:#8D9BB0; font-size:9pt; padding-bottom:3px;"
KINDS = (("Save a highlight", "keep"), ("Mark a cut", "cut"), ("Mark a retake", "retake"), ("Start a chapter", "chapter"), ("Leave a note", "note"))


class KeyButton(QPushButton):
    """Shows a combination. Click it, press the new one, and that's it. Escape leaves it as it was, Backspace takes it off."""

    def __init__(self, action, name, done):
        super().__init__(); self.action, self.name, self.done, self.combo, self.waiting = action, name, done, "", False
        self.setMinimumWidth(150); self.setFocusPolicy(Qt.FocusPolicy.ClickFocus); self.setAccessibleName(f"{name} shortcut"); self.clicked.connect(self.ask)

    def show_(self, combo): self.combo, self.waiting = combo, False; self.setText(hotkeys.said(combo) if combo else "None")

    def ask(self): self.waiting = True; self.setText("Press the keys..."); self.setFocus()

    def event(self, e):
        if self.waiting and e.type() in (QEvent.Type.ShortcutOverride, QEvent.Type.KeyPress):
            e.accept()
            if e.type() == QEvent.Type.KeyPress: self._key(e)
            return True
        return super().event(e)

    def _key(self, e):
        if e.key() == Qt.Key.Key_Escape: self.show_(self.combo); return
        if e.key() in (Qt.Key.Key_Backspace, Qt.Key.Key_Delete) and not e.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier): self.show_(""); self.done(self.action, ""); return
        got = hotkeys.from_event(e)
        if not got: return                                             # only Ctrl so far
        self.waiting = False; self.done(self.action, got)

    def focusOutEvent(self, e):
        if self.waiting: self.show_(self.combo)
        super().focusOutEvent(e)


class CreatorPanel(QWidget):
    def __init__(self, owner):
        super().__init__(); self.owner = owner; self._loading = False; v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(3); self.v = v
        def head(t): l = QLabel(t); l.setObjectName("head"); v.addWidget(l)
        def small(t): l = QLabel(t); l.setStyleSheet(SMALL); l.setWordWrap(True); v.addWidget(l); return l
        def box(t, key, first=False): c = QCheckBox(t); c.clicked.connect(lambda on, k=key: self._put(**{k: bool(on)})); v.addWidget(c); self.boxes[key] = (c, first); return c
        self.boxes = {}; head("Videos and streaming"); box("Help me with my videos and streams", "creator_ready")
        small("Say start video notes, or start recording in OBS. While you film, say cut that, take that again, that's a highlight, note and what, or new chapter and its name. No Hey Bubbl needed. The notes land next to your video, ready for your editor.")
        row = QHBoxLayout(); how = QPushButton("How it works"); how.clicked.connect(lambda: self.owner.panel.open("faq", "Making videos")); row.addWidget(how); row.addStretch(); v.addLayout(row)
        box("Start and stop notes with OBS", "creator_obs"); self.l_obs = small("")
        box("Mark lines I say twice", "creator_auto", True); box("Don't talk out loud while I film", "creator_quiet", True); box("Keep the bubble and the prompter out of my video", "creator_hide", True)
        small("Windows leaves them out of recordings and streams." if offcamera.sure() else "On newer Macs a recorder can still see them, so record one window, or put them on a screen you don't record.")
        head("Keyboard commands for videos"); small("They work in any app while the box at the top is ticked. The prompter's work while it is open. Click one, then press the keys you want. Backspace takes one off.")
        self.rows = {}
        for a, name, _ in hotkeys.ACTIONS:
            r = QHBoxLayout(); l = QLabel(name); l.setWordWrap(True); r.addWidget(l, 1); b = KeyButton(a, name, self._key); r.addWidget(b); v.addLayout(r)
            n = QLabel(""); n.setStyleSheet("color:#E8C27A; font-size:9pt; padding-bottom:2px;"); n.setWordWrap(True); n.setVisible(False); v.addWidget(n); self.rows[a] = (b, n)
        r = QHBoxLayout(); back = QPushButton("Put these back to normal"); back.clicked.connect(lambda: self._put(creator_keys={})); r.addWidget(back); r.addStretch(); v.addLayout(r)
        small("I can tell when another app has taken a shortcut for the whole computer. I can't see the ones an app uses only while you're in it, or ones a game or OBS reads for itself, so try each key once before you film.")
        head("Magic words"); small("Your own words for a tag. Pick something you'd never say by accident. By voice: when I say banana split, save a highlight.")
        self.words = QVBoxLayout(); self.words.setSpacing(3); v.addLayout(self.words)
        r = QHBoxLayout(); self.e_word = QLineEdit(); self.e_word.setPlaceholderText("banana split"); self.e_word.setAccessibleName("New magic word"); r.addWidget(self.e_word, 1); self.c_kind = QComboBox()
        for label, k in KINDS: self.c_kind.addItem(label, k)
        r.addWidget(self.c_kind); add = QPushButton("Add"); add.clicked.connect(self._add); self.e_word.returnPressed.connect(self._add); r.addWidget(add); v.addLayout(r)
        self.l_word = QLabel(""); self.l_word.setStyleSheet("color:#E8C27A; font-size:9pt;"); self.l_word.setWordWrap(True); self.l_word.setVisible(False); v.addWidget(self.l_word)
        self.timer = QTimer(self); self.timer.timeout.connect(self._obs); self.timer.start(1500)

    def _put(self, **changes):
        if self._loading: return
        if changes.get("creator_obs"): changes["creator_ready"] = True
        ff_save(changes); c = getattr(self.owner, "creator", None)
        if c is not None: c.look()
        self.load(ff_load())

    def load(self, cfg):
        self._loading = True
        try:
            for k, (c, first) in self.boxes.items(): c.setChecked(bool(cfg.get(k, first)))
            keys = hotkeys.chosen(cfg); lens = getattr(self.owner, "creator", None); lens = lens if type(lens).__name__ == "CreatorLens" else None; held = lens.keys.trouble if lens is not None and lens.keys else {}; seen = {}
            for a, name, _ in hotkeys.ACTIONS:
                b, note = self.rows[a]; b.show_(keys[a]); c = keys[a]; why = ""
                if c:
                    why = hotkeys.refuse(c) or (f"Also set for {hotkeys.NAMES[seen[c]]}. Only one of them can have it." if c in seen else "") or held.get(a, "") or (lens.probe(c) if lens is not None else "") or hotkeys.warn(c); seen.setdefault(c, a)
                note.setText(why); note.setVisible(bool(why))
            while self.words.count():
                w = self.words.takeAt(0).widget()
                if w is not None: w.setParent(None); w.deleteLater()
            mine = cfg.get("creator_words") if isinstance(cfg.get("creator_words"), dict) else {}
            for phrase, kind in mine.items():
                line = QWidget(); r = QHBoxLayout(line); r.setContentsMargins(0, 0, 0, 0); l = QLabel(f"\u201c{phrase}\u201d  {dict((k, t.lower()) for t, k in KINDS).get(kind, kind)}"); l.setTextFormat(Qt.TextFormat.PlainText); l.setWordWrap(True); r.addWidget(l, 1); b = QPushButton("Remove"); b.setAccessibleName(f"Remove {phrase}"); b.clicked.connect(lambda _, p=phrase: self._drop(p)); r.addWidget(b); self.words.addWidget(line)
            self._obs(cfg)
        finally: self._loading = False

    def _obs(self, cfg=None):
        if cfg is None and not self.isVisible(): return
        cfg = cfg or ff_load(); on = bool(cfg.get("creator_obs")); t = str(cfg.get("creator_obs_words") or "") if on else ""
        self.l_obs.setText(t if t and t != "Off." else "Looking for OBS." if on else "OBS is free recording and streaming software. With this on, the notes follow it to the hundredth of a second, pauses too."); self.l_obs.setVisible(True)

    def _key(self, action, combo):
        b, note = self.rows[action]; why = hotkeys.refuse(combo) if combo else ""
        if why: b.show_(b.combo); note.setText(why); note.setVisible(True); return            # kept as it was
        cfg = ff_load(); keys = dict(cfg.get("creator_keys") or {}) if isinstance(cfg.get("creator_keys"), dict) else {}; keys[action] = combo; self._put(creator_keys=keys)

    def _add(self):
        phrase = W._phrase(self.e_word.text()); why = W.why_not(phrase) if phrase else "Type the word first."
        self.l_word.setText(why); self.l_word.setVisible(bool(why))
        if why: return
        cfg = ff_load(); w = cfg.get("creator_words") if isinstance(cfg.get("creator_words"), dict) else {}; w = {k: v for k, v in w.items() if W._letters([k]) != W._letters([phrase])}; w[phrase] = self.c_kind.currentData(); self.e_word.setText(""); self._put(creator_words=w, creator_ready=True)

    def _drop(self, phrase):
        cfg = ff_load(); w = dict(cfg.get("creator_words") or {}); w.pop(phrase, None); self._put(creator_words=w)


_H = "<p><b style='color:#7DD3FC'>%s</b><br>%s</p>"
TUTORIAL = "".join(_H % x for x in (
    ("1. Start", "Say <b>Hey Bubbl, start video notes</b>, then record or go live with any app. With OBS, tick <i>Start and stop notes with OBS</i> in Settings, Recording, once, and the notes follow it by themselves. <b>Hey Bubbl, stop video notes</b> ends them."),
    ("2. Film", "No Hey Bubbl needed for these, just say them on their own:<br><b>Cut that</b>: the bit you just said goes.<br><b>Take that again</b>: the bad take is marked, then say the line again.<br><b>That's a highlight</b>: saves the moments around it.<br><b>New chapter, unboxing</b>: starts a chapter with that name.<br><b>Note, zoom in here</b>: a note for the edit.<br>Say a line twice and the first go is marked for you."),
    ("3. Your own magic words", "Say <b>Hey Bubbl, when I say banana split, save a highlight</b>. It works for a cut, a retake, a chapter or a note too. <b>What are my magic words</b> lists them, <b>forget the magic word banana split</b> takes one away."),
    ("4. Or use keys", "The keys are in Settings, Recording, under <i>Keyboard commands for videos</i>. Click one and press the keys you'd rather have. It tells you when another app already uses them."),
    ("5. The prompter", "Say <b>Hey Bubbl, pull up the Word document</b> and its name. Then just read: it follows your voice and waits when you go off script. <b>Put the prompter on the other screen</b>, <b>make the prompter bigger</b>, <b>go back a bit</b>, <b>close the prompter</b>. Words in [square brackets] are reminders for you, not to be read out."),
    ("6. Edit", "When you stop, a folder with your notes appears next to the video. <b>Open my video notes</b> shows it. Notes.md says when everything happened, and there's a file for Premiere, Resolve, Final Cut and VidHelm with the marks in place, and captions for CapCut. <b>Send it to VidHelm</b> puts the video and its tags straight in while VidHelm is open."),
    ("7. Chapters on YouTube", "Say <b>copy my chapters</b> and paste them into the video's description. YouTube splits the video's timeline there. It needs three or more, ten seconds or longer each."),
    ("Filmed on a phone or camera?", "Take notes on the computer while you film, and tag something early. Then say <b>my first highlight is at one minute twelve</b>, and the rest lines up."),
    ("What is kept?", "Only on this computer: your tags, when you were talking, what you asked Bubbl, and the first words of a line you said twice. No AI is used.")))
