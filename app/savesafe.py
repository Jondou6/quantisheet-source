"""Saving a PDF in place without ever keeping a damaged file (Dec 5
stress test: AutoSave then Ctrl+S wrote a PDF that reopened with no
pages).

MuPDF 1.28 writes a broken trailer when the SAME open document is saved
incrementally a second time. So after every in-place save the document
is reopened from the file (reopen_saved), and every save is read back
(saved_file_ok) before it is kept.
"""
import logging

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
    import os
    try:
        os.remove(tmp)
    except OSError:
        pass
    raise RuntimeError("the saved copy didn't read back correctly, so the "
                       "file on disk was not changed. Use Save As to keep "
                       "your work in a new file.")
