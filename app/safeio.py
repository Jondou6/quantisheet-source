"""Crash-safe file writes.

atomic_save(doc, path)  - save a PDF (PyMuPDF document) to a temp file in the
                          same folder, flush it to disk, then swap it in. If
                          anything fails the old file is untouched.
atomic_write(path, data) - the same for bytes or text.
backup_once(path)       - copy a file once per session, before it is changed
                          in place, into this computer's own backup folder
                          (never beside the file: Dec 11).
replace_file(tmp, path) - swap a finished temp file in, waiting out a brief
                          lock and writing over the file when Windows won't
                          swap it; FileInUseError when it truly can't.
private_write(path, data) - atomic_write() for a file only this user may
                          read (keys, settings): owner-only (0600) on Mac and
                          Linux; on Windows the user's own profile folder's
                          permissions already keep other users out.
network_path(p) / local_file(p) - a picture path read from a document, a
                          quote or a report is opened only when it is on this
                          computer: UNC (two backslashes) and //server paths would
                          make Windows send the user's sign-in to that server
                          (Dec 12 audit S-2; same rule as file_link_target).
"""
import logging
import os
import shutil

log = logging.getLogger(__name__)

_BACKED_UP = set()


def _sandboxed():
    """The Mac App Store copy runs in the App Sandbox, which won't let it
    make a new file beside one the person picked (app/macstore.py)."""
    try:
        from . import macstore
        return macstore.in_sandbox()
    except Exception:                                     # noqa: BLE001
        return False


def _tmp(path):
    if _sandboxed():
        import tempfile
        return os.path.join(tempfile.gettempdir(), "{}.{}.tmp".format(
            os.path.basename(os.fspath(path)), os.getpid()))
    return f"{path}.{os.getpid()}.tmp"


def _swap(tmp, path):
    """os.replace(tmp, path). In the sandbox the temp file is in the
    app's container: the rename works on the same disk; across disks
    (or if the sandbox refuses it) the bytes are copied over the file."""
    try:
        os.replace(tmp, path)
    except OSError:
        if not _sandboxed() or os.path.dirname(os.path.abspath(tmp)) == \
                os.path.dirname(os.path.abspath(path)):
            raise
        shutil.copyfile(tmp, path)
        try:
            os.remove(tmp)
        except OSError:
            pass


def _fsync(path):
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_BINARY", 0))
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    except OSError:
        pass


def network_path(p):
    r"""True for a path Windows would open over the network (\\server\share,
    //server/share, \\?\UNC\..., file://host/...) or a URL."""
    t = str(p or "").strip()
    norm = t.replace("/", "\\")
    low = norm.lower()
    return norm.startswith("\\\\") or low.startswith("\\??\\") or \
        "://" in t or low.startswith("file:") or \
        (len(t) > 1 and t[1] == ":" and t[0] in "\\/")


def local_file(p):
    """`p` when it names a file on this computer, else "" - a network path
    is never touched (no os.path.isfile on it either)."""
    t = str(p or "").strip()
    if not t or network_path(t):
        return ""
    try:
        return t if os.path.isfile(t) else ""
    except (OSError, ValueError):
        return ""


def private_write(path, data, encoding="utf-8"):
    """atomic_write() whose file only this user can read (0600 off Windows).
    The temp file is made owner-only before anything is written to it."""
    path = os.fspath(path)
    tmp = _tmp(path)
    raw = data if isinstance(data, (bytes, bytearray)) else \
        str(data).encode(encoding)
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0)
    try:
        try:
            os.remove(tmp)
        except OSError:
            pass
        fd = os.open(tmp, flags, 0o600)
        with os.fdopen(fd, "wb") as f:
            if os.name != "nt":
                os.chmod(tmp, 0o600)       # whatever the umask said
            f.write(raw)
            f.flush()
            try:
                os.fsync(f.fileno())
            except OSError:
                pass
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    return path


def make_private(path):
    """An existing key file from an older version: owner-only from now on
    (Mac and Linux). Never raises."""
    if os.name == "nt":
        return
    try:
        if os.path.isfile(path) and os.stat(path).st_mode & 0o077:
            os.chmod(path, 0o600)
    except OSError:
        log.debug("could not tighten %s", path, exc_info=True)


class FileInUseError(OSError):
    """The file to be replaced is open (on Windows an open PDF can't be
    swapped). The original is untouched."""


def same_file(doc, path):
    """True when `path` is the file `doc` was opened from."""
    name = getattr(doc, "name", "") or ""
    try:
        return bool(name) and os.path.normcase(os.path.abspath(name)) == \
            os.path.normcase(os.path.abspath(os.fspath(path)))
    except (TypeError, ValueError):
        return False


def atomic_save(doc, path, **kw):
    """doc.save(path, **kw) without ever leaving a half-written file.
    Windows won't replace a file PyMuPDF has open (the document's own file,
    or one open in a tab): that raises FileInUseError with a plain message
    and leaves the original as it was (review 3b B8)."""
    path = os.fspath(path)
    tmp = _tmp(path)
    try:
        doc.save(tmp, **kw)
        _fsync(tmp)
        try:
            _swap(tmp, path)
        except PermissionError as e:
            raise FileInUseError(
                f"{os.path.basename(path)} is open (in QuantiSheet or another "
                "program), so it can't be replaced. Save under a different "
                "name, or close it first.") from e
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    return path


def atomic_write(path, data, encoding="utf-8"):
    path = os.fspath(path)
    tmp = _tmp(path)
    mode = "wb" if isinstance(data, (bytes, bytearray)) else "w"
    try:
        with open(tmp, mode, **({} if mode == "wb" else
                                {"encoding": encoding, "newline": ""})) as f:
            f.write(data)
            f.flush()
            try:
                os.fsync(f.fileno())
            except OSError:
                pass
        _swap(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    return path


BACKUP_DIR = "save_backups"
BACKUP_DAYS = 30
TMP_EXT = ".quantisheet-tmp"
STALE_TMP_SECONDS = 600
_pruned = False


def _key(path):
    import hashlib
    p = os.path.normcase(os.path.abspath(os.fspath(path)))
    return hashlib.sha1(p.encode("utf-8")).hexdigest()[:16]


def backup_dir(path):
    """This computer's folder for safety copies of `path` (the data
    folder, save_backups). Nothing is kept beside the file itself: a
    shared job folder filled up with .bak files (Dec 11)."""
    from . import settings
    return os.path.join(settings.DIR, BACKUP_DIR, _key(path))


def backup_path(path):
    """Where the copy from before this session's first in-place save of
    `path` is kept."""
    return os.path.join(backup_dir(path), os.path.basename(os.fspath(path)))


def _is_pdf(path):
    try:
        with open(path, "rb") as f:
            return b"%PDF" in f.read(1024)
    except OSError:
        return False


def _prune_backups():
    """Once a session: drop safety copies older than BACKUP_DAYS."""
    global _pruned
    if _pruned:
        return
    _pruned = True
    import time
    from . import settings
    root = os.path.join(settings.DIR, BACKUP_DIR)
    old = time.time() - BACKUP_DAYS * 86400
    try:
        names = os.listdir(root)
    except OSError:
        return
    for n in names:
        d = os.path.join(root, n)
        try:
            files = [os.path.join(d, f) for f in os.listdir(d)]
            if files and all(os.path.getmtime(f) < old for f in files):
                shutil.rmtree(d, ignore_errors=True)
        except OSError:
            continue


def tidy_beside(path):
    """Take what older versions left beside `path` out of its folder: the
    "<name>.pdf.bak" copy moves into this computer's backup folder (kept,
    as "earlier <name>"), and a temp file from a save that failed long
    ago is removed. Never raises. Returns what was tidied."""
    import time
    path = os.fspath(path)
    done = []
    bak = path + ".bak"
    try:
        if os.path.isfile(bak) and _is_pdf(bak):
            d = backup_dir(path)
            os.makedirs(d, exist_ok=True)
            dst = os.path.join(d, "earlier " + os.path.basename(path))
            t = _tmp(dst)
            shutil.copy2(bak, t)
            os.replace(t, dst)
            os.remove(bak)
            done.append(bak)
    except OSError:
        log.info("couldn't move %s into the backup folder", bak,
                 exc_info=True)
    tmp = path + TMP_EXT
    try:
        if os.path.isfile(tmp) and \
                time.time() - os.path.getmtime(tmp) > STALE_TMP_SECONDS:
            os.remove(tmp)
            done.append(tmp)
    except OSError:
        log.info("couldn't remove %s", tmp, exc_info=True)
    return done


def backup_once(path, force=False):
    """Copy `path` into this computer's backup folder once per session
    (before an in-place save; `force` = again, before the file is written
    over). Returns the backup path, or None if skipped or not possible."""
    path = os.fspath(path)
    key = os.path.normcase(os.path.abspath(path))
    if (key in _BACKED_UP and not force) or not os.path.isfile(path):
        return None
    _prune_backups()
    tidy_beside(path)
    bak = backup_path(path)
    try:
        os.makedirs(os.path.dirname(bak), exist_ok=True)
        tmp = _tmp(bak)
        shutil.copy2(path, tmp)
        os.replace(tmp, bak)
    except OSError:
        log.warning("couldn't back up %s before saving", path,
                    exc_info=True)
        return None
    _BACKED_UP.add(key)
    return bak


def remove_quietly(path):
    try:
        os.remove(path)
    except OSError:
        pass


def in_use_message(path, detail=""):
    return (f"{os.path.basename(path)} couldn't be saved over. It is open "
            "in another program or by another person, or this folder "
            "doesn't let the file be changed. Your changes are still "
            "here and the file on disk is as it was.\n\nClose it in the "
            "other program (a PDF reader, a preview pane, an email it is "
            "attached to) and save again, or use Save As to save under "
            "another name." + (f"\n\n({detail})" if detail else ""))


def replace_file(tmp, path, tries=8, pause=0.05):
    """Put the finished file `tmp` in place of `path`.

    Windows refuses the swap (WinError 5 / 32) while anything has `path`
    open: this program a moment after closing it, a virus scanner or the
    search indexer right after a write, a preview pane, a network share
    that is slow to let go. So: try for about two seconds, then write the
    saved bytes over the file where it is (that works while others only
    read it), with a copy of the old file kept in this computer's backup
    folder first and put back if the write fails part-way.

    Raises FileInUseError when the file can't be written at all; `path`
    is then as it was, and `tmp` is left for the caller (who removes
    it)."""
    import gc
    import time
    last = None
    for attempt in range(tries):
        try:
            os.replace(tmp, path)
            return "swapped"
        except PermissionError as e:
            last = e
            gc.collect()
            time.sleep(pause * (attempt + 1))
    log.warning("could not replace %s (in use: %s); writing over it",
                path, last)
    try:
        dst = open(path, "r+b")
    except OSError as e:
        raise FileInUseError(in_use_message(path, e.strerror or str(e))) \
            from e
    bak = backup_once(path, force=True)
    try:
        with dst, open(tmp, "rb") as src:
            shutil.copyfileobj(src, dst, 1 << 20)
            dst.truncate()
            dst.flush()
            try:
                os.fsync(dst.fileno())
            except OSError:
                pass
    except OSError as e:
        note = ""
        if bak:
            try:                       # put the old file back
                with open(bak, "rb") as src, open(path, "r+b") as dst2:
                    shutil.copyfileobj(src, dst2, 1 << 20)
                    dst2.truncate()
            except OSError:
                note = f" A copy of the file from before is at {bak}."
        raise FileInUseError(in_use_message(
            path, (e.strerror or str(e)) + note)) from e
    remove_quietly(tmp)
    return "written over"


# ---- keeping a document's password protection on copies (S7) -------------
class UnprotectedCopyError(RuntimeError):
    """A copy of a password-protected document could not be written with
    its protection. Nothing was written (the caller may ask the user and
    save an unprotected copy on purpose)."""


def _keep():
    import fitz
    return getattr(fitz, "PDF_ENCRYPT_KEEP", 1)


def is_encrypted(doc):
    """True when `doc` is protected (a password to open it, or just
    permissions). Stays True after it was unlocked with authenticate()."""
    try:
        return bool((doc.metadata or {}).get("encryption"))
    except Exception:
        return False


def file_encrypted(path):
    """True when the PDF at `path` is encrypted."""
    import fitz
    try:
        d = fitz.open(os.fspath(path))
    except Exception:
        return False
    try:
        return bool(d.needs_pass or (d.metadata or {}).get("encryption"))
    except Exception:
        return False
    finally:
        d.close()


def save_keeping_encryption(doc, path, fallback=None, **kw):
    """doc.save(path, **kw); a protected document keeps its encryption,
    passwords and permissions exactly (PDF_ENCRYPT_KEEP). The saved file
    is checked: when KEEP raised or the file came back unencrypted, it is
    saved with `fallback` (save() keywords that encrypt it again, e.g.
    DocProtection.save_args()); with no fallback, or when that fails too,
    the file is removed and UnprotectedCopyError raised.
    Returns None (not protected), "keep" or "fallback"."""
    path = os.fspath(path)
    kw.pop("encryption", None)
    if not is_encrypted(doc):
        doc.save(path, **kw)
        return None
    try:
        doc.save(path, encryption=_keep(), **kw)
        if file_encrypted(path):
            return "keep"
        log.warning("saving with the document's own encryption wrote an "
                    "unencrypted file")
    except Exception:
        log.warning("saving with the document's own encryption failed",
                    exc_info=True)
    if fallback:
        try:
            doc.save(path, **dict(kw, **fallback))
            if file_encrypted(path):
                return "fallback"
        except Exception:
            log.warning("re-encrypting the saved copy failed", exc_info=True)
    try:
        os.remove(path)
    except OSError:
        pass
    raise UnprotectedCopyError(
        "The copy could not be saved with this document's password "
        "protection, so no file was written.")


def atomic_save_keeping_encryption(doc, path, fallback=None, **kw):
    """atomic_save() with save_keeping_encryption(): the temp file is
    checked before it replaces anything."""
    path = os.fspath(path)
    tmp = _tmp(path)
    try:
        how = save_keeping_encryption(doc, tmp, fallback, **kw)
        _fsync(tmp)
        try:
            _swap(tmp, path)
        except PermissionError as e:
            raise FileInUseError(
                f"{os.path.basename(path)} is open (in QuantiSheet or another "
                "program), so it can't be replaced. Save under a different "
                "name, or close it first.") from e
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    return how


def protected_copy(doc, password=None, **kw):
    """An in-memory copy of `doc` (doc.tobytes(**kw), reopened) that keeps
    its encryption, unlocked with `password` when it needs one; saving it
    with save_keeping_encryption keeps the original passwords and
    permissions. An unprotected document: a plain copy.
    UnprotectedCopyError when a protected copy can't be made or opened."""
    import fitz
    kw.pop("encryption", None)
    if not is_encrypted(doc):
        return fitz.open("pdf", doc.tobytes(**kw))
    try:
        data = doc.tobytes(encryption=_keep(), **kw)
        copy = fitz.open("pdf", data)
    except Exception as e:
        raise UnprotectedCopyError(
            "A protected copy of this document could not be made.") from e
    if copy.needs_pass and not (password and copy.authenticate(password)):
        copy.close()
        raise UnprotectedCopyError(
            "A protected copy of this document could not be unlocked.")
    return copy


BIG_SET = 60


def gc_level(doc):
    """garbage= level for saving `doc`. Level 3 also merges duplicate
    objects, and that search grows with the square of the file: fine for
    a few sheets, but saving a copy of a 309-sheet set took 2.5 minutes and
    an 800-sheet set never finished. Big sets get level 1 (unused objects
    are still dropped, so removed content is still gone)."""
    try:
        return 3 if doc.page_count <= BIG_SET else 1
    except Exception:
        return 1
