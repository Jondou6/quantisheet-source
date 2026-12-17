"""The one-time "Help improve QuantiSheet" notice (Dec 17).

Shown once, a few seconds after the window opens on an installed copy,
when neither crash reports (errorreports.py) nor usage statistics
(usagestats.py) has been chosen yet. It says what each sends and what
never leaves, with a tick for each (both ticked); OK keeps what is
ticked. Closing it without OK turns both off. Nothing is sent before a
choice is made. Help > Send Error Reports Automatically and Help > Share
Anonymous Usage Statistics change the choice later. IT can remove either
(DisableErrorReports, DisableUsageStats, OfflineMode); a removed one isn't
shown here."""
import logging

from . import errorreports, usagestats

TITLE = "Help Improve QuantiSheet"
INTRO = ("QuantiSheet can send the QuantiSheet team two kinds of "
         "information to fix problems and improve the program. Untick "
         "either one to turn it off; you can change this later on the "
         "Help menu.")
CRASH = ("Send error reports automatically",
         "After an error: what happened, the QuantiSheet and system "
         "versions, and where in the program the error was.")
USAGE = ("Share anonymous usage statistics",
         "Which commands are used, the versions, and a random number made "
         "for this copy.")
NEVER = ("Never sent: drawings, job files, file or folder names, anything "
         "you type, prices, email addresses or your name.")


def needed():
    """Is there a choice still to make on this copy?"""
    return (errorreports.available() and not errorreports.asked()) or \
        (usagestats.available() and not usagestats.asked())


def ask(parent=None):
    """Show the notice; returns (crash_on, usage_on) as saved."""
    from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox,
                                   QLabel, QVBoxLayout)
    dlg = QDialog(parent)
    dlg.setObjectName("telemetryNotice")
    dlg.setWindowTitle(TITLE)
    lay = QVBoxLayout(dlg)
    intro = QLabel(INTRO)
    intro.setWordWrap(True)
    lay.addWidget(intro)

    def tick(name, words):
        box = QCheckBox(words[0])
        box.setObjectName(name)
        box.setChecked(True)
        lay.addWidget(box)
        more = QLabel(words[1])
        more.setWordWrap(True)
        more.setContentsMargins(24, 0, 0, 6)
        lay.addWidget(more)
        return box
    crash = usage = None
    if errorreports.available() and not errorreports.asked():
        crash = tick("telemetryCrash", CRASH)
    if usagestats.available() and not usagestats.asked():
        usage = tick("telemetryUsage", USAGE)
    never = QLabel(NEVER)
    never.setWordWrap(True)
    lay.addWidget(never)
    bb = QDialogButtonBox(QDialogButtonBox.Ok)
    bb.accepted.connect(dlg.accept)
    lay.addWidget(bb)
    dlg.resize(520, dlg.sizeHint().height())
    ok = dlg.exec() == QDialog.Accepted
    if crash is not None:
        errorreports.set_on(ok and crash.isChecked())
    if usage is not None:
        usagestats.set_on(ok and usage.isChecked())
    if usagestats.is_on():
        usagestats.started()
    return errorreports.is_on(), usagestats.is_on()


def schedule(win, delay_ms=4000, tries=10):
    """After start-up: the notice once (when another window is open, a
    little later), else the "app opened" count. Never raises."""
    try:
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance()
        if app is not None and usagestats.available():
            app.aboutToQuit.connect(usagestats.closing)
        if not needed():
            usagestats.started()
            return

        def go(left=tries):
            try:
                if not needed():
                    return
                if QApplication.activeModalWidget() is not None and left:
                    QTimer.singleShot(5000, lambda: go(left - 1))
                    return
                ask(win)
            except Exception:                             # noqa: BLE001
                logging.getLogger(__name__).debug("notice", exc_info=True)
        QTimer.singleShot(delay_ms, go)
    except Exception:                                     # noqa: BLE001
        logging.getLogger(__name__).debug("notice", exc_info=True)
