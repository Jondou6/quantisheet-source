"""Screenshots for the Microsoft Store listing (Dec 1), at 1920 x 1080,
of the made-up practice plan only - no real drawings, no prices.

    python tools/store_shots.py OUT_DIR

1 takeoff.png    floor plan with lengths, areas and counts, quantities panel
2 pages.png      Organize Pages with the plan set
3 start.png      the start page
4 plumbing.png   pipe runs measured on the plumbing sheet
"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["QUANTISHEET_NO_AUTO_PRINTER"] = "1"
if os.path.isdir(r"C:\Windows\Fonts"):
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

import fitz                                                   # noqa: E402
from PySide6.QtWidgets import QApplication                    # noqa: E402

from app import settings, theme                               # noqa: E402

TMP = tempfile.mkdtemp(prefix="quantisheet-store-shots-")
settings.DIR = os.path.join(TMP, "cfg")
settings.PATH = os.path.join(settings.DIR, "settings.json")
settings._cache = None
SIZE = (1920, 1080)


def _ft(x, y):
    """A practice-plan point in feet -> page points (app/practice._p)."""
    from app import practice
    return practice._p(x, y)


def takeoff_marks(doc):
    """Made-up takeoff in the browser-viewer format (app/webmarks.py):
    page points turned into PDF points."""
    marks = []

    def pdf_pts(page_no, pts):
        inv = ~doc[page_no].transformation_matrix
        return [list(fitz.Point(*_ft(x, y)) * inv) for x, y in pts]

    # A-101: exterior wall, partition walls, rooms, doors
    marks.append({"type": "length", "page": 0, "group": "Exterior Wall",
                  "pts": pdf_pts(0, [(0, 0), (60, 0), (60, 40), (0, 40),
                                     (0, 0)])})
    marks.append({"type": "length", "page": 0, "group": "Partition",
                  "pts": pdf_pts(0, [(24, 0.7), (24, 39.3)])})
    marks.append({"type": "length", "page": 0, "group": "Partition",
                  "pts": pdf_pts(0, [(0.7, 20), (59.3, 20)])})
    marks.append({"type": "area", "page": 0, "group": "Carpet",
                  "pts": pdf_pts(0, [(0.7, 0.7), (24, 0.7), (24, 20),
                                     (0.7, 20)])})
    marks.append({"type": "area", "page": 0, "group": "Sealed Concrete",
                  "pts": pdf_pts(0, [(42.4, 20.4), (59.3, 20.4),
                                     (59.3, 39.3), (42.4, 39.3)])})
    for x, y in ((25, 17.5), (21.5, 21), (43, 24.5)):
        marks.append({"type": "count", "page": 0, "group": "Door",
                      "pts": pdf_pts(0, [(x, y)])})
    # P-101: pipe runs
    marks.append({"type": "length", "page": 1, "group": "2in Cold Water",
                  "pts": pdf_pts(1, [(2, 6), (56, 6)])})
    marks.append({"type": "length", "page": 1, "group": "2in Cold Water",
                  "pts": pdf_pts(1, [(30, 6), (30, 30)])})
    marks.append({"type": "length", "page": 1, "group": "4in Sanitary",
                  "pts": pdf_pts(1, [(4, 36), (56, 36)])})
    return {"v": 1, "scales": [], "marks": marks}


def main(argv):
    out = argv[0] if argv else os.path.join(ROOT, ".run", "store-shots")
    os.makedirs(out, exist_ok=True)
    from app import practice, webmarks
    pdf = os.path.join(TMP, "Practice Clinic - Plan Set.pdf")
    practice.make(pdf)
    with fitz.open(pdf) as d:
        webmarks.write(pdf, takeoff_marks(d))
    app = QApplication(sys.argv[:1])
    theme.apply(app, "dark")
    from app.main_window import MainWindow
    win = MainWindow()
    win.resize(*SIZE)
    win.show()
    app.processEvents()
    shots = []

    def grab(widget, name):
        for _ in range(5):
            app.processEvents()
        p = os.path.join(out, name)
        widget.grab().save(p)
        shots.append(p)

    grab(win, "3-start.png")
    win.open_path(pdf)
    for _ in range(10):
        app.processEvents()
    v = win._view
    print("takeoff items:", len(__import__("app.annotate", fromlist=["x"])
                                .takeoff_items(v.doc)))
    if "Takeoff" in getattr(win.ribbon, "pages", {}):
        win.ribbon.show_page("Takeoff")
    # the takeoff list beside the drawing, in place of the tool tree
    for dock in (getattr(win, "takeoff_dock", None),
                 getattr(win, "qty_dock", None)):
        if dock is not None:
            dock.show()
            dock.raise_()
    win.fit_page()
    if hasattr(v, "set_zoom"):
        v.set_zoom(0.95)
    win.statusBar().clearMessage()
    grab(win, "1-takeoff.png")
    v.goto(1) if hasattr(v, "goto") else setattr(v, "page", 1)
    win.fit_page()
    if hasattr(v, "set_zoom"):
        v.set_zoom(0.95)
    win.statusBar().clearMessage()
    grab(win, "4-plumbing.png")
    from app.organize import OrganizeDialog
    dlg = OrganizeDialog(v.doc, win, 0)
    dlg.resize(1400, 820)
    if hasattr(dlg, "size"):
        dlg.size.setValue(min(dlg.size.maximum(), 240))
    dlg.show()
    dlg.list.clearSelection()
    for _ in range(40):
        app.processEvents()
        dlg._load_some()
    grab(dlg, "2-pages.png")
    dlg.release()
    for i in range(win.tabs.count()):
        vv = getattr(win.tabs.widget(i), "view", None)
        if vv is not None:
            vv.dirty = False
    win.close()
    print("\n".join(shots))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
