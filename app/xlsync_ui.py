"""Estimate > Excel Live Sync... (Dec 12): link the job to your own bid
workbook and keep the two in step both ways while QuantiSheet is open.
The engine is xlsync.py; the watcher (start()) checks the workbook and the
estimate every few seconds and syncs when either changed."""
import logging
import os

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox,
                               QFileDialog, QHBoxLayout, QHeaderView,
                               QLabel, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from . import settings, xlsync
from .dmoney import c2

log = logging.getLogger(__name__)
AUTO = "xlsync_auto"
EVERY_MS = 4000


def _cell(t):
    it = QTableWidgetItem(str(t))
    try:
        from PySide6.QtCore import Qt
        it.setFlags(it.flags() & ~Qt.ItemIsEditable)
    except Exception:                                     # noqa: BLE001
        pass
    return it


def _fmt(v):
    if isinstance(v, float):
        return f"{v:,.4g}" if abs(v) < 1e6 else f"{c2(v):,.2f}"
    return str(v if v is not None else "")


class ExcelSyncDialog(QDialog):
    def __init__(self, win, doc):
        super().__init__(win if isinstance(win, QWidget) else None)
        self.win, self.doc = win, doc
        self.result = None
        self.setWindowTitle("Excel Live Sync")
        self.resize(860, 520)
        lay = QVBoxLayout(self)
        intro = QLabel(
            "Keep this job's estimate and your own bid workbook in step, "
            "both ways. QuantiSheet keeps one sheet in the workbook, named "
            "QuantiSheet: quantities and totals come from the takeoff; the "
            "yellow columns (waste, multiplier, unit cost, CSI code, cost "
            "type) can be changed in Excel, even as formulas that point at "
            "your own pricing sheet, and come back here. Every other sheet "
            "is left exactly as it is.")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        self.where = QLabel("")
        self.where.setWordWrap(True)
        lay.addWidget(self.where)
        row = QHBoxLayout()
        self.link_btn = QPushButton("Link a Workbook...")
        self.link_btn.clicked.connect(lambda: self.link())
        row.addWidget(self.link_btn)
        self.new_btn = QPushButton("New Workbook...")
        self.new_btn.clicked.connect(lambda: self.new())
        row.addWidget(self.new_btn)
        self.sync_btn = QPushButton("Sync Now")
        self.sync_btn.clicked.connect(lambda: self.sync())
        row.addWidget(self.sync_btn)
        self.open_btn = QPushButton("Open in Excel")
        self.open_btn.clicked.connect(lambda: self.open_book())
        row.addWidget(self.open_btn)
        self.unlink_btn = QPushButton("Unlink")
        self.unlink_btn.clicked.connect(lambda: self.unlink())
        row.addWidget(self.unlink_btn)
        row.addStretch(1)
        lay.addLayout(row)
        self.auto = QCheckBox("Sync on its own while QuantiSheet is open "
                              "(every few seconds, when either side "
                              "changes)")
        self.auto.setChecked(bool(settings.get(AUTO, True)))
        self.auto.toggled.connect(lambda on: settings.set(AUTO, bool(on)))
        lay.addWidget(self.auto)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        lay.addWidget(QLabel("Changed on both sides since the last sync "
                             "(neither was overwritten; pick one):"))
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Item", "Column", "Excel",
                                              "QuantiSheet"])
        self.table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.Stretch)
        lay.addWidget(self.table, 1)
        row = QHBoxLayout()
        self.use_x = QPushButton("Use Excel's")
        self.use_x.clicked.connect(lambda: self.pick("excel"))
        row.addWidget(self.use_x)
        self.use_q = QPushButton("Use QuantiSheet's")
        self.use_q.clicked.connect(lambda: self.pick("quantisheet"))
        row.addWidget(self.use_q)
        row.addStretch(1)
        lay.addLayout(row)
        bb = QDialogButtonBox()
        bb.addButton(QDialogButtonBox.Close).clicked.connect(self.reject)
        lay.addWidget(bb)
        self.refresh()

    # ---- state ---------------------------------------------------------------
    def link_info(self):
        return xlsync.read_link(self.doc) if self.doc is not None else None

    def path(self):
        link = self.link_info()
        return (link or {}).get("path") or ""

    def refresh(self):
        link = self.link_info()
        on = bool(link)
        for b in (self.sync_btn, self.open_btn, self.unlink_btn):
            b.setEnabled(on)
        if not link:
            self.where.setText("This job isn't linked to a workbook yet.")
            self.fill([])
            return None
        p = link.get("path") or link.get("sheet")
        there = os.path.isfile(p)
        self.where.setText(
            f"Linked to <b>{link.get('sheet')}</b> ({p})" +
            ("" if there else " - not found on this computer: Link a "
             "Workbook to point at it again.") +
            (f"<br>Last synced {link['synced']}, estimate total "
             f"${c2(float(link.get('total') or 0)):,.2f}."
             if link.get("synced") else ""))
        self.fill(link.get("conflicts") or [])
        return link

    def fill(self, conflicts):
        self.conflicts = list(conflicts)
        self.table.setRowCount(len(self.conflicts))
        for i, c in enumerate(self.conflicts):
            self.table.setItem(i, 0, _cell(c["name"]))
            self.table.setItem(i, 1, _cell(
                xlsync.LABEL.get(c["field"], c["field"]) +
                (" (formula in Excel)" if c.get("formula") else "")))
            self.table.setItem(i, 2, _cell(_fmt(c.get("excel"))))
            self.table.setItem(i, 3, _cell(_fmt(c.get("quantisheet"))))
        on = bool(self.conflicts)
        self.use_x.setEnabled(on)
        self.use_q.setEnabled(on)

    # ---- actions -------------------------------------------------------------
    def _done(self, r):
        self.result = r
        if r is None:
            return None
        bits = []
        if r["to_qs"]:
            bits.append(f"{r['to_qs']} change(s) from Excel taken in")
        if r["to_xl"]:
            bits.append(f"{r['to_xl']} change(s) written to Excel")
        if r["conflicts"]:
            bits.append(f"{len(r['conflicts'])} changed on both sides "
                        "(below)")
        if r.get("waiting"):
            bits.append(r["waiting"])
        self.status.setText(
            (", ".join(bits) or "Already in step") +
            f". Estimate total ${c2(r['total']):,.2f}.")
        if r["to_qs"] or r.get("written"):
            _edited(self.win)
        self.refresh()
        return r

    def link(self, path=None):
        if not path:
            path, _f = QFileDialog.getOpenFileName(
                self, "Your bid workbook", "",
                "Excel workbook (*.xlsx *.xlsm)")
        if not path:
            return None
        link = xlsync.new_link(path)
        old = self.link_info()
        if old and old.get("sheet") == link["sheet"]:
            link["base"] = old.get("base") or {}
            link["order"] = old.get("order") or []
        xlsync.write_link(self.doc, link)
        return self.sync()

    def new(self, path=None):
        if not path:
            name = os.path.splitext(os.path.basename(
                getattr(self.doc, "name", "") or "Job"))[0]
            path, _f = QFileDialog.getSaveFileName(
                self, "New bid workbook", f"{name} - Bid.xlsx",
                "Excel workbook (*.xlsx)")
        if not path:
            return None
        xlsync.new_workbook(path)
        return self.link(path)

    def sync(self):
        p = self.path()
        if not p:
            return None
        try:
            return self._done(xlsync.sync(self.doc, p))
        except xlsync.SyncError as e:
            self.status.setText(str(e))
            return None

    def pick(self, side):
        rows = sorted({i.row() for i in self.table.selectedIndexes()}) or \
            list(range(len(self.conflicts)))
        choices = [[self.conflicts[i]["key"], self.conflicts[i]["field"],
                    side] for i in rows if not
                   (side == "quantisheet" and self.conflicts[i].get(
                       "formula"))]
        if not choices:
            self.status.setText("Excel's cell is a formula: change it in "
                                "Excel (or the cell it points at).")
            return None
        try:
            return self._done(xlsync.resolve(self.doc, self.path(),
                                             choices))
        except xlsync.SyncError as e:
            self.status.setText(str(e))
            return None

    def open_book(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        p = self.path()
        if p and os.path.isfile(p):
            QDesktopServices.openUrl(QUrl.fromLocalFile(p))
        return p

    def unlink(self):
        xlsync.unlink(self.doc)
        _edited(self.win)
        self.status.setText("Unlinked. The workbook is left as it is.")
        return self.refresh()


def _edited(win):
    for name in ("_doc_edited", "refresh_estimate"):
        fn = getattr(win, name, None)
        if callable(fn):
            try:
                fn()
            except Exception:                             # noqa: BLE001
                log.debug("refresh after Excel sync", exc_info=True)


# ---- the watcher ------------------------------------------------------------------

def _job_mark(doc):
    """A cheap mark of the estimate's state (changes when a price or a
    quantity does)."""
    try:
        return hash(tuple((k, round(v["quantity"], 4), v["unit_cost"],
                           v["waste"], v["multiplier"], v["code"],
                           v["cost_type"])
                          for k, v in xlsync.qs_lines(doc).items()))
    except Exception:                                     # noqa: BLE001
        return None


def tick(win):
    """One look: the open job's workbook or estimate changed -> sync."""
    if not settings.get(AUTO, True):
        return None
    v = getattr(win, "_view", None)
    doc = getattr(v, "doc", None)
    if doc is None:
        return None
    link = xlsync.read_link(doc)
    if not link or not os.path.isfile(link.get("path") or ""):
        return None
    p = link["path"]
    try:
        st = os.stat(p)
    except OSError:
        return None
    seen = getattr(v, "_xlsync_seen", None)
    now = (st.st_size, st.st_mtime_ns, _job_mark(doc))
    if seen == now:
        return None
    try:
        r = xlsync.sync(doc, p)
    except xlsync.SyncError as e:
        log.info("Excel Live Sync: %s", e)
        return None
    st = os.stat(p)
    v._xlsync_seen = (st.st_size, st.st_mtime_ns, _job_mark(doc))
    if r["to_qs"] or r["written"]:
        _edited(win)
    if r["to_qs"] or r["conflicts"]:
        flash = getattr(win, "_flash", None)
        if callable(flash):
            flash("Excel Live Sync: " + (
                f"{r['to_qs']} change(s) from {link['sheet']} taken in. "
                if r["to_qs"] else "") + (
                f"{len(r['conflicts'])} changed on both sides - Estimate "
                "> Excel Live Sync to pick." if r["conflicts"] else ""),
                10000)
    return r


def start(win):
    t = getattr(win, "_xlsync_timer", None)
    if t is not None:
        return t
    t = QTimer(win)
    t.setInterval(EVERY_MS)
    t.timeout.connect(lambda: _safe_tick(win))
    t.start()
    win._xlsync_timer = t
    return t


def _safe_tick(win):
    try:
        tick(win)
    except Exception:                                     # noqa: BLE001
        log.debug("Excel Live Sync tick", exc_info=True)
