"""The lens settings window ("Bubbl Settings"): look, shape, keys, capture and about."""
import sys
import os
import re
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QSlider, QPushButton, QFrame, QCheckBox, QRadioButton,
    QButtonGroup, QScrollArea, QTabWidget, QLineEdit, QMessageBox)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QGuiApplication
from mag.base import (
    APP_NAME, APP_DIR, BUBBL_LABEL, CAP_LIVE, CAP_PRESENTATION, CAP_STEALTH, OKZ_REPO, REMOTE_PORT,
    SHAPE_CIRCLE, SHAPE_RECTANGLE, SHAPE_SQUARE, STYLE_CROSSHAIR, STYLE_HIDDEN, STYLE_LASER, STYLE_NORMAL,
    VERSION, VK_ALT, VK_MBUTTON, VK_SHIFT, PANEL_QSS, P, ff_load, ff_save)
from mag import modelpick
from mag.paint import get_bubbl_icon

# The same look as the Bubbl menu: dark, rounded, Bubbl blue. It used to be OK Zoomer's light grey (2026-12-21).
SLIDER_QSS = ("QSlider{min-height:26px;} QSlider::groove:horizontal{height:6px;background:#263244;border-radius:3px;}"
              "QSlider::sub-page:horizontal{background:#7DD3FC;border-radius:3px;} QSlider::handle:horizontal{width:18px;margin:-7px 0;border-radius:9px;background:#EEF3F9;}")
SETTINGS_QSS = PANEL_QSS + SLIDER_QSS + """
QWidget#settingswin { background:#0F1724; }
QTabWidget::pane { border:1px solid rgba(125,211,252,45); border-radius:16px; background:rgba(255,255,255,6); top:-1px; }
QTabWidget::tab-bar { alignment:center; }
QTabBar::tab { background:rgba(255,255,255,14); border:1px solid rgba(125,211,252,70); border-radius:13px; padding:5px 9px; margin:0 2px 8px 2px; color:#C9D4E3; font-size:10pt; }
QTabBar::tab:hover { background:rgba(255,255,255,32); }
QTabBar::tab:selected { background:rgba(125,211,252,70); border-color:rgba(190,235,255,200); color:#FFFFFF; }
QScrollArea, QScrollArea > QWidget > QWidget { background:transparent; }
QLabel#note { color:#8D9BB0; font-size:9.5pt; }
QPushButton#primary { background:rgba(125,211,252,80); border-color:rgba(190,235,255,210); font-weight:700; padding:8px 16px; }
QPushButton#primary:hover { background:rgba(125,211,252,120); }
QMessageBox { background:#0F1724; }
"""


class SettingsWindow(QWidget):
    def __init__(self, magnifier):
        super().__init__()
        self.magnifier = magnifier; self.setWindowTitle(f"{APP_NAME} Settings"); self.setWindowIcon(get_bubbl_icon())
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.WindowStaysOnTopHint)
        self.setObjectName("settingswin"); self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True); self.setStyleSheet(SETTINGS_QSS)

        root = QVBoxLayout(self); root.setContentsMargins(18, 16, 18, 16); root.setSpacing(12)

        # --- Header (logo + title) ---
        header = QHBoxLayout(); logo = QLabel(); logo.setPixmap(get_bubbl_icon().pixmap(48, 48)); header.addWidget(logo)
        vbox = QVBoxLayout(); vbox.setSpacing(0)
        t = QLabel(f"Bubbl <span style='color:#8D9BB0; font-size:10pt; font-weight:400;'>{BUBBL_LABEL}</span>"); t.setObjectName("title"); vbox.addWidget(t)
        sub = QLabel("Lens settings  ·  lens by OK Zoomer"); sub.setObjectName("note"); vbox.addWidget(sub)
        header.addLayout(vbox); header.addStretch()
        b_about = QPushButton("About"); b_about.setToolTip("What Bubbl is built on"); b_about.clicked.connect(self.show_about)
        header.addWidget(b_about, 0, Qt.AlignmentFlag.AlignTop); root.addLayout(header)

        # --- Tabs ---
        self.tabs = QTabWidget(); root.addWidget(self.tabs, 1)

        # Appearance tab
        ap = self._tab("Appearance")
        ap.addWidget(self._hdr("Magnifier Shape"))
        hl = QHBoxLayout(); self.shape_group = QButtonGroup(self)
        for label, sid in [("Circle", SHAPE_CIRCLE), ("Square", SHAPE_SQUARE), ("Rectangle", SHAPE_RECTANGLE)]:
            rb = QRadioButton(label); self.shape_group.addButton(rb, sid); rb.clicked.connect(self.update_shape); hl.addWidget(rb)
        ap.addLayout(hl)
        self.any_shape = QLineEdit(); self.any_shape.setPlaceholderText("Any shape: heart, star, hexagon, cat, the letter B, an emoji, or SVG path data")
        self.any_shape.returnPressed.connect(self.update_any_shape); ap.addWidget(self.any_shape)
        self.any_note = QLabel("Press Enter to use it. Or ask Bubbl: make the lens a heart."); self.any_note.setWordWrap(True); ap.addWidget(self.any_note)
        ap.addWidget(self._hdr("Pointer Style"))
        sl = QHBoxLayout(); self.style_group = QButtonGroup(self)
        for label, sid in [("Normal", STYLE_NORMAL), ("Hidden", STYLE_HIDDEN), ("Laser", STYLE_LASER), ("Crosshair", STYLE_CROSSHAIR)]:
            rb = QRadioButton(label); self.style_group.addButton(rb, sid); rb.clicked.connect(self.update_style); sl.addWidget(rb)
        ap.addLayout(sl)
        ap.addWidget(self._hdr("Default Zoom"))
        self.zoom_s = QSlider(Qt.Orientation.Horizontal); self.zoom_s.setRange(11, 150); self.zoom_s.valueChanged.connect(self.update_zoom); ap.addWidget(self.zoom_s)
        ap.addWidget(self._hdr("Magnifier Size"))
        self.radius_s = QSlider(Qt.Orientation.Horizontal); self.radius_s.setRange(50, 600); self.radius_s.setValue(self.magnifier.radius); self.radius_s.valueChanged.connect(self.update_radius); ap.addWidget(self.radius_s)
        self.fps_l = QLabel("Live Smoothness:"); ap.addWidget(self.fps_l)
        self.fps_s = QSlider(Qt.Orientation.Horizontal); self.fps_s.setRange(30, 144); self.fps_s.valueChanged.connect(self.update_fps); ap.addWidget(self.fps_s)
        ap.addStretch()

        # Capture tab
        cp = self._tab("Capture")
        info = QLabel("Hold your activation key to zoom. <b>Live</b> is smoothest for video; "
                      "<b>Presentation</b> is a frozen snapshot; <b>Stealth</b> hides from recording. "
                      "Screen size &amp; scaling are auto-detected.")
        info.setWordWrap(True); info.setObjectName("note"); cp.addWidget(info)
        cp.addWidget(self._hdr("Capture Mode")); self.cap_group = QButtonGroup(self)
        r1 = QRadioButton("STEALTH  (invisible to recording)"); self.cap_group.addButton(r1, CAP_STEALTH); cp.addWidget(r1)
        r2 = QRadioButton("PRESENTATION  (snapshot: visible to OBS, freezes video)"); r2.setStyleSheet("font-weight:600; color:#5EE6A8;"); self.cap_group.addButton(r2, CAP_PRESENTATION); cp.addWidget(r2)
        r3 = QRadioButton("LIVE  (smooth: best for video/animation, visible to OBS)"); r3.setStyleSheet("font-weight:600; color:#7DD3FC;"); self.cap_group.addButton(r3, CAP_LIVE); cp.addWidget(r3)
        r1.clicked.connect(self.update_capture); r2.clicked.connect(self.update_capture); r3.clicked.connect(self.update_capture)
        cp.addStretch()

        # Controls tab
        ct = self._tab("Controls")
        ct.addWidget(self._hdr("Activation Keys"))
        ct.addWidget(QLabel("Hold any selected key (or middle mouse) to zoom."))
        kl = QHBoxLayout(); self.alt_cb = QPushButton("Alt"); self.shift_cb = QPushButton("Shift"); self.mid_cb = QPushButton("Mid-Mouse")
        for cb in [self.alt_cb, self.shift_cb, self.mid_cb]: cb.setCheckable(True); cb.clicked.connect(self.update_keys); kl.addWidget(cb)
        ct.addLayout(kl)
        ct.addWidget(self._hdr("AI Follow"))
        self.remote_cb = QCheckBox("Let apps on this computer steer the lens")
        self.remote_cb.clicked.connect(self.update_remote); ct.addWidget(self.remote_cb)
        port = QLabel(f"They send to 127.0.0.1, UDP port {REMOTE_PORT}."); port.setObjectName("note"); ct.addWidget(port)
        hint = QLabel("While zooming (hold a keypad number): <b>0</b> pointer · <b>1</b> border · <b>2</b> rainbow · "
                      "<b>4</b> shape · <b>8</b> spotlight · <b>arrows</b> zoom/size.")
        hint.setWordWrap(True); hint.setObjectName("note"); ct.addWidget(hint)
        ct.addStretch()

        # Calibration tab
        cb = self._tab("Calibration")
        cal = QLabel("Auto-detect handles scaling. Only touch these if the zoom looks misaligned."); cal.setWordWrap(True); cal.setObjectName("note"); cb.addWidget(cal)
        cb.addWidget(self._hdr("Zoom Trim (1.0 = Auto)"))
        self.dpi_s = QSlider(Qt.Orientation.Horizontal); self.dpi_s.setRange(5, 20); self.dpi_s.valueChanged.connect(self.update_dpi); cb.addWidget(self.dpi_s)
        self.dpi_l = QLabel(""); cb.addWidget(self.dpi_l)
        cb.addWidget(self._hdr("Horizontal Fine-Tune"))
        self.offx_s = QSlider(Qt.Orientation.Horizontal); self.offx_s.setRange(-200, 200); self.offx_s.valueChanged.connect(self.update_offset_x); cb.addWidget(self.offx_s)
        cb.addWidget(self._hdr("Vertical Fine-Tune"))
        self.offy_s = QSlider(Qt.Orientation.Horizontal); self.offy_s.setRange(-200, 200); self.offy_s.valueChanged.connect(self.update_offset_y); cb.addWidget(self.offy_s)
        self.reset_cal_btn = QPushButton("↺ Reset to Auto (Recommended)"); self.reset_cal_btn.setObjectName("primary"); self.reset_cal_btn.clicked.connect(self.reset_calibration); cb.addWidget(self.reset_cal_btn)
        cb.addStretch()

        # Bubbl tab (only when the steerer sits beside this file)
        self.ff_tab_index = -1
        if True:
            ff = self._tab("Bubbl"); self.ff_tab_index = self.tabs.count() - 1
            note = QLabel("Bubbl is the voice steerer. Say <b>Hey Bubbl</b>, then what you want. "
                          "Double-click its bubble, or say <b>Bubbl settings</b>, to come back here.")
            note.setWordWrap(True); note.setObjectName("note"); ff.addWidget(note)
            ff.addWidget(self._hdr("How it listens")); self.ff_mode = QButtonGroup(self)
            for label, key in (("Hey Bubbl, or hold Ctrl and talk", 2), ("Wake phrase only (always listening, on this computer only)", 0), ("Push to talk only (hold Ctrl)", 1)):
                rb = QRadioButton(label); self.ff_mode.addButton(rb, key); rb.clicked.connect(self.save_freefall); ff.addWidget(rb)
            ff.addWidget(self._hdr("Claude model for harder commands")); self.ff_model = modelpick.ModelPick(self.save_freefall); ff.addWidget(self.ff_model)
            self.ff_speak = QCheckBox("Speak replies out loud"); self.ff_speak.clicked.connect(self.save_freefall); ff.addWidget(self.ff_speak)
            self.ff_note = QLabel("The listening choice takes effect the next time Bubbl starts. The rest applies to the next command.")
            self.ff_note.setWordWrap(True); self.ff_note.setObjectName("note"); ff.addWidget(self.ff_note)
            ff.addStretch(); self.load_freefall()

        # --- Footer buttons ---
        foot = QHBoxLayout(); foot.setSpacing(10)
        self.restart_btn = QPushButton("Restart Bubbl"); self.restart_btn.clicked.connect(self.magnifier.restart_app); foot.addWidget(self.restart_btn)
        foot.addStretch()
        self.apply_btn = QPushButton("Save && Close"); self.apply_btn.setObjectName("primary"); self.apply_btn.clicked.connect(self.hide); foot.addWidget(self.apply_btn)
        root.addLayout(foot)

        self.setMinimumSize(360, 420); self._restore_geometry(); self.refresh_ui()

    def show_about(self):
        box = QMessageBox(self); box.setWindowTitle("About Bubbl"); box.setIconPixmap(get_bubbl_icon().pixmap(64, 64))
        box.setTextFormat(Qt.TextFormat.RichText)
        box.setText(f"<b>Bubbl {BUBBL_LABEL}</b><br>A voice steerer for {P.os_label} by RandoTechNerd.")
        box.setInformativeText(
            "Bubbl's lens is built on <b>OK Zoomer</b>, the open-source screen magnifier and pointer "
            f"(OK Zoomer {VERSION}). Its lens tools come along as a bonus: shapes, zoom, pointer styles, "
            "presentation and stealth capture. Explore them in these tabs.<br><br>"
            "<b>Built with</b> (thank you):<br>"
            "Parakeet TDT 0.6B v2 by NVIDIA (CC-BY-4.0) via onnx-asr (MIT)<br>"
            "faster-whisper (MIT) &middot; Kokoro-82M by hexgrad (Apache-2.0) via kokoro-onnx (MIT)<br>"
            "MediaPipe by Google (Apache-2.0) &middot; PyQt6 (GPL-3.0)<br>"
            "Web demo voice on bubbl.my: PiVo-1.4M by Empero Research (Apache-2.0)<br><br>"
            f"<a href='{OKZ_REPO}'>OK Zoomer on GitHub</a><br>"
            "<a href='https://github.com/RandoTechNerd/Bubbl'>Bubbl on GitHub</a><br>"
            "<a href='https://github.com/RandoTechNerd/Bubbl#credits'>Full credits and licenses</a>")
        for l in box.findChildren(QLabel): l.setOpenExternalLinks(True)
        box.setStandardButtons(QMessageBox.StandardButton.Close); box.exec()

    def _tab(self, title):
        """Create a scrollable tab and return its content layout (so it works at any window size)."""
        content = QWidget(); lay = QVBoxLayout(content); lay.setContentsMargins(16, 14, 16, 14); lay.setSpacing(8)
        sa = QScrollArea(); sa.setWidgetResizable(True); sa.setFrameShape(QFrame.Shape.NoFrame); sa.setWidget(content)
        sa.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)       # the lines wrap: never a sideways scroll bar
        self.tabs.addTab(sa, title); return lay

    def _hdr(self, text):
        l = QLabel(text); l.setObjectName("head"); return l

    def load_freefall(self):
        cfg = ff_load()
        from mag.ctrltap import listen_mode
        self.ff_mode.button({"wake": 0, "ptt": 1, "both": 2}[listen_mode(cfg)]).setChecked(True)
        self.ff_model.load(cfg)
        self.ff_speak.setChecked(bool(cfg.get("speak", True))); self._ff_shown = self._ff_form()

    def _ff_form(self):
        return {"mode": {0: "wake", 1: "ptt", 2: "both"}.get(self.ff_mode.checkedId(), "both"), "model": self.ff_model.chosen(), "speak": self.ff_speak.isChecked()}

    def save_freefall(self):
        # Only what was changed here since it was shown: never an out-of-date listening mode over a newer one (2026-12-20).
        form = self._ff_form(); shown = getattr(self, "_ff_shown", None) or {}
        changes = {k: v for k, v in form.items() if v != shown.get(k)}; self._ff_shown = form
        if changes: ff_save(changes)

    def _restore_geometry(self):
        geo = self.magnifier.settings_manager.value("settings_geometry")
        if geo is not None:
            try: self.restoreGeometry(geo); return
            except: pass
        avail = QGuiApplication.primaryScreen().availableGeometry()
        self.resize(min(480, avail.width()), min(620, int(avail.height() * 0.9)))

    def _save_geometry(self):
        try: self.magnifier.settings_manager.setValue("settings_geometry", self.saveGeometry())
        except: pass
    def hideEvent(self, e): self._save_geometry(); super().hideEvent(e)
    def closeEvent(self, e): self._save_geometry(); super().closeEvent(e)
    def refresh_ui(self):
        self.alt_cb.setChecked(VK_ALT in self.magnifier.activation_keys); self.shift_cb.setChecked(VK_SHIFT in self.magnifier.activation_keys); self.mid_cb.setChecked(VK_MBUTTON in self.magnifier.activation_keys)
        custom = bool(getattr(self.magnifier, "lens_shape", "")); self.shape_group.setExclusive(not custom)
        for b in self.shape_group.buttons(): b.setChecked(False) if custom else None
        if not custom and self.shape_group.button(self.magnifier.shape): self.shape_group.button(self.magnifier.shape).setChecked(True)
        if custom and not self.any_shape.hasFocus(): s_ = self.magnifier.lens_shape; self.any_shape.setText(s_[5:] if s_.startswith("text:") else s_ if len(s_) < 60 else "(a drawn shape)")
        if self.style_group.button(self.magnifier.pointer_style): self.style_group.button(self.magnifier.pointer_style).setChecked(True)
        if self.cap_group.button(self.magnifier.capture_mode): self.cap_group.button(self.magnifier.capture_mode).setChecked(True)
        self.zoom_s.setValue(int(self.magnifier.zoom * 10)); self.radius_s.setValue(self.magnifier.radius)
        self.offx_s.setValue(self.magnifier.pull_x); self.offy_s.setValue(self.magnifier.pull_y)
        self.dpi_s.setValue(int(self.magnifier.dpi_trim * 10)); self.dpi_l.setText(f"Trim: {self.magnifier.dpi_trim}x (1.0 = Auto)")
        self.remote_cb.setChecked(self.magnifier.remote_enabled)
        self.fps_s.setValue(self.magnifier.live_fps); self.fps_l.setText(f"Live Smoothness: {self.magnifier.live_fps} FPS (higher = smoother, more CPU)")
    def update_dpi(self, v): self.magnifier.dpi_trim = v / 10.0; self.dpi_l.setText(f"Trim: {self.magnifier.dpi_trim}x (1.0 = Auto)"); self.magnifier.save_settings()
    def update_fps(self, v):
        self.magnifier.live_fps = v; self.fps_l.setText(f"Live Smoothness: {v} FPS (higher = smoother, more CPU)")
        self.magnifier.apply_timer_rate(); self.magnifier.save_settings()
    def update_keys(self):
        keys = []; [keys.append(k) for k, b in [(VK_ALT, self.alt_cb.isChecked()), (VK_SHIFT, self.shift_cb.isChecked()), (VK_MBUTTON, self.mid_cb.isChecked())] if b]
        if not keys: self.alt_cb.setChecked(True); keys = [VK_ALT]
        self.magnifier.activation_keys = keys; self.magnifier.save_settings(); self.refresh_ui()
    def update_remote(self): self.magnifier.remote_enabled = self.remote_cb.isChecked(); self.magnifier.save_settings(); self.magnifier.apply_remote()
    def update_capture(self, v): self.magnifier.capture_mode = self.cap_group.checkedId(); self.magnifier.save_settings(); self.magnifier.apply_capture_flags()
    def update_offset_x(self, v): self.magnifier.pull_x = v; self.magnifier.save_settings()
    def update_offset_y(self, v): self.magnifier.pull_y = v; self.magnifier.save_settings()
    def reset_calibration(self):
        # One-click return to pure auto-detect: no manual offsets, no zoom trim.
        self.magnifier.pull_x = 0; self.magnifier.pull_y = 0; self.magnifier.dpi_trim = 1.0
        self.magnifier.save_settings(); self.refresh_ui()
    def update_shape(self, v): self.magnifier.lens_shape = ""; self.magnifier.shape = self.shape_group.checkedId(); self.magnifier.save_settings(); self.magnifier.update_window_size(); self.refresh_ui()
    def update_any_shape(self):
        """Typed in the Any shape box: a named shape, a letter, a word, an emoji, or SVG path data."""
        t = self.any_shape.text().strip()
        if not t: self.magnifier.set_lens_shape("circle"); return
        spec = t if re.match(r"^(?:svg|text|star|polygon):", t) else ("svg:" + t if re.match(r"^\s*[Mm][\s\d.,-]", t) else "")
        if not spec:
            try:
                ff = os.path.join(APP_DIR, "freefall")
                if os.path.isdir(ff) and ff not in sys.path: sys.path.append(ff)
                import lensshape; spec = lensshape.resolve(t) or ("text:" + t[:24])
            except Exception: spec = "text:" + t[:24]
        ok, now = self.magnifier.set_lens_shape(spec)
        self.any_note.setText("Lens shape set." if ok else "I couldn't draw that one. Try a shape name, a letter, an emoji, or SVG path data.")
    def update_style(self, v): self.magnifier.pointer_style = self.style_group.checkedId(); self.magnifier.save_settings(); self.magnifier.force_cursor_update()
    def update_zoom(self, v): self.magnifier.zoom = v / 10.0; self.magnifier.save_settings()
    def update_radius(self, v): self.magnifier.radius = v; self.magnifier.update_window_size(); self.magnifier.save_settings()
