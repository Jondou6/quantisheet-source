"""Speed test: takeoff on a big, already marked-up drawing set (Dec 11,
Bluebeam gap "large-set responsiveness").

    python tools/bigtakeoff.py [SHEETS] [--per N] [--profile LABEL] [--json F]

Builds an N-sheet (default 400) vector set (tools/bigset.py's sheets) with
a scale on every sheet and --per (default 25) takeoff measurements on
every sheet - lengths, areas and counts in a few named items - so a
400-sheet set carries 10,000 measurements, like a whole building taken
off. Then it drives the real window the way an estimator does on such a
job: open it, go to a sheet, take off a length, an area and a count,
undo, look at the Takeoff panel and the Markups List, search, save.

bigset.py and perf.py time a big set with nearly no markups, and a small
set with many; this one is the two together, which is where every click
used to walk every markup in the file.

--profile LABEL prints where the time of the step whose label contains
LABEL goes (cProfile).
"""
import os
import random
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if os.path.isdir(r"C:\Windows\Fonts"):
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

import fitz                                                   # noqa: E402

RESULTS = []
ITEMS = ("Interior Wall", "Exterior Wall", "Flooring", "Ceiling", "Doors",
         "Outlets")


def make(path, n, per):
    import bigset
    from app import annotate
    rnd = random.Random(11)
    doc = fitz.open()
    for i in range(n):
        bigset.sheet(doc, i, rnd)
    op = annotate.new_op
    annotate.apply_op(doc, op("set_scale", 0, ppu=18, unit="ft",
                              pages=list(range(n))))
    for p in range(n):
        for k in range(per):
            x = 200 + (k % 8) * 220 + rnd.uniform(0, 40)
            y = 200 + (k // 8) * 300 + rnd.uniform(0, 40)
            kind = k % 3
            if kind == 0:
                annotate.apply_op(doc, op(
                    "add_polyline", p,
                    pts=[[x, y], [x + 150, y], [x + 150, y + 90]],
                    measure={"type": "length", "value": 13.3, "unit": "ft",
                             "group": ITEMS[k % 2]}))
            elif kind == 1:
                annotate.apply_op(doc, op(
                    "add_polygon", p,
                    pts=[[x, y], [x + 120, y], [x + 120, y + 100],
                         [x, y + 100]],
                    measure={"type": "area", "value": 37.0, "unit": "ft",
                             "group": ITEMS[2 + k % 2]}))
            else:
                annotate.apply_op(doc, op(
                    "add_count", p, pt=[x, y],
                    measure={"type": "count", "value": 1, "unit": "ea",
                             "group": ITEMS[4 + k % 2]}))
    doc.save(path, garbage=3, deflate=True)
    doc.close()


def t(label, fn, n=1, budget=0.15):
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    app.processEvents()
    want = os.environ.get("PERF_PROFILE", "")
    prof = None
    if want and want in label:
        import cProfile
        prof = cProfile.Profile()
        prof.enable()
    start = time.perf_counter()
    out = None
    for _ in range(n):
        out = fn()
        app.processEvents()
    dt = (time.perf_counter() - start) / n
    if prof is not None:
        prof.disable()
        import io
        import pstats
        buf = io.StringIO()
        pstats.Stats(prof, stream=buf).sort_stats("cumulative").print_stats(
            40)
        print(buf.getvalue())
    flag = "VERY SLOW" if dt > 1.0 else "SLOW" if dt > budget else ""
    RESULTS.append((label, dt, flag))
    print(f"  {label:<52} {dt * 1000:9.0f} ms  {flag}")
    sys.stdout.flush()
    return out


def main(argv):
    if "--profile" in argv:
        os.environ["PERF_PROFILE"] = argv[argv.index("--profile") + 1]
    n = int(argv[0]) if argv and argv[0].isdigit() else 400
    per = int(argv[argv.index("--per") + 1]) if "--per" in argv else 25
    tmp = tempfile.mkdtemp(prefix="quantisheet-bigtakeoff-")
    from app import settings
    settings.DIR = os.path.join(tmp, "cfg")
    settings.PATH = os.path.join(settings.DIR, "s.json")
    settings._cache = None
    path = argv[argv.index("--pdf") + 1] if "--pdf" in argv else \
        os.path.join(tmp, f"bigtakeoff-{n}.pdf")
    if not os.path.isfile(path):
        print(f"Building {n} sheets with {per} measurements each...")
        a = time.perf_counter()
        make(path, n, per)
        print(f"  built in {time.perf_counter() - a:.0f} s")
    print(f"{os.path.basename(path)}: {os.path.getsize(path) / 1e6:.0f} MB, "
          f"{n * per:,} measurements\n")
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import (QApplication, QInputDialog, QMessageBox)
    app = QApplication(sys.argv[:1])
    QInputDialog.getText = staticmethod(lambda *a, **k: ("Wall", True))
    QInputDialog.getItem = staticmethod(
        lambda *a, **k: ((a[3] if len(a) > 3 and a[3] else ["ft"])[0], True))
    QInputDialog.getDouble = staticmethod(lambda *a, **k: (10.0, True))
    QInputDialog.getInt = staticmethod(lambda *a, **k: (1, True))
    QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
    from app import calibrate_dialog
    calibrate_dialog.ask_calibration = lambda *a, **k: (10.0, "ft", False)
    for name in ("information", "warning", "about", "critical"):
        setattr(QMessageBox, name, staticmethod(lambda *a, **k: 0))
    from app.main_window import MainWindow
    win = MainWindow()
    win.resize(1600, 960)
    win.show()
    app.processEvents()
    t("open the marked-up set", lambda: win.open_path(path), budget=1.5)
    v = win._view
    # an estimator looks at the set for a few seconds before the first
    # click: the app reads the takeoff ahead in that idle time
    end = time.perf_counter() + float(os.environ.get("BIGTAKEOFF_IDLE", 8))
    while time.perf_counter() < end:
        app.processEvents()
        time.sleep(0.005)
    mid = n // 2
    t("go to a sheet in the middle", lambda: v.go_to(mid))
    t("next page (average of 10)", v.next_page, 10)
    v.go_to(mid)
    win.fit_page()
    z = v.zoom

    def click(x, y, dbl=False):
        p = QPoint(int(x * z), int(y * z))
        (QTest.mouseDClick if dbl else QTest.mouseClick)(
            v, Qt.LeftButton, Qt.NoModifier, p)

    def length():
        win.set_tool("measure_length", ask=False)
        click(500, 1500)
        click(800, 1500)
        click(800, 1500, dbl=True)
    t("take off a length (2 clicks + finish)", length, budget=0.4)

    def area():
        win.set_tool("measure_area", ask=False)
        for x, y in ((500, 1550), (700, 1550), (700, 1650)):
            click(x, y)
        click(500, 1650, dbl=True)
    t("take off an area (4 clicks + finish)", area, budget=0.4)
    win.set_tool("count", ask=False)
    t("count one symbol (click)", lambda: click(900, 1500))
    t("count 10 more (average)", lambda: click(
        900 + 20 * random.random(), 1520 + 60 * random.random()), 10)
    win.set_tool(None, ask=False)
    t("undo", win.undo)
    t("redo", win.redo)
    if hasattr(win, "takeoff_tree"):
        t("Takeoff panel refresh (all sheets)", win.takeoff_tree.refresh,
          budget=0.5)
        win.set_tool("count", ask=False)
        click(950, 1600)
        win.set_tool(None, ask=False)
        t("Takeoff panel refresh after one more count",
          win.takeoff_tree.refresh, budget=0.5)
    for name in ("Markups List", "Show Markups List"):
        try:
            act = win.command(name)
        except Exception:                             # noqa: BLE001
            act = None
        if act is not None:
            t("open the Markups List", act.trigger, budget=1.0)
            break
    win.find()
    bar = win.search

    def find():
        bar.edit.setText("ROOM 5")
        bar.step(1)
        while bar.searching():
            app.processEvents()
            time.sleep(0.002)
    t(f"Find on all {n} sheets (listed)", find, budget=3.0)
    bar.close_bar()
    t(f"Find again on all {n} sheets (listed)", lambda: (
        win.find(), find(), bar.close_bar()), budget=3.0)
    out = os.path.join(tmp, "saved.pdf")
    t("save as", lambda: win._write(out), budget=5.0)
    v.dirty = False
    win.close()
    if "--json" in argv:
        import json as _json
        with open(argv[argv.index("--json") + 1], "w",
                  encoding="utf-8") as _f:
            _json.dump({r[0]: r[1] for r in RESULTS}, _f, indent=1)
    slow = [r for r in RESULTS if r[2]]
    print(f"\n{len(RESULTS)} actions timed, {len(slow)} slow:")
    for label, dt, flag in slow:
        print(f"  {flag:<9} {label} ({dt * 1000:.0f} ms)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
