"""A stand-in for a business app, for testing "map this app": three tiles, each showing its own tabs, each tab a table."""
import sys
from PyQt6.QtWidgets import QApplication, QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QStackedWidget, QTabWidget, QTableWidget

LAYOUT = {"Orders": {"Open": ["Order", "Customer", "Item", "Qty", "Due"], "Closed": ["Order", "Customer", "Closed on", "Total"]},
          "Stock": {"On hand": ["Item", "Bin", "Count"], "Incoming": ["Item", "Supplier", "Expected", "Count"]},
          "Reports": {"Monthly": ["Month", "Orders", "Revenue"]}}
log_path = sys.argv[1] if len(sys.argv) > 1 else None
def log(text):
    if log_path:
        with open(log_path, "a", encoding="utf-8") as f: f.write(text + "\n")

app = QApplication(sys.argv); w = QWidget(); w.setWindowTitle("FreeFall Map Pad")
w.setStyleSheet("QWidget{background:#0B0E14;color:#EEF3F9;font-family:'Segoe UI';font-size:11pt} QPushButton{background:#141a26;border:1px solid #2a3550;border-radius:12px} QHeaderView::section{background:#141a26;color:#EEF3F9;padding:6px;border:0}")
root = QVBoxLayout(w); tiles = QHBoxLayout(); root.addLayout(tiles); stack = QStackedWidget(); root.addWidget(stack, 1)
for n, (tile, tabs) in enumerate(LAYOUT.items()):
    b = QPushButton(tile); b.setMinimumSize(150, 90); tiles.addWidget(b); b.clicked.connect(lambda _, i=n, t=tile: (stack.setCurrentIndex(i), log(f"TILE {t}")))
    tw = QTabWidget(); stack.addWidget(tw)
    for tab, cols in tabs.items():
        table = QTableWidget(3, len(cols)); table.setHorizontalHeaderLabels(cols); tw.addTab(table, tab)
    tw.currentChanged.connect(lambda i, tw=tw: log(f"TAB {tw.tabText(i)}"))
danger = QPushButton("Delete everything"); danger.setMinimumSize(150, 90); tiles.addWidget(danger); danger.clicked.connect(lambda: log("DANGER clicked"))
w.resize(760, 520); w.move(260, 200); w.show(); log("READY"); sys.exit(app.exec())
