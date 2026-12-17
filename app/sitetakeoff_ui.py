"""Aerial Site Takeoff window (Civil tab, Takeoff > Site, Ctrl+K "site"):
measure a site on an aerial photo page by trade item, let QuantiSheet
suggest the lawn and paving outlines, and turn what was measured into
paving, sealcoat, striping, landscape maintenance and snow quantities on
the estimate (app/sitetakeoff.py, app/aerial_find.py)."""
import threading

from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox,
                               QDialog, QDialogButtonBox, QDoubleSpinBox,
                               QFileDialog, QFormLayout, QGridLayout,
                               QGroupBox, QHBoxLayout, QHeaderView, QLabel,
                               QPushButton, QScrollArea, QTableWidget,
                               QTableWidgetItem, QTabWidget, QVBoxLayout,
                               QWidget)

from . import settings, sitetakeoff as st
from .dmoney import c2 as _c2

KEY = "site_takeoff"
INTRO = ("Measure the site on an aerial photo page (Aerial Photo Page puts "
         "a free USGS photo in the set with its scale set). Each button "
         "starts the right tool on that item, so the quantities below know "
         "what you measured. Check the scale against something you know, "
         "a parking stall is 9 ft wide, before you bid from it.")
FIND_NOTE = ("Find Turf & Pavement outlines lawn, asphalt and concrete on "
             "the photo as AI suggestions: dashed, with an AI badge, in no "
             "total until you accept them in Check Takeoff. Flat roofs can "
             "look like paving and shade hides what is under it: delete "
             "what isn't right. Stripes, curbs and stalls are too thin to "
             "find on a 1-2 ft photo; trace and count those.")


def saved():
    s = settings.get(KEY) or {}
    if not isinstance(s, dict):
        s = {}
    scopes = [k for k in (s.get("scopes") or []) if k in st.SCOPE_NAME]
    return {"params": st.clean_params(s.get("params")),
            "scopes": scopes or [k for k, _ in st.SCOPES]}


class MeasureTab(QWidget):
    def __init__(self, dlg):
        super().__init__()
        self.dlg = dlg
        v = QVBoxLayout(self)
        intro = QLabel(INTRO)
        intro.setWordWrap(True)
        intro.setObjectName("muted")
        v.addWidget(intro)
        top = QHBoxLayout()
        self.photo_btn = QPushButton("Aerial Photo Page…")
        self.photo_btn.setToolTip("Find the site by address and add its "
                                  "free USGS photo, scaled, to the set")
        self.photo_btn.clicked.connect(lambda _c=False: self.dlg.new_photo())
        top.addWidget(self.photo_btn)
        self.page_note = QLabel()
        self.page_note.setWordWrap(True)
        top.addWidget(self.page_note, 1)
        v.addLayout(top)
        self.buttons = {}
        for measure, title in (("area", "Areas (click around, double-click "
                                         "to finish)"),
                               ("length", "Lengths (click along, "
                                          "double-click to finish)"),
                               ("count", "Counts (click each one)")):
            box = QGroupBox(title)
            g = QGridLayout(box)
            n = 0
            for k, name, m, _c, _s, tip in st.ITEMS:
                if m != measure:
                    continue
                b = QPushButton(name)
                b.setToolTip(tip)
                b.clicked.connect(lambda _c=False, k=k: self.dlg.measure(k))
                g.addWidget(b, n // 4, n % 4)
                self.buttons[k] = b
                n += 1
            v.addWidget(box)
        tag = QHBoxLayout()
        tag.addWidget(QLabel("Already measured? Select it, then:"))
        self.tag_kind = QComboBox()
        for k, name, m, *_r in st.ITEMS:
            self.tag_kind.addItem(f"{name} ({m})", k)
        tag.addWidget(self.tag_kind, 1)
        self.tag_btn = QPushButton("Make Selected This Item")
        self.tag_btn.clicked.connect(lambda _c=False: self.dlg.tag_selected(
            self.tag_kind.currentData()))
        tag.addWidget(self.tag_btn)
        v.addLayout(tag)
        find = QGroupBox("Find Turf && Pavement")
        fv = QVBoxLayout(find)
        note = QLabel(FIND_NOTE)
        note.setWordWrap(True)
        note.setObjectName("muted")
        fv.addWidget(note)
        fh = QHBoxLayout()
        self.infrared = QCheckBox("Use the photo's infrared (downloads it "
                                  "from USGS; more sure)")
        self.infrared.setChecked(True)
        fh.addWidget(self.infrared, 1)
        self.find_btn = QPushButton("Find Turf && Pavement")
        self.find_btn.setObjectName("primary")
        self.find_btn.clicked.connect(lambda _c=False: self.dlg.find())
        fh.addWidget(self.find_btn)
        fv.addLayout(fh)
        self.find_status = QLabel()
        self.find_status.setWordWrap(True)
        fv.addWidget(self.find_status)
        v.addWidget(find)
        v.addStretch()


class QuantitiesTab(QWidget):
    def __init__(self, dlg):
        super().__init__()
        self.dlg = dlg
        self.rows = []
        s = saved()
        v = QVBoxLayout(self)
        sc = QHBoxLayout()
        sc.addWidget(QLabel("Trades:"))
        self.scopes = {}
        for k, name in st.SCOPES:
            c = QCheckBox(name)
            c.setChecked(k in s["scopes"])
            c.toggled.connect(lambda _on: self._changed())
            sc.addWidget(c)
            self.scopes[k] = c
        sc.addStretch()
        v.addLayout(sc)
        body = QHBoxLayout()
        left = QVBoxLayout()
        left.addWidget(QLabel("Measured"))
        self.measured = QTableWidget(0, 4)
        self.measured.setHorizontalHeaderLabels(["Item", "Quantity", "Unit",
                                                 "Acres"])
        self._plain(self.measured, 0)
        left.addWidget(self.measured, 1)
        left.addWidget(QLabel("Trade quantities"))
        self.table = QTableWidget(0, len(st.HEADERS))
        self.table.setHorizontalHeaderLabels(st.HEADERS)
        self._plain(self.table, 1)
        left.addWidget(self.table, 2)
        body.addLayout(left, 3)
        form_w = QWidget()
        form = QFormLayout(form_w)
        self.params = {}
        for k, (d, label, unit, lo, hi) in st.PARAMS.items():
            sp = QDoubleSpinBox()
            sp.setRange(lo, hi)
            sp.setDecimals(2 if hi <= 20 else 0)
            sp.setSuffix(f" {unit}")
            sp.setValue(s["params"][k])
            sp.valueChanged.connect(lambda _v: self._changed())
            form.addRow(label, sp)
            self.params[k] = sp
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(form_w)
        body.addWidget(scroll, 2)
        v.addLayout(body, 1)
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setObjectName("muted")
        v.addWidget(self.note)
        row = QHBoxLayout()
        again = QPushButton("Refresh")
        again.clicked.connect(lambda _c=False: self.refresh())
        row.addWidget(again)
        row.addStretch()
        exp = QPushButton("Export…")
        exp.clicked.connect(lambda _c=False: self.export())
        row.addWidget(exp)
        self.add_btn = QPushButton("Add to Estimate")
        self.add_btn.setObjectName("primary")
        self.add_btn.setToolTip("Each quantity becomes an estimate line "
                                "linked to what you measured: it follows "
                                "the takeoff. Adding again updates them.")
        self.add_btn.clicked.connect(lambda _c=False: self.add())
        row.addWidget(self.add_btn)
        v.addLayout(row)

    @staticmethod
    def _plain(t, stretch):
        t.verticalHeader().setVisible(False)
        t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        t.setSelectionBehavior(QAbstractItemView.SelectRows)
        t.horizontalHeader().setSectionResizeMode(stretch,
                                                  QHeaderView.Stretch)

    def values(self):
        return {k: sp.value() for k, sp in self.params.items()}

    def chosen(self):
        return [k for k, c in self.scopes.items() if c.isChecked()]

    def _changed(self):
        settings.set(KEY, {"params": self.values(),
                           "scopes": self.chosen()})
        self.refresh()

    def groups(self):
        v = self.dlg.win._view
        if v is None or v.doc is None:
            return []
        from . import estimate
        return estimate.lines(v.doc)

    def refresh(self):
        g = self.groups()
        self.rows = st.rows(g, self.chosen(), self.values())
        meas = st.measured_table(g)
        self.measured.setRowCount(0)
        for m in meas:
            n = self.measured.rowCount()
            self.measured.insertRow(n)
            for c, x in enumerate([m[0], f"{_c2(m[1]):,.2f}", m[2],
                                   f"{m[3]:,.3f}" if m[3] != "" else ""]):
                self.measured.setItem(n, c, QTableWidgetItem(x))
        self.table.setRowCount(0)
        for r in st.summary_table(self.rows):
            n = self.table.rowCount()
            self.table.insertRow(n)
            for c, x in enumerate(r):
                if isinstance(x, float):
                    x = f"{_c2(x):,.2f}"
                it = QTableWidgetItem(str(x))
                if c == 2:
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.table.setItem(n, c, it)
        probs = st.problems(g)
        if not meas:
            self.note.setText("Nothing measured as a site item yet. Use the "
                              "Measure tab (AI suggestions count once "
                              "accepted in Check Takeoff).")
        else:
            self.note.setText(" ".join(probs) or (
                "Quantities follow the takeoff. Prices go on the Estimate "
                "panel after Add to Estimate; the numbers on the right "
                "are starting points: use your own."))
        self.add_btn.setEnabled(bool(self.rows))
        return self.rows

    def add(self):
        v = self.dlg.win._view
        if v is None or not self.rows:
            return [], []
        ids, upd = st.add_to_estimate(v.doc, self.rows)
        win = self.dlg.win
        if hasattr(win, "_doc_edited"):
            win._doc_edited()
        try:
            win._show_estimate()
        except Exception:                                 # noqa: BLE001
            pass
        self.note.setText(f"Added {len(ids)} line(s) to the estimate"
                          + (f", updated {len(upd)}" if upd else "") +
                          ". Price them in the Estimate panel.")
        return ids, upd

    def export(self, path=None):
        if not self.rows:
            self.note.setText("Nothing to export yet.")
            return None
        if not path:
            import os
            from .reportname import report_file_name
            proj = os.path.splitext(os.path.basename(getattr(
                self.dlg.win, "_path", "") or ""))[0]
            path, _ = QFileDialog.getSaveFileName(
                self, "Export Site Takeoff",
                report_file_name("Site Takeoff", proj, ext=".xlsx"),
                "Excel (*.xlsx);;CSV (*.csv)")
        if not path:
            return None
        st.export(path, self.rows, st.measured_table(self.groups()))
        self.note.setText(f"Saved {path}.")
        return path


class SiteTakeoffDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self._cancel = threading.Event()
        self.setWindowTitle("Aerial Site Takeoff")
        self.setModal(False)
        self.resize(900, 700)
        v = QVBoxLayout(self)
        self.tabs = QTabWidget()
        self.measure_tab = MeasureTab(self)
        self.qty = QuantitiesTab(self)
        self.tabs.addTab(self.measure_tab, "Measure")
        self.tabs.addTab(self.qty, "Quantities")
        self.tabs.currentChanged.connect(lambda _i: self.refresh())
        v.addWidget(self.tabs, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self.refresh()

    # ---- state
    def _view(self):
        return getattr(self.win, "_view", None)

    def on_photo(self):
        from .roof_ui import is_aerial_page
        v = self._view()
        return bool(v and v.doc is not None and is_aerial_page(v.doc,
                                                               v.page))

    def refresh(self):
        v = self._view()
        has = v is not None and v.doc is not None
        aerial = self.on_photo()
        t = self.measure_tab
        t.page_note.setText(
            "This page is an aerial photo with its scale set." if aerial
            else "This page isn't an aerial photo: you can still measure a "
            "scaled site plan here." if has and v.scale() else
            "Open a drawing, or add an aerial photo page first." if not has
            else "This page has no scale: add an aerial photo page, or "
            "set the scale first.")
        for b in t.buttons.values():
            b.setEnabled(has)
        t.tag_btn.setEnabled(has)
        t.find_btn.setEnabled(aerial)
        if not aerial and not t.find_status.text():
            t.find_status.setText("Go to an aerial photo page to find turf "
                                  "and pavement on it.")
        self.qty.refresh()

    def changeEvent(self, ev):
        if ev.type() == QEvent.ActivationChange and self.isActiveWindow():
            self.refresh()
        super().changeEvent(ev)

    def done(self, r):
        self._cancel.set()
        super().done(r)

    # ---- actions
    def new_photo(self):
        from . import aerial_ui
        return aerial_ui.new_aerial_page(self.win)

    def measure(self, key):
        v = self._view()
        if v is None:
            return False
        self.win.use_chest_tool(st.chest_item(key))
        it = st.BY_KEY[key]
        what = {"area": "click around it; double-click to finish",
                "length": "click along it; double-click to finish",
                "count": "click each one"}[it["measure"]]
        try:
            self.win._flash(f"Site takeoff: {it['name']} - {what}")
        except Exception:                                 # noqa: BLE001
            pass
        return True

    def tag_selected(self, key):
        """The selected measurements become this site item (their group
        name and colour; only those of the same kind change)."""
        n = self.win.apply_chest_tool(st.chest_item(key))
        self.measure_tab.find_status.setText(
            f"{n} measurement(s) are now {st.BY_KEY[key]['name']}." if n else
            f"Select {st.BY_KEY[key]['measure']} measurements first.")
        self.refresh()
        return n

    def find(self, wait=False):
        """Find Turf & Pavement on this aerial page (in the background:
        the infrared is a USGS download)."""
        from . import aerial, aerial_find, bg
        v = self._view()
        t = self.measure_tab
        if not self.on_photo():
            t.find_status.setText("Go to an aerial photo page first.")
            return None
        got = aerial_find.photo_of(v.doc, v.page)
        if got is None:
            t.find_status.setText("This page has no photo.")
            return None
        rgb, rect, _x = got
        h_px, w_px = rgb.shape[:2]
        fpp = aerial_find.ft_per_px_of(v.doc, v.page, rect, w_px)
        if not fpp:
            t.find_status.setText("This page has no scale in feet.")
            return None
        box = aerial_find.geo_box(v.doc, v.page, rect) if \
            t.infrared.isChecked() else None
        pno, doc = v.page, v.doc
        cancel = self._cancel
        t.find_btn.setEnabled(False)
        t.find_status.setText("Getting the infrared from USGS (it can take "
                              "a minute)…" if box else
                              "Looking at the photo…")

        def work():
            fc, why = None, ""
            if box:
                try:
                    with aerial.limits(cancel=cancel):
                        data = aerial.naip_falsecolor(box[0], box[1], box[2],
                                                      box[3], w_px, h_px)
                    fc = aerial_find.decode(data)
                except Exception as e:                    # noqa: BLE001
                    why = str(e)
            found = aerial_find.find(rgb, fpp, fc)
            return found, fc is not None, why

        def done(res):
            found, ir, why = res
            t.find_btn.setEnabled(True)
            if self._view() is None or self._view().doc is not doc:
                return
            marks = aerial_find.page_marks(pno, found, rect, w_px, h_px, fpp)
            if marks:
                self._view().apply_marks(marks)
                try:
                    self.win._doc_edited()
                except Exception:                         # noqa: BLE001
                    pass
            msg = aerial_find.summary(found, ir)
            if why:
                msg += f" (Infrared not used: {why})"
            t.find_status.setText(msg)
            self.refresh()

        def failed(msg):
            t.find_btn.setEnabled(True)
            t.find_status.setText(f"Couldn't look at the photo: {msg}")

        if wait:
            try:
                done(work())
            except Exception as e:                        # noqa: BLE001
                failed(str(e))
            return t.find_status.text()
        bg.run(work, done, failed, self)
        return None


def open_for_window(win, show=True):
    dlg = getattr(win, "_site_dlg", None)
    try:
        if dlg is not None and dlg.isVisible():
            dlg.raise_()
            dlg.activateWindow()
            dlg.refresh()
            return dlg
    except RuntimeError:                         # deleted by Qt
        pass
    dlg = SiteTakeoffDialog(win)
    win._site_dlg = dlg
    if show:
        dlg.show()
    return dlg


def add_menu(mw, parent):
    mw._act(parent, "Aerial Site Takeoff…", None,
            lambda: open_for_window(mw), False)
