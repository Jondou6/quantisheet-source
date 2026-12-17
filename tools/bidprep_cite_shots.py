"""Pictures of Bid Prep's cited lines (Dec 15): the window with the
citations and the watch list, the page opened with the sentence
highlighted, and the Watch List window - on the made-up spec book of
tests/test_bidprep_cite_dec15.py.

    python tools/bidprep_cite_shots.py OUT_DIR
"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["QUANTISHEET_NO_OPEN"] = "1"

from PySide6.QtWidgets import QApplication, QDialog, QMessageBox   # noqa

from app import settings, theme                                    # noqa

TMP = tempfile.mkdtemp(prefix="quantisheet-cite-")
settings.DIR = os.path.join(TMP, "cfg")
settings.PATH = os.path.join(settings.DIR, "settings.json")
settings._cache = {"author": "Pat Morgan"}
QMessageBox.information = staticmethod(lambda *a, **k: 0)
QDialog.exec = lambda self, *a: 0


def main(argv):
    out = argv[0] if argv else os.path.join(ROOT, ".run", "bidprep-cite")
    os.makedirs(out, exist_ok=True)
    import test_bidprep_cite_dec15 as t
    pdf = os.path.join(TMP, "New Middle School Project Manual.pdf")
    t.book().save(pdf)
    app = QApplication.instance() or QApplication([])
    theme.apply(app, "light")
    from app.main_window import MainWindow
    w = MainWindow()
    w.resize(1500, 950)
    w.show()
    w.open_path(pdf)
    app.processEvents()
    dlg = w.bid_prep(show=False)
    dlg.resize(1280, 820)
    dlg.show()
    for _ in range(5):
        app.processEvents()
    dlg.grab().save(os.path.join(out, "1-window-cited.png"))
    # the watch list's results
    tree = dlg.tree
    tops = [tree.topLevelItem(i) for i in range(tree.topLevelItemCount())]
    head = next(x for x in tops if x.text(0) == "Your watch list")
    tree.scrollToItem(head, tree.ScrollHint.PositionAtTop)
    for _ in range(5):
        app.processEvents()
    dlg.grab().save(os.path.join(out, "2-window-watch-list.png"))
    # the page, the sentence highlighted
    war = next(x for x in tops if x.text(0) == "Warranty terms").child(0)
    dlg.go(war)
    dlg.hide()
    for _ in range(8):
        app.processEvents()
    w.grab().save(os.path.join(out, "3-page-highlighted.png"))
    from app.watchlist_ui import WatchListDialog
    wl = WatchListDialog(w, dlg.fp)
    wl.show()
    for _ in range(5):
        app.processEvents()
    wl.grab().save(os.path.join(out, "4-watch-list-window.png"))
    print("saved", out)


if __name__ == "__main__":
    main(sys.argv[1:])
