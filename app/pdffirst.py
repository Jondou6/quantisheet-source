"""PDF-first mode (plan item 9): QuantiSheet as a clean PDF editor.

"Just PDFs" is the first choice on the welcome screen. It keeps the Home,
PDF Management, Markup, Review, Tools and Help tabs, and puts opening,
editing, signing and combining on the quick bar. The takeoff and
estimating tabs are one click away: the "Takeoff and Estimating" button
on the quick bar (also View > Ribbon Tabs) shows them, and a second
click hides them again.

"Make QuantiSheet My Default PDF App" opens Windows' own Default apps
page. Windows doesn't let a program make itself the default, so the
person picks QuantiSheet there; nothing is changed behind their back.
"""
import logging
import os
import sys

from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMessageBox

from . import settings

log = logging.getLogger(__name__)

KEY = "pdf"
S_MORE = "pdf_first_more"           # takeoff and estimating tabs shown
MORE = "Takeoff and Estimating"
DEFAULT_APP = "Make QuantiSheet My Default PDF App"
ROLE = {"label": "Just PDFs",
        "about": "Read, mark up, edit, sign and combine PDFs",
        "hide": {"Takeoff", "Estimate", "Civil", "AI", "3D Model",
                 "Project", "Module", "Billing", "Service",
                 "Project Analysis"},
        "pins": ["Open", "Save", "Print", "Edit Text", "Text Box",
                 "Highlight", "Signature", "Combine Files",
                 "Organize Pages", MORE]}
# our own file types, as the setups register them (installer/*.iss)
PROGIDS = ("QuantiSheet.pdf", "QuantiSheet.Server.pdf")
SETTINGS_PAGE = "ms-settings:defaultapps"
USER_CHOICE = (r"Software\Microsoft\Windows\CurrentVersion\Explorer"
               r"\FileExts\.pdf\UserChoice")


def is_on():
    """True when this copy is set up as Just PDFs."""
    from .quickaccess import S_ROLE
    return settings.get(S_ROLE) == KEY


def more_on():
    """True when the takeoff and estimating tabs are showing."""
    return not is_on() or bool(settings.get(S_MORE, False))


def set_more(win, on):
    """Show or hide the takeoff and estimating tabs in Just PDFs."""
    from . import quickaccess
    settings.set(S_MORE, bool(on))
    rb = getattr(win, "ribbon", None)
    if rb is not None and not on and is_on() and \
            rb.current() in ROLE["hide"]:
        rb.show_page("Home")            # the tab you're on is going away
    quickaccess.update_tabs(win)
    if rb is not None and on:
        rb.show_page("Takeoff")
    sync(win)
    return more_on()


def toggle(win):
    if not is_on():                     # the tabs are there already
        rb = getattr(win, "ribbon", None)
        if rb is not None:
            rb.show_page("Takeoff")
        sync(win)
        return True
    on = set_more(win, not settings.get(S_MORE, False))
    try:
        win._flash("Takeoff and estimating tabs are showing. Click "
                   "Takeoff and Estimating again to hide them." if on else
                   "Back to Just PDFs. Takeoff and Estimating brings the "
                   "other tabs back.", 8000)
    except Exception:                                     # noqa: BLE001
        log.debug("flash", exc_info=True)
    return on


def sync(win):
    """The button looks pressed while the tabs are showing."""
    a = getattr(win, "_pdf_first_more", None)
    if a is not None:
        a.setChecked(more_on())


def default_pdf_app(read=None):
    """The file type Windows opens PDFs with for this person ('' when
    it can't be read, or off Windows)."""
    if read is None:
        if not sys.platform.startswith("win"):
            return ""

        def read():
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, USER_CHOICE) as k:
                return str(winreg.QueryValueEx(k, "ProgId")[0])
    try:
        return read() or ""
    except Exception:                                     # noqa: BLE001
        return ""


def is_default(read=None):
    return default_pdf_app(read) in PROGIDS


DESKTOP_FILE = "com.quantisheet.QuantiSheet.desktop"    # packaging/linux


def _make_default_linux(win, show=True, run=None):
    """Linux lets the person's own click set it: `xdg-mime default`.
    Returns "set", or "other" when this desktop has no xdg-mime or the
    command failed (then the message says how to do it by hand)."""
    import shutil
    import subprocess
    done = False
    exe = shutil.which("xdg-mime")
    if run is not None or exe:
        try:
            r = (run or subprocess.run)(
                [exe or "xdg-mime", "default", DESKTOP_FILE,
                 "application/pdf"], capture_output=True, timeout=20)
            done = getattr(r, "returncode", 1) == 0
        except Exception:                                 # noqa: BLE001
            log.warning("xdg-mime didn't run", exc_info=True)
    if show:
        QMessageBox.information(
            win, "Default PDF App",
            "QuantiSheet now opens your PDFs. To undo it, right-click a "
            "PDF in your file manager, choose 'Open With' and pick the "
            "app you had." if done else
            "Right-click a PDF in your file manager, choose 'Open With' "
            "(or Properties > Open With), pick QuantiSheet and set it "
            "as the default.")
    return "set" if done else "other"


def make_default(win, show=True, platform=None, read=None, start=None):
    """Help > make QuantiSheet the default PDF app. Returns "already",
    "opened", "failed", "set" (Linux) or "other" (a Mac, or a Linux
    desktop where it has to be done by hand)."""
    platform = platform or sys.platform
    if platform.startswith("linux"):
        return _make_default_linux(win, show, run=start)
    if not platform.startswith("win"):
        if show:
            QMessageBox.information(
                win, "Default PDF App",
                "On a Mac: click a PDF in Finder once, press Command+I, "
                "choose QuantiSheet under 'Open with', then click "
                "'Change All'.")
        return "other"
    if is_default(read):
        if show:
            QMessageBox.information(
                win, "Default PDF App",
                "QuantiSheet is already your default PDF app.")
        return "already"
    if show:
        QMessageBox.information(
            win, "Default PDF App",
            "Windows asks you to choose this yourself.\n\n"
            "1. Click OK. Windows' Default apps page opens.\n"
            "2. In the box 'Set a default for a file type or link type', "
            "type  .pdf  and press Enter.\n"
            "3. Click the app shown, pick QuantiSheet, then "
            "'Set default'.\n\n"
            "To undo it later, do the same and pick the app you had.")
    try:
        (start or os.startfile)(SETTINGS_PAGE)
    except Exception:                                     # noqa: BLE001
        log.warning("default apps page didn't open", exc_info=True)
        if show:
            QMessageBox.warning(
                win, "Default PDF App",
                "The Default apps page didn't open. Open Windows "
                "Settings > Apps > Default apps yourself, type  .pdf  "
                "and pick QuantiSheet.")
        return "failed"
    return "opened"


def add_actions(win, menu):
    """The two commands, on View > Ribbon Tabs. Returns them."""
    more = QAction(MORE, win)
    more.setCheckable(True)
    more.setChecked(more_on())
    more.setToolTip("Show or hide the takeoff, estimating and project "
                    "tabs when QuantiSheet is set up as Just PDFs.")
    more.triggered.connect(lambda _c=False: toggle(win))
    menu.addAction(more)
    win._pdf_first_more = more
    dflt = QAction(DEFAULT_APP + "…", win)
    dflt.setToolTip("Opens Windows' Default apps page so you can pick "
                    "QuantiSheet for PDF files.")
    dflt.triggered.connect(lambda _c=False: make_default(win))
    menu.addAction(dflt)
    return more, dflt
