"""A zipped bid set dropped on QuantiSheet (app/zipdrop.py), Nov 28.
Made-up names and bytes only."""
import os
import zipfile

import pytest

from app import outlookdrop as od, zipdrop as zd

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


def _zip(path, files, password=False):
    with zipfile.ZipFile(path, "w") as f:
        for name, data in files:
            f.writestr(name, data)
    if password:                        # mark every entry as encrypted
        raw = bytearray(open(path, "rb").read())
        at = 0
        while True:
            at = raw.find(b"PK\x03\x04", at)
            if at < 0:
                break
            raw[at + 6] |= 1
            at += 4
        at = 0
        while True:
            at = raw.find(b"PK\x01\x02", at)
            if at < 0:
                break
            raw[at + 8] |= 1
            at += 4
        open(path, "wb").write(bytes(raw))
    return str(path)


def test_the_pdfs_in_a_zip_are_saved_in_sheet_order(tmp_path):
    z = _zip(tmp_path / "Made-up Bid Set.zip", [
        ("plans/A-10.pdf", PDF), ("plans/A-2.pdf", PDF),
        ("specs/A-2.pdf", PDF), ("notes.txt", b"x"),
        ("__MACOSX/._A-2.pdf", b"junk"), ("plans/", b"")])
    out = tmp_path / "out"
    res = zd.extract(z, str(out))
    assert res["error"] is None and res["left_out"] == 0
    assert res["folder"] == str(out / "Made-up Bid Set")
    assert [os.path.basename(p) for p in res["paths"]] == [
        "A-2.pdf", "A-10.pdf", "A-2 (2).pdf"]
    assert sorted(os.listdir(res["folder"])) == ["A-10.pdf", "A-2 (2).pdf",
                                                 "A-2.pdf"]
    assert open(res["paths"][0], "rb").read() == PDF
    # the same .zip again gets its own folder; nothing is overwritten
    again = zd.extract(z, str(out))
    assert again["folder"] == str(out / "Made-up Bid Set (2)")
    assert "3 PDFs from the .zip" in zd.message(res)
    assert "Opened the first 2" in zd.message(res, 2)


def test_nothing_in_a_zip_is_trusted(tmp_path):
    z = _zip(tmp_path / "set.zip", [
        ("../../outside.pdf", PDF), ("C:/Made-up/abs.pdf", PDF),
        ("fake.pdf", b"MZ this is a program"), ("inner.zip", b"PK\x03\x04"),
        ("run.exe", b"MZ"), ("con.pdf", PDF)])
    out = tmp_path / "out"
    res = zd.extract(z, str(out))
    assert res["left_out"] == 1                       # fake.pdf
    for p in res["paths"]:
        assert os.path.dirname(p) == res["folder"]
        assert open(p, "rb").read(5) == b"%PDF-"
    assert sorted(os.path.basename(p) for p in res["paths"]) == [
        "_con.pdf", "abs.pdf", "outside.pdf"]
    assert os.listdir(tmp_path) == ["out", "set.zip"] or \
        sorted(os.listdir(tmp_path)) == ["out", "set.zip"]
    assert "1 left out" in zd.message(res)


def test_a_zip_that_lies_about_its_size_is_cut_off(tmp_path, monkeypatch):
    z = _zip(tmp_path / "big.zip", [("A.pdf", PDF + b" " * 5000),
                                    ("B.pdf", PDF)])
    monkeypatch.setattr(zd, "MAX_ONE", 2000)
    res = zd.extract(z, str(tmp_path / "out"))
    assert [os.path.basename(p) for p in res["paths"]] == ["B.pdf"]
    assert res["left_out"] == 1
    assert os.listdir(res["folder"]) == ["B.pdf"]     # no half file kept
    monkeypatch.setattr(zd, "MAX_FILES", 1)
    res = zd.extract(_zip(tmp_path / "many.zip", [("1.pdf", PDF),
                                                  ("2.pdf", PDF)]),
                     str(tmp_path / "out"))
    assert len(res["paths"]) == 1 and res["left_out"] == 1


def test_zips_that_cannot_be_used_say_why(tmp_path):
    out = str(tmp_path / "out")
    none = zd.extract(_zip(tmp_path / "n.zip", [("notes.txt", b"x")]), out)
    assert none["error"] == "no pdfs" and "no PDFs" in zd.message(none)
    (tmp_path / "bad.zip").write_bytes(b"not a zip at all")
    bad = zd.extract(str(tmp_path / "bad.zip"), out)
    assert bad["error"] == "not a zip" and "Unzip it" in zd.message(bad)
    locked = zd.extract(_zip(tmp_path / "p.zip", [("A.pdf", PDF)],
                             password=True), out)
    assert locked["error"] == "password"
    assert "password" in zd.message(locked)
    only_fake = zd.extract(_zip(tmp_path / "f.zip", [("A.pdf", b"MZ")]),
                           out)
    assert only_fake["error"] == "damaged" and only_fake["folder"] is None
    assert not os.path.exists(out) or os.listdir(out) == []


def test_a_zip_attachment_dragged_from_outlook(tmp_path):
    from test_outlookdrop import Att, Mime, Window, _outlook
    z = open(_zip(tmp_path / "src.zip", [("A-101.pdf", PDF)]), "rb").read()
    dl = tmp_path / "dl"
    m = Mime(["Made-up Bid Set.zip"], z)
    assert od.pdf_names(m) == ["Made-up Bid Set.zip"]
    paths, wait = od.save(m, str(dl))
    assert wait == [] and paths == [str(dl / "Made-up Bid Set.zip")]
    assert zipfile.is_zipfile(paths[0])
    # a name that says .zip over PDF bytes (or the other way) is not saved
    assert od.save(Mime(["x.zip"], PDF), str(dl)) == ([], [])
    assert od.save(Mime(["x.pdf"], z), str(dl)) == ([], [])
    # fetched from Outlook by name; a fake .zip is not kept
    win = Window(selected=[Att("Set B.zip", z), Att("Fake.zip", b"MZ"),
                           Att("A.pdf")])
    got = od.later(["Set B.zip", "Fake.zip", "A.pdf"], str(dl),
                   _outlook(win))
    assert sorted(os.path.basename(p) for p in got) == ["A.pdf",
                                                        "Set B.zip"]
    assert "Fake.zip" not in os.listdir(dl)
    # a whole email: its .zip comes along with its PDFs
    one = Window(item_atts=[Att("C.zip", z), Att("D.pdf"),
                            Att("Notes.docx", b"PK")])
    got = od.later([od.WHOLE], str(dl), _outlook(one))
    assert [os.path.basename(p) for p in got] == ["C.zip", "D.pdf"]


def test_the_window_opens_a_dropped_zip(tmp_path, monkeypatch):
    pytest.importorskip("PySide6.QtWidgets")
    import fitz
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
    doc.new_page().insert_text((72, 72), "Made-up plan in a zip")
    data = doc.tobytes()
    doc.close()
    z = _zip(tmp_path / "Made-up Addendum.zip",
             [("A-1.pdf", data), ("A-2.pdf", data), ("A-3.pdf", data)])
    from app.main_window import MainWindow
    w = MainWindow()
    said = []
    monkeypatch.setattr(w, "_flash", lambda t, ms=0: said.append(t))
    try:
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(z)])
        assert w._dropped_zips(mime) == [z.replace("\\", "/")] or \
            os.path.normcase(w._dropped_zips(mime)[0]) == os.path.normcase(z)
        ev = QDropEvent(QPoint(50, 50), Qt.CopyAction, mime, Qt.LeftButton,
                        Qt.NoModifier)
        w.dropEvent(ev)
        assert ev.isAccepted()
        folder = tmp_path / "dl" / "Made-up Addendum"
        assert sorted(os.listdir(folder)) == ["A-1.pdf", "A-2.pdf",
                                              "A-3.pdf"]
        assert os.path.normcase(w._path) == os.path.normcase(
            str(folder / "A-3.pdf"))
        assert any("3 PDFs from the .zip" in t for t in said)
        # no room left: saved, none opened, and it says so
        del said[:]
        assert w._open_zip(z, room=0) == 0
        assert any("Opened the first 0" in t for t in said)
        # a .zip with nothing to open says so and opens nothing
        empty = _zip(tmp_path / "empty.zip", [("notes.txt", b"x")])
        assert w._open_zip(empty) == 0
        assert any("no PDFs" in t for t in said)
    finally:
        for i in range(w.tabs.count()):
            v = getattr(w.tabs.widget(i), "view", None)
            if v is not None:
                v.dirty = False
        w.close()
        app.processEvents()
