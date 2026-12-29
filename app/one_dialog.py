"""MainWindow._one_dialog: open a box once (split out of main_window.py
to keep that file under its size guard)."""
import logging

log = logging.getLogger(__name__)


class OneDialogMixin:
    def _one_dialog(self, key, build, retab, show):
        """Open a box once (Jon, Dec 29: four Calculators were open after
        one slow open). Clicks made while the window is busy all arrive
        afterwards; each used to build and open its own box on top of the
        first. While one is open or still being built, a click brings that
        one to the front (on the tab asked for) instead. show=False (tests,
        the web build) always builds a fresh one."""
        if not show:
            return build()
        cur = getattr(self, key, None)
        if cur is not None:
            if cur is not True:          # open: switch to the asked tab
                try:
                    retab(cur)
                    cur.raise_()
                    cur.activateWindow()
                except Exception:                    # noqa: BLE001
                    log.debug("bring %s to the front", key, exc_info=True)
            return cur if cur is not True else None
        setattr(self, key, True)         # being built
        try:
            dlg = build()
            setattr(self, key, dlg)
            dlg.exec()
        finally:
            setattr(self, key, None)
        return dlg
