"""Review > Connect AI Apps (Dec 29, 2026, gap 7): connect the Cloud AI
or Preset B desktop app to QuantiSheet in one click, test it, and let it
work on the PDFs open here. The engine is app/ai_connect.py (the apps'
settings files and Test Connection) and app/ai_live.py (the live link).
"""
import logging
import threading

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog,
                               QDialogButtonBox, QFileDialog, QGridLayout,
                               QHBoxLayout, QLabel, QLineEdit,
                               QPlainTextEdit, QPushButton, QVBoxLayout)

from . import ai_connect, ai_live, settings

log = logging.getLogger(__name__)

FOLDERS = "ai_connect_folders"
CHANGES = "ai_connect_changes"

INTRO = ("Let a desktop AI app on this computer read your drawings, "
         "markups, takeoff and price database through QuantiSheet, and "
         "mark them up when you ask it to. Click Connect, then restart "
         "that app.\n\nThe connection runs on this computer: QuantiSheet "
         "uploads none of your drawings and opens no network port. The AI "
         "app reads only what you ask it about and sends that to its own "
         "AI service, under its own terms. What it reports, check against "
         "Review > AI Changes: those are QuantiSheet's own figures.")


class ConnectDialog(QDialog):
    def __init__(self, win, tester=None):
        super().__init__(win)
        self.win = win
        self.tester = tester or ai_connect.test
        self.setWindowTitle("Connect AI Apps")
        self.resize(640, 560)
        lay = QVBoxLayout(self)
        intro = QLabel(INTRO)
        intro.setWordWrap(True)
        lay.addWidget(intro)

        from . import policy
        self.blocked = not policy.allowed("ai")
        if self.blocked:
            b = QLabel("<b>Turned off by your IT department (policy "
                       "DisableAI).</b>")
            b.setWordWrap(True)
            lay.addWidget(b)

        grid = QGridLayout()
        self.rows = {}
        for r, app in enumerate(ai_connect.APPS):
            name = QLabel(f"<b>{ai_connect.LABEL[app]}</b>")
            state = QLabel("")
            state.setWordWrap(True)
            go = QPushButton("Connect")
            off = QPushButton("Disconnect")
            go.clicked.connect(lambda _=False, a=app: self.connect_app(a))
            off.clicked.connect(lambda _=False, a=app: self.disconnect_app(a))
            grid.addWidget(name, r, 0)
            grid.addWidget(state, r, 1)
            grid.addWidget(go, r, 2)
            grid.addWidget(off, r, 3)
            self.rows[app] = (state, go, off)
        grid.setColumnStretch(1, 1)
        lay.addLayout(grid)

        self.changes = QCheckBox(
            "Let them make changes when I ask (markups and measurements; "
            "logged in AI Changes and undoable; measurements wait for me)")
        self.changes.setChecked(bool(settings.get(CHANGES, True)))
        self.live = QCheckBox("Let AI apps work on the PDFs open here "
                              "(they see them as on screen and mark them "
                              "as I watch)")
        self.live.setChecked(bool(settings.get(ai_live.SETTING, False)))
        self.live.toggled.connect(self._live_toggled)
        for cb in (self.changes, self.live):
            lay.addWidget(cb)
        frow = QHBoxLayout()
        frow.addWidget(QLabel("Files on disk only from:"))
        self.folders = QLineEdit("; ".join(settings.get(FOLDERS) or []))
        self.folders.setPlaceholderText("any folder (or C:\\Jobs; D:\\Bids)")
        self.folders.setToolTip("PDFs you have open here are always "
                                "allowed. Leave empty for any PDF you "
                                "could open yourself.")
        browse = QPushButton("Add Folder…")
        browse.clicked.connect(self._browse)
        frow.addWidget(self.folders, 1)
        frow.addWidget(browse)
        lay.addLayout(frow)

        self.out = QPlainTextEdit()
        self.out.setReadOnly(True)
        lay.addWidget(self.out, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        self.test_btn = bb.addButton("Test Connection",
                                     QDialogButtonBox.ActionRole)
        self.copy_btn = bb.addButton("Copy the Setup",
                                     QDialogButtonBox.ActionRole)
        self.test_btn.clicked.connect(lambda: self.test())
        self.copy_btn.clicked.connect(self.copy_setup)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._job = None
        self.refresh()

    # -- options
    def folder_list(self):
        return [f.strip() for f in self.folders.text().split(";")
                if f.strip()]

    def _remember(self):
        settings.set(FOLDERS, self.folder_list())
        settings.set(CHANGES, self.changes.isChecked())

    def _browse(self):
        d = QFileDialog.getExistingDirectory(self, "Folder the AI apps may "
                                             "read")
        if d:
            have = self.folder_list()
            if d not in have:
                self.folders.setText("; ".join(have + [d]))
            self.refresh()

    def _live_toggled(self, on):
        ok = ai_live.set_enabled(self.win, on)
        if on and not ok:
            self.say("The live link couldn't be started"
                     + (" (turned off by your IT department)."
                        if self.blocked else "."))
        self.refresh()

    # -- state
    def refresh(self):
        want = ai_connect.entry(self.folder_list(), self.changes.isChecked())
        for app, (state, go, off) in self.rows.items():
            st = ai_connect.status(app)
            if st["error"]:
                words = st["error"]
            elif st["connected"]:
                now = ai_connect.entry(st["folders"], st["allow_changes"])
                if st["stale"] or now["args"] != want["args"]:
                    words = ("Connected, with other settings than below "
                             "(or an older QuantiSheet). Click Update.")
                    go.setText("Update")
                else:
                    words = ("Connected" + (", changes on." if
                                            st["allow_changes"] else
                                            ", read only."))
                    go.setText("Connect Again")
            elif st["installed"]:
                words = "Installed, not connected."
                go.setText("Connect")
            else:
                words = ("Not found on this computer. Connect sets it up "
                         "for when it is installed.")
                go.setText("Connect")
            state.setText(words)
            go.setEnabled(not self.blocked)
            off.setEnabled(st["connected"])
        self.test_btn.setEnabled(not self.blocked)
        self.live.setEnabled(not self.blocked)

    def say(self, text):
        self.out.setPlainText(text)

    # -- actions
    def connect_app(self, app):
        self._remember()
        try:
            files = ai_connect.connect(app, self.folder_list(),
                                       self.changes.isChecked())
        except ai_connect.ConnectError as e:
            self.say(str(e))
            self.refresh()
            return None
        self.refresh()
        self.say(f"{ai_connect.LABEL[app]}: QuantiSheet was added to "
                 + "; ".join(files) + ".\n\nRestart the app (quit it fully, "
                 "then open it again) to load it, then ask it, for "
                 "example: “What PDFs do I have open in QuantiSheet?”\n\n"
                 "Testing the connection…")
        self.test(keep=True)
        return files

    def disconnect_app(self, app):
        try:
            files = ai_connect.disconnect(app)
        except ai_connect.ConnectError as e:
            self.say(str(e))
            return None
        self.refresh()
        self.say(f"{ai_connect.LABEL[app]}: QuantiSheet was taken out of "
                 + ("; ".join(files) if files else "its settings")
                 + ". Restart the app to unload it.")
        return files

    def copy_setup(self):
        self._remember()
        text = ai_connect.setup_text(self.folder_list(),
                                     self.changes.isChecked())
        QApplication.clipboard().setText(text)
        self.say("Copied. Paste it into another AI app's settings for "
                 "local (stdio) MCP servers:\n\n" + text)
        return text

    def test(self, keep=False, wait=False):
        """Test Connection, without holding the window up. wait=True (the
        tests) runs it here and returns the report."""
        if self._job is not None:
            return None
        prefix = self.out.toPlainText() + "\n\n" if keep else ""
        self.say(prefix + "Starting QuantiSheet's AI server as the apps "
                 "will…")
        args = (self.folder_list(), self.changes.isChecked())
        if wait:
            rep = self.tester(*args)
            self._show(prefix, rep)
            return rep
        box = {}
        th = threading.Thread(target=lambda: box.update(
            rep=self._safe_test(*args)), daemon=True)
        th.start()
        self._job = QTimer(self)
        self._job.setInterval(200)

        def poll():
            if "rep" in box:
                self._job.stop()
                self._job = None
                self._show(prefix, box["rep"])
        self._job.timeout.connect(poll)
        self._job.start()
        self.test_btn.setEnabled(False)
        return None

    def _safe_test(self, *args):
        try:
            return self.tester(*args)
        except Exception as e:                            # noqa: BLE001
            log.warning("test connection failed", exc_info=True)
            return {"ok": False, "lines": [f"The test couldn't run "
                                           f"({e.__class__.__name__})."]}

    def _show(self, prefix, rep):
        head = "Test passed." if rep.get("ok") else "Test failed."
        self.say(prefix + head + "\n" + "\n".join(
            "• " + ln for ln in rep.get("lines", [])))
        self.test_btn.setEnabled(not self.blocked)


def open_dialog(win, show=True, tester=None):
    dlg = ConnectDialog(win, tester=tester)
    if show:
        dlg.setAttribute(Qt.WA_DeleteOnClose)
        dlg.show()
    return dlg
