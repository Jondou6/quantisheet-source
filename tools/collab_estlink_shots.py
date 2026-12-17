"""Pictures of the Dec 12 features on a made-up drawing (the
practice floor plan, twice, as sheets A-101 and A-102):

* the Estimating Link window, mapped;
* Find Estimate Line: a QS ref back to the markups, selected;
* live multi-estimator takeoff: two QuantiSheet windows in one room over
  this PC's relay - Maria has a wall selected, Dev sees it locked, and the
  Live Collaboration window's "Who's measuring what" list.

    python tools/collab_estlink_shots.py OUT_DIR

Leaves job.pdf, the relay's ports and the room in OUT_DIR/live.json for
tools/web_test/collab_phone.js (the phone page's picture).
"""
import json
import os
import socket
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["QUANTISHEET_NO_OPEN"] = "1"

import fitz                                                        # noqa
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox   # noqa

from app import annotate, settings, theme                          # noqa

TMP = tempfile.mkdtemp(prefix="quantisheet-collab-")
settings.DIR = os.path.join(TMP, "cfg")
settings.PATH = os.path.join(settings.DIR, "settings.json")
settings._cache = {"author": "Maria Lopez", "collab_allow_plain_lan": True}
QMessageBox.information = staticmethod(lambda *a, **k: 0)
QMessageBox.warning = staticmethod(lambda *a, **k: 0)
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Discard)
QDialog.exec = lambda self, *a: 0

F = 18                      # points per foot on the practice plan


def job(path):
    from tools.build_web_app import sample_plan_pdf
    one = fitz.open("pdf", sample_plan_pdf())
    d = fitz.open()
    d.insert_pdf(one)
    d.insert_pdf(one)
    d.set_page_labels([{"startpage": 0, "prefix": "A-10", "style": "D",
                        "firstpagenum": 1}])
    # the practice plan's page is 792 x 612, y down from the top in PyMuPDF
    x0, ytop = 60, 612 - 150 - 22 * F
    xp = x0 + 20 * F

    def area(page, group, x, y, w, h):
        annotate.apply_op(d, annotate.new_op(
            "add_polygon", page,
            pts=[[x, y], [x + w * F, y], [x + w * F, y + h * F],
                 [x, y + h * F]],
            measure={"type": "area", "value": float(w * h), "unit": "sq ft",
                     "group": group}))

    def wall(page, group, pts, ft):
        annotate.apply_op(d, annotate.new_op(
            "add_polyline", page, pts=pts,
            measure={"type": "length", "value": float(ft), "unit": "ft",
                     "group": group}))

    def count(page, group, x, y):
        annotate.apply_op(d, annotate.new_op(
            "add_count", page, pt=[x, y], n=1, group=group,
            measure={"type": "count", "value": 1, "unit": "ea",
                     "group": group}))
    for p in (0, 1):
        area(p, "Carpet", x0 + 4, ytop + 4, 19.5, 21.5)
        area(p, "LVP flooring", xp + 4, ytop + 4, 15.5, 9.5)
        wall(p, "Interior wall 2x4", [[xp, ytop], [xp, ytop + 22 * F]], 22)
        wall(p, "Interior wall 2x4", [[xp, ytop + 10 * F],
                                      [x0 + 36 * F, ytop + 10 * F]], 16)
        for x, y in ((x0 + 40, ytop + 60), (x0 + 300, ytop + 60),
                     (xp + 60, ytop + 300)):
            count(p, "Duplex outlet", x, y)
    d.save(path)
    return path


def pump(app, s=0.6):
    end = time.time() + s
    while time.time() < end:
        app.processEvents()
        time.sleep(0.02)


def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def main(argv):
    out = argv[0] if argv else os.path.join(ROOT, ".run", "collab-estlink")
    os.makedirs(out, exist_ok=True)
    pdf = job(os.path.join(out, "Riverbend Residence (made up).pdf"))
    app = QApplication.instance() or QApplication([])
    theme.apply(app, "light")
    from app import estlink as SE
    from app.main_window import MainWindow
    w = MainWindow()
    w.resize(1500, 900)
    w.show()
    w.open_path(pdf)
    pump(app)
    v = w._view
    for g, ph, it, ds in (("Carpet", "9680", "100", "Carpet, 28 oz"),
                          ("LVP flooring", "9650", "210", "LVP, glue down"),
                          ("Interior wall 2x4", "6110", "40",
                           "2x4 stud wall 16\" o.c."),
                          ("Duplex outlet", "16140", "10",
                           "Duplex receptacle")):
        SE.set_mapping(g, ph, it, ds, doc=v.doc)
    dlg = w.estlink_link()
    dlg.resize(980, 560)
    pump(app)
    xl = os.path.join(out, "Riverbend Residence - Estimating Link.xlsx")
    dlg.save(xl)
    pump(app)
    dlg.grab().save(os.path.join(out, "1-estimating-link.png"))
    dlg.close()
    rows, _ = SE.rows(v.doc, pdf)
    ref = next(r["QS Ref"] for r in rows if r["Phase"] == "6110" and
               r["Sheet"] == 2)
    w.jobcost_find_line(f"2x4 stud wall 16\" o.c. [{ref}]")
    pump(app, 1.0)
    w.grab().save(os.path.join(out, "2-find-estimate-line.png"))
    print("saved Job Cost pictures; ref", ref, flush=True)

    # ---- live: two estimators in one room over this PC's relay --------
    from app.collab import relay
    from app.collab.session import CollabSession
    ws_port, http_port = _free_port(), _free_port()
    relay.start_background("127.0.0.1", ws_port, http_port, ssl_ctx=None,
                           allow_plain=True)
    url = f"ws://127.0.0.1:{ws_port}"
    w2 = MainWindow()
    w2.resize(1500, 900)
    w2.show()
    w2.open_path(pdf)
    pump(app)
    a = CollabSession(w._view, url, room="riverbend", password="k3y",
                      role="host", host_name="Maria Lopez")
    b = CollabSession(w2._view, url, room="riverbend", password="k3y",
                      role="peer", host_name="Dev Patel")
    a.locks.name, b.locks.name = "Maria Lopez", "Dev Patel"
    w._view.session, w2._view.session = a, b
    a.start()
    pump(app, 0.5)
    b.start()
    pump(app, 2.5)
    # Maria: claims Framing on A-102 and selects a wall there
    w._view.go_to(1)
    a.claim_sheet(1, "Framing")
    pg = w._view.pg
    walls = [x for x in annotate.iter_annots(pg)
             if x.type[1] == "PolyLine"]
    w._view.select(walls[0])
    # Dev: flooring on A-101, then looks at A-102
    b.claim_sheet(0, "Flooring")
    pump(app, 1.5)
    w2._view.go_to(1)
    pump(app, 1.0)
    # Dev tries to delete Maria's wall
    w2._view.select(walls and next(x for x in annotate.iter_annots(
        w2._view.pg) if x.type[1] == "PolyLine"))
    w2._view.delete_selected()
    pump(app, 1.0)
    w2.grab().save(os.path.join(out, "3-dev-sees-maria-lock.png"))
    from app.collab_dialog import CollabDialog
    cd = CollabDialog(w2._view, w2)
    cd.resize(560, 420)
    cd.show()
    pump(app, 1.5)
    cd.grab().save(os.path.join(out, "4-whos-measuring-what.png"))
    print("saved live pictures", flush=True)
    with open(os.path.join(out, "live.json"), "w") as f:
        json.dump({"pdf": pdf, "ws": ws_port, "http": http_port,
                   "room": "riverbend", "key": "k3y"}, f)
    # keep the room up for the phone picture when asked
    if "--hold" in argv:
        print("holding the room; Ctrl+C to stop", flush=True)
        try:
            while True:
                pump(app, 1.0)
                a.tick()
                b.tick()
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
