"""The 8 Microsoft Store screenshots (Dec 29, Submission for 1.1.76), at
1920 x 1080, in the program's teal-green (Jon, Dec 29: "the green looks
better on the inside of the software"; the logo stays red), of the made-up practice plan only - no
real drawings, no real prices, no real names.

    python tools/store_shots_8.py OUT_DIR

01 Measure area, length and count with totals by group
02 Automatic room and wall takeoff, checked by a person
03 AI Takeoff reads the whole plan set on your PC
04 Trade Takeoff finds pipe from the drawing tags
05 Price quantities into an estimate
06 Pre-bid Checklist before you lock the bid
07 Level subcontractor bids by trade
08 Project Center for RFIs, punch list and schedule

Each picture is checked for blue: the run reports how much is left
(teal-green, the program's own colour, doesn't count).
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
from PySide6.QtCore import QPoint, QRect, Qt                  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter, QPen     # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox       # noqa: E402

from app import settings, theme                               # noqa: E402

TMP = tempfile.mkdtemp(prefix="quantisheet-store-shots-")
settings.DIR = os.path.join(TMP, "cfg")
settings.PATH = os.path.join(settings.DIR, "settings.json")
settings._cache = None
SIZE = (1920, 1080)
settings.set("author", "Sam Rivera")      # a made-up estimator

# Takeoff colours with no blue or teal in them, for the pictures only.
WARM = [[0.85, 0.1, 0.1], [0.1, 0.6, 0.3], [0.9, 0.5, 0.0],
        [0.55, 0.25, 0.75], [0.8, 0.2, 0.55], [0.45, 0.35, 0.15],
        [0.6, 0.55, 0.1], [0.7, 0.3, 0.2]]

SHOTS = [
    "01 Measure area, length and count with totals by group",
    "02 Automatic room and wall takeoff, checked by a person",
    "03 AI Takeoff reads the whole plan set on your PC",
    "04 Trade Takeoff finds pipe from the drawing tags",
    "05 Price quantities into an estimate",
    "06 Pre-bid Checklist before you lock the bid",
    "07 Level subcontractor bids by trade",
    "08 Project Center for RFIs, punch list and schedule",
]


def _ft(x, y):
    from app import practice
    return practice._p(x, y)


def takeoff_marks(doc, colors):
    marks = []

    def add(kind, page, group, pts):
        inv = ~doc[page].transformation_matrix
        marks.append({"type": kind, "page": page, "group": group,
                      "color": colors[group],
                      "pts": [list(fitz.Point(*_ft(x, y)) * inv)
                              for x, y in pts]})

    add("length", 0, "Exterior Wall", [(0, 0), (60, 0), (60, 40), (0, 40),
                                       (0, 0)])
    add("length", 0, "Partition", [(24, 0.7), (24, 39.3)])
    add("length", 0, "Partition", [(0.7, 20), (59.3, 20)])
    add("area", 0, "Carpet", [(0.7, 0.7), (24, 0.7), (24, 20), (0.7, 20)])
    add("area", 0, "Sealed Concrete", [(42.4, 20.4), (59.3, 20.4),
                                       (59.3, 39.3), (42.4, 39.3)])
    for x, y in ((25, 17.5), (21.5, 21), (43, 24.5)):
        add("count", 0, "Door", [(x, y)])
    add("length", 1, "2in Cold Water", [(2, 6), (56, 6)])
    add("length", 1, "2in Cold Water", [(30, 6), (30, 30)])
    add("length", 1, "4in Sanitary", [(4, 36), (56, 36)])
    return {"v": 1, "scales": [], "marks": marks}


GROUP_COLORS = {"Exterior Wall": WARM[0], "Partition": WARM[1],
                "Carpet": WARM[5], "Sealed Concrete": WARM[2],
                "Door": WARM[3], "2in Cold Water": WARM[4],
                "4in Sanitary": WARM[6]}


def blue_share(img):
    """Share of the picture that is blue: pixels with a hue from
    185 to 255 degrees (blue, not the teal-green) and some colour in them (the dark theme's greys
    lean a little blue and don't count)."""
    img = img.convertToFormat(QImage.Format_RGB32)
    n = bad = 0
    for y in range(0, img.height(), 2):
        for x in range(0, img.width(), 2):
            c = QColor(img.pixel(x, y))
            n += 1
            h = c.hsvHue()
            rgb = (c.red(), c.green(), c.blue())
            if h >= 0 and 185 <= h <= 255 and max(rgb) - min(rgb) > 24:
                bad += 1
    return bad / n


def main(argv):
    out = argv[0] if argv else os.path.join(ROOT, ".run", "store-shots-8")
    os.makedirs(out, exist_ok=True)
    from app import practice, webmarks
    webmarks.PALETTE[:] = WARM
    from app import (autotakeoff_review, multi_item, takeoff_items,
                     tradetakeoff)
    takeoff_items.PALETTE[:] = [tuple(c) for c in WARM] * 2
    tradetakeoff.PALETTE[:] = [tuple(c) for c in WARM]
    multi_item.PALETTE[:] = WARM
    autotakeoff_review.COLORS["rooms"] = tuple(WARM[2])
    from app import autowalls
    autowalls.WALL_COLORS[:] = [tuple(c) for c in WARM[1:] + WARM[:1]]
    # the practice plumbing sheet draws cold water in blue, as drawings
    # do; for the pictures it is drawn in purple
    import inspect
    src = inspect.getsource(practice.mep_plan).replace(
        "(0, 0, 0.9)", "(0.5, 0.2, 0.7)")
    exec(compile(src, practice.__file__, "exec"), practice.__dict__)
    from app import aitakeoff
    src = inspect.getsource(aitakeoff._room_marks).replace(
        "[0.1, 0.45, 0.85]", repr(WARM[2]))
    exec(compile(src, aitakeoff.__file__, "exec"), aitakeoff.__dict__)
    from app import viewer
    viewer.PdfView.PALETTE = [tuple(int(x * 255) for x in c) for c in WARM]
    webmarks.COLORS.update({"length": WARM[0], "area": WARM[2],
                            "count": WARM[3]})
    # nothing in a picture may wait on a click
    for name in ("information", "warning", "question", "critical"):
        setattr(QMessageBox, name,
                staticmethod(lambda *a, **k: QMessageBox.Ok))
    pdf = os.path.join(TMP, "Practice Clinic - Plan Set.pdf")
    practice.make(pdf)
    with fitz.open(pdf) as d:
        webmarks.write(pdf, takeoff_marks(d, GROUP_COLORS))
    app = QApplication(sys.argv[:1])
    theme.apply(app, "dark")
    from app.main_window import MainWindow
    win = MainWindow()
    win.resize(*SIZE)
    win.show()
    app.processEvents()
    made = []

    def pump(n=8):
        for _ in range(n):
            app.processEvents()

    def save(img, i):
        p = os.path.join(out, SHOTS[i] + ".png")
        img.save(p)
        made.append(p)
        print(f"{SHOTS[i]}: blue {blue_share(img):.4%}")

    def window_with(dialogs=(), base=None):
        """The main window with dialogs drawn over it where they'd sit,
        each with a thin frame and a soft shadow."""
        pump()
        img = (base or win).grab().toImage().convertToFormat(
            QImage.Format_RGB32)
        p = QPainter(img)
        for dlg, pos in dialogs:
            pump()
            pic = dlg.grab()
            r = QRect(pos, pic.size())
            for k in range(14, 0, -2):
                p.fillRect(r.adjusted(-k, -k + 6, k, k + 6),
                           QColor(0, 0, 0, 10))
            p.drawPixmap(pos, pic)
            p.setPen(QPen(QColor("#4a4d55"), 1))
            p.drawRect(r.adjusted(0, 0, -1, -1))
        p.end()
        return img

    def centred(dlg, dx=0, dy=0):
        return QPoint((SIZE[0] - dlg.width()) // 2 + dx,
                      (SIZE[1] - dlg.height()) // 2 + dy)

    win.open_path(pdf)
    pump(10)
    v = win._view
    ribbon = win.ribbon

    def tab(name):
        if name in getattr(ribbon, "pages", {}):
            ribbon.show_page(name)

    for dock in (getattr(win, "takeoff_dock", None),
                 getattr(win, "qty_dock", None)):
        if dock is not None:
            dock.show()
            dock.raise_()
    pump(4)
    for dk in (getattr(win, "qty_dock", None), getattr(win, "est_dock", None)):
        if dk is not None:
            dk.setMaximumHeight(300)
    pump(4)

    # 01 takeoff with totals by group
    tab("Takeoff")
    win.fit_page()
    if hasattr(v, "set_zoom"):
        v.set_zoom(0.95)
    win.statusBar().clearMessage()
    save(window_with(), 0)

    for step in (shot_02, shot_03, shot_04, shot_05, shot_06, shot_07,
                 shot_08):
        try:
            step(win, app, pdf, save, window_with, centred, pump, tab, TMP)
        except Exception:
            import traceback
            traceback.print_exc()

    for i in range(win.tabs.count()):
        vv = getattr(win.tabs.widget(i), "view", None)
        if vv is not None:
            vv.dirty = False
    print("\n".join(made))
    return 0


def _open_copy(win, pump, tmp, name):
    """A clean copy of the practice set (no takeoff yet) in its own tab."""
    from app import practice
    p = os.path.join(tmp, name)
    practice.make(p)
    win.open_path(p)
    pump(10)
    return win._view


def _fit(win, v, zoom=None):
    win.fit_page()
    if zoom and hasattr(v, "set_zoom"):
        v.set_zoom(zoom)
    win.statusBar().clearMessage()


def shot_02(win, app, pdf, save, window_with, centred, pump, tab, tmp):
    v = _open_copy(win, pump, tmp, "Practice Clinic - Auto Takeoff.pdf")
    tab("Takeoff")
    win.auto_walls(quiet=True)
    pump()
    win.auto_takeoff_rooms()
    pump()
    _fit(win, v, 0.95)
    dlg = win.check_takeoff(show=True)
    pump()
    save(window_with([(dlg, QPoint(SIZE[0] - dlg.width() - 40, 150))]), 1)
    dlg.close()


def shot_03(win, app, pdf, save, window_with, centred, pump, tab, tmp):
    from app.aitakeoff_ui import AITakeoffDialog
    v = _open_copy(win, pump, tmp, "Practice Clinic - AI Takeoff.pdf")
    tab("Takeoff")
    docks = [d for d in (getattr(win, "takeoff_dock", None),
                         getattr(win, "qty_dock", None)) if d is not None]
    for d in docks:
        d.hide()
    pump(6)
    dlg = AITakeoffDialog(win)
    dlg.resize(940, 820)
    dlg.show()
    pump()
    dlg.read()
    pump()
    dlg.run(wait=True)
    pump(20)
    for d in docks:
        d.hide()
    pump(4)
    _fit(win, v, 0.8)
    pump(4)
    sa = v._scroller() if hasattr(v, "_scroller") else None
    if sa is not None:                 # the plan's left half, beside it
        sa.horizontalScrollBar().setValue(
            int(sa.horizontalScrollBar().maximum() * 0.12))
    if dlg.table.rowCount():
        dlg.table.setCurrentCell(0, 1)
    save(window_with([(dlg, QPoint(SIZE[0] - dlg.width() - 30, 150))]), 2)
    dlg.close()
    for d in docks:
        d.show()


def shot_04(win, app, pdf, save, window_with, centred, pump, tab, tmp):
    from app.tradetakeoff_ui import TradeTakeoffDialog
    v = _open_copy(win, pump, tmp, "Practice Clinic - Trade Takeoff.pdf")
    tab("Takeoff")
    v.goto(1) if hasattr(v, "goto") else setattr(v, "page", 1)
    _fit(win, v, 0.95)
    dlg = TradeTakeoffDialog(win)
    dlg.resize(980, 560)
    dlg.tabs.setCurrentWidget(dlg.pipe)
    dlg.show()
    pump()
    dlg.pipe.find()
    pump()
    save(window_with([(dlg, QPoint(SIZE[0] - dlg.width() - 40,
                                   SIZE[1] - dlg.height() - 70))]), 3)
    dlg.close()


PRICES = {  # made-up unit costs for the practice plan
    ("Exterior Wall", "length", "ft"): (185.00, "04 22 00"),
    ("Partition", "length", "ft"): (96.50, "09 21 16"),
    ("Carpet", "area", "sq ft"): (6.25, "09 68 13"),
    ("Sealed Concrete", "area", "sq ft"): (3.10, "03 35 00"),
    ("Door", "count", "ea"): (1450.00, "08 14 16"),
    ("2in Cold Water", "length", "ft"): (38.00, "22 11 16"),
    ("4in Sanitary", "length", "ft"): (52.00, "22 13 16"),
}


def _price(doc):
    from app import estimate
    for (name, kind, unit), (cost, code) in PRICES.items():
        estimate.set_price(doc, name, kind, unit, unit_cost=cost,
                           waste=5 if kind != "count" else 0, code=code,
                           price_source="Practice prices")


def _first_tab(win, pump):
    win.tabs.setCurrentIndex(0)
    pump(10)
    return win._view


def shot_05(win, app, pdf, save, window_with, centred, pump, tab, tmp):
    v = _first_tab(win, pump)
    _price(v.doc)
    tab("Estimate")
    win._show_estimate()
    win.estimate.reload() if hasattr(win.estimate, "reload") else None
    win.estimate.refresh()
    if getattr(win, "qty_dock", None) is not None:
        win.qty_dock.hide()
    win.est_dock.raise_()
    pump()
    _fit(win, v, 0.8)
    save(window_with(), 4)


def shot_06(win, app, pdf, save, window_with, centred, pump, tab, tmp):
    v = _first_tab(win, pump)
    tab("Estimate")
    from app import prebid
    doc = v.doc
    for pno in range(doc.page_count - 1):       # the last one still to do
        prebid.set_reviewed(doc, pno, True, by="Estimator")
    rfi_done = False
    left = 2                                     # two markups still open
    for pg in reversed(list(doc)):
        for a in pg.annots() or ():
            st = "priced"
            words = a.info.get("subject", "") + a.info.get("content", "")
            if not rfi_done and "Door" in words:
                st, rfi_done = "rfi", True
            elif left and "Sanitary" in words or left and "Cold" in words:
                left -= 1
                continue
            try:
                prebid.set_scope(doc, a, st, rfi="RFI-001" if st == "rfi"
                                 else "", by="Estimator")
            except Exception:
                pass
    dlg = win.prebid_checklist(show=True)
    dlg.resize(1040, 600)
    dlg.refresh()
    dlg.tree.expandAll()
    pump()
    save(window_with([(dlg, centred(dlg, 120, 30))]), 5)
    dlg.close()


def shot_07(win, app, pdf, save, window_with, centred, pump, tab, tmp):
    from app.estimating import levelboard as LB
    v = _first_tab(win, pump)
    doc = v.doc
    sheet = LB.scope_sheet(doc, "09")
    pkg = LB.start_board(doc, sheet)
    rows = [r["desc"] for r in sheet["rows"]]
    quotes = [
        ("Northside Interiors", [2950.0, 9100.0], []),
        ("Ridgeline Drywall & Flooring", [3120.0, 8650.0], []),
        ("Summit Wall Systems", [2780.0, None], [rows[-1]]),
    ]
    for bidder, amounts, excl in quotes:
        lines = [{"desc": d, "amount": a}
                 for d, a in zip(rows, amounts) if a is not None]
        LB.import_quote(doc, pkg, parsed={"bidder": bidder, "lines": lines,
                                          "exclusions": excl})
    tab("Estimate")
    dlg = win.leveling_board(show=True)
    dlg.resize(1240, 560)
    dlg.fill_packages()
    dlg.refresh()
    pump()
    save(window_with([(dlg, centred(dlg, 120, 30))]), 6)
    dlg.close()


def shot_08(win, app, pdf, save, window_with, centred, pump, tab, tmp):
    from datetime import date, timedelta
    from app.pm import center
    from app.pm.store import open_store
    folder = os.path.join(tmp, "Practice Clinic")
    os.makedirs(folder, exist_ok=True)
    st = open_store(folder)
    st.save()
    d = date.today()

    def day(n):
        return (d + timedelta(days=n)).isoformat()
    for subj, q, due, status in (
            ("Door 3 hardware set", "Spec calls for HW-4 at the exam room "
             "door but the schedule shows HW-2. Which governs?", day(3),
             "Open"),
            ("Sealed concrete finish at storage", "Confirm sealer type at "
             "the storage room slab.", day(-1), "Open"),
            ("Partition height at lobby", "Full height to deck or 6 in "
             "above ceiling?", day(-2), "Closed")):
        st.save_record("rfi", {"subject": subj, "question": q, "due": due,
                               "status": status, "to": "Practice Architect"})
    for t, loc in (("Touch up paint at door frame", "Exam 101"),
                   ("Replace damaged ceiling tile", "Lobby"),
                   ("Caulk sink backsplash", "Exam 102"),
                   ("Adjust door closer", "Storage")):
        st.save_record("punch", {"title": t, "location": loc,
                                 "status": "Open", "due": day(7)})
    start = 0
    for name, dur in (("Layout and framing", 6), ("MEP rough-in", 8),
                      ("Drywall hang and finish", 10), ("Paint", 5),
                      ("Flooring", 4), ("Punch and closeout", 3)):
        st.save_record("activity", {"name": name, "duration": dur,
                                    "start": day(start),
                                    "finish": day(start + dur)})
        start += dur - 2
    st.save(now=True)
    w = center.open_center(folder, win)
    pump(4)
    w._qs_want_max = False
    w.showNormal()
    w.setGeometry(0, 0, *SIZE)
    pump(20)
    save(window_with(base=w), 7)
    w.close()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
