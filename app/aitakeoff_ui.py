"""AI Takeoff dialog (AI > AI Takeoff): read the set, review what will be
taken off on each sheet, run it, read the summary, check the results."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog,
                               QFileDialog, QHBoxLayout,
                               QHeaderView, QLabel, QMessageBox,
                               QPlainTextEdit, QProgressDialog, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout)

import logging

from . import aitakeoff as ait
from . import extnames
from . import takeoff_ask

log = logging.getLogger(__name__)


# the pencil look of an AI proposal lives with the engine (no Qt), so
# the web version draws AI measurements the same way (webapi_auto.py)
PENCIL = ait.PENCIL
_pencil = ait.pencil


class AITakeoffDialog(QDialog):
    COLS = ["Take off", "Sheet", "Title", "Discipline", "Scale", "What"]

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.rows = []
        self.result = None
        self.setWindowTitle("AI Takeoff - Whole Set")
        self.resize(980, 680)
        v = QVBoxLayout(self)
        intro = QLabel(
            "<b>Take off the whole set in one go.</b> QuantiSheet reads every "
            "sheet - its number, title, discipline and scale - and runs the "
            "right takeoff on each: rooms on floor plans; pipe by size and "
            "depth, manholes and structures on civil sheets; pipe runs and "
            "legend fixtures on MEP sheets. Details, sections and schedules "
            "are skipped. Untick any sheet you don't want. Before anything "
            "is drawn you see what it found and pick what to draw; it asks "
            "about rooms it isn't sure of, never draws over your own "
            "takeoff, and each sheet's rooms, walls and counts are their "
            "own Undo step.")
        intro.setWordWrap(True)
        v.addWidget(intro)
        row = QHBoxLayout()
        self.read_btn = QPushButton("1. Read the Set")
        self.read_btn.setObjectName("primary")
        self.read_btn.clicked.connect(self.read)
        self.run_btn = QPushButton("2. Run AI Takeoff")
        self.run_btn.setEnabled(False)
        self.run_btn.clicked.connect(lambda _c=False: self.run())
        # Dec 30 (gaps 41, 37): the AI jobs one after another, each with
        # its own ticket and stop rules, ending with a review
        self.queue_btn = QPushButton("Run as a Queue…")
        self.queue_btn.setEnabled(False)
        self.queue_btn.setToolTip(
            "Pick the AI jobs (walls, doors and windows, rooms, plumbing, "
            "HVAC, electrical, site, structure, envelope and roof) and run "
            "them one after another, each drawn as its own stage, ending "
            "with a review. Each job stops to ask when the set has no "
            "sheets for it or a check figure is more than its limit off.")
        self.queue_btn.clicked.connect(lambda _c=False: self.queue_setup())
        self.check_btn = QPushButton("3. Check Takeoff")
        self.check_btn.setEnabled(False)
        self.check_btn.clicked.connect(self.check)
        from .ai import review
        self.ai_btn = QPushButton("Write Scope Summary "
                                  f"({review.short_name()})")
        self.ai_btn.setEnabled(False)
        self.ai_btn.clicked.connect(self.scope)
        self.book_btn = QPushButton("4. Estimate Workbook (Excel)")
        self.book_btn.setEnabled(False)
        self.book_btn.setToolTip(
            "An estimate workbook by CSI division - SUMMARY, BASE BID and "
            "UNITS & WASTAGE - with the quantities filled in and the rate "
            "columns left for you.")
        self.book_btn.clicked.connect(lambda _c=False: self.workbook())
        self.spec_btn = QPushButton("Read Spec Book…")
        self.spec_btn.setEnabled(False)
        self.spec_btn.setToolTip(
            "Read the project manual (PDF): pipe and duct materials the "
            "drawings don't name, and pipe / duct insulation from its "
            "schedules - each line says which section it came from.")
        self.spec_btn.clicked.connect(lambda _c=False: self.read_spec())
        self.review_btn = QPushButton("Review Queue")
        self.review_btn.setEnabled(False)
        self.review_btn.setToolTip(
            "Everything the AI found that isn't accepted yet - doors, "
            "windows, rooms, areas, schedule rows, a doubtful scale - least "
            "sure first, on its sheet: Accept, Deny or Undo. Items in "
            "review are in no total until you accept them.")
        self.review_btn.clicked.connect(lambda _c=False: self.review())
        for b in (self.read_btn, self.run_btn, self.queue_btn, self.check_btn,
                  self.review_btn, self.ai_btn, self.spec_btn,
                  self.book_btn):
            row.addWidget(b)
        row.addStretch()
        v.addLayout(row)
        # Dec 29 (gaps 8, 14, 15): a second pass, the measuring rules, and
        # taking one whole run off again
        row2 = QHBoxLayout()
        self.pass_btn = QPushButton("Double-Check (Second Pass)")
        self.pass_btn.setEnabled(False)
        self.pass_btn.setToolTip(
            "Works the quantities out a second, independent way - rooms "
            "traced again from a picture of each sheet, tags against the "
            "schedule's QTY column, walls against the rooms, pipe against "
            "the stations - and lists where the two disagree. The list "
            "goes into the Review Queue and can be saved as an RFI list.")
        self.pass_btn.clicked.connect(lambda _c=False: self.second_pass())
        self.pass_save_btn = QPushButton("Save Disagreements…")
        self.pass_save_btn.setEnabled(False)
        self.pass_save_btn.clicked.connect(
            lambda _c=False: self.save_disagreements())
        self.rules_btn = QPushButton("Measuring Rules…")
        self.rules_btn.setToolTip("The rules AI Takeoff measures by (where "
                                  "it measures from), and the ones you can "
                                  "change.")
        self.rules_btn.clicked.connect(lambda _c=False: self.rules())
        self.undo_run_btn = QPushButton("Undo This Run")
        self.undo_run_btn.setEnabled(False)
        self.undo_run_btn.setToolTip(
            "Take everything this run drew off again. Each sheet's rooms, "
            "walls and counts were drawn as their own step, so Ctrl+Z also "
            "takes them off one step at a time.")
        self.undo_run_btn.clicked.connect(lambda _c=False: self.undo_run())
        for b in (self.pass_btn, self.pass_save_btn, self.rules_btn,
                  self.undo_run_btn):
            row2.addWidget(b)
        row2.addStretch()
        # Dec 30 (gap 8 extras): questions on or off, and a rehearsal run
        self.ask_box = QCheckBox("Ask About Unsure Spaces")
        self.ask_box.setToolTip(
            "Stop on rooms with no name or an outline it isn't sure of and "
            "ask (keep, name, fix, skip). Off: they are drawn as found, "
            "for you to check in the Review Queue.")
        self.ask_box.setChecked(self.ask_unsure)
        self.ask_box.toggled.connect(self._set_ask)
        self.rehearse_box = QCheckBox("Rehearsal (Draw Nothing)")
        self.rehearse_box.setToolTip(
            "Run everything - read the set, take off, plan, questions, "
            "checks - and show what a run would add, without drawing "
            "anything. AI Takeoff uses no AI language model either way: its "
            "engines run on this computer.")
        row2.addWidget(self.ask_box)
        row2.addWidget(self.rehearse_box)
        v.addLayout(row2)
        from .takeoff_ask_ui import AskPanel
        self.ask_panel = AskPanel(self)
        self.ask_panel.answered.connect(self._answered)
        v.addWidget(self.ask_panel)
        self.plan_steps = []
        self.questions = []
        self.run_record = None
        self.two_pass = None
        from .wall_options_ui import WallOptions
        self.wall_opts = WallOptions(self)
        v.addWidget(self.wall_opts)
        self.table = QTableWidget(0, len(self.COLS))
        self.table.setHorizontalHeaderLabels(self.COLS)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(
            2, QHeaderView.Stretch)
        v.addWidget(self.table, 3)
        ev = QHBoxLayout()
        self.scale_crop = QLabel()
        self.scale_crop.setToolTip("The printed scale on the sheet")
        self.scale_why = QLabel("Pick a sheet to see where its scale was "
                                "read and how sure it is.")
        self.scale_why.setObjectName("muted")
        self.scale_why.setWordWrap(True)
        ev.addWidget(self.scale_crop)
        ev.addWidget(self.scale_why, 1)
        v.addLayout(ev)
        self.table.currentCellChanged.connect(
            lambda r, *_a: self.show_scale(r))
        self.summary = QPlainTextEdit()
        self.summary.setReadOnly(True)
        self.summary.setPlaceholderText("The summary appears here.")
        v.addWidget(self.summary, 2)
        self.status = QLabel()
        self.status.setObjectName("muted")
        v.addWidget(self.status)

    @property
    def view(self):
        return self.win._view

    def ocr_scans(self, doc):
        """Scanned sheets with no text are made searchable first (Nov 17),
        as one Undo step, so the set can be read in one go. Returns how
        many pages got text; self.ocr_note says what happened."""
        from . import pdfcore, ocr_engine
        self.ocr_note = ""
        pages = ait.ocr_needed(doc)
        if not pages:
            return 0
        if not ocr_engine.engine():
            self.ocr_note = (f" {len(pages)} scanned sheet(s) have no text "
                             "and OCR isn't available in this copy - their "
                             "sheet names and rooms can't be read.")
            return 0
        dlg = QProgressDialog("Reading scanned sheets…", "Skip", 0,
                              len(pages), self)
        dlg.setWindowTitle("AI Takeoff")
        dlg.setMinimumDuration(300)

        def step(n, total):
            dlg.setValue(n)
            dlg.setLabelText(f"Making scanned sheet {n + 1} of {total} "
                             "searchable…")
            QApplication.processEvents()
            return not dlg.wasCanceled()
        skipped = []
        try:
            n = self.win._page_change(
                lambda: pdfcore.make_searchable(doc, pages, progress=step,
                                                skipped=skipped),
                f"AI Takeoff: made {len(pages)} scanned sheet(s) "
                "searchable") or 0
        finally:
            dlg.close()
        self.ocr_note = (f" {n} scanned sheet(s) made searchable first "
                         "(Ctrl+Z takes the text off)." if n else "")
        return n

    def read(self):
        if not self.view:
            return []
        doc = self.view.doc
        try:
            self.ocr_scans(doc)
        except Exception:                                 # noqa: BLE001
            log.warning("OCR before AI Takeoff", exc_info=True)
            self.ocr_note = ""
        dlg = QProgressDialog("Reading sheets…", "Cancel", 0,
                              doc.page_count, self)
        dlg.setWindowTitle("AI Takeoff")
        dlg.setMinimumDuration(300)

        def step(i, n):
            dlg.setValue(i)
            dlg.setLabelText(f"Reading sheet {i + 1} of {n}…")
            QApplication.processEvents()
            return not dlg.wasCanceled()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.rows = ait.plan_set(doc, step)
        finally:
            QApplication.restoreOverrideCursor()
            dlg.close()
        self._fill()
        n = sum(1 for r in self.rows if r["engines"])
        need = sum(1 for r in self.rows if r["wanted"] and not r["engines"])
        self.status.setText(
            f"{len(self.rows)} sheet(s): {n} to take off"
            + (f", {need} need a scale first (Takeoff > Auto Scale or Set "
               "Scale)" if need else "") + "."
            + getattr(self, "ocr_note", ""))
        self.run_btn.setEnabled(n > 0)
        self.queue_btn.setEnabled(n > 0)
        return self.rows

    def _fill(self):
        self.table.setRowCount(len(self.rows))
        for i, r in enumerate(self.rows):
            what = ", ".join(ait.ENGINE_NAMES[e] for e in r["engines"]) \
                or r["note"]
            sc = r["scale"][0] if r["scale"] else \
                ("⚠ odd scale" if r["scale_from"] == "odd" else "—")
            if r["scale_from"] == "read":
                sc += " (read)"
            conf = r.get("scale_conf")
            if isinstance(conf, (int, float)) and (r["scale"] or
                                                   r.get("source") == "scan"):
                sc += f" · {conf:.0f}/100" + (" ⚠ check" if
                                              r.get("scale_review") else "")
            vals = ["", r["number"], r["title"], r["discipline"], sc, what]
            for c, val in enumerate(vals):
                it = QTableWidgetItem(str(val))
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                if c == 0:
                    it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
                    it.setCheckState(Qt.Checked if r["engines"] else
                                     Qt.Unchecked)
                    if not r["engines"]:
                        it.setFlags(it.flags() & ~Qt.ItemIsEnabled)
                if c == 4 and r.get("scale_why"):
                    it.setToolTip("Scale confidence:\n- " +
                                  "\n- ".join(r["scale_why"]))
                self.table.setItem(i, c, it)
        self.table.resizeColumnsToContents()
        self.table.horizontalHeader().setSectionResizeMode(
            2, QHeaderView.Stretch)

    def show_scale(self, i):
        """The sheet's scale evidence: the printed words it was read from
        (a crop of the sheet), the score and the reasons (v3)."""
        from PySide6.QtGui import QPixmap
        self.scale_crop.clear()
        if not 0 <= i < len(self.rows):
            return None
        r = self.rows[i]
        conf = r.get("scale_conf")
        head = (f"Scale {r['scale'][0]}" if r.get("scale") else
                "No scale read") + (f" - confidence {conf:.0f}/100"
                                    if isinstance(conf, (int, float))
                                    else "")
        if r.get("scale_review"):
            head += " - goes to the review queue: its lengths and areas " \
                    "wait until you confirm it"
        self.scale_why.setText(head + "".join(
            f"\n- {w}" for w in r.get("scale_why") or ()))
        rect = r.get("scale_rect")
        if rect and self.view:
            import fitz
            from . import scale_evidence
            try:
                png = scale_evidence.crop_png(self.view.doc[r["page"]],
                                              fitz.Rect(rect))
                pm = QPixmap()
                pm.loadFromData(png, "PNG")
                if pm.width() > 360:
                    pm = pm.scaledToWidth(360)
                self.scale_crop.setPixmap(pm)
            except Exception:                            # noqa: BLE001
                pass
        return r

    def chosen_rows(self):
        out = []
        for i, r in enumerate(self.rows):
            it = self.table.item(i, 0)
            on = it is not None and it.checkState() == Qt.Checked
            out.append(dict(r, engines=r["engines"] if on else []))
        return out

    def _work_copy(self):
        """A separate copy of the drawing for the background thread (the
        window keeps drawing the open one): the file on disk, or the open
        document's bytes when it has unsaved changes."""
        import fitz
        doc = self.view.doc
        name = getattr(doc, "name", "") or ""
        import os
        if name and os.path.isfile(name) and not doc.is_dirty:
            work = fitz.open(name)
        else:
            work = fitz.open("pdf", doc.tobytes())
        ait.strip_ai_marks(work)        # read the drawing, not our marks
        return work

    def run(self, wait=False, timeout=None, rows=None, engines=None):
        """Take off the chosen sheets in the background (Oct 22: on a
        309-sheet plant set the civil pass ran for minutes on the window's
        thread and Windows showed "Not Responding"). The window stays live,
        the progress box shows each sheet and Stop works; the results are
        added to the drawing on this thread at the end, as one Undo.
        `wait` blocks until done (tests). `rows` and `engines` limit the
        run to one job of the queue (ai_queue.py)."""
        import threading
        from PySide6.QtCore import QTimer
        from . import bg
        rows = self.chosen_rows() if rows is None else rows
        if not any(r["engines"] for r in rows):
            self.status.setText("Tick at least one sheet to take off.")
            if self._queue:
                self._job_done(None, 0)
            return None
        try:
            work = self._work_copy()
        except Exception as e:                           # noqa: BLE001
            QMessageBox.warning(self, "AI Takeoff",
                                f"Couldn't read the drawing: {e}")
            return None
        state = {"k": 0, "n": 1, "text": "Starting…", "stop": False,
                 "done": None}
        dlg = QProgressDialog("Starting…", "Stop", 0, 1, self)
        dlg.setWindowTitle("AI Takeoff")
        dlg.setMinimumDuration(0)
        dlg.setAutoClose(False)
        dlg.setAutoReset(False)
        dlg.canceled.connect(lambda: state.__setitem__("stop", True))
        self.run_btn.setEnabled(False)
        self.read_btn.setEnabled(False)
        lock = threading.Lock()

        def step(k, n, text):                 # worker thread: no Qt here
            with lock:
                state.update(k=k, n=max(1, n), text=text)
            return not state["stop"]

        def job():
            try:
                return ait.run(work, rows, step, engines=engines)
            finally:
                try:
                    work.close()
                except Exception:                        # noqa: BLE001
                    pass

        timer = QTimer(self)

        def poll():
            with lock:
                k, n, text = state["k"], state["n"], state["text"]
            dlg.setMaximum(n)
            dlg.setValue(min(k, n))
            dlg.setLabelText(text + ("\nStopping after this step…"
                                     if state["stop"] else ""))
        timer.timeout.connect(poll)
        timer.start(200)

        def finish(res=None, err=None):
            timer.stop()
            dlg.close()
            self.read_btn.setEnabled(True)
            self.run_btn.setEnabled(True)
            state["done"] = True
            if err is not None:
                import logging
                logging.getLogger(__name__).error("AI takeoff failed: %s",
                                                  err)
                QMessageBox.warning(self, "AI Takeoff",
                                    f"AI Takeoff stopped: {err}\n\nNothing "
                                    "was added. The details are in the log.")
                if self._queue:
                    self._queue_end(f"the job failed: {err}")
                return None
            return self._apply(rows, res)

        bg.run(job, lambda res: finish(res), lambda e: finish(err=e), self)
        if wait:
            import time
            t0 = time.time()
            # follow the job (a big set takes 15 min or more); a caller that
            # gives a timeout gets an error, never an empty result
            while state["done"] is None:
                if timeout is not None and time.time() - t0 > timeout:
                    raise TimeoutError(
                        f"AI Takeoff still running after {timeout:.0f} s")
                QApplication.processEvents()
                time.sleep(0.02)
        return self.result if wait else None

    def _apply(self, rows, res):
        """GUI thread: add the takeoff to the drawing (one Undo)."""
        from . import assemblies, measure_rules
        try:
            measure_rules.stamp(res, self.view.doc)   # the rule (gap 15, 31)
        except Exception:                                 # noqa: BLE001
            log.warning("measuring rules not stamped", exc_info=True)
        marks = [(p, "set_scale", {"ppu": ppu, "unit": unit, "name": label})
                 for p, label, ppu, unit in res["scales"]]
        # a second run doesn't add what the first one already put there
        # (v3): its measurements are split into new matches and those
        # already on the drawing (locked); the person picks from the new
        from . import rerun
        # names you gave AI items before (rename / Move to Item) are used
        # straight away (Nov 1, name_memory)
        from . import name_memory
        try:
            renamed = name_memory.rename_marks(res["marks"])
            name_memory.rename_result(res, renamed)
        except Exception:                                 # noqa: BLE001
            renamed = {}
        res["renamed"] = renamed
        # zones drawn on the sheets: only what's inside "only here", never
        # what's inside "leave out" (Nov 1, zones.py)
        from . import zones
        try:
            res["marks"], zdrop = zones.filter_marks(self.view.doc,
                                                     res["marks"])
            zones.filter_result(self.view.doc, res, zdrop)
        except Exception:                                 # noqa: BLE001
            zdrop = []
        res["zoned_out"] = len(zdrop)
        pencil = _pencil(res["marks"])
        sp = rerun.split(self.view.doc, pencil)
        # an exact repeat the shape match left over (the engine drew the
        # same thing twice) isn't offered as new either
        fresh, dup = ait.skip_repeats(self.view.doc, sp["new"])
        if dup:
            sp["new"] = fresh
        carried = rerun.carry_decisions(self.result, res) \
            if self.result else {"locked": []}
        keep = {id(m) for m in sp["new"]} | {id(m) for m in sp["other"]}
        if sp["previous"] or carried["locked"]:
            from .rerun_ui import RerunDialog
            dlg = RerunDialog(self, sp, carried)
            if not self.confirm_rerun(dlg):
                self.status.setText("Run again cancelled - nothing was "
                                    "added; the drawing is as it was.")
                return None
            keep = {id(m) for m in dlg.chosen()} | \
                {id(m) for m in sp["other"]}
        new, repeats = ait.skip_repeats(
            self.view.doc, [m for m in pencil if id(m) in keep])
        repeats += len(sp["previous"]) + dup
        self.last_split = {"new": len(sp["new"]),
                           "previous": len(sp["previous"]),
                           "added": sum(1 for m in new if m in sp["new"]),
                           "locked_decisions": len(carried["locked"])}
        # never over the person's own takeoff (gap 8)
        try:
            new, held = takeoff_ask.guard_own(self.view.doc, new)
        except Exception:                                 # noqa: BLE001
            log.warning("own-takeoff guard", exc_info=True)
            held = []
        res["held_own"] = held
        # the plan before anything is drawn, and what to ask (gap 8)
        steps = takeoff_ask.plan(new, rows)
        chosen = self.confirm_plan(steps, held)
        if chosen is None:
            self.status.setText("Nothing was drawn - the drawing is as it "
                                "was. Run again to see the list again.")
            if self._queue:
                self._job_done(res, 0)
            return None
        self.plan_steps = steps
        self.questions = takeoff_ask.questions(steps, chosen) \
            if self.ask_unsure else []
        try:                 # a possible cost on each question (gap 8)
            from . import qcost
            self.rates = qcost.rates(self.view.doc)
            qcost.price_questions(self.view.doc, self.questions, self.rates)
        except Exception:                                 # noqa: BLE001
            log.info("question costs", exc_info=True)
            self.rates = {}
        if self.rehearse_box.isChecked():
            return self._rehearsal(rows, res, steps, chosen, repeats)
        queue = takeoff_ask.draw_list(steps, chosen)
        self.run_record = takeoff_ask.RunRecord(self.view.history.pos)
        self._drawing = {"rows": rows, "res": res, "queue": queue, "n": 0,
                         "repeats": repeats, "renamed": renamed,
                         "zdrop": zdrop, "asked": set()}
        self.status.setText(f"Adding {sum(len(m) for _l, m in queue):,} "
                            "measurement(s)…")
        if marks:
            self._draw_step("AI Takeoff: sheet scales", marks)
        for a in res["assemblies"].values():
            assemblies.set_job_assembly(self.view.doc, a)
        return self._draw_on()

    def _rehearsal(self, rows, res, steps, chosen, repeats):
        """Rehearsal: what a run would add, and draws nothing."""
        from . import qcost
        picked = [s for s in steps if chosen is None or s["key"] in chosen]
        n = sum(s["n"] for s in picked)
        out = ["Rehearsal - nothing was drawn; the drawing is as it was. "
               "AI Takeoff used no AI language model (its engines run on "
               "this computer).",
               f"A run would add {n:,} measurement(s) in {len(picked)} "
               f"step(s):"]
        out += [f"  - {s['sheet']}: {takeoff_ask.describe(s)}" for s in picked]
        if repeats:
            out.append(f"{repeats:,} already on the drawing would be left "
                       "out.")
        qs = self.questions
        if qs:
            costed = [q for q in qs if q.get("cost")]
            out.append(f"It would ask about {len(qs)} space(s)"
                       + (f", {len(costed)} with a possible cost (largest "
                          f"first):" if costed else ":"))
            for q in sorted(qs, key=lambda q: -(q.get("cost") or 0))[:20]:
                c = qcost.cost_text(q.get("cost"))
                out.append(f"  ? {q['sheet']}: {q['group'] or 'a space'} - "
                           f"{q['why']}" + (f" ({c})" if c else ""))
        out += self.after_lines(rows, res)
        self.summary.setPlainText("\n".join(out))
        self.status.setText("Rehearsal done - nothing was drawn. Untick "
                            "Rehearsal and run again to draw it.")
        self.rehearsal = {"steps": picked, "questions": qs, "lines": out}
        if self._queue:
            self._job_done(res, 0)
        return {"rehearsal": True, "lines": out}

    def _draw_step(self, label, marks):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.view.undo_label = label
            n = self.view.apply_marks(marks) if marks else 0
        finally:
            self.view.undo_label = None
            QApplication.restoreOverrideCursor()
        self._drawing["n"] += n
        self.run_record.add(self.view.history, label)
        return n

    def _draw_on(self):
        """Draw the next steps; stop at a step with questions while the
        window is showing (the answers carry on), else finish."""
        st = self._drawing
        while st["queue"]:
            label, ms = st["queue"].pop(0)
            self._draw_step(label, ms)
            ids = {id(m) for m in ms}
            st["asked"] |= ids
            if self._next_question() is not None:
                return self.result
        return self._finish_draw()

    def _next_question(self):
        """The first unanswered question on what is drawn so far, shown on
        the sheet (None when there is none, or nobody to ask)."""
        st = self._drawing
        open_q = [q for q in self.questions if q["answer"] is None and
                  id(q["mark"]) in st["asked"]]
        if not open_q:
            self.ask_panel.hide()
            return None
        if not self.isVisible():
            takeoff_ask.answer_rest(self.questions, "keep")
            return None
        q = open_q[0]
        i = self.questions.index(q)
        self.ask_panel.show_question(q, i, len(self.questions))
        try:
            self._show_mark(q["mark"])
        except Exception:                                 # noqa: BLE001
            log.info("showing the space asked about", exc_info=True)
        return q

    def _show_mark(self, mark):
        import fitz
        from . import annotate
        p, _k, pl = mark
        v = self.view
        if v.page != p:
            v.go_to(p)
        pts = [fitz.Point(x, y) for x, y in pl.get("pts") or ()]
        if pts and hasattr(self.win, "zoom_to_rect"):
            r = fitz.Rect(pts[0], pts[0])
            for q in pts[1:]:
                r |= q
            r = annotate.from_page(v.doc[p], r)
            pad = max(r.width, r.height) * 0.8 + 40
            self.win.zoom_to_rect(r + (-pad, -pad, pad, pad))

    def answer(self, choice, name=""):
        """Answer the question showing (tests call this; the panel's
        buttons do too). Returns the question answered."""
        st = getattr(self, "_drawing", None)
        if not st:
            return None
        open_q = [q for q in self.questions if q["answer"] is None and
                  id(q["mark"]) in st["asked"]]
        if not open_q:
            return None
        q = open_q[0]
        rest = choice in ("keep_rest", "skip_rest")
        base = {"keep_rest": "keep", "skip_rest": "skip"}.get(choice, choice)
        try:
            takeoff_ask.answer(q, base, name)
        except ValueError as e:
            self.status.setText(str(e))
            return None
        self._act_on(q)
        if rest:
            later = [x for x in self.questions if x["answer"] is None]
            takeoff_ask.answer_rest(self.questions, base)
            for x in later:
                if id(x["mark"]) in st["asked"]:
                    self._act_on(x)
            # steps not drawn yet: their skipped spaces are left out
            if base == "skip":
                drop = {id(x["mark"]) for x in later}
                st["queue"] = [(lab, [m for m in ms if id(m) not in drop])
                               for lab, ms in st["queue"]]
                st["queue"] = [(lab, ms) for lab, ms in st["queue"] if ms]
        if self._next_question() is None:
            self._draw_on()
        return q

    def _answered(self, choice, name):
        self.answer(choice, name)

    def _act_on(self, q):
        """Put an answer on the drawing: a name, or the space taken off."""
        if q["answer"] not in ("name", "skip"):
            return
        tag = takeoff_ask.find_drawn(self.view.doc, q["mark"])
        if not tag:
            return
        p = q["page"]
        if q["answer"] == "skip":
            self._draw_step(f"AI Takeoff: skipped {q['group'] or 'a space'}",
                            [(p, "delete_annot", {"target": tag})])
        else:
            self._draw_step(f"AI Takeoff: named {q['name']}",
                            [(p, "set_annot", {"target": tag,
                                               "group": q["name"]})])

    def _finish_draw(self):
        st = self._drawing
        rows, res, n = st["rows"], st["res"], st["n"]
        repeats, renamed, zdrop = st["repeats"], st["renamed"], st["zdrop"]
        self.ask_panel.hide()
        self.result = res
        self.rows = rows
        # quantities worked out, not drawn, go to the Estimate panel
        # (Nov 17): a re-run of these sheets replaces them
        self._ai_pages = [r["page"] for r in rows if r.get("engines")]
        self.store_quantities()
        unit = next((r["scale"][2] for r in rows if r["scale"]), "ft")
        self.summary.setPlainText(ait.summary_text(rows, res, unit) + (
            "\n\n" + "\n".join(self.after_lines(rows, res))))
        stopped = "Stopped before the end." in res.get("problems", [])
        self.status.setText(
            ("Stopped early - " if stopped else "Done - ")
            + f"added {n:,} measurement(s) and scale(s)"
            + (f" ({repeats:,} already on the drawing from an earlier run "
               "left out)" if repeats else "")
            + (f"; {len(renamed)} item name(s) you used before applied"
               if renamed else "")
            + (f"; {len(zdrop):,} left out by your zones" if zdrop else "")
            + ". Each sheet's rooms, walls and counts are their own Undo "
            "step; Undo This Run takes them all off. Next: 3. Check "
            "Takeoff, or see the Quantities panel.")
        self.check_btn.setEnabled(n > 0)
        self.review_btn.setEnabled(n > 0 or bool(res.get("review")))
        self.ai_btn.setEnabled(True)
        self.book_btn.setEnabled(True)
        self.spec_btn.setEnabled(True)
        self.pass_btn.setEnabled(True)
        self.undo_run_btn.setEnabled(bool(self.run_record and
                                          self.run_record.steps))
        from . import measure_rules
        try:
            measure_rules.write_linesources(self.view.doc, res)
        except Exception:                                 # noqa: BLE001
            log.info("line sources", exc_info=True)
        if hasattr(self.win, "qty_dock"):
            self.win.qty_dock.show()
        if self._queue:
            self._job_done(res, n)
        return res

    # ---- the AI job queue (gaps 41, 37) ---------------------------------
    _queue = None

    def queue_setup(self):
        """Run as a Queue: pick the jobs and their stop rules, then run."""
        from . import ai_queue
        from .takeoff_ask_ui import QueueDialog
        rows = self.chosen_rows()
        dlg = QueueDialog(self, rows, ai_queue.load())
        if dlg.exec() != QDialog.Accepted:
            return None
        cfg = dlg.cfg()
        ai_queue.save(cfg)
        return self.run_queue(cfg)

    def run_queue(self, cfg=None, wait=False):
        """Run the picked jobs one after another, each drawn as its own
        stage, ending with the review; stop and ask by each job's rules.
        Returns the queue's record when `wait`."""
        from . import ai_queue
        cfg = cfg or ai_queue.load()
        rows = self.chosen_rows()
        if not any(r["engines"] for r in rows):
            self.status.setText("Tick at least one sheet to take off.")
            return None
        self._queue = {"jobs": ai_queue.picked(cfg), "i": 0, "done": [],
                       "cfg": cfg, "rows": rows, "wait": wait,
                       "ended": None, "lines": []}
        self._queue_next()
        if wait:
            import time
            while self._queue and self._queue["ended"] is None:
                QApplication.processEvents()
                time.sleep(0.02)
        return self.queue_record

    queue_record = None

    def queue_ask(self, stop):
        """A stop rule fired: 'continue', 'skip' or 'stop' (tests replace
        this; with the window hidden the queue carries on, noting it)."""
        if not self.isVisible():
            return "skip" if stop["kind"] == "missing" else "continue"
        box = QMessageBox(self)
        box.setWindowTitle("AI Job Queue")
        box.setText(stop["why"])
        box.setInformativeText("This job's stop rule asks before going on.")
        go = None
        if stop["kind"] == "missing":
            skip = box.addButton("Skip This Job", QMessageBox.AcceptRole)
        else:
            go = box.addButton("Carry On", QMessageBox.AcceptRole)
            skip = None
        halt = box.addButton("Stop the Queue", QMessageBox.RejectRole)
        box.exec()
        b = box.clickedButton()
        if b is halt:
            return "stop"
        return "skip" if b is skip else "continue"

    def _queue_next(self):
        from . import ai_queue
        q = self._queue
        if q is None:
            return
        if q["i"] >= len(q["jobs"]):
            return self._queue_end()
        job = q["jobs"][q["i"]]
        t = ai_queue.ticket(job, q["rows"], q["cfg"])
        q["ticket"] = t
        self.status.setText(f"Queue {q['i'] + 1} of {len(q['jobs'])}: "
                            + ai_queue.ticket_text(t))
        if job == ai_queue.REVIEW:
            q["done"].append({"ticket": t, "stops": []})
            if self.result:
                self.second_pass(wait=q["wait"])
            return self._queue_end()
        stop = ai_queue.missing(t)
        if stop:
            choice = self.queue_ask(stop) if stop["ask"] else "skip"
            stop["choice"] = choice
            if choice == "stop":
                q["done"].append({"ticket": t, "stops": [stop]})
                return self._queue_end(stop["why"])
            q["done"].append({"ticket": t, "skipped": "no sheets for it",
                              "stops": [stop]})
            q["i"] += 1
            return self._queue_next()
        self.run(rows=ai_queue.job_rows(job, q["rows"]),
                 engines=t["engines"])

    def _job_done(self, res, added):
        """A job of the queue has been drawn: check its figures against
        its stop rules, then the next job."""
        from . import ai_queue
        q = self._queue
        if q is None:
            return
        t = q.get("ticket")
        stops = ai_queue.after(t, res or {}) if t else []
        rec = {"ticket": t, "added": added, "stops": stops,
               "summary": self.summary.toPlainText()}
        q["done"].append(rec)
        for s in stops:
            s["choice"] = self.queue_ask(s)
            if s["choice"] == "stop":
                return self._queue_end(s["why"])
        q["i"] += 1
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0, self._queue_next)

    def _queue_end(self, why=None):
        from . import ai_queue
        q = self._queue
        if q is None:
            return None
        lines = ai_queue.report(q["done"])
        if why:
            lines.append(f"The queue stopped: {why}")
        q["ended"] = why or "done"
        q["lines"] = lines
        parts = [f"== {d['ticket']['title']} ==\n{d['summary']}"
                 for d in q["done"] if d.get("summary")]
        from . import two_pass
        reviewed = bool(q["done"]) and q["done"][-1]["ticket"]["job"] == \
            ai_queue.REVIEW and self.two_pass
        if parts:
            self.summary.setPlainText("\n\n".join(parts + [
                "\n".join(two_pass.summary_lines(self.two_pass))
                if reviewed else "", "\n".join(lines)]).strip())
        else:
            self.summary.appendPlainText("\n" + "\n".join(lines))
        self.status.setText("Queue stopped - " + why if why else
                            "Queue done - every job drawn as its own step, "
                            "then reviewed.")
        self.queue_record = q
        self._queue = None
        return q

    # ---- plan, ask, undo (gap 8) ----------------------------------------
    @property
    def ask_unsure(self):
        """Questions on or off (a setting, so it holds between runs)."""
        from . import settings
        return bool(settings.get("ai_ask_questions", True))

    @ask_unsure.setter
    def ask_unsure(self, on):
        from . import settings
        settings.set("ai_ask_questions", bool(on))
        box = getattr(self, "ask_box", None)
        if box is not None and box.isChecked() != bool(on):
            box.setChecked(bool(on))

    def _set_ask(self, on):
        self.ask_unsure = on


    def confirm_plan(self, steps, held):
        """The ticked steps' keys, or None to draw nothing. With the window
        hidden (scripts, tests) everything is drawn; tests replace this."""
        if not steps:
            return set()
        if not self.isVisible():
            return {s["key"] for s in steps}
        from .takeoff_ask_ui import PlanDialog
        dlg = PlanDialog(self, steps, held, ask=self.ask_unsure)
        if dlg.exec() != QDialog.Accepted:
            return None
        self.ask_unsure = dlg.ask_box.isChecked()
        return dlg.chosen()

    def undo_run(self):
        """Take this run's drawing steps off again (only while they are
        still the newest; returns how many steps were undone)."""
        from . import history
        rec = self.run_record
        if rec is None or self.view is None:
            return 0
        k = rec.steps_to_undo(self.view.history)
        if not k:
            self.status.setText(
                "Can't take the whole run off in one go - the drawing was "
                "changed since. Edit > Undo History goes back step by step.")
            return 0
        history.go_back(self.win, k)
        self.run_record = None
        self.undo_run_btn.setEnabled(False)
        self.status.setText(f"Took this run off again ({k} step(s)). "
                            "Ctrl+Y puts it back.")
        return k

    def after_lines(self, rows, res):
        """The summary's checks after drawing: sheets nothing was taken
        from, counts across disciplines (gap 13), what was held back over
        your own takeoff, and the rules measured by (gap 15)."""
        from . import measure_rules, sheet_check
        out = []
        try:
            out += sheet_check.report(rows, res, self.view.doc
                                      if self.view else None)
        except Exception:                                 # noqa: BLE001
            log.warning("sheet coverage check", exc_info=True)
        held = takeoff_ask.held_text(res.get("held_own") or [])
        if held:
            out.append(held)
        asked = [q for q in self.questions if q["answer"]]
        if asked:
            c = {}
            for q in asked:
                c[q["answer"]] = c.get(q["answer"], 0) + 1
            out.append("Spaces asked about: " + ", ".join(
                f"{n} {dict(keep='kept', name='named', skip='skipped', edit='to fix').get(k, k)}"
                for k, n in c.items()) + ".")
        out += measure_rules.summary_lines(res)
        return out

    # ---- second pass (gap 14) ----------------------------------------------
    def second_pass(self, wait=False):
        """Pass B in the background, then the disagreements: in the
        summary and the Review Queue. Returns the comparison when `wait`."""
        from . import bg, two_pass
        if not self.result or self.view is None:
            return None
        rows = self.rows
        try:
            work = self._work_copy()
        except Exception as e:                           # noqa: BLE001
            QMessageBox.warning(self, "AI Takeoff",
                                f"Couldn't read the drawing: {e}")
            return None
        self.pass_btn.setEnabled(False)
        self.status.setText("Second pass: tracing the rooms again from a "
                            "picture of each sheet…")
        box = {"done": None}

        def job():
            try:
                return two_pass.second_pass(work, rows)
            finally:
                try:
                    work.close()
                except Exception:                        # noqa: BLE001
                    pass

        def done(res_b=None, err=None):
            self.pass_btn.setEnabled(True)
            box["done"] = True
            if err is not None:
                log.error("second pass failed: %s", err)
                res_b = None
            sheets = {r["page"]: r["number"] or f"page {r['page'] + 1}"
                      for r in rows}
            cmp_ = two_pass.compare(self.result, res_b, sheets=sheets)
            try:             # a possible cost on each (gap 8 extras)
                from . import qcost
                qcost.price_differ(self.view.doc, cmp_["differ"])
            except Exception:                            # noqa: BLE001
                log.info("disagreement costs", exc_info=True)
            self.two_pass = cmp_
            added = two_pass.to_review(self.result, cmp_["differ"])
            self.summary.appendPlainText(
                "\n" + "\n".join(two_pass.summary_lines(cmp_)) + (
                    "\n(the rooms couldn't be traced a second time: "
                    f"{err})" if err is not None else ""))
            self.status.setText(
                f"Second pass: {cmp_['agree']} agree, {len(cmp_['differ'])} "
                "to check" + (f" - {added} added to the Review Queue"
                              if added else "") + ".")
            self.pass_save_btn.setEnabled(bool(cmp_["differ"]))
            self.review_btn.setEnabled(True)
            return cmp_
        bg.run(job, lambda r: done(r), lambda e: done(err=e), self)
        if wait:
            import time
            while box["done"] is None:
                QApplication.processEvents()
                time.sleep(0.02)
            return self.two_pass
        return None

    def save_disagreements(self, path=None):
        """The disagreement list as an Excel RFI list."""
        import os
        from . import two_pass
        if not self.two_pass:
            return None
        if path is None:
            src = getattr(self.view.doc, "name", "") or ""
            stem = os.path.splitext(os.path.basename(src))[0] or "Takeoff"
            path, _f = QFileDialog.getSaveFileName(
                self, "Save Disagreements", f"{stem} - Two-pass check.xlsx",
                "Excel workbook (*.xlsx)")
            if not path:
                return None
        try:
            two_pass.write_xlsx(path, self.two_pass)
        except OSError as e:
            QMessageBox.warning(self, "Save Disagreements",
                                f"Couldn't save the list:\n{e}")
            return None
        self.status.setText(f"Saved {len(self.two_pass['differ'])} "
                            f"question(s) to {path}")
        return path

    def rules(self):
        from .takeoff_ask_ui import open_rules
        return open_rules(self.win)

    def store_quantities(self):
        """Keep the result's taken-off quantities in the PDF and refresh
        the Estimate panel; returns how many are stored."""
        from . import ai_quantities
        if not self.result or self.view is None or self.view.doc is None:
            return 0
        try:
            n = ai_quantities.store(self.view.doc, self.result,
                                    getattr(self, "_ai_pages", None))
        except Exception:                                 # noqa: BLE001
            log.warning("AI quantities not stored", exc_info=True)
            return 0
        est = getattr(self.win, "estimate", None)
        if est is not None and hasattr(est, "refresh"):
            try:
                est.refresh()
            except Exception:                             # noqa: BLE001
                log.info("estimate refresh", exc_info=True)
        return n

    def confirm_rerun(self, dlg):
        """Show the run-again choice (tests replace this)."""
        return dlg.exec() == QDialog.Accepted

    def check(self):
        self.win.check_takeoff()

    def review(self, show=True):
        """One review queue (v3): the AI's measurements not accepted yet
        and the CHECK items, least sure first (review_ui.ReviewQueueDialog;
        the old CHECK-items-only ReviewDialog is still there for others)."""
        from . import review as rv, settings
        from .review_ui import ReviewQueueDialog as ReviewDialog
        if not self.result:
            return None

        def changed():
            c = rv.counts(self.result)
            self.store_quantities()
            self.status.setText(
                f"Review: {c['accepted']} accepted, {c['fixed']} fixed, "
                f"{c['deleted']} deleted, {c['left']} still to check. The "
                "Estimate panel follows; make the Estimate Workbook again "
                "to carry them there.")
        dlg = ReviewDialog(self.win, self.result,
                           who=settings.author() or "reviewer",
                           on_change=changed)
        if show:
            dlg.show()
        self._review_dlg = dlg
        return dlg

    def scope(self):
        if not self.result:
            return ""
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            text = ait.narrative(self.rows, self.result)
        finally:
            QApplication.restoreOverrideCursor()
        if not text:
            QMessageBox.information(
                self, "AI Takeoff", "The local AI model isn't running. "
                "Install the local AI runtime (Help Center > AI) and run: "
                f"{extnames.LOCAL_AI_CLI} pull "
                "llama3.2 - the takeoff itself doesn't need it.")
            return ""
        self.summary.appendPlainText("\n--- Scope summary (AI) ---\n" + text)
        return text

    def workbook(self, path=None):
        """Save the takeoff as an estimate workbook (xlsx); returns the
        path, or None when cancelled."""
        import os
        from . import estimate_book
        if not self.result:
            return None
        src = getattr(self.view.doc, "name", "") or ""
        stem = os.path.splitext(os.path.basename(src))[0] or "Takeoff"
        if path is None:
            path, _f = QFileDialog.getSaveFileName(
                self, "Estimate Workbook", f"{stem} - Estimate.xlsx",
                "Excel workbook (*.xlsx)")
            if not path:
                return None
        gsf = next((q["qty"] for q in self.result.get("quantities") or ()
                    if q.get("name") == "Gross floor area"), None)
        lines = estimate_book.collect(self.rows, self.result)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            info = estimate_book.write(path, lines, project=stem, gsf=gsf)
        except OSError as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, "Estimate Workbook",
                                f"Couldn't save the workbook:\n{e}")
            return None
        QApplication.restoreOverrideCursor()
        self.status.setText(
            f"Estimate workbook saved: {info['lines']} line(s) in "
            f"{info['divisions']} division(s), {info['review']} to check "
            f"(shaded). Rates are left blank for you - {path}")
        return path

    def read_spec(self, path=None):
        """Read a spec book PDF into the takeoff (materials, insulation).
        Returns the number of lines added, or None when cancelled."""
        import fitz
        from . import spec_materials
        if not self.result:
            return None
        if path is None:
            path, _f = QFileDialog.getOpenFileName(
                self, "Spec Book", "", "PDF (*.pdf)")
            if not path:
                return None
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            with fitz.open(path) as sd:
                sp = spec_materials.Spec.from_pdf(sd)
            n = ait.spec_quantities(self.result, sp)
        except Exception as e:                            # noqa: BLE001
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, "Spec Book",
                                f"Couldn't read the spec book:\n{e}")
            return None
        QApplication.restoreOverrideCursor()
        mats = len(self.result.get("materials") or {})
        self.status.setText(
            f"Spec book read: {len(sp.sections)} section(s); materials for "
            f"{mats} pipe / duct line(s), {n} insulation line(s) added. "
            "They go into the Estimate Workbook.")
        return n
