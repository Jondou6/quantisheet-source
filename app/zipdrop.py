"""A zipped bid set dropped on QuantiSheet (Jon, Nov 28: "Zipped bid
sets" - plan sets and addenda often arrive as one .zip).

The PDFs inside the .zip are saved in their own folder under
Downloads\\QuantiSheet (the folder everything arriving from the browser
or an email goes to), named after the .zip, and the window opens them.

A .zip is somebody else's file, so nothing in it is trusted:
  * only names ending in .pdf are taken, and each must start with %PDF;
  * folders inside the .zip are flattened - a name can't leave the folder;
  * sizes are capped, counted as the bytes come out (a .zip can lie
    about how big its files are);
  * a .zip inside the .zip is not opened; a password-protected one is
    reported, never guessed at.
The .zip itself is never changed.
"""
import logging
import os
import re
import zipfile

log = logging.getLogger(__name__)

MAX_FILES = 300
MAX_ONE = 2 * 1024 ** 3
MAX_TOTAL = 6 * 1024 ** 3
OPEN_AT_ONCE = 20
_CHUNK = 1024 * 1024


def is_zip_name(name):
    return str(name or "").lower().endswith(".zip")


def _natural(name):
    """A-2 before A-10."""
    return [int(p) if p.isdigit() else p.lower()
            for p in re.split(r"(\d+)", name)]


def pdf_members(zf):
    """The PDFs a .zip holds, in sheet order: [(ZipInfo, plain name)]."""
    out = []
    for info in zf.infolist():
        name = info.filename.replace("\\", "/")
        if info.is_dir() or name.startswith("__MACOSX/"):
            continue
        base = name.rsplit("/", 1)[-1]
        if not base.lower().endswith(".pdf") or base.startswith("._"):
            continue
        out.append((info, base))
    out.sort(key=lambda t: _natural(t[0].filename))
    return out


def _free(folder, name):
    stem, ext = os.path.splitext(name)
    path = os.path.join(folder, name)
    n = 2
    while os.path.exists(path):
        path = os.path.join(folder, f"{stem} ({n}){ext}")
        n += 1
    return path


def _free_folder(base, name):
    path = os.path.join(base, name)
    n = 2
    while os.path.exists(path):
        path = os.path.join(base, f"{name} ({n})")
        n += 1
    return path


def extract(src, base=None, name=None):
    """Save the PDFs in the .zip `src` (a path) and say what happened:

        {"paths": [...], "folder": "..." or None, "left_out": n,
         "error": None | "not a zip" | "password" | "no pdfs" | "too big"
                  | "damaged"}

    `left_out` counts names ending .pdf that were not saved (not really a
    PDF, too big, or past the caps)."""
    from . import browserhost
    res = {"paths": [], "folder": None, "left_out": 0, "error": None}
    try:
        zf = zipfile.ZipFile(src)
    except (zipfile.BadZipFile, OSError, ValueError):
        res["error"] = "not a zip"
        return res
    with zf:
        members = pdf_members(zf)
        if not members:
            res["error"] = "no pdfs"
            return res
        if any(info.flag_bits & 1 for info, _b in members):
            res["error"] = "password"
            return res
        label = name or os.path.basename(str(src))
        stem = browserhost.safe_name(os.path.splitext(label)[0])[:-4]
        folder = None
        total = 0
        for info, base_name in members:
            if len(res["paths"]) >= MAX_FILES or total >= MAX_TOTAL:
                res["left_out"] += 1
                continue
            if folder is None:
                folder = _free_folder(base or browserhost.folder(), stem)
                os.makedirs(folder)
                res["folder"] = folder
            path = _free(folder, browserhost.safe_name(base_name))
            try:
                got = _copy_out(zf, info, path, min(MAX_ONE,
                                                   MAX_TOTAL - total))
            except (zipfile.BadZipFile, OSError, RuntimeError, EOFError,
                    ValueError, NotImplementedError):
                log.info("a PDF in the zip did not come out", exc_info=True)
                got = None
            if got is None:
                res["left_out"] += 1
                continue
            total += got
            res["paths"].append(path)
        if not res["paths"]:
            res["error"] = "damaged" if res["left_out"] else "no pdfs"
            if folder:
                try:
                    os.rmdir(folder)          # empty: made a moment ago
                    res["folder"] = None
                except OSError:
                    pass
    log.info("zip drop: %d PDF(s) saved, %d left out", len(res["paths"]),
             res["left_out"])
    return res


def _copy_out(zf, info, path, most):
    """Write one member to `path`; the bytes written, or None when it
    isn't a PDF or is larger than `most` (then nothing is kept)."""
    got = 0
    ok = True
    with zf.open(info) as src, open(path, "wb") as dst:
        first = src.read(1024)
        if b"%PDF-" not in first:
            ok = False
        else:
            dst.write(first)
            got = len(first)
            while True:
                piece = src.read(_CHUNK)
                if not piece:
                    break
                got += len(piece)
                if got > most:
                    ok = False
                    break
                dst.write(piece)
    if not ok:
        try:
            os.remove(path)
        except OSError:
            pass
        return None
    return got


def message(res, shown=None):
    """One line for the status bar about a dropped .zip."""
    err = res.get("error")
    if err == "password":
        return ("That .zip is password-protected. Unzip it in Windows "
                "first, then drop the PDFs here.")
    if err == "no pdfs":
        return "There are no PDFs in that .zip."
    if err in ("not a zip", "damaged"):
        return ("That .zip couldn't be read. Unzip it in Windows first, "
                "then drop the PDFs here.")
    n = len(res["paths"])
    shown = n if shown is None else shown
    text = (f"{n} PDF{'s' if n != 1 else ''} from the .zip saved in "
            f"Downloads\\QuantiSheet\\{os.path.basename(res['folder'])}.")
    if shown < n:
        text += f" Opened the first {shown} ({OPEN_AT_ONCE} at a time)."
    if res.get("left_out"):
        text += f" {res['left_out']} left out (not a PDF, or too big)."
    return text
