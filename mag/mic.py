"""The microphone, where it can be seen: which one Bubbl listens with, a live level meter with a line where listening
starts, how sensitive it is, and "Test my mic". In the right-click menu (Microphone) and in Settings.

The meter opens the chosen microphone itself (shared, read only) while it is on screen, and keeps nothing: it only
measures how loud the sound is, 30 ms at a time.
"""
import math
import os
import time
import queue
import re
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QComboBox, QButtonGroup, QRadioButton
from PyQt6.QtCore import Qt, QTimer, QRectF
from PyQt6.QtGui import QPainter, QColor, QPen, QFont
from mag.base import P, ff_load, ff_save, PANEL_QSS, recent_audio_dir

RATE, FRAME = 16000, 480
# The same rule as the listener (freefall/voice.py start_level): the room's noise floor times a margin, never below a
# minimum, shifted by the sensitivity. tests/mic_check.py keeps the two in step.
MIN_GATE = 0.0025
SENSITIVITY = {"low": 1.8, "normal": 1.0, "high": 0.6}
SENS_LABELS = (("low", "Low (noisy room)"), ("normal", "Normal"), ("high", "High (quiet voice, far away)"))


def start_level(floor, sens="normal"):
    return max(MIN_GATE, floor * 3.5) * SENSITIVITY.get(sens, 1.0)


def input_devices():
    """The microphones Windows offers, each once, by name (as the listener finds them)."""
    try:
        import sounddevice as sd
        api = sd.default.hostapi if isinstance(sd.default.hostapi, int) and sd.default.hostapi >= 0 else 0
        out = []
        for dev in sd.query_devices():
            if dev.get("max_input_channels", 0) > 0 and dev.get("hostapi") == api and dev["name"] not in out and not re.search(r"sound mapper|primary sound", dev["name"], re.I):
                out.append(dev["name"])
        return out
    except Exception:
        return []


def device_index(name):
    if not name:
        return None
    try:
        import sounddevice as sd
        api = sd.default.hostapi if isinstance(sd.default.hostapi, int) and sd.default.hostapi >= 0 else 0
        return next((i for i, d in enumerate(sd.query_devices()) if d["name"] == name and d.get("max_input_channels", 0) > 0 and d.get("hostapi") == api), None)
    except Exception:
        return None


def clear_recent():
    """Delete the last hour of audio and words kept on this computer (the recent folder)."""
    d = recent_audio_dir()
    for n in os.listdir(d) if os.path.isdir(d) else []:
        try: os.remove(os.path.join(d, n))
        except OSError: pass


def awake_minutes(cfg=None):
    cfg = cfg if cfg is not None else ff_load()
    if "awake_minutes" not in cfg: return 5 if cfg.get("stay_open", True) else 0
    try: return max(0, min(60, int(cfg.get("awake_minutes"))))
    except (TypeError, ValueError): return 5


def windows_mic_level():
    """The Windows input level of the default microphone, 0-100, or None."""
    try:
        import sys
        from mag.base import APP_DIR
        here = os.path.join(APP_DIR, "freefall") if os.path.isdir(os.path.join(APP_DIR, "freefall")) else APP_DIR
        if here not in sys.path: sys.path.insert(0, here)
        import sysctl
        return round(sysctl._vol(sysctl.CAPTURE).GetMasterVolumeLevelScalar() * 100)
    except Exception:
        return None


class MicMeter(QWidget):
    """A flat level bar: how loud the microphone is now, and a line where listening starts. Live while shown."""
    LO, HI = 1e-4, 0.2                       # the bar is in decibels between these loudnesses

    def __init__(self, parent=None, compact=False):
        super().__init__(parent)
        self.compact = compact; self.setMinimumHeight(30 if compact else 46); self.setMinimumWidth(220 if compact else 320)
        self.level = 0.0; self.peak = 0.0; self.floor = 0.001; self.gate = MIN_GATE; self.err = ""
        self._q = queue.Queue(); self._stream = None; self._dev = "unset"
        self.timer = QTimer(self); self.timer.timeout.connect(self._pump)
        self.feed = None                     # tests: a function giving a loudness, instead of the microphone

    def _x(self, v, w):
        v = max(self.LO, min(self.HI, v))
        return w * (math.log10(v) - math.log10(self.LO)) / (math.log10(self.HI) - math.log10(self.LO))

    def _open(self):
        name = ff_load().get("mic") or None
        if self._stream is not None and name == self._dev: return
        self._close(); self._dev = name
        if self.feed is not None: return
        try:
            import sounddevice as sd
            def cb(indata, frames, t, status):
                try: self._q.put_nowait(float((indata[:, 0] ** 2).mean() ** 0.5))
                except Exception: pass
            self._stream = sd.InputStream(samplerate=RATE, channels=1, dtype="float32", blocksize=FRAME, callback=cb, device=device_index(name))
            self._stream.start(); self.err = ""
        except Exception as e:
            self._stream = None; self.err = f"Can't open this microphone ({type(e).__name__})"

    def _close(self):
        if self._stream is not None:
            try: self._stream.stop(); self._stream.close()
            except Exception: pass
        self._stream = None

    def showEvent(self, e):
        self._open(); self.timer.start(33); super().showEvent(e)

    def hideEvent(self, e):
        self.timer.stop(); self._close(); self._dev = "unset"; super().hideEvent(e)

    def _pump(self):
        self._open()
        vals = []
        if self.feed is not None: vals = [float(self.feed())]
        while not self._q.empty(): vals.append(self._q.get_nowait())
        sens = ff_load().get("mic_sensitivity", "normal")
        for v in vals:
            self.level = v
            if v < self.gate: self.floor = self.floor * 0.97 + v * 0.03          # the room, between words (as the listener does)
        self.peak = max(self.level, self.peak * 0.93)
        self.gate = start_level(self.floor, sens)
        self.update()

    def hears(self):
        return self.level > self.gate

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width() - 2; bh = 10 if self.compact else 14; y = 4
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(30, 38, 51)); p.drawRoundedRect(QRectF(1, y, w, bh), bh / 2, bh / 2)
        on = self.hears(); lx = self._x(self.level, w)
        p.setBrush(QColor(127, 199, 154) if on else QColor(150, 164, 184)); p.drawRoundedRect(QRectF(1, y, max(bh, lx), bh), bh / 2, bh / 2)
        px = self._x(self.peak, w); p.setBrush(QColor(220, 228, 238, 160)); p.drawRect(QRectF(1 + px - 1, y + 2, 2, bh - 4))
        gx = 1 + self._x(self.gate, w)
        p.setPen(QPen(QColor(238, 243, 249), 2)); p.drawLine(int(gx), y - 3, int(gx), y + bh + 3)       # where listening starts
        f = QFont("Segoe UI"); f.setPointSizeF(8.0 if self.compact else 9.0); p.setFont(f)
        p.setPen(QColor(176, 188, 206)); ty = y + bh + (12 if self.compact else 15)
        msg = self.err or ("Hearing you: this starts listening" if on else "Starts listening at the white line")
        p.drawText(QRectF(1, ty - 11, w, 16), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, msg)
        p.end()


class MicPanel(QWidget):
    """Microphone: which one, the live meter, sensitivity, and Test my mic."""

    def __init__(self):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint)
        self.setWindowTitle("Bubbl microphone"); self.setObjectName("micpanel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(PANEL_QSS + "QWidget#micpanel { background:#0F1724; } QLabel#hint { color:#8D9BB0; font-size:9pt; }")
        v = QVBoxLayout(self); v.setContentsMargins(20, 16, 20, 18); v.setSpacing(8)
        top = QHBoxLayout(); t = QLabel("Microphone"); t.setObjectName("title"); top.addWidget(t); top.addStretch()
        x = QPushButton("Close"); x.clicked.connect(self.hide); top.addWidget(x); v.addLayout(top)
        self.combo = QComboBox(); v.addWidget(self.combo); self.combo.activated.connect(self._pick)
        h = QLabel("Level"); h.setObjectName("head"); v.addWidget(h)
        self.meter = MicMeter(self); v.addWidget(self.meter)
        h2 = QLabel("Sensitivity"); h2.setObjectName("head"); v.addWidget(h2)
        self.g = QButtonGroup(self); row = QHBoxLayout()
        for i, (key, label) in enumerate(SENS_LABELS):
            rb = QRadioButton(label); self.g.addButton(rb, i); rb.clicked.connect(lambda _, k=key: ff_save({"mic_sensitivity": k})); row.addWidget(rb)
        row.addStretch(); v.addLayout(row)
        h4 = QLabel("Stay awake after \"Hey Bubbl\""); h4.setObjectName("head"); v.addWidget(h4)
        from PyQt6.QtWidgets import QSlider
        arow = QHBoxLayout(); self.s_awake = QSlider(Qt.Orientation.Horizontal); self.s_awake.setRange(0, 60); self.s_awake.setSingleStep(1); self.s_awake.setPageStep(5)
        self.l_awake = QLabel(""); self.l_awake.setMinimumWidth(190)
        self.s_awake.valueChanged.connect(self._awake_label); self.s_awake.sliderReleased.connect(lambda: ff_save({"awake_minutes": self.s_awake.value()}))
        self.s_awake.valueChanged.connect(lambda v: None if self.s_awake.isSliderDown() else ff_save({"awake_minutes": v}))
        arow.addWidget(self.s_awake, 1); arow.addWidget(self.l_awake); v.addLayout(arow)
        h3 = QLabel("Test"); h3.setObjectName("head"); v.addWidget(h3)
        trow = QHBoxLayout(); self.b_test = QPushButton("Test my mic"); self.b_test.clicked.connect(self._test); trow.addWidget(self.b_test)
        self.l_test = QLabel("Press it, then say \"Hey Bubbl\" as you normally would."); self.l_test.setWordWrap(True); trow.addWidget(self.l_test, 1); v.addLayout(trow)
        self.l_win = QLabel(""); self.l_win.setObjectName("hint"); self.l_win.setWordWrap(True); v.addWidget(self.l_win)
        crow = QHBoxLayout(); self.b_clear = QPushButton("Clear recent audio now"); self.b_clear.clicked.connect(lambda: (clear_recent(), self.b_clear.setText("Cleared")))
        cl = QLabel("Room audio stays on this computer for 1 hour, then it's deleted."); cl.setObjectName("hint"); cl.setWordWrap(True)
        crow.addWidget(self.b_clear); crow.addWidget(cl, 1); v.addLayout(crow)
        self._asked = 0.0; self.poll = QTimer(self); self.poll.timeout.connect(self._result)
        self.resize(560, 420)

    def _awake_label(self, v):
        self.l_awake.setText("Off: say Hey Bubbl every time" if v == 0 else f"{v} minute{'s' if v != 1 else ''}, then it sleeps")

    def refresh(self):
        cfg = ff_load(); now = cfg.get("mic") or ""
        self.combo.clear(); self.combo.addItem(f"{P.os_label} default", "")
        for n in input_devices(): self.combo.addItem(n, n)
        i = self.combo.findData(now); self.combo.setCurrentIndex(max(0, i))
        self.s_awake.blockSignals(True); self.s_awake.setValue(awake_minutes(cfg)); self.s_awake.blockSignals(False); self._awake_label(self.s_awake.value())
        self.b_clear.setText("Clear recent audio now")
        sens = cfg.get("mic_sensitivity", "normal"); keys = [k for k, _ in SENS_LABELS]
        self.g.button(keys.index(sens) if sens in keys else 1).setChecked(True)
        lvl = windows_mic_level()
        self.l_win.setText("" if lvl is None else f"Windows sets this microphone's input level to {lvl}%." + (" If Bubbl only hears you when you speak up, raise it in Windows Sound settings > Input, or pick High here." if lvl < 50 else ""))

    def _pick(self, i):
        ff_save({"mic": self.combo.itemData(i) or None})            # Bubbl switches to it within a second, no restart

    def _test(self):
        self._asked = time.time(); ff_save({"mic_test": self._asked}); self.l_test.setText("Listening: say \"Hey Bubbl\" now.")
        self.poll.start(250)

    def _result(self):
        r = ff_load().get("mic_test_result") or {}
        if isinstance(r, dict) and r.get("at", 0) >= self._asked:
            self.poll.stop()
            self.l_test.setText((f"Heard: \"{r.get('text', '')}\". " if r.get("text") else "") + ("It heard its name: you're set." if r.get("woke") else "It heard you, but not its name. Try once more, or pick High."))
        elif time.time() - self._asked > 12:
            self.poll.stop(); self.l_test.setText("Nothing heard. Watch the meter while you talk: the bar should cross the white line. If not, pick High or another microphone.")

    def show_panel(self):
        self.refresh(); self.show(); self.raise_()


_PANEL = []


def show_panel():
    if not _PANEL: _PANEL.append(MicPanel())
    _PANEL[0].show_panel(); return _PANEL[0]


def add_to_menu(m, qss, pick):
    """The Microphone part of the right-click menu: a live meter, the microphones, sensitivity, and the full panel."""
    from PyQt6.QtWidgets import QWidgetAction
    sub = m.addMenu("Microphone"); sub.setStyleSheet(qss); cfg = ff_load()
    box = QWidget(); bl = QVBoxLayout(box); bl.setContentsMargins(14, 8, 14, 4); meter = MicMeter(box, compact=True); bl.addWidget(meter)
    wa = QWidgetAction(sub); wa.setDefaultWidget(box); sub.addAction(wa); sub._meter = meter
    now = cfg.get("mic") or ""
    for name in [""] + input_devices():
        a = sub.addAction(name or f"{P.os_label} default"); a.setCheckable(True); a.setChecked(name == now)
        a.triggered.connect(lambda _, n=name: pick({"mic": n or None}))
    sub.addSeparator()
    sens = cfg.get("mic_sensitivity", "normal")
    for key, label in SENS_LABELS:
        a = sub.addAction(f"Sensitivity: {label}"); a.setCheckable(True); a.setChecked(key == sens); a.triggered.connect(lambda _, k=key: pick({"mic_sensitivity": k}))
    sub.addSeparator()
    sub.addAction("Mic level and test").triggered.connect(show_panel)
    return sub
