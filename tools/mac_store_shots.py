"""Mac App Store screenshots from the source folder (app/storeshots.py).

    python tools/mac_store_shots.py OUT_DIR
"""
import os
import sys

os.environ.setdefault("QT_SCALE_FACTOR", "2")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["QUANTISHEET_NO_AUTO_PRINTER"] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def main(argv):
    out = argv[0] if argv else os.path.join(ROOT, ".run", "mac-store-shots")
    import tempfile
    from PySide6.QtWidgets import QApplication
    from app import settings, storeshots
    tmp = tempfile.mkdtemp(prefix="quantisheet-store-shots-")
    settings.DIR = os.path.join(tmp, "cfg")
    settings.PATH = os.path.join(settings.DIR, "settings.json")
    settings._cache = None
    app = QApplication(sys.argv[:1])
    print("\n".join(storeshots.run(app, out)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
