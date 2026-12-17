"""Saving a PDF in place without ever keeping a damaged file (Dec 5
stress test: AutoSave then Ctrl+S wrote a PDF that reopened with no
pages).

MuPDF 1.28 writes a broken trailer when the SAME open document is saved
incrementally a second time. So after every in-place save the document
is reopened from the file (reopen_saved), and every save is read back
(saved_file_ok) before it is kept.

Dec 11 (a save on a mapped network drive failed with "[WinError 5]
Access is denied ... .quantisheet-tmp -> ....pdf" and left the temp file,
a .bak and more beside the PDF): write_whole() is the one way a whole
file is saved. The swap waits out a brief lock and then writes over the
file in place; when the file truly can't be written the temp file is
removed, the document stays open with its changes, and the message says
what to do (save_failed offers Save As). Safety copies live in this
computer's data folder, not beside the file.
"""
import logging
import os

import fitz

log = logging.getLogger(__name__)


def saved_file_ok(path, pages=None, prot=None):
    """True when the PDF at `path` reads back whole: it opens without
    MuPDF having to repair it and (when it can be read) has `pages`
    pages. Every save is checked with this before it replaces the file
    or is kept (stress test, Dec 5: a second incremental save on the
    same open document wrote a file that reopened with no pages)."""
    try:
        d = fitz.open(path)
    except Exception:                                     # noqa: BLE001
        log.warning("saved file %s doesn't open", path, exc_info=True)
        return False
    try:
        if d.is_repaired:
            return False
        if d.needs_pass and prot is not None:
            prot.reopen(d)
        if d.needs_pass:              # can't read further without it
            return d.xref_length() > 1
        n = d.page_count
        if n == 0 or (pages is not None and n != pages):
            return False
        d.load_page(n - 1)            # the page tree really is there
        return True
    except Exception:                                     # noqa: BLE001
        log.warning("saved file %s doesn't read back", path, exc_info=True)
        return False
    finally:
        d.close()


def reopen_saved(win, view, path, prot=None):
    """Open the just-saved file in place of `view`'s document, keeping the
    page and the selection. `win` is the main window."""
    page = getattr(view, "page", 0) or 0
    sel = getattr(view, "selected", None)
    try:
        if not view.doc.is_closed:
            view.doc.close()
    except Exception:                                     # noqa: BLE001
        pass
    view.doc = fitz.open(path)
    if prot is not None:
        prot.reopen(view.doc)
    view.page = min(page, max(0, view.doc.page_count - 1))
    if view is getattr(win, "_view", None):
        win._doc_reloaded()
        view.selected = sel
    else:
        if hasattr(view, "reset_page_cache"):
            view.reset_page_cache()
        if hasattr(view, "_render"):
            view._render()


def discard_bad(tmp):
    """A whole-file save that didn't read back: throw it away and say so.
    The file on disk is left as it was."""
    try:
        os.remove(tmp)
    except OSError:
        pass
    raise RuntimeError("the saved copy didn't read back correctly, so the "
                       "file on disk was not changed. Use Save As to keep "
                       "your work in a new file.")


def _same_path(a, b):
    try:
        return bool(a) and bool(b) and \
            os.path.normcase(os.path.abspath(a)) == \
            os.path.normcase(os.path.abspath(b))
    except (TypeError, ValueError):
        return False


def write_whole(win, view, path, prot, pages, same, **kw):
    """Save `view`'s whole document to `path` through a temp file beside
    it. `same` = the document is open from `path` itself.

    * The temp file never outlives the call, whatever fails.
    * Saving over the view's own file works whether the document is still
      open from it or lives in memory (after Undo or a page change the
      document is an in-memory one; the swap then had no second try and
      Windows refused it - the Dec 11 failure).
    * When the file can't be written, the document is kept as it is, with
      its changes, and safeio.FileInUseError says why."""
    from . import safeio
    from . import main_window as mw     # tests patch its names
    doc = view.doc
    own = same or _same_path(getattr(view, "_path", None), path)
    tmp = path + safeio.TMP_EXT
    safeio.tidy_beside(path)
    try:
        try:
            mw.save_keeping_protection(doc, tmp, prot, **kw)
        except OSError as e:
            raise safeio.FileInUseError(
                f"Couldn't write in {os.path.dirname(path) or 'the folder'}"
                f": {e.strerror or e}. Nothing was changed. Use Save As "
                "to save somewhere else.") from e
        if not mw.saved_file_ok(tmp, pages, prot):   # never kept
            discard_bad(tmp)
        if not same:
            safeio.replace_file(tmp, path)
        else:
            # Windows won't swap a file this document still has open:
            # close it first, and if the swap fails bring the document
            # back from what was just saved so no work is lost
            page = getattr(view, "page", 0) or 0
            doc.close()
            try:
                safeio.replace_file(tmp, path)
            except BaseException:
                try:
                    with open(tmp, "rb") as f:
                        view.doc = fitz.open(stream=f.read(), filetype="pdf")
                    if prot is not None:
                        prot.reopen(view.doc)
                    view.page = min(page, max(0, view.doc.page_count - 1))
                    if view is getattr(win, "_view", None):
                        win._doc_reloaded()
                    elif hasattr(view, "_render"):
                        view.reset_page_cache()
                        view._render()
                except Exception:                         # noqa: BLE001
                    log.exception("could not bring the document back "
                                  "after a failed save of %s", path)
                raise
    finally:
        safeio.remove_quietly(tmp)
    if own:
        reopen_saved(win, view, path, prot)


def save_failed(win, path, ex, ask=None):
    """Tell the user a save didn't happen. A file that is open elsewhere
    or can't be written offers Save As. Always returns False.
    `ask` (tests) answers "save_as" or "ok" instead of the box."""
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QMessageBox
    from . import safeio
    ask = ask or getattr(win, "_ask_save_failed", None)
    blocked = isinstance(ex, (safeio.FileInUseError, PermissionError))
    if not blocked:
        if ask is None:
            QMessageBox.warning(win, "Save", f"Could not save:\n{ex}")
        return False
    text = str(ex) if isinstance(ex, safeio.FileInUseError) else \
        safeio.in_use_message(path, getattr(ex, "strerror", "") or str(ex))
    log.warning("save of %s blocked: %s", path, ex)
    if ask is not None:
        answer = ask(text)
    else:
        box = QMessageBox(QMessageBox.Warning, "Save", text, parent=win)
        b_as = box.addButton("Save As…", QMessageBox.AcceptRole)
        box.addButton(QMessageBox.Close)
        box.setDefaultButton(b_as)
        box.exec()
        answer = "save_as" if box.clickedButton() is b_as else "ok"
    if answer == "save_as":
        QTimer.singleShot(0, win.save_as)
    return False
