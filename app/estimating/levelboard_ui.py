"""Estimate > Leveling Board (logic: levelboard.py)."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QComboBox, QDialog, QFileDialog, QHBoxLayout,
                               QHeaderView, QInputDialog, QLabel,
                               QListWidget, QListWidgetItem, QMenu,
                               QMessageBox, QPushButton, QSplitter,
                               QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget)

from . import bidday, levelboard as LB, subgaps
from ..dmoney import c2 as _c2

# Dec 29: dark text on the light tints, or dark mode's light text
# can't be read on them
TINT_INK = QColor(22, 24, 29)
COLORS = {LB.GREEN: QColor(214, 241, 222), LB.YELLOW: QColor(255, 241, 189),
          LB.RED: QColor(250, 214, 210)}
FIXED = ["Item", "Qty", "Unit", "Our plug"]


class LevelBoard(QDialog):
    def __init__(self, doc, parent=None, on_change=None, on_proposal=None):
        """`on_proposal(notes)`: opens Create Proposal on this job (the
        proposal button shows only with it)."""
        super().__init__(parent)
        self.doc = doc
        self.on_change = on_change
        self.on_proposal = on_proposal
        self.setWindowTitle("Leveling Board")
        self.resize(1100, 620)
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(QLabel("Package:"))
        self.pkg = QComboBox()
        self.pkg.setMinimumWidth(220)
        self.pkg.currentIndexChanged.connect(lambda _i: self.refresh())
        top.addWidget(self.pkg)
        for text, fn in (("New From Trade…", self.new_from_trade),
                         ("Add Sub Quote PDF…", self.add_quote),
                         ("Read a Quote with AI…", self.read_with_ai),
                         ("Exclusions…", self.exclusions),
                         ("Variance…", self.variance),
                         ("Export Scope Sheet…", self.export_scope),
                         ("Use Low in Estimate", self.use_low)):
            b = QPushButton(text)
            b.clicked.connect(lambda _c=False, f=fn: f())
            top.addWidget(b)
        top.addStretch(1)
        lay.addLayout(top)
        # Dec 23: the award straight into a client proposal
        self.award_btn = QPushButton(
            "Generate Client Proposal from Leveled Award")
        self.award_btn.setAutoDefault(False)
        self.award_btn.setToolTip(
            "Puts the leveled low (or the quote already in the estimate) in "
            "the estimate and opens Create Proposal with its prices, gaps, "
            "alternates and terms")
        self.award_btn.clicked.connect(lambda: self.to_proposal())
        self.award_more = QPushButton("Award Options")
        self.award_more.setAutoDefault(False)
        self.award_more.setToolTip("Use another sub, or price the gaps at "
                                   "your plugs")
        self.award_menu = QMenu(self.award_more)
        self.award_menu.aboutToShow.connect(self._fill_award_menu)
        self.award_more.setMenu(self.award_menu)
        for b in (self.award_btn, self.award_more):
            b.setVisible(on_proposal is not None)
        self.price_gaps = False
        row = QHBoxLayout()
        row.addWidget(self.award_btn)
        row.addWidget(self.award_more)
        row.addStretch(1)
        lay.addLayout(row)
        lay.addWidget(QLabel(
            "<span style='background:#d6f1de;color:#16181d'>&nbsp;confirmed&nbsp;</span> "
            "<span style='background:#fff1bd;color:#16181d'>&nbsp;unclear&nbsp;</span> "
            "<span style='background:#fad6d2;color:#16181d'>&nbsp;gap - plugged from "
            "our takeoff&nbsp;</span>  Right-click a cell to change it. "
            "Drop sub quote PDFs here to add them."))
        self.table = QTableWidget(0, len(FIXED))
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeToContents)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._menu)
        # Dec 1 (Jon): the quotes read against the whole takeoff - "the
        # electrical quote excludes fire alarm"
        split = QSplitter(Qt.Vertical)
        split.addWidget(self.table)
        box = QWidget()
        bl = QVBoxLayout(box)
        bl.setContentsMargins(0, 4, 0, 0)
        self.gap_head = QLabel("<b>Gaps vs my takeoff</b>")
        self.gap_head.setWordWrap(True)
        bl.addWidget(self.gap_head)
        self.gap_list = QListWidget()
        self.gap_list.setWordWrap(True)
        self.gap_list.itemDoubleClicked.connect(self._gap_source)
        bl.addWidget(self.gap_list, 1)
        split.addWidget(box)
        split.setSizes([400, 170])
        lay.addWidget(split, 1)
        self.setAcceptDrops(True)
        self.found = []
        self.summary = QLabel("")
        self.summary.setWordWrap(True)
        lay.addWidget(self.summary)
        self.data = None
        self.fill_packages()

    def fill_packages(self, pick=None):
        self.pkg.blockSignals(True)
        self.pkg.clear()
        self.pkg.addItems(bidday.packages(self.doc))
        if pick:
            self.pkg.setCurrentText(pick)
        self.pkg.blockSignals(False)
        self.refresh()

    def package(self):
        return self.pkg.currentText()

    def refresh(self):
        p = self.package()
        if not p:
            self.table.setRowCount(0)
            self.summary.setText("No package yet: New From Trade… builds "
                                 "one from the takeoff and the specs.")
            self.data = None
            self.fill_gaps()
            return None
        self.data = d = LB.board(self.doc, p)
        names = [b["name"] for b in d["bidders"]]
        self.table.setColumnCount(len(FIXED) + len(names))
        self.table.setHorizontalHeaderLabels(FIXED + names)
        self.table.setRowCount(len(d["rows"]))
        for r, row in enumerate(d["rows"]):
            vals = [row["desc"], row["qty"], row["unit"],
                    f"${_c2(row['plug']):,.2f}" if row["plug"] is not None else ""]
            for c, v in enumerate(vals):
                self.table.setItem(r, c, QTableWidgetItem(v))
            for k, n in enumerate(names):
                cell = row["cells"][n]
                a = cell.get("amount")
                if cell.get("none"):
                    t = ""
                elif cell.get("lump"):
                    t = "in lump sum"
                else:
                    t = ("" if a is None else f"${_c2(a):,.2f}") + \
                        (" (plug)" if cell.get("plugged") and a is not None
                         else " NO PLUG" if cell.get("plugged") else "")
                it = QTableWidgetItem(t)
                if cell.get("status") in COLORS:
                    it.setBackground(COLORS[cell["status"]])
                    it.setForeground(TINT_INK)      # readable in dark mode
                it.setData(Qt.UserRole, (n, row["id"]))
                self.table.setItem(r, len(FIXED) + k, it)
        parts = [f"<b>{b['name']}</b>: ${_c2(b['total']):,.2f} "
                 f"({b['gaps']} gap(s), {b['unclear']} unclear)"
                 for b in d["bidders"]]
        from .. import qualify_ui
        q = qualify_ui.line([(b["name"], b["total"]) for b in d["bidders"]])
        self.summary.setText(" &nbsp; ".join(parts) + (
            f"<br>Leveled low: <b>{d['low']}</b>" if d["low"] else "") +
            ("<br>" + q if q else ""))
        self.fill_gaps()
        return d

    def fill_gaps(self):
        """Every quote on the board against the whole takeoff."""
        self.gap_list.clear()
        p = self.package()
        self.found = []
        if p:
            try:
                self.found = subgaps.gaps(self.doc, p)
            except Exception:                             # noqa: BLE001
                import logging
                logging.getLogger(__name__).warning(
                    "gaps vs takeoff failed", exc_info=True)
        has_quotes = bool(self.data and self.data["bidders"])
        head = subgaps.summary(self.found) if has_quotes else \
            "Add or drop in sub quotes to check them against your takeoff."
        self.gap_head.setText(f"<b>Gaps vs my takeoff</b> - {head}")
        tint = {subgaps.EXCLUDED: COLORS[LB.RED],
                subgaps.NOT_QUOTED: COLORS[LB.YELLOW]}
        for f in self.found:
            it = QListWidgetItem(subgaps.text(f))
            if f["kind"] in tint:
                it.setBackground(tint[f["kind"]])
                it.setForeground(TINT_INK)
            it.setData(Qt.UserRole, f)
            if f["words"]:
                it.setToolTip("Double-click to see it in the quote")
            self.gap_list.addItem(it)
        return self.found

    def _gap_source(self, item):
        f = item.data(Qt.UserRole) or {}
        if f.get("words"):
            return self.show_source(f["bidder"], exclusion=f["words"])
        if f.get("row"):
            r = next((i for i, row in enumerate(
                (self.data or {}).get("rows") or [])
                if row["id"] == f["row"]), None)
            if r is not None:
                self.table.selectRow(r)
        return None

    # sub quotes dropped on the window (Dec 1, Jon: "drop in sub quotes")
    QUOTE_ENDINGS = (".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff")

    def _dropped(self, e):
        md = e.mimeData()
        if not md.hasUrls():
            return []
        import os
        return [os.path.normpath(u.toLocalFile()) for u in md.urls()
                if u.isLocalFile() and
                u.toLocalFile().lower().endswith(self.QUOTE_ENDINGS)]

    def dragEnterEvent(self, e):
        if self._dropped(e):
            e.acceptProposedAction()
        else:
            e.ignore()

    def dragMoveEvent(self, e):
        self.dragEnterEvent(e)

    def dropEvent(self, e):
        paths = self._dropped(e)
        if not paths:
            e.ignore()
            return
        e.acceptProposedAction()
        self.add_quotes(paths)

    def add_quotes(self, paths):
        """Several quotes at once; returns what each import found."""
        if not self.package():
            QMessageBox.information(self, self.windowTitle(),
                                    "Make a package first (New From Trade), "
                                    "then drop the quotes in.")
            return []
        got = []
        for p in paths:
            r = self.add_quote(p)
            if r is not None:
                got.append(r)
        return got

    def read_with_ai(self, bidder=None, ask=None, review=None):
        """Read one bidder's quote file again with the AI on this PC;
        what the user accepts is added and the quote is matched to the
        scope rows again (cells changed by hand for that bidder are set
        again from the quote)."""
        from .. import proposal_ai_ui, proposal_level
        p = self.package()
        sheet = bidday.load(self.doc, p) if p else None
        have = [b for b in (sheet or {}).get("bidders") or []
                if b.get("file")]
        if not have:
            QMessageBox.information(
                self, self.windowTitle(), "Add a sub's quote first (Add "
                "Sub Quote PDF). Read with AI reads that file again.")
            return None
        names = [b["name"] for b in have]
        if bidder is None:
            bidder, ok = (names[0], True) if len(names) == 1 else \
                QInputDialog.getItem(self, "Read with AI", "Which quote?",
                                     names, 0, False)
            if not ok:
                return None
        b = next((x for x in have if x["name"] == bidder), None)
        if b is None:
            return None
        try:
            parsed = proposal_level.parse(b["file"])
        except Exception as e:                            # noqa: BLE001
            QMessageBox.warning(self, self.windowTitle(),
                                f"That quote couldn't be read: {e}")
            return None
        parsed["bidder"] = b["name"]
        got = (review or proposal_ai_ui.offer)(self, parsed, ask)
        if got is None:
            return None
        res = LB.import_quote(self.doc, p, parsed=got)
        self._changed()
        self.refresh()
        if got.get("check"):
            self.summary.setText(self.summary.text() + "<br>" + got["check"])
        return res

    def show_source(self, bidder, row_id=None, exclusion=None, modal=True):
        from .. import source_view
        return source_view.show(
            self, LB.source_of(self.doc, self.package(), bidder, row_id,
                               exclusion),
            f"{bidder}: {exclusion or 'price'}", modal=modal)

    def variance(self, show=True):
        """Each bidder line by line against our own number."""
        from .. import variance as V
        from ..variance_ui import VarianceDialog
        p = self.package()
        if not p:
            QMessageBox.information(self, self.windowTitle(),
                                    "Make a package first (New From Trade).")
            return None
        dlg = VarianceDialog(
            lambda: V.from_board(LB.board(self.doc, p)), p, self)
        if show:
            dlg.exec()
        return dlg

    def exclusions(self, show=True):
        """Who excludes what, from the quotes on this board."""
        from ..exclusions_ui import ExclusionsDialog
        p = self.package()
        if not p:
            QMessageBox.information(self, self.windowTitle(),
                                    "Make a package first (New From Trade).")
            return None
        sheet = bidday.load(self.doc, p) or {}
        dlg = ExclusionsDialog(self, f"Exclusions - {p}")
        dlg.panel.source = lambda n, w: self.show_source(n, exclusion=w)
        dlg.panel.set_bids(bidday.exclusion_bids(self.doc, p),
                           sheet.get("ex_moves"))

        def keep(moves):
            bidday.set_extra(self.doc, p, "ex_moves", dict(moves))
            self._changed()
        dlg.panel.moves_changed.connect(keep)
        if show:
            dlg.exec()
        return dlg

    def _menu(self, pos):
        it = self.table.itemAt(pos)
        if it is None or not it.data(Qt.UserRole):
            return
        bidder, rid = it.data(Qt.UserRole)
        m = QMenu(self)
        m.addAction("Confirmed", lambda: self.set_cell(bidder, rid, LB.GREEN))
        m.addAction("Unclear", lambda: self.set_cell(bidder, rid, LB.YELLOW))
        m.addAction("Gap (not included)",
                    lambda: self.set_cell(bidder, rid, LB.RED))
        m.addAction("Type Their Price…",
                    lambda: self.set_cell(bidder, rid, LB.GREEN, ask=True))
        if LB.source_of(self.doc, self.package(), bidder, row_id=rid):
            m.addAction(f"Show this in {bidder}'s quote",
                        lambda: self.show_source(bidder, row_id=rid))
        m.exec(self.table.viewport().mapToGlobal(pos))

    def set_cell(self, bidder, rid, status, ask=False, amount=None):
        if ask:
            v, ok = QInputDialog.getDouble(self, "Price", f"{bidder}:", 0, 0,
                                           1e12, 2)
            if not ok:
                return None
            amount = f"{_c2(v):.2f}"
        LB.set_status(self.doc, self.package(), bidder, rid, status, amount)
        self._changed()
        return self.refresh()

    def _changed(self):
        if self.on_change:
            self.on_change()

    def new_from_trade(self, division=None, spec_path=None, ask=True):
        from .. import csi
        tr = LB.trades(self.doc)
        if division is None:
            labels = [f"{d} {csi.DIVISIONS.get(d, 'Uncoded')}" if d else
                      "Uncoded items" for d in sorted(tr)]
            if not labels:
                QMessageBox.information(self, self.windowTitle(),
                                        "There's no takeoff to build a scope "
                                        "from yet.")
                return None
            pick, ok = QInputDialog.getItem(self, "New From Trade", "Trade:",
                                            labels, 0, False)
            if not ok:
                return None
            division = sorted(tr)[labels.index(pick)]
        if spec_path is None and ask:
            spec_path, _ = QFileDialog.getOpenFileName(
                self, "Spec book for this trade (optional - Cancel to skip)",
                "", "PDF (*.pdf)")
        spec = None
        if spec_path:
            import fitz
            spec = fitz.open(spec_path)
        sheet = LB.scope_sheet(self.doc, division, spec)
        self.last_sheet = sheet
        p = LB.start_board(self.doc, sheet)
        self._changed()
        self.fill_packages(p)
        return sheet

    def add_quote(self, path=None):
        if not self.package():
            QMessageBox.information(self, self.windowTitle(),
                                    "Make a package first (New From Trade).")
            return None
        if path is None:
            path, _ = QFileDialog.getOpenFileName(
                self, "Sub Quote", "",
                "Quotes (*.pdf *.png *.jpg *.jpeg *.tif *.tiff);;All (*)")
            if not path:
                return None
        try:
            got = LB.import_quote(self.doc, self.package(), path)
        except Exception as e:                            # noqa: BLE001
            QMessageBox.warning(self, self.windowTitle(),
                                f"That quote couldn't be read: {e}")
            return None
        self._changed()
        self.refresh()
        if got.get("check"):
            self.summary.setText(self.summary.text() + "<br>" + got["check"])
        if got["unmatched"]:
            self.summary.setText(self.summary.text() + "<br>Not matched to a "
                                 "scope row: " + "; ".join(
                                     got["unmatched"][:6]))
        return got

    def export_scope(self, path=None):
        sheet = getattr(self, "last_sheet", None)
        if sheet is None:
            s = bidday.load(self.doc, self.package()) if self.package() \
                else None
            if s is None:
                return None
            sheet = {"trade": s["package"], "rows": [
                dict(r, source="") for r in s["scope"]]}
        if path is None:
            path, _ = QFileDialog.getSaveFileName(
                self, "Scope Sheet", f"Scope - {sheet['trade']}.csv",
                "CSV (*.csv)")
            if not path:
                return None
        return LB.scope_csv(sheet, path)

    def _fill_award_menu(self):
        m = self.award_menu
        m.clear()
        for b in (self.data or {}).get("bidders") or []:
            m.addAction(f"From {b['name']}",
                        lambda n=b["name"]: self.to_proposal(n))
        m.addSeparator()
        a = m.addAction("Price gaps at our plugs instead of excluding them")
        a.setCheckable(True)
        a.setChecked(self.price_gaps)
        a.toggled.connect(lambda on: setattr(self, "price_gaps", on))

    def to_proposal(self, bidder=None, reason=None):
        """Generate Client Proposal from Leveled Award
        (levelboard.award_to_proposal), then Create Proposal."""
        p = self.package()
        if not p or not self.data or not self.data["bidders"]:
            QMessageBox.information(self, self.windowTitle(),
                                    "Add a sub's quote to the board first.")
            return None
        from .. import qualify_ui
        try:
            who = bidder or LB.awarded(self.doc, p)
            ov = self._confirm_award(who, reason)
            if ov == qualify_ui.CANCELLED:
                return None
            got = LB.award_to_proposal(self.doc, p, who, self.price_gaps)
        except bidday.BidDayError as e:
            QMessageBox.warning(self, self.windowTitle(), str(e))
            return None
        bidday.set_extra(self.doc, p, "award_override",
                         ov if isinstance(ov, dict) else None)
        self.refresh()
        head = (f"{p}: {got['bidder']}, ${_c2(got['total']):,.2f} before "
                "your markups. Only you see this note.")
        if self.on_proposal and self.on_proposal(
                "\n".join([head] + got["notes"])) is not None:
            self.close()
        return got

    def _confirm_award(self, who, reason=None):
        from .. import qualify_ui
        d = self.data or LB.board(self.doc, self.package())
        amt = next((b["total"] for b in d["bidders"] if b["name"] == who),
                   None)
        return qualify_ui.confirm(self, who, amt, self.windowTitle(),
                                  reason=reason) if who else \
            qualify_ui.NO_WARNING

    def use_low(self, bidder=None, reason=None):
        if not self.package():
            return None
        from .. import qualify_ui
        d = self.data or LB.board(self.doc, self.package())
        ov = self._confirm_award(bidder or d["low"], reason)
        if ov == qualify_ui.CANCELLED:
            return None
        try:
            got = LB.use_low(self.doc, self.package(), bidder)
        except bidday.BidDayError as e:
            QMessageBox.warning(self, self.windowTitle(), str(e))
            return None
        bidday.set_extra(self.doc, self.package(), "award_override",
                         ov if isinstance(ov, dict) else None)
        self._changed()
        self.refresh()
        self.summary.setText(self.summary.text() + f"<br>In the estimate: "
                             f"<b>{got['bidder']}</b> ${_c2(got['total']):,.2f}")
        return got
