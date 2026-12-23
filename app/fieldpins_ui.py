"""Punch items with photos and voice notes (desktop): the item window
used by New Punch Item Here and the Punch List, a voice note recorder,
and Send to Subs (Dec 12).

Voice notes are recorded with Qt Multimedia (the computer's default
microphone) as .m4a. Where no microphone can be opened, Add Sound File
attaches a recording made on a phone or another program instead.
"""
import logging
import os
import tempfile
import time

from PySide6.QtCore import QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QIcon, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QButtonGroup, QCheckBox, QComboBox, QDialog,
    QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit,
    QPushButton, QRadioButton, QTableWidget, QTableWidgetItem, QVBoxLayout,
    QWidget)

from . import fieldpins, qa

log = logging.getLogger(__name__)

THUMB = 120


def _thumb(data):
    pm = QPixmap()
    pm.loadFromData(data)
    if pm.isNull():
        return QIcon()
    return QIcon(pm.scaled(THUMB, THUMB, Qt.KeepAspectRatio,
                           Qt.SmoothTransformation))


def _secs(s):
    s = int(round(float(s or 0)))
    return f"{s // 60}:{s % 60:02d}"


def open_media(data, mime, name="note"):
    """Show a photo or play a voice note in the computer's own program
    (a temporary copy; the PDF keeps the original)."""
    ext = fieldpins.AUDIO_EXT.get(mime) or {"image/png": ".png"}.get(
        mime, ".jpg")
    fd, path = tempfile.mkstemp(prefix="qs-" + name + "-", suffix=ext)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    QDesktopServices.openUrl(QUrl.fromLocalFile(path))
    return path


# ---- voice notes ---------------------------------------------------------------

def microphones():
    try:
        from PySide6.QtMultimedia import QMediaDevices
        return list(QMediaDevices.audioInputs())
    except Exception:                                     # noqa: BLE001
        log.info("Qt Multimedia isn't available", exc_info=True)
        return []


class VoiceRecorder(QDialog):
    """Record one voice note from the default microphone. result():
    {"data", "mime", "secs", "text"} after OK."""
    LIMIT = 300                        # five minutes

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Record Voice Note")
        self.got = None
        self.path = None
        self.started = None
        lay = QVBoxLayout(self)
        self.state = QLabel("Press Record and talk. Press Stop when you're "
                            "done.")
        self.state.setWordWrap(True)
        lay.addWidget(self.state)
        self.clock = QLabel("0:00")
        self.clock.setStyleSheet("font-size:28px;font-weight:600")
        self.clock.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.clock)
        row = QHBoxLayout()
        self.rec = QPushButton("Record")
        self.rec.clicked.connect(self.toggle)
        row.addWidget(self.rec)
        lay.addLayout(row)
        self.text = QLineEdit()
        self.text.setPlaceholderText("Words to go with it (optional)")
        lay.addWidget(self.text)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        self.ok = bb.button(QDialogButtonBox.Ok)
        self.ok.setEnabled(False)
        lay.addWidget(bb)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.recorder = None
        self._setup()

    def _setup(self):
        mics = microphones()
        if not mics:
            self.state.setText("No microphone was found on this computer. "
                               "Use Add Sound File for a voice note "
                               "recorded on a phone.")
            self.rec.setEnabled(False)
            return
        try:
            from PySide6.QtMultimedia import (
                QAudioInput, QMediaCaptureSession, QMediaFormat,
                QMediaRecorder)
            self.session = QMediaCaptureSession(self)
            self.audio = QAudioInput(mics[0], self)
            self.session.setAudioInput(self.audio)
            self.recorder = QMediaRecorder(self)
            self.session.setRecorder(self.recorder)
            fmt = QMediaFormat()
            fmt.setFileFormat(QMediaFormat.FileFormat.Mpeg4Audio)
            fmt.setAudioCodec(QMediaFormat.AudioCodec.AAC)
            self.recorder.setMediaFormat(fmt)
            self.recorder.setQuality(QMediaRecorder.Quality.NormalQuality)
            fd, self.path = tempfile.mkstemp(prefix="qs-voice-",
                                             suffix=".m4a")
            os.close(fd)
            self.recorder.setOutputLocation(QUrl.fromLocalFile(self.path))
            self.recorder.errorOccurred.connect(self._error)
            self.recorder.recorderStateChanged.connect(self._state)
            self.state.setText(f"Microphone: {mics[0].description()}. "
                               "Press Record and talk.")
        except Exception as e:                            # noqa: BLE001
            log.warning("voice recorder not set up", exc_info=True)
            self.recorder = None
            self.rec.setEnabled(False)
            self.state.setText(f"The microphone couldn't be opened ({e}). "
                               "Use Add Sound File instead.")

    def _error(self, *_a):
        msg = self.recorder.errorString() if self.recorder else ""
        self.timer.stop()
        self.rec.setText("Record")
        self.state.setText("Recording stopped: " + (msg or "the microphone "
                                                    "couldn't be used") +
                           ". On a Mac, allow QuantiSheet to use the "
                           "microphone in System Settings > Privacy & "
                           "Security > Microphone.")

    def _state(self, st):
        from PySide6.QtMultimedia import QMediaRecorder
        if st == QMediaRecorder.RecorderState.StoppedState and \
                self.started is not None:
            self._collect()

    def toggle(self):
        from PySide6.QtMultimedia import QMediaRecorder
        if self.recorder is None:
            return
        if self.recorder.recorderState() == \
                QMediaRecorder.RecorderState.RecordingState:
            self.recorder.stop()
            self.timer.stop()
            self.rec.setText("Record Again")
            return
        self.got = None
        self.ok.setEnabled(False)
        self.started = time.monotonic()
        self.recorder.record()
        self.rec.setText("Stop")
        self.state.setText("Recording… talk now.")
        self.timer.start(250)

    def _tick(self):
        s = time.monotonic() - (self.started or time.monotonic())
        self.clock.setText(_secs(s))
        if s >= self.LIMIT:
            self.toggle()

    def _collect(self):
        secs = time.monotonic() - (self.started or time.monotonic())
        self.started = None
        path = self.recorder.actualLocation().toLocalFile() or self.path
        try:
            with open(path, "rb") as f:
                data = f.read()
        except OSError:
            data = b""
        if not data:
            self.state.setText("Nothing was recorded. Check the microphone "
                               "and try again.")
            return
        self.got = {"data": data, "mime": fieldpins.audio_mime(data,
                                                               "audio/mp4")
                    or "audio/mp4", "secs": round(secs, 1)}
        self.state.setText(f"Recorded {_secs(secs)}. OK keeps it.")
        self.ok.setEnabled(True)

    def result_note(self):
        if not self.got:
            return None
        return dict(self.got, text=self.text.text().strip())

    def done(self, r):
        try:
            from PySide6.QtMultimedia import QMediaRecorder
            if self.recorder is not None and self.recorder.recorderState() \
                    == QMediaRecorder.RecorderState.RecordingState:
                self.recorder.stop()
        except Exception:                                 # noqa: BLE001
            pass
        super().done(r)


# ---- the punch item window --------------------------------------------------------

class PunchItemDialog(QDialog):
    """A punch item with its photos and voice notes. New (pid None): the
    caller reads values() and media() after OK. Existing: OK saves the
    changes into the PDF."""

    def __init__(self, parent, doc, pid=None, page=None):
        super().__init__(parent)
        self.doc = doc
        self.pid = pid
        p = qa.get_punch(doc, pid) if pid else {}
        self.item = p
        self.setWindowTitle(f"Punch Item {pid}" if pid else
                            "New Punch Item Here")
        self.resize(640, 640)
        self.new_photos, self.new_voice, self.gone = [], [], set()
        lay = QVBoxLayout(self)
        f = QFormLayout()
        self.desc = QLineEdit(p.get("description", ""))
        self.desc.setPlaceholderText("What needs fixing, e.g. Cracked tile "
                                     "at the shower curb")
        drow = QHBoxLayout()
        drow.addWidget(self.desc, 1)
        aib = QPushButton("Word It with AI")
        aib.setToolTip("One clear line and a trade, from the AI in Review > "
                       "AI Connection")
        aib.clicked.connect(self.ai_word)
        drow.addWidget(aib)
        f.addRow("Description:", drow)
        self.loc = QLineEdit(p.get("location", ""))
        self.loc.setPlaceholderText("e.g. Room 204, north wall")
        f.addRow("Location:", self.loc)
        self.trade = QLineEdit(p.get("trade", ""))
        f.addRow("Trade:", self.trade)
        self.assignee = QLineEdit(p.get("assignee", ""))
        self.assignee.setPlaceholderText("The sub who must fix it")
        f.addRow("Assigned to:", self.assignee)
        self.priority = QComboBox()
        for x in qa.PRIORITIES:
            self.priority.addItem(x.title(), x)
        self.priority.setCurrentIndex(max(0, self.priority.findData(
            p.get("priority", "normal"))))
        f.addRow("Priority:", self.priority)
        from .project_ui import _date
        self.due = _date(p.get("due"), blank=True)
        f.addRow("Due:", self.due)
        lay.addLayout(f)

        lay.addWidget(QLabel("<b>Photos and voice notes</b>"))
        self.media_list = QListWidget()
        self.media_list.setViewMode(QListWidget.IconMode)
        self.media_list.setIconSize(QSize(THUMB, THUMB))
        self.media_list.setResizeMode(QListWidget.Adjust)
        self.media_list.setMinimumHeight(THUMB + 46)
        self.media_list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.media_list.itemDoubleClicked.connect(lambda *_: self.open_it())
        lay.addWidget(self.media_list)
        row = QHBoxLayout()
        for label, fn in (("Add Photos…", self.add_photos),
                          ("Mark Up Photo…", self.mark_up),
                          ("Record Voice Note…", self.record),
                          ("Add Sound File…", self.add_sound),
                          ("Open", self.open_it), ("Remove", self.remove)):
            b = QPushButton(label)
            b.clicked.connect(lambda _c=False, fn=fn: fn())
            row.addWidget(b)
        row.addStretch()
        lay.addLayout(row)

        if p.get("replies"):
            lay.addWidget(QLabel("<b>From the sub</b>"))
            rep = QListWidget()
            for r in p["replies"]:
                txt = (f"{r.get('at', '')[:16].replace('T', ' ')} "
                       f"{r.get('who', '')}: " +
                       ("Done. " if r.get("done") else "") +
                       (r.get("note") or "") +
                       (f"  ({len(r.get('photos') or [])} photo(s))"
                        if r.get("photos") else ""))
                it = QListWidgetItem(txt)
                it.setData(Qt.UserRole, r)
                rep.addItem(it)
            rep.itemDoubleClicked.connect(self._reply_photos)
            rep.setMaximumHeight(110)
            lay.addWidget(rep)
        if pid:
            from . import punchpacket
            seen = punchpacket.seen_text(doc, pid)
            if seen:
                lay.addWidget(QLabel(seen))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._fill()

    # -- the strip
    def _fill(self):
        self.media_list.clear()
        for ref in self.item.get("photos") or []:
            if ref["sha"] in self.gone:
                continue
            try:
                icon = _thumb(fieldpins.get_media(self.doc, ref["sha"]))
            except fieldpins.FieldPinError:
                icon = QIcon()
            it = QListWidgetItem(icon, (ref.get("taken") or
                                        ref.get("at") or "")[:10])
            it.setData(Qt.UserRole, ("photo", ref["sha"], None))
            self.media_list.addItem(it)
        for ref in self.item.get("voice") or []:
            if ref["sha"] in self.gone:
                continue
            it = QListWidgetItem(f"🎤 {_secs(ref.get('secs'))}\n"
                                 f"{(ref.get('text') or '')[:30]}")
            it.setData(Qt.UserRole, ("voice", ref["sha"], None))
            self.media_list.addItem(it)
        for i, ph in enumerate(self.new_photos):
            it = QListWidgetItem(_thumb(ph["data"]), "new")
            it.setData(Qt.UserRole, ("photo", None, i))
            self.media_list.addItem(it)
        for i, vn in enumerate(self.new_voice):
            it = QListWidgetItem(f"🎤 {_secs(vn.get('secs'))} (new)\n"
                                 f"{(vn.get('text') or '')[:30]}")
            it.setData(Qt.UserRole, ("voice", None, i))
            self.media_list.addItem(it)

    def add_photos(self, paths=None):
        if paths is None:
            paths, _ = QFileDialog.getOpenFileNames(
                self, "Add Photos", "", "Photos (*.jpg *.jpeg *.png)")
        for path in paths or []:
            try:
                with open(path, "rb") as f:
                    data = f.read()
            except OSError as e:
                QMessageBox.warning(self, "Add Photos", str(e))
                continue
            if not fieldpins.image_mime(data):
                QMessageBox.warning(self, "Add Photos",
                                    f"{os.path.basename(path)} isn't a "
                                    "photo.")
                continue
            self.new_photos.append({"data": data,
                                    "name": os.path.basename(path)})
        self._fill()
        return len(self.new_photos)

    def mark_up(self, data_fn=None):
        """Draw arrows, circles, boxes and notes on the picked photo. A new
        photo is replaced by the marked-up one; a photo already in the PDF
        gets a marked-up copy, so the original stays."""
        from .photomarkup_ui import PhotoMarkupDialog
        pick = [x for x in self._picked() if x[0] == "photo"]
        if not pick:
            QMessageBox.information(self, "Mark Up Photo",
                                    "Pick a photo in the strip first.")
            return None
        _kind, sha, i = pick[0]
        data = (fieldpins.get_media(self.doc, sha) if sha else
                self.new_photos[i]["data"])
        try:
            dlg = PhotoMarkupDialog(data, self)
        except ValueError as e:
            QMessageBox.warning(self, "Mark Up Photo", str(e))
            return None
        out = data_fn(dlg) if data_fn else (
            dlg.result_bytes() if dlg.exec() == QDialog.Accepted else None)
        if not out:
            return None
        if sha:
            self.new_photos.append({"data": out, "name": "marked-up.jpg"})
        else:
            self.new_photos[i] = {"data": out, "name": "marked-up.jpg"}
        self._fill()
        return out

    def record(self):
        dlg = VoiceRecorder(self)
        if dlg.exec() == QDialog.Accepted and dlg.result_note():
            self.new_voice.append(dlg.result_note())
            self._fill()

    def add_sound(self, path=None):
        if path is None:
            path, _ = QFileDialog.getOpenFileName(
                self, "Add Sound File", "",
                "Sound (*.m4a *.mp4 *.webm *.ogg *.mp3 *.wav *.aac)")
        if not path:
            return None
        with open(path, "rb") as f:
            data = f.read()
        mime = fieldpins.audio_mime(data)
        if not mime:
            QMessageBox.warning(self, "Add Sound File", "That isn't a sound "
                                "file QuantiSheet can keep (m4a, webm, ogg, "
                                "mp3 or wav).")
            return None
        self.new_voice.append({"data": data, "mime": mime, "secs": 0,
                               "text": ""})
        self._fill()
        return mime

    def _picked(self):
        return [it.data(Qt.UserRole) for it in self.media_list.selectedItems()]

    def open_it(self):
        for kind, sha, i in self._picked()[:3]:
            if sha:
                data = fieldpins.get_media(self.doc, sha)
                ref = next((x for x in (self.item.get("photos") or []) +
                            (self.item.get("voice") or [])
                            if x["sha"] == sha), {})
                mime = ref.get("mime") or "image/jpeg"
            else:
                src = (self.new_photos if kind == "photo" else
                       self.new_voice)[i]
                data = src["data"]
                mime = src.get("mime") or fieldpins.image_mime(data) or \
                    "image/jpeg"
            open_media(data, mime, kind)

    def remove(self):
        drop_p, drop_v = set(), set()
        for kind, sha, i in self._picked():
            if sha:
                self.gone.add(sha)
            elif kind == "photo":
                drop_p.add(i)
            else:
                drop_v.add(i)
        self.new_photos = [x for i, x in enumerate(self.new_photos)
                           if i not in drop_p]
        self.new_voice = [x for i, x in enumerate(self.new_voice)
                          if i not in drop_v]
        self._fill()

    def _reply_photos(self, it):
        for ref in (it.data(Qt.UserRole) or {}).get("photos") or []:
            try:
                open_media(fieldpins.get_media(self.doc, ref["sha"]),
                           ref.get("mime") or "image/jpeg", "fix")
            except fieldpins.FieldPinError:
                pass

    # -- the answer
    def ai_word(self):
        """Word It with AI (Dec 22): shown first, used on Use This."""
        from . import fieldai
        v = {"description": self.desc.text().strip(),
             "location": self.loc.text().strip(),
             "trade": self.trade.text().strip()}
        got = fieldai.run_desktop(self, "Word It with AI",
                                  fieldai.punch_prompt, fieldai.punch_check, v)
        if not got:
            return
        rows = [("Description", got["description"])]
        if not v["trade"] and got["trade"]:
            rows.append(("Trade", got["trade"]))
        if fieldai.offer(self, "Word It with AI", rows):
            self.desc.setText(got["description"])
            if not v["trade"] and got["trade"]:
                self.trade.setText(got["trade"])

    def values(self):
        from .project_ui import _ds
        return {"description": self.desc.text().strip(),
                "location": self.loc.text().strip(),
                "trade": self.trade.text().strip(),
                "assignee": self.assignee.text().strip(),
                "priority": self.priority.currentData(),
                "due": _ds(self.due)}

    def media(self):
        return {"photos": list(self.new_photos), "voice": list(self.new_voice)}

    def accept(self):
        if not self.desc.text().strip():
            QMessageBox.warning(self, self.windowTitle(),
                                "Say what needs fixing.")
            return
        if self.pid:
            try:
                self.save()
            except (qa.QAError, fieldpins.FieldPinError) as e:
                QMessageBox.warning(self, self.windowTitle(), str(e))
                return
        super().accept()

    def save(self):
        """Existing item: fields, new media in, removed media out."""
        qa.update_punch(self.doc, self.pid, **self.values())
        for ph in self.new_photos:
            fieldpins.attach_photo(self.doc, self.pid, ph["data"],
                                   ph.get("name"))
        for vn in self.new_voice:
            fieldpins.attach_voice(self.doc, self.pid, vn["data"],
                                   vn.get("mime"), vn.get("secs"),
                                   vn.get("text"))
        for sha in self.gone:
            fieldpins.remove_media(self.doc, self.pid, sha)
        return qa.get_punch(self.doc, self.pid)


# ---- Send to Subs ------------------------------------------------------------------

class SendToSubsDialog(QDialog):
    """Pick subs; send each a link on the relay or a packet file."""

    def __init__(self, parent, doc, project="", folder=""):
        super().__init__(parent)
        from . import punchpacket, settings
        self.doc = doc
        self.project = project
        self.folder = folder
        self.setWindowTitle("Send Punch Items to Subs")
        self.resize(640, 520)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(
            "Each sub gets only their own open items, with where each one "
            "is on the plan, its photos and voice notes. No account or "
            "program is needed to open it."))
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Sub (Assigned to)",
                                              "Open items"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setColumnWidth(0, 360)
        lay.addWidget(self.table)
        for sub, n in punchpacket.subs(doc):
            r = self.table.rowCount()
            self.table.insertRow(r)
            it = QTableWidgetItem(sub)
            it.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
            it.setCheckState(Qt.Checked)
            self.table.setItem(r, 0, it)
            self.table.setItem(r, 1, QTableWidgetItem(str(n)))
        f = QFormLayout()
        self.gc = QLineEdit(settings.get("company_name") or "")
        f.addRow("From (your company):", self.gc)
        self.email = QLineEdit(settings.get("punch_reply_email") or "")
        self.email.setPlaceholderText("Where replies go, e.g. "
                                      "pm@example.com")
        f.addRow("Replies to:", self.email)
        # Dec 21: the packet in the sub's language (app/punchpacket.WORDS)
        from . import uilang
        self.lang = QComboBox()
        for code, name in punchpacket.PACKET_LANGS:
            self.lang.addItem(name, code)
        want = settings.get("punch_packet_lang") or uilang.language()
        self.lang.setCurrentIndex(max(0, self.lang.findData(want)))
        f.addRow("Packet language:", self.lang)
        lay.addLayout(f)
        self.how = QButtonGroup(self)
        self.relay = QRadioButton("A link on our relay - shows when each "
                                  "sub opens it and looks at each item, and "
                                  "answers come straight back")
        self.file = QRadioButton("A packet file for each sub (.html) - "
                                 "nothing to set up; they send back a "
                                 "reply file")
        for b in (self.relay, self.file):
            self.how.addButton(b)
            lay.addWidget(b)
        self.file.setChecked(True)
        if settings.get("punch_send_via") == "relay":
            self.relay.setChecked(True)
        self.out = QPlainTextEdit()
        self.out.setReadOnly(True)
        self.out.setMaximumHeight(120)
        lay.addWidget(self.out)
        bb = QDialogButtonBox()
        self.send_btn = bb.addButton("Send", QDialogButtonBox.AcceptRole)
        bb.addButton(QDialogButtonBox.Close)
        self.send_btn.clicked.connect(lambda: self.send())
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.results = []

    def picked(self):
        return [self.table.item(r, 0).text()
                for r in range(self.table.rowCount())
                if self.table.item(r, 0).checkState() == Qt.Checked]

    def send(self, folder=None, client=None):
        from . import punchpacket, settings
        subs = self.picked()
        if not subs:
            QMessageBox.information(self, self.windowTitle(),
                                    "Tick at least one sub.")
            return []
        settings.set("punch_reply_email", self.email.text().strip())
        settings.set("punch_send_via", "relay" if self.relay.isChecked()
                     else "file")
        lang = self.lang.currentData() or "en"
        settings.set("punch_packet_lang", lang)
        lines, self.results = [], []
        if self.relay.isChecked():
            from .collab.hubclient import HubClient, web_base
            try:
                client = client or HubClient()
                base = web_base()
            except Exception as e:                        # noqa: BLE001
                QMessageBox.warning(self, self.windowTitle(),
                                    f"The relay couldn't be reached: {e}")
                return []
            for sub in subs:
                try:
                    got = punchpacket.post_to_hub(
                        self.doc, client, sub, self.gc.text().strip(),
                        self.email.text().strip(), self.project, lang=lang)
                except Exception as e:                    # noqa: BLE001
                    lines.append(f"{sub}: not sent - {e}")
                    continue
                link = base.rstrip("/") + got["link"]
                self.results.append((sub, link))
                lines.append(f"{sub} ({got['items']}): {link}")
            lines.append("Send each sub their link (email or text). Punch "
                         "List > Check Replies brings back when they opened "
                         "it and what they did.")
        else:
            folder = folder or QFileDialog.getExistingDirectory(
                self, "Save the packets in", self.folder or
                os.path.expanduser("~"))
            if not folder:
                return []
            from .reportname import report_file_name
            for sub in subs:
                path = os.path.join(folder, report_file_name(
                    f"Punch List - {sub}", self.project, None, None,
                    ".html"))
                try:
                    got = punchpacket.make(
                        self.doc, path, sub, self.gc.text().strip(),
                        self.email.text().strip(), self.project, lang=lang)
                except Exception as e:                    # noqa: BLE001
                    lines.append(f"{sub}: not made - {e}")
                    continue
                self.results.append((sub, path))
                lines.append(f"{sub} ({got['items']}): {path}")
            lines.append("Email each sub their file. When they send back "
                         "a reply file (.qspunch), Punch List > Import Reply "
                         "reads it in.")
        self.out.setPlainText("\n".join(lines))
        if self.results:
            self.send_btn.setText("Send Again")
        return self.results
