"""Main-window commands for the full-editor PDF tools added Dec 7 (
"everything a full PDF editor has, done better and easy to use"):
links, your own stamps, tags and alt text, page clean-up and word count.
The bookmark editing lives in the Bookmarks panel (docks.py).

Menus: Pages gets the page clean-up commands; Document gets a Links
submenu and the accessibility and word count commands; Markup gets
My Stamps. The work is in pdflinks.py, stampkit.py, a11y_tags.py and
pageclean.py (no Qt, shared with the web version).
"""
import logging
import os

import fitz
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication, QDialog, QInputDialog,
                               QMessageBox)

from . import main_window as _mw

log = logging.getLogger(__name__)


def _after(rows, key, new):
    """Put `new` rows after the row whose first item is `key`."""
    i = next(n for n, r in enumerate(rows) if r[:len(key)] == key)
    rows[i + 1:i + 1] = new


# the tools in the Markup and Edit menus (main_window.TOOL_MENU)
_after(_mw.TOOL_MENU, ("Markup", "Strikeout"),
       [("Markup", "Squiggly", "add_squiggly", None, False)])
_after(_mw.TOOL_MENU, ("Markup", "Date Stamp"),
       [("Markup", "Link", "add_link", None, False)])
_after(_mw.TOOL_MENU, ("Edit", "Add Dropdown"),
       [("Edit", "Add List Box", "field_list", None, False),
        ("Edit", "Add Radio Buttons", "field_radio", None, False),
        ("Edit", "Add Signature Field", "field_signature", None, False)])
_mw.TYPE_TOOL["Squiggly"] = "add_squiggly"

# ribbon rows: (tab, group) -> rows added to that group; new groups go
# after the group named
RIBBON_ROWS = {
    ("Markup", "Text"): [["Squiggly", "Link"]],
    ("Markup", "Notes"): [["My Stamps"]],
    ("Document", "Forms"): [["Add List Box", "Add Radio Buttons",
                             "Add Signature Field"]],
    ("Document", "Standards"): [["Tags, Reading Order & Alt Text",
                                 "Word Count"]],
}
# new groups, each put just before the group named
RIBBON_GROUPS = [
    (("Document", "Content"),
     ("Pages", "Clean Up", [("Delete Blank Pages", "Blank Pages",
                             "page_delete"),
                            ["Trim White Margins", "Find Duplicate Pages",
                             "Reverse Page Order"],
                            ["Straighten Scanned Pages"]])),
    (("Document", "Standards"),
     ("Document", "Links", [("All Links", "Links", "link"),
                            ["Draw a Link", "Link Words",
                             "Make Web Addresses Clickable"],
                            ["Links From QR Codes & Barcodes",
                             "Add a QR Code", "Remove All Web Links"]])),
]


def add_to_ribbon(ribbon):
    """The new buttons in MainWindow.RIBBON (once)."""
    if any(g[:2] == ("Document", "Links") for g in ribbon):
        return
    for i, (tab, group, items) in enumerate(ribbon):
        extra = RIBBON_ROWS.get((tab, group))
        if not extra:
            continue
        items = list(items)
        if group == "Standards":            # after the Accessibility button
            at = 1
        elif group == "Forms":              # after the other Add buttons
            at = 1 + max(n for n, r in enumerate(items)
                         if isinstance(r, list) and "Add Dropdown" in r)
        else:
            at = len(items)
        ribbon[i] = (tab, group, items[:at] + extra + items[at:])
    for before, new in RIBBON_GROUPS:
        at = next(n for n, g in enumerate(ribbon) if g[:2] == before)
        ribbon.insert(at, new)


class PdfToolsMixin:
    """MainWindow's link, stamp, accessibility and page clean-up
    commands."""

    def __init_subclass__(cls, **kw):
        super().__init_subclass__(**kw)
        if "RIBBON" in cls.__dict__:
            add_to_ribbon(cls.RIBBON)
        own = cls.__dict__.get("set_tool")
        if own and not getattr(own, "_stamp_reset", False):
            def set_tool(self, tool, *a, **k):
                if tool == "add_stamp" and getattr(self, "_view", None):
                    self._view._kept_stamp = None   # choosing Stamp asks again
                return own(self, tool, *a, **k)
            set_tool._stamp_reset = True
            set_tool.__doc__ = own.__doc__
            cls.set_tool = set_tool

    def _snapshot_stamp_button(self, lay):
        from PySide6.QtWidgets import QPushButton
        st = QPushButton("Make a Stamp…")
        st.setToolTip("Keep this area as one of your stamps")
        st.clicked.connect(lambda _c=False: self.stamp_from_snapshot())
        lay.addWidget(st)

    # ---- menus ------------------------------------------------------------------
    def _pdftools_pages_menu(self, p):
        p.addSeparator()
        cl = p.addMenu("Clean Up Pages")
        self._act(cl, "Delete Blank Pages…", None, self.delete_blank_pages)
        self._act(cl, "Trim White Margins…", None, self.trim_white_margins)
        self._act(cl, "Find Duplicate Pages…", None,
                  self.find_duplicate_pages)
        self._act(cl, "Reverse Page Order", None, self.reverse_pages)
        self._act(cl, "Straighten Scanned Pages…", None,
                  self.straighten_scans)

    def _pdftools_document_menu(self, dm):
        dm.addSeparator()
        lk = dm.addMenu("Links")
        self._act(lk, "All Links…", None, self.links_window)
        self._act(lk, "Draw a Link", None,
                  lambda: self.set_tool("add_link"))
        self._act(lk, "Link Words…", None,
                  lambda: self.links_window(start="words"))
        self._act(lk, "Make Web Addresses Clickable", None,
                  self.autolink_web)
        self._act(lk, "Links From QR Codes && Barcodes", None,
                  self.links_from_codes)
        self._act(lk, "Add a QR Code…", None,
                  lambda: self.links_window(start="qr"))
        self._act(lk, "Remove All Web Links…", None,
                  lambda: self.links_window(start="remove"))
        self._act(dm, "Tags, Reading Order && Alt Text…", None,
                  self.tags_window)
        self._act(dm, "Word Count…", None, self.word_count)

    def _pdftools_markup_menu(self, mk):
        self._act(mk, "My Stamps…", None, self.my_stamps, False)

    # ---- shared plumbing -------------------------------------------------------------
    def _pdftools_path(self):
        v = self._view
        return getattr(v, "_path", None) if v else None

    def _pdftools_change(self, fn, message, refresh_view=True):
        """Run a change to the PDF as one undoable step (Undo takes it
        back), refreshing the page view and panels."""
        v = self._view
        if not v or self._collab_blocked("This change"):
            return None
        v.reset_page_cache()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            return self._page_change(fn, message)
        finally:
            QApplication.restoreOverrideCursor()
            v.reset_page_cache()
            if refresh_view:
                v.update()

    def _go_rect(self, page, rect):
        """Show `rect` (page coordinates) on page `page`."""
        self._go_spot(page, float(rect[1]))

    # ---- links -------------------------------------------------------------------
    def compliance_batch(self):
        """Tools > Batch Compliance & Redaction (app/compliance_batch_ui):
        a folder of PDFs redacted, proven, Bates-numbered and stamped."""
        from . import compliance_batch_ui
        return compliance_batch_ui.open_dialog(self)

    def links_window(self, start=None):
        if not self._view:
            return None
        from .pdftools_ui import LinksWindow
        w = getattr(self, "_links_win", None)
        if w is None or w.win is not self:
            w = self._links_win = LinksWindow(self)
        w.refresh()
        w.show()
        w.raise_()
        if start == "words":
            w._words()
        elif start == "qr":
            w._qr()
        elif start == "remove":
            w._remove_web()
        return w

    def add_link_at(self, page, rect):
        """The Link tool: a box was dragged; ask where it goes."""
        v = self._view
        if not v:
            return 0
        from . import pdflinks
        from .pdftools_ui import LinkTargetDialog
        words = pdflinks._words_in(v.doc[page], rect)
        dlg = LinkTargetDialog(self, v.doc.page_count, page, words=words)
        if dlg.exec() != QDialog.Accepted:
            return 0
        got = self._pdftools_change(lambda: pdflinks.add(
            v.doc, page, rect, doc_path=self._pdftools_path(),
            **dlg.result_kw), "Link added")
        w = getattr(self, "_links_win", None)
        if w is not None:
            w.refresh("Link added.")
        return 1 if got is not None else 0

    def autolink_web(self):
        from . import pdflinks
        v = self._view
        if not v:
            return None
        made = self._pdftools_change(lambda: pdflinks.autolink(v.doc),
                                     "Web addresses linked")
        if made is not None:
            self._flash(f"Made {len(made)} web address(es) and email(s) "
                        "clickable" if made else
                        "No new web addresses or emails found")
        return made

    def links_from_codes(self):
        from . import pdflinks
        v = self._view
        if not v:
            return None
        got = self._pdftools_change(lambda: pdflinks.from_codes(v.doc),
                                    "QR codes linked")
        if got is not None:
            self._flash(f"Linked {len(got['linked'])} QR code(s) / "
                        "barcode(s)" if got["linked"] else
                        "No QR codes or barcodes with a web address found")
        return got

    # ---- stamps ------------------------------------------------------------------
    def my_stamps(self):
        from . import stampkit_ui
        stampkit_ui.manage(self)

    def stamp_from_snapshot(self):
        v = self._view
        png = getattr(v, "_snapshot_png", None) if v else None
        if not png:
            self._flash("Take a Snapshot first (Edit > Snapshot, key G).")
            return None
        from . import stampkit_ui
        s = stampkit_ui.stamp_from_png(self, png)
        if s:
            self._flash(f"Saved the stamp \"{s['name']}\" - pick it from "
                        "Markup > Stamp.")
        return s

    # ---- accessibility -------------------------------------------------------------
    def tags_window(self):
        if not self._view:
            return None
        from .pdftools_ui import TagsWindow
        w = TagsWindow(self)
        w.show()
        self._tags_win = w
        return w

    # ---- page clean-up -----------------------------------------------------------------
    def delete_blank_pages(self, ask=True):
        from . import pageclean
        from .pdftools_ui import pages_text
        v = self._view
        if not v or self._collab_blocked("Deleting pages"):
            return None
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            blank = pageclean.blank_pages(v.doc)
        finally:
            QApplication.restoreOverrideCursor()
        if not blank:
            self._flash("No blank pages found")
            return 0
        if len(blank) >= v.doc.page_count:
            QMessageBox.information(self, "Delete Blank Pages",
                                    "Every page looks blank, so nothing "
                                    "was deleted.")
            return 0
        if ask and QMessageBox.question(
                self, "Delete Blank Pages",
                f"Found {len(blank)} blank page(s): {pages_text(blank)}.\n\n"
                "Delete them? (Undo brings them back.)") != QMessageBox.Yes:
            return 0
        return self._pdftools_change(
            lambda: pageclean.delete_pages(v.doc, blank),
            f"Deleted {len(blank)} blank page(s)")

    def straighten_scans(self, all_pages=None, show=True):
        """Pages > Clean Up Pages > Straighten Scanned Pages (Dec 10): turn
        scanned pages that went through the scanner crooked level, as one
        undoable step. Returns scan_straighten's result."""
        from . import scan_straighten
        v = self._view
        if not v or self._collab_blocked("Straightening pages"):
            return None
        try:
            from . import ocr_quality
            ocr_quality._need_opencv()
        except Exception as ex:                          # noqa: BLE001
            QMessageBox.information(self, "Straighten Scanned Pages", str(ex))
            return None
        if all_pages is None:
            pick, ok = QInputDialog.getItem(
                self, "Straighten Scanned Pages",
                "Turn scanned pages that are tilted level (the picture is "
                "turned, not re-made, so nothing gets blurrier).\n"
                "Pages with markups or measurements are left alone.\n\n"
                "Straighten:",
                ["Every scanned page", "This page"], 0, False)
            if not ok:
                return None
            all_pages = pick == "Every scanned page"
        pages = list(range(v.doc.page_count)) if all_pages else [v.page]
        over = max(len(pages) - scan_straighten.LIMIT, 0)
        res = self._pdftools_change(
            lambda: scan_straighten.straighten(v.doc, pages),
            "Straightened scanned pages")
        if res is None:
            return None
        lines = scan_straighten.summary(res)
        if over:
            lines.append(f"Only the first {scan_straighten.LIMIT} pages were "
                         f"looked at ({over} more were not).")
        if res["done"]:
            lines.append("Undo puts them back.")
            self._flash(f"Straightened {len(res['done'])} scanned page(s) · "
                        "Undo puts them back")
        else:
            self._flash("No scanned page needed straightening")
        if show:
            QMessageBox.information(self, "Straighten Scanned Pages",
                                    "\n".join(lines))
        return res

    def trim_white_margins(self, all_pages=None):
        from . import pageclean
        v = self._view
        if not v or self._collab_blocked("Cropping pages"):
            return None
        if all_pages is None:
            pick, ok = QInputDialog.getItem(
                self, "Trim White Margins",
                "Crop away the empty white border around the drawing on:",
                ["This page", "Every page"], 0, False)
            if not ok:
                return None
            all_pages = pick == "Every page"
        pages = list(range(v.doc.page_count)) if all_pages else [v.page]
        done = self._pdftools_change(
            lambda: pageclean.crop_white(v.doc, pages), "Trimmed margins")
        if done is not None:
            self._flash(f"Trimmed the margins of {len(done)} page(s) · "
                        "Undo puts them back" if done else
                        "No white margins to trim")
        return done

    def find_duplicate_pages(self, ask=True):
        from . import pageclean
        from .pdftools_ui import pages_text
        v = self._view
        if not v:
            return None
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            groups = pageclean.duplicates(v.doc)
        finally:
            QApplication.restoreOverrideCursor()
        if not groups:
            QMessageBox.information(self, "Find Duplicate Pages",
                                    "No page appears twice.")
            return []
        lines = [f"Pages {pages_text(g)} are the same" for g in groups[:15]]
        extra = sum(len(g) - 1 for g in groups)
        if not ask:
            return groups
        if QMessageBox.question(
                self, "Find Duplicate Pages",
                "\n".join(lines) + f"\n\nDelete the {extra} extra cop"
                f"{'y' if extra == 1 else 'ies'} (keeping the first of "
                "each)? Undo brings them back.") != QMessageBox.Yes:
            return groups
        drop = [p for g in groups for p in g[1:]]
        self._pdftools_change(lambda: pageclean.delete_pages(v.doc, drop),
                              f"Deleted {len(drop)} duplicate page(s)")
        return groups

    def reverse_pages(self):
        from . import pageclean
        v = self._view
        if not v or self._collab_blocked("Reordering pages"):
            return None
        return self._pdftools_change(lambda: pageclean.reverse(v.doc),
                                     "Page order reversed")

    def word_count(self, show=True):
        from . import pageclean
        v = self._view
        if not v:
            return None
        got = pageclean.word_count(v.doc)
        here = dict(got["pages"]).get(v.page, 0)
        text = (f"Words: {got['words']:,}\n"
                f"Characters: {got['characters']:,} "
                f"({got['characters_no_spaces']:,} without spaces)\n"
                f"Pages: {v.doc.page_count}  ·  this page: {here:,} words")
        if got["no_text"]:
            from .pdftools_ui import pages_text
            text += (f"\n\n{len(got['no_text'])} page(s) have no words "
                     f"(scans?): {pages_text(got['no_text'])[:120]}. "
                     "Document > Make Searchable (OCR) reads them.")
        if show:
            QMessageBox.information(self, "Word Count", text)
        return got


__all__ = ["PdfToolsMixin", "fitz", "os"]
