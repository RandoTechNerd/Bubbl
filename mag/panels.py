"""Windows that show a result: help, a made picture, a made video, an answer in a window or on a card."""
import sys
import os
import time
import json
from PyQt6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QSlider, QPushButton, QScrollArea, QLineEdit,
    QFileDialog, QPlainTextEdit, QSizePolicy)
from PyQt6.QtCore import Qt, QTimer, QPoint, QPointF, QRect, QRectF, QUrl
from PyQt6.QtGui import (
    QPainter, QPen, QColor, QPixmap, QImage, QFont, QFontMetrics, QPainterPath, QCursor, QGuiApplication,
    QDesktopServices)
from mag.base import PANEL_QSS, INK, INK_TEXT, APP_DIR, ff_dir, ff_save, log_msg
from mag.paint import card_shadow, card_style, glass_card, grab_frost, paint_oil, shadow_text, wrap_words


class FrameClose(QWidget):
    """The little X on the corner of the dictation frame. The frame itself lets clicks through; this is the one part that takes one."""
    def __init__(self, on_close):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground); self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("Bubbl Stop Dictation"); self.setFixedSize(30, 30); self.setCursor(Qt.CursorShape.PointingHandCursor); self.setMouseTracking(True)
        self.setToolTip("Stop dictating"); self._on_close = on_close; self._hot = False

    def enterEvent(self, e): self._hot = True; self.update()
    def leaveEvent(self, e): self._hot = False; self.update()
    def mousePressEvent(self, e):
        self.hide(); self._on_close()

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(150, 235, 255, 200), 1.4)); p.setBrush(QColor("#F28C28") if self._hot else QColor(10, 13, 20, 240)); p.drawEllipse(QRectF(2, 2, 26, 26))
        p.setPen(QPen(QColor("#FFFFFF"), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)); p.drawLine(QPointF(10.5, 10.5), QPointF(19.5, 19.5)); p.drawLine(QPointF(19.5, 10.5), QPointF(10.5, 19.5))


class HotSpot(QWidget):
    """An all but invisible patch that takes a click, laid over one part of a card that otherwise lets clicks through
    (the source line of an answer). A layered window only takes clicks where something is painted, so it paints a whisper."""
    def __init__(self, on_click, tip=""):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground); self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating); self.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips)
        self.setWindowTitle("Bubbl Link"); self.setCursor(Qt.CursorShape.PointingHandCursor); self.setToolTip(tip); self._on = on_click

    def paintEvent(self, e):
        p = QPainter(self); p.fillRect(self.rect(), QColor(0, 0, 0, 1))
    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton: self._on()


def ff_images():
    """Bubbl's picture module (freefall/images.py): bundled in the installed exe, beside this file in the source copy."""
    here = os.path.join(APP_DIR, "freefall")
    if os.path.isdir(here) and here not in sys.path: sys.path.append(here)
    import images
    return images


PICTURE_QSS = PANEL_QSS + """
QWidget#picwin { background:#101823; }
QPlainTextEdit { background:rgba(255,255,255,14); border:1px solid rgba(125,211,252,90); border-radius:10px; padding:6px; selection-background-color:#2B6CB0; }
QLabel#drop { border:1.5px dashed rgba(190,235,255,110); border-radius:12px; color:#8D9BB0; }
QLabel#result { border:1px solid rgba(125,211,252,60); border-radius:12px; color:#8D9BB0; }
QPushButton#go { background:rgba(125,211,252,70); border-color:rgba(190,235,255,200); font-weight:600; }
QPushButton:disabled { color:#6B7686; border-color:rgba(125,211,252,40); }
QPushButton#refhint { background:transparent; border:none; border-radius:6px; color:#8D9BB0; text-align:left; padding:3px 2px; font-size:9.5pt; }
QPushButton#refhint:hover { color:#C9D4E3; background:rgba(255,255,255,8); }
QPushButton#refx { background:transparent; border:none; color:#8D9BB0; padding:0 6px; font-size:11pt; }
QPushButton#refx:hover { color:#EEF3F9; }
"""


class HelpPopup(QWidget):
    """What I can do: every group of things Bubbl does, two or three things to say for each, and the shortcut keys, with a
    search box. Try it starts a short live tour; while it runs, this shows the step and has Skip and Stop."""
    W, H = 560, 720

    def __init__(self, owner):
        super().__init__(); self.owner = owner
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.WindowStaysOnTopHint); self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setObjectName("picwin"); self.setWindowTitle("Bubbl: What I can do"); self.setStyleSheet(PICTURE_QSS); self.setMinimumSize(460, 520)
        self.resize(self.W, self.H); lay = QVBoxLayout(self); lay.setContentsMargins(22, 16, 22, 16); lay.setSpacing(10)
        t = QLabel("What I can do"); t.setObjectName("title"); lay.addWidget(t)
        sub = QLabel("Say any of these to Bubbl. Most work without AI. Type to search."); sub.setWordWrap(True); sub.setStyleSheet("color:#8D9BB0; font-size:9.5pt;"); lay.addWidget(sub)
        self.q = QLineEdit(); self.q.setPlaceholderText("Search: tabs, email, bold, volume, ctrl+h..."); self.q.textChanged.connect(self._fill); lay.addWidget(self.q)
        self.step = QLabel(""); self.step.setWordWrap(True); self.step.setStyleSheet("color:#FFD27A; font-size:10.5pt; font-weight:600;"); self.step.setVisible(False); lay.addWidget(self.step)
        self.list = QWidget(); self.vl = QVBoxLayout(self.list); self.vl.setContentsMargins(0, 0, 6, 0); self.vl.setSpacing(8)
        sa = QScrollArea(); sa.setWidgetResizable(True); sa.setWidget(self.list); sa.viewport().setAutoFillBackground(False); self.list.setAutoFillBackground(False); lay.addWidget(sa, 1)
        row = QHBoxLayout()
        self.b_try = QPushButton("Try it"); self.b_skip = QPushButton("Skip"); self.b_stop = QPushButton("Stop"); close = QPushButton("Close")
        for b in (self.b_try, self.b_skip, self.b_stop): row.addWidget(b)
        row.addStretch(); row.addWidget(close); lay.addLayout(row)
        ask = lambda text: ff_save({"ui_request": {"text": text, "t": time.time()}})
        self.b_try.clicked.connect(lambda: ask("start the tour")); self.b_skip.clicked.connect(lambda: ask("skip")); self.b_stop.clicked.connect(lambda: ask("stop the tour"))
        close.clicked.connect(self.hide); self.b_skip.setVisible(False); self.b_stop.setVisible(False)
        self.entries = []; self._drag = None

    def _load(self):
        try:
            with open(os.path.join(ff_dir(), "catalog.json"), encoding="utf-8") as f: self.entries = json.load(f).get("entries", [])
        except Exception: self.entries = []

    def _fill(self):
        while self.vl.count():
            w = self.vl.takeAt(0).widget()
            if w: w.deleteLater()
        words = [w for w in self.q.text().lower().replace(",", " ").split() if w]
        shown = 0
        for e in self.entries:
            blob = " ".join([e.get("title", ""), e.get("what", ""), " ".join(e.get("say", [])), e.get("keys", "")]).lower()
            if words and not all(w in blob or w.rstrip("s") in blob for w in words): continue
            say = "".join(f"<br>&nbsp;&nbsp;\u201c{x}\u201d" for x in e.get("say", []))
            keys = f"<br><span style='color:#8D9BB0'>Keys: {e['keys']}</span>" if e.get("keys") else ""
            card = QLabel(f"<b style='color:#7DD3FC'>{e.get('title', '')}</b><br><span style='color:#C9D4E3'>{e.get('what', '')}</span>{say}{keys}")
            card.setTextFormat(Qt.TextFormat.RichText); card.setWordWrap(True)
            card.setStyleSheet("background:rgba(255,255,255,12); border:1px solid rgba(125,211,252,50); border-radius:12px; padding:9px 12px;")
            self.vl.addWidget(card); shown += 1
        if not shown:
            none = QLabel("Nothing matches. Try another word, or just say what you want: Bubbl will try."); none.setWordWrap(True); none.setStyleSheet("color:#8D9BB0;"); self.vl.addWidget(none)
        self.vl.addStretch(1)

    def open_popup(self, query=""):
        self._load(); self.q.setText(query); self._fill()
        if not self.isVisible():
            scr = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen(); a = scr.availableGeometry()
            self.move(a.right() - self.W - 40, max(a.top() + 40, a.center().y() - self.H // 2))
        self.show(); self.raise_(); self.activateWindow()

    def set_step(self, n, total, text):
        if not self.isVisible(): self.open_popup()
        self.step.setText(f"Try it, step {n} of {total}: {text}"); self.step.setVisible(True)
        self.b_try.setVisible(False); self.b_skip.setVisible(True); self.b_stop.setVisible(True)

    def tour_done(self):
        self.step.setText("That's the tour. Search above, or just say what you want."); self.b_try.setVisible(True); self.b_skip.setVisible(False); self.b_stop.setVisible(False)


class PicturePanel(QWidget):
    """Make a picture with Gemini: words (typed here, or said to Bubbl) plus an optional reference from the screen, a file
    (picked or dropped) or the webcam. The result shows here with Save as, Copy, Open and Show in folder. Pictures made by
    voice open here too. The key is the Images key in Settings > AI and API keys; with none, this says so and links there."""
    EXTS = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff", ".heic", ".heif")

    def __init__(self, owner=None):
        super().__init__()
        self.owner = owner; self.ref = ""; self.result = ""; self._job = None; self._poll = QTimer(self); self._poll.timeout.connect(self._check_job)
        self.setObjectName("picwin"); self.setWindowTitle("Bubbl: Make a picture"); self.setStyleSheet(PICTURE_QSS); self.setAcceptDrops(True)
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.WindowStaysOnTopHint); self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating); self.resize(580, 860); self.setMinimumSize(480, 720)
        lay = QVBoxLayout(self); lay.setContentsMargins(20, 16, 20, 16); lay.setSpacing(8)
        t = QLabel("Make a picture"); t.setObjectName("title"); lay.addWidget(t)
        hint = QLabel("Describe it here, or say: Hey Bubbl, make a picture of a fox in the snow. Add a reference to start from the screen, a file or the webcam.")
        hint.setWordWrap(True); hint.setStyleSheet("color:#8D9BB0; font-size:9pt;"); lay.addWidget(hint)
        self.e_prompt = QPlainTextEdit(); self.e_prompt.setPlaceholderText("What should the picture show? With a reference: what to make of it, e.g. turn this into a watercolour")
        self.e_prompt.setFixedHeight(84); lay.addWidget(self.e_prompt)
        # The reference picture, folded away to one quiet line until it is wanted (a drop anywhere on the window still works).
        hr = QHBoxLayout(); hr.setSpacing(6); hr.setContentsMargins(0, 0, 0, 0)
        self.ref_thumb = QLabel(); self.ref_thumb.setFixedSize(34, 24); self.ref_thumb.setVisible(False); hr.addWidget(self.ref_thumb)
        self.ref_hint = QPushButton(""); self.ref_hint.setObjectName("refhint"); self.ref_hint.setCursor(Qt.CursorShape.PointingHandCursor)
        self.ref_hint.clicked.connect(lambda: self._fold(not self.ref_box.isVisible())); hr.addWidget(self.ref_hint, 1)
        self.ref_x = QPushButton("\u00d7"); self.ref_x.setObjectName("refx"); self.ref_x.setToolTip("Don't use a reference"); self.ref_x.setVisible(False)
        self.ref_x.clicked.connect(lambda: self._set_ref("")); hr.addWidget(self.ref_x)
        lay.addLayout(hr)
        self.ref_box = QWidget(); bl = QVBoxLayout(self.ref_box); bl.setContentsMargins(0, 0, 0, 0); bl.setSpacing(8); self.ref_box.setVisible(False)
        row = QHBoxLayout(); row.setSpacing(6)
        for label, tip, fn in (("Screen", "Grab the screen the mouse is on", self._from_screen), ("File...", "Pick a picture file", self._from_file),
                               ("Webcam", "Take one frame from the webcam", self._from_camera), ("Clear", "No reference", lambda: self._set_ref(""))):
            b = QPushButton(label); b.setToolTip(tip); b.clicked.connect(fn); row.addWidget(b)
        bl.addLayout(row)
        self.drop = QLabel("Drop a picture here, or use a button above"); self.drop.setObjectName("drop"); self.drop.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.drop.setFixedHeight(96); self.drop.setWordWrap(True); bl.addWidget(self.drop)
        lay.addWidget(self.ref_box); self._ref_note()
        self.b_go = QPushButton("Make the picture"); self.b_go.setObjectName("go"); self.b_go.clicked.connect(self._make); lay.addWidget(self.b_go)
        self.status = QLabel(""); self.status.setWordWrap(True); self.status.setStyleSheet("color:#8D9BB0; font-size:9.5pt;"); lay.addWidget(self.status)
        self.b_settings = QPushButton("Open Settings to add a key"); self.b_settings.clicked.connect(self._open_settings); self.b_settings.setVisible(False); lay.addWidget(self.b_settings)
        self.view = QLabel("Your picture will show here"); self.view.setObjectName("result"); self.view.setAlignment(Qt.AlignmentFlag.AlignCenter); self.view.setMinimumHeight(200)
        self.view.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding); lay.addWidget(self.view, 1)
        acts = QHBoxLayout(); acts.setSpacing(6); acts2 = QHBoxLayout(); acts2.setSpacing(6); self.acts = []
        for i, (label, tip, fn) in enumerate( (("Save as...", "Save a copy where you choose", self._save_as), ("Copy", "Copy the picture to the clipboard", self._copy),
                               ("Open", "Open it in your picture viewer", self._open), ("Show in folder", "Open Pictures\\Bubbl with it selected", self._show_folder),
                               ("Use as reference", "Change this picture next", lambda: self._set_ref(self.result)))):
            b = QPushButton(label); b.setToolTip(tip); b.clicked.connect(fn); b.setEnabled(False); (acts if i < 3 else acts2).addWidget(b); self.acts.append(b)
        lay.addLayout(acts); lay.addLayout(acts2)       # two rows, so every label fits
        self.where = QLabel(""); self.where.setWordWrap(True); self.where.setStyleSheet("color:#8D9BB0; font-size:8.5pt;"); lay.addWidget(self.where)

    # ---- opening
    def open_panel(self, prompt="", note="", ref=None, activate=True):
        if prompt: self.e_prompt.setPlainText(prompt)
        if ref is not None: self._set_ref(ref)
        if not self.isVisible():
            scr = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen(); g = scr.availableGeometry()
            self.move(g.x() + g.width() - self.width() - 40, g.y() + max(20, (g.height() - self.height()) // 2))
        self.show(); self.raise_()
        if activate: self.activateWindow(); self.e_prompt.setFocus()
        self._key_note(note)

    def _key_note(self, note=""):
        try: ok = ff_images().ready()
        except Exception as e: ok = False; note = note or f"The picture module did not load ({type(e).__name__})."
        if not ok:
            self.status.setText(note or "No Google Gemini key yet. Paste one in Settings, under AI and API keys, Google Gemini API key. You can get one free at aistudio.google.com.")
            self.status.setStyleSheet("color:#FFB86B; font-size:9.5pt;")
        elif note: self.status.setText(note); self.status.setStyleSheet("color:#8D9BB0; font-size:9.5pt;")
        self.b_settings.setVisible(not ok)

    def _open_settings(self):
        if self.owner is not None and hasattr(self.owner, "panel"): self.owner.panel.open("settings", "pictures")

    # ---- the reference
    def _fold(self, open_):
        self.ref_box.setVisible(open_); self._ref_note()

    def _ref_name(self):
        b = os.path.basename(self.ref); low = b.lower()
        if self.ref == self.result and self.result: return "the last picture"
        if low.startswith("screen "): return "the screen"
        if low.startswith("webcam "): return "the webcam"
        if low.startswith(("dropped ", "copied ")): return "a dropped picture" if low.startswith("dropped ") else "a copied picture"
        return b

    def _ref_note(self):
        """The one-line summary: a chevron and the hint, or a thumbnail and what is in use, with its X."""
        open_ = self.ref_box.isVisible(); chev = "\u25be" if open_ else "\u25b8"
        if self.ref:
            self.ref_hint.setText(f"{chev}  Using {self._ref_name()}"); self.ref_hint.setToolTip(self.ref)
            pm = QPixmap(self.ref)
            if not pm.isNull(): self.ref_thumb.setPixmap(pm.scaled(34, 24, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        else:
            self.ref_hint.setText(f"{chev}  Start from the screen, a file or the webcam (optional)"); self.ref_hint.setToolTip("Show the reference picture choices")
        self.ref_thumb.setVisible(bool(self.ref)); self.ref_x.setVisible(bool(self.ref))

    def _set_ref(self, path):
        self.ref = path if path and os.path.exists(path) else ""
        if not self.ref: self.drop.setPixmap(QPixmap()); self.drop.setText("Drop a picture here, or use a button above"); self._ref_note(); return
        pm = QPixmap(self.ref)
        if pm.isNull(): self.ref = ""; self.drop.setText("That file isn't a picture I can read. Try a PNG, JPEG or WebP."); self._fold(True); return
        self.drop.setPixmap(pm.scaled(self.drop.width() - 12, self.drop.height() - 12, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        self.drop.setToolTip(self.ref); self._fold(True)            # a reference just set opens the choices, so it can be seen and changed

    def _from_screen(self):
        """Step out of the way, grab the screen the mouse is on, come back."""
        self.hide(); QTimer.singleShot(350, self._grab_screen)

    def _grab_screen(self):
        try: p = ff_images().grab_screen()
        except Exception: p = ""
        self.open_panel(); self._set_ref(p)
        if not p: self.status.setText("I couldn't grab the screen.")

    def _from_file(self):
        f, _ = QFileDialog.getOpenFileName(self, "Pick a reference picture", os.path.join(os.path.expanduser("~"), "Pictures"), "Pictures (*.png *.jpg *.jpeg *.webp *.bmp *.gif *.tif *.tiff *.heic *.heif)")
        if f: self._set_ref(f)

    def _from_camera(self):
        if self._job: return
        self.status.setText("Taking a picture with the webcam..."); self._run(lambda: ff_images().grab_camera(), self._camera_done)

    def _camera_done(self, got):
        p, why = got if isinstance(got, tuple) else ("", str(got))
        if p: self._set_ref(p); self.status.setText("Webcam picture added as the reference.")
        else: self.status.setText(f"No webcam picture: {why}.")

    def dragEnterEvent(self, e):
        md = e.mimeData()
        if (md.hasUrls() and any(u.toLocalFile().lower().endswith(self.EXTS) for u in md.urls())) or md.hasImage(): e.acceptProposedAction()

    def dropEvent(self, e):
        md = e.mimeData()
        for u in md.urls():
            if u.toLocalFile().lower().endswith(self.EXTS): self._set_ref(u.toLocalFile()); return
        if md.hasImage():
            img = md.imageData()
            if isinstance(img, QImage) and not img.isNull():
                d = ff_images().REF_DIR; os.makedirs(d, exist_ok=True); p = os.path.join(d, f"dropped {time.strftime('%Y-%m-%d %H.%M.%S')}.png"); img.save(p, "PNG"); self._set_ref(p)

    # ---- making it (on a thread; a timer picks up the answer, so the window never freezes)
    def _run(self, fn, done):
        import threading
        box = {}
        def work():
            try: box["out"] = fn()
            except Exception as ex: box["out"] = ex
        self._job = (box, done); threading.Thread(target=work, daemon=True).start(); self._poll.start(150)

    def _check_job(self):
        if not self._job or "out" not in self._job[0]: return
        box, done = self._job; self._job = None; self._poll.stop(); self.b_go.setEnabled(True); done(box["out"])

    def _make(self):
        if self._job: return
        words = self.e_prompt.toPlainText().strip()
        try: im = ff_images()
        except Exception as e: self.status.setText(f"The picture module did not load ({type(e).__name__})."); return
        if not im.ready(): self._key_note(); return
        if not words: self.status.setText("Write what the picture should show first." if not self.ref else "Write what to make of the reference, e.g. make it a watercolour."); return
        ref = self.ref; prompt = im.ref_prompt(words, "file") if ref else words
        self.b_go.setEnabled(False); self.busy(words)
        self._run(lambda: im.generate(prompt, save=ff_save, refs=[ref] if ref else None), lambda got: self._made(got, words))

    def busy(self, words=""):
        self.status.setStyleSheet("color:#8D9BB0; font-size:9.5pt;"); self.b_settings.setVisible(False)
        self.status.setText("Making the picture with Gemini. This usually takes 10 to 40 seconds.")

    def _made(self, got, words):
        if isinstance(got, Exception): self.show_error(f"Something went wrong: {type(got).__name__}: {got}"); return
        path, note = got
        if not path: self.show_error(f"I couldn't make that picture: {note}."); return
        self.show_result(path, words, note)
        try:
            from PIL import Image
            sys.path.append(os.path.dirname(ff_images().__file__)); import clips as _clips
            with Image.open(path) as pic: _clips.add_image(pic, src="Gemini picture")
            if hasattr(self.owner, "shelf"): self.owner.shelf.reload()
        except Exception as e: log_msg(f"picture not added to clips: {e}")

    def show_error(self, why):
        self.status.setStyleSheet("color:#FFB86B; font-size:9.5pt;"); self.status.setText(why)
        self.b_settings.setVisible("key" in why.lower())

    def show_result(self, path, words="", note=""):
        self.result = path; self._fit_result()
        for b in self.acts: b.setEnabled(True)
        self.status.setStyleSheet("color:#8D9BB0; font-size:9.5pt;"); self.b_settings.setVisible(False)
        self.status.setText((note.strip() + "  " if note and note.strip() else "") + "Done. It's in My clips too.")
        self.where.setText(f"Saved to {path}")

    def _fit_result(self):
        if not self.result: return
        pm = QPixmap(self.result)
        if not pm.isNull(): self.view.setPixmap(pm.scaled(max(50, self.view.width() - 12), max(50, self.view.height() - 12), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))

    def resizeEvent(self, e):
        super().resizeEvent(e); self._fit_result()
        if self.ref:                                                     # rescale the reference, leaving it folded or open as it was
            pm = QPixmap(self.ref)
            if not pm.isNull(): self.drop.setPixmap(pm.scaled(max(20, self.drop.width() - 12), max(20, self.drop.height() - 12), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))

    # ---- the result
    def _save_as(self):
        if not self.result: return
        ext = os.path.splitext(self.result)[1]
        f, _ = QFileDialog.getSaveFileName(self, "Save the picture", os.path.join(os.path.expanduser("~"), "Pictures", os.path.basename(self.result)), f"Picture (*{ext})")
        if f:
            import shutil
            try: shutil.copyfile(self.result, f); self.where.setText(f"Saved a copy to {f}")
            except OSError as e: self.where.setText(f"Couldn't save there: {e}")

    def _copy(self):
        if self.result: QApplication.clipboard().setImage(QImage(self.result)); self.where.setText("Copied. Paste it anywhere with Ctrl+V.")

    def _open(self):
        if self.result: os.startfile(self.result)

    def _show_folder(self):
        if self.result:
            import subprocess
            subprocess.Popen(["explorer", "/select,", os.path.normpath(self.result)])


class VideoPanel(QWidget):
    """A video Bubbl made: it plays here (play/pause, scrub), with Save as, Show in folder and Open in your player. While
    Google is still making one, it says so and how long it has been; the person keeps working meanwhile."""
    def __init__(self, owner=None):
        super().__init__()
        self.owner = owner; self.path = ""; self.player = None
        self.setObjectName("picwin"); self.setWindowTitle("Bubbl: Video"); self.setStyleSheet(PICTURE_QSS)
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.WindowStaysOnTopHint); self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating); self.resize(640, 520); self.setMinimumSize(460, 380)
        lay = QVBoxLayout(self); lay.setContentsMargins(20, 16, 20, 16); lay.setSpacing(8)
        self.t = QLabel("Your video"); self.t.setObjectName("title"); self.t.setWordWrap(True); lay.addWidget(self.t)
        self.status = QLabel(""); self.status.setWordWrap(True); self.status.setStyleSheet("color:#8D9BB0; font-size:9.5pt;"); lay.addWidget(self.status)
        self.view = None
        try:
            from PyQt6.QtMultimedia import QMediaPlayer, QAudioOutput
            from PyQt6.QtMultimediaWidgets import QVideoWidget
            self.view = QVideoWidget(); self.player = QMediaPlayer(self); self.audio = QAudioOutput(self); self.player.setAudioOutput(self.audio); self.player.setVideoOutput(self.view)
            self.player.playbackStateChanged.connect(lambda st: self.b_play.setText("Pause" if st == QMediaPlayer.PlaybackState.PlayingState else "Play"))
            self.player.positionChanged.connect(lambda ms: (self.seek.blockSignals(True), self.seek.setValue(int(ms)), self.seek.blockSignals(False)))
            self.player.durationChanged.connect(lambda ms: self.seek.setRange(0, int(ms)))
        except Exception as e:
            log_msg(f"video player unavailable: {e}")
        if self.view is not None: self.view.setMinimumHeight(220); lay.addWidget(self.view, 1)
        else:
            self.view_note = QLabel("This copy can't play video inside Bubbl. Use Open in my player."); self.view_note.setWordWrap(True); self.view_note.setObjectName("result"); lay.addWidget(self.view_note, 1)
        self.seek = QSlider(Qt.Orientation.Horizontal); self.seek.sliderMoved.connect(lambda v: self.player and self.player.setPosition(int(v))); lay.addWidget(self.seek)
        row = QHBoxLayout(); row.setSpacing(6); self.acts = []
        self.b_play = QPushButton("Play"); self.b_play.clicked.connect(self._toggle)
        for b, fn in ((self.b_play, None), (QPushButton("Save as..."), self._save_as), (QPushButton("Show in folder"), self._folder), (QPushButton("Open in my player"), self._open)):
            if fn: b.clicked.connect(fn)
            b.setEnabled(False); row.addWidget(b); self.acts.append(b)
        lay.addLayout(row)
        self.where = QLabel(""); self.where.setWordWrap(True); self.where.setStyleSheet("color:#8D9BB0; font-size:8.5pt;"); lay.addWidget(self.where)

    def _place(self):
        if not self.isVisible():
            scr = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen(); g = scr.availableGeometry()
            self.move(g.x() + g.width() - self.width() - 40, g.y() + max(20, (g.height() - self.height()) // 2))
        self.show(); self.raise_()

    def busy(self, prompt, note):
        self.t.setText(prompt[:1].upper() + prompt[1:] if prompt else "Your video"); self.status.setStyleSheet("color:#8D9BB0; font-size:9.5pt;")
        self.status.setText((note or "Google is making it.") + " Videos take a minute or more; keep working, Bubbl will say when it's ready."); self._place()

    def error(self, prompt, note):
        if prompt: self.t.setText(prompt[:1].upper() + prompt[1:])
        self.status.setStyleSheet("color:#FFB86B; font-size:9.5pt;"); self.status.setText(note or "I couldn't make the video."); self._place()

    def show_video(self, path, prompt=""):
        self.path = path; self.t.setText((prompt[:1].upper() + prompt[1:]) if prompt else "Your video")
        self.status.setStyleSheet("color:#8D9BB0; font-size:9.5pt;"); self.status.setText("Ready. Made with Gemini Omni Flash (it carries Google's SynthID mark).")
        self.where.setText(f"Saved to {path}")
        for b in self.acts: b.setEnabled(True)
        self.b_play.setEnabled(self.player is not None)
        self._place()
        if self.player is not None: self.player.setSource(QUrl.fromLocalFile(path)); self.player.play()

    def _toggle(self):
        if self.player is None: return
        from PyQt6.QtMultimedia import QMediaPlayer
        self.player.pause() if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState else self.player.play()

    def _save_as(self):
        if not self.path: return
        f, _ = QFileDialog.getSaveFileName(self, "Save the video", os.path.join(os.path.expanduser("~"), "Videos", os.path.basename(self.path)), "Video (*.mp4)")
        if f:
            import shutil
            try: shutil.copyfile(self.path, f); self.where.setText(f"Saved a copy to {f}")
            except OSError as e: self.where.setText(f"Couldn't save there: {e}")

    def _folder(self):
        if self.path:
            import subprocess
            subprocess.Popen(["explorer", "/select,", os.path.normpath(self.path)])

    def _open(self):
        if self.path: os.startfile(self.path)

    def hideEvent(self, e):
        if self.player is not None: self.player.pause()
        super().hideEvent(e)


class AnswerWindow(QWidget):
    """An answer in a window of its own ("show the weather in a separate window", "open that in a window"): it stays until
    closed, can be moved and resized, and its words can be selected and copied."""
    def __init__(self, owner=None):
        super().__init__()
        self.owner = owner; self.url = ""
        self.setObjectName("picwin"); self.setWindowTitle("Bubbl"); self.setStyleSheet(PICTURE_QSS + "QTextBrowser { background:transparent; border:none; font-size:11pt; }")
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.WindowStaysOnTopHint); self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.resize(520, 440); self.setMinimumSize(360, 240)
        lay = QVBoxLayout(self); lay.setContentsMargins(20, 16, 20, 16); lay.setSpacing(8)
        self.t = QLabel(""); self.t.setObjectName("title"); self.t.setWordWrap(True); lay.addWidget(self.t)
        self.pic = QLabel(""); self.pic.setAlignment(Qt.AlignmentFlag.AlignCenter); self.pic.setVisible(False); lay.addWidget(self.pic)
        from PyQt6.QtWidgets import QTextBrowser
        self.body = QTextBrowser(); self.body.setOpenExternalLinks(True); lay.addWidget(self.body, 1)
        self.src = QLabel(""); self.src.setWordWrap(True); self.src.setStyleSheet("color:#8D9BB0; font-size:9pt;"); lay.addWidget(self.src)
        row = QHBoxLayout(); b_copy = QPushButton("Copy text"); b_open = QPushButton("Open the source"); b_close = QPushButton("Close")
        b_copy.clicked.connect(lambda: QApplication.clipboard().setText((self.t.text() + "\n\n" + self.body.toPlainText()).strip()))
        b_open.clicked.connect(lambda: self.url and QDesktopServices.openUrl(QUrl(self.url))); b_close.clicked.connect(self.hide)
        self.b_open = b_open; row.addWidget(b_copy); row.addWidget(b_open); row.addStretch(1); row.addWidget(b_close); lay.addLayout(row)

    def show_window(self, title, text, source="", url="", image=""):
        self.t.setText(title or "Bubbl"); self.setWindowTitle(f"Bubbl: {title}" if title else "Bubbl"); self.body.setPlainText(text or "")
        self.url = url; self.b_open.setVisible(bool(url)); self.src.setText(source + (f"  ·  {url}" if url and url not in source else "") if (source or url) else ""); self.src.setVisible(bool(source or url))
        pm = QPixmap(image) if image and os.path.exists(image) else QPixmap()
        self.pic.setVisible(not pm.isNull())
        if not pm.isNull(): self.pic.setPixmap(pm.scaled(460, 220, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        if not self.isVisible():
            scr = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen(); g = scr.availableGeometry()
            self.move(g.x() + (g.width() - self.width()) // 2, g.y() + (g.height() - self.height()) // 3)
        self.show(); self.raise_()


class AnswerCard(QWidget):
    """A quick answer on frosted glass beside the bubble: a title, a few lines of text, maybe a picture, and where it came
    from. Nothing is dimmed and the card lets clicks through, apart from its X and its source line (which opens the page)."""
    MAXW, PAD, M, FADE = 460, 18, 28, 0.26      # widest card, inner padding, room round the card for its shadow, fade time

    def __init__(self, owner=None):
        super().__init__()
        self.owner = owner
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool | Qt.WindowType.WindowTransparentForInput | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground); self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground); self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("Bubbl Answer")
        self.title = ""; self.text = ""; self.source = ""; self.url = ""; self.pic = None; self._glass = True; self._frost = None
        self._t0 = 0.0; self._until = 0.0; self._closing = None; self._card = QRectF(); self._lay = {}
        self.closer = FrameClose(self.clear); self.closer.setToolTip("Close the answer"); self.closer.setWindowTitle("Bubbl Close Answer")
        self.link = HotSpot(self._open)
        self.timer = QTimer(self); self.timer.setTimerType(Qt.TimerType.PreciseTimer); self.timer.timeout.connect(self._tick)

    @staticmethod
    def _fonts():
        tf = QFont("Segoe UI"); tf.setPointSizeF(12.5); tf.setWeight(QFont.Weight.Bold)
        bf = QFont("Segoe UI"); bf.setPointSizeF(10.5)
        sf = QFont("Segoe UI"); sf.setPointSizeF(8.5); sf.setWeight(QFont.Weight.DemiBold)
        return tf, bf, sf

    def _host(self):
        try: h = QUrl(self.url).host(); return h[4:] if h.startswith("www.") else h
        except Exception: return ""

    def _measure(self):
        """Work out the card's size and where each part goes, in card coordinates."""
        tf, bf, sf = self._fonts(); tm, bm, sm = QFontMetrics(tf), QFontMetrics(bf), QFontMetrics(sf); P = self.PAD; inner = self.MAXW - 2 * P
        pic = self.pic; side = top = None
        if pic is not None:
            aspect = pic.width() / max(1.0, float(pic.height()))
            if aspect >= 1.25: ph = min(190.0, inner / aspect); top = QRectF(P, P, inner, ph)          # a wide picture goes across the top
            else: pw = 112.0; side = QRectF(P, P, pw, min(150.0, max(80.0, pw / aspect)))               # a tall or square one sits at the left
        tw = inner - (side.width() + 14 if side is not None else 0); xclose = 30.0                      # the title leaves room for the X
        title = wrap_words(tm, self.title, tw - (xclose if top is None else 0), 2) if self.title else []
        body = wrap_words(bm, self.text, tw, 12) if self.text else []
        src = ""
        if self.source or self.url:
            host = self._host(); src = self.source + (f"  ·  {host}" if host and host.lower() not in self.source.lower() else "") if self.source else host
        src = sm.elidedText(src, Qt.TextElideMode.ElideRight, int(inner)) if src else ""
        widest = max([tm.horizontalAdvance(l) + (xclose if top is None else 0) for l in title] + [bm.horizontalAdvance(l) for l in body] + [sm.horizontalAdvance(src)] + [0])
        cw = self.MAXW if (pic is not None) else max(240.0, min(float(self.MAXW), widest + 2 * P + 4))
        tw = cw - 2 * P - (side.width() + 14 if side is not None else 0)
        th = len(title) * tm.lineSpacing(); bh = len(body) * bm.lineSpacing(); gap = 6.0 if (title and body) else 0.0
        y0 = P + (top.height() + 12 if top is not None else 0); tx = P + (side.width() + 14 if side is not None else 0)
        text_h = th + gap + bh; col_h = max(text_h, side.height() if side is not None else 0)
        sy = y0 + col_h + (10 if src else 0); ch = sy + (sm.height() + 2 if src else 0) + P - (4 if src else 0)
        if top is not None: top.setWidth(cw - 2 * P)
        self._lay = {"title": title, "body": body, "src": src, "tx": tx, "tw": tw, "y0": y0, "gap": gap, "top": top, "side": side, "sy": sy, "fonts": (tf, bf, sf)}
        return cw, ch

    def _anchor(self, cw, ch):
        """Where the card goes: above the bubble (or below it when it sits high up), wholly on its screen."""
        home = getattr(self.owner, "home", None)
        if home is not None and home.isVisible():
            bx = home.x() + home._c.x(); by = home.y() + home._c.y()
            scr = QGuiApplication.screenAt(QPoint(int(bx), int(by))) or QGuiApplication.primaryScreen()
            above = by + home.R - max(home._target_h(), home.R * 2) - 16; below = by + home.R + 16
        else:
            scr = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen(); a = scr.availableGeometry()
            bx = a.right() - cw / 2 - 24; above = a.bottom() - 16; below = above
        a = scr.availableGeometry(); x = max(a.left() + 8.0, min(a.right() - 8.0 - cw, bx - cw / 2))
        y = above - ch
        if y < a.top() + 8: y = min(a.bottom() - 8.0 - ch, below)
        return scr, QRectF(x, max(a.top() + 8.0, y), cw, ch)

    def show_answer(self, title, text, source="", url="", image="", ttl=30.0):
        self.title, self.text, self.source, self.url = title.strip(), text.strip(), source.strip(), url.strip()
        img = QImage(image) if image and os.path.isfile(image) else QImage(); self.pic = None if img.isNull() else img
        if self.isVisible():
            # A new answer over an old one: take the old card away first so the frosted picture is of the screen, not of us.
            self.hide(); self.closer.hide(); self.link.hide(); QApplication.processEvents(); time.sleep(0.03)
        cw, ch = self._measure(); scr, r = self._anchor(cw, ch); M = self.M
        self.setGeometry(int(r.x()) - M, int(r.y()) - M, int(cw) + 2 * M, int(ch) + 2 * M); self._card = QRectF(M, M, int(cw), int(ch))
        self._glass = card_style() == "glass"; g = scr.geometry()
        self._frost = grab_frost(scr, QRect(int(r.x()) - g.x(), int(r.y()) - g.y(), int(cw), int(ch))) if self._glass else None
        self.setAccessibleName(self.title or "Answer"); self.setAccessibleDescription(self.text[:400])
        now = time.monotonic(); self._t0 = now; self._until = now + ttl; self._closing = None
        self.show(); self.raise_(); self.timer.start(16); self.update()

    def clear(self):
        self.closer.hide(); self.link.hide()
        if self.isVisible() and self._closing is None: self._closing = time.monotonic(); self.timer.start(16)

    def _open(self):
        u = QUrl(self.url)
        if u.scheme() in ("http", "https"): QDesktopServices.openUrl(u)

    def _tick(self):
        now = time.monotonic()
        if self._closing is None and now > self._until: self.clear()
        if self._closing is not None:
            if now - self._closing > self.FADE: self.timer.stop(); self.hide(); self._frost = None; self.pic = None; return
        elif now - self._t0 > 0.18 and not self.closer.isVisible():
            # Once it has arrived, the two parts that take a click: the X, and the source line when there is a page to open.
            g = self.geometry(); c = self._card.translated(g.x(), g.y())
            self.closer.move(int(c.right() - 38), int(c.top() + 8)); self.closer.show(); self.closer.raise_()
            if self.url and self._lay.get("src"):
                sm = QFontMetrics(self._lay["fonts"][2]); w = sm.horizontalAdvance(self._lay["src"]) + 8
                self.link.setToolTip(f"Open {self.url[:200]}"); self.link.setGeometry(int(c.left() + self.PAD - 4), int(c.top() + self._lay["sy"] - 3), int(w), sm.height() + 6); self.link.show(); self.link.raise_()
        self.timer.setInterval(16 if (now - self._t0 < 0.4 or self._closing is not None) else 50)       # once it is in, only the oil film moves
        self.update()

    def paintEvent(self, e):
        try:
            now = time.monotonic(); u = min(1.0, (now - self._t0) / self.FADE); a = u
            if self._closing is not None: a *= max(0.0, 1 - (now - self._closing) / self.FADE)
            p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing); p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            card = self._card; L = self._lay; tf, bf, sf = L["fonts"]; P = self.PAD
            grow = 0.94 + 0.06 * (1 - (1 - u) ** 3)                             # it swells up out of the bubble below it
            p.setOpacity(a); p.translate(card.center().x(), card.bottom()); p.scale(grow, grow); p.translate(-card.center().x(), -card.bottom())
            body = QPainterPath(); body.addRoundedRect(card, 22, 22); p.setPen(Qt.PenStyle.NoPen)
            if self._glass: card_shadow(p, body); glass_card(p, body, card.center(), 120, now * 0.05, self._frost, origin=QPointF(card.topLeft()), dark=0.66)
            else: p.setBrush(QColor(*INK, 244)); p.drawPath(body); paint_oil(p, body, card.center(), 120, now * 0.05, dark=1.0)
            p.translate(card.topLeft())
            box = L["top"] or L["side"]
            if box is not None and self.pic is not None:
                # The picture fills its rounded frame, cropped at the edges rather than squashed.
                pic = self.pic; k = max(box.width() / pic.width(), box.height() / pic.height()); sw, sh = box.width() / k, box.height() / k
                src = QRectF((pic.width() - sw) / 2, (pic.height() - sh) / 2, sw, sh); clip = QPainterPath(); clip.addRoundedRect(box, 12, 12)
                p.save(); p.setClipPath(clip); p.drawImage(box, pic, src); p.restore()
                p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QPen(QColor(255, 255, 255, 60), 1.0)); p.drawPath(clip)
            tm, bm, sm = QFontMetrics(tf), QFontMetrics(bf), QFontMetrics(sf); y = L["y0"]; tx, tw = L["tx"], L["tw"]
            left = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
            p.setFont(tf); p.setPen(QColor(INK_TEXT))
            for l in L["title"]: shadow_text(p, QRectF(tx, y, tw, tm.lineSpacing()), left, l); y += tm.lineSpacing()
            y += L["gap"]; p.setFont(bf); p.setPen(QColor("#DCE5F0"))
            for l in L["body"]: shadow_text(p, QRectF(tx, y, tw, bm.lineSpacing()), left, l, 0.9); y += bm.lineSpacing()
            if L["src"]:
                sr = QRectF(P, L["sy"], card.width() - 2 * P, sm.height() + 2); p.setFont(sf); p.setPen(QColor("#A9DDFB" if self.url else "#AEBBCC"))
                shadow_text(p, sr, left, L["src"], 0.8)
                if self.url:                                                     # a thin underline says it opens
                    p.setPen(QPen(QColor(169, 221, 251, 120), 1.0)); p.drawLine(QPointF(P, sr.bottom()), QPointF(P + sm.horizontalAdvance(L["src"]), sr.bottom()))
        except Exception as ex: log_msg(f"ANSWER PAINT ERROR: {ex}")
