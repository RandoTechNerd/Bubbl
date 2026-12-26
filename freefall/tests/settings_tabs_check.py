"""Settings with its tabs down the side: every control is on exactly one tab, each one still saves what it saved before, and
everything that opens Settings at a place lands on the right tab. Off screen, with its own settings folder and made-up keys.
Run: python tests/settings_tabs_check.py"""
import os, sys, tempfile
home = tempfile.mkdtemp(prefix="bubbl_tabs_"); os.environ.update(APPDATA=home, BUBBL_DATA=home, FREEFALL_PORT="47963", QT_QPA_PLATFORM="offscreen")
if sys.platform != "win32": os.environ.setdefault("BUBBL_PLATFORM", "fake")
else: os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")          # off screen, Qt has no letters of its own on Windows: every one is a wide box
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path[:0] = [os.path.dirname(ROOT), ROOT]; os.chdir(ROOT)
from unittest.mock import MagicMock
from PyQt6.QtWidgets import QAbstractButton, QApplication, QCheckBox, QComboBox, QLineEdit, QSlider, QWidget
app = QApplication([])
from mag import menu
from mag.base import ff_load, ff_save
bad = []
def check(name, ok, extra=""):
    ok or bad.append(name); print(("PASS " if ok else "FAIL ") + name + (f"  [{str(extra)[:300]}]" if not ok and extra != "" else ""))
menu.protect = lambda t: "locked:" + str(len(t))
own = MagicMock(); own.home.isVisible.return_value = False; own.home._rescale.return_value = False
p = menu.BubblePanel(own); p.open("settings"); app.processEvents()
def tab(): return next(k for k, (b, a, _) in p._tabs.items() if a is p.tab_pages.currentWidget() and b.isChecked())
def where(w): return next((k for k, (_, a, _l) in p._tabs.items() if a.widget().isAncestorOf(w)), None)

check("the tabs, in order", [b.text() for b, _, _ in p._tabs.values()] == ["General", "Voice", "AI and API keys", "Recording", "Permissions", "Advanced"]); check("it opens on General", tab() == "general")
for k, (b, a, _) in p._tabs.items(): b.click(); check(f"a click on {b.text()} turns to it, and only it is lit", tab() == k and sum(x.isChecked() for x, _, _ in p._tabs.values()) == 1)
named = {k: v for k, v in vars(p).items() if isinstance(v, QWidget) and k not in ("stack", "tab_pages", "b_set", "b_faq")}
lost = [k for k, v in named.items() if where(v) is None]; check("every named control is on a tab", not lost, lost)
PLACES = {"general": "e_name c_rest s_size s_presence c_dark c_simple c_unclear c_city c_clipwatch", "voice": "c_speak c_voice cb_taps cb_ptt c_phones", "ai": "s_speed g_model c_ai c_spend c_cost e_key e_url e_model e_cf e_cftok e_img l_vid",
          "recording": "e_shots c_keepshots g_creator", "permissions": "", "advanced": "c_marks_ttl c_improve c_dec e_cmp b_cmp"}
for k, ns in PLACES.items(): wrong = [n for n in ns.split() if where(getattr(p, n)) != k]; check(f"{k}: what belongs there is there", not wrong, wrong)
check("every key box is with the other keys", {where(e) for e, *_ in p._opt.values()} == {"ai"}); check("Know me is under Permissions", {where(c) for c in p.c_know.values()} == {"permissions"})

# every tick box: clicked, saved, and shown again as it was left
boxes = {"c_rest": "rest", "c_dark": "bubble", "c_simple": "simple", "c_city": "guess_city", "c_clipwatch": "clips_watch", "c_speak": "speak", "c_phones": "headphones", "c_ai": "ai", "c_spend": "ai_spend", "c_cost": "show_cost", "c_keepshots": "keep_shots"}
for n, key in boxes.items():
    c = getattr(p, n); was, before = c.isChecked(), ff_load().get(key); c.click(); p._load(); check(f"{n} saves {key}", c.isChecked() != was and ff_load().get(key) != before, ff_load().get(key)); c.click()
for k, c in p.c_know.items(): c.click(); p._load(); check(f"{k} saves", ff_load().get(k) is True and c.isChecked()); c.click()
drops = {"c_voice": "voice", "cb_taps": "ctrl_taps", "cb_ptt": "ptt_key", "c_marks_ttl": "marks_ttl", "c_improve": "improve_with", "c_dec": "jev_provider"}
for n, key in drops.items():
    c = getattr(p, n); i = 1 if c.currentIndex() != 1 else 2; c.setCurrentIndex(i); check(f"{n} saves {key}", ff_load().get(key) not in (None, ""), ff_load().get(key)); p._load(); check(f"{n} shows it again", c.currentIndex() == i, c.currentIndex())
for k, c in p.c_clicks.items(): i = (c.currentIndex() + 1) % c.count(); c.setCurrentIndex(i); check(f"{k} saves", ff_load().get(k) == c.itemData(i))
for n, key, v in (("s_size", "bubble_size", 140), ("s_presence", "presence", 3), ("s_speed", "speed_accuracy", 1)): getattr(p, n).setValue(v); check(f"{n} saves {key}", ff_load().get(key) == v)
for b, want in ((0, "wake"), (1, "ptt"), (2, "both")): p.g_mode.button(b).click(); check(f"how it listens: {want}", ff_load().get("mode", "both") == want)
p.e_name.setText("gerald"); p.e_name.editingFinished.emit(); check("the name saves", ff_load().get("name") == "Gerald")
p.e_key.setText("sk-ant-made-up"); p._save(); check("the main key is locked away and its box emptied", ff_load().get("claude_key") == "locked:14" and p.e_key.text() == "")
for n, (e, mark, *_ ) in p._opt.items():
    if n == "image": continue
    e.setText("made-up-key"); p._opt_save(n); check(f"the {n} key is locked away and its box emptied", ff_load().get(n + "_key") == "locked:11" and e.text() == "" and not mark.isHidden())
p._cftok_save(); check("saving no token says so, beside it", "Paste the token" in p.l_cftmsg.text() and where(p.l_cftmsg) == "ai" and not p.l_cftmsg.isHidden())
p.e_cftok.setText("made-up"); p._cftok_save(); check("the token is locked away", ff_load().get("cf_token") == "locked:7" and "saved" in p.l_cftmsg.text().lower()); p._cftok_clear(); check("and cleared", not ff_load().get("cf_token"))
check("no key is in any box or label", not any("made-up" in (w.text() if hasattr(w, "text") else "") for w in p.findChildren(QWidget)))

for sec, k in (("ai", "ai"), ("pictures", "ai"), ("knowme", "permissions"), ("videos", "recording"), ("video keys", "recording"), ("Decision model", "advanced")):
    p.show_tab("general"); p._show_section(sec); check(f"opening Settings at {sec} turns to {k}", tab() == k, tab())
p.show_tab("advanced"); p.open("faq", "Making videos"); p._show_section("Making videos"); check("the FAQ still opens at its own places", p.stack.currentIndex() == 1); p.open("settings"); check("Settings comes back to the tab it was on", tab() == "advanced")
p.show_tab("ai"); app.processEvents(); bar = p._scroll_area().verticalScrollBar(); check("the ruler and the wheel move the tab in front", p._scroll_area() is p._tabs["ai"][1] and bar.maximum() > 0); p._ruler_go(1.0); check("to its end", bar.value() == bar.maximum())
for k, (_, a, _l) in p._tabs.items(): p.show_tab(k); app.processEvents(); check(f"{k}: nothing is cut off at the side", a.widget().minimumSizeHint().width() <= a.viewport().width(), (a.widget().minimumSizeHint().width(), a.viewport().width()))
p.hide(); print("ALL PASS" if not bad else f"{len(bad)} FAILED: {bad}"); sys.exit(bool(bad))
