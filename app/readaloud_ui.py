"""Read Aloud (View > Read Aloud, Dec 10): the open PDF read out by the
computer's own voice (Windows, macOS; on Linux, Speech Dispatcher when it
is installed). Nothing is sent anywhere: the voice is the one built into
the system. readaloud.py cuts the words into pieces; this says them one
after another, turns to the page being read, and can pause and stop.

    reader(win)                  the window's Reader (made when first asked)
    Reader.read_page() / read_to_end() / read_selection()
    Reader.pause() / stop() / settings_dialog()
"""
import logging

from PySide6.QtCore import QObject
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox,
                               QFormLayout, QLabel, QMessageBox, QSlider)
from PySide6.QtCore import Qt

from . import readaloud, settings

log = logging.getLogger(__name__)

NO_VOICE = ("This computer has no voice QuantiSheet can use for reading "
            "aloud. On Windows and Mac one is built in. On Linux, install "
            "Speech Dispatcher (the speech-dispatcher package) and a voice "
            "such as espeak-ng, then start QuantiSheet again.")


def _engine(name=None):
    """A QTextToSpeech, or None when there is no voice. `name`: an engine
    to ask for (the tests use Qt's "mock")."""
    try:
        from PySide6.QtTextToSpeech import QTextToSpeech
    except Exception:                    # the Qt part is missing
        log.exception("QtTextToSpeech")
        return None
    try:
        names = [n for n in QTextToSpeech.availableEngines() if n != "mock"]
        if name is None and not names:
            return None
        tts = QTextToSpeech(name or names[0])
        if tts.state() == QTextToSpeech.State.Error:
            return None
        return tts
    except Exception:
        log.exception("starting the voice")
        return None


class Reader(QObject):
    def __init__(self, win, engine=None):
        super().__init__(win)
        self.win = win
        self._want = engine
        self.tts = None
        self.queue = []                  # [(page, piece)] still to say
        self.said = 0
        self.total = 0
        self.paused = False
        self.follow = True               # turn to the page being read

    # ---- the voice -------------------------------------------------------
    def _ready(self):
        if self.tts is not None:
            return True
        self.tts = _engine(self._want)
        if self.tts is None:
            QMessageBox.information(self.win, "Read Aloud", NO_VOICE)
            return False
        self.tts.stateChanged.connect(self._state)
        self._apply_settings()
        return True

    def _apply_settings(self):
        if self.tts is None:
            return
        try:
            self.tts.setRate(max(-1.0, min(1.0, float(
                settings.get("read_aloud_rate", 0.0) or 0.0))))
        except (TypeError, ValueError):
            pass
        want = settings.get("read_aloud_voice", "")
        if want:
            for v in self.tts.availableVoices():
                if v.name() == want:
                    self.tts.setVoice(v)
                    break

    def _state(self, state):
        from PySide6.QtTextToSpeech import QTextToSpeech
        if state == QTextToSpeech.State.Ready and not self.paused:
            self._next()
        elif state == QTextToSpeech.State.Error:
            self.queue = []
            self._say_status("Read Aloud stopped: the voice gave an error.")

    def _say_status(self, text):
        flash = getattr(self.win, "_flash", None)
        if flash:
            flash(text)
        else:
            sb = getattr(self.win, "statusBar", None)
            if sb:
                sb().showMessage(text, 5000)

    # ---- reading ---------------------------------------------------------
    def is_reading(self):
        return bool(self.queue) or (self.tts is not None and self.total and
                                    self.said < self.total)

    def _start(self, items, what):
        if not self._ready():
            return 0
        self.stop(quiet=True)
        if not items:
            QMessageBox.information(
                self.win, "Read Aloud", f"There are no words to read {what}. "
                "A scanned page has to be made searchable first (Document > "
                "Make Searchable).")
            return 0
        self.queue = list(items)
        self.total = len(items)
        self.said = 0
        self.paused = False
        self._say_status(f"Reading aloud {what} · View > Read Aloud > Stop "
                         "to end")
        self._next()
        return self.total

    def _next(self):
        if not self.queue:
            if self.total and self.said >= self.total:
                self.total = 0
                self._say_status("Read Aloud finished.")
            return
        page, piece = self.queue.pop(0)
        self.said += 1
        v = getattr(self.win, "_view", None)
        if self.follow and page is not None and v is not None and \
                v.page != page:
            try:
                v.go_to(page)
            except Exception:
                log.exception("turning to page %s", page)
        self.tts.say(piece)

    def read_page(self):
        v = self.win._view
        if v is None:
            return 0
        return self._start(readaloud.plan(v.doc, v.page),
                           f"on page {v.page + 1}")

    def read_to_end(self):
        v = self.win._view
        if v is None:
            return 0
        return self._start(
            readaloud.plan(v.doc, v.page, v.doc.page_count - 1),
            f"from page {v.page + 1} to the end")

    def read_selection(self):
        v = self.win._view
        if v is None:
            return 0
        text = ""
        ts = getattr(v, "text_sel", None)
        if ts and ts.get("page") == v.page and ts.get("idx"):
            from . import textsel
            try:
                text = textsel.text_of(v.page_words(), ts["idx"])
            except Exception:
                text = ""
        if not text.strip():
            QMessageBox.information(
                self.win, "Read Aloud", "Select some words first (drag "
                "across them with the Select Text tool), or use Read This "
                "Page.")
            return 0
        return self._start([(None, p) for p in readaloud.pieces(text)],
                           "the selected words")

    def pause(self):
        """Pause, or carry on from where it paused."""
        if self.tts is None or not (self.queue or self.paused or
                                    self.is_reading()):
            return False
        from PySide6.QtTextToSpeech import QTextToSpeech
        if self.paused:
            self.paused = False
            if self.tts.state() == QTextToSpeech.State.Paused:
                self.tts.resume()
            else:
                self._next()
            self._say_status("Reading aloud again.")
        else:
            self.paused = True
            self.tts.pause()
            self._say_status("Read Aloud paused · Pause / Resume carries on")
        return True

    def stop(self, quiet=False):
        had = bool(self.queue) or bool(self.total)
        self.queue = []
        self.total = 0
        self.said = 0
        self.paused = False
        if self.tts is not None:
            try:
                self.tts.stop()
            except Exception:
                log.exception("stopping the voice")
        if had and not quiet:
            self._say_status("Read Aloud stopped.")
        return had

    # ---- voice and speed --------------------------------------------------
    def settings_dialog(self, show=True):
        if not self._ready():
            return None
        dlg = QDialog(self.win)
        dlg.setWindowTitle("Read Aloud: Voice and Speed")
        form = QFormLayout(dlg)
        tip = QLabel("The voices are the ones built into this computer. "
                     "Nothing you read is sent anywhere.")
        tip.setWordWrap(True)
        form.addRow(tip)
        voice = QComboBox()
        voice.setAccessibleName("Voice")
        names = [v.name() for v in self.tts.availableVoices()]
        voice.addItems(names)
        cur = self.tts.voice().name() if names else ""
        if cur in names:
            voice.setCurrentIndex(names.index(cur))
        form.addRow("Voice:", voice)
        speed = QSlider(Qt.Horizontal)
        speed.setAccessibleName("Speed")
        speed.setRange(-10, 10)
        speed.setValue(int(round(self.tts.rate() * 10)))
        form.addRow("Speed (slower to faster):", speed)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        form.addRow(bb)
        dlg.voice, dlg.speed = voice, speed

        def keep():
            settings.set("read_aloud_rate", speed.value() / 10.0)
            if voice.currentText():
                settings.set("read_aloud_voice", voice.currentText())
            self._apply_settings()
        dlg.accepted.connect(keep)
        if show:
            dlg.exec()
        return dlg


def reader(win, engine=None):
    r = getattr(win, "_reader", None)
    if r is None:
        r = win._reader = Reader(win, engine)
    return r
