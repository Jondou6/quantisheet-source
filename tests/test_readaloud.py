"""Read Aloud (View > Read Aloud, Dec 10). The speaking is tried with
Qt's own "mock" voice; no real voice is heard in the tests."""
import os

import pytest

fitz = pytest.importorskip("fitz")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import readaloud  # noqa: E402
from test_gui import ANSWERS, win, qapp  # noqa: E402,F401


def test_pieces_are_sentences():
    got = readaloud.pieces("Install per plan. See detail 4/A-501!  Then "
                           "patch.\n\nNOTES:\n1. Verify in field")
    assert got == ["Install per plan.", "See detail 4/A-501!", "Then patch.",
                   "NOTES:", "1.", "Verify in field"]
    assert readaloud.pieces("") == [] and readaloud.pieces(" \n - \n") == []


def test_a_long_sentence_is_cut_at_a_comma_or_a_space():
    long = ", ".join(f"item number {i}" for i in range(60))
    got = readaloud.pieces(long)
    assert len(got) > 2 and all(len(p) <= readaloud.MAX_PIECE for p in got)
    assert " ".join(got).replace(" ", "") == long.replace(" ", "")
    solid = "x" * 700
    assert all(len(p) <= readaloud.MAX_PIECE for p in readaloud.pieces(solid))


def _doc():
    d = fitz.open()
    for words in ("First page. It has two sentences.", "",
                  "Third page here."):
        p = d.new_page()
        if words:
            p.insert_text((72, 100), words, fontsize=12)
    return d


def test_plan_by_page():
    d = _doc()
    assert readaloud.plan(d, 0) == [(0, "First page."),
                                    (0, "It has two sentences.")]
    assert readaloud.plan(d, 1) == []
    assert [p for p, _t in readaloud.plan(d, 0, 2)] == [0, 0, 2]
    assert readaloud.plan(d, 2, 99) == [(2, "Third page here.")]


def _mock_reader(win):
    pytest.importorskip("PySide6.QtTextToSpeech")
    from PySide6.QtTextToSpeech import QTextToSpeech
    if "mock" not in QTextToSpeech.availableEngines():
        pytest.skip("Qt's mock voice isn't in this build")
    from app import readaloud_ui
    win._reader = None
    return readaloud_ui.reader(win, engine="mock")


def _wait(qapp, cond, ms=8000):
    import time
    end = time.time() + ms / 1000
    while time.time() < end and not cond():
        qapp.processEvents()
        time.sleep(0.01)
    return cond()


def test_reads_a_page_then_finishes(win, qapp):
    v = win._view
    v.apply_marks([(0, "add_text", {"pt": [72, 100],
                                    "text": "Hello there. Second bit."})])
    r = _mock_reader(win)
    said = []
    assert r._ready()
    real = r.tts.say
    r.tts.say = lambda t: (said.append(t), real(t))[1]
    n = r.read_page()
    if not n:
        pytest.skip("the test plan has no words on page 1")
    assert r.is_reading()
    assert _wait(qapp, lambda: not r.is_reading())
    assert len(said) == n and said[0]


def test_pause_resume_and_stop(win, qapp):
    r = _mock_reader(win)
    assert r._ready()
    items = [(None, f"Piece number {i} of the words.") for i in range(6)]
    assert r._start(items, "the test words") == 6
    assert r.pause() and r.paused
    left = len(r.queue)
    for _ in range(20):
        qapp.processEvents()
    assert len(r.queue) == left                 # nothing more said
    assert r.pause() and not r.paused           # carries on
    assert r.stop() and not r.queue and not r.is_reading()
    assert r.stop() is False


def test_no_words_and_no_selection_say_so(win, qapp, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    told = []
    monkeypatch.setattr(QMessageBox, "information",
                        staticmethod(lambda *a, **k: told.append(a[2])))
    r = _mock_reader(win)
    assert r._start([], "on page 1") == 0
    assert "no words to read" in told[-1] and "Make Searchable" in told[-1]
    win._view.text_sel = None
    assert r.read_selection() == 0
    assert "Select some words first" in told[-1]


def test_no_voice_is_explained(win, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from app import readaloud_ui
    told = []
    monkeypatch.setattr(QMessageBox, "information",
                        staticmethod(lambda *a, **k: told.append(a[2])))
    monkeypatch.setattr(readaloud_ui, "_engine", lambda name=None: None)
    monkeypatch.setattr(readaloud_ui.readaloud_lily, "available",
                        lambda: False)
    win._reader = None
    r = readaloud_ui.reader(win)
    assert r.read_page() == 0
    assert "no voice" in told[-1] and "Speech Dispatcher" in told[-1]
    win._reader = None


def test_voice_and_speed_are_kept(win, qapp):
    from app import settings
    r = _mock_reader(win)
    dlg = r.settings_dialog(show=False)
    assert dlg is not None and dlg.voice.count() >= 1
    dlg.speed.setValue(5)
    dlg.accept()
    assert settings.get("read_aloud_rate") == 0.5
    assert r.tts.rate() == pytest.approx(0.5)


def test_the_menu_has_it(win):
    texts = []

    def walk(menu):
        for a in menu.actions():
            if a.menu():
                texts.append(a.text())
                walk(a.menu())
            else:
                texts.append(a.text())
    walk(win.menuBar())
    for want in ("Read Aloud", "Read This Page",
                 "Read to the End of the Document", "Read Selected Text",
                 "Pause / Resume Reading", "Stop Reading",
                 "Voice and Speed…"):
        assert want in texts, want


def test_the_web_version_cuts_the_words_the_same_way():
    import json
    import shutil
    import subprocess
    if not shutil.which("node"):
        pytest.skip("node isn't installed")
    root = os.path.join(os.path.dirname(__file__), "..")
    texts = ["Install per plan. See detail 4/A-501!  Then patch.\n\nNOTES:"
             "\n1. Verify in field",
             ", ".join(f"item number {i}" for i in range(60)),
             "x" * 700, " \n - \n", "Caf\u00e9 ouvert; ferm\u00e9: non?"]
    js = ("global.window={};require(process.argv[1]);"
          "const t=JSON.parse(process.argv[2]);"
          "console.log(JSON.stringify(t.map(window.QSRead.pieces)))")
    r = subprocess.run(["node", "-e", js,
                        os.path.join(root, "web_app", "web-read.js"),
                        json.dumps(texts)], capture_output=True, text=True,
                       encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == [readaloud.pieces(t) for t in texts]


def test_it_is_packaged_and_in_the_web_build():
    import sys
    root = os.path.join(os.path.dirname(__file__), "..")
    with open(os.path.join(root, "quantisheet.spec"), encoding="utf-8") as f:
        assert '"PySide6.QtTextToSpeech"' in f.read()
    sys.path.insert(0, os.path.join(root, "tools"))
    import build_web_app as tool
    assert "web-read.js" in tool.SCRIPTS


# ---- Lily, the British voice that comes with QuantiSheet (Dec 11) ---------
def test_lily_speed_and_missing_file(monkeypatch, tmp_path):
    from app import readaloud_lily as lily
    assert lily.speed_for(0) == 1.0 and lily.speed_for(1) == 1.6
    assert lily.speed_for(-1) == 0.6 and lily.speed_for("x") == 1.0
    assert os.path.isfile(os.path.join(lily.folder(), lily.STYLE))
    assert os.path.getsize(os.path.join(lily.folder(), lily.STYLE)) > 500000
    monkeypatch.setattr(lily, "_failed", "")
    monkeypatch.setattr(lily, "folder", lambda: str(tmp_path))
    assert not lily.available() and "isn't in this copy" in lily.why_not()


def test_lily_really_speaks_when_her_model_is_here():
    from app import readaloud_lily as lily
    if not lily.available():
        pytest.skip("Lily's model isn't fetched (tools/fetch_voice.py)")
    pcm, rate = lily.speak("See detail 4 on sheet A-501.")
    assert rate == 24000 and len(pcm) > rate          # over half a second
    assert lily.speak(" --- ")[0] == b""


def _fake_sink():
    from PySide6.QtCore import QObject, QTimer, Signal

    class St:
        def __init__(self, name):
            self.name = name

    class Sink(QObject):
        stateChanged = Signal(object)
        played = []

        def start(self, buf):
            Sink.played.append(bytes(buf.data()))
            QTimer.singleShot(5, lambda: self.stateChanged.emit(
                St("IdleState")))

        def stop(self):
            pass

        def suspend(self):
            pass

        def resume(self):
            pass
    Sink.played = []
    return Sink


def _lily_voice(speak=None, cls=None):
    from app import readaloud_ui
    asked = []

    def say(text, speed):
        asked.append((text, speed))
        if "boom" in text:
            raise RuntimeError("no voice part")
        return text.encode() * 2, 24000
    sink = _fake_sink()
    v = (cls or readaloud_ui.LilyVoice)(speak=speak or say, sink=sink)
    return v, asked, sink


def test_lily_voice_says_a_piece_and_has_the_next_one_ready(qapp):
    from app.readaloud_ui import State
    v, asked, sink = _lily_voice()
    states = []
    v.stateChanged.connect(states.append)
    v.setRate(1.0)
    v.say("one")
    v.prepare("two")
    assert v.state() == State.Speaking
    assert _wait(qapp, lambda: State.Ready in states)
    assert sink.played == [b"oneone"] and asked[0] == ("one", 1.6)
    assert _wait(qapp, lambda: len(asked) == 2)
    for _ in range(20):
        qapp.processEvents()
    v.say("two")                           # already made: not asked again
    assert _wait(qapp, lambda: states.count(State.Ready) == 2)
    assert len(asked) == 2 and sink.played[-1] == b"twotwo"


def test_lily_voice_pause_stop_and_error(qapp):
    from app.readaloud_ui import State
    v, asked, sink = _lily_voice()
    v.say("held")
    v.pause()                              # before the sound was made
    assert v.state() == State.Paused
    assert _wait(qapp, lambda: len(asked) == 1)
    for _ in range(30):
        qapp.processEvents()
    assert sink.played == []               # nothing plays while paused
    v.resume()
    assert _wait(qapp, lambda: v.state() == State.Ready)
    assert sink.played == [b"heldheld"]
    v.say("gone")
    v.stop()
    assert v.state() == State.Ready
    v.say("boom")
    assert _wait(qapp, lambda: v.state() == State.Error)
    assert "no voice part" in v.error


def test_lily_is_the_voice_unless_another_was_chosen(win, qapp, monkeypatch):
    from app import readaloud_ui, settings
    lily = readaloud_ui.readaloud_lily
    monkeypatch.setattr(lily, "available", lambda: True)
    made = []
    real = readaloud_ui.LilyVoice

    def voice(parent=None):
        v, _asked, sink = _lily_voice(cls=real)
        v.setParent(parent)
        made.append((v, sink))
        return v
    monkeypatch.setattr(readaloud_ui, "LilyVoice", voice)
    # a computer voice chosen before Lily existed gives way to her, once
    settings.set("read_aloud_lily_offered", False)
    settings.set("read_aloud_voice", "Microsoft David")
    win._reader = None
    r = readaloud_ui.reader(win)
    assert r._start([(None, "First."), (None, "Second.")], "the test") == 2
    assert r.voice_name() == lily.NAME
    assert settings.get("read_aloud_voice") == ""
    assert _wait(qapp, lambda: not r.is_reading())
    assert made[0][1].played == [b"First.First.", b"Second.Second."]
    dlg = r.settings_dialog(show=False)
    assert dlg.voice.itemText(0) == lily.NAME and dlg.voice.currentIndex() == 0
    win._reader = None
    settings.set("read_aloud_voice", "")


def test_when_lily_fails_the_computer_voice_carries_on(win, qapp,
                                                       monkeypatch):
    pytest.importorskip("PySide6.QtTextToSpeech")
    from PySide6.QtTextToSpeech import QTextToSpeech
    if "mock" not in QTextToSpeech.availableEngines():
        pytest.skip("Qt's mock voice isn't in this build")
    from app import readaloud_ui, settings
    monkeypatch.setattr(readaloud_ui.readaloud_lily, "available",
                        lambda: True)
    real = readaloud_ui.LilyVoice
    monkeypatch.setattr(readaloud_ui, "LilyVoice",
                        lambda parent=None: _lily_voice(cls=real)[0])
    monkeypatch.setattr(readaloud_ui, "_engine",
                        lambda name=None: QTextToSpeech("mock"))
    settings.set("read_aloud_voice", "")
    win._reader = None
    r = readaloud_ui.reader(win)
    told = []
    r._say_status = told.append
    assert r._start([(None, "boom one."), (None, "Then two.")], "it") == 2
    assert _wait(qapp, lambda: r._lily_off)
    assert r.tts is r._sys and readaloud_ui.LILY_OFF in told
    said = []
    real = r.tts.say
    r.tts.say = lambda t: (said.append(t), real(t))[1]
    assert _wait(qapp, lambda: not r.is_reading())
    assert said == ["Then two."]           # "boom one." was said again by
    assert not r.lily_ok()                 # the computer's voice already
    win._reader = None


def test_the_british_computer_voice_is_preferred():
    from PySide6.QtCore import QLocale
    from app import readaloud_ui

    class V:
        def __init__(self, name, loc):
            self._n, self._l = name, QLocale(loc)

        def name(self):
            return self._n

        def locale(self):
            return self._l
    vs = [V("David", "en_US"), V("Hazel", "en_GB"),
          V("Serena (Premium)", "en_GB"), V("Amelie", "fr_FR")]
    assert readaloud_ui.british(vs).name() == "Serena (Premium)"
    assert readaloud_ui.british(vs[:2]).name() == "Hazel"
    assert readaloud_ui.british([vs[0], vs[3]]) is None


def test_sound_is_fitted_to_a_speaker_that_wants_another_format():
    pytest.importorskip("PySide6.QtMultimedia")
    import numpy as np
    from PySide6.QtMultimedia import QAudioFormat
    from app import readaloud_ui
    fmt = QAudioFormat()
    fmt.setSampleRate(48000)
    fmt.setChannelCount(2)
    fmt.setSampleFormat(QAudioFormat.SampleFormat.Float)
    pcm = (np.sin(np.arange(2400) / 10) * 20000).astype("<i2").tobytes()
    out = np.frombuffer(readaloud_ui._fit(pcm, fmt), dtype="<f4")
    assert len(out) == 2400 * 2 * 2 and abs(out).max() <= 1.0
    assert (out[0::2] == out[1::2]).all()


def test_lily_is_packaged_and_fetched():
    import json
    root = os.path.join(os.path.dirname(__file__), "..")
    with open(os.path.join(root, "quantisheet.spec"), encoding="utf-8") as f:
        spec = f.read()
    for want in ("kokoro_onnx", "espeakng_loader", "onnxruntime",
                 "PySide6.QtMultimedia"):
        assert want in spec, want
    with open(os.path.join(root, "tools", "voice_files.json"),
              encoding="utf-8") as f:
        man = json.load(f)
    from app import readaloud_lily as lily
    assert man["model"]["name"] == lily.MODEL
    assert len(man["model"]["sha256"]) == 64
    with open(os.path.join(root, "requirements.txt"), encoding="utf-8") as f:
        req = f.read()
    assert "kokoro-onnx" in req and "onnxruntime" in req


def test_the_web_version_picks_the_devices_british_voice():
    import json
    import shutil
    import subprocess
    if not shutil.which("node"):
        pytest.skip("node isn't installed")
    root = os.path.join(os.path.dirname(__file__), "..")
    lists = [
        [{"name": "Samantha", "lang": "en-US"}, {"name": "Daniel",
                                                 "lang": "en-GB"},
         {"name": "Serena (Premium)", "lang": "en-GB"}],
        # a voice that sends the words to a server is never picked
        [{"name": "Google UK English Female", "lang": "en-GB",
          "localService": False},
         {"name": "Microsoft Hazel", "lang": "en-GB", "localService": True}],
        [{"name": "English United Kingdom", "lang": "en_GB"}],
        [{"name": "Samantha", "lang": "en-US"}], []]
    js = ("global.window={};require(process.argv[1]);"
          "const t=JSON.parse(process.argv[2]);"
          "console.log(JSON.stringify(t.map((l)=>{const v="
          "window.QSRead.british(l);return v?v.name:null})))")
    r = subprocess.run(["node", "-e", js,
                        os.path.join(root, "web_app", "web-read.js"),
                        json.dumps(lists)], capture_output=True, text=True,
                       timeout=60)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == ["Serena (Premium)", "Microsoft Hazel",
                                    "English United Kingdom", None, None]
