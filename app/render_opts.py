"""Render settings that only belong on screen.

"Enhance thin lines" (a minimum line width) makes hairlines readable when
a sheet is zoomed out - but the automatic tools read the drawing from
renders too, and fattened hairlines (furniture, hatching, door swings)
would look like walls to them. So the setting is switched on only while
the viewer draws (`with screen():`) and is off for every other render:
auto takeoff, symbol counts, overlays, OCR, exports, printing."""
import logging
from contextlib import contextmanager

import fitz

STATE = {"thin_lines": True, "tone": "color"}

# View > Drawing Color (Dec 23): the drawing shown in full colour, in grey,
# or in faded grey, so takeoff and markup colours stand out on a colourful
# set (colour-coded MEP sheets, renderings, aerial photos). Only the
# viewer's picture of the drawing changes - markups and takeoff keep their
# colours, and the PDF, prints, exports and the automatic tools never see it.
TONES = ("color", "grey", "faded")
FADED_BLACK = 0x8C8C8C           # faded grey: black lines show as this grey


def set_thin_lines(on):
    STATE["thin_lines"] = bool(on)


def set_tone(tone):
    STATE["tone"] = tone if tone in TONES else "color"


def toned(base):
    """A copy of `base` (an RGB pixmap of the drawing, no markups) in the
    chosen Drawing Color: unchanged, grey, or grey faded towards white."""
    tone = STATE.get("tone", "color")
    if tone not in ("grey", "faded") or base.n < 3:
        return fitz.Pixmap(base, 0)
    out = fitz.Pixmap(fitz.csRGB, fitz.Pixmap(fitz.csGRAY, base))
    if tone == "faded":
        out.tint_with(FADED_BLACK, 0xFFFFFF)
    return out


def _set(w):
    try:
        fitz.TOOLS.set_graphics_min_line_width(w)
    except Exception:
        logging.getLogger(__name__).debug("ignored error", exc_info=True)


@contextmanager
def screen():
    _set(1.0 if STATE["thin_lines"] else 0.0)
    try:
        yield
    finally:
        _set(0.0)


_set(0.0)
