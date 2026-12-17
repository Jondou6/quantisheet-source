"""Read Aloud (View > Read Aloud, Dec 10): the open PDF read out loud.
Since Dec 11 the voice is Lily, QuantiSheet's own natural British voice
(readaloud_lily.py makes her sound on the computer; LilyVoice here plays
it), because the computer's own voices sounded robotic. Those are still
offered in Voice and Speed (Windows, macOS; on Linux, Speech Dispatcher
when it is installed) and take over, British when there is one, if Lily
isn't in the copy or can't start. Nothing is sent anywhere. readaloud.py
cuts the words into pieces; this says them one after another, turns to
the page being read, and can pause and stop.

    reader(win)                  the window's Reader (made when first asked)
    Reader.read_page() / read_to_end() / read_selection()
    Reader.pause() / stop() / settings_dialog()
"""
import logging
import queue
import threading

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QObject, QTimer, \
    Signal
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox,
                               QFormLayout, QLabel, QMessageBox, QSlider)
from PySide6.QtCore import Qt

from . import readaloud, readaloud_lily, settings

log = logging.getLogger(__name__)

NO_VOICE = ("This computer has no voice QuantiSheet can use for reading "
            "aloud. On Windows and Mac one is built in. On Linux, install "
            "Speech Dispatcher (the speech-dispatcher package) and a voice "
            "such as espeak-ng, then start QuantiSheet again.")
LILY_OFF = ("Lily's voice couldn't start, so the computer's own voice is "
            "reading. Help > Report an Issue tells us about it.")

try:
    from PySide6.QtTextToSpeech import QTextToSpeech
    State = QTextToSpeech.State
except Exception:                        # the Qt speech part is missing:
    QTextToSpeech = None                 # Lily can still read

    class State:                         # the four states Reader looks at
        Ready, Speaking, Paused, Error = range(4)


def _engine(name=None):
    """A QTextToSpeech, or None when there is no voice. `name`: an engine
    to ask for (the tests use Qt's "mock")."""
    if QTextToSpeech is None:
        log.error("QtTextToSpeech isn't in this build")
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


_BETTER = ("natural", "neural", "premium", "enhanced", "siri")


def _voices(tts):
    """Every voice the computer has (not only the ones for its language)."""
    try:
        got = list(tts.allVoices()) if hasattr(tts, "allVoices") else []
    except Exception:
        got = []
    return got or list(tts.availableVoices())


def british(voices):
    """The computer's best British English voice, or None. Used when Lily
    isn't in the copy or can't start: Jon asked for a British voice (Dec
    11). A voice the system calls natural, premium or enhanced wins."""
    from PySide6.QtCore import QLocale
    best, score = None, -1
    for v in voices:
        try:
            loc = v.locale()
            if loc.language() != QLocale.Language.English or \
                    loc.territory() != QLocale.Country.UnitedKingdom:
                continue
            n = v.name().lower()
        except Exception:
            continue
        sc = 1 if any(w in n for w in _BETTER) else 0
        if sc > score:
            best, score = v, sc
    return best


def _fit(pcm, fmt):
    """Lily's sound (16-bit, one channel, 24000 a second) as the bytes a
    speaker that can't take it that way wants."""
    import numpy as np
    from PySide6.QtMultimedia import QAudioFormat
    a = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768.0
    rate = fmt.sampleRate()
    if rate != readaloud_lily.RATE and len(a):
        n = max(1, int(round(len(a) * rate / readaloud_lily.RATE)))
        a = np.interp(np.linspace(0, len(a) - 1, n), np.arange(len(a)),
                      a).astype(np.float32)
    sf = fmt.sampleFormat()
    if sf == QAudioFormat.SampleFormat.Int16:
        out = (a * 32767).astype("<i2")
    elif sf == QAudioFormat.SampleFormat.Int32:
        out = (a * 2147483000).astype("<i4")
    elif sf == QAudioFormat.SampleFormat.UInt8:
        out = (a * 127 + 128).astype("u1")
    else:
        out = a.astype("<f4")
    ch = max(1, fmt.channelCount())
    if ch > 1:
        out = np.repeat(out, ch)
    return out.tobytes()


class LilyVoice(QObject):
    """Lily, with the handles Reader uses on a QTextToSpeech: say, pause,
    resume, stop, rate, and stateChanged (Ready when a piece has been
    said). The sound is made on another thread, the next piece while this
    one plays, so there is no wait between sentences."""
    stateChanged = Signal(object)
    _made = Signal(str, float, object)

    KEEP = 6                             # pieces of sound kept ready

    def __init__(self, parent=None, speak=None, sink=None):
        super().__init__(parent)
        self._speak = speak or readaloud_lily.speak
        self._new_sink = sink            # the tests give a stand-in
        self._rate = 0.0
        self._state = State.Ready
        self._want = None                # the piece being said
        self._playing = False
        self._held = False               # paused before the sound was made
        self._ready = {}                 # (text, speed) -> bytes | Exception
        self._asked = set()
        self._jobs = queue.Queue()
        self._thread = None
        self._sink = None
        self._buf = None
        self._fmt = None
        self.error = ""
        self._made.connect(self._on_made)

    # ---- what Reader calls ------------------------------------------------
    def state(self):
        return self._state

    def rate(self):
        return self._rate

    def setRate(self, r):
        self._rate = max(-1.0, min(1.0, float(r)))

    def _key(self, text):
        return (text, readaloud_lily.speed_for(self._rate))

    def prepare(self, text):
        """Start making this piece's sound (the one after the one being
        said)."""
        key = self._key(text)
        if key in self._ready:
            return
        if key not in self._asked:
            self._asked.add(key)
            self._jobs.put(key)
        if self._thread is None or not self._thread.is_alive():
            self._thread = threading.Thread(target=self._work, daemon=True,
                                            name="read-aloud-lily")
            self._thread.start()

    def say(self, text):
        self._halt()
        self._want = text
        self._held = False
        self._set(State.Speaking)
        key = self._key(text)
        if key in self._ready:
            self._begin(self._ready[key])
        else:
            self.prepare(text)

    def pause(self):
        if self._state != State.Speaking:
            return
        if self._playing and self._sink is not None:
            self._sink.suspend()
        else:
            self._held = True
        self._set(State.Paused)

    def resume(self):
        if self._state != State.Paused:
            return
        self._set(State.Speaking)
        if self._playing and self._sink is not None:
            self._sink.resume()
            return
        self._held = False
        key = self._key(self._want)
        if key in self._ready:
            self._begin(self._ready[key])
        else:
            self.prepare(self._want)

    def stop(self):
        self._halt()
        self._want = None
        self._held = False
        while True:                      # nothing more is wanted
            try:
                self._asked.discard(self._jobs.get_nowait())
            except queue.Empty:
                break
        self._set(State.Ready)

    # ---- making the sound -------------------------------------------------
    def _work(self):
        while True:
            try:
                key = self._jobs.get(timeout=20)
            except queue.Empty:
                return
            try:
                got = self._speak(key[0], key[1])[0]
            except Exception as e:       # noqa: BLE001 - told to Reader
                log.exception("Lily couldn't say a piece")
                got = e
            try:
                self._made.emit(key[0], key[1], got)
            except RuntimeError:         # the window has gone
                return

    def _on_made(self, text, speed, got):
        key = (text, speed)
        self._asked.discard(key)
        self._ready[key] = got
        while len(self._ready) > self.KEEP:
            self._ready.pop(next(iter(self._ready)))
        if self._want is not None and key == self._key(self._want) and \
                not self._playing and not self._held and \
                self._state == State.Speaking:
            self._begin(got)

    # ---- playing it -------------------------------------------------------
    def _set(self, st):
        if st != self._state:
            self._state = st
            self.stateChanged.emit(st)

    def _fail(self, why):
        self.error = why
        log.error("Lily: %s", why)
        self._playing = False
        self._want = None
        self._set(State.Error)

    def _open(self):
        if self._sink is not None:
            return True
        if self._new_sink is not None:
            self._sink = self._new_sink()
        else:
            try:
                from PySide6.QtMultimedia import (QAudioFormat, QAudioSink,
                                                  QMediaDevices)
                dev = QMediaDevices.defaultAudioOutput()
                if dev.isNull():
                    self._fail("no speaker or headphones")
                    return False
                fmt = QAudioFormat()
                fmt.setSampleRate(readaloud_lily.RATE)
                fmt.setChannelCount(1)
                fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
                if not dev.isFormatSupported(fmt):
                    fmt = dev.preferredFormat()
                    self._fmt = fmt
                self._sink = QAudioSink(dev, fmt, self)
            except Exception as e:       # noqa: BLE001
                log.exception("opening the speaker")
                self._fail(f"the speaker didn't open ({type(e).__name__})")
                return False
        self._sink.stateChanged.connect(self._sink_state)
        return True

    def _begin(self, got):
        if isinstance(got, Exception):
            self._ready.pop(self._key(self._want), None)
            self._fail(str(got) or type(got).__name__)
            return
        if not got:                      # nothing sayable in the piece
            self._playing = True
            QTimer.singleShot(0, self._done)
            return
        if not self._open():
            return
        if self._fmt is not None:
            try:
                got = _fit(got, self._fmt)
            except Exception as e:       # noqa: BLE001
                log.exception("fitting the sound to the speaker")
                self._fail(f"the speaker's format ({type(e).__name__})")
                return
        self._buf = QBuffer(self)
        self._buf.setData(QByteArray(got))
        self._buf.open(QIODevice.OpenModeFlag.ReadOnly)
        self._playing = True
        self._sink.start(self._buf)

    def _sink_state(self, st):
        if not self._playing or self._sink is None:
            return
        name = getattr(st, "name", str(st))
        if name.endswith("IdleState"):   # every sample has been played
            QTimer.singleShot(0, self._done)
        elif name.endswith("StoppedState"):
            err = getattr(self._sink, "error", lambda: None)()
            if getattr(err, "name", "NoError") != "NoError":
                self._fail(f"the speaker stopped ({err.name})")

    def _done(self):
        if not self._playing:
            return
        self._halt()
        self._want = None
        self._set(State.Ready)

    def _halt(self):
        was, self._playing = self._playing, False
        if was and self._sink is not None:
            try:
                self._sink.stop()
            except Exception:
                log.exception("stopping the speaker")
        if self._buf is not None:
            self._buf.close()
            self._buf.deleteLater()
            self._buf = None


class Reader(QObject):
    def __init__(self, win, engine=None):
        super().__init__(win)
        self.win = win
        self._want = engine              # a Qt engine by name (the tests)
        self.tts = None                  # the voice in use: Lily or the
        self._lily = None                # computer's own (QTextToSpeech)
        self._sys = None
        self._lily_off = False           # she failed: not tried again
        self._saying = None              # the (page, piece) being said
        self.queue = []                  # [(page, piece)] still to say
        self.said = 0
        self.total = 0
        self.paused = False
        self.follow = True               # turn to the page being read

    # ---- the voice -------------------------------------------------------
    def lily_ok(self):
        """Lily can read here (her files are in the copy and she hasn't
        failed). The tests' named engine never uses her."""
        return (self._want is None and not self._lily_off
                and readaloud_lily.available())

    def _system(self):
        if self._sys is None:
            self._sys = _engine(self._want)
            if self._sys is not None:
                self._sys.stateChanged.connect(
                    lambda st, who=self._sys: self._state(st, who))
        return self._sys

    def _pick(self):
        """Choose the voice from the setting. "" (never chosen) is Lily;
        without her, the computer's best British voice, then whatever
        voice it has."""
        want = settings.get("read_aloud_voice", "") or ""
        if self.lily_ok() and not settings.get("read_aloud_lily_offered"):
            # the first time Lily is in the copy she takes over from a
            # voice chosen before there was one worth choosing (once: a
            # computer voice picked after this is kept)
            settings.set("read_aloud_lily_offered", True)
            if want:
                settings.set("read_aloud_voice", "")
                want = ""
        if want in ("", readaloud_lily.NAME) and self.lily_ok():
            if self._lily is None:
                self._lily = LilyVoice(self)
                self._lily.stateChanged.connect(
                    lambda st, who=self._lily: self._state(st, who))
            return self._lily
        tts = self._system()
        if tts is None:
            return None
        voices = _voices(tts)
        v = next((x for x in voices if x.name() == want), None)
        if v is None and self._want is None:
            v = british(voices)
        if v is not None:
            try:
                tts.setVoice(v)
            except Exception:
                log.exception("choosing the voice %s", want)
        return tts

    def _ready(self):
        if self.tts is not None:
            return True
        self.tts = self._pick()
        if self.tts is None:
            QMessageBox.information(self.win, "Read Aloud", NO_VOICE)
            return False
        self._apply_rate()
        return True

    def _apply_rate(self):
        if self.tts is None:
            return
        try:
            self.tts.setRate(max(-1.0, min(1.0, float(
                settings.get("read_aloud_rate", 0.0) or 0.0))))
        except (TypeError, ValueError):
            pass

    def _apply_settings(self):
        """After Voice and Speed: the chosen voice takes over (what was
        being read stops when the voice changes)."""
        if self.tts is None:
            return
        new = self._pick()
        if new is not None and new is not self.tts:
            self.stop(quiet=True)
            self.tts = new
        self._apply_rate()

    def voice_name(self):
        if self.tts is None:
            return ""
        if self.tts is self._lily:
            return readaloud_lily.NAME
        try:
            return self.tts.voice().name()
        except Exception:
            return ""

    def _state(self, state, who=None):
        if who is not None and who is not self.tts:
            return                       # the voice not in use
        if state == State.Ready and not self.paused:
            self._next()
        elif state == State.Error:
            if who is not None and who is self._lily:
                self._without_lily()
                return
            self.queue = []
            self._say_status("Read Aloud stopped: the voice gave an error.")

    def _without_lily(self):
        """Lily failed (her part didn't load, or the speaker refused her
        sound): the computer's own voice carries on from the same piece."""
        self._lily_off = True
        log.error("Read Aloud: Lily is off for this session (%s)",
                  getattr(self._lily, "error", ""))
        self.tts = self._pick()
        if self.tts is None:
            self.queue = []
            self.total = 0
            self._say_status("Read Aloud stopped: Lily's voice couldn't "
                             "start and this computer has no other voice.")
            return
        self._apply_rate()
        self._say_status(LILY_OFF)
        if self._saying is not None and not self.paused:
            self.queue.insert(0, self._saying)
            self.said = max(0, self.said - 1)
            self._next()

    def _say_status(self, text):
        flash = getattr(self.win, "_flash", None)
        if flash:
            try:
                flash(text)
            except RuntimeError:       # the window closed while it spoke
                pass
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
        self._saying = (page, piece)
        self.tts.say(piece)
        if self.queue and hasattr(self.tts, "prepare"):
            self.tts.prepare(self.queue[0][1])   # Lily: ready before it's due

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
        if self.paused:
            self.paused = False
            if self.tts.state() == State.Paused:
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
        self._saying = None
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
        lily = self.lily_ok()
        tip = QLabel(
            ("Lily is QuantiSheet's own British voice. The others are the "
             "ones built into this computer. " if lily else
             "The voices are the ones built into this computer. ")
            + "Nothing you read is sent anywhere.")
        tip.setWordWrap(True)
        form.addRow(tip)
        voice = QComboBox()
        voice.setAccessibleName("Voice")
        names = [readaloud_lily.NAME] if lily else []
        tts = self._system()
        if tts is not None:
            seen = set(names)
            for v in _voices(tts):
                if v.name() not in seen:
                    seen.add(v.name())
                    names.append(v.name())
        voice.addItems(names)
        cur = self.voice_name()
        if cur in names:
            voice.setCurrentIndex(names.index(cur))
        form.addRow("Voice:", voice)
        if not lily and self._want is None:
            why = QLabel("Lily, QuantiSheet's own British voice, isn't "
                         "offered here: " + (
                             "she couldn't start on this computer."
                             if self._lily_off else
                             readaloud_lily.why_not()))
            why.setWordWrap(True)
            form.addRow(why)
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
