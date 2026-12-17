"""OCR of one page: the Tesseract program when it is installed, else the
reader built into QuantiSheet (ocr_engine.py, Dec 11)."""
import os
import shutil
import subprocess
import sys
import tempfile

import fitz

SCALE = 2          # render at 2x (144 dpi) for better recognition


class OCRUnavailable(RuntimeError):
    def __str__(self):
        try:            # the Mac App Store copy runs nothing outside itself
            from . import macstore
            if macstore.is_store_build():
                return "Reading text (OCR) " + macstore.STORE_NOTE[5:]
        except Exception:                                 # noqa: BLE001
            pass
        return super().__str__()


def find_tesseract():
    """Installed Tesseract first (Program Files), then PATH - never a copy
    in the current folder (threat model T-017). The Mac App Store copy
    never runs a program from outside its bundle: None."""
    try:
        from . import macstore
        if macstore.is_store_build():
            return None
    except Exception:                                     # noqa: BLE001
        pass
    if sys.platform.startswith("win"):
        for base in (os.environ.get("ProgramFiles", r"C:\Program Files"),
                     os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
                     os.path.expandvars(r"%LOCALAPPDATA%\Programs")):
            cand = os.path.join(base, "Tesseract-OCR", "tesseract.exe")
            if os.path.exists(cand):
                return cand
    elif sys.platform == "darwin":
        for cand in ("/opt/homebrew/bin/tesseract", "/usr/local/bin/tesseract"):
            if os.path.exists(cand):
                return cand
    exe = shutil.which("tesseract")
    here = os.path.normcase(os.path.abspath(os.getcwd()))
    if exe and os.path.normcase(os.path.dirname(os.path.abspath(exe))) \
            != here:
        return exe
    return None


def _tsv_rows(page):
    """[(Rect in page space, text, line key)] for the page as shown:
    the installed Tesseract program when there is one, else the reader
    built into the program (ocr_engine, Dec 11)."""
    from . import ocr_engine
    eng = ocr_engine.engine()
    if not eng:
        raise OCRUnavailable(
            "OCR isn't available: the built-in OCR data is missing and "
            "Tesseract is not installed. Reinstall QuantiSheet.")
    pix = page.get_pixmap(matrix=fitz.Matrix(SCALE, SCALE), alpha=False)
    fd, tmp = tempfile.mkstemp(suffix=".png")
    os.close(fd)
    rows = []
    try:
        pix.save(tmp)
        if eng == "builtin":
            # a 144 dpi picture is small for the built-in reader: read it
            # at twice that, then halve the boxes again
            big = page.get_pixmap(matrix=fitz.Matrix(2 * SCALE, 2 * SCALE),
                                  colorspace=fitz.csGRAY, alpha=False)
            big.save(tmp)
            for n, ln in enumerate(ocr_engine.builtin_lines(
                    tmp, dpi=72 * 2 * SCALE)):
                for x0, y0, x1, y1, text in ln:
                    r = (fitz.Rect(x0, y0, x1, y1) / (2 * SCALE)) * \
                        page.derotation_matrix
                    r.normalize()
                    rows.append((r, text, n))
            return rows
        exe = ocr_engine.program()
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # no console flash
        out = subprocess.run([exe, tmp, "stdout", "tsv"], capture_output=True,
                             timeout=300, creationflags=flags)
        if out.returncode != 0:
            raise RuntimeError("tesseract failed: "
                               + out.stderr.decode("utf-8", "ignore")[:300])
        for line in out.stdout.decode("utf-8", "ignore").splitlines()[1:]:
            cols = line.split("\t")
            if len(cols) < 12 or not cols[11].strip():
                continue
            try:
                left, top, w, h = (int(c) for c in cols[6:10])
            except ValueError:
                continue
            r = (fitz.Rect(left, top, left + w, top + h) / SCALE) * \
                page.derotation_matrix
            r.normalize()
            rows.append((r, cols[11].strip(), tuple(cols[1:5])))
        return rows
    finally:
        os.unlink(tmp)


def ocr_page(page):
    """The page's text, a line at a time."""
    out, key = [], object()
    for _r, text, k in _tsv_rows(page):
        if k != key:
            out.append([])
            key = k
        out[-1].append(text)
    return "\n".join(" ".join(ln) for ln in out) + ("\n" if out else "")


def ocr_words(page):
    """Words found on the page, each as {"text", "rect"} in PDF coordinates."""
    return [{"text": t, "rect": r} for r, t, _k in _tsv_rows(page)]


def ocr_page_lines(page):
    """The page's lines of text with where each word is: [{"text",
    "words": [(word, (x0, y0, x1, y1))]}], in PDF coordinates, top to
    bottom as Tesseract read them (one run)."""
    out, cur, key = [], None, object()
    for r, text, k in _tsv_rows(page):
        if k != key:
            cur = {"text": "", "words": []}
            out.append(cur)
            key = k
        cur["words"].append((text, (r.x0, r.y0, r.x1, r.y1)))
    for ln in out:
        ln["text"] = " ".join(w for w, _r in ln["words"])
    return out


def ocr_document(path):
    doc = fitz.open(path)
    try:
        return "\n".join(ocr_page(p) for p in doc)
    finally:
        doc.close()
