"""Tools > Batch Compliance & Redaction... (feature #6, phase 1).

A folder of PDFs in, a folder of redacted, proven PDFs out, with
manifest.json and compliance_manifest.pdf beside them
(app/compliance_batch.py does the work). The batch runs off the GUI thread;
Stop finishes the file it is on and stops. open_dialog(win).
"""
import datetime
import os
import threading

from PySide6.QtCore import QDate, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDateEdit, QDialog,
                               QDialogButtonBox, QFileDialog, QFormLayout,
                               QGridLayout, QGroupBox, QHBoxLayout, QLabel,
                               QLineEdit, QMessageBox, QPlainTextEdit,
                               QProgressBar, QPushButton, QRadioButton,
                               QSpinBox, QVBoxLayout, QWidget)

from . import bg
from . import compliance_batch as cb
from . import pii_detect

# the ones ticked to start come first (the web version's order too)
PATTERN_KEYS = list(pii_detect.PATTERNS)
DEFAULT_ON = {"SSNs", "Credit card numbers"}


class ComplianceBatchDialog(QDialog):
    def __init__(self, parent=None, start_folder=""):
        super().__init__(parent)
        self.setWindowTitle("Batch Compliance & Redaction")
        self.resize(860, 960)
        self.report = None
        self._extra = {}                # from a rules file: boxes, sign
        self._stop = threading.Event()
        self._state = {"i": 0, "n": 0, "name": ""}
        self._lock = threading.Lock()
        lay = QVBoxLayout(self)
        intro = QLabel(
            "Redacts every PDF in a folder, then reads each saved file back "
            "to prove the words are gone. Only proven files go in the output "
            "folder; any that can't be proven are kept in a folder beside it "
            "ending \" - " + cb.NOT_PROVEN_DIR + "\". A manifest "
            "(manifest.json) and a report "
            "(compliance_manifest.pdf) list every file with its SHA-256. "
            "Nothing leaves this computer.")
        intro.setWordWrap(True)
        lay.addWidget(intro)

        form = QFormLayout()
        self.src = QLineEdit(start_folder)
        self.src.setAccessibleName("Folder with the PDFs")
        form.addRow("PDFs in:", self._with_browse(self.src))
        self.out = QLineEdit()
        self.out.setAccessibleName("Output folder")
        form.addRow("Save to:", self._with_browse(self.out))
        self.recursive = QCheckBox("Include subfolders")
        form.addRow("", self.recursive)
        self.operator = QLineEdit(cb._operator())
        self.operator.setAccessibleName("Operator")
        self.operator.setToolTip("Written in the report beside every file")
        form.addRow("Operator:", self.operator)
        self.profile_btn = QPushButton("Load Rules File…")
        self.profile_btn.setToolTip("Fill this window from a rules file "
                                    "(the command line's --profile)")
        self.profile_btn.clicked.connect(lambda: self._load_profile())
        form.addRow("", self.profile_btn)
        self.src.textChanged.connect(self._suggest_out)
        self._suggest_out(start_folder)
        lay.addLayout(form)

        what = QGroupBox("What to redact")
        wl = QVBoxLayout(what)
        pr = QHBoxLayout()
        pr.addWidget(QLabel("Preset:"))
        self.preset = QComboBox()
        self.preset.setAccessibleName("Preset")
        self.preset.addItem("None (pick below)", "")
        for k, v in cb.PRESETS.items():
            self.preset.addItem(v["title"], k)
        self.preset.currentIndexChanged.connect(self._use_preset)
        pr.addWidget(self.preset, 1)
        wl.addLayout(pr)
        grid = QGridLayout()
        self.pattern_boxes = {}
        for i, k in enumerate(PATTERN_KEYS):
            box = QCheckBox(k)
            box.setChecked(k in DEFAULT_ON)
            self.pattern_boxes[k] = box
            grid.addWidget(box, i // 3, i % 3)
        wl.addLayout(grid)
        wl.addWidget(QLabel("Words or phrases (one per line):"))
        self.keywords = QPlainTextEdit()
        self.keywords.setAccessibleName("Words or phrases to redact")
        self.keywords.setPlaceholderText("Jane Smithers\nAccount 4471")
        self.keywords.setFixedHeight(70)
        wl.addWidget(self.keywords)
        wl.addWidget(QLabel("Regular expressions (one per line, optional):"))
        self.regexes = QPlainTextEdit()
        self.regexes.setAccessibleName("Regular expressions to redact")
        self.regexes.setPlaceholderText(r"\bEMP-\d{5}\b")
        self.regexes.setFixedHeight(50)
        wl.addWidget(self.regexes)
        self.keep_partial = QCheckBox(
            "Keep the last 4 digits of SSNs, taxpayer IDs, account and card "
            "numbers, and the year of birth (court filing, FRCP 5.2)")
        wl.addWidget(self.keep_partial)
        row = QHBoxLayout()
        self.case = QCheckBox("Match case")
        self.partial = QCheckBox("Words may be part of longer words")
        row.addWidget(self.case)
        row.addWidget(self.partial)
        row.addStretch(1)
        wl.addLayout(row)
        lay.addWidget(what)

        stamps = QGroupBox("Stamps and clean-up")
        sl = QFormLayout(stamps)
        self.bates_on = QCheckBox("Bates numbers, continuous across the batch")
        self.bates_prefix = QLineEdit("DOC")
        self.bates_prefix.setAccessibleName("Bates prefix")
        self.bates_start = QSpinBox()
        self.bates_start.setRange(0, 999999999)
        self.bates_start.setValue(1)
        self.bates_start.setAccessibleName("First Bates number")
        self.bates_digits = QSpinBox()
        self.bates_digits.setRange(1, 12)
        self.bates_digits.setValue(6)
        self.bates_digits.setAccessibleName("Bates digits")
        b = QHBoxLayout()
        for lab, w in (("Prefix", self.bates_prefix),
                       ("First number", self.bates_start),
                       ("Digits", self.bates_digits)):
            b.addWidget(QLabel(lab))
            b.addWidget(w)
        sl.addRow(self.bates_on)
        sl.addRow("", self._wrap(b))
        self.ret_on = QCheckBox("Retention stamp on every page")
        self.ret_label = QLineEdit("Retain until {retain_until}")
        self.ret_label.setAccessibleName("Retention stamp words")
        self.ret_label.setToolTip("{retain_until} is the date; {date} today's "
                                  "date; {operator} who ran it. For example: "
                                  "CONFIDENTIAL - retain until {retain_until}")
        self.ret_pos = QComboBox()
        self.ret_pos.setAccessibleName("Stamp position")
        for k in cb.POSITIONS:
            self.ret_pos.addItem(k.replace("-", " ").capitalize(), k)
        self.ret_years_btn = QRadioButton("Years from today")
        self.ret_years = QSpinBox()
        self.ret_years.setRange(0, 100)
        self.ret_years.setValue(7)
        self.ret_years.setAccessibleName("Retention years")
        self.ret_date_btn = QRadioButton("Until")
        self.ret_date = QDateEdit(QDate.currentDate().addYears(7))
        self.ret_date.setCalendarPopup(True)
        self.ret_date.setDisplayFormat("yyyy-MM-dd")
        self.ret_date.setAccessibleName("Retention date")
        self.ret_years_btn.setChecked(True)
        r = QHBoxLayout()
        r.addWidget(self.ret_label)
        r.addWidget(self.ret_years_btn)
        r.addWidget(self.ret_years)
        r.addWidget(self.ret_date_btn)
        r.addWidget(self.ret_date)
        r.addWidget(self.ret_pos)
        sl.addRow(self.ret_on)
        sl.addRow("", self._wrap(r))
        self.sanitize = QCheckBox("Remove hidden information (properties, "
                                  "scripts, attachments, hidden text) and "
                                  "prove it")
        self.sanitize.setChecked(True)
        self.strip_job = QCheckBox("Also remove QuantiSheet job data "
                                   "(scales, takeoff)")
        self.ocr = QCheckBox("Read scanned pages (OCR) first, so their "
                             "words can be found and redacted")
        self.allow_scans = QCheckBox("Accept scanned pages with no text "
                                     "(their words can't be checked)")
        sl.addRow(self.sanitize)
        sl.addRow(self.strip_job)
        sl.addRow(self.ocr)
        sl.addRow(self.allow_scans)
        lay.addWidget(stamps)
        for w in (self.bates_on, self.ret_on, self.sanitize,
                  self.ret_years_btn, self.ret_date_btn):
            w.toggled.connect(self._enable)
        self._enable()

        self.bar = QProgressBar()
        self.bar.setVisible(False)
        lay.addWidget(self.bar)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setAccessibleName("Results")
        self.log.setVisible(False)
        lay.addWidget(self.log, 1)

        bb = QDialogButtonBox()
        self.run_btn = bb.addButton("Run", QDialogButtonBox.AcceptRole)
        self.stop_btn = bb.addButton("Stop", QDialogButtonBox.ActionRole)
        self.report_btn = bb.addButton("Open Report",
                                       QDialogButtonBox.ActionRole)
        self.folder_btn = bb.addButton("Open Output Folder",
                                       QDialogButtonBox.ActionRole)
        self.close_btn = bb.addButton(QDialogButtonBox.Close)
        self.stop_btn.setEnabled(False)
        self.report_btn.setEnabled(False)
        self.folder_btn.setEnabled(False)
        self.run_btn.clicked.connect(lambda: self.start())
        self.stop_btn.clicked.connect(self._stop.set)
        self.report_btn.clicked.connect(self.open_report)
        self.folder_btn.clicked.connect(self.open_folder)
        self.close_btn.clicked.connect(self.close)
        lay.addWidget(bb)
        self.timer = QTimer(self)
        self.timer.setInterval(150)
        self.timer.timeout.connect(self._tick)

    # ---- layout helpers ------------------------------------------------------

    def _wrap(self, layout):
        w = QWidget()
        layout.setContentsMargins(0, 0, 0, 0)
        w.setLayout(layout)
        return w

    def _with_browse(self, edit):
        row = QHBoxLayout()
        row.addWidget(edit, 1)
        btn = QPushButton("Browse…")
        btn.setAccessibleName("Browse for " + edit.accessibleName().lower())
        btn.clicked.connect(lambda _c=False, e=edit: self._browse(e))
        row.addWidget(btn)
        return self._wrap(row)

    def _browse(self, edit):
        d = QFileDialog.getExistingDirectory(self, "Choose a folder",
                                             edit.text() or self.src.text())
        if d:
            edit.setText(d)

    def _suggest_out(self, text):
        if text and not self.out.isModified():
            self.out.setText(os.path.normpath(text.rstrip("/\\")) +
                             " - redacted")

    def _enable(self, *_a):
        on = self.bates_on.isChecked()
        for w in (self.bates_prefix, self.bates_start, self.bates_digits):
            w.setEnabled(on)
        on = self.ret_on.isChecked()
        for w in (self.ret_label, self.ret_years_btn, self.ret_date_btn,
                  self.ret_pos):
            w.setEnabled(on)
        self.ret_years.setEnabled(on and self.ret_years_btn.isChecked())
        self.ret_date.setEnabled(on and self.ret_date_btn.isChecked())
        self.strip_job.setEnabled(self.sanitize.isChecked())

    def _use_preset(self, *_a):
        key = self.preset.currentData()
        if not key:
            return
        spec = cb.PRESETS[key]
        for k, b in self.pattern_boxes.items():
            b.setChecked(k in spec["patterns"])
        self.keep_partial.setChecked(spec["keep_partial"])

    def _load_profile(self, _c=False, path=None):
        """Fill the boxes from a rules file. Its fixed boxes and signing
        are kept and used on Run (they have no boxes here)."""
        path = path or QFileDialog.getOpenFileName(
            self, "Rules file", self.src.text(), "Rules (*.json)")[0]
        if not path:
            return None
        try:
            rules, opts = cb.load_profile(path)
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, "Batch Compliance & Redaction", str(e))
            return None
        self.keywords.setPlainText("\n".join(rules.keywords))
        self.regexes.setPlainText("\n".join(rules.regexes))
        i = self.preset.findData(rules.preset or "")
        self.preset.blockSignals(True)
        self.preset.setCurrentIndex(max(0, i))
        self.preset.blockSignals(False)
        for k, b in self.pattern_boxes.items():
            b.setChecked(k in rules.patterns)
        self.keep_partial.setChecked(rules.keep_partial)
        self.ocr.setChecked(opts.ocr)
        self.case.setChecked(rules.case)
        self.partial.setChecked(not rules.whole_word)
        self.bates_on.setChecked(bool(opts.bates_prefix))
        if opts.bates_prefix:
            self.bates_prefix.setText(opts.bates_prefix)
            self.bates_start.setValue(opts.bates_start)
            self.bates_digits.setValue(opts.bates_digits)
        self.ret_on.setChecked(bool(opts.retention_text()))
        if opts.stamp_text:
            self.ret_label.setText(opts.stamp_text)
        if opts.retain_until:
            self.ret_date_btn.setChecked(True)
            self.ret_date.setDate(QDate(opts.retain_until.year,
                                        opts.retain_until.month,
                                        opts.retain_until.day))
        i = self.ret_pos.findData(opts.stamp_position)
        self.ret_pos.setCurrentIndex(max(0, i))
        self.sanitize.setChecked(opts.sanitize)
        self.strip_job.setChecked(opts.strip_job)
        self.allow_scans.setChecked(opts.allow_scans)
        self.operator.setText(opts.operator)
        self._extra = {"boxes": [dict(page=b["page"], rect=list(b["rect"]))
                                 for b in opts.boxes], "sign": opts.sign}
        self.status.setText(f"Rules loaded from {os.path.basename(path)}"
                            + (f", with {len(opts.boxes)} fixed box(es)"
                               if opts.boxes else "")
                            + (", signing each file" if opts.sign else "")
                            + ".")
        self._enable()
        return rules, opts

    # ---- the job -------------------------------------------------------------

    def job(self):
        """(src, out, Rules, Options) from the boxes; ValueError if not
        complete."""
        src, out = self.src.text().strip(), self.out.text().strip()
        if not src or not os.path.isdir(src):
            raise ValueError("Choose the folder with the PDFs.")
        if not out:
            raise ValueError("Choose a folder to save the redacted copies in.")
        lines = lambda w: [ln.strip() for ln in w.toPlainText().splitlines()  # noqa: E731
                           if ln.strip()]
        rules = cb.Rules(
            keywords=lines(self.keywords), regexes=lines(self.regexes),
            patterns=[k for k, b in self.pattern_boxes.items()
                      if b.isChecked()],
            case=self.case.isChecked(),
            whole_word=not self.partial.isChecked(),
            keep_partial=self.keep_partial.isChecked())
        rules.preset = self.preset.currentData() or None
        if rules.empty() and not self._extra.get("boxes"):
            raise ValueError("Tick a pattern or type at least one word or "
                             "expression to redact.")
        until = years = None
        if self.ret_on.isChecked():
            if self.ret_years_btn.isChecked():
                years = self.ret_years.value()
            else:
                until = datetime.date.fromisoformat(
                    self.ret_date.date().toString("yyyy-MM-dd"))
        prefix = None
        if self.bates_on.isChecked():
            prefix = self.bates_prefix.text().strip()
            if not prefix:
                raise ValueError("Type a Bates prefix (such as DOC).")
        opts = cb.Options(
            bates_prefix=prefix, bates_start=self.bates_start.value(),
            bates_digits=self.bates_digits.value(), retain_until=until,
            retain_years=years,
            stamp_text=(self.ret_label.text().strip() or None)
            if self.ret_on.isChecked() else None,
            stamp_position=self.ret_pos.currentData(),
            operator=self.operator.text().strip() or None,
            sanitize=self.sanitize.isChecked(),
            strip_job=self.strip_job.isChecked(),
            allow_scans=self.allow_scans.isChecked(), ocr=self.ocr.isChecked(),
            recursive=self.recursive.isChecked(),
            boxes=self._extra.get("boxes") or (),
            sign=self._extra.get("sign"))
        return src, out, rules, opts

    def start(self, wait=False):
        try:
            src, out, rules, opts = self.job()
            files = cb.list_pdfs(src, opts.recursive,
                                 skip=[out, cb.quarantine_dir(out)])
        except (ValueError, OSError) as e:
            QMessageBox.warning(self, "Batch Compliance & Redaction", str(e))
            return None
        if not files:
            QMessageBox.information(self, "Batch Compliance & Redaction",
                                    "There are no PDFs in that folder.")
            return None
        self._stop.clear()
        self.report = None
        self.run_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.report_btn.setEnabled(False)
        self.folder_btn.setEnabled(False)
        self.bar.setRange(0, len(files))
        self.bar.setValue(0)
        self.bar.setVisible(True)
        self.log.clear()
        self.log.setVisible(True)
        self.status.setText(f"Working on {len(files)} PDF(s)…")

        def progress(i, n, name):
            with self._lock:
                self._state = {"i": i, "n": n, "name": name}

        def work():
            return cb.run(src, out, rules, opts, progress=progress,
                          cancel=self._stop.is_set, files=files)
        if wait:                       # tests: on this thread
            try:
                self._done(work())
            except Exception as e:                        # noqa: BLE001
                self._failed(str(e))
            return self.report
        self.timer.start()
        bg.run(work, self._done, self._failed, self)
        return None

    def _tick(self):
        with self._lock:
            s = dict(self._state)
        self.bar.setValue(s["i"])
        if s["name"]:
            self.status.setText(f"{s['i'] + 1} of {s['n']}: {s['name']}")

    def _finish_ui(self):
        self.timer.stop()
        self.run_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)

    def _done(self, rep):
        self._finish_ui()
        self.report = rep
        self.bar.setValue(self.bar.maximum())
        self.log.setPlainText("\n".join(cb.summary_lines(rep)))
        if rep.all_proven:
            self.status.setText(f"Every file is proven ({len(rep.files)}). "
                                "The report lists each with its SHA-256.")
        else:
            self.status.setText(
                f"{rep.count(cb.PROVEN)} of {len(rep.files)} file(s) proven. "
                "Only the proven ones are in the output folder; the others "
                "are kept beside it in \"" + os.path.basename(rep.quarantine)
                + "\" (don't send those). The reasons are below and in the "
                "report."
                + (" Stopped before the end." if rep.cancelled else ""))
        self.report_btn.setEnabled(bool(rep.manifest_pdf))
        self.folder_btn.setEnabled(True)

    def _failed(self, msg):
        self._finish_ui()
        self.status.setText("The batch couldn't run: " + msg)

    def open_report(self):
        if not (self.report and self.report.manifest_pdf):
            return
        win = self.parent()
        if win is not None and hasattr(win, "open_path"):
            win.open_path(self.report.manifest_pdf)
        else:
            QDesktopServices.openUrl(
                QUrl.fromLocalFile(self.report.manifest_pdf))

    def open_folder(self):
        if self.report:
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.report.out_dir))

    def closeEvent(self, e):                                   # noqa: N802
        self._stop.set()           # the running file finishes, then it stops
        super().closeEvent(e)


def open_dialog(win, show=True):
    start = ""
    v = getattr(win, "_view", None)
    path = getattr(getattr(v, "doc", None), "name", "") if v else ""
    if path and os.path.isfile(path):
        start = os.path.dirname(path)
    dlg = ComplianceBatchDialog(win, start)
    win._compliance_batch = dlg
    if show:
        dlg.show()
    return dlg
