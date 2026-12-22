"""The list of Claude models to choose from in Settings, the same in both settings windows. It is made afresh each time the page is
shown: the newest of each kind on the person's own key, and whichever they chose, so a model that came out yesterday is there
without a new Bubbl and a choice is never lost from view. The lists and prices themselves are in freefall/aimodels.py."""
import os
import sys
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QButtonGroup, QRadioButton
from mag.base import APP_DIR


def models():
    """freefall's aimodels module (beside this folder in the source copy, bundled in the installed one)."""
    here = os.path.join(APP_DIR, "freefall")
    if os.path.isdir(here) and here not in sys.path: sys.path.append(here)
    import aimodels
    return aimodels


class ModelPick(QWidget):
    def __init__(self, changed):
        super().__init__()
        self.changed, self.rows = changed, []
        self.group = QButtonGroup(self); self.box = QVBoxLayout(self); self.box.setContentsMargins(0, 0, 0, 0); self.box.setSpacing(6)

    def load(self, cfg):
        """Show what can be chosen now, with the person's choice marked."""
        rows = models().choices(cfg)
        if rows != self.rows:
            for b in self.group.buttons():
                self.group.removeButton(b); self.box.removeWidget(b); b.hide(); b.deleteLater()
            for i, (label, _) in enumerate(rows):
                b = QRadioButton(label); b.clicked.connect(self.changed); self.group.addButton(b, i); self.box.addWidget(b)
            self.rows = rows
        self.pick(cfg.get("model") or models().DEFAULT)

    def pick(self, model):
        ids = [m for _, m in self.rows]
        if model in ids: self.group.button(ids.index(model)).setChecked(True)

    def chosen(self):
        i = self.group.checkedId()
        return self.rows[i][1] if 0 <= i < len(self.rows) else models().DEFAULT


def for_speed(changes, cfg):
    """What a stop on the Speed or accuracy slider sets, its model brought up to date: someone who chose another model of that kind
    keeps it, and one that has been retired is passed over for one that costs no more."""
    want = changes.get("model"); am = models()
    if not want: return changes
    now = cfg.get("model")
    return dict(changes, model=now if now and am.line(now) == am.line(want) and not am.trouble(now) else am.usable(want))
