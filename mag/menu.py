"""The Bubbl menu (BubblePanel): welcome, FAQ, settings pages and AI keys, as one panel beside the bubble."""
import os
import sys
import time
import re
import math
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QSlider, QPushButton, QCheckBox, QRadioButton, QButtonGroup,
    QApplication, QScrollArea, QStackedWidget, QLineEdit, QComboBox, QFileDialog)
from PyQt6.QtCore import Qt, QTimer, QEvent, QPoint, QPointF, QUrl, QObject
from PyQt6.QtGui import QPainter, QBrush, QPen, QColor, QPainterPath, QCursor, QGuiApplication, QDesktopServices
from mag.base import PANEL_QSS
from mag.base import P  # noqa: E402  (the platform: its name in the words shown)
from mag.base import (
    FF_CLICKS, FF_CLICK_DEFAULTS, FF_IMPROVE, FF_MODELS, FF_PRESENCE, FF_SPEED, FF_VOICES, INK, ff_load, ff_save, log_msg,
    protect)
from mag.shelves import clips_dir
from mag import ctrltap, modelpick
from mag.panels import ff_images
from mag.paint import paint_oil, pane_glint


# Whose key is this? Told from how it starts, so a person only has to paste it. (name, address its models are served from)
KEY_KINDS = (("sk-ant-", "Claude", ""), ("sk-or-", "OpenRouter", "https://openrouter.ai/api/v1"), ("AIza", "Google Gemini", "https://generativelanguage.googleapis.com/v1beta/openai"), ("AQ.", "Google Gemini", "https://generativelanguage.googleapis.com/v1beta/openai"),
             ("gsk_", "Groq", "https://api.groq.com/openai/v1"), ("xai-", "xAI", "https://api.x.ai/v1"), ("sk-", "OpenAI", "https://api.openai.com/v1"))


WELCOME_HTML = """
<p style='font-size:13pt'><b>Welcome to Bubbl.</b></p>
<p>It already works, with no AI and nothing to sign up for. Say <b>Hey Bubbl</b> and it can <b>click, type, scroll, press keys,
open apps and websites, take screenshots, read the screen aloud, highlight things and take dictation</b>. All of that stays on this computer.</p>
<p><b style='color:#7DD3FC'>Add an AI key and it can also think.</b><br>Then it answers questions about what is on screen, works through
jobs with several steps, walks you through an app, corrects dictation, and looks at the screen as a picture when an app does not describe itself.</p>
<p><b style='color:#7DD3FC'>Which key?</b><br>We recommend <b>Claude</b>: it is what Bubbl is built and tested on, and it is the quickest.
Get a key at console.anthropic.com under API keys. It is pay as you go, a cent or two for a typical request.</p>
<p><b style='color:#7DD3FC'>Any other key works too.</b><br>Paste a key from OpenAI, OpenRouter, Google Gemini, Groq or xAI and Bubbl recognises it.
A model running on your own PC (Ollama, LM Studio) needs no key at all, just its address. These work a step at a time, so they are slower than Claude.</p>
<p style='color:#8D9BB0'>Keys are stored encrypted on this computer and are sent only to the provider you chose. You can add or change one any time: double-click the bubble.</p>
"""


FAQ_HTML = """
<p><b style='color:#7DD3FC'>How do I talk to it?</b><br>Say <b>Hey Bubbl</b>, then what you want: <i>click Save</i>, <i>type hello</i>, <i>press control S</i>, <i>scroll down</i>, or a whole sentence like <i>save this and open the settings</i>.</p>
<p><b style='color:#7DD3FC'>What does Bubbl keep and send?</b><br>It listens for <b>Hey Bubbl</b>, then stays awake for a few minutes (Settings, Voice).
Room audio stays on this computer for 1 hour, then it's deleted. In AI mode, only what you say to Bubbl goes to your AI provider. Basic mode sends nothing to AI.
<b>Clear recent audio now</b> is in Settings, Permissions.</p>
<p><b style='color:#7DD3FC'>How do I stop it?</b><br>Say <b>stop</b>, or just move the mouse. It lets go and floats back to its bubble.</p>
<p><b style='color:#7DD3FC'>Will it do something drastic on its own?</b><br>No. Send, delete, buy, publish and the like wait for you to say <b>yes</b>.</p>
<p><b style='color:#7DD3FC'>What do the colours mean?</b><br>Clear: resting. Lavender: it heard you. Amber: working. Green hop: done. Red shake: that didn't work. Blue: you took over.</p>
<p><b style='color:#7DD3FC'>Is it listening to everything?</b><br>Speech is recognised on this computer, and the sound is deleted after an hour. Only the names of the buttons on screen go to the AI, and only for commands it can't match itself. Prefer a key? Choose push to talk in Settings, Voice.</p>
<p><b style='color:#7DD3FC'>Can I move the bubble?</b><br>Drag it anywhere. Right-click it for quick settings and this menu.</p>
<p><b style='color:#7DD3FC'>How do I make it stop listening?</b><br><b>Double-click the bubble</b>, or say <b>mute</b>. It shows a crossed-out microphone and hears nothing but <i>Hey Bubbl, unmute</i>. Double-click again to bring it back.</p>
<p><b style='color:#7DD3FC'>Is there a keyboard shortcut?</b><br>Tap <b>Ctrl twice</b> to pause or unpause, <b>three times</b> to mute or unmute. Only quick taps of the key on its own count, so Ctrl+C and the like still just work. Pick another key, or turn it off, in Settings, Voice.</p>
<p><b style='color:#7DD3FC'>How do I switch to AI mode?</b><br>Right-click the bubble: the first line switches between AI and basic mode. Or say <b>AI mode</b> or <b>basic mode</b>. AI mode needs a key, in Settings, AI and API keys.</p>
<p><b style='color:#7DD3FC'>Do I have to say Hey Bubbl?</b><br>No: hold Ctrl while you talk and skip it. That's the normal way it listens (Hey Bubbl, or hold Ctrl). Right-click the bubble, Listening, to choose wake phrase only or push to talk only, or say <b>both mode</b>, <b>switch to wake phrase</b> or <b>push to talk mode</b>. Tapping Ctrl still pauses and mutes. The key is in Settings.</p>
<p><b style='color:#7DD3FC'>Can it do sums?</b><br>Yes, with no AI: <i>what's 3 plus 3</i>, <i>15 percent of 80</i>, then <i>and then times 2</i>. On screen: <i>add up the numbers in this line</i>, <i>average these</i>, <i>add them and divide by the number of items</i>. Or <i>open the calculator and do 45 times 12</i>. Say <b>type it</b> to put the answer at the cursor.</p>
<p><b style='color:#7DD3FC'>Can I tell it what it did wrong?</b><br>Say <b>Bubbl auto improve</b>, then what went wrong: <i>that took too long</i>, <i>you should have clicked Save</i>. What it just did goes with your words. With the source and an AI it can use (Claude Code, Codex, OpenCode, Gemini CLI, a local model or your AI key) it works on it, and asks before keeping the change; otherwise it saves your feedback.</p>
<p><b style='color:#7DD3FC'>Can I ask it about itself?</b><br>Yes: <i>how are you set up</i>, <i>which AI are you using</i>, <i>what do you keep</i>, <i>what have you changed about yourself</i>, <i>why did you do that</i>. It answers from this copy of Bubbl, with no AI needed for those.</p>
<p><b style='color:#7DD3FC'>How do I send a chat message by voice?</b><br>While dictating into a chat box, say <b>send message</b> at the end (or <b>end of message</b>, <b>prompt now</b>, <b>Bubbl enter</b>). Never in mail: there it asks for a yes.</p>
<p><b style='color:#7DD3FC'>Where did it go?</b><br>With <i>Rest in the taskbar</i> (on a Mac, the menu bar) on, it sinks into its icon there when idle and pops out when you call it.</p>
<p><b style='color:#7DD3FC'>What can it do?</b><br>Say <b>what can you do</b>, or <a href='bubbl:help' style='color:#7DD3FC'>open the What I can do window</a>: every group, things to say, and the shortcut keys. <b>Try it</b> there gives a short tour.</p>
<p><b style='color:#7DD3FC'>How can I support Bubbl?</b><br>It's free. You can <a href='https://buymeacoffee.com/randotechnerd' style='color:#7DD3FC'>buy RandoTechNerd a coffee</a>, and <a href='https://github.com/RandoTechNerd/Bubbl' style='color:#7DD3FC'>star the project on GitHub</a>, where ideas and fixes are welcome too.</p>
<p><b style='color:#7DD3FC'>Easter egg</b><br>Ask Bubbl who the best YouTuber is. For a real answer, say <i>no really</i>, or ask who the most popular, most subscribed or highest paid YouTuber is.</p>
"""


class WheelGuard(QObject):
    """Drop-downs and sliders take the mouse wheel only once clicked into. Otherwise the wheel scrolls the page they sit on:
    scrolling Settings past "Bubble clicks" once turned double- and triple-click to Nothing without a single click (2026-12-17)."""
    def __init__(self, page_scroll):
        super().__init__(); self.page_scroll = page_scroll
    def eventFilter(self, obj, e):
        if e.type() == QEvent.Type.Wheel and not obj.hasFocus():
            self.page_scroll(e); return True
        return False


class BubblePanel(QWidget):
    """Bubbl's menu: a big bubble wrapped around Settings (its pages are the tabs down the side) and the FAQ."""
    W, H = 760, 800
    TABS = (("general", "General"), ("voice", "Voice"), ("ai", "AI and API keys"), ("recording", "Recording"), ("permissions", "Permissions"), ("advanced", "Advanced"))

    def __init__(self, owner):
        super().__init__()
        self.owner = owner; self._drag = None; self._t0 = 0.0; self.setWindowTitle("Bubbl Menu")
        self._ruler_f = None; self._ruler_hover = False; self._ruler_drag = False; self._ruler_pts = []; self.setMouseTracking(True)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground); self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground); self.setFixedSize(self.W, self.H)
        self.setStyleSheet(PANEL_QSS); lay = QVBoxLayout(self); lay.setContentsMargins(78, 66, 78, 70); lay.setSpacing(8)
        top = QHBoxLayout(); title = QLabel("Bubbl"); title.setObjectName("title"); top.addWidget(title)
        from mag.base import BUBBL_LABEL
        ver = QLabel(BUBBL_LABEL); ver.setStyleSheet("color:#8D9BB0; font-size:9pt; padding-top:9px;"); top.addWidget(ver); top.addStretch()
        self.b_set = QPushButton("Settings"); self.b_faq = QPushButton("FAQ"); b_close = QPushButton("Close")
        for b, page in ((self.b_set, 0), (self.b_faq, 1)): b.setCheckable(True); b.clicked.connect(lambda _, n=page: self._page(n)); top.addWidget(b)
        b_close.clicked.connect(self.hide); top.addWidget(b_close); lay.addLayout(top)
        self.stack = QStackedWidget(); lay.addWidget(self.stack, 1)
        # Settings: one scrolling page for each tab. `sl` is the page being filled now.
        self._tabs = {}; self.tab_pages = QStackedWidget(); self.g_tabs = QButtonGroup(self); self.g_tabs.setExclusive(True); side = QVBoxLayout(); side.setContentsMargins(0, 8, 0, 0); side.setSpacing(4)
        for key, name in self.TABS:
            pg = QWidget(); pl = QVBoxLayout(pg); pl.setContentsMargins(0, 4, 0, 0); pl.setSpacing(3); pg.setAutoFillBackground(False)
            sa = QScrollArea(); sa.setWidgetResizable(True); sa.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff); sa.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            sa.setWidget(pg); sa.viewport().setAutoFillBackground(False); self.tab_pages.addWidget(sa)
            b = QPushButton(name); b.setObjectName("sidetab"); b.setCheckable(True); b.setCursor(Qt.CursorShape.PointingHandCursor); b.setAccessibleName(f"{name} settings"); b.clicked.connect(lambda _, k=key: self.show_tab(k))
            self.g_tabs.addButton(b); side.addWidget(b); self._tabs[key] = (b, sa, pl)
        side.addStretch(); sl = self._tabs["general"][2]
        def head(t): l = QLabel(t); l.setObjectName("head"); l.setWordWrap(True); sl.addWidget(l)
        head("Its name")
        self.e_name = QLineEdit(); self.e_name.setPlaceholderText("Bubbl"); self.e_name.setMaxLength(24)
        self.e_name.editingFinished.connect(lambda: ff_save({"name": " ".join(w[:1].upper() + w[1:] for w in self.e_name.text().split()) if self.e_name.text().strip() else ""}))
        sl.addWidget(self.e_name)
        nl = QLabel("Call it anything: Gerald, Jarvis... You say Hey and the name. After a change it asks you to say it three times, to learn how you say it. Hey Bubbl always works too.")
        nl.setWordWrap(True); nl.setStyleSheet("color:#9aa6b8; font-size:9pt;"); sl.addWidget(nl)
        sl = self._tabs["voice"][2]
        head("How it listens"); self.g_mode = QButtonGroup(self)
        for label, key in (("Hey Bubbl, or hold Ctrl and talk", 2), ("Wake phrase only: Hey Bubbl", 0), ("Push to talk only: hold Ctrl", 1)):
            rb = QRadioButton(label); self.g_mode.addButton(rb, key); rb.clicked.connect(self._save); sl.addWidget(rb)
        sl = self._tabs["general"][2]
        head("Where it rests"); self.c_rest = QCheckBox("Rest in the " + ("menu bar" if sys.platform == "darwin" else "taskbar") + " until called"); self.c_rest.clicked.connect(self._save); sl.addWidget(self.c_rest)
        b_home = QPushButton("Reset bubble position"); b_home.clicked.connect(lambda: self.owner.home.reset_home()); sl.addWidget(b_home)
        sl = self._tabs["permissions"][2]
        if P.permissions():                       # a Mac: what it has to allow (Windows asks for none of it)
            head("Permissions")
            b_perm = QPushButton("Check what macOS allows"); sl.addWidget(b_perm)
            b_perm.clicked.connect(lambda: __import__("mag.permissions", fromlist=["show_card"]).show_card(self.owner))
        sl = self._tabs["general"][2]
        head("Bubble size")
        self.s_size = QSlider(Qt.Orientation.Horizontal); self.s_size.setRange(60, 200); self.s_size.setSingleStep(5); self.s_size.setPageStep(20)
        self.s_size.setStyleSheet("QSlider{min-height:26px;} QSlider::groove:horizontal{height:6px;background:#263244;border-radius:3px;}"
                                  "QSlider::sub-page:horizontal{background:#7DD3FC;border-radius:3px;} QSlider::handle:horizontal{width:18px;margin:-7px 0;border-radius:9px;background:#EEF3F9;}")
        self.s_size.setAccessibleName("Bubble size"); sl.addWidget(self.s_size)
        self.l_size = QLabel(""); self.l_size.setStyleSheet("color:#8D9BB0; font-size:9pt;"); self.l_size.setWordWrap(True); sl.addWidget(self.l_size)
        def size_moved(v):
            v = int(round(v / 5.0) * 5); self.l_size.setText(f"{v}%" + (" (normal)" if v == 100 else "") + ". It already grows on a dense screen, so it looks the same size at any display scale.")
            ff_save({"bubble_size": v}); home = self.owner.home
            if home._rescale(force=True) and home.isVisible(): home._run(12)
        self.s_size.valueChanged.connect(size_moved)
        head("How visible it is while it works")
        self.s_presence = QSlider(Qt.Orientation.Horizontal); self.s_presence.setRange(0, 4); self.s_presence.setPageStep(1); self.s_presence.setTickInterval(1)
        self.s_presence.setStyleSheet("QSlider{min-height:26px;} QSlider::groove:horizontal{height:6px;background:#263244;border-radius:3px;}"
                                      "QSlider::sub-page:horizontal{background:#7DD3FC;border-radius:3px;} QSlider::handle:horizontal{width:18px;margin:-7px 0;border-radius:9px;background:#EEF3F9;}")
        sl.addWidget(self.s_presence)
        self.l_presence = QLabel(""); self.l_presence.setStyleSheet("color:#8D9BB0; font-size:9pt;"); self.l_presence.setWordWrap(True); sl.addWidget(self.l_presence)
        def presence_moved(v): self.l_presence.setText(FF_PRESENCE[max(0, min(4, int(v)))]); ff_save({"presence": int(v)})
        self.s_presence.valueChanged.connect(presence_moved)
        self.c_dark = QCheckBox("Dark bubble (black glass instead of clear)"); self.c_dark.clicked.connect(self._save); sl.addWidget(self.c_dark)
        sl = self._tabs["ai"][2]
        head("Speed or accuracy")
        self.s_speed = QSlider(Qt.Orientation.Horizontal); self.s_speed.setRange(0, len(FF_SPEED) - 1); self.s_speed.setPageStep(1); self.s_speed.setTickInterval(1)
        self.s_speed.setStyleSheet(self.s_presence.styleSheet()); sl.addWidget(self.s_speed)
        ends = QHBoxLayout(); a_ = QLabel("Faster"); b_ = QLabel("More accurate")
        for l_ in (a_, b_): l_.setStyleSheet("color:#8D9BB0; font-size:8.5pt;")
        ends.addWidget(a_); ends.addStretch(); ends.addWidget(b_); sl.addLayout(ends)
        self.l_speed = QLabel(""); self.l_speed.setStyleSheet("color:#8D9BB0; font-size:9pt;"); self.l_speed.setWordWrap(True); sl.addWidget(self.l_speed)
        def speed_moved(v):
            v = max(0, min(len(FF_SPEED) - 1, int(v))); label, changes = FF_SPEED[v]; self.l_speed.setText(label); changes = modelpick.for_speed(changes, ff_load()); ff_save({"speed_accuracy": v, **changes})
            self.g_model.load(ff_load())
        self.s_speed.valueChanged.connect(speed_moved)
        sl = self._tabs["general"][2]
        head("How it answers")
        self.c_simple = QCheckBox("Simple replies"); self.c_simple.clicked.connect(lambda c: ff_save({"simple": bool(c)})); sl.addWidget(self.c_simple)
        s_hint = QLabel("Short, plain answers: one sentence, no extra detail."); s_hint.setStyleSheet("color:#8D9BB0; font-size:9pt; padding-bottom:3px;"); s_hint.setWordWrap(True); sl.addWidget(s_hint)
        un_h = QLabel("When it isn't clear what kind of help you want"); un_h.setStyleSheet("color:#E6EDF7; padding-top:4px;"); un_h.setWordWrap(True); sl.addWidget(un_h)
        self.c_unclear = QComboBox()
        for label, which in (("Ask me", ""), ("Do it", "do"), ("Show me how", "show"), ("Just answer", "answer"), ("Make a window", "window")): self.c_unclear.addItem(label, which)
        self.c_unclear.activated.connect(lambda i: ff_save({"unclear_help": self.c_unclear.itemData(i) or "", "help_picks": []})); sl.addWidget(self.c_unclear)
        un_n = QLabel("Clear requests are always just done, and risky clicks still ask. Or say: default to steering."); un_n.setStyleSheet("color:#8D9BB0; font-size:9pt; padding-bottom:3px;"); un_n.setWordWrap(True); sl.addWidget(un_n)
        self.c_city = QCheckBox("Find my city by itself, for the weather"); self.c_city.clicked.connect(lambda c: ff_save({"guess_city": bool(c), **({} if c else {"city_guess": None})})); sl.addWidget(self.c_city)
        c_hint = QLabel("From your internet address, once, and only if you haven't told it. Say: my city is Seattle."); c_hint.setStyleSheet("color:#8D9BB0; font-size:9pt; padding-bottom:3px;"); c_hint.setWordWrap(True); sl.addWidget(c_hint)
        sl = self._tabs["voice"][2]
        head("Voice for spoken replies")
        self.c_speak = QCheckBox("Speak replies out loud"); self.c_speak.clicked.connect(self._save); sl.addWidget(self.c_speak)
        self.c_voice = QComboBox()
        for label, vid in FF_VOICES: self.c_voice.addItem(label, vid)
        vrow = QHBoxLayout(); vrow.addWidget(self.c_voice, 1); b_hear = QPushButton("Hear it"); vrow.addWidget(b_hear); sl.addLayout(vrow)
        self.l_voice = QLabel(""); self.l_voice.setStyleSheet("color:#8D9BB0; font-size:9pt;"); self.l_voice.setWordWrap(True); sl.addWidget(self.l_voice)
        def voice_picked(_=None):
            vid = self.c_voice.currentData() or "windows"; ff_save({"voice": vid})
            self.l_voice.setText(f"Built into {P.os_label}." if vid == "windows" else f"A natural voice that runs on this computer, fetched once when you press Hear it (about 115 MB, needs the kokoro-onnx add-on). Until then a {P.os_label} voice tuned to match speaks.")
        self.c_voice.currentIndexChanged.connect(voice_picked)
        b_hear.clicked.connect(lambda: ff_save({"voice": self.c_voice.currentData() or "windows", "voice_test": time.time()}))
        sl = self._tabs["general"][2]
        head("Bubble clicks (right-click is always the menu)")
        self.c_clicks = {}
        for key, name in (("click_double", "Double-click"), ("click_triple", "Triple-click"), ("click_middle", "Middle-click")):
            row = QHBoxLayout(); lab = QLabel(name); lab.setFixedWidth(110); row.addWidget(lab); cb = QComboBox()
            for label, act in FF_CLICKS: cb.addItem(label, act)
            cb.currentIndexChanged.connect(lambda _, k=key, c=cb: ff_save({k: c.currentData()})); row.addWidget(cb, 1); sl.addLayout(row); self.c_clicks[key] = cb
        sl = self._tabs["voice"][2]
        head("Pause and mute keys")
        tk = QLabel("Tap the key twice to pause or unpause, three times to mute or unmute. Bubbl only watches the key: it still reaches your app, and Ctrl+C, a held key or Ctrl+click never count.")
        tk.setStyleSheet("color:#8D9BB0; font-size:9pt;"); tk.setWordWrap(True); sl.addWidget(tk)
        self.cb_taps = QComboBox()
        for label, k in ctrltap.TAP_CHOICES: self.cb_taps.addItem(label, k)
        trow = QHBoxLayout(); trow.addWidget(self.cb_taps, 1); b_press = QPushButton("Press a key..."); b_press.setMinimumWidth(b_press.fontMetrics().horizontalAdvance("Press a key...") + 34); trow.addWidget(b_press); sl.addLayout(trow)
        self.l_taps = QLabel(""); self.l_taps.setStyleSheet("color:#E8C27A; font-size:9pt;"); self.l_taps.setWordWrap(True); sl.addWidget(self.l_taps)
        head("Push to talk key")
        self.cb_ptt = QComboBox()
        for k, (vks, name) in ctrltap.PTT_KEYS.items(): self.cb_ptt.addItem("Either Ctrl" if k == "either" else name[:1].upper() + name[1:], k)
        prow = QHBoxLayout(); prow.addWidget(self.cb_ptt, 1); b_press2 = QPushButton("Press a key..."); b_press2.setMinimumWidth(b_press.minimumWidth()); prow.addWidget(b_press2); sl.addLayout(prow)
        self.l_ptt = QLabel(""); self.l_ptt.setStyleSheet("color:#8D9BB0; font-size:9pt;"); self.l_ptt.setWordWrap(True); sl.addWidget(self.l_ptt)
        def taps_changed(_=None):
            ff_save({"ctrl_taps": self.cb_taps.currentData() or "both"}); self._keys_load(ff_load())
        def ptt_changed(_=None):
            ff_save({"ptt_key": self.cb_ptt.currentData() or "either"}); self._keys_load(ff_load())
        self.cb_taps.currentIndexChanged.connect(taps_changed); self.cb_ptt.currentIndexChanged.connect(ptt_changed)
        b_press.clicked.connect(lambda: self._press_a_key("ctrl_taps")); b_press2.clicked.connect(lambda: self._press_a_key("ptt_key"))
        sl = self._tabs["recording"][2]
        head("Screenshots and sticky notes")
        self.e_shots = QLineEdit(); self.e_shots.setPlaceholderText("Screenshot folder"); self.e_shots.editingFinished.connect(lambda: ff_save({"shot_dir": self.e_shots.text().strip()}))
        srow = QHBoxLayout(); srow.addWidget(self.e_shots, 1); b_pick = QPushButton("Choose"); b_open = QPushButton("Open"); srow.addWidget(b_pick); srow.addWidget(b_open); sl.addLayout(srow)
        def pick_dir():
            d = QFileDialog.getExistingDirectory(self, "Where screenshots go", self.e_shots.text() or os.path.expanduser("~"))
            if d: self.e_shots.setText(os.path.normpath(d)); ff_save({"shot_dir": os.path.normpath(d)})
        b_pick.clicked.connect(pick_dir)
        b_open.clicked.connect(lambda: (os.makedirs(self.e_shots.text(), exist_ok=True), os.startfile(self.e_shots.text())) if self.e_shots.text() else None)
        self.c_keepshots = QCheckBox("Keep every screenshot in that folder (off: only the clipboard)"); self.c_keepshots.clicked.connect(lambda c: ff_save({"keep_shots": bool(c)})); sl.addWidget(self.c_keepshots)
        b_notes = QPushButton("Show my sticky notes"); b_notes.clicked.connect(lambda: (ff_save({"bubble_request": ["notes", time.time()]}), self.hide())); sl.addWidget(b_notes)
        sl = self._tabs["general"][2]
        head("My clips (Bubbl's own clipboard)")
        self.c_clipwatch = QCheckBox(f"Work like my {P.os_label} clipboard"); self.c_clipwatch.clicked.connect(lambda c: ff_save({"clips_watch": bool(c)})); sl.addWidget(self.c_clipwatch)
        cw_hint = QLabel("Everything you copy shows up here, and a clip you click stays on the clipboard, so Ctrl+V pastes it again.")
        cw_hint.setStyleSheet("color:#8D9BB0; font-size:9pt; padding-bottom:3px;"); cw_hint.setWordWrap(True); sl.addWidget(cw_hint)
        crow = QHBoxLayout(); b_clips = QPushButton("Show my clips"); b_cdir = QPushButton("Open the clips folder")
        b_clips.clicked.connect(lambda: (self.owner.shelf.show_shelf(), self.hide())); b_cdir.clicked.connect(lambda: (os.makedirs(clips_dir(), exist_ok=True), os.startfile(clips_dir())))
        crow.addWidget(b_clips); crow.addWidget(b_cdir); sl.addLayout(crow)
        sl = self._tabs["recording"][2]
        from mag.creator_panel import TUTORIAL, CreatorPanel
        self.g_creator = CreatorPanel(self.owner); sl.addWidget(self.g_creator)            # Videos and streaming, its keyboard commands and magic words
        sl = self._tabs["ai"][2]
        head("Which AI handles harder commands"); self.g_model = modelpick.ModelPick(self._save); sl.addWidget(self.g_model)
        self.c_ai = QCheckBox("Use AI for harder requests (off = basic mode: free, local only)"); self.c_ai.clicked.connect(self._save); sl.addWidget(self.c_ai)
        self.c_spend = QCheckBox("Let AI work without asking about cost"); self.c_spend.clicked.connect(lambda c: ff_save({"ai_spend": "free" if c else "ask"})); sl.addWidget(self.c_spend)
        self.c_cost = QCheckBox("Show token use and cost after AI requests"); self.c_cost.clicked.connect(lambda c: ff_save({"show_cost": bool(c)})); sl.addWidget(self.c_cost)
        sp_h = QLabel("With it on, videos and other paid work just go ahead, and a small tag under the bubble shows what each request used and roughly what it cost. Off: Bubbl says the price of a video and waits for your yes.")
        sp_h.setStyleSheet("color:#8D9BB0; font-size:9pt; padding-bottom:3px;"); sp_h.setWordWrap(True); sl.addWidget(sp_h)
        sl = self._tabs["voice"][2]
        head("Microphone")
        mrow0 = QHBoxLayout(); b_mic = QPushButton("Microphone, level and test"); b_mic.clicked.connect(lambda: __import__("mag.mic", fromlist=["show_panel"]).show_panel()); mrow0.addWidget(b_mic); mrow0.addStretch(); sl.addLayout(mrow0)
        mic_h = QLabel("Pick the microphone, watch the level move as you talk (listening starts at the white line), set how sensitive it is, and test it with \"Hey Bubbl\".")
        mic_h.setStyleSheet("color:#8D9BB0; font-size:9pt; padding-bottom:3px;"); mic_h.setWordWrap(True); sl.addWidget(mic_h)
        sl = self._tabs["permissions"][2]
        head("Privacy")
        from mag import ready as _ready
        _ready.fill(sl, self.owner)
        b_clear = QPushButton("Clear recent audio now"); b_clear.clicked.connect(lambda: (__import__("mag.mic", fromlist=["clear_recent"]).clear_recent(), b_clear.setText("Cleared")))
        crow2 = QHBoxLayout(); crow2.addWidget(b_clear); crow2.addStretch(); sl.addLayout(crow2)
        sl = self._tabs["voice"][2]
        self.c_phones = QCheckBox("Headphone mode: talk me through everything"); self.c_phones.clicked.connect(lambda c: ff_save({"headphones": bool(c)})); sl.addWidget(self.c_phones)
        ph = QLabel("For when you can't look at the screen. Bubbl still does the work, but says each step out loud, says where you land, and reads results. Or say: headphone mode on.")
        ph.setStyleSheet("color:#8D9BB0; font-size:9pt; padding-bottom:3px;"); ph.setWordWrap(True); sl.addWidget(ph)
        sl = self._tabs["advanced"][2]
        # Marks on the screen (circles, arrows, words, diagrams): how long they stay
        self.l_marks = QLabel("Marks on the screen"); self.l_marks.setObjectName("head"); sl.addWidget(self.l_marks)
        mrow = QHBoxLayout(); ml = QLabel("Clear marks after"); ml.setWordWrap(True); mrow.addWidget(ml, 1)
        self.c_marks_ttl = QComboBox()
        for label, secs in (("Never (until I say clear)", 0), ("10 seconds", 10), ("30 seconds", 30), ("1 minute", 60), ("5 minutes", 300)):
            self.c_marks_ttl.addItem(label, secs)
        self.c_marks_ttl.currentIndexChanged.connect(lambda i: ff_save({"marks_ttl": int(self.c_marks_ttl.itemData(i) or 0)}))
        mrow.addWidget(self.c_marks_ttl); sl.addLayout(mrow)
        mh = QLabel("Circles, arrows, words and diagrams Bubbl draws over the screen. Clicks always go through them. Say clear the screen to take them off."); mh.setWordWrap(True)
        mh.setStyleSheet("color:#8D9BB0; font-size:9pt; padding-bottom:3px;"); sl.addWidget(mh)
        sl = self._tabs["permissions"][2]
        # Know me: things that help the AI understand you. Every one is off until you switch it on.
        self.l_knowme = QLabel("Know me"); self.l_knowme.setObjectName("head"); sl.addWidget(self.l_knowme)
        km = QLabel("Optional. Each one is off until you switch it on. Bubbl only reads (never changes) these, they stay on this computer, and they are only sent along with AI-mode requests. Never passwords, cookies or autofill.")
        km.setStyleSheet("color:#8D9BB0; font-size:9pt; padding-bottom:3px;"); km.setWordWrap(True); sl.addWidget(km)
        self.c_know = {}
        for key, label, note in (("know_bookmarks", "Chrome and Edge bookmarks", "Reads your bookmarks' names and web addresses. Not history, passwords, cookies or autofill."),
                                 ("know_folders", "Recent folders", "Reads the names of folders you opened lately in File Explorer, not what's in them."),
                                 ("know_apps", "Apps you have", "Reads the names of the apps in your Start menu, so a misheard name still finds the right app.")):
            cb = QCheckBox(label); cb.clicked.connect(lambda c, k=key: ff_save({k: bool(c)})); sl.addWidget(cb); self.c_know[key] = cb
            nl = QLabel(note); nl.setStyleSheet("color:#8D9BB0; font-size:9pt; padding-left:24px; padding-bottom:2px;"); nl.setWordWrap(True); sl.addWidget(nl)
        mem = QPushButton("Open my memory file"); mem.clicked.connect(lambda: (ff_save({"ui_request": {"text": "open my memory file", "t": time.time()}}), self.hide())); sl.addWidget(mem)
        mn = QLabel("In AI mode, say <b>remember that</b>, and what: Bubbl adds it to this file and reads it before answering. If you download the source, you can also ask Bubbl to improve itself. "
                    "Made something better? Please share it back and <a href='https://github.com/RandoTechNerd/Bubbl' style='color:#7DD3FC'>star the project on GitHub</a>.")
        mn.setTextFormat(Qt.TextFormat.RichText); mn.setOpenExternalLinks(True); mn.setStyleSheet("color:#8D9BB0; font-size:9pt; padding-bottom:3px;"); mn.setWordWrap(True); sl.addWidget(mn)
        self.l_memnote = mn
        sl = self._tabs["ai"][2]
        # Every key in one place: each job can use its own service. Only the main AI is needed; the others are optional.
        head("AI services")
        intro = QLabel("Each job can use its own service. The main AI is all you need; the others are optional and take over the jobs they are best at.")
        intro.setStyleSheet("color:#8D9BB0; font-size:9pt; padding-bottom:3px;"); intro.setWordWrap(True); sl.addWidget(intro)
        def sub(t): l = QLabel(t); l.setStyleSheet("color:#EEF3F9; font-weight:600; margin-top:6px;"); l.setWordWrap(True); sl.addWidget(l)
        sub("Main AI (thinking, questions and bigger jobs)")
        self.e_key = QLineEdit(); self.e_key.setEchoMode(QLineEdit.EchoMode.Password); self.e_key.setPlaceholderText("Paste an API key: Claude (recommended), OpenAI, OpenRouter, Gemini...")
        self.e_url = QLineEdit(); self.e_url.setPlaceholderText("Only for other models: their address, e.g. http://localhost:11434/v1")
        self.e_model = QLineEdit(); self.e_model.setPlaceholderText("Only for other models: the model's name, as the provider writes it")
        # A key that is in is plain to see: an orange tick and the words, right beside the box (the key itself stays hidden).
        self.l_key = QLabel(""); self.l_key.setStyleSheet("color:#FF9A3C; font-size:11pt; font-weight:600;"); self.l_key.setWordWrap(True); self.l_key.setVisible(False); sl.addWidget(self.l_key)
        for e in (self.e_key, self.e_url, self.e_model): e.editingFinished.connect(self._save); sl.addWidget(e)
        self._key_watch = QTimer(self); self._key_watch.setInterval(1000); self._key_watch.timeout.connect(lambda: self.isVisible() and self._conn_note(ff_load())); self._key_watch.start()
        self.l_conn = QLabel(""); self.l_conn.setStyleSheet("color:#8D9BB0; font-size:9pt;"); self.l_conn.setWordWrap(True); sl.addWidget(self.l_conn)
        sl = self._tabs["advanced"][2]
        # Which AI changes Bubbl's own code. The same choice by voice: "use Codex to improve yourself". Bubbl checks it when it is used.
        head("Improving itself (the source version)")
        imp_h = QLabel("When you say <i>improve yourself</i>, this is the AI that makes the change. Bubbl still tests it and asks for your yes. Or say: use Codex to improve yourself.")
        imp_h.setTextFormat(Qt.TextFormat.RichText); imp_h.setStyleSheet("color:#8D9BB0; font-size:9pt; padding-bottom:3px;"); imp_h.setWordWrap(True); sl.addWidget(imp_h)
        self.c_improve = QComboBox()
        for label, which in FF_IMPROVE: self.c_improve.addItem(label, which)
        self.c_improve.currentIndexChanged.connect(lambda i: ff_save({"improve_with": self.c_improve.itemData(i) or ""})); sl.addWidget(self.c_improve)
        sl = self._tabs["ai"][2]
        # The optional services. Each key is saved, encrypted, the moment it is pasted, and never shown again.
        self._opt = {}
        def opt_key(name, title, hint, placeholder, toggle=None):
            sub(title); h = QLabel(hint); h.setStyleSheet("color:#8D9BB0; font-size:9pt; padding-bottom:3px;"); h.setWordWrap(True); sl.addWidget(h)
            mark = QLabel(""); mark.setStyleSheet("color:#FF9A3C; font-size:11pt; font-weight:600;"); mark.setVisible(False); sl.addWidget(mark)
            e = QLineEdit(); e.setEchoMode(QLineEdit.EchoMode.Password); e.setPlaceholderText(placeholder); e.editingFinished.connect(lambda n=name: self._opt_save(n)); sl.addWidget(e)
            cb = None
            if toggle:
                cb = QCheckBox(toggle); cb.clicked.connect(lambda checked, n=name: (ff_save({n: bool(checked)}), self._opt_mark(n, ff_load()))); sl.addWidget(cb)
            self._opt[name] = (e, mark, cb, placeholder)
        opt_key("turbo", "Turbo key (optional)", "A fast service's key (Groq, Cerebras, Gemini, OpenRouter, xAI, OpenAI or Anthropic). Quick requests and look-ups use it; your main AI keeps the big jobs.",
                "Paste a fast service's key (optional)", "Use turbo")
        opt_key("jev", "JEV key (optional)", "A TypeSafe Jev key, or a Cloudflare API token for Clef. Makes quick decisions, like which button you meant.",
                "Paste a Jev key or a Cloudflare API token (optional)", "Use JEV")
        cf_l = QLabel("Cloudflare account id (for Jev on Cloudflare and Clef)"); cf_l.setStyleSheet("color:#8D9BB0; font-size:9pt;"); sl.addWidget(cf_l)       # stays in view once the box is filled
        self.e_cf = QLineEdit(); self.e_cf.setPlaceholderText("32 characters, from your Cloudflare dashboard"); sl.addWidget(self.e_cf)
        self.l_cf = QLabel(""); self.l_cf.setStyleSheet("color:#FFB86B; font-size:9pt;"); self.l_cf.setWordWrap(True); self.l_cf.setVisible(False); sl.addWidget(self.l_cf)
        self.e_cf.editingFinished.connect(self._save_cf); self.e_cf.textChanged.connect(lambda _: self._cf_note())
        sl = self._tabs["advanced"][2]
        # Which decision model makes the quick calls (which control, was that for me, which kind of output). Jev and Clef can be compared.
        head("Decision model (quick calls, and which kind of output a request wants)")
        self.c_dec = QComboBox(); self._dec_ids = ["", "cloudflare-jev", "cloudflare-clef", "cloudflare-clef-flash", "typesafe"]
        for label in ("Automatic (from the key)", "Jev on Cloudflare (typesafe/jev)", "Clef (@cf/cloudflare/clef)", "Clef flash (@cf/cloudflare/clef-flash)", "Jev direct from TypeSafe"):
            self.c_dec.addItem(label)
        self.c_dec.currentIndexChanged.connect(lambda i: ff_save({"jev_provider": self._dec_ids[i], "jev": True} if i else {"jev_provider": ""})); sl.addWidget(self.c_dec)
        sl = self._tabs["ai"][2]
        cft = QLabel("Cloudflare API token with Workers AI permission (used for Jev on Cloudflare and for Clef). Stored encrypted for your " + ("Mac account (in the Keychain)" if P.name == "mac" else "Windows account") + " only.")
        cft.setStyleSheet("color:#8D9BB0; font-size:9pt;"); cft.setWordWrap(True); sl.addWidget(cft)
        self.l_cftok = QLabel(""); self.l_cftok.setStyleSheet("color:#FF9A3C; font-size:11pt; font-weight:600;"); self.l_cftok.setVisible(False); sl.addWidget(self.l_cftok)
        crow2 = QHBoxLayout(); crow2.setSpacing(6)
        self.e_cftok = QLineEdit(); self.e_cftok.setEchoMode(QLineEdit.EchoMode.Password); self.e_cftok.setPlaceholderText("Paste your Cloudflare API token"); self.e_cftok.setAccessibleName("Cloudflare API token")
        self.e_cftok.returnPressed.connect(self._cftok_save); crow2.addWidget(self.e_cftok, 1)
        self.b_cftok_show = QPushButton("Show"); self.b_cftok_show.setCheckable(True)
        self.b_cftok_show.toggled.connect(lambda on: (self.e_cftok.setEchoMode(QLineEdit.EchoMode.Normal if on else QLineEdit.EchoMode.Password), self.b_cftok_show.setText("Hide" if on else "Show")))
        crow2.addWidget(self.b_cftok_show); sl.addLayout(crow2)
        crow3 = QHBoxLayout(); crow3.setSpacing(6)
        for label, fn in (("Save", self._cftok_save), ("Clear", self._cftok_clear)):
            b = QPushButton(label); b.clicked.connect(fn); crow3.addWidget(b)
        crow3.addStretch(1); sl.addLayout(crow3)
        self.l_cftmsg = QLabel(""); self.l_cftmsg.setWordWrap(True); self.l_cftmsg.setStyleSheet("color:#8D9BB0; font-size:9pt;"); self.l_cftmsg.setVisible(False); sl.addWidget(self.l_cftmsg)
        sl = self._tabs["advanced"][2]
        cmp_h = QLabel("Compare: the same request goes to every decision model that is set up. Each one shows its pick, how sure it is, and how long it took.")
        cmp_h.setStyleSheet("color:#8D9BB0; font-size:9pt;"); cmp_h.setWordWrap(True); sl.addWidget(cmp_h)
        self.e_cmp = QLineEdit(); self.e_cmp.setText("draw an arrow on that button"); self.e_cmp.setPlaceholderText("A request to route, e.g. make me a picture of a fox"); sl.addWidget(self.e_cmp)
        self.b_cmp = QPushButton("Compare Jev and Clef"); self.b_cmp.clicked.connect(self._compare); sl.addWidget(self.b_cmp)
        self.l_cmp = QLabel(""); self.l_cmp.setWordWrap(True); self.l_cmp.setTextFormat(Qt.TextFormat.RichText); self.l_cmp.setStyleSheet("font-size:9.5pt;"); sl.addWidget(self.l_cmp)
        self._cmp_job = None; self._cmp_poll = QTimer(self); self._cmp_poll.timeout.connect(self._compare_check)
        sl = self._tabs["ai"][2]
        # Pictures: its own row, so the key can be shown while pasting, saved, tested and cleared by hand.
        sub("Google Gemini API key, for pictures (optional)")
        ih = QLabel("Paste a Gemini API key (it starts AIza or AQ.; free at aistudio.google.com). It is stored encrypted for your " + ("Mac account (in the Keychain)" if P.name == "mac" else "Windows account") + " only. Then say: make me a picture of a red fox, or press Make a picture.")
        ih.setStyleSheet("color:#8D9BB0; font-size:9pt; padding-bottom:3px;"); ih.setWordWrap(True); sl.addWidget(ih)
        img_mark = QLabel(""); img_mark.setStyleSheet("color:#FF9A3C; font-size:11pt; font-weight:600;"); img_mark.setVisible(False); sl.addWidget(img_mark)
        img_row = QHBoxLayout(); img_row.setSpacing(6)
        self.e_img = QLineEdit(); self.e_img.setEchoMode(QLineEdit.EchoMode.Password); self.e_img.setPlaceholderText("Paste your Google Gemini API key")
        self.e_img.setAccessibleName("Google Gemini API key for pictures"); self.e_img.returnPressed.connect(self._img_save); img_row.addWidget(self.e_img, 1)
        self.b_img_show = QPushButton("Show"); self.b_img_show.setCheckable(True); self.b_img_show.setToolTip("Show or hide what you pasted")
        self.b_img_show.toggled.connect(lambda on: (self.e_img.setEchoMode(QLineEdit.EchoMode.Normal if on else QLineEdit.EchoMode.Password), self.b_img_show.setText("Hide" if on else "Show")))
        img_row.addWidget(self.b_img_show); sl.addLayout(img_row)
        img_btns = QHBoxLayout(); img_btns.setSpacing(6)
        for label, tip, fn in (("Save", "Save the key, encrypted", self._img_save), ("Test key", "Check the key with Google and pick the picture model", self._img_test),
                               ("Clear", "Remove the saved key", self._img_clear), ("Make a picture", "Open the Make a picture window", lambda: (self.hide(), self.owner.picture.open_panel()))):
            b = QPushButton(label); b.setToolTip(tip); b.clicked.connect(fn); img_btns.addWidget(b)
        sl.addLayout(img_btns)
        self.l_img = QLabel(""); self.l_img.setStyleSheet("color:#8D9BB0; font-size:9pt;"); self.l_img.setWordWrap(True); sl.addWidget(self.l_img)
        vrow = QHBoxLayout(); vrow.setSpacing(6)
        self.l_vid = QLabel("Videos: not checked yet. They use the same key, on Google's paid tier (about 7 cents a second at 720p)."); self.l_vid.setWordWrap(True)
        self.l_vid.setStyleSheet("color:#8D9BB0; font-size:9pt;"); vrow.addWidget(self.l_vid, 1)
        b_vid = QPushButton("Test videos"); b_vid.setToolTip("Check whether this key can make videos (nothing is made or charged)"); b_vid.clicked.connect(self._vid_test); vrow.addWidget(b_vid)
        sl.addLayout(vrow); self._vid_job = None; self._vid_poll = QTimer(self); self._vid_poll.timeout.connect(self._vid_check)
        self._opt["image"] = (self.e_img, img_mark, None, "Paste your Google Gemini API key")
        self._img_job = None; self._img_poll = QTimer(self); self._img_poll.timeout.connect(self._img_check)
        sl = self._tabs["voice"][2]
        note = QLabel("Listening choice applies next time Bubbl starts."); note.setStyleSheet("color:#8D9BB0; font-size:9pt;"); note.setWordWrap(True); sl.addWidget(note)
        tune = QPushButton("Voice setup: one minute, tunes it to your voice and room"); tune.clicked.connect(lambda: (ff_save({"setup_request": time.time()}), self.hide())); sl.addWidget(tune)
        sl = self._tabs["advanced"][2]
        head("The lens (OK Zoomer)")
        lens = QPushButton("Lens settings (shape, size, hotkeys)"); lens.clicked.connect(lambda: (self.hide(), self.owner.show_settings())); sl.addWidget(lens)
        for _, _, pl in self._tabs.values(): pl.addStretch()
        for cb in self.tab_pages.findChildren(QComboBox): cb.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon); cb.setMinimumContentsLength(12)      # a long choice never makes the page wider than its tab
        sp = QWidget(); sp.setAutoFillBackground(False); sh = QHBoxLayout(sp); sh.setContentsMargins(0, 0, 0, 0); sh.setSpacing(18); left = QWidget(); left.setLayout(side); left.setFixedWidth(150); sh.addWidget(left); sh.addWidget(self.tab_pages, 1)
        self.stack.addWidget(sp); self.show_tab("general")
        # FAQ page
        faq = QLabel(FAQ_HTML); faq.setWordWrap(True); faq.setTextFormat(Qt.TextFormat.RichText); faq.setAlignment(Qt.AlignmentFlag.AlignTop)
        faq.setOpenExternalLinks(False); faq.linkActivated.connect(lambda href: (self.hide(), self.owner.help.open_popup()) if href == "bubbl:help" else QDesktopServices.openUrl(QUrl(href)))
        fq = QWidget(); fl = QVBoxLayout(fq); fl.setContentsMargins(0, 0, 0, 0); fl.setSpacing(3); fl.addWidget(faq); fh = QLabel("Making videos"); fh.setObjectName("head"); fl.addWidget(fh)
        ft = QLabel(TUTORIAL); ft.setWordWrap(True); ft.setTextFormat(Qt.TextFormat.RichText); fl.addWidget(ft); fl.addStretch(); fq.setAutoFillBackground(False)        # the short tutorial for people who film or stream
        sa = QScrollArea(); sa.setWidgetResizable(True); sa.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff); sa.setWidget(fq); sa.viewport().setAutoFillBackground(False); faq.setAutoFillBackground(False); self.stack.addWidget(sa)
        # Welcome page: shown once, the first time Bubbl runs with no model connected
        wp = QWidget(); wl = QVBoxLayout(wp); wl.setContentsMargins(0, 4, 0, 0); wl.setSpacing(8)
        wtext = QLabel(WELCOME_HTML); wtext.setWordWrap(True); wtext.setTextFormat(Qt.TextFormat.RichText); wtext.setAlignment(Qt.AlignmentFlag.AlignTop)
        wa = QScrollArea(); wa.setWidgetResizable(True); wa.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff); wa.setWidget(wtext); wa.viewport().setAutoFillBackground(False); wtext.setAutoFillBackground(False); wl.addWidget(wa, 1)
        row = QHBoxLayout(); b_add = QPushButton("Add a key"); b_later = QPushButton("Not now, use it without AI"); row.addWidget(b_add); row.addWidget(b_later); wl.addLayout(row)
        b_add.clicked.connect(lambda: (self._page(0), self._show_section("ai"), self.e_key.setFocus())); b_later.clicked.connect(self.hide); self.stack.addWidget(wp)
        self.timer = QTimer(self); self.timer.timeout.connect(self.update)

    def _guard_wheels(self):
        """Every drop-down and slider in the menu: the wheel scrolls the page unless the control has been clicked into."""
        self._wheel_guard = getattr(self, "_wheel_guard", None) or WheelGuard(self.wheelEvent)
        for w in self.findChildren(QComboBox) + self.findChildren(QSlider):
            if not w.property("wheel_guarded"):
                w.setFocusPolicy(Qt.FocusPolicy.StrongFocus); w.installEventFilter(self._wheel_guard); w.setProperty("wheel_guarded", True)

    def show_tab(self, key):
        """Turn Settings to one of its tabs. Each keeps its own place in its scroll."""
        b, area, _ = self._tabs[key]; b.setChecked(True); self.tab_pages.setCurrentWidget(area); self._ruler_f = None; self.update()

    def _page(self, n): self.stack.setCurrentIndex(n); self.b_set.setChecked(n == 0); self.b_faq.setChecked(n == 1)

    def _load(self):
        cfg = ff_load()
        self.g_mode.button({"wake": 0, "ptt": 1, "both": 2}[ctrltap.listen_mode(cfg)]).setChecked(True); self.g_model.load(cfg); self.g_creator.load(cfg)
        self.c_dark.setChecked(str(cfg.get("bubble", "clear")).lower() == "dark"); self.c_ai.setChecked(bool(cfg.get("ai", True))); self.c_speak.setChecked(bool(cfg.get("speak", True))); self.c_rest.setChecked(cfg.get("rest") == "taskbar")
        try: lvl = max(0, min(4, int(cfg.get("presence", 2))))
        except (TypeError, ValueError): lvl = 2
        self.s_presence.blockSignals(True); self.s_presence.setValue(lvl); self.s_presence.blockSignals(False); self.l_presence.setText(FF_PRESENCE[lvl])
        try: pct = max(60, min(200, int(round(float(cfg.get("bubble_size", 100))))))
        except (TypeError, ValueError): pct = 100
        self.s_size.blockSignals(True); self.s_size.setValue(pct); self.s_size.blockSignals(False)
        self.l_size.setText(f"{pct}%" + (" (normal)" if pct == 100 else "") + ". It already grows on a dense screen, so it looks the same size at any display scale.")
        try: spd = max(0, min(len(FF_SPEED) - 1, int(cfg.get("speed_accuracy", 2))))
        except (TypeError, ValueError): spd = 2
        self.s_speed.blockSignals(True); self.s_speed.setValue(spd); self.s_speed.blockSignals(False); self.l_speed.setText(FF_SPEED[spd][0])
        vids = [v for _, v in FF_VOICES]; self.c_voice.blockSignals(True); self.c_voice.setCurrentIndex(vids.index(cfg.get("voice")) if cfg.get("voice") in vids else 0); self.c_voice.blockSignals(False)
        self.l_voice.setText(f"Built into {P.os_label}." if (cfg.get("voice") or "windows") == "windows" else f"A natural voice that runs on this computer, fetched once when you press Hear it (about 115 MB, needs the kokoro-onnx add-on). Until then a {P.os_label} voice tuned to match speaks.")
        self._keys_load(cfg)
        acts = [a for _, a in FF_CLICKS]
        for key, cb in self.c_clicks.items():
            cb.blockSignals(True); cb.setCurrentIndex(acts.index(cfg.get(key, FF_CLICK_DEFAULTS[key])) if cfg.get(key, FF_CLICK_DEFAULTS[key]) in acts else 0); cb.blockSignals(False)
        self.e_shots.setText(cfg.get("shot_dir") or os.path.join(os.path.expanduser("~"), "Pictures", "Bubbl", "Screenshots")); self.c_keepshots.setChecked(bool(cfg.get("keep_shots", True))); self.c_clipwatch.setChecked(bool(cfg.get("clips_watch", True))); self.e_name.setText(str(cfg.get("name") or ""))
        self.e_key.setText(""); self.e_url.setText(cfg.get("brain_url", "")); self.e_model.setText(cfg.get("brain_model", "")); self._conn_note(cfg)
        self.c_simple.setChecked(bool(cfg.get("simple", False))); self.c_city.setChecked(cfg.get("guess_city") is not False); self.c_unclear.setCurrentIndex(max(0, self.c_unclear.findData(cfg.get("unclear_help") or ""))); self.c_phones.setChecked(bool(cfg.get("headphones", False)))
        for k, cb in getattr(self, "c_know", {}).items(): cb.setChecked(bool(cfg.get(k, False)))
        if hasattr(self, "c_marks_ttl"):
            want = int(cfg.get("marks_ttl", 0) or 0); i = max(0, self.c_marks_ttl.findData(want))
            self.c_marks_ttl.blockSignals(True); self.c_marks_ttl.setCurrentIndex(i); self.c_marks_ttl.blockSignals(False)
        self.c_spend.setChecked(cfg.get("ai_spend", "free") != "ask"); self.c_cost.setChecked(bool(cfg.get("show_cost", True)))
        if hasattr(self, "c_improve"):
            i = max(0, self.c_improve.findData(cfg.get("improve_with") or ("custom" if cfg.get("self_edit_cmd") else "")))
            self.c_improve.blockSignals(True); self.c_improve.setCurrentIndex(i); self.c_improve.blockSignals(False)
        for name in self._opt: self._opt[name][0].setText(""); self._opt_mark(name, cfg)
        self.e_cf.setText(str(cfg.get("cf_account") or "")); self._cf_note()
        self.c_dec.blockSignals(True); self.c_dec.setCurrentIndex(self._dec_ids.index(cfg.get("jev_provider", "")) if cfg.get("jev_provider", "") in self._dec_ids else 0); self.c_dec.blockSignals(False)
        self.e_cftok.setText(""); self._cftok_say(""); self._cftok_mark(cfg)
        self._shown = self._form()                  # what this page shows now: _save writes only what is changed from here

    # What else is written beside each optional key when a new one is saved. Bubbl works out the rest from how the key starts.
    OPT_EXTRA = {"turbo": {"turbo_url": "", "turbo_model": "", "turbo": True}, "jev": {"jev_provider": "", "jev": True}, "image": {"image_model": ""}}

    def _cftok_mark(self, cfg):
        has = bool(cfg.get("cf_token")); self.l_cftok.setText("\u2713  Token entered"); self.l_cftok.setVisible(has)
        self.e_cftok.setPlaceholderText("Saved and hidden. Paste a new one to replace it." if has else "Paste your Cloudflare API token")

    def _cftok_say(self, words): self.l_cftmsg.setText(words); self.l_cftmsg.setVisible(bool(words))

    def _cftok_save(self):
        t = self.e_cftok.text().strip()
        if not t or " " in t: self._cftok_say("Paste the token first."); return
        enc = protect(t)
        if not enc: self._cftok_say(f"{P.os_label} could not encrypt the token, so it was not saved."); return
        self.e_cftok.setText(""); self.b_cftok_show.setChecked(False); ff_save({"cf_token": enc}); self._cftok_mark(ff_load())
        self._cftok_say("Token saved. Compare, in Advanced, tries it." if ff_load().get("cf_account") else "Token saved. Add your Cloudflare account id above too.")

    def _cftok_clear(self):
        self.e_cftok.setText(""); ff_save({"cf_token": ""}); self._cftok_mark(ff_load()); self._cftok_say("Token removed.")

    def _compare(self):
        """Every decision model that is set up, asked which output the request wants, side by side (on a thread)."""
        if self._cmp_job: return
        text = self.e_cmp.text().strip() or "draw an arrow on that button"
        try:
            ff_images(); import outputs
        except Exception as e: self.l_cmp.setText(f"The routing module did not load ({type(e).__name__})."); return
        import threading
        box = {"text": text}; self._cmp_job = box; self.b_cmp.setEnabled(False); self.l_cmp.setText("Asking each decision model...")
        def work():
            try: box["rows"] = outputs.compare(text); box["rule"] = outputs._rules(text)[0] or "unsure"
            except Exception as ex: box["err"] = f"{type(ex).__name__}: {ex}"
            box["done"] = True
        threading.Thread(target=work, daemon=True).start(); self._cmp_poll.start(150)

    def _compare_check(self):
        box = self._cmp_job
        if not box or not box.get("done"): return
        self._cmp_job = None; self._cmp_poll.stop(); self.b_cmp.setEnabled(True)
        if box.get("err"): self.l_cmp.setText(f"Compare failed: {box['err']}"); return
        esc = lambda t: str(t).replace("&", "&amp;").replace("<", "&lt;")
        rows = "".join(f"<tr><td style='padding:2px 10px 2px 0'>{esc(r['label'].split(' (')[0])}</td>" + (f"<td style='padding:2px 10px 2px 0'><b>{esc(r['kind'])}</b></td><td style='padding:2px 10px 2px 0'>{r['conf'] * 100:.0f}%</td><td>{r['ms']:.0f} ms</td>" if r["kind"] else f"<td colspan='3' style='color:#8D9BB0'>{esc(r['error'])}</td>") + "</tr>" for r in box["rows"])
        self.l_cmp.setText(f"<div>Rules alone: <b>{esc(box['rule'])}</b></div><table>{rows}</table>")

    def _img_save(self):
        """Store the pasted Gemini key with DPAPI, empty the box, and check it with Google in the background."""
        k = self.e_img.text().strip()
        if not k: self.l_img.setText("Paste a key first."); return
        if " " in k or not k.startswith(("AIza", "AQ.")): self.l_img.setText("That doesn't look like a Gemini key. They start with AIza or AQ."); return
        enc = protect(k)
        if not enc: self.l_img.setText(f"{P.os_label} could not encrypt the key, so it was not saved."); return
        self.e_img.setText(""); self.b_img_show.setChecked(False); ff_save({"image_key": enc, "image_model": "", "images": True}); self._opt_mark("image", ff_load())
        self.l_img.setText("Saved. Checking it with Google..."); self._img_test(k)

    def _img_test(self, k=None):
        """Test the key in the box, or else the saved one. The answer comes back on a thread, so the menu never freezes."""
        if self._img_job: return
        try: im = ff_images()
        except Exception as e: self.l_img.setText(f"The picture module did not load ({type(e).__name__})."); return
        k = k if isinstance(k, str) and k else (self.e_img.text().strip() or im.key())
        if not k: self.l_img.setText("No key saved yet. Paste one above, then press Save."); return
        import threading
        box = {}; self._img_job = box; self.l_img.setText("Testing the key with Google...")
        def work():
            try: box["out"] = im.test_key(k)
            except Exception as ex: box["out"] = (False, f"Test failed: {type(ex).__name__}", "")
        threading.Thread(target=work, daemon=True).start(); self._img_poll.start(150)

    def _img_check(self):
        box = self._img_job
        if not box or "out" not in box: return
        self._img_job = None; self._img_poll.stop(); ok, words, model = box["out"]
        if ok and ff_load().get("image_key"): ff_save({"image_model": model, "images": True})
        self.l_img.setStyleSheet("color:%s; font-size:9pt;" % ("#8BE0A4" if ok else "#FFB86B")); self.l_img.setText(words)

    def _vid_test(self):
        if self._vid_job: return
        try: ff_images(); import videos
        except Exception as e: self.l_vid.setText(f"Videos: the video module did not load ({type(e).__name__})."); return
        import threading
        box = {}; self._vid_job = box; self.l_vid.setStyleSheet("color:#8D9BB0; font-size:9pt;"); self.l_vid.setText("Videos: checking with Google...")
        def work():
            try: box["out"] = videos.check()
            except Exception as ex: box["out"] = (False, f"check failed: {type(ex).__name__}")
        threading.Thread(target=work, daemon=True).start(); self._vid_poll.start(150)

    def _vid_check(self):
        box = self._vid_job
        if not box or "out" not in box: return
        self._vid_job = None; self._vid_poll.stop(); ok, words = box["out"]
        self.l_vid.setStyleSheet("color:%s; font-size:9pt;" % ("#8BE0A4" if ok else "#FFB86B")); self.l_vid.setText("Videos: " + words)

    def _img_clear(self):
        self.e_img.setText(""); ff_save({"image_key": "", "image_model": ""}); self._opt_mark("image", ff_load())
        self.l_img.setStyleSheet("color:#8D9BB0; font-size:9pt;"); self.l_img.setText("Key removed. Pictures are off until you add one again.")

    def _opt_mark(self, name, cfg):
        """Show whether an optional key is saved (never the key itself) and keep its Use box in step with it."""
        e, mark, cb, placeholder = self._opt[name]; has = bool(cfg.get(name + "_key")); on = bool(cfg.get(name, has)) if cb is not None else True
        if cb is not None: cb.blockSignals(True); cb.setChecked(on and has); cb.setEnabled(has); cb.blockSignals(False)
        mark.setText("\u2713  Key entered" + ("" if on else " (turned off)")); mark.setVisible(has)
        e.setPlaceholderText("Your key is saved and hidden. Paste a new one here to replace it." if has else placeholder)

    def _opt_save(self, name):
        """A pasted optional key is stored encrypted, like the main key, and the box is emptied straight away."""
        e = self._opt[name][0]; key = e.text().strip()
        if not key: return
        e.setText(""); ff_save({name + "_key": protect(key), **self.OPT_EXTRA[name]}); self._opt_mark(name, ff_load())

    def _cf_note(self):
        """A gentle word when the Cloudflare account id does not look like one (32 of the characters 0 to 9 and a to f)."""
        t = self.e_cf.text().strip(); bad = bool(t) and not re.fullmatch(r"[0-9a-fA-F]{32}", t)
        self.l_cf.setText("That does not look like a Cloudflare account id: it is 32 characters, only 0 to 9 and a to f. You can copy it from the right-hand side of your Cloudflare dashboard." if bad else "")
        self.l_cf.setVisible(bad)

    def _save_cf(self):
        ff_save({"cf_account": self.e_cf.text().strip()}); self._cf_note()

    def _key_mark(self, cfg):
        has = bool(cfg.get("claude_key") or cfg.get("brain_key")); ok = cfg.get("key_ok")
        who = (cfg.get("brain_name") or "another model") if cfg.get("brain_url") else "Claude"
        if not has: self.l_key.setVisible(False); self.e_key.setPlaceholderText("Paste an API key: Claude (recommended), OpenAI, OpenRouter, Gemini..."); return
        if ok is False: self.l_key.setStyleSheet("color:#F87171; font-size:11pt; font-weight:600;"); self.l_key.setText(f"\u2715  A key is entered for {who}, but " + (f"it isn't connected: {cfg['key_note']}" if cfg.get("key_note") else "it was not accepted"))
        else:
            self.l_key.setStyleSheet("color:#FF9A3C; font-size:11pt; font-weight:600;")
            self.l_key.setText(f"\u2713  Key entered for {who}" + (" and working" if ok is True else ": checking it now") + ("" if cfg.get("ai", True) else " (resting: basic mode is on)"))
        self.l_key.setVisible(True); self.e_key.setPlaceholderText("Your key is saved and hidden. Paste a new one here to replace it.")

    def _conn_note(self, cfg):
        self._key_mark(cfg)
        if not cfg.get("ai", True):
            self.l_conn.setText("Basic mode: no AI is used and nothing is sent anywhere. Clicking, typing, dictation, keys, windows, screenshots and mapping all still work. Your key is kept for when you switch back."); return
        if cfg.get("brain_url"):
            who = cfg.get("brain_name") or "another model"
            if cfg.get("key_ok") is True: t = f"Connected and verified: {cfg.get('brain_model') or 'a model'} from {who}. It uses the same tools Claude does, if the model supports tools; if not, it works a step at a time."
            elif cfg.get("key_ok") is False: t = f"Not connected to {who}: {cfg.get('key_note') or 'check the key, the address and the model name'}."
            else: t = f"Saved for {who}. Checking it now: the bubble will turn orange when it connects."
        elif cfg.get("claude_key") and cfg.get("key_ok") is True: t = f"Connected and verified: {cfg.get('key_note') or 'Claude'} with your API key. The bubble flashes orange when it connects."
        elif cfg.get("claude_key") and cfg.get("key_ok") is False: t = f"A key is saved, but it isn't connected: {cfg['key_note']}." + (" Trying again each minute." if "reach" in cfg["key_note"] else "") if cfg.get("key_note") else "A key is saved, but it was not accepted. Check it and paste it again."
        elif cfg.get("claude_key"): t = "Key saved. Checking it now: the bubble will say when it is connected."
        elif os.environ.get("ANTHROPIC_API_KEY"): t = "Connected: Claude with an API key (fast, works step by step)."
        else: t = "No key set: using the claude command-line tool if it is installed. That works, at about 15 seconds a step."
        self.l_conn.setText(t)

    def _keys_load(self, cfg, refusal=""):
        """The pause and mute key and the push to talk key as saved, with what to know about them."""
        choice = cfg.get("ctrl_taps") or "both"; ids = [self.cb_taps.itemData(i) for i in range(self.cb_taps.count())]
        for w in (self.cb_taps, self.cb_ptt): w.blockSignals(True)
        if str(choice).startswith("vk:"):
            label = "Key: " + ctrltap.tap_label(choice, cfg)
            if choice in ids: self.cb_taps.setItemText(ids.index(choice), label)
            else: self.cb_taps.addItem(label, choice); ids.append(choice)
        self.cb_taps.setCurrentIndex(ids.index(choice) if choice in ids else 0)
        pids = [self.cb_ptt.itemData(i) for i in range(self.cb_ptt.count())]; pk = cfg.get("ptt_key") or "either"
        if str(pk).startswith("vk:"):
            plabel = "Key: " + ctrltap.ptt_key(cfg)[1]
            if pk in pids: self.cb_ptt.setItemText(pids.index(pk), plabel)
            else: self.cb_ptt.addItem(plabel, pk); pids.append(pk)
        self.cb_ptt.setCurrentIndex(pids.index(pk) if pk in pids else 0)
        for w in (self.cb_taps, self.cb_ptt): w.blockSignals(False)
        if self.g_mode.button(1): self.g_mode.button(1).setText(f"Push to talk only: hold {ctrltap.ptt_key(cfg)[1]}")
        if self.g_mode.button(2): self.g_mode.button(2).setText(f"Hey Bubbl, or hold {ctrltap.ptt_key(cfg)[1]} and talk")
        notes = [refusal] if refusal else []
        _, why = ctrltap.watched(cfg)
        if why: notes.append(why)
        try: found = ctrltap.conflicts()
        except Exception: found = []
        c = ctrltap.conflict_note(cfg, found)
        if c: notes.append(c)
        if choice == "ralt": notes.append("Some keyboards use Right Alt as AltGr, to type letters like \u00e9 or \u20ac.")
        if choice == "scroll": notes.append("Scroll Lock still turns its light on and off: three taps leave it on, so tap once more.")
        self.l_taps.setText(" ".join(notes)); self.l_taps.setVisible(bool(notes))
        pname = ctrltap.ptt_key(cfg)[1]; same = set(ctrltap.ptt_key(cfg)[0]) & set(ctrltap.tap_vks(choice))
        self.l_ptt.setText((f"Hold {pname} to talk. Tap twice to pause, three times to mute." if same else f"Hold {pname} by itself while you speak.")
                           + " Used when How it listens is Push to talk. Pressed with another key (Ctrl+C) or a click, it doesn't count.")

    def _press_a_key(self, which="ctrl_taps"):
        """Pick any single key by pressing it, for pause and mute or for push to talk. Keys that type or close things are refused, with the reason."""
        from PyQt6.QtWidgets import QDialog
        from PyQt6.QtGui import QKeySequence
        from platforms import P
        title = "Push to talk key" if which == "ptt_key" else "Pause and mute key"
        dlg = QDialog(self); dlg.setWindowTitle(title); dlg.setStyleSheet(self.styleSheet()); dlg.setMinimumWidth(320)
        v = QVBoxLayout(dlg); msg = QLabel("Press the key to hold while you speak." if which == "ptt_key" else "Press the key to tap: twice to pause, three times to mute."); msg.setWordWrap(True); v.addWidget(msg)
        b = QPushButton("Cancel"); b.clicked.connect(dlg.reject); b.setFocusPolicy(Qt.FocusPolicy.NoFocus); v.addWidget(b)
        side = {0x10: ((0xA0, "Left Shift"), (0xA1, "Right Shift")), 0x11: ((0xA2, "Left Ctrl"), (0xA3, "Right Ctrl")), 0x12: ((0xA4, "Left Alt"), (0xA5, "Right Alt"))}
        def key(e):
            vk = P.vk_from_native(int(e.nativeVirtualKey())); name = QKeySequence(e.key()).toString() or hex(vk)
            if vk in side:
                for svk, sname in side[vk]:
                    if P.is_key_down(svk): vk, name = svk, sname
            why = ctrltap.refused(vk)
            if why:
                msg.setText(f"Not {name}: {why}, so using it would get in the way. Press another key."); return
            ff_save({which: f"vk:{vk:02X}", which + "_name": name}); dlg.accept()
        dlg.keyPressEvent = key
        dlg.exec(); self._keys_load(ff_load())

    def _form(self):
        return {"mode": {0: "wake", 1: "ptt", 2: "both"}.get(self.g_mode.checkedId(), "both"), "model": self.g_model.chosen(),
                "ai": self.c_ai.isChecked(), "speak": self.c_speak.isChecked(), "dark": self.c_dark.isChecked(),
                "rest": "taskbar" if self.c_rest.isChecked() else "float", "brain_url": self.e_url.text().strip(), "brain_model": self.e_model.text().strip()}

    def _save(self):
        # Only what was changed on this page since it was shown. Writing every control back put an out-of-date value over one
        # changed meanwhile by voice or the right-click menu: the listening mode or AI mode, without anyone choosing it (2026-12-20).
        form = self._form(); shown = getattr(self, "_shown", None) or {}; before = ff_load()
        changes = {k: v for k, v in form.items() if k != "dark" and v != shown.get(k)}
        if form["dark"] != shown.get("dark"):
            changes["bubble"] = "dark" if form["dark"] else ("clear" if str(before.get("bubble", "clear")).lower() == "dark" else before.get("bubble", "clear"))
        self._shown = form
        key = self.e_key.text().strip()
        if key:
            # Any provider's key: who it belongs to is read from how it starts. Never kept or shown in the clear.
            kind = next((k for k in KEY_KINDS if key.startswith(k[0])), None); self.e_key.setText("")
            if kind and kind[1] == "Claude": changes.update({"claude_key": protect(key), "brain_url": "", "brain_model": "", "brain_name": ""}); self.e_url.setText(""); self.e_model.setText("")
            else:
                changes["brain_key"] = protect(key); changes["brain_name"] = kind[1] if kind else "your provider"
                if kind and not changes.get("brain_url", before.get("brain_url", "")): changes["brain_url"] = kind[2]; self.e_url.setText(kind[2])
        if key or any(k in changes and changes[k] != (bool(before.get(k, True)) if k == "ai" else before.get(k, "")) for k in ("brain_url", "brain_model", "ai")): changes["key_ok"] = None     # Bubbl checks it and says so
        if changes: ff_save(changes)
        self._conn_note(ff_load())
        if "mode" in changes: self._keys_load(ff_load())        # push to talk takes its key out of pause and mute: say so

    def open(self, page="settings", section=None):
        self._guard_wheels(); self._load(); self._page({"faq": 1, "welcome": 2}.get(page, 0))
        if section:
            QTimer.singleShot(250, lambda: self._show_section(section))
        if not self.isVisible():
            scr = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen(); a = scr.availableGeometry(); home = self.owner.home
            x = (home.x() + home.W // 2 - self.W // 2) if home.isVisible() else a.center().x() - self.W // 2
            self.move(max(a.left(), min(a.right() - self.W, x)), max(a.top(), a.bottom() - self.H - 90)); self._t0 = time.monotonic(); self.setWindowOpacity(0.0)
        self.show(); self.raise_(); self.activateWindow(); self.timer.start(33)

    def fit_screen(self):
        """After a screen change: back inside the screen it is on (shorter if the screen is now shorter than the menu)."""
        scr = QGuiApplication.screenAt(self.geometry().center()) or QGuiApplication.primaryScreen(); a = scr.availableGeometry()
        h = min(self.H, a.height()); self.setFixedSize(self.W, h)
        self.move(max(a.left(), min(a.right() - self.W + 1, self.x())), max(a.top(), min(a.bottom() - h + 1, self.y())))

    def _show_section(self, section):
        """Turn to the tab a section is on ("ai", "pictures", "knowme"), scroll to it and outline its heading for a moment."""
        want = {"ai": "AI services", "pictures": "Google Gemini API key, for pictures", "knowme": "Know me", "videos": "Videos and streaming", "video keys": "Keyboard commands for videos"}.get(section, section)
        lab = next((l for l in self.findChildren(QLabel) if l.objectName() == "head" and l.text().strip().lower().startswith(want.lower())), None) \
            or next((l for l in self.findChildren(QLabel) if want.lower() in l.text().lower() and len(l.text()) < 120), None)
        area = next((a for a in self.findChildren(QScrollArea) if lab is not None and a.widget() is not None and a.widget().isAncestorOf(lab)), None)
        if lab is None or area is None: return
        tab = next((k for k, (_, a, _l) in self._tabs.items() if a is area), None)
        if tab: self.show_tab(tab); QApplication.processEvents()                                    # its page is laid out once it is the one in front
        y = lab.mapTo(area.widget(), QPoint(0, 0)).y()
        area.verticalScrollBar().setValue(max(0, y - 40)); area.horizontalScrollBar().setValue(0)     # up and down only: never shift the page sideways
        old = lab.styleSheet()
        lab.setStyleSheet(old + "background:rgba(125,211,252,70); border-radius:6px;")              # a tint, not a border: nothing changes size
        QTimer.singleShot(2600, lambda: lab.setStyleSheet(old))

    def hideEvent(self, e): self.timer.stop(); super().hideEvent(e)
    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape: self.hide()

    def paintEvent(self, event):
        try:
            now = time.monotonic(); grow = min(1.0, (now - self._t0) / 0.22); self.setWindowOpacity(min(1.0, grow * 1.3))
            p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing); c = QPointF(self.W / 2.0, self.H / 2.0)
            # A bubble pressed around a window: a squircle whose outline never quite sits still.
            a = (self.W / 2.0 - 12) * (0.9 + 0.1 * grow); b = (self.H / 2.0 - 12) * (0.9 + 0.1 * grow); path = QPainterPath()
            for i in range(145):
                th = 6.28318 * i / 144.0; cs, sn = math.cos(th), math.sin(th); wob = 1 + 0.008 * math.sin(3 * th + now * 0.9) + 0.006 * math.sin(5 * th - now * 0.7)
                pt = QPointF(c.x() + a * wob * math.copysign(abs(cs) ** 0.42, cs), c.y() + b * wob * math.copysign(abs(sn) ** 0.42, sn))
                if i == 0: path.moveTo(pt)
                else: path.lineTo(pt)
            path.closeSubpath(); p.setPen(Qt.PenStyle.NoPen); p.setBrush(QBrush(QColor(*INK))); p.drawPath(path)   # solid behind the words
            paint_oil(p, path, c, 150, now * 0.04, dark=1.0, strength=1.2)
            pane_glint(p, c.x() - a * 0.80, c.y() - b * 0.80, 34, 70)   # one small window reflection up in the corner, clear of the text
            self._paint_ruler(p, c, a, b)
        except Exception as e: log_msg(f"PANEL PAINT ERROR: {e}")

    # ---- the scroll bar: ruler ticks round the inside of the bubble's right edge, the ones by the scroll position magnified
    RULER_N, RULER_INSET, RULER_SPAN = 30, 22.0, 1.12        # ticks, distance in from the outline, how far round the corners (radians)

    def _scroll_area(self):
        w = self.stack.currentWidget()
        if w is not None and w.isAncestorOf(self.tab_pages): return self.tab_pages.currentWidget()
        return w if isinstance(w, QScrollArea) else (w.findChild(QScrollArea) if w is not None else None)

    def _ruler_path(self, c, a, b):
        """Evenly spaced points (by length along the path) on the inside of the right edge, each with its inward normal."""
        aa, bb, ex = a - self.RULER_INSET, b - self.RULER_INSET, 0.42
        # From just under the Settings / FAQ / Close row down to near the bottom of the bubble: as far round the corners as that allows.
        def th_at(y): r = max(0.0, min(0.999, abs(y - c.y()) / bb)); return min(self.RULER_SPAN, math.asin(r ** (1 / ex)))
        top = self.stack.geometry().top() + 2; bottom = self.H - 60
        t0, t1 = -th_at(top), th_at(bottom)
        raw = []
        for i in range(161):
            th = t0 + (t1 - t0) * i / 160.0; cs, sn = math.cos(th), math.sin(th)
            raw.append((c.x() + aa * math.copysign(abs(cs) ** ex, cs), c.y() + bb * math.copysign(abs(sn) ** ex, sn)))
        acc = [0.0]
        for i in range(1, len(raw)): acc.append(acc[-1] + math.hypot(raw[i][0] - raw[i - 1][0], raw[i][1] - raw[i - 1][1]))
        L = acc[-1] or 1.0; pts = []; j = 0
        for k in range(self.RULER_N):
            s_ = L * k / (self.RULER_N - 1)
            while j < len(acc) - 2 and acc[j + 1] < s_: j += 1
            u = (s_ - acc[j]) / max(1e-6, acc[j + 1] - acc[j]); x = raw[j][0] + (raw[j + 1][0] - raw[j][0]) * u; y = raw[j][1] + (raw[j + 1][1] - raw[j][1]) * u
            tx, ty = raw[j + 1][0] - raw[j][0], raw[j + 1][1] - raw[j][1]; tl = math.hypot(tx, ty) or 1.0
            nx, ny = ty / tl, -tx / tl                                  # perpendicular; flip it to point into the bubble
            if nx * (c.x() - x) + ny * (c.y() - y) < 0: nx, ny = -nx, -ny
            pts.append((x, y, nx, ny, k / (self.RULER_N - 1)))
        return pts

    def _paint_ruler(self, p, c, a, b):
        sa = self._scroll_area(); bar = sa.verticalScrollBar() if sa is not None else None
        self._ruler_pts = []
        if bar is None or bar.maximum() <= 0: self._ruler_f = None; return     # everything fits: no ruler at all
        want = bar.value() / float(bar.maximum())
        self._ruler_f = want if self._ruler_f is None else self._ruler_f + (want - self._ruler_f) * 0.35    # glides to the new place
        if abs(self._ruler_f - want) < 0.002: self._ruler_f = want
        self._ruler_pts = pts = self._ruler_path(c, a, b); f = self._ruler_f; reach = 1.0 / 6.0
        lift = 0.15 if (self._ruler_hover or self._ruler_drag) else 0.0
        for x, y, nx, ny, t in pts:
            k = max(0.0, 1.0 - abs(t - f) / reach); k = k * k * (3 - 2 * k)          # dock-style swell near the scroll position
            length = 4.0 + 10.0 * k; alpha = min(1.0, 0.30 + 0.70 * k + lift)
            col = QColor(int(154 + (127 - 154) * k), int(168 + (211 - 168) * k), int(186 + (247 - 186) * k), int(255 * alpha))
            pen = QPen(col, 1.6 + 1.0 * k); pen.setCapStyle(Qt.PenCapStyle.RoundCap); p.setPen(pen)
            p.drawLine(QPointF(x, y), QPointF(x + nx * length, y + ny * length))

    def _ruler_hit(self, pos, slack=16.0):
        """Where along the ruler a point is (0 top .. 1 bottom), or None when it is not near the ruler."""
        pts = self._ruler_pts
        if not pts: return None
        best = min(range(len(pts)), key=lambda i: (pts[i][0] - pos.x()) ** 2 + (pts[i][1] - pos.y()) ** 2)
        if math.hypot(pts[best][0] - pos.x(), pts[best][1] - pos.y()) > slack + 12: return None
        # between the two nearest ticks, for a smooth drag
        j = best + (1 if best < len(pts) - 1 and (best == 0 or math.hypot(pts[best + 1][0] - pos.x(), pts[best + 1][1] - pos.y()) < math.hypot(pts[best - 1][0] - pos.x(), pts[best - 1][1] - pos.y())) else -1)
        j = max(0, min(len(pts) - 1, j)); p0, p1 = pts[min(best, j)], pts[max(best, j)]
        vx, vy = p1[0] - p0[0], p1[1] - p0[1]; vv = vx * vx + vy * vy or 1.0
        u = max(0.0, min(1.0, ((pos.x() - p0[0]) * vx + (pos.y() - p0[1]) * vy) / vv))
        return p0[4] + (p1[4] - p0[4]) * u

    def _ruler_go(self, t):
        sa = self._scroll_area(); bar = sa.verticalScrollBar() if sa is not None else None
        if bar is not None and bar.maximum() > 0: bar.setValue(int(round(t * bar.maximum())))

    def wheelEvent(self, e):
        """The wheel over the bubble's rim (outside the text) still scrolls the page."""
        sa = self._scroll_area()
        if sa is not None: bar = sa.verticalScrollBar(); bar.setValue(bar.value() - int(e.angleDelta().y() / 120.0 * bar.singleStep() * 3))

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            t = self._ruler_hit(e.position())
            if t is not None: self._ruler_drag = True; self._ruler_go(t); self.update(); return      # a tick, or anywhere on the ruler: jump there
            self._drag = e.globalPosition().toPoint() - self.pos()
    def mouseMoveEvent(self, e):
        if self._ruler_drag and (e.buttons() & Qt.MouseButton.LeftButton):
            t = self._ruler_hit(e.position(), slack=80.0)
            if t is not None: self._ruler_go(t)
            return
        if self._drag is not None and (e.buttons() & Qt.MouseButton.LeftButton): self.move(e.globalPosition().toPoint() - self._drag); return
        hover = self._ruler_hit(e.position()) is not None
        if hover != self._ruler_hover:
            self._ruler_hover = hover; self.setCursor(Qt.CursorShape.PointingHandCursor if hover else Qt.CursorShape.ArrowCursor); self.update()
    def mouseReleaseEvent(self, e): self._drag = None; self._ruler_drag = False
    def leaveEvent(self, e): self._ruler_hover = False; self.update(); super().leaveEvent(e)
