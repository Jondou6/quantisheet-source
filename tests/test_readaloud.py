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
                       timeout=60)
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
