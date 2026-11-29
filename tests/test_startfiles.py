"""Files and folders given on the command line open in the window
(Nov 28, from the Chief of Staff's testing of 1.1.48: several PDFs, or
one .zip, .eml, .msg or folder, stopped with exit code 2 and nothing
opened). Made-up files only."""
import os
import sys

import pytest

from app import startfiles

PDF = b"%PDF-1.4\n%%EOF\n"


def _files(tmp_path):
    out = {}
    for name in ("a.pdf", "b.PDF", "Set.zip", "Mail.eml", "Mail.msg",
                 "tools.qstools", "notes.txt"):
        p = tmp_path / name
        p.write_bytes(PDF)
        out[name] = str(p)
    (tmp_path / "Made-up Job").mkdir()
    out["folder"] = str(tmp_path / "Made-up Job")
    return out


def test_what_counts_as_something_to_open(tmp_path):
    f = _files(tmp_path)
    for k in ("a.pdf", "b.PDF", "Set.zip", "Mail.eml", "Mail.msg",
              "tools.qstools", "folder"):
        assert startfiles.openable(f[k]), k
    for bad in (f["notes.txt"], str(tmp_path / "gone.pdf"), "info", "",
                "merge", "--help"):
        assert not startfiles.openable(bad), bad
    assert startfiles.all_openable([f["a.pdf"], f["b.PDF"], f["folder"]])
    assert not startfiles.all_openable([])
    assert not startfiles.all_openable([f["a.pdf"], "info"])
    assert startfiles.pick(["info", f["a.pdf"], f["notes.txt"], f["a.pdf"],
                            f["Set.zip"]]) == [f["a.pdf"], f["Set.zip"]]


def test_the_launcher_sends_files_to_the_window_and_words_to_the_tools(
        tmp_path, monkeypatch):
    from test_weblink import _launcher
    m = _launcher()
    got = {}
    import app.cli
    import app.main
    monkeypatch.setattr(app.main, "run", lambda argv: got.setdefault(
        "gui", list(argv)) and 0)
    monkeypatch.setattr(app.cli, "main", lambda args: got.setdefault(
        "cli", list(args)) and 2)
    monkeypatch.setattr(m, "_attach_windows_console", lambda: None)
    monkeypatch.setattr(m, "_convert_old_files", lambda: None)
    f = _files(tmp_path)
    for args in ([f["a.pdf"]], [f["a.pdf"], f["b.PDF"]], [f["Set.zip"]],
                 [f["Mail.eml"]], [f["Mail.msg"]], [f["folder"]],
                 [f["a.pdf"], f["Set.zip"], f["folder"]],
                 ["--new-window", f["a.pdf"], f["b.PDF"]], []):
        got.clear()
        monkeypatch.setattr(sys, "argv", ["QuantiSheet.exe"] + args)
        m.main()
        assert "gui" in got and "cli" not in got, args
    for args in (["info", f["a.pdf"]], ["merge", f["a.pdf"], f["b.PDF"]],
                 [f["notes.txt"]], [str(tmp_path / "gone.pdf")],
                 [f["a.pdf"], "--pages", "1"]):
        got.clear()
        monkeypatch.setattr(sys, "argv", ["QuantiSheet.exe"] + args)
        m.main()
        assert "cli" in got and "gui" not in got, args


def test_the_window_opens_a_folder_and_does_not_call_an_email_skipped(
        tmp_path, monkeypatch):
    pytest.importorskip("PySide6.QtWidgets")
    import fitz
    from email.message import EmailMessage
    from PySide6.QtCore import QMimeData, QPoint, Qt, QUrl
    from PySide6.QtGui import QDropEvent
    from PySide6.QtWidgets import QApplication, QMessageBox
    from app import browserhost, settings
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)
    monkeypatch.setenv("QUANTISHEET_SMOKE", "1")
    for name in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, name,
                            staticmethod(lambda *a, **k: 0))
    monkeypatch.setattr(browserhost, "folder", lambda: str(tmp_path / "dl"))
    doc = fitz.open()
    doc.new_page()
    data = doc.tobytes()
    doc.close()
    m = EmailMessage()
    m["Subject"] = "Made-up"
    m.set_content("x")
    m.add_attachment(data, maintype="application", subtype="pdf",
                     filename="E-1.pdf")
    eml = tmp_path / "Made-up.eml"
    eml.write_bytes(m.as_bytes())
    txt = tmp_path / "notes.txt"
    txt.write_text("x")
    job = tmp_path / "Made-up Job"
    job.mkdir()
    from app.main_window import MainWindow
    w = MainWindow()
    said = []
    monkeypatch.setattr(w, "_flash", lambda t, ms=0: said.append(t))
    try:
        # a folder given at start-up (open_path) is the project folder
        assert w.open_path(str(job)) is True
        assert os.path.normcase(w.documents.folder) == os.path.normcase(
            str(job))
        # a dropped email opens and is not reported as skipped
        del said[:]
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(eml))])
        w.dropEvent(QDropEvent(QPoint(50, 50), Qt.CopyAction, mime,
                               Qt.LeftButton, Qt.NoModifier))
        assert os.path.basename(w._path) == "E-1.pdf"
        assert not any("skipped" in t for t in said), said
        # something that really is skipped is still named
        del said[:]
        both = QMimeData()
        both.setUrls([QUrl.fromLocalFile(str(eml)),
                      QUrl.fromLocalFile(str(txt))])
        w.dropEvent(QDropEvent(QPoint(50, 50), Qt.CopyAction, both,
                               Qt.LeftButton, Qt.NoModifier))
        assert any("Not PDFs, skipped: notes.txt" in t for t in said)
        assert not any(".eml" in t for t in said if "skipped" in t)
    finally:
        for i in range(w.tabs.count()):
            v = getattr(w.tabs.widget(i), "view", None)
            if v is not None:
                v.dirty = False
        w.close()
        app.processEvents()


def test_a_running_copy_takes_what_a_first_start_takes(tmp_path):
    """Nov 28, Chief of Staff on 1.1.49: with QuantiSheet already running,
    a second start handing over a .zip, .eml, .msg or folder was ignored
    without a word; only .pdf and .qstools got through."""
    from app import singleinstance
    f = _files(tmp_path)
    sent = [f["a.pdf"], f["Set.zip"], f["Mail.eml"], f["Mail.msg"],
            f["folder"], f["tools.qstools"], f["notes.txt"],
            str(tmp_path / "gone.pdf"), 7, None, f["a.pdf"]]
    assert singleinstance.accepted(sent) == [
        f["a.pdf"], f["Set.zip"], f["Mail.eml"], f["Mail.msg"],
        f["folder"], f["tools.qstools"]]
    assert singleinstance.accepted("not a list") == []
    assert singleinstance.accepted({"a": 1}) == []
    assert singleinstance.accepted([]) == []


def test_the_running_window_opens_each_kind_it_is_handed(tmp_path,
                                                         monkeypatch):
    """What the running copy does with them: the same open_path a first
    start uses, so a zip, an email and a folder each open."""
    pytest.importorskip("PySide6.QtWidgets")
    import io
    import zipfile
    import fitz
    from email.message import EmailMessage
    from PySide6.QtWidgets import QApplication, QMessageBox
    from app import browserhost, settings, singleinstance
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)
    monkeypatch.setenv("QUANTISHEET_SMOKE", "1")
    for name in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, name,
                            staticmethod(lambda *a, **k: 0))
    monkeypatch.setattr(browserhost, "folder", lambda: str(tmp_path / "dl"))
    d = fitz.open()
    d.new_page()
    data = d.tobytes()
    d.close()
    (tmp_path / "Plain.pdf").write_bytes(data)
    zb = io.BytesIO()
    with zipfile.ZipFile(zb, "w") as z:
        z.writestr("Z-1.pdf", data)
    (tmp_path / "Set.zip").write_bytes(zb.getvalue())
    m = EmailMessage()
    m["Subject"] = "Made-up"
    m.set_content("x")
    m.add_attachment(data, maintype="application", subtype="pdf",
                     filename="E-1.pdf")
    (tmp_path / "Mail.eml").write_bytes(m.as_bytes())
    (tmp_path / "Made-up Job").mkdir()
    from app.main_window import MainWindow
    w = MainWindow()
    monkeypatch.setattr(w, "_flash", lambda t, ms=0: None)
    try:
        handed = singleinstance.accepted([
            str(tmp_path / "Plain.pdf"), str(tmp_path / "Set.zip"),
            str(tmp_path / "Mail.eml"), str(tmp_path / "Made-up Job")])
        assert len(handed) == 4
        for p in handed:                     # what main.py's take() does
            w.open_path(p)
        open_now = {os.path.basename(w.tabs.widget(i).path)
                    for i in range(w.tabs.count())
                    if getattr(w.tabs.widget(i), "path", None)}
        assert {"Plain.pdf", "Z-1.pdf", "E-1.pdf"} <= open_now
        assert os.path.normcase(w.documents.folder) == os.path.normcase(
            str(tmp_path / "Made-up Job"))
    finally:
        for i in range(w.tabs.count()):
            v = getattr(w.tabs.widget(i), "view", None)
            if v is not None:
                v.dirty = False
        w.close()
        app.processEvents()
