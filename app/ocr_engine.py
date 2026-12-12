"""Which OCR reader to use, and reading one tile with it (Dec 11, the
Acrobat gaps: OCR built in, with no separate download).

Two readers, both Tesseract 5 (Apache-2.0):

* "tesseract" - the Tesseract program, when it is installed on the
  computer (Windows setup installs it by default; the Linux .deb
  recommends it). It gives each word a confidence, so words below
  acrobat.OCR_MIN_CONF are dropped, and reads a drawing's scattered
  labels with page segmentation mode 11.
* "builtin" - the Tesseract inside PyMuPDF (MuPDF is built with it), with
  the English data shipped in app/data/tessdata (tessdata_fast,
  Apache-2.0, 4 MB). Nothing to install, nothing to download, no
  separate program to start, so it also works in the Mac App Store app.
  MuPDF gives no word confidence, so ruling lines (a form's boxes, a
  table's grid) are taken off the picture first, which is what turns
  into junk letters, and junk lines are dropped afterwards (_noise).

engine() picks the program when it is installed and can be run, else the
built-in reader, else None. MuPDF must not be used from two threads at
once, so the built-in reader runs each tile in its own process (pool()).

This module is imported by those worker processes: keep it light (fitz,
numpy and cv2 are imported inside the functions that use them).
"""
import os
import sys

# the English data shipped with the program (eng.traineddata, tessdata_fast
# main branch, sha256 below; the same file Debian and Ubuntu ship)
TESSDATA_SHA256 = ("7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a521325"
                   "56427170b2")
BUILTIN_LABEL = "Tesseract 5 built in (English)"


def _app_dir():
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return os.path.join(base, "app")
    return os.path.dirname(os.path.abspath(__file__))


def builtin_tessdata():
    """The folder with the shipped language data, or None."""
    d = os.path.join(_app_dir(), "data", "tessdata")
    return d if os.path.isfile(os.path.join(d, "eng.traineddata")) else None


def builtin_available():
    """True when PyMuPDF has its Tesseract and the data is here."""
    if not builtin_tessdata():
        return False
    try:
        import pymupdf
        return hasattr(pymupdf.Pixmap, "pdfocr_tobytes")
    except Exception:                                     # noqa: BLE001
        return False


def sandboxed():
    """A Mac App Store app: it may not start programs from outside it."""
    return sys.platform == "darwin" and \
        bool(os.environ.get("APP_SANDBOX_CONTAINER_ID"))


def program():
    """The installed Tesseract program, when it may be used."""
    if os.environ.get("QS_OCR_ENGINE") == "builtin" or sandboxed():
        return None
    from . import ocr
    return ocr.find_tesseract()


def engine():
    """"tesseract", "builtin" or None (no OCR at all)."""
    if program():
        return "tesseract"
    if builtin_available():
        return "builtin"
    return None


def label():
    e = engine()
    if e == "tesseract":
        return "Tesseract (installed on this computer)"
    if e == "builtin":
        return BUILTIN_LABEL
    return "none"


def workers():
    """Readers at once: every core but one, at most 8."""
    return max(1, min(8, (os.cpu_count() or 2) - 1))


def _init_worker():
    os.environ["OMP_THREAD_LIMIT"] = "1"      # one core per process


def pool(n=None, eng=None):
    """An executor for read_tile: threads that start the Tesseract program,
    or (built in) separate processes, each with its own MuPDF."""
    from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
    eng = eng or engine()
    n = n or workers()
    if eng == "builtin":
        import multiprocessing
        try:
            return ProcessPoolExecutor(
                n, mp_context=multiprocessing.get_context("spawn"),
                initializer=_init_worker)
        except Exception:                                 # noqa: BLE001
            return _Inline()
    return ThreadPoolExecutor(n)


class _Inline:
    """Runs each job at once in this thread (when processes can't start)."""

    def submit(self, fn, *args, **kw):
        from concurrent.futures import Future
        f = Future()
        try:
            f.set_result(fn(*args, **kw))
        except BaseException as e:                        # noqa: BLE001
            f.set_exception(e)
        return f

    def shutdown(self, wait=True, cancel_futures=False):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def read_tile(eng, exe, img, language="eng", tessdata=None, psm=11,
              dpi=None):
    """[(x0, y0, x1, y1, text, conf)] in the tile's pixels. conf is
    Tesseract's 0-100 from the program, 100 from the built-in reader
    (which gives none; its noise is dropped here instead)."""
    if eng == "tesseract":
        from . import acrobat
        return acrobat._tess_tile(exe, img, language, tessdata, psm, dpi)
    return builtin_tile(img, language, tessdata or builtin_tessdata(), dpi)


def strip_rules(gray, dpi=300):
    """A greyscale picture (numpy) with long thin straight lines taken
    off: the boxes of a form and the grid of a table, which Tesseract
    otherwise reads as I, l, | and _ (Dec 11: a scanned bid form came back
    with "| fe | en [me" between every row; with the lines off, 81% of its
    words were read instead of 24%). Only lines longer than 3/4 inch and
    thinner than 1/10 inch go, so a big title's letters stay."""
    import cv2
    import numpy as np
    h, w = gray.shape[:2]
    if h < 40 or w < 40:
        return gray
    ink = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C,
                                cv2.THRESH_BINARY_INV, 31, 15)
    run = max(30, int(dpi * 0.75))
    thick = max(3, int(round(dpi / 10.0)))

    def opened(kw, kh):
        return cv2.morphologyEx(ink, cv2.MORPH_OPEN,
                                cv2.getStructuringElement(cv2.MORPH_RECT,
                                                          (kw, kh)))
    across = cv2.subtract(opened(run, 1), opened(run, thick))
    down = cv2.subtract(opened(1, run), opened(thick, run))
    lines = cv2.dilate(across | down, np.ones((3, 3), np.uint8))
    out = gray.copy()
    out[lines > 0] = 255
    return out


def _noise(text):
    """A word that is only rule marks and specks."""
    t = text.strip()
    if not t:
        return True
    good = sum(ch.isalnum() for ch in t)
    if len(t) == 1:
        return not t.isalnum()
    return good / len(t) < 0.6


def _noise_line(words):
    """A run of one- and two-letter scraps (a revision cloud, hatching):
    "Wn a Wn Wn Wo mn Wm Vm men om". A real line has some longer words
    or numbers."""
    if len(words) < 4:
        return False
    longer = sum(1 for w in words if sum(ch.isalnum() for ch in w) >= 3)
    digits = sum(1 for w in words if any(ch.isdigit() for ch in w))
    return (longer + digits) / len(words) < 0.3


def builtin_lines(img, language="eng", tessdata=None, dpi=None):
    """Read one tile (a .pgm / .png file) with PyMuPDF's own Tesseract:
    its printed lines, each [(x0, y0, x1, y1, text)] in the tile's
    pixels, left to right, noise taken out."""
    import cv2
    import numpy as np
    import pymupdf
    tessdata = tessdata or builtin_tessdata()
    if not tessdata:
        raise RuntimeError("The built-in OCR language data is missing.")
    gray = cv2.imread(img, cv2.IMREAD_GRAYSCALE)
    if gray is None:
        raise RuntimeError("couldn't read the tile picture")
    dpi = int(dpi or 300)
    gray = strip_rules(gray, dpi)
    h, w = gray.shape[:2]
    rgb = np.ascontiguousarray(np.dstack([gray, gray, gray]))
    pix = pymupdf.Pixmap(pymupdf.csRGB, w, h, rgb.tobytes(), False)
    pix.set_dpi(dpi, dpi)
    pdf = pix.pdfocr_tobytes(language=language, tessdata=tessdata)
    k = dpi / 72.0
    lines = {}
    with pymupdf.open("pdf", pdf) as doc:
        for x0, y0, x1, y1, t, b, ln, _n in doc[0].get_text("words"):
            lines.setdefault((b, ln), []).append(
                (x0 * k, y0 * k, x1 * k, y1 * k, t.strip()))
    out = []
    for ws in lines.values():
        if _noise_line([w[4] for w in ws]):
            continue
        ws = [w for w in ws if not _noise(w[4])]
        if ws:
            out.append(sorted(ws, key=lambda w: w[0]))
    return out


def builtin_tile(img, language="eng", tessdata=None, dpi=None):
    """[(x0, y0, x1, y1, text, 100.0)] - builtin_lines, one list."""
    return [w + (100.0,) for ln in builtin_lines(img, language, tessdata, dpi)
            for w in ln]
