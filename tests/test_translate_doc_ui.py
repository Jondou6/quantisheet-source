"""Review > AI: Translate Document (app/translate_doc_ui.py, Dec 10): the
copy is saved beside the open PDF, the open PDF is not changed, and the
AI run goes through the user's own AI connection. The translator is a
stand-in."""
import fitz
import pytest

from app import translate_doc as td
from test_gui import win, qapp                              # noqa: F401
from test_translate_doc import _spec, _words, fake


def _open_spec(win, tmp_path):
    path = str(tmp_path / "made-up spec.pdf")
    _spec(path)
    win.open_path(path)
    return path


def test_the_command_saves_a_copy_and_leaves_the_open_pdf(win, tmp_path,
                                                          monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: None)
    path = _open_spec(win, tmp_path)
    before = open(path, "rb").read()
    out = str(tmp_path / "made-up spec (Spanish).pdf")
    res = win.translate_document("Spanish", out=out, texts_fn=fake)
    assert res and res["made"]["written"] >= 8
    assert "Theo Contractoro" in _words(fitz.open(out))
    assert open(path, "rb").read() == before         # the original file
    assert win._path == out                          # the copy is opened
    assert not [n for n in __import__("os").listdir(tmp_path)
                if n.endswith(".translating")]


def test_the_copy_cannot_replace_the_open_pdf(win, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    said = []
    monkeypatch.setattr(QMessageBox, "warning",
                        lambda *a, **k: said.append(a[2]))
    path = _open_spec(win, tmp_path)
    assert win.translate_document("Spanish", out=path, texts_fn=fake) is None
    assert said and "can't replace" in said[0]


def test_the_ai_run_goes_through_the_connection_and_can_be_cancelled(
        win, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from app import bg
    from app.ai import review
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: None)
    runs, asked = [], []
    monkeypatch.setattr(bg, "run", lambda fn, ok, bad, parent=None, **k:
                        runs.append((fn, ok, bad)))

    def texts(ts, language, batch=25):
        asked.append((list(ts), language, batch))
        return fake(ts)
    monkeypatch.setattr(review, "translate_texts", texts)
    _open_spec(win, tmp_path)
    out = str(tmp_path / "es.pdf")
    busy = win.translate_document("Spanish", out=out)
    assert busy is not None and "Nothing leaves this PC" in busy.labelText()
    fn, ok, bad = runs[-1]
    res = fn()                       # what the worker thread does
    assert asked and asked[0][1] == "Spanish"
    assert all(len(a[0]) <= td.BATCH_ITEMS for a in asked)
    ok(res)
    assert "Theo Contractoro" in _words(fitz.open(out))
    # Cancel before anything came back: nothing is saved
    out2 = str(tmp_path / "es2.pdf")
    busy = win.translate_document("Spanish", out=out2)
    from PySide6.QtWidgets import QPushButton
    busy.findChild(QPushButton).click()
    fn, ok, bad = runs[-1]
    with pytest.raises(td.Stopped):
        fn()
    bad("Stopped before anything was translated.")
    import os
    assert not os.path.exists(out2) and not os.path.exists(
        out2 + ".translating")
    assert "nothing was saved" in win.statusBar().currentMessage()


def test_the_window_counts_before_it_starts(win, tmp_path):
    from app import translate_doc_ui
    _open_spec(win, tmp_path)
    data = win._view.doc.tobytes()

    def info_for(spec):
        d = fitz.open(stream=data, filetype="pdf")
        return td.units(d, spec)["info"]
    dlg = translate_doc_ui.TranslateDialog(
        win, 0, 1, "The AI on this PC", "Nothing leaves this PC.", info_for)
    assert "to translate on 1 page" in dlg.note.text()
    dlg.some.setChecked(True)
    dlg.pages.setText("9")
    dlg._ok()
    assert "between 1 and 1" in dlg.note.text() and not dlg.result()
    assert translate_doc_ui.default_out("/x/plans.pdf", "Spanish") == \
        "/x/plans (Spanish).pdf"


def test_the_command_is_on_the_review_menu(win):
    names = [a.text() for a in win.findChildren(
        __import__("PySide6.QtGui", fromlist=["QAction"]).QAction)]
    assert "AI: Translate Document…" in names
