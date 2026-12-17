"""The nearest real font for edited text (Dec 11, deeper font matching in
Edit Text).

Most PDFs carry only a subset of each font: the letters the page used.
When an edit needs a letter the subset doesn't have, the paragraph used
to fall back to one of the three standard PDF fonts (Helvetica, Times,
Courier), so an edited line in Calibri or Arial Narrow came out in a
visibly different face and width. Now, in this order:

1. the paragraph's own font, when it is embedded with every letter
   (annotate._embedded_font, as before);
2. the same font installed on this computer (Calibri, Arial, Garamond
   ... matched by family, bold and italic), so the edit looks like the
   rest of the paragraph;
3. a metric-compatible font, with the same letter widths so the line
   wraps where the original would: Arial / Helvetica -> Liberation Sans
   or Arimo, Times New Roman -> Liberation Serif or Tinos, Courier New ->
   Liberation Mono or Cousine, Calibri -> Carlito, Cambria -> Caladea
   (installed, or Liberation Sans shipped in app/data/fonts);
4. the nearest standard font, as before.

match(name, bold, italic, text) -> (path, how) or (None, None); `how` is
"installed", "metric" or "shipped". A font bigger than MAX_BYTES (a large
CJK font) is skipped: it would be copied whole into the PDF.

The fonts are looked up by their own names in the system font folders
(Windows Fonts, the Mac's Library/Fonts, the Linux fontconfig folders),
once per run. Pure: fitz only, no Qt.
"""
import glob
import logging
import os
import re
import sys

log = logging.getLogger(__name__)
MAX_BYTES = 8 * 1024 * 1024
MAX_FILES = 4000
_index = None

# family -> metric-compatible families, best first
METRIC = {
    "arial": ("liberationsans", "arimo"),
    "helvetica": ("liberationsans", "arimo", "arial"),
    "arialmt": ("liberationsans", "arimo"),
    "timesnewroman": ("liberationserif", "tinos"),
    "times": ("liberationserif", "tinos", "timesnewroman"),
    "timesroman": ("liberationserif", "tinos", "timesnewroman"),
    "couriernew": ("liberationmono", "cousine"),
    "courier": ("liberationmono", "cousine", "couriernew"),
    "calibri": ("carlito",),
    "cambria": ("caladea",),
    "arialnarrow": ("liberationsansnarrow",),
}
# a style or vendor ending glued to the family ("ArialMT",
# "TimesNewRomanPSMT", "CalibriBold"); "Roman" stays (Times New Roman)
_STYLE = re.compile(r"(bolditalic|boldoblique|bold|semibold|demibold|black|"
                    r"heavy|italic|oblique|regular|psmt|mt|ps)$")


def split_name(name):
    """("calibri", bold, italic) from a PDF font name such as
    "ABCDEF+Calibri-BoldItalic", "Arial,Bold", "TimesNewRomanPS-BoldMT"."""
    n = (name or "").split("+")[-1]
    low = n.lower()
    bold = any(k in low for k in ("bold", "black", "heavy", "semibold",
                                  "demibold"))
    italic = "italic" in low or "oblique" in low
    fam = re.split(r"[-,]", n)[0]
    fam = re.sub(r"[^a-z0-9]", "", fam.lower())
    for _ in range(3):                       # TimesNewRomanPSMT -> ...
        m = _STYLE.search(fam)
        if not m or m.start() < 3:
            break
        fam = fam[:m.start()]
    return fam, bold, italic


def font_dirs():
    home = os.path.expanduser("~")
    if sys.platform.startswith("win"):
        win = os.environ.get("WINDIR", r"C:\Windows")
        return [os.path.join(win, "Fonts"),
                os.path.join(os.environ.get("LOCALAPPDATA", home),
                             "Microsoft", "Windows", "Fonts")]
    if sys.platform == "darwin":
        return ["/System/Library/Fonts", "/System/Library/Fonts/Supplemental",
                "/Library/Fonts", os.path.join(home, "Library", "Fonts")]
    return ["/usr/share/fonts", "/usr/local/share/fonts",
            os.path.join(home, ".fonts"),
            os.path.join(home, ".local", "share", "fonts")]


def _shipped_dir():
    base = getattr(sys, "_MEIPASS", None)
    root = os.path.join(base, "app") if base else \
        os.path.dirname(os.path.abspath(__file__))
    return os.path.join(root, "data", "fonts")


def _family_key(font_name):
    """"Liberation Sans Bold Italic" -> "liberationsans"."""
    words = (font_name or "").split()
    while len(words) > 1 and words[-1].lower() in (
            "bold", "italic", "oblique", "regular", "book", "roman",
            "normal", "semibold", "medium"):
        words.pop()
    return re.sub(r"[^a-z0-9]", "", " ".join(words).lower())


def index(dirs=None, refresh=False):
    """{family: [(bold, italic, path)]} of the fonts in `dirs` (the
    system's) and the ones shipped with QuantiSheet."""
    global _index
    if _index is not None and not refresh and dirs is None:
        return _index
    import fitz
    out = {}
    seen = 0
    for d in list(dirs if dirs is not None else font_dirs()) + \
            [_shipped_dir()]:
        if not os.path.isdir(d):
            continue
        for p in glob.glob(os.path.join(d, "**", "*"), recursive=True):
            if seen >= MAX_FILES:
                break
            if not p.lower().endswith((".ttf", ".otf")):
                continue
            seen += 1
            try:
                if os.path.getsize(p) > MAX_BYTES:
                    continue
                f = fitz.Font(fontfile=p)
            except Exception:                            # noqa: BLE001
                continue
            fam = _family_key(f.name)
            entry = (bool(f.is_bold), bool(f.is_italic), p)
            out.setdefault(fam, []).append(entry)
    if dirs is None:
        _index = out
    return out


def _pick(entries, bold, italic):
    for want in ((bold, italic), (bold, False), (False, italic),
                 (False, False)):
        for b, i, p in entries:
            if (b, i) == want:
                return p, (b, i) == (bold, italic)
    return None, False


def _has_letters(path, text):
    import fitz
    try:
        f = fitz.Font(fontfile=path)
    except Exception:                                    # noqa: BLE001
        return False
    return all(f.has_glyph(ord(ch)) for ch in set(text or "")
               if ch.strip())


def match(name, bold=None, italic=None, text="", dirs=None):
    """(font file, "installed" / "metric" / "shipped") for the PDF font
    `name`, or (None, None). bold / italic default to the name's own."""
    fam, b0, i0 = split_name(name)
    bold = b0 if bold is None else bool(bold)
    italic = i0 if italic is None else bool(italic)
    if not fam:
        return None, None
    idx = index(dirs)
    shipped = os.path.normcase(_shipped_dir())
    tries = [(fam, "installed")] + [(m, "metric")
                                    for m in METRIC.get(fam, ())]
    for key, how in tries:
        entries = idx.get(key)
        if not entries:
            continue
        p, exact = _pick(entries, bold, italic)
        # a bold paragraph drawn in the regular face looks wrong: rather
        # the next family that has the face asked for
        if not p or (not exact and bold):
            continue
        if _has_letters(p, text):
            if os.path.normcase(os.path.dirname(p)) == shipped:
                how = "shipped"
            return p, how
    return None, None
