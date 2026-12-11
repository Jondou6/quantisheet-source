"""Cost Books > Add My State: pick a state the book doesn't price yet and
bring in its labor rates from public Bureau of Labor Statistics wages
(statewages)."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox

from . import statewages

TITLE = "Add My State"


def add_state(parent, book, state=None, post=None):
    """Ask for the state (unless given), download and save. Returns the
    added region or None."""
    if book is None:
        QMessageBox.information(parent, TITLE, "Pick a cost book first.")
        return None
    if not (book.rates.get("national") or {}):
        QMessageBox.information(
            parent, TITLE, "This cost book has no national labor rates to "
            "work from. Pick the QuantiSheet starter book.")
        return None
    left = statewages.missing_states(book)
    if not left:
        QMessageBox.information(parent, TITLE, "This book already has "
                                "labor rates for every state.")
        return None
    if state is None:
        state, ok = QInputDialog.getItem(
            parent, TITLE,
            "Add labor rates for which state?\n\nThe wages come from the "
            "Bureau of Labor Statistics over the internet (free, no "
            "account). Nothing about your job is sent.", left, 0, False)
        if not ok or not state:
            return None
    QApplication.setOverrideCursor(Qt.WaitCursor)
    try:
        region = statewages.add_state(book, state, post=post)
    except statewages.WageError as e:
        QApplication.restoreOverrideCursor()
        QMessageBox.warning(parent, TITLE, str(e))
        return None
    except Exception as e:                                # noqa: BLE001
        QApplication.restoreOverrideCursor()
        QMessageBox.warning(parent, TITLE, f"The state wasn't added: {e}")
        return None
    QApplication.restoreOverrideCursor()
    QMessageBox.information(
        parent, TITLE, statewages.summary(region) + "\n\nPick the state "
        "under Region, then Make Default for New Jobs to use it.")
    return region
