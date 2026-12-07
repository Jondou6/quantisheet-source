"""Files opened from the Finder on macOS (Dec 4, Mac port).

On Windows, double-clicking a PDF (or Open with) starts QuantiSheet.exe
with the file's path as an argument. On macOS the Finder doesn't pass
paths on the command line: it sends the running app an "open documents"
Apple event, which Qt hands to the QApplication as a QFileOpenEvent. A
quantisheet:// link opened from a browser arrives the same way, as a URL.

MacApplication collects those events. Ones that arrive before the main
window exists (at launch) are kept and opened once it does; later ones
open in the window straight away. Off macOS nothing here is used.
"""
import logging

from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication

log = logging.getLogger("quantisheet")


def event_target(event):
    """The local path (or quantisheet:// link) a QFileOpenEvent names, or
    None."""
    try:
        path = event.file()
    except Exception:                                     # noqa: BLE001
        path = ""
    if path:
        return path
    try:
        url = event.url()
        if url.isValid() and not url.isEmpty():
            if url.isLocalFile():
                return url.toLocalFile()
            return url.toString()
    except Exception:                                     # noqa: BLE001
        pass
    return None


def to_paths(targets):
    """Turn collected targets into files the window can open: paths as
    they are, quantisheet:// links through app/weblink.py."""
    from . import startfiles
    out = []
    for t in targets:
        if isinstance(t, str) and t.lower().startswith("quantisheet:"):
            try:
                from . import weblink
                found = weblink.files([t])
            except Exception:                             # noqa: BLE001
                found = []
        else:
            found = [t]
        for f in startfiles.pick(found):
            if f not in out:
                out.append(f)
    return out


class MacApplication(QApplication):
    def __init__(self, argv):
        super().__init__(argv)
        self._pending = []
        self._handler = None

    def event(self, event):
        if event.type() == QEvent.Type.FileOpen:
            target = event_target(event)
            if target and not target.lower().startswith("quantisheet:"):
                try:            # App Store copy: reopen it after a restart
                    from . import macstore
                    macstore.remember([target])
                except Exception:                         # noqa: BLE001
                    pass
            if target:
                if self._handler is not None:
                    self._deliver([target])
                else:
                    self._pending.append(target)
            return True
        return super().event(event)

    def _deliver(self, targets):
        paths = to_paths(targets)
        if paths and self._handler is not None:
            try:
                self._handler(paths)
            except Exception:                             # noqa: BLE001
                log.warning("Finder open failed", exc_info=True)

    def set_file_handler(self, handler):
        """The main window is up: open what the Finder sent so far, and
        what it sends from now on."""
        self._handler = handler
        pending, self._pending = self._pending, []
        self._deliver(pending)

    def pending(self):
        return list(self._pending)
