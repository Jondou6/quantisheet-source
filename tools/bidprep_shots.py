"""Pictures of Bid Prep on a made-up spec book (tests/bidfacts_books.py
aia_book): the card window in the dark and the light theme, wide and
narrow, and the packet PDF's summary and answer pages.

    python tools/bidprep_shots.py OUT_DIR [NAME_PREFIX]
"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["QUANTISHEET_NO_OPEN"] = "1"
if os.path.isdir(r"C:\Windows\Fonts"):
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

import fitz                                                        # noqa
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox   # noqa

from app import settings, theme                                    # noqa

TMP = tempfile.mkdtemp(prefix="quantisheet-bidprep-")
settings.DIR = os.path.join(TMP, "cfg")
settings.PATH = os.path.join(settings.DIR, "settings.json")
settings._cache = {"author": "Pat Morgan"}
QMessageBox.information = staticmethod(lambda *a, **k: 0)
QMessageBox.warning = staticmethod(lambda *a, **k: 0)
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Discard)
QDialog.exec = lambda self, *a: 0


def main(argv):
    out = argv[0] if argv else os.path.join(ROOT, ".run", "bidprep")
    pre = argv[1] if len(argv) > 1 else ""
    os.makedirs(out, exist_ok=True)
    import bidfacts_books
    pdf = os.path.join(TMP, "Riverbend Branch Library Specifications "
                            "Volume 1.pdf")
    bidfacts_books.aia_book()[0].save(pdf)
    app = QApplication.instance() or QApplication([])
    from app.main_window import MainWindow
    for mode in ("dark", "light"):
        theme.apply(app, mode)
        w = MainWindow()
        w.resize(1500, 900)
        w.show()
        w.open_path(pdf)
        app.processEvents()
        dlg = w.bid_prep(show=False)
        dlg.resize(1280, 800)
        dlg.show()
        for _ in range(5):
            app.processEvents()
        p = os.path.join(out, f"{pre}window-{mode}.png")
        dlg.grab().save(p)
        print("saved", p, flush=True)
        dlg.resize(640, 800)
        for _ in range(5):
            app.processEvents()
        p = os.path.join(out, f"{pre}window-narrow-{mode}.png")
        dlg.grab().save(p)
        print("saved", p, flush=True)
        if mode == "dark":
            pk = dlg.packet(os.path.join(TMP, "packet.pdf"))
            d = fitz.open(pk)
            for i in range(min(4, d.page_count)):
                p = os.path.join(out, f"{pre}packet-page-{i + 1}.png")
                d[i].get_pixmap(dpi=110).save(p)
                print("saved", p, flush=True)
            d.close()
        if mode == "light":
            # the guides' picture (docs/guide/img/win-bid-prep.jpg)
            dlg.resize(1000, 760)
            for _ in range(5):
                app.processEvents()
            p = os.path.join(out, f"{pre}guide-win-bid-prep.jpg")
            dlg.grab().toImage().save(p, "JPG", 90)
            print("saved", p, flush=True)
        dlg.close()
        w._dirty = False if hasattr(w, "_dirty") else None
        w.close()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
