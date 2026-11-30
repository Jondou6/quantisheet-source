"""A saved email (.eml) opened or dropped on QuantiSheet (app/emldrop.py),
Nov 28. Made-up emails only."""
import io
import os
import zipfile
from email.message import EmailMessage

import pytest

from app import emldrop as ed, latedrop as ld

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


def _zip_bytes():
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("A-1.pdf", PDF)
    return b.getvalue()


def _mail(files, inner=None):
    m = EmailMessage()
    m["From"] = "sender@example.test"
    m["To"] = "estimator@example.test"
    m["Subject"] = "Made-up invitation to bid"
    m.set_content("Plans attached. http://example.test/do-not-follow")
    for name, data, kind in files:
        main, sub = kind.split("/")
        m.add_attachment(data, maintype=main, subtype=sub, filename=name)
    if inner is not None:
        m.add_attachment(inner)
    return m


def _save(tmp_path, m, name="Made-up.eml"):
    p = tmp_path / name
    p.write_bytes(m.as_bytes())
    return str(p)


def test_the_pdfs_and_zips_attached_are_saved_and_nothing_else(tmp_path):
    inner = _mail([("Inner Addendum.pdf", PDF + b"inner",
                    "application/pdf")])
    m = _mail([("Plans A.pdf", PDF, "application/pdf"),
               ("Set.zip", _zip_bytes(), "application/zip"),
               ("logo.png", b"\x89PNG", "image/png"),
               ("fake.pdf", b"MZ program", "application/pdf"),
               ("fake.zip", b"not a zip", "application/zip"),
               ("..\\..\\up.pdf", PDF, "application/pdf"),
               ("run.exe", b"MZ", "application/octet-stream")], inner)
    out = tmp_path / "dl"
    res = ed.extract(_save(tmp_path, m), str(out))
    assert res["error"] is None and res["left_out"] == 2
    assert sorted(os.path.basename(p) for p in res["paths"]) == [
        "Inner Addendum.pdf", "Plans A.pdf", "Set.zip", "up.pdf"]
    assert sorted(os.listdir(out)) == ["Inner Addendum.pdf", "Plans A.pdf",
                                       "Set.zip", "up.pdf"]
    assert sorted(os.listdir(tmp_path)) == ["Made-up.eml", "dl"]
    assert "4 attachments from the email" in ed.message(res)
    assert "2 left out" in ed.message(res)


def test_emails_that_cannot_be_used_say_why(tmp_path, monkeypatch):
    out = str(tmp_path / "dl")
    none = ed.extract(_save(tmp_path, _mail([("n.txt", b"x",
                                               "text/plain")])), out)
    assert none["error"] == "nothing"
    assert "no PDF attached" in ed.message(none)
    (tmp_path / "junk.eml").write_bytes(b"\x00\x01\x02 not an email")
    assert ed.extract(str(tmp_path / "junk.eml"), out)["error"] in (
        "not an email", "nothing")
    assert ed.extract(str(tmp_path / "gone.eml"), out)["error"] == \
        "not an email"
    monkeypatch.setattr(ed, "MAX_EML", 10)
    big = ed.extract(_save(tmp_path, _mail([("A.pdf", PDF,
                                             "application/pdf")])), out)
    assert big["error"] == "too big" and "too large" in ed.message(big)
    assert not os.path.exists(out)


def test_emails_inside_emails_stop_at_a_limit(tmp_path):
    m = _mail([("deep.pdf", PDF, "application/pdf")])
    for _ in range(ed.MAX_DEPTH + 2):
        m = _mail([], m)
    res = ed.extract(_save(tmp_path, m), str(tmp_path / "dl"))
    assert res["paths"] == [] and res["error"] == "nothing"


def test_a_dragged_email_is_read_from_a_private_copy(tmp_path):
    src = tmp_path / "sender" / "Made-up.eml"
    src.parent.mkdir()
    src.write_bytes(_mail([("A.pdf", PDF, "application/pdf")]).as_bytes())
    got = ld.keep([str(src)], str(tmp_path / "dl"))
    assert len(got) == 1 and got[0].endswith("email.eml")
    assert os.path.basename(os.path.dirname(got[0])).startswith(ld.EML_TEMP)
    assert open(got[0], "rb").read() == src.read_bytes()
    assert not os.path.exists(tmp_path / "dl")   # the email is not kept
    import shutil
    shutil.rmtree(os.path.dirname(got[0]))


def test_the_window_opens_a_saved_email_and_a_zip_by_open(tmp_path,
                                                          monkeypatch):
    pytest.importorskip("PySide6.QtWidgets")
    import fitz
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
    doc.new_page().insert_text((72, 72), "Made-up plan in an email")
    data = doc.tobytes()
    doc.close()
    zb = io.BytesIO()
    with zipfile.ZipFile(zb, "w") as z:
        z.writestr("Z-1.pdf", data)
    eml = _save(tmp_path, _mail([("E-1.pdf", data, "application/pdf"),
                                 ("Zipped.zip", zb.getvalue(),
                                  "application/zip")]))
    from app.main_window import MainWindow
    w = MainWindow()
    said = []
    monkeypatch.setattr(w, "_flash", lambda t, ms=0: said.append(t))
    try:
        assert w.open_path(eml) is True
        assert sorted(os.listdir(tmp_path / "dl")) == [
            "E-1.pdf", "Zipped", "Zipped.zip"]
        assert os.listdir(tmp_path / "dl" / "Zipped") == ["Z-1.pdf"]
        open_now = {os.path.basename(w.tabs.widget(i).path)
                    for i in range(w.tabs.count())
                    if getattr(w.tabs.widget(i), "path", None)}
        assert {"E-1.pdf", "Z-1.pdf"} <= open_now
        assert any("2 attachments from the email" in t for t in said)
        # an email with nothing to open says so
        empty = _save(tmp_path, _mail([]), "empty.eml")
        assert w.open_path(empty) is False
        assert any("no PDF attached" in t for t in said)
        # a dragged email's private copy is removed once it is read
        got = ld.keep([eml], str(tmp_path / "dl2"))
        assert w.open_path(got[0]) is True
        assert not os.path.exists(os.path.dirname(got[0]))
        # dropped files: a saved email counts, like a PDF
        from PySide6.QtCore import QMimeData, QUrl
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(eml)])
        assert len(w._dropped_pdfs(mime)) == 1
    finally:
        for i in range(w.tabs.count()):
            v = getattr(w.tabs.widget(i), "view", None)
            if v is not None:
                v.dirty = False
        w.close()
        app.processEvents()
