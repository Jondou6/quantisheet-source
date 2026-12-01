"""A small test window to drag an Outlook attachment onto (Nov 28: the
drag into QuantiSheet did nothing for Jon, and the log had no trace).
It prints what the drag carries - the kinds of data and their sizes,
never a file name or any content - and then tries QuantiSheet's own
code on it (app/outlookdrop.py), saving into a temporary folder that is
removed again.

    python tools/diag_dropprobe.py [seconds to wait, default 240]
"""
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def about_urls(mime, tag):
    """The links a drag carries: what kind, never the address itself."""
    try:
        urls = mime.urls()
    except Exception as e:                                # noqa: BLE001
        print(tag, "links: failed", type(e).__name__)
        return
    print(tag, "links:", len(urls))
    for u in urls[:5]:
        local = u.toLocalFile() if u.isLocalFile() else ""
        ext = os.path.splitext(local or u.path())[1].lower()[:8]
        where = ""
        if local:
            low = local.lower()
            where = ("in Temp" if "\\temp\\" in low.replace("/", "\\")
                     else "elsewhere")
        print("    kind:", u.scheme(), "| ending:", ext or "(none)",
              "| a file on this PC:", bool(local),
              "| there now:", os.path.isfile(local) if local else "-",
              "| size:", os.path.getsize(local)
              if local and os.path.isfile(local) else "-", where,
              "| site:", (u.host().split(".")[-2:] if u.host() else "-"),
              "| address length:", len(u.toString()))
    for label, fmt in (("web data", 'application/x-qt-windows-mime;value='
                        '"Chromium Web Custom MIME Data Format"'),):
        try:
            d = bytes(mime.data(fmt))
            keys = [k for k in ("DownloadURL", "text/uri-list",
                                "application/pdf", "Files",
                                "text/html", "text/plain")
                    if k.encode("utf-16-le") in d or k.encode() in d]
            print(tag, label + ":", len(d), "bytes; mentions", keys)
        except Exception as e:                            # noqa: BLE001
            print(tag, label + ": failed", type(e).__name__)


def main(argv):
    wait = int(argv[1]) if len(argv) > 1 and argv[1].isdigit() else 240
    # the test runner sets Qt to draw nowhere; this window must be seen
    os.environ["QT_QPA_PLATFORM"] = "windows"
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtWidgets import QApplication, QLabel
    from app import outlookdrop as od
    app = QApplication([])
    seen = {"enter": 0, "done": False}
    tmp = tempfile.mkdtemp(prefix="qs-dropprobe-")

    class Probe(QLabel):
        def closeEvent(self, ev):
            if not seen["done"] and not seen.get("timeup"):
                seen["closes"] = seen.get("closes", 0) + 1
                ev.ignore()             # stay until the drop or time up

        def dragEnterEvent(self, ev):
            m = ev.mimeData()
            if not seen["enter"]:
                print("drag entered. actions offered:",
                      int(ev.possibleActions().value)
                      if hasattr(ev.possibleActions(), "value")
                      else ev.possibleActions(), "| proposed:",
                      ev.proposedAction())
                print("kinds of data:")
                for f in m.formats():
                    print("   ", f)
                try:
                    n = od.names(m)
                    print("names in it:", len(n), "| endings:",
                          sorted({os.path.splitext(x)[1].lower()
                                  for x in n}))
                    print("QuantiSheet would take:", len(od.wanted(m)))
                    about_urls(m, "at enter,")
                except Exception as e:                    # noqa: BLE001
                    print("reading the names failed:", type(e).__name__, e)
                sys.stdout.flush()
            seen["enter"] += 1
            ev.setDropAction(Qt.CopyAction)
            ev.accept()

        def dragMoveEvent(self, ev):
            ev.setDropAction(Qt.CopyAction)
            ev.accept()

        def dropEvent(self, ev):
            m = ev.mimeData()
            ev.setDropAction(Qt.CopyAction)
            ev.accept()
            print("dropped.")
            about_urls(m, "at drop,")
            for label, fmt in (("names", od.NAMES), ("bytes", od.BYTES),
                               ("bytes, first by place",
                                od.BYTES + ";index=0"),
                               ("bytes, second by place",
                                od.BYTES + ";index=1")):
                try:
                    d = bytes(m.data(fmt))
                    print(f"   {label}: {len(d)} bytes, starts",
                          d[:5] if label != "names" else "(not shown)")
                except Exception as e:                    # noqa: BLE001
                    print(f"   {label}: failed {type(e).__name__}")
            try:
                paths, later = od.save(m, tmp)
                print("saved from the drag itself:", len(paths),
                      "| still to fetch:", len(later))
            except Exception as e:                        # noqa: BLE001
                print("save failed:", type(e).__name__, e)
                later = []
            sys.stdout.flush()

            def fetch():
                if later:
                    got = od.later(list(later), tmp)
                    print("fetched from Outlook afterwards:", len(got),
                          "of", len(later))
                about_urls(m, "a moment after,")
                sizes = [os.path.getsize(os.path.join(tmp, x))
                         for x in os.listdir(tmp)]
                print("files saved in all:", len(sizes), "sizes", sizes)
                self.setText("Got it. Thank you - this window will close.")
                seen["done"] = True
                QTimer.singleShot(1500, app.quit)
            QTimer.singleShot(400, fetch)

    w = Probe("QuantiSheet test window\n\nDrag the PDF attachment from "
              "Outlook and drop it HERE.\n\n(It closes by itself.)")
    w.setWindowTitle("QuantiSheet drop test")
    w.setAlignment(Qt.AlignCenter)
    w.setStyleSheet("QLabel { background: #0e6a60; color: white; "
                    "font: 600 15pt 'Segoe UI'; padding: 24px; }")
    w.setAcceptDrops(True)
    w.setWindowFlag(Qt.WindowStaysOnTopHint, True)
    w.resize(560, 320)
    w.show()
    try:                                # started hidden by the runner
        import ctypes
        ctypes.windll.user32.ShowWindow(int(w.winId()), 1)
    except Exception:                                     # noqa: BLE001
        pass
    w.raise_()
    print("window on screen:", w.isVisible(), w.geometry().getRect())
    sys.stdout.flush()
    app.setQuitOnLastWindowClosed(False)

    def timeup():
        seen["timeup"] = True
        app.quit()
    QTimer.singleShot(wait * 1000, timeup)
    app.exec()
    print("close was tried", seen.get("closes", 0), "time(s)")
    if not seen["enter"]:
        print("nothing was dragged over the window in", wait, "s")
    elif not seen["done"]:
        print("a drag came over the window", seen["enter"],
              "time(s) but nothing was dropped")
    shutil.rmtree(tmp, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
