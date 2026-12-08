"""Screenshots for the Mac App Store listing (Dec 8): 2880 x 1800 (16:10,
the size App Store Connect asks for on the Mac) of the made-up practice
plan only - no real drawings, no prices. Drawn at 1440 x 900 points at 2x
(QT_SCALE_FACTOR=2).

Run inside the BUILT app, so the pictures show exactly what the App Store
copy has (no Back Office card, for example):

    QT_SCALE_FACTOR=2 QUANTISHEET_STORE_SHOTS=OUT_DIR QuantiSheet

or from the source folder: python tools/mac_store_shots.py OUT_DIR.

1-takeoff.png   floor plan with lengths, areas and counts, takeoff list
2-plumbing.png  pipe runs measured on the plumbing sheet
3-pages.png     Organize Pages over the plan, page thumbnails
4-start.png     the start page
"""
import os

import fitz
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPainter


def _ft(x, y):
    """A practice-plan point in feet -> page points (app/practice._p)."""
    from . import practice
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


LOGICAL = (1440, 900)
FINAL = (2880, 1800)


def _fit(img):
    """Exactly FINAL pixels (a grab is LOGICAL x the scale factor)."""
    if (img.width(), img.height()) != FINAL:
        img = img.scaled(FINAL[0], FINAL[1], Qt.IgnoreAspectRatio,
                         Qt.SmoothTransformation)
    return img.convertToFormat(QImage.Format_RGB32)


def _over(background, dialog):
    """The dialog centred over the dimmed window, at full canvas size."""
    out = _fit(background.toImage())
    p = QPainter(out)
    p.fillRect(out.rect(), QColor(0, 0, 0, 110))
    d = dialog.toImage()
    s = min(out.width() * 0.9 / d.width(), out.height() * 0.9 / d.height(),
            1.0)
    d = d.scaled(int(d.width() * s), int(d.height() * s), Qt.KeepAspectRatio,
                 Qt.SmoothTransformation)
    p.drawImage((out.width() - d.width()) // 2,
                (out.height() - d.height()) // 2, d)
    p.end()
    return out


def run(app, out):
    """Make the four screenshots in `out` with the running QApplication
    (the built app: QUANTISHEET_STORE_SHOTS=OUT_DIR). Returns the paths."""
    import tempfile
    import fitz
    from . import practice, theme, webmarks
    os.makedirs(out, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="quantisheet-store-shots-")
    pdf = os.path.join(tmp, "Practice Clinic - Plan Set.pdf")
    practice.make(pdf)
    with fitz.open(pdf) as d:
        webmarks.write(pdf, takeoff_marks(d))
    theme.apply(app, "dark")
    from .main_window import MainWindow
    win = MainWindow()
    win.resize(*LOGICAL)
    win.show()
    shots = []

    def settle(n=8):
        for _ in range(n):
            app.processEvents()

    def save(img, name):
        p = os.path.join(out, name)
        img = _fit(img)
        assert (img.width(), img.height()) == FINAL, (name, img.size())
        img.save(p)
        shots.append(p)

    settle()
    start = win.grab()
    win.open_path(pdf)
    settle(12)
    v = win._view
    if "Takeoff" in getattr(win.ribbon, "pages", {}):
        win.ribbon.show_page("Takeoff")
    # at 1440 x 900 the drawing needs the room: the takeoff list on the
    # left, the drawing, nothing on the right, no table below
    for name in ("chest_dock", "props_dock", "qty_dock", "markups_dock",
                 "est_dock"):
        dock = getattr(win, name, None)
        if dock is not None:
            dock.hide()
    dock = getattr(win, "takeoff_dock", None)
    if dock is not None:
        dock.show()
        dock.raise_()
    settle()
    win.fit_page()
    v.dirty = False
    win.statusBar().clearMessage()
    settle()
    save(win.grab().toImage(), "1-takeoff.png")
    v.goto(1) if hasattr(v, "goto") else setattr(v, "page", 1)
    settle()
    win.fit_page()
    win.statusBar().clearMessage()
    settle()
    behind = win.grab()
    save(behind.toImage(), "2-plumbing.png")
    from app.organize import OrganizeDialog
    dlg = OrganizeDialog(v.doc, win, 0)
    dlg.resize(1200, 720)
    if hasattr(dlg, "size"):
        dlg.size.setValue(min(dlg.size.maximum(), 220))
    dlg.show()
    dlg.list.clearSelection()
    for _ in range(40):
        app.processEvents()
        dlg._load_some()
    save(_over(behind, dlg.grab()), "3-pages.png")
    dlg.release()
    save(start.toImage(), "4-start.png")
    for i in range(win.tabs.count()):
        vv = getattr(win.tabs.widget(i), "view", None)
        if vv is not None:
            vv.dirty = False
    win.close()
    return shots


