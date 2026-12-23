"""Takeoff > Earthwork From Traced Grades (Dec 12).
gradework.py does the work; this is its window.
The same window runs on the web (app/webapi.py DIALOGS "grades")."""
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox,
                               QDoubleSpinBox, QFileDialog, QFormLayout,
                               QHBoxLayout, QLabel, QPlainTextEdit,
                               QPushButton, QVBoxLayout)

from . import gradework as gw

HOW = ("Trace the grading plan with the ordinary takeoff tools and name "
       "each line by its surface and elevation: EG 812 for an existing "
       "contour, FG 814.5 for a proposed one, EG Spot 811.2 / FG Spot 815 "
       "for spot elevations (a count). Draw an area named Site Boundary "
       "for the area to work out, and areas such as Pavement 10in or "
       "Building Pad 18in where the subgrade sits under finished grade.")


class GradeworkDialog(QDialog):
    def __init__(self, doc, page=0, parent=None, draw=None):
        """draw(list of add_polygon payloads, page) puts the cut/fill map
        on the sheet as one undo step (the desktop viewer); without it the
        map is saved as a PDF instead."""
        super().__init__(parent)
        self.doc, self.draw = doc, draw
        self.rep = None
        self.added = False
        self.setWindowTitle("Earthwork From Traced Grades")
        v = QVBoxLayout(self)
        how = QLabel(HOW)
        how.setWordWrap(True)
        v.addWidget(how)
        f = QFormLayout()
        self.page = QComboBox()
        self.page.setAccessibleName("Sheet")
        pages = gw.pages_with_grades(doc) or [page]
        for p in pages:
            self.page.addItem(f"Page {p + 1}", p)
        if page in pages:
            self.page.setCurrentIndex(pages.index(page))
        f.addRow("Sheet:", self.page)
        self.strip = self._spin(0, 36, 0, " in")
        f.addRow("Topsoil strip:", self.strip)
        self.shrink = self._spin(0, 50, 0, " %")
        f.addRow("Shrinkage (fill compaction):", self.shrink)
        self.swell = self._spin(0, 60, 0, " %")
        f.addRow("Swell (export, loose):", self.swell)
        self.cell = self._spin(0, 100, 0, " ft")
        self.cell.setSpecialValueText("Automatic")
        f.addRow("Grid cell:", self.cell)
        v.addLayout(f)
        row = QHBoxLayout()
        b = QPushButton("Calculate")
        b.clicked.connect(lambda: self.calculate())
        row.addWidget(b)
        if draw is not None:
            self.map_btn = QPushButton("Draw Cut/Fill Map")
            self.map_btn.clicked.connect(lambda: self.draw_map())
            row.addWidget(self.map_btn)
        self.save_btn = QPushButton("Save Cut/Fill Map (PDF)…")
        self.save_btn.clicked.connect(lambda: self.save_map())
        row.addWidget(self.save_btn)
        self.add_btn = QPushButton("Add to Estimate")
        self.add_btn.clicked.connect(lambda: self.add_to_estimate())
        row.addWidget(self.add_btn)
        v.addLayout(row)
        self.out = QPlainTextEdit()
        self.out.setReadOnly(True)
        self.out.setAccessibleName("Earthwork")
        v.addWidget(self.out, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self.resize(640, 560)
        self.calculate()

    @staticmethod
    def _spin(lo, hi, val, suffix):
        s = QDoubleSpinBox()
        s.setRange(lo, hi)
        s.setDecimals(1)
        s.setValue(val)
        s.setSuffix(suffix)
        return s

    def text(self):
        return self.out.toPlainText()

    def _say(self, t):
        self.out.setPlainText(t)

    def calculate(self):
        pno = self.page.currentData()
        pno = 0 if pno is None else int(pno)
        try:
            traced = gw.read(self.doc, pno)
            self.rep = gw.compute(traced, self.strip.value(),
                                  self.shrink.value(), self.swell.value(),
                                  self.cell.value() or None)
        except gw.GradeError as e:
            self.rep = None
            self._say(str(e))
        except ImportError:
            self.rep = None
            self._say("The surface maths (numpy) isn't loaded.")
        else:
            extra = ""
            if traced["ignored"]:
                extra = "\nLeft out: " + ", ".join(traced["ignored"][:8])
            self._say("\n".join(gw.summary_lines(self.rep)) + extra)
        for b in (getattr(self, "map_btn", None), self.save_btn,
                  self.add_btn):
            if b is not None:
                b.setEnabled(self.rep is not None)
        return self.rep

    def draw_map(self):
        if self.rep is None and self.calculate() is None:
            return 0
        ops = gw.map_ops(self.rep)
        n = self.draw(ops, self.rep["page"]) if ops else 0
        self._say(self.text() + f"\n\nCut/fill map drawn: {len(ops)} "
                  "boxes (red cut, blue fill; one Undo takes it off).")
        return n

    def map_pdf(self, path):
        """A copy of the sheet with the map on it, and the report."""
        import fitz
        from . import annotate
        src = self.doc
        out = fitz.open()
        out.insert_pdf(src, from_page=self.rep["page"],
                       to_page=self.rep["page"], annots=True)
        for p in gw.map_ops(self.rep):
            annotate.apply_op(out, annotate.new_op("add_polygon", 0, **p),
                              fresh=True)
        pg = out.new_page(width=612, height=792)
        pg.insert_textbox(fitz.Rect(54, 54, 558, 738),
                          "Earthwork from traced grades\n\n" +
                          "\n".join(gw.summary_lines(self.rep)) +
                          "\n\nMap: " + ", ".join(gw.LEGEND) +
                          " (red is cut, blue is fill).",
                          fontsize=11, fontname="helv")
        from . import qs_mark              # Dec 21: QuantiSheet mark
        qs_mark.apply(out)
        out.save(path, garbage=3, deflate=True)
        out.close()
        return path

    def save_map(self, path=None):
        if self.rep is None and self.calculate() is None:
            return None
        if path is None:
            path, _ = QFileDialog.getSaveFileName(
                self, "Cut/Fill Map", "Cut-Fill Map.pdf", "PDF (*.pdf)")
            if not path:
                return None
        self.map_pdf(path)
        self._say(self.text() + "\n\nSaved the cut/fill map.")
        return path

    def add_to_estimate(self):
        from . import estimate_lines as el
        if self.rep is None and self.calculate() is None:
            return []
        ids = el.add(self.doc, [el.new_line(source="Earthwork From Traced "
                                            "Grades", **ln)
                                for ln in gw.estimate_lines(self.rep)])
        self.added = True
        self._say(self.text() + f"\n\nAdded {len(ids)} lines to the "
                  "estimate - price them there.")
        return ids
