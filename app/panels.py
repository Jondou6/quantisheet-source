"""Side panels: page thumbnails, takeoff quantities, and the search bar."""

import fitz
from PySide6.QtCore import QPoint, Qt, QSize, QTimer, Signal
from PySide6.QtGui import QIcon, QImage, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QListView, QListWidget, QListWidgetItem, QMenu, QPushButton,
    QTableWidget, QTableWidgetItem, QToolButton, QVBoxLayout, QWidget,
    QCheckBox
)

from . import safecell
from . import annotate, takeoff
from .dmoney import c2 as _c2

THUMB_W = 120


def _std_short(doc):
    from . import measure_standards as ms
    st = ms.get(doc)
    return next((x["short"] for x in ms.STANDARDS if x["id"] == st), st)


def page_pixmap(page, width):
    zoom = width / max(1, page.rect.width)
    pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
    img = QImage(pix.samples, pix.width, pix.height, pix.stride,
                 QImage.Format_RGB888).copy()
    return QPixmap.fromImage(img)


def with_markups(pg, base, z):
    """`base` (a sheet's drawing at zoom `z`, no markups) with the page's
    markups and form fields drawn on a copy (as PdfView._with_markups)."""
    mu = fitz.mupdf
    out = fitz.Pixmap(base, 0)
    dev = mu.fz_new_draw_device(mu.FzMatrix(), out.this)
    try:
        ctm = mu.FzMatrix(z, 0, 0, z, 0, 0)
        fzpage = pg.this if isinstance(pg.this, mu.FzPage) else \
            mu.FzPage(pg.this)
        mu.fz_run_page_annots(fzpage, dev, ctm, mu.FzCookie())
        mu.fz_run_page_widgets(fzpage, dev, ctm, mu.FzCookie())
    finally:
        mu.fz_close_device(dev)
    return out


_lists = []                      # ThumbLists alive (weak references)


def page_drawn(doc, page, qpixmap):
    """A sheet the viewer drew (on screen or ahead): its thumbnail is that
    picture made small, so no thumbnail panel draws it again."""
    import weakref
    for ref in list(_lists):
        t = ref()
        if t is None:
            _lists.remove(ref)
            continue
        try:
            t.take_picture(doc, page, qpixmap)
        except RuntimeError:                  # the panel is gone
            _lists.remove(ref)
    del weakref


_busy_until = [0.0]


def mark_busy(seconds=0.35):
    """The user is drawing, dragging or scrolling: background work
    (thumbnails) waits so it doesn't make the pointer stutter."""
    import time
    _busy_until[0] = time.monotonic() + seconds


class ThumbList(QListWidget):
    """Page thumbnails. Click to go to a page, drag to reorder, right-click
    for page actions. Thumbnails render a few at a time so big documents
    open quickly."""

    page_clicked = Signal(int)
    page_moved = Signal(int, int)        # from index, to index
    pages_moved = Signal(list)           # new order: old page numbers
    action = Signal(str, list)           # page action name, page indexes
    files_dropped = Signal(list, int)    # PDFs dropped in, before this page

    def __init__(self):
        super().__init__()
        self.doc = None
        self.setViewMode(QListView.IconMode)
        self.setFlow(QListView.TopToBottom)
        self.setWrapping(False)
        self.setResizeMode(QListView.Adjust)
        self.setIconSize(QSize(THUMB_W, int(THUMB_W * 1.4)))
        self.setSpacing(6)
        from . import pagedrag           # drags reorder (Nov 30)
        pagedrag.setup(self)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setMinimumWidth(THUMB_W + 40)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)
        self.itemClicked.connect(lambda it: self.page_clicked.emit(self.row(it)))
        self.model().rowsMoved.connect(self._moved)
        import weakref
        _lists.append(weakref.ref(self))
        self._pending = []
        self._flying = {}            # page -> request to the drawing process
        self._here = set()           # pages the process couldn't draw
        self._timer = QTimer(self)
        self._timer.setInterval(0)
        self._timer.timeout.connect(self._render_some)
        self.verticalScrollBar().valueChanged.connect(self._wake)
        self._quiet = False

    def set_doc(self, doc, current=0):
        self._quiet = True
        self.doc = doc
        self.clear()
        blank = QPixmap(THUMB_W, int(THUMB_W * 1.3))
        blank.fill(Qt.white)
        for i in range(doc.page_count):
            it = QListWidgetItem(QIcon(blank), str(i + 1))
            it.setTextAlignment(Qt.AlignHCenter)
            self.addItem(it)
        self._pending = list(range(doc.page_count))
        self._forget_flying()
        self._timer.start()
        self._quiet = False
        self.set_current(current)

    def _name(self, i):
        """The sheet number under the thumbnail, beside the page number
        (Dec 16, a buyer's test: thumbnails had no sheet names)."""
        try:
            from .overlay import sheet_number
            name = sheet_number(self.doc[i])
        except Exception:                                 # noqa: BLE001
            name = ""
        if name and i < self.count():
            self.item(i).setText(f"{i + 1}  {name}")

    def _visible_rows(self):
        vp = self.viewport().rect()
        # probe down the middle: the thumbnails are centred, and a point
        # at the left edge (or in the gap between two) hits no row
        cx = vp.center().x()
        first = last = -1
        for y in range(vp.top() + 2, vp.bottom(), 6):
            first = self.indexAt(QPoint(cx, y)).row()
            if first >= 0:
                break
        for y in range(vp.bottom() - 2, vp.top(), -6):
            last = self.indexAt(QPoint(cx, y)).row()
            if last >= 0:
                break
        if first < 0:
            return set()
        last = last if last >= 0 else min(self.count() - 1, first + 8)
        return set(range(max(0, first - 1), min(self.count(), last + 2)))

    # rows past the bottom of the panel drawn ahead, so a short scroll
    # finds them ready
    AHEAD = 6

    def _wanted(self):
        """Pending rows worth drawing now: the ones on screen, then a few
        just past it. The rest wait until scrolled to (Dec 5): drawing all
        1,000 thumbnails of a big set kept a quarter of a core busy for a
        minute after opening, on the window's own thread."""
        if not self.isVisible():
            return []                     # the panel is closed: nothing
        vis = self._visible_rows()
        if not vis:
            # not laid out yet: the current sheet and the next few
            cur = max(0, self.currentRow())
            vis = set(range(max(0, cur - 1),
                            min(self.count(), cur + 1 + self.AHEAD)))
        lo, hi = min(vis), max(vis) + self.AHEAD
        on = [i for i in self._pending if i in vis]
        near = [i for i in self._pending if lo <= i <= hi and i not in vis]
        return on + sorted(near)

    def _render_some(self):
        """One thumbnail per tick, the ones on screen first, and none while
        the user is busy on the page."""
        import time
        if time.monotonic() < _busy_until[0]:
            self._timer.start(120)
            return
        if not self._pending or self.doc is None:
            self._timer.stop()
            return
        want = self._wanted()
        if not want:
            self._timer.stop()            # scrolling or resizing wakes it
            return
        flying = self._flying
        for i in want:
            if len(flying) >= self.IN_FLIGHT:
                return                    # a reply starts the timer again
            if i in flying:
                continue
            self._pending.remove(i)
            if i >= self.count() or i >= self.doc.page_count:
                continue
            if i not in self._here and self._ask_process(i):
                continue
            # no drawing process, or the sheet changed since it was saved
            self._here.discard(i)
            self.item(i).setIcon(QIcon(page_pixmap(self.doc[i], THUMB_W)))
            self._name(i)
            break
        self._timer.start(10 if len(want) > 1 else 40)

    # Dec 5: thumbnails come from the drawing process. Drawn here, the 7 or
    # so that scroll into view after each jump kept the window busy for
    # ~300 ms on a 1,000-sheet set
    IN_FLIGHT = 2

    def _ask_process(self, i):
        import os
        doc = self.doc
        path = getattr(doc, "name", "") or ""
        if not path or not os.path.isfile(path):
            return False
        try:
            from . import render_worker
            if not render_worker.ENABLED:
                return False
            w = render_worker.get()
            if not w.start():
                return False
            pg = doc[i]
            # unchanged since opened or saved: the file is the page (the
            # sig reads every content stream, ~2 ms a sheet)
            sig = render_worker.page_sig(doc, i) if \
                getattr(doc, "is_dirty", True) else ()
            zoom = THUMB_W / max(1, pg.rect.width)
            rid = w._ask(("thumb", None, i, zoom, sig, path),
                         lambda m, i=i, d=doc, z=zoom:
                             self._thumb_reply(m, i, d, z))
        except Exception:                                 # noqa: BLE001
            return False
        if rid is None:
            return False
        self._flying[i] = rid
        return True

    def _thumb_reply(self, msg, i, doc, zoom):
        try:
            self._flying.pop(i, None)
        except RuntimeError:              # the panel is gone
            return
        if doc is not self.doc or getattr(doc, "is_closed", False):
            return
        ok = msg is not None and msg[0] == "img" and msg[5] and \
            msg[7] == msg[5] * 3
        # (a sheet that differs from the file comes back empty: the
        # process compares the sig it was given)
        if not ok:
            self._here.add(i)             # draw this one here
            if i not in self._pending:
                self._pending.insert(0, i)
            self._wake()
            return
        try:
            base = fitz.Pixmap(fitz.csRGB, msg[5], msg[6], msg[8], 0)
            base.set_origin(msg[3], msg[4])
            pix = with_markups(doc[i], base, zoom)
            img = QImage(pix.samples, pix.width, pix.height, pix.stride,
                         QImage.Format_RGB888).copy()
            if i < self.count():
                self.item(i).setIcon(QIcon(QPixmap.fromImage(img)))
                self._name(i)
        except Exception:                                 # noqa: BLE001
            self._here.add(i)
            if i not in self._pending:
                self._pending.insert(0, i)
        self._wake()

    def take_picture(self, doc, page, qpixmap):
        if doc is not self.doc or page not in self._pending or \
                page >= self.count() or qpixmap is None or qpixmap.isNull():
            return
        self._pending.remove(page)
        small = qpixmap.scaledToWidth(THUMB_W, Qt.SmoothTransformation)
        small.setDevicePixelRatio(1.0)
        self.item(page).setIcon(QIcon(small))

    def _forget_flying(self):
        flying, self._flying = self._flying, {}
        self._here = set()
        if flying:
            try:
                from . import render_worker
                if render_worker._worker is not None:
                    render_worker._worker.forget_many(list(flying.values()))
            except Exception:                             # noqa: BLE001
                pass

    def _wake(self, *_):
        if self._pending and self.doc is not None and \
                not self._timer.isActive():
            self._timer.start(30)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._wake()

    def showEvent(self, e):
        super().showEvent(e)
        self._wake()

    def refresh_page(self, i):
        if self.doc is not None and 0 <= i < min(self.count(),
                                                 self.doc.page_count):
            if i not in self._pending:
                self._pending.insert(0, i)
            self._timer.start()

    def set_current(self, i):
        if 0 <= i < self.count():
            self._quiet = True
            self.setCurrentRow(i)
            self.scrollToItem(self.item(i))
            self._quiet = False

    def selected_pages(self):
        rows = sorted(self.row(it) for it in self.selectedItems())
        return rows or ([self.currentRow()] if self.currentRow() >= 0 else [])

    # ---- drag a PDF in, drag a page out (Nov 4, fewer clicks) ---------------
    @staticmethod
    def _pdf_urls(md):
        return [u.toLocalFile() for u in md.urls() if u.isLocalFile() and
                u.toLocalFile().lower().endswith(".pdf")] if md.hasUrls() \
            else []

    def drop_row(self, pos):
        """The page a drop at `pos` goes before (count = at the end)."""
        it = self.itemAt(pos)
        if it is None:
            return self.count()
        r = self.visualItemRect(it)
        row = self.row(it)
        return row + 1 if pos.y() > r.center().y() else row

    def startDrag(self, actions):                         # noqa: N802
        from . import pagedrag
        pagedrag.start_drag(self)
        # (a second startDrag further down used to replace this one - Nov
        # 30; its safety net is kept: the list never ends up short of rows)
        if self.doc is not None and self.count() != self.doc.page_count:
            self.set_doc(self.doc, max(0, self.currentRow()))

    def dragEnterEvent(self, e):
        from . import pagedrag
        if pagedrag.is_own_drag(self, e):
            e.setDropAction(Qt.MoveAction)
            e.accept()
            return
        if self._pdf_urls(e.mimeData()):
            e.setDropAction(Qt.CopyAction)
            e.accept()
            return
        e.ignore()

    def dragMoveEvent(self, e):
        from . import pagedrag
        if pagedrag.is_own_drag(self, e):
            super().dragMoveEvent(e)                 # draws the drop line
            e.setDropAction(Qt.MoveAction)
            e.accept()
            return
        if self._pdf_urls(e.mimeData()):
            e.setDropAction(Qt.CopyAction)
            e.accept()
            return
        e.ignore()

    def dropEvent(self, e):
        from . import pagedrag
        if pagedrag.is_own_drag(self, e):
            to = pagedrag.target_row(self, e.position().toPoint())
            e.setDropAction(Qt.MoveAction)
            e.accept()
            self.move_rows(self.selected_pages(), to)
            return
        paths = self._pdf_urls(e.mimeData())
        if paths:
            e.setDropAction(Qt.CopyAction)
            e.accept()
            self.files_dropped.emit(paths, self.drop_row(
                e.position().toPoint()))
            return
        e.ignore()

    def move_rows(self, rows, to):
        """Dragged pages `rows` go before row `to`: says so with
        page_moved (one page) or pages_moved (several). The window moves
        the pages and redraws this list."""
        from . import pagedrag
        n = self.count()
        order = pagedrag.new_order(n, rows, to)
        if order == list(range(n)):
            return False
        if len(set(rows)) == 1:
            frm = rows[0]
            self.page_moved.emit(frm, order.index(frm))
        else:
            self.pages_moved.emit(order)
        return True

    def mimeData(self, items):
        """Dragging pages also carries them as a PDF file, so dropping
        them in File Explorer (or an email) extracts them."""
        md = super().mimeData(items)
        try:
            from PySide6.QtCore import QUrl
            path = self.drag_out_file(sorted(self.row(i) for i in items))
            if path:
                md.setUrls([QUrl.fromLocalFile(path)])
        except Exception:                                 # noqa: BLE001
            pass
        return md

    def drag_out_file(self, rows):
        import os
        import tempfile
        from . import pagetools
        if self.doc is None or not rows or len(rows) > 50:
            return None
        base = os.path.splitext(os.path.basename(self.doc.name or
                                                 "document"))[0] or "pages"
        pages = (f"page {rows[0] + 1}" if len(rows) == 1 else
                 f"pages {rows[0] + 1}-{rows[-1] + 1}" if rows[-1] - rows[0]
                 == len(rows) - 1 else f"{len(rows)} pages")
        out = os.path.join(tempfile.mkdtemp(prefix="qs-pages-"),
                           f"{base} - {pages}.pdf")
        pagetools.extract(self.doc, rows, out)
        return out

    def _moved(self, _parent, start, end, _dest, row):
        # (Qt moving rows itself; drags are handled in dropEvent now)
        if self._quiet:
            return
        to = row if row < start else row - 1
        if to != start:
            self.page_moved.emit(start, to)

    def _menu(self, pos):
        pages = self.selected_pages()
        if not pages:
            return
        n = len(pages)
        label = f"{n} pages" if n > 1 else f"page {pages[0] + 1}"
        m = QMenu(self)
        for text, name in (("Rotate Right", "rotate_right"),
                           ("Rotate Left", "rotate_left"),
                           (None, None),
                           ("Insert Blank Page After", "insert_blank"),
                           ("Insert Pages From PDF…", "insert_pdf"),
                           (None, None),
                           (f"Extract {label}…", "extract"),
                           (f"Delete {label}", "delete")):
            if text is None:
                m.addSeparator()
            else:
                m.addAction(text, lambda name=name: self.action.emit(name, pages))
        m.exec(self.mapToGlobal(pos))


class QuantitiesPanel(QWidget):
    """Every takeoff measurement in the document, with totals and export."""

    go_to = Signal(int, object)          # page, annotation ref

    def __init__(self):
        super().__init__()
        self.doc = None
        self.items = []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(
            ["Page", "Type", "Name", "Quantity", "Unit"])
        self.table.horizontalHeader().setSectionResizeMode(
            2, QHeaderView.Stretch)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.cellDoubleClicked.connect(self._open)
        lay.addWidget(self.table)
        self.totals = QLabel("")
        self.totals.setWordWrap(True)
        lay.addWidget(self.totals)
        row = QHBoxLayout()
        self.only_page = QCheckBox("This page only")
        self.only_page.toggled.connect(lambda _: self.refresh())
        export = QPushButton("Export CSV…")
        export.clicked.connect(self._export_dialog)
        row.addWidget(self.only_page)
        row.addStretch()
        row.addWidget(export)
        lay.addLayout(row)
        self.current_page = 0

    def set_doc(self, doc):
        self.doc = doc
        self.refresh()

    def refresh(self):
        if self.doc is None:
            return
        items = annotate.totals_items(self.doc)
        if self.only_page.isChecked():
            items = [i for i in items if i["page"] == self.current_page]
        self.items = items
        self.table.setRowCount(0)
        for it in items:
            r = self.table.rowCount()
            self.table.insertRow(r)
            name = it["group"] or (it["type"].title() if it["type"] in
                                   ("area", "length", "count")
                                   else it["label"])
            if it.get("cutouts"):
                n = it["cutouts"]
                name += (f"  ({_c2(it['gross']):,.2f} gross, less {n} "
                         f"cutout{'s' if n > 1 else ''})")
            if it.get("voids_kept"):          # gap 31: the job's standard
                k = it["voids_kept"]
                name += (f"  ({k} small void{'s' if k > 1 else ''} left "
                         f"in by {_std_short(self.doc)})")
            if it.get("segments", 0) > 1:     # a run with bends
                name += (f"  ({it['segments']} segments, "
                         f"{it['corners']} corners)")
            value = f"{_c2(it['value']):,.2f}" if it["type"] != "count" else "1"
            for col, text in enumerate((str(it["page"] + 1),
                                        it["type"].title(), name, value,
                                        it["unit"])):
                cell = QTableWidgetItem(text)
                if col in (0, 3):
                    cell.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.table.setItem(r, col, cell)
        from . import buyqty
        try:
            buys = buyqty.summary(self.doc, self.summary())
        except Exception:                                 # noqa: BLE001
            buys = {}
        lines = [(f"{k[1].title()} {k[0] or ''}: {_c2(v):,.2f} {k[2]}" +
                  (f" - buy {buys[k[0]][0]:,} {buys[k[0]][1]}"
                   if k[0] in buys else "")).replace("  ", " ")
                 for k, v in sorted(self.summary().items())]
        self.totals.setText("<b>Totals</b><br>" + "<br>".join(lines)
                            if lines else "No measurements yet.")

    def summary(self):
        """{(name, type, unit): total}"""
        out = {}
        for it in self.items:
            key = (it["group"], it["type"], it["unit"])
            out[key] = out.get(key, 0) + it["value"]
        return out

    def _open(self, row, _col):
        if 0 <= row < len(self.items):
            it = self.items[row]
            self.go_to.emit(it["page"], it["ref"])

    def _export_dialog(self):
        from PySide6.QtWidgets import QFileDialog
        import os
        from .reportname import report_file_name
        proj = os.path.splitext(os.path.basename(
            getattr(self.doc, "name", "") or ""))[0]
        from . import settings
        # the folder last exported to, else the drawing's (Dec 5: it
        # started somewhere else every time)
        folder = settings.get("last_export_dir") or os.path.dirname(
            getattr(self.doc, "name", "") or "")
        name = report_file_name("Quantities", proj, ext=".csv")
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Quantities",
            os.path.join(folder, name) if folder and os.path.isdir(folder)
            else name, "CSV (*.csv)")
        if path:
            settings.set("last_export_dir", os.path.dirname(path))
            self.export(path)

    def export(self, path):
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = safecell.writer(f)
            w.writerow(["Page", "Type", "Name", "Quantity", "Unit", "Label"])
            for it in self.items:
                w.writerow([it["page"] + 1, it["type"], it["group"],
                            round(it["value"], 4), it["unit"], it["label"]])
            w.writerow([])
            w.writerow(["Totals"])
            for (name, mtype, unit), v in sorted(self.summary().items()):
                w.writerow(["", mtype, name, round(v, 4), unit])
        return path


class SearchBar(QWidget):
    """Find text: Enter for next, Shift+Enter for previous, Esc to close.
    Every hit is listed under the bar with its sheet number and title
    (Dec 5); click one to go to it."""

    show_hit = Signal(int, object, list)     # page, current rect, page hits
    closed = Signal()

    def __init__(self):
        super().__init__()
        self.doc = None
        self.path = None             # the file on disk, for the processes
        self.label_for = None        # page -> 'A-101 - FLOOR PLAN' or ''
        self.hits = []               # (page, screen rect)
        self.index = -1
        self._info = {}              # (page, rect tuple) -> text around it
        self._labels = {}            # page -> sheet number - title
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        row = QWidget()
        lay = QHBoxLayout(row)
        lay.setContentsMargins(6, 2, 6, 2)
        outer.addWidget(row)
        lay.addWidget(QLabel("Find:"))
        self.edit = QLineEdit()
        self.edit.setPlaceholderText("Search the document")
        self.edit.setClearButtonEnabled(True)
        self.edit.returnPressed.connect(self._enter)
        self.edit.textChanged.connect(lambda _: self._mark_stale())
        lay.addWidget(self.edit, 1)
        self.case = QCheckBox("Match case")
        self.case.toggled.connect(lambda _: self._mark_stale())
        lay.addWidget(self.case)
        for text, step in (("▲", -1), ("▼", 1)):
            b = QToolButton()
            b.setText(text)
            b.clicked.connect(lambda _=False, s=step: self.step(s))
            lay.addWidget(b)
        self.count = QLabel("")
        self.count.setMinimumWidth(80)
        lay.addWidget(self.count)
        self.list_btn = QToolButton()
        self.list_btn.setText("List")
        self.list_btn.setCheckable(True)
        self.list_btn.setChecked(True)
        self.list_btn.setToolTip("Show every match with its sheet")
        self.list_btn.toggled.connect(self._list_toggled)
        lay.addWidget(self.list_btn)
        close = QToolButton()
        close.setText("✕")
        close.clicked.connect(self.close_bar)
        lay.addWidget(close)
        self.results = QListWidget()
        self.results.setMaximumHeight(170)
        self.results.setUniformItemSizes(True)
        self.results.itemActivated.connect(self._picked)
        self.results.itemClicked.connect(self._picked)
        self.results.hide()
        outer.addWidget(self.results)
        self._stale = True
        # big sets are searched a few sheets at a time, so the window keeps
        # answering (Find on the 309-sheet plant set froze it for 10 s)
        self._job = None
        self._pending = None
        self._proc = None            # render_worker.Search, when used
        from PySide6.QtCore import QTimer
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._tick)

    ASYNC_PAGES = 30          # bigger documents are searched in the background
    SLICE = 0.03              # seconds of searching between screen updates
    LIST_MAX = 5000           # rows in the results list at most

    def _mark_stale(self):
        self._stale = True
        self._cancel()

    def _cancel(self):
        self._job = None
        self._pending = None
        self._timer.stop()
        if self._proc is not None:
            self._proc.cancel()
            self._proc = None

    def searching(self):
        return self._job is not None

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.close_bar()
        else:
            super().keyPressEvent(e)

    def open_bar(self, doc, path=None, label_for=None):
        if doc is not self.doc:
            self._cancel()
        self.doc = doc
        self.path = path
        self.label_for = label_for
        self._stale = True
        self.show()
        self.edit.setFocus()
        self.edit.selectAll()

    def close_bar(self):
        self._cancel()
        self.hide()
        self.hits, self.index = [], -1
        self._clear_list()
        self.closed.emit()

    def _enter(self):
        from PySide6.QtWidgets import QApplication
        back = QApplication.keyboardModifiers() & Qt.ShiftModifier
        self.step(-1 if back else 1)

    FLAGS = fitz.TEXT_PRESERVE_LIGATURES | fitz.TEXT_PRESERVE_WHITESPACE \
        | fitz.TEXT_DEHYPHENATE

    def _page_hits(self, pno, term, case):
        page = self.doc[pno]
        out = []
        for r in page.search_for(term, flags=self.FLAGS):
            if case:
                found = page.get_textbox(r + (-1, -1, 1, 1))
                if term not in found:
                    continue
            out.append((pno, r))
        return out

    # ---- the results list ----------------------------------------------------
    def _clear_list(self):
        self._info, self._labels = {}, {}
        self.results.clear()
        self.results.hide()

    def _list_toggled(self, on):
        self.results.setVisible(bool(on) and self.results.count() > 0)

    def _label(self, pno):
        lab = self._labels.get(pno)
        if lab is None:
            lab = ""
            if self.label_for is not None:
                try:
                    lab = self.label_for(pno) or ""
                except Exception:                         # noqa: BLE001
                    lab = ""
            self._labels[pno] = lab
        return lab

    def _row_text(self, pno, r):
        lab = self._label(pno)
        where = f"{lab}  (p. {pno + 1})" if lab else f"Page {pno + 1}"
        info = self._info.get((pno, tuple(r)))
        if info is None and self.doc is not None:
            try:
                from .render_proc import snippet
                info = snippet(self.doc[pno], fitz.Rect(r))
            except Exception:                             # noqa: BLE001
                info = ""
            self._info[(pno, tuple(r))] = info
        return f"{where}  —  {info}" if info else where

    def _add(self, new):
        """Put hits [(page, rect)] in page order, in the list too."""
        import bisect
        for h in sorted(new, key=lambda h: h[0]):
            at = bisect.bisect_right([x[0] for x in self.hits], h[0]) \
                if self.hits and self.hits[-1][0] > h[0] else len(self.hits)
            self.hits.insert(at, h)
            if self.index >= 0 and at <= self.index:
                self.index += 1
            if self.results.count() < self.LIST_MAX:
                it = QListWidgetItem(self._row_text(*h))
                it.setData(Qt.UserRole, h)
                self.results.insertItem(min(at, self.results.count()), it)
        if self.results.count() and self.list_btn.isChecked():
            self.results.show()

    def _picked(self, it):
        h = it.data(Qt.UserRole)
        if h is None:
            return
        try:
            i = self.hits.index(h)
        except ValueError:
            return
        self.index = i - 1
        self._show(1)

    # ---- searching ------------------------------------------------------------
    def run(self):
        """Search the whole document now (and wait for it)."""
        self._cancel()
        term = self.edit.text()
        self.hits, self.index = [], -1
        self._clear_list()
        self._stale = False
        if not term or self.doc is None:
            self.count.setText("")
            return
        case = self.case.isChecked()
        found = []
        for pno in range(self.doc.page_count):
            found.extend(self._page_hits(pno, term, case))
        self._add(found)
        self.count.setText("No matches" if not self.hits else "")

    def _start(self, direction):
        """Search a big document in the background; the first match shows
        as soon as it's found."""
        self._cancel()
        self.hits, self.index = [], -1
        self._clear_list()
        self._stale = False
        term, case = self.edit.text(), self.case.isChecked()
        self._job = {"term": term, "case": case, "pages": [],
                     "next": 0, "doc": self.doc, "total":
                     self.doc.page_count, "done": 0, "proc": False,
                     "searched": set()}
        self._pending = direction
        self.count.setText("Searching…")
        if self._start_in_processes(term, case):
            return
        self._job["pages"] = list(range(self.doc.page_count))
        self._timer.start(0)

    def _start_in_processes(self, term, case):
        """Dec 5: the drawing processes search the file on disk together
        (the window alone took 5.7 s and more for one word
        on 1,000 sheets, a slice at a time). Sheets changed since the
        last save are searched here."""
        if not self.path or self.doc is None:
            return False
        try:
            import os
            from . import render_worker
            if not render_worker.ENABLED or not os.path.isfile(self.path):
                return False
            doc = self.doc
            sigs = None
            if getattr(doc, "is_dirty", False):
                sigs = {}
                for p in range(doc.page_count):
                    try:
                        sigs[p] = render_worker.page_sig(doc, p)
                    except Exception:                     # noqa: BLE001
                        sigs[p] = None
            job = render_worker.Search(
                self.path, range(doc.page_count), term, case, sigs,
                self._proc_found, self._proc_done)
            if not job.start():
                return False
        except Exception:                                 # noqa: BLE001
            return False
        self._proc = job
        self._job["proc"] = True
        return True

    def _proc_found(self, hits, labels, stale, pages=()):
        job = self._job
        if job is None or job["doc"] is not self.doc:
            return
        gone = set(stale)
        job["searched"].update(p for p in pages if p not in gone)
        for p, lab in labels.items():
            self._labels[p] = lab
        new = []
        for h in hits:
            pno, r = h[0], fitz.Rect(h[1])
            if len(h) > 2:
                self._info[(pno, tuple(r))] = h[2]
            new.append((pno, r))
        self._add(new)
        job["done"] += 1
        if stale:
            job["pages"].extend(stale)        # changed since saved: here
            if not self._timer.isActive():
                self._timer.start(0)
        self._progress()

    def _proc_done(self):
        job = self._job
        if job is None:
            return
        job["proc"] = False
        self._proc = None
        if not self._timer.isActive():
            self._tick()

    def _first_ready(self):
        """The processes answer out of order: the first match is shown
        only once every sheet before it has been searched, so Find still
        starts at the first one in the set."""
        if not self.hits:
            return False
        job = self._job
        if job is None or not job.get("proc"):
            return True
        first = self.hits[0][0]
        done = job["searched"]
        return all(p in done for p in range(first))

    def _progress(self):
        job = self._job
        if job is None:
            return
        if self._pending is not None and self._first_ready():
            d, self._pending = self._pending, None
            self.index = -1 if d > 0 else 0
            self._show(d)
        elif self.index < 0:
            self.count.setText(f"Searching… {len(self.hits)} found")

    def _tick(self):
        import time
        job = self._job
        if job is None:
            return
        if job["doc"] is not self.doc or getattr(self.doc, "is_closed",
                                                  False):
            self._cancel()
            return
        pages = job["pages"]
        end = time.perf_counter() + self.SLICE
        while job["next"] < len(pages) and time.perf_counter() < end:
            try:
                self._add(self._page_hits(pages[job["next"]], job["term"],
                                          job["case"]))
            except Exception:
                pass                       # a damaged page: skip it
            job["searched"].add(pages[job["next"]])
            job["next"] += 1
        if self._pending is not None and self._first_ready():
            d, self._pending = self._pending, None
            self.index = -1 if d > 0 else 0
            self._show(d)
        if job["next"] < len(pages) or job["proc"]:
            n = job["total"]
            if not job["proc"]:
                if self.index < 0:
                    self.count.setText(f"Searching… {job['next']} of {n} "
                                       f"sheets, {len(self.hits)} found")
                else:
                    self.count.setText(
                        f"{self.index + 1} of {len(self.hits)}+ "
                        f"(searching {job['next']}/{n})")
            if job["next"] < len(pages):
                self._timer.start(0)
            return
        self._job = None
        if self._pending is not None:              # nothing found at all
            self._pending = None
            self.show_hit.emit(-1, None, [])
        if not self.hits:
            self.count.setText("No matches")
        elif self.index >= 0:
            self.count.setText(f"{self.index + 1} of {len(self.hits)}")
        else:
            self.count.setText(f"{len(self.hits)} found")

    def step(self, direction, from_page=0):
        if self._stale:
            if self.doc is not None and self.edit.text() and \
                    self.doc.page_count > self.ASYNC_PAGES:
                self._start(direction)
                return
            self.run()
            self.index = -1 if direction > 0 else 0
        if self._job is not None and not self.hits:
            self._pending = direction          # shows when one turns up
            return
        self._show(direction)

    def _show(self, direction):
        if not self.hits:
            self.show_hit.emit(-1, None, [])
            return
        self.index = (self.index + direction) % len(self.hits)
        pno, r = self.hits[self.index]
        more = "+" if self._job is not None else ""
        self.count.setText(f"{self.index + 1} of {len(self.hits)}{more}")
        if self.index < self.results.count():
            self.results.setCurrentRow(self.index)
        self.show_hit.emit(pno, r, [h for p, h in self.hits if p == pno])
