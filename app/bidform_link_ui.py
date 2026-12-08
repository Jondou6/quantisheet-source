"""Linked bid forms on the desktop (logic: bidform_link.py): the watcher
that fills a linked bid form again every time its spreadsheet is saved,
and Estimate > Linked Bid Forms (fill now, open, unlink)."""
import os
import time

from PySide6.QtCore import QFileSystemWatcher, QObject, QTimer
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QHBoxLayout,
                               QLabel, QMessageBox, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout)

from . import bidform_fill as BF
from . import bidform_link as BL

POLL_MS = 2000
BACKOFF = (5, 10, 20, 40, 60)   # seconds between tries while one keeps failing
RETRY = ("QuantiSheet keeps trying by itself and updates it as soon as it "
         "can; this box closes when it does. (Or use Fill Now in Estimate > "
         "Linked Bid Forms.)")


class BidFormWatcher(QObject):
    """Looks at every linked spreadsheet (a file watcher, and every 2
    seconds for network drives and synced folders); once a save has
    settled, the bid form is filled again and the math checked.
    notify(text, ok) shows the result. A fill that fails (the filled PDF
    open in another program, the spreadsheet half-saved) is tried again
    later and later (BACKOFF), and said once - not again every try - until
    it works or fails some other way."""

    def __init__(self, win=None, notify=None, ai=None, clock=time.monotonic):
        super().__init__(win)
        self.win = win
        self.notify = notify or (lambda text, ok: None)
        self.ai = ai
        self.clock = clock
        self.watch = BL.Watch()
        self.fs = QFileSystemWatcher(self)
        self.fs.fileChanged.connect(lambda _p: self._soon())
        self.fs.directoryChanged.connect(lambda _p: self._soon())
        self.timer = QTimer(self)
        self.timer.setInterval(POLL_MS)
        self.timer.timeout.connect(self.tick)
        self.results = []                  # (link id, text, ok) - newest last
        self._page = None                  # where the reopened PDF was
        self.failing = {}                  # link id -> {text, sig, tries, next}
        self.refresh()

    def refresh(self):
        """Watch the spreadsheets of the links there are now."""
        want = set()
        for link in BL.links():
            want.add(link["sheet"])
            want.add(os.path.dirname(link["sheet"]))
        have = set(self.fs.files()) | set(self.fs.directories())
        gone = [p for p in have if p not in want]
        if gone:
            self.fs.removePaths(gone)
        new = [p for p in want if p not in have and os.path.exists(p)]
        if new:
            self.fs.addPaths(new)
        if want and not self.timer.isActive():
            self.timer.start()
        elif not want:
            self.timer.stop()

    def _soon(self):
        # Excel saves by writing a new file and renaming it: the watcher
        # loses the old one, so look again and re-add it
        QTimer.singleShot(SETTLE_MS, self.tick)
        QTimer.singleShot(50, self.refresh)

    def tick(self):
        now = self.clock()
        done, items = [], []
        for x in BL.links():
            f = self.failing.get(x["id"])
            if not os.path.isfile(x["sheet"]):
                # moved, renamed or deleted: said once (Chief, Dec 7: it
                # was silent), the PDF left alone
                if self._may_try(x, now):
                    done.append(self._missing(x))
                continue
            if f is not None and f.get("missing"):
                # back again: nothing to do if it wasn't changed meanwhile
                self.failing.pop(x["id"], None)
                if BL.changed(x) is None:
                    done.append(self._tell(x, (
                        f"{os.path.basename(x['sheet'])} is back; "
                        f"{os.path.basename(x['out'])} is already up to "
                        "date with it."), True))
                    continue
            if self._may_try(x, now):
                items.append(x)
        for link in self.watch.poll(now, items):
            done.append(self.fill(link))
        return done

    def _missing(self, link):
        text = (f"The linked spreadsheet isn't there any more: "
                f"{link['sheet']}\nIt may have been moved, renamed or "
                f"deleted. {os.path.basename(link['out'])} is left as it "
                "was. Put the spreadsheet back, or link the bid form to its "
                "new place from Estimate > Fill Bid Form from Excel.")
        out = self._trouble(link, text, (
            "QuantiSheet keeps looking for it, and once it's back fills the "
            "bid form again if it changed; this box closes then."))
        self.failing[link["id"]]["missing"] = True
        return out

    def _may_try(self, link, now):
        """Not failing, its wait is over, or the spreadsheet was saved
        again since it failed."""
        f = self.failing.get(link["id"])
        if f is None or now >= f["next"]:
            return True
        sig = BL.changed(link)
        return sig is not None and sig != f["sig"]

    def _failed(self, link, text):
        """Note a failure; True when it's new (say it), False when it's the
        same one again (stay quiet)."""
        f = self.failing.get(link["id"])
        same = f is not None and f["text"] == text
        tries = f["tries"] + 1 if same else 1
        wait = BACKOFF[min(tries, len(BACKOFF)) - 1]
        self.failing[link["id"]] = {"text": text, "sig": BL.changed(link),
                                    "tries": tries,
                                    "next": self.clock() + wait}
        return not same

    def fill(self, link):
        """Fill one link now; returns (text, ok)."""
        reopen = self._let_go(link["out"])
        if reopen is False:
            return self._trouble(link, (
                f"{os.path.basename(link['out'])} has unsaved changes in "
                "QuantiSheet, so it wasn't updated. Save or close it there."))
        try:
            res = BL.refill(link, ai=self.ai)
        except BF.FillError as e:
            return self._trouble(link, str(e))
        except Exception as e:                            # noqa: BLE001
            return self._trouble(link, f"{os.path.basename(link['out'])} "
                                 f"couldn't be updated: {e}")
        finally:
            if reopen:
                self.win.open_path(link["out"])
                if self._page is not None and hasattr(self.win, "_go_page"):
                    self.win._go_page(self._page)
                self._page = None
        BL.update(link)
        self.failing.pop(link["id"], None)
        return self._tell(link, res["message"], res["check"]["ok"])

    def _trouble(self, link, text, retry=RETRY):
        """A fill that didn't happen: said once, tried again later."""
        text = f"{text}\n\n{retry}"
        if self._failed(link, text):
            return self._tell(link, text, False)
        return text, False

    def _tell(self, link, text, ok):
        self.results.append((link["id"], text, ok))
        del self.results[:-50]
        self.notify(text, ok)
        return text, ok

    def _let_go(self, path):
        """The filled PDF open in a QuantiSheet tab is closed first (the
        file can't be replaced while it's open on Windows) and opened again
        after: True. Unsaved changes in it: False. Not open: None."""
        win = self.win
        tabs = getattr(win, "tabs", None)
        if tabs is None:
            return None
        for i in range(tabs.count()):
            t = tabs.widget(i)
            p = getattr(t, "path", None)
            if p and os.path.normcase(os.path.abspath(p)) == \
                    os.path.normcase(os.path.abspath(path)):
                if getattr(t.view, "dirty", False):
                    return False
                self._page = getattr(t.view, "page", 0) or 0   # 0 = page 1
                win.close_tab(i)
                return True
        return None


SETTLE_MS = int(BL.SETTLE * 1000) + 300


def start(win):
    """The window's one watcher (made the first time)."""
    w = getattr(win, "_bidform_watcher", None)
    if w is None:
        def notify(text, ok):
            box = getattr(win, "_bidform_box", None)
            if ok:
                if box is not None:            # the trouble is over
                    box.close()
                    win._bidform_box = None
                # after the filled PDF has opened again (its own hints
                # would replace the note)
                win._flash(text, 15000)
                QTimer.singleShot(1200, lambda: win._flash(text, 15000))
                return
            if box is None or not box.isVisible():
                # one notice, not one per try: a new trouble replaces
                # the text in the same window
                box = QMessageBox(QMessageBox.Warning, "Linked Bid Form",
                                  text, QMessageBox.Ok, win)
                box.setModal(False)
                win._bidform_box = box
            box.setText(text)
            box.show()
        w = BidFormWatcher(win, notify, ai=BF.local_ai())
        win._bidform_watcher = w
    return w


class LinkedBidForms(QDialog):
    """Estimate > Linked Bid Forms: each bid form kept up to date from its
    spreadsheet, when it was last filled and how the math came out."""
    COLS = ("Filled bid form", "Spreadsheet", "Last filled", "Total",
            "Math")

    def __init__(self, parent=None, watcher=None, open_result=None):
        super().__init__(parent)
        self.setWindowTitle("Linked Bid Forms")
        self.resize(1200, 360)
        self.watcher = watcher
        self.open_result = open_result
        lay = QVBoxLayout(self)
        note = QLabel("These bid forms are filled again, and their math "
                      "checked, every time their spreadsheet is saved - "
                      "while QuantiSheet is open. Link one from Estimate > "
                      "Fill Bid Form from Excel.")
        note.setWordWrap(True)
        lay.addWidget(note)
        self.table = QTableWidget(0, len(self.COLS))
        self.table.setHorizontalHeaderLabels(self.COLS)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.horizontalHeader().setStretchLastSection(True)
        lay.addWidget(self.table, 1)
        self.msg = QLabel("")
        self.msg.setWordWrap(True)
        lay.addWidget(self.msg)
        row = QHBoxLayout()
        for text, fn in (("Fill Now", self.fill_now), ("Open PDF",
                                                       self.open_pdf),
                         ("Unlink", self.unlink)):
            b = QPushButton(text)
            b.clicked.connect(lambda _c=False, f=fn: f())
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.load()

    def load(self):
        self.items = BL.links()
        self.table.setRowCount(len(self.items))
        for r, x in enumerate(self.items):
            last = x.get("last") or {}
            ok = last.get("ok")
            vals = (os.path.basename(x["out"]), os.path.basename(x["sheet"]),
                    (last.get("when") or "").replace("T", " "),
                    ((("Base bid " if last.get("total_words") == "base bid"
                       else "") + BF.money(BF.num(last.get("total"))))
                     if last.get("total") else ""), "OK" if ok else ("CHECK" if ok is False else ""))
            trouble = (self.watcher.failing.get(x["id"])
                       if self.watcher is not None else None)
            if not os.path.isfile(x["sheet"]):
                trouble = trouble or {"text": f"Not found: {x['sheet']}"}
                vals = vals[:4] + ("SPREADSHEET NOT FOUND",)
            elif trouble:
                vals = vals[:4] + ("NOT UPDATED - trying again",)
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                it.setToolTip(x["out"] if c == 0 else x["sheet"] if c == 1
                              else trouble["text"] if trouble and c == 4
                              else "\n".join(last.get("problems") or []))
                self.table.setItem(r, c, it)
        self.table.resizeColumnsToContents()
        if self.items and self.table.currentRow() < 0:
            self.table.selectRow(0)

    def _pick(self):
        r = self.table.currentRow()
        if 0 <= r < len(self.items):
            return self.items[r]
        self.msg.setText("Pick a bid form in the list first.")
        return None

    def fill_now(self):
        link = self._pick()
        if not link:
            return None
        if self.watcher is not None:
            text, _ok = self.watcher.fill(link)
        else:
            try:
                res = BL.refill(link)
                BL.update(link)
                text = res["message"]
            except BF.FillError as e:
                text = str(e)
        self.msg.setText(text)
        self.load()
        return text

    def open_pdf(self):
        link = self._pick()
        if link and self.open_result:
            self.open_result(link["out"])
        return link

    def unlink(self):
        link = self._pick()
        if not link:
            return False
        BL.remove(link["id"])
        if self.watcher is not None:
            self.watcher.refresh()
        self.msg.setText(f"{os.path.basename(link['out'])} is no longer kept "
                         "up to date (the file itself is kept).")
        self.load()
        return True
