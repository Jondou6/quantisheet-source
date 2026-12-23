"""The script (handwriting-style) font, Dec 22.

A customer asked for a script font like Script MT Bold or Fairwater Script
for text on a PDF. Neither may be shipped with a program, so QuantiSheet
ships Dancing Script (Regular and Bold, SIL Open Font License 1.1, text in
app/data/fonts/DancingScript-OFL.txt), a free connected script of the same
kind. The font files are used as they come from the Dancing Script
project; the PDF gets the font embedded, so the words look the same on any
computer and in any PDF reader.

Where it is offered:
  * Edit Text (Edit PDF): the font list, for new text and for changing
    the PDF's own words (textedit.py, annotate._rich_fonts);
  * Text Box, Callout and Text markups: Font in the Properties panel
    (annotate.restyle_text draws the markup's words in it);
  * the web version's Edit > Text font list (web_app/web-edit.js, which
    uses the same two files from the build's fonts/ folder).
"""
import logging
import os

log = logging.getLogger(__name__)

DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data",
                   "fonts")
FILES = {False: "DancingScript-Regular.ttf", True: "DancingScript-Bold.ttf"}
# the names a markup's PSFont key and the font lists use
NAMES = ("Script", "Script Bold")
QT_FAMILY = "Dancing Script"
CSS = "script"                 # the family textedit.to_html writes

_fitz = {}
_qt = None


def path(bold=False):
    """The font file, or None when it isn't there (a stripped build)."""
    p = os.path.join(DIR, FILES[bool(bold)])
    return p if os.path.isfile(p) else None


def is_script(name):
    """True for "Script", "Script Bold" (and the css family)."""
    n = str(name or "").strip().lower()
    return n in ("script", "script bold", CSS, QT_FAMILY.lower())


def is_bold(name):
    return "bold" in str(name or "").lower()


def fitz_font(bold=False):
    """fitz.Font for laying out and writing the words, or None."""
    bold = bool(bold)
    if bold not in _fitz:
        import fitz
        p = path(bold)
        try:
            _fitz[bold] = fitz.Font(fontfile=p) if p else None
        except Exception:                                 # noqa: BLE001
            log.debug("script font", exc_info=True)
            _fitz[bold] = None
    return _fitz[bold]


def buffer(bold=False):
    p = path(bold)
    if not p:
        return None
    with open(p, "rb") as f:
        return f.read()


def qt_family():
    """Load both weights into Qt (once); the family name, or None."""
    global _qt
    if _qt is None:
        _qt = ""
        try:
            from PySide6.QtGui import QFontDatabase
            for bold in (False, True):
                p = path(bold)
                if p:
                    i = QFontDatabase.addApplicationFont(p)
                    fams = QFontDatabase.applicationFontFamilies(i) \
                        if i >= 0 else []
                    if fams:
                        _qt = fams[0]
        except Exception:                                 # noqa: BLE001
            log.debug("script font for the screen", exc_info=True)
    return _qt or None
