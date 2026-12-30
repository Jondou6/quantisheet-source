"""Review > Ask AI to Make Changes and Review > AI Changes (Dec 10, 2026).

Ask: the person types what to change; the AI picked in Review > AI
Connection (the one on this PC unless they chose another) answers with a
list of changes; QuantiSheet checks each against the PDF and shows them
in words with a tick box; Make These Changes makes the ticked ones as one
step in the undo list. Nothing is changed before that button.

AI Changes: everything an AI changed in this PDF - from here or through
the AI connection (app/mcp_server.py) - with Undo for each.

The engine is app/aichange.py.
"""
import logging

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QHBoxLayout,
                               QLabel, QListWidget, QListWidgetItem,
                               QMessageBox, QPlainTextEdit, QPushButton,
                               QVBoxLayout)

from . import aichange

log = logging.getLogger(__name__)

EXAMPLES = ("Examples: “Put a cloud around every place this page says "
            "VERIFY IN FIELD, with the comment RFI needed.”  “Name every "
            "sheet from its title block.”  “Set this page's scale to "
            "1/4\" = 1'-0\".”  “Delete the notes by Roger on this page.”  "
            "“Count every WP on the E sheets and price them from my price "
            "book.”")


def _by():
    from .ai import review
    try:
        return aichange.by_line(review.short_name())
    except Exception:                                     # noqa: BLE001
        return "AI"


def _path_of(win, view=None):
    if view is not None:
        return getattr(view, "_path", None)
    return getattr(win, "_path", None)


def apply_items(win, items, request, by=None, view=None):
    """Make resolve()'s ok items on the window's open PDF (or on `view`,
    another open tab: an AI app working on it through the live link,
    app/ai_live.py): the marks as one step in its undo list, logged for
    AI Changes. Returns the step, or None when there was nothing to do."""
    v = view or win._view
    if v is None:
        return None
    items = [it for it in items if it.get("ok")]
    if not items:
        return None
    by = by or _by()
    doc = v.doc
    path = _path_of(win, view)
    key = aichange.doc_key(doc, path)

    def marks(ms):
        v.undo_label = "AI Changes"
        v.apply_marks(ms)

    def doc_changed(words):
        v.history.snapshot(label="AI: " + words[:60])
        v.mark_dirty()

    step = aichange.apply_live(doc, items, request, by, marks, doc_changed)
    try:
        import os
        aichange.record_step(key, step, os.path.basename(path or ""))
    except Exception:                                     # noqa: BLE001
        log.warning("AI change not logged", exc_info=True)
    _refresh(win, v)
    return step


def _refresh(win, v=None):
    v = v or win._view
    try:
        v._render()
    except Exception:                                     # noqa: BLE001
        v.update()
    try:
        win._refresh_panels()
        bm = getattr(win, "bookmarks", None)
        if bm is not None and hasattr(bm, "refresh"):
            bm.refresh()
    except Exception:                                     # noqa: BLE001
        log.debug("panels not refreshed", exc_info=True)


def undo_step(win, step, view=None):
    """Take a logged step back out of the open PDF, or out of `view`
    (itself a step in the undo list). Returns aichange.undo()'s
    result."""
    v = view or win._view
    doc = v.doc
    key = aichange.doc_key(doc, _path_of(win, view))
    res = aichange.undo(doc, step)
    if res["undone"] or res["partly"]:
        v.history.snapshot(label="Undo AI Change")
        v.mark_dirty()
        _refresh(win, v)
    # nothing left of it (Edit > Undo already took it back): done too
    aichange.mark_undone(key, step["id"], res["partly"])
    return res


class AskDialog(QDialog):
    """`planner(prompt) -> the AI's reply text` and `wait` are for tests."""

    def __init__(self, win, planner=None, wait=False):
        super().__init__(win)
        self.win = win
        self.planner = planner
        self.wait = wait
        self.items = []
        self._raw_actions = []
        self.request = ""
        self.step = None
        self.setWindowTitle("Ask AI to Make Changes")
        self.resize(640, 560)
        lay = QVBoxLayout(self)
        top = QLabel("Type what to change in this PDF. The AI plans the "
                     "changes, you tick the ones to keep, and nothing is "
                     "changed until you press Make These Changes.")
        top.setWordWrap(True)
        lay.addWidget(top)
        self.q = QPlainTextEdit()
        self.q.setPlaceholderText("For example: Put a cloud around every "
                                  "VERIFY IN FIELD on this page")
        self.q.setFixedHeight(84)
        lay.addWidget(self.q)
        ex = QLabel(EXAMPLES)
        ex.setWordWrap(True)
        ex.setStyleSheet("color: palette(mid);")
        lay.addWidget(ex)
        self.privacy = QLabel(self._privacy())
        self.privacy.setWordWrap(True)
        lay.addWidget(self.privacy)
        row = QHBoxLayout()
        self.plan_btn = QPushButton("Plan the Changes")
        self.plan_btn.clicked.connect(lambda: self.plan())
        row.addWidget(self.plan_btn)
        row.addStretch(1)
        lay.addLayout(row)
        self.say = QLabel("")
        self.say.setWordWrap(True)
        lay.addWidget(self.say)
        self.list = QListWidget()
        lay.addWidget(self.list, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        self.go_btn = bb.addButton("Make These Changes",
                                   QDialogButtonBox.ActionRole)
        self.go_btn.setEnabled(False)
        self.go_btn.clicked.connect(lambda: self.make())
        log_btn = bb.addButton("AI Changes…", QDialogButtonBox.ActionRole)
        log_btn.clicked.connect(lambda: open_changes(self.win))
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    @staticmethod
    def _privacy():
        from .ai import review
        try:
            note = review.privacy_note()
            who = review.ai_name(cap=True)
        except Exception:                                 # noqa: BLE001
            note, who = "", "The AI"
        return (f"{who} is sent your request, the list of pages with the "
                "words in each title block, and the page you are on: its "
                f"text and its markups. {note}")

    def plan(self, request=None):
        """Ask the AI for the changes and list them. Returns the checked
        items (resolve()'s), or None."""
        from . import bg
        v = self.win._view
        if v is None:
            self.say.setText("Open a PDF first.")
            return None
        req = (request if request is not None else
               self.q.toPlainText()).strip()
        if not req:
            self.say.setText("Type what to change first.")
            return None
        self.q.setPlainText(req)
        try:
            from . import policy
            policy.check("ai")
        except Exception as e:                            # noqa: BLE001
            self.say.setText(str(e))
            return None
        try:
            prompt = aichange.plan_prompt(v.doc, req, v.page)
        except aichange.ChangeError as e:
            self.say.setText(str(e))
            return None
        self.request = req
        self.list.clear()
        self.items = []
        self.go_btn.setEnabled(False)
        self.plan_btn.setEnabled(False)
        from .ai import review
        self.say.setText(f"<i>Asking {review.ai_name()}…</i>")
        planner = self.planner or (
            lambda pr: review._localrt(pr, json_mode=True))

        def ok(text):
            self.plan_btn.setEnabled(True)
            return self._planned(text)

        def bad(msg):
            self.plan_btn.setEnabled(True)
            self.say.setText(f"No answer from the AI: {msg}")
            return None

        if self.wait:
            try:
                return ok(planner(prompt))
            except Exception as e:                        # noqa: BLE001
                return bad(str(e))
        bg.run(lambda: planner(prompt), ok, bad, self)
        return None

    def _planned(self, text):
        v = self.win._view
        if v is None:
            return None
        try:
            say, actions = aichange.parse_plan(text)
            self._raw_actions = list(actions)
            items = aichange.resolve(v.doc, actions, _by())
        except aichange.ChangeError as e:
            self.say.setText(str(e))
            return None
        self.items = items
        good = [it for it in items if it["ok"]]
        self.list.clear()
        for it in items:
            row = QListWidgetItem(it["text"] if it["ok"] else
                                  f"{it['text']} - can't: {it['error']}")
            if it["ok"]:
                row.setFlags(row.flags() | Qt.ItemIsUserCheckable)
                row.setCheckState(Qt.Checked)
            else:
                row.setFlags(Qt.NoItemFlags)
            self.list.addItem(row)
        if not items:
            self.say.setText((say or "The AI found nothing to change.") +
                             " Nothing was changed.")
        else:
            self.say.setText((say + " " if say else "") +
                             f"<b>{len(good)} change(s) ready</b>" +
                             (f", {len(items) - len(good)} it can't do"
                              if len(good) < len(items) else "") +
                             ". Untick any you don't want.")
        self.go_btn.setEnabled(bool(good))
        return items

    def chosen(self):
        return [it for i, it in enumerate(self.items)
                if it["ok"] and self.list.item(i).checkState() == Qt.Checked]

    def make(self):
        """Make the ticked changes. Returns the logged step, or None."""
        picked = self.chosen()
        if not picked:
            self.say.setText("Tick at least one change.")
            return None
        v = self.win._view
        if v is None:
            return None
        # the PDF may have changed since the plan: check them again
        try:
            again = aichange.resolve(
                v.doc, [self._action_of(it) for it in picked], _by())
        except aichange.ChangeError as e:
            self.say.setText(str(e))
            return None
        ready = [it for it in again if it["ok"]]
        if not ready:
            self.say.setText("The PDF changed since the plan, and none of "
                             "these fit any more. Plan the changes again.")
            return None
        try:
            step = apply_items(self.win, ready, self.request)
        except Exception as e:                            # noqa: BLE001
            log.exception("AI changes not made")
            self.say.setText(f"The changes could not be made "
                             f"({e.__class__.__name__}). Edit > Undo takes "
                             "back anything that was.")
            return None
        self.step = step
        self.list.clear()
        self.items = []
        self.go_btn.setEnabled(False)
        n = len(step["changes"]) if step else 0
        note = ""
        if any(it.get("do") == "add_measurement" for it in ready):
            note = (" The measurements are dashed with an AI badge and "
                    "are in no total until you accept them (Takeoff > "
                    "Check Takeoff).")
        self.say.setText(f"<b>Done: {n} change(s).</b> Edit > Undo takes "
                         "them back, and Review > AI Changes lists them."
                         + note)
        return step

    def _action_of(self, item):
        return self._raw_actions[item["n"] - 1]


class ChangesDialog(QDialog):
    """Everything an AI changed in the open PDF, newest first."""

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.steps = []
        self.setWindowTitle("AI Changes")
        self.resize(620, 480)
        lay = QVBoxLayout(self)
        self.top = QLabel("")
        self.top.setWordWrap(True)
        lay.addWidget(self.top)
        self.list = QListWidget()
        self.list.setWordWrap(True)
        self.list.currentRowChanged.connect(self._picked)
        lay.addWidget(self.list, 1)
        self.note = QLabel("")
        self.note.setWordWrap(True)
        lay.addWidget(self.note)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        self.undo_btn = bb.addButton("Undo This Change",
                                     QDialogButtonBox.ActionRole)
        self.undo_btn.clicked.connect(lambda: self.undo())
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.reload()

    def reload(self):
        v = self.win._view
        self.list.clear()
        self.steps = []
        if v is None:
            self.top.setText("Open a PDF to see what an AI changed in it.")
            self.undo_btn.setEnabled(False)
            return
        key = aichange.doc_key(v.doc, getattr(self.win, "_path", None))
        self.steps = list(reversed(aichange.read_log(key)))
        if not self.steps:
            self.top.setText("No AI has changed this PDF. Review > Ask AI "
                             "to Make Changes makes changes from a typed "
                             "request; an assistant connected to "
                             "QuantiSheet can make them too when you "
                             "allow it.")
        else:
            self.top.setText("What an AI changed in this PDF, newest "
                             "first. Pick one to undo it. The AI's markups "
                             "also carry its name as their author in the "
                             "Markups list.")
        for s in self.steps:
            self.list.addItem(QListWidgetItem(step_text(s)))
        if self.steps:
            self.list.setCurrentRow(0)
        self._picked(self.list.currentRow())

    def _picked(self, row):
        ok = 0 <= row < len(self.steps) and not self.steps[row].get("undone")
        self.undo_btn.setEnabled(bool(ok))

    def undo(self, row=None, confirm=True):
        row = self.list.currentRow() if row is None else row
        if not 0 <= row < len(self.steps) or self.steps[row].get("undone"):
            return None
        step = self.steps[row]
        if confirm and QMessageBox.question(
                self, "AI Changes", "Take this change back out of the "
                "PDF?\n\n" + "\n".join(step.get("changes", [])[:12])) != \
                QMessageBox.Yes:
            return None
        res = undo_step(self.win, step)
        self.reload()
        if res["undone"]:
            self.note.setText("Undone. Edit > Undo puts it back.")
        elif res["partly"]:
            self.note.setText("Partly undone. " + " ".join(res["notes"]))
        else:
            self.note.setText(" ".join(res["notes"]) or
                              "That change was already gone from the PDF.")
        return res


def step_text(s):
    when = str(s.get("at", "")).replace("T", " ")[:16]
    head = f"{when}  {s.get('by') or 'AI'}"
    if s.get("undone"):
        head += "  (partly undone)" if s.get("partly") else "  (undone)"
    lines = [head]
    if s.get("request"):
        lines.append(f"Asked: “{s['request']}”")
    ch = s.get("changes") or []
    lines += [f"  • {c}" for c in ch[:8]]
    if len(ch) > 8:
        lines.append(f"  • and {len(ch) - 8} more")
    return "\n".join(lines)


def open_ask(win, show=True, planner=None, wait=False):
    dlg = AskDialog(win, planner=planner, wait=wait)
    if show:
        dlg.setAttribute(Qt.WA_DeleteOnClose)
        dlg.show()
    return dlg


def open_changes(win, show=True):
    dlg = ChangesDialog(win)
    if show:
        dlg.setAttribute(Qt.WA_DeleteOnClose)
        dlg.show()
    return dlg


def install(win):
    """Keep the list of PDFs this window has open (aichange.note_open), so
    the AI connection leaves them alone. Called once when the menus are
    built."""
    import atexit
    from PySide6.QtCore import QTimer
    state = {"last": None}

    def tick():
        try:
            paths = sorted({getattr(v, "_path", None) or ""
                            for v in win._all_views()} - {""})
        except Exception:                                 # noqa: BLE001
            return
        if paths != state["last"]:
            state["last"] = paths
            aichange.note_open(paths)

    t = QTimer(win)
    t.setInterval(2000)
    t.timeout.connect(tick)
    t.start()
    win._ai_open_timer = t
    win._ai_open_tick = tick
    win.destroyed.connect(lambda *_: aichange.forget_open())
    atexit.register(aichange.forget_open)
    return tick
