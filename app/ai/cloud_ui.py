"""Review > AI Connection: keep the AI on this PC (the default), use
Cloud AI with your own key (plan item 7, part 2), or another AI service
with your own key - a preset service, any address that
takes the common chat request, or an AI program on this PC (Dec 7)."""
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QDialog,
                               QDialogButtonBox, QFormLayout, QGroupBox,
                               QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QRadioButton, QVBoxLayout)

from .. import extnames, policy
from . import cloud, compat

PRIVACY = ("With Cloud AI on, the AI features send their questions - which "
           "include text from your documents - to the cloud AI provider over the "
           "internet, and the cloud AI provider bills your API key. Drawings themselves "
           "aren't sent, only their text. With the local AI, nothing leaves "
           "this PC.")
PRIVACY_OTHER = ("With another AI service on, the AI features send their "
                 "questions - which include text from your documents - to "
                 "that service over the internet, under your account with "
                 "it, and it bills your key. Drawings themselves aren't "
                 "sent, only their text. An AI program on this PC keeps "
                 "everything on the computer.")
PRIVACY_LOCAL = "With the local AI, nothing leaves this PC."
PLAIN_KEY = ("This computer has no keychain QuantiSheet can use, so a key "
             "you save here is kept unencrypted in QuantiSheet's settings "
             "file. Anyone who can read your files could use it.")


class CloudDialog(QDialog):
    def __init__(self, parent=None, tester=None, other_tester=None,
                 lister=None):
        super().__init__(parent)
        self.setWindowTitle("AI Connection")
        self.tester = tester or cloud.test_key
        self.other_tester = other_tester or compat.test_key
        self.lister = lister or compat.list_models
        lay = QVBoxLayout(self)
        self.local = QRadioButton("Local AI on this PC (the local AI runtime) - nothing "
                                  "leaves the computer")
        self.cloudai = QRadioButton("Cloud AI, with my own API key")
        self.other = QRadioButton("Another AI service, with my own key "
                                  "(a preset service, any other)")
        grp = QButtonGroup(self)
        for b in (self.local, self.cloudai, self.other):
            grp.addButton(b)
        lay.addWidget(self.local)
        lay.addWidget(self.cloudai)

        # -- Cloud AI
        self.cloud_box = QGroupBox("Cloud AI")
        form = QFormLayout(self.cloud_box)
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.Password)
        self.key.setAccessibleName("Cloud AI API key")
        have = bool(cloud.key())
        self.key.setPlaceholderText("saved (type to replace)" if have else
                                    "from " + extnames.CLOUD_AI_CONSOLE)
        form.addRow("API key:", self.key)
        self.model = QComboBox()
        self.model.setAccessibleName("Cloud AI model")
        for mid, label in cloud.MODELS:
            self.model.addItem(label, mid)
        self.model.setCurrentIndex(max(0, self.model.findData(cloud.model())))
        form.addRow("Model:", self.model)
        lay.addWidget(self.cloud_box)

        # -- another AI service
        lay.addWidget(self.other)
        self.other_box = QGroupBox("Another AI service")
        oform = QFormLayout(self.other_box)
        self.service = QComboBox()
        self.service.setAccessibleName("AI service")
        for pid, label, _u in compat.PRESETS:
            self.service.addItem(label, pid)
        oform.addRow("Service:", self.service)
        self.address = QLineEdit()
        self.address.setAccessibleName("AI service address")
        self.address.setPlaceholderText("https://... (the part before "
                                        "/chat/completions)")
        oform.addRow("Address:", self.address)
        self.okey = QLineEdit()
        self.okey.setEchoMode(QLineEdit.Password)
        self.okey.setAccessibleName("AI service API key")
        oform.addRow("API key:", self.okey)
        row = QHBoxLayout()
        self.omodel = QComboBox()
        self.omodel.setEditable(True)
        self.omodel.setAccessibleName("AI service model")
        self.omodel.setMinimumContentsLength(24)
        self.list_btn = QPushButton("List Models")
        self.list_btn.clicked.connect(lambda _c=False: self.list_models())
        row.addWidget(self.omodel, 1)
        row.addWidget(self.list_btn)
        oform.addRow("Model:", row)
        lay.addWidget(self.other_box)
        self.service.setCurrentIndex(
            max(0, self.service.findData(compat.preset())))
        self.address.setText(compat.address())
        if compat.model():
            self.omodel.setEditText(compat.model())
        self._key_hint()
        self.service.currentIndexChanged.connect(self._service_changed)
        self.address.editingFinished.connect(self._key_hint)

        self.note = QLabel(PRIVACY)
        self.note.setWordWrap(True)
        lay.addWidget(self.note)
        self.keynote = QLabel(PLAIN_KEY)
        self.keynote.setWordWrap(True)
        self.keynote.setStyleSheet("color: #b45309")
        lay.addWidget(self.keynote)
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

        (self.cloudai if cloud.enabled() else
         self.other if compat.enabled() else self.local).setChecked(True)
        blocked = []
        try:
            cloud.check_allowed()
        except cloud.CloudError as e:
            self.cloudai.setEnabled(False)
            blocked.append("Cloud AI: " + str(e))
        try:
            policy.check("ai")
            policy.check("cloudai")
        except policy.Blocked as e:
            # an AI program on this PC stays possible unless DisableAI
            if not policy.allowed("ai"):
                self.other.setEnabled(False)
            blocked.append("Online AI services: " + str(e))
        self.blocked = " ".join(blocked)
        if not self.cloudai.isEnabled() and self.cloudai.isChecked():
            self.local.setChecked(True)
        if not self.other.isEnabled() and self.other.isChecked():
            self.local.setChecked(True)
        if blocked:
            self.status.setText(self.blocked)
        for b in (self.cloudai, self.other):
            b.toggled.connect(self._sync)
        self._sync()

    # -- helpers
    def _sync(self):
        on, oth = self.cloudai.isChecked(), self.other.isChecked()
        self.cloud_box.setVisible(on)
        self.other_box.setVisible(oth)
        for w in (self.key, self.model):
            w.setEnabled(on)
        self.test_btn.setEnabled(on or oth)
        from .. import secretstore
        self.keynote.setVisible((on or oth) and not secretstore.encrypted())
        self.note.setText(PRIVACY if on else PRIVACY_OTHER if oth else
                          PRIVACY_LOCAL)
        self.adjustSize()

    def _service_changed(self, _i=0):
        url = compat.preset_url(self.service.currentData())
        self.address.setText(url)
        self.omodel.clear()
        self._key_hint()
        if not url:
            self.address.setFocus()

    def _url(self):
        try:
            return compat.clean_url(self.address.text())
        except cloud.CloudError:
            return ""

    def _key_hint(self):
        url = self._url()
        if url and compat.is_local(url):
            hint = "usually none for a program on this PC"
        elif url and compat.key(url):
            hint = "saved (type to replace)"
        else:
            hint = "your key from the service's website"
        self.okey.setPlaceholderText(hint)

    def _typed_key(self):
        return self.key.text().strip() or None

    def _typed_okey(self):
        return self.okey.text().strip() or None

    def _okey(self, url):
        return self._typed_okey() or (compat.key(url) if url else "")

    def list_models(self):
        try:
            url = compat.clean_url(self.address.text())
            names = self.lister(url, self._okey(url))
        except cloud.CloudError as e:
            self.status.setText(str(e))
            return []
        keep = self.omodel.currentText().strip()
        self.omodel.clear()
        self.omodel.addItems(names)
        if keep in names or (keep and not names):
            self.omodel.setEditText(keep)
        n = len(names)
        self.status.setText(f"{n} model{'s' if n != 1 else ''} "
                            "available. Pick one." if names else
                            "The service listed no models. Type the model "
                            "name from its website.")
        return names

    def test(self):
        if self.other.isChecked():
            return self._test_other()
        k = self._typed_key() or cloud.key()
        if not k:
            self.status.setText("Type the API key first.")
            return False
        self.status.setText("Asking Cloud AI...")
        try:
            got = self.tester(k, self.model.currentData())
        except cloud.CloudError as e:
            self.status.setText(str(e))
            return False
        self.status.setText(f"The key works ({got} answered).")
        return True

    def _test_other(self):
        try:
            url = compat.clean_url(self.address.text())
        except cloud.CloudError as e:
            self.status.setText(str(e))
            return False
        self.status.setText("Asking the service...")
        try:
            got = self.other_tester(self._okey(url), url,
                                    self.omodel.currentText().strip())
        except cloud.CloudError as e:
            self.status.setText(str(e))
            return False
        self.status.setText(f"It works ({got} answered).")
        return True

    def save(self):
        if self.cloudai.isChecked() and not (self._typed_key() or
                                            cloud.key()):
            self.status.setText("Type your Cloud AI API key, or pick the "
                                "local AI.")
            return
        if self.other.isChecked():
            try:
                url = compat.check_allowed(self.address.text())
            except cloud.CloudError as e:
                self.status.setText(str(e))
                return
            if not self._okey(url) and not compat.is_local(url):
                self.status.setText("Type your API key for this service, "
                                    "or pick the local AI.")
                return
            if not self.omodel.currentText().strip():
                self.status.setText("Pick a model (List Models shows the "
                                    "ones your key can use).")
                return
            compat.save(url, api_key=self._typed_okey(),
                        model_id=self.omodel.currentText(),
                        preset_id=self.service.currentData())
            cloud.save("other")
            self.accept()
            return
        cloud.save("cloudai" if self.cloudai.isChecked() else "local",
                   api_key=self._typed_key(),
                   model_id=self.model.currentData())
        self.accept()


def open_dialog(win=None, show=True, tester=None, other_tester=None,
                lister=None):
    dlg = CloudDialog(win, tester=tester, other_tester=other_tester,
                      lister=lister)
    if win is not None:
        win._ai_cloud = dlg
    if show:
        dlg.show()
    return dlg
