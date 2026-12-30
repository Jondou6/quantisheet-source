"""Takeoff > Find Similar: select one room (an area) or one wall (a
length) you drew, and the ones like it on the sheet come up in the review
queue under the same item - accept the ones you want (similar.py)."""
import logging

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from . import annotate, autotakeoff_review as atr, similar

log = logging.getLogger(__name__)
TITLE = "Find Similar"


def run(win):
    v = getattr(win, "_view", None)
    if v is None:
        return 0
    refs = v.selected_refs()
    items = [it for it in annotate.takeoff_items(v.doc)
             if it["page"] == v.page and it["ref"] in refs]
    if len(items) != 1:
        QMessageBox.information(
            win, TITLE, "Select one room or one wall you measured, then "
            "use Find Similar: the ones like it on this sheet are offered "
            "under the same item for you to accept.")
        return 0
    sc = v.scale()
    if not sc:
        QMessageBox.information(win, TITLE, "Set the scale for this page "
                                "first (Takeoff > Set Scale or Auto Scale).")
        return 0
    QApplication.setOverrideCursor(Qt.WaitCursor)
    try:
        cands = similar.review_candidates(v.doc, v.page, sc, items[0])
    except similar.NothingSimilar as e:
        QApplication.restoreOverrideCursor()
        QMessageBox.information(win, TITLE, str(e))
        return 0
    except Exception as e:                               # noqa: BLE001
        QApplication.restoreOverrideCursor()
        log.warning("find similar failed", exc_info=True)
        QMessageBox.information(win, TITLE, f"Find Similar couldn't run on "
                                f"this sheet: {e}")
        return 0
    finally:
        if QApplication.overrideCursor():
            QApplication.restoreOverrideCursor()
    groups = sorted({i["group"] for i in annotate.takeoff_items(v.doc)
                     if i["group"]})
    dlg = atr.ReviewDialog(v.doc, cands, groups, win)
    dlg.setWindowTitle(f"{TITLE} - {len(cands)} like "
                       f"'{items[0]['group'] or 'the selected markup'}'")
    dlg.go_to.connect(lambda p, r: v.go_to(p))
    if dlg.exec() != QDialog.Accepted:
        return 0
    mk = atr.marks(dlg.accepted())
    if mk:
        v.apply_marks(mk)
        if hasattr(win, "_refresh_panels"):
            win._refresh_panels()
    return len(mk)
