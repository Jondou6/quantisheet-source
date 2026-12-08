"""Review > AI Connection (plan item 7, part 2): keep the AI on this PC
(the default) or use Claude with your own API key."""
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QDialog,
                               QDialogButtonBox, QFormLayout, QLabel,
                               QLineEdit, QPushButton, QRadioButton,
                               QVBoxLayout)

from . import cloud

PRIVACY = ("With Claude on, the AI features send their questions - which "
           "include text from your documents - to Anthropic over the "
           "internet, and Anthropic bills your API key. Drawings themselves "
           "aren't sent, only their text. With the local AI, nothing leaves "
           "this PC.")


class CloudDialog(QDialog):
    def __init__(self, parent=None, tester=None):
        super().__init__(parent)
        self.setWindowTitle("AI Connection")
        self.tester = tester or cloud.test_key
        lay = QVBoxLayout(self)
        self.local = QRadioButton("Local AI on this PC (Ollama) - nothing "
                                  "leaves the computer")
        self.claude = QRadioButton("Claude, with my own API key")
        grp = QButtonGroup(self)
        grp.addButton(self.local)
        grp.addButton(self.claude)
        lay.addWidget(self.local)
        lay.addWidget(self.claude)
        form = QFormLayout()
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.Password)
        self.key.setAccessibleName("Claude API key")
        have = bool(cloud.key())
        self.key.setPlaceholderText("saved (type to replace)" if have else
                                    "sk-ant-... from console.anthropic.com")
        form.addRow("API key:", self.key)
        self.model = QComboBox()
        self.model.setAccessibleName("Claude model")
        for mid, label in cloud.MODELS:
            self.model.addItem(label, mid)
        self.model.setCurrentIndex(max(0, self.model.findData(cloud.model())))
        form.addRow("Model:", self.model)
        lay.addLayout(form)
        note = QLabel(PRIVACY)
        note.setWordWrap(True)
        lay.addWidget(note)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        bb = QDialogButtonBox(QDialogButtonBox.Save |
                              QDialogButtonBox.Cancel)
        self.test_btn = QPushButton("Test the Key")
        bb.addButton(self.test_btn, QDialogButtonBox.ActionRole)
        self.test_btn.clicked.connect(lambda _c=False: self.test())
        bb.accepted.connect(self.save)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        (self.claude if cloud.enabled() else self.local).setChecked(True)
        try:
            cloud.check_allowed()
            self.blocked = ""
        except cloud.CloudError as e:
            self.blocked = str(e)
            self.claude.setEnabled(False)
            self.local.setChecked(True)
            self.status.setText("Claude: " + self.blocked)
        self.claude.toggled.connect(self._sync)
        self._sync()

    def _sync(self):
        on = self.claude.isChecked()
        for w in (self.key, self.model, self.test_btn):
            w.setEnabled(on)

    def _typed_key(self):
        return self.key.text().strip() or None

    def test(self):
        k = self._typed_key() or cloud.key()
        if not k:
            self.status.setText("Type the API key first.")
            return False
        self.status.setText("Asking Claude...")
        try:
            got = self.tester(k, self.model.currentData())
        except cloud.CloudError as e:
            self.status.setText(str(e))
            return False
        self.status.setText(f"The key works ({got} answered).")
        return True

    def save(self):
        if self.claude.isChecked() and not (self._typed_key() or
                                            cloud.key()):
            self.status.setText("Type your Claude API key, or pick the "
                                "local AI.")
            return
        cloud.save("claude" if self.claude.isChecked() else "local",
                   api_key=self._typed_key(),
                   model_id=self.model.currentData())
        self.accept()


def open_dialog(win=None, show=True, tester=None):
    dlg = CloudDialog(win, tester=tester)
    if win is not None:
        win._ai_cloud = dlg
    if show:
        dlg.show()
    return dlg
