"""Why a file didn't open, in words that say what to do (review #9, Nov 4),
and a repair pass for a damaged PDF (review #10).

Kinds: "missing", "empty", "permission", "mac_access", "in_use", "not_pdf", "damaged",
"password", "internal". Each has a plain message and a next step; the
technical detail goes in Details.
"""
import errno
import logging
import os

log = logging.getLogger(__name__)

TEXT = {
    "missing": ("The file isn't there any more.",
                "It may have been moved, renamed or deleted. Open it from "
                "where it is now (File > Open)."),
    "permission": ("Windows won't let QuantiSheet read this file.",
                   "Check that you have permission for that folder, or copy "
                   "the file somewhere of your own and open the copy."),
    "in_use": ("Another program has this file open and locked.",
               "Close it there (or wait for a sync to finish), then open "
               "it again."),
    "not_pdf": ("This isn't a PDF.",
                "Open a .pdf file, or use File > Convert to PDF first."),
    "damaged": ("This PDF is damaged.",
                "QuantiSheet can try to repair a copy (your file isn't "
                "changed). Otherwise ask for a new copy of the file."),
    "empty": ("This file is empty (0 bytes).",
              "It didn't finish downloading or copying. Get the file "
              "again; there is nothing in this one to repair."),
    "password": ("This PDF needs a password.",
                 "Ask whoever sent it for the password."),
    "mac_access": ("macOS didn't give QuantiSheet access to this file.",
                   "Open it with File > Open, or drag it onto the "
                   "QuantiSheet window. macOS then lets QuantiSheet read "
                   "it, now and next time."),
    "internal": ("QuantiSheet hit a problem opening this file.",
                 "Try again. If it keeps happening, use Help > Report an "
                 "Issue so it can be fixed."),
}


def classify(exc, path=""):
    """The kind of open failure for exception `exc`."""
    if isinstance(exc, FileNotFoundError) or \
            (path and not os.path.exists(path)):
        return "missing"
    try:                       # 0 bytes offered "repair" first (Dec 5)
        if path and os.path.isfile(path) and os.path.getsize(path) == 0:
            return "empty"
    except OSError:
        pass
    if isinstance(exc, PermissionError):
        win = getattr(exc, "winerror", None)
        return "in_use" if win in (32, 33) else _no_access()
    if isinstance(exc, OSError) and getattr(exc, "errno", None) in (
            errno.EACCES, errno.EPERM):
        return _no_access()
    text = str(exc).lower()
    if "password" in text or "encrypt" in text:
        return "password"
    if "no objects found" in text or "not a pdf" in text or \
            "unknown file type" in text or "failed to open" in text and \
            path and not path.lower().endswith(".pdf"):
        return "not_pdf"
    if any(k in text for k in ("damaged", "syntax", "xref", "trailer",
                               "cannot", "broken", "format error",
                               "zlib", "repair", "eof")):
        return "damaged"
    if path and os.path.isfile(path):
        try:
            with open(path, "rb") as f:
                head = f.read(1024)
            if b"%PDF" not in head:
                return "not_pdf"
            return "damaged"
        except OSError as e:
            if getattr(e, "errno", None) in (errno.EACCES, errno.EPERM):
                return _no_access()
    return "internal"


def _no_access():
    """A file this copy may not read: on the Mac App Store copy, that is
    the sandbox (macOS didn't hand it over); elsewhere, permissions."""
    try:
        from . import macstore
        if macstore.in_sandbox():
            return "mac_access"
    except Exception:                                     # noqa: BLE001
        pass
    return "permission"


def _filename(path):
    """The file's name, even when the path uses Windows backslashes on
    macOS or Linux (a job copied from a PC). os.path.basename leaves
    r"C:\\jobs\\plan.pdf" intact on POSIX, which made the open-error
    message start with the whole path (run 47397633361)."""
    if not path:
        return "The file"
    return os.path.basename(str(path).replace("\\", "/"))


def message(kind, path=""):
    head, step = TEXT.get(kind, TEXT["internal"])
    return f"{_filename(path)}: {head}", step


def repair(path, out=None):
    """Try to read a damaged PDF and save a cleaned copy beside it
    ("<name> (repaired).pdf"). The original is never changed. Returns the
    copy's path, or raises the last error."""
    import fitz
    with open(path, "rb") as f:
        data = f.read()
    start = data.find(b"%PDF")
    if start > 0:
        data = data[start:]            # junk before the header
    doc = fitz.open("pdf", data)       # MuPDF rebuilds a broken xref
    try:
        if doc.page_count == 0:
            raise ValueError("no readable pages")
        base, _ext = os.path.splitext(path)
        out = out or f"{base} (repaired).pdf"
        n = 2
        while os.path.exists(out):
            out = f"{base} (repaired {n}).pdf"
            n += 1
        doc.save(out, garbage=4, deflate=True, clean=True)
    finally:
        doc.close()
    log.info("repaired %s -> %s", path, out)
    return out


# ---- good copies of a damaged file (stress test, Dec 5) --------------------
# QuantiSheet keeps a copy from before the first in-place save of a
# session and automatic revisions, both in this computer's data folder
# (before Dec 11: "<name>.pdf.bak" and "<name>.pdf.versions" beside the
# file, still looked for). When the file
# itself opens damaged, those are offered before a repair.

def _reads_whole(path):
    import fitz
    try:
        d = fitz.open(path)
    except Exception:                                     # noqa: BLE001
        return False
    try:
        if d.is_repaired or d.needs_pass:
            return not d.is_repaired and d.needs_pass
        return d.page_count > 0
    except Exception:                                     # noqa: BLE001
        return False
    finally:
        d.close()


def good_copies(path):
    """Copies of `path` that open whole, newest first:
    [{"kind": "backup"|"version", "path", "when" (epoch s), "label"}]."""
    import datetime
    import json
    out = []
    from . import safeio, versions
    d = safeio.backup_dir(path)
    name = os.path.basename(path)
    for bak in (os.path.join(d, name), os.path.join(d, "earlier " + name),
                path + ".bak"):       # ".bak" beside it: before Dec 11
        if os.path.isfile(bak) and _reads_whole(bak):
            out.append({"kind": "backup", "path": bak,
                        "when": os.path.getmtime(bak)})
    vdir = versions.find_dir(path) or ""
    try:
        with open(os.path.join(vdir, "index.json"), encoding="utf-8") as f:
            revs = json.load(f).get("revisions") or []
    except (OSError, ValueError, AttributeError):
        revs = []
    for r in sorted(revs, key=lambda r: r.get("ts", 0), reverse=True)[:10]:
        name = os.path.basename(str(r.get("file", "")))
        p = os.path.join(vdir, name)
        if name.endswith(".pdf") and os.path.isfile(p) and _reads_whole(p):
            out.append({"kind": "version", "path": p,
                        "when": float(r.get("ts") or os.path.getmtime(p))})
            break                      # the newest good one is enough
    for c in out:
        when = datetime.datetime.fromtimestamp(c["when"])
        c["label"] = ("the backup copy" if c["kind"] == "backup" else
                      "the last saved version") + \
            f" ({when:%b %d %H:%M})"
    out.sort(key=lambda c: c["when"], reverse=True)
    return out


def restore_copy(path, src):
    """Put the good copy `src` back as `path`. The damaged file is kept
    beside it as "<name> (damaged).pdf", never deleted. Returns that
    path."""
    import shutil
    base, _ext = os.path.splitext(path)
    aside = f"{base} (damaged).pdf"
    n = 2
    while os.path.exists(aside):
        aside = f"{base} (damaged {n}).pdf"
        n += 1
    from . import safeio
    if safeio._sandboxed():
        # the Mac App Store copy (App Sandbox) can't make new files beside
        # the PDF: the damaged file goes to QuantiSheet's own backups
        # folder, and the good copy is written over it in place
        from . import settings
        folder = os.path.join(settings.DIR, "backups")
        os.makedirs(folder, exist_ok=True)
        if os.path.exists(path):
            aside = os.path.join(folder, os.path.basename(aside))
            n = 2
            while os.path.exists(aside):
                aside = os.path.join(
                    folder, f"{os.path.basename(base)} (damaged {n}).pdf")
                n += 1
            shutil.copy2(path, aside)
        else:
            aside = None
        shutil.copyfile(src, path)
        log.info("restored %s from %s (damaged copy: %s)", path, src, aside)
        return aside
    tmp = path + ".restoring"
    shutil.copy2(src, tmp)
    if os.path.exists(path):
        os.replace(path, aside)
    else:
        aside = None
    os.replace(tmp, path)
    log.info("restored %s from %s (damaged copy: %s)", path, src, aside)
    return aside


def good_copy_note(path):
    """" QuantiSheet kept a good copy: ..." for a notice, or ""."""
    try:
        good = good_copies(path)
    except Exception:                                     # noqa: BLE001
        return ""
    if not good:
        return ""
    return f" QuantiSheet kept a good copy: {good[0]['path']} " \
        f"({good[0]['label']})."


def _ask_good_copy(parent, head, copies):
    from PySide6.QtWidgets import QMessageBox
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Warning)
    box.setWindowTitle("Open")
    box.setText(f"{head}\n\nQuantiSheet kept a good copy of this file. "
                "Open it in place of the damaged one? The damaged file is "
                "kept beside it as \"(damaged).pdf\".")
    buttons = [box.addButton(f"Use {c['label']}", QMessageBox.AcceptRole)
               for c in copies]
    b_rep = box.addButton("Repair a Copy", QMessageBox.ActionRole)
    box.addButton(QMessageBox.Cancel)
    box.setDefaultButton(buttons[0])
    box.exec()
    hit = box.clickedButton()
    if hit in buttons:
        return buttons.index(hit)
    return "repair" if hit is b_rep else None


def offer_good_copy(win, path, head, recover=None, show=None):
    """A damaged file QuantiSheet kept a good copy of: offer it before a
    repair. `recover(head, copies)` stands in for the box (index, "repair"
    or None). Returns "none" (no good copy: the usual repair offer),
    "repair" (they chose Repair), or what opening the good copy returned
    (False when cancelled)."""
    copies = good_copies(path)
    if not copies:
        return "none"
    pick = (recover or (lambda h, c: _ask_good_copy(win, h, c)))(head,
                                                                 copies)
    if pick is None or pick == "repair":
        return pick or False
    try:
        aside = restore_copy(path, copies[pick]["path"])
    except Exception as ex:                               # noqa: BLE001
        log.warning("restore of %s failed", path, exc_info=True)
        (show or win._open_error_box)(
            f"{os.path.basename(path)}: QuantiSheet couldn't put the good "
            "copy back.", f"The copy is at {copies[pick]['path']}.",
            f"{type(ex).__name__}: {ex}")
        return False
    ok = win.open_path(path)
    if ok:
        win._flash(f"Opened {copies[pick]['label']}. The damaged file was "
                   f"kept as {os.path.basename(aside or '')}", 20000)
    return ok
