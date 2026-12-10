"""Client Page: one folder for a client, with the company's look, the
files, a word search and typed answers (made-up files)."""
import json
import os
import re
import zipfile

import fitz
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import clientpage as cp, settings          # noqa: E402
from test_gui import ANSWERS, qapp, win             # noqa: E402,F401


def _pdf(path, pages):
    doc = fitz.open()
    for text in pages:
        p = doc.new_page()
        if text:
            p.insert_text((72, 100), text, fontsize=11)
    doc.save(str(path))
    doc.close()
    return str(path)


@pytest.fixture
def job(tmp_path):
    src = tmp_path / "job"
    src.mkdir()
    specs = _pdf(src / "Specs.pdf", [
        "SECTION 07 50 00 ROOFING",
        "WARRANTY. Twenty year manufacturer warranty on the membrane.",
        "PAINT. Two finish coats, colour by owner <b>bold</b>."])
    plans = _pdf(src / "Plans & details #2.pdf", ["A-101 FLOOR PLAN", ""])
    other = src / "Schedule.xlsx"
    other.write_bytes(b"not really a spreadsheet")
    return tmp_path, [specs, plans, str(other)]


def _index(text):
    m = re.search(r'<script type="application/json" id="qs-index">(.*?)'
                  r"</script>", text, re.S)
    return json.loads(m.group(1))


def test_folder_has_the_page_the_files_and_a_zip(job):
    tmp, files = job
    got = cp.build(str(tmp / "out"), files, project="Maple St <Reno>",
                   company={"name": "Dou & Sons", "phone": "555-0100",
                            "email": "office@example.com",
                            "website": "example.com"},
                   note="Here are the files.", tint="#0a7")
    assert os.path.isfile(got["index"])
    names = sorted(os.listdir(os.path.join(got["folder"], "files")))
    assert names == ["Plans & details #2.pdf", "Schedule.xlsx", "Specs.pdf"]
    text = open(got["index"], encoding="utf-8").read()
    assert "Maple St &lt;Reno&gt;" in text and "Dou &amp; Sons" in text
    assert "<Reno>" not in text
    assert "--c:#00aa77" in text
    # links are relative and safe for odd names
    assert 'href="files/Plans%20%26%20details%20%232.pdf"' in text
    assert 'href="mailto:office@example.com"' in text
    assert 'href="https://example.com"' in text
    assert got["searchable_pages"] == 4
    with zipfile.ZipFile(got["zip"]) as z:
        assert sorted(z.namelist()) == [
            "out/files/Plans & details #2.pdf", "out/files/Schedule.xlsx",
            "out/files/Specs.pdf", "out/index.html"]


def test_page_asks_nothing_of_the_internet(job):
    tmp, files = job
    got = cp.build(str(tmp / "out"), files, project="Job")
    text = open(got["index"], encoding="utf-8").read()
    # no outside script, style, font or picture
    assert not re.search(r'(?:src|href)="(?:https?:)?//', text)
    assert "@import" not in text and "url(" not in text
    assert "fetch(" not in text and "XMLHttpRequest" not in text


def test_search_index_holds_each_page_and_cannot_break_out(job):
    tmp, files = job
    got = cp.build(str(tmp / "out"), files, project="Job")
    text = open(got["index"], encoding="utf-8").read()
    idx = _index(text)
    specs = [f for f in idx if f["name"] == "Specs.pdf"][0]
    assert [p[0] for p in specs["pages"]] == [1, 2, 3]
    assert "Twenty year manufacturer warranty" in specs["pages"][1][1]
    # words from the PDF never land in the page as tags
    assert "<b>bold</b>" not in text
    assert "<b>bold</b>" in specs["pages"][2][1]
    plans = [f for f in idx if f["name"].startswith("Plans")][0]
    assert [p[0] for p in plans["pages"]] == [1]      # the blank page is out
    assert [f for f in idx if f["name"] == "Schedule.xlsx"][0]["pages"] == []


def test_a_script_in_a_pdf_stays_text(tmp_path):
    bad = _pdf(tmp_path / "x.pdf", ["</script><script>alert(1)</script>"])
    got = cp.build(str(tmp_path / "out"), [bad], project="</title><script>")
    text = open(got["index"], encoding="utf-8").read()
    assert text.count("<script") == 2 and "alert(1)</script>" not in text
    assert "</script><script>alert(1)" in _index(text)[0]["pages"][0][1]


def test_typed_answers(job):
    tmp, files = job
    typed = ("1. Q: When do you start?\nA: Monday, weather allowing.\n\n"
             "What is the roof warranty?\nTwenty years.\nSee Specs p.2.\n\n"
             "A question with no answer\n\n"
             "2. What paint?\n   Answer (AI, check the sources): Two coats.")
    assert cp.parse_answers(typed) == [
        {"q": "When do you start?", "a": "Monday, weather allowing."},
        {"q": "What is the roof warranty?",
         "a": "Twenty years.\nSee Specs p.2."},
        {"q": "What paint?", "a": "Two coats."}]
    got = cp.build(str(tmp / "out"), files, answers=typed)
    text = open(got["index"], encoding="utf-8").read()
    assert got["answers"] == 3
    assert "<dt>When do you start?</dt><dd>Monday, weather allowing.</dd>" \
        in text
    assert "no answer" not in text


def test_logo_goes_inside_the_page(job):
    tmp, files = job
    logo = tmp / "logo.png"
    pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 40, 20))
    pix.clear_with(200)
    pix.save(str(logo))
    got = cp.build(str(tmp / "out"), files,
                   company={"name": "Dou", "logo": str(logo)})
    text = open(got["index"], encoding="utf-8").read()
    assert '<img src="data:image/png;base64,' in text
    # a logo that is not a picture is left off, quietly
    got = cp.build(str(tmp / "out2"), files,
                   company={"name": "Dou", "logo": files[0]})
    assert "<img" not in open(got["index"], encoding="utf-8").read()


def test_same_name_twice_and_missing_files(job, tmp_path):
    tmp, files = job
    other = tmp_path / "rev2"
    other.mkdir()
    again = _pdf(other / "Specs.pdf", ["REVISED SPECS"])
    got = cp.build(str(tmp / "out"), [files[0], again,
                                      str(tmp / "gone.pdf")])
    assert [f["name"] for f in got["files"]] == ["Specs.pdf",
                                                 "Specs (2).pdf"]
    assert got["skipped"] == [str(tmp / "gone.pdf")]


def test_refuses_a_folder_with_things_in_it(job):
    tmp, files = job
    with pytest.raises(cp.ClientPageError, match="new or empty"):
        cp.build(os.path.dirname(files[0]), files)
    with pytest.raises(cp.ClientPageError, match="at least one"):
        cp.build(str(tmp / "o"), [str(tmp / "gone.pdf")])
    assert not os.path.exists(str(tmp / "o"))


def test_locked_pdf_is_listed_but_not_searched(tmp_path):
    p = tmp_path / "locked.pdf"
    doc = fitz.open()
    doc.new_page().insert_text((72, 100), "SECRET PRICE")
    doc.save(str(p), encryption=fitz.PDF_ENCRYPT_AES_256, user_pw="u",
             owner_pw="o")
    doc.close()
    got = cp.build(str(tmp_path / "out"), [str(p)])
    assert got["files"][0]["note"].startswith("password protected")
    text = open(got["index"], encoding="utf-8").read()
    assert "SECRET" not in text and 'id="q"' not in text


def test_stopping_leaves_nothing(job):
    tmp, files = job
    with pytest.raises(cp.ClientPageError, match="Stopped"):
        cp.build(str(tmp / "out"), files, progress=lambda i, n, nm: i < 1)
    assert not os.path.exists(str(tmp / "out"))


def test_window_makes_the_page(win, job):
    tmp, files = job
    from app import clientpage_ui as ui
    from PySide6.QtGui import QAction
    assert any(a.text() == "Client Page…" for a in win.findChildren(QAction))
    d = ui.open_dialog(win)
    d.add_files(files + [files[0]])
    # the open PDF is already on the list; nothing is added twice
    assert d.paths() == [win._path] + [os.path.abspath(f) for f in files]
    d.files.setCurrentRow(0)
    d.remove_selected()
    assert d.paths() == [os.path.abspath(f) for f in files]
    d.project.setText("Maple St")
    d.company.setText("Dou & Sons")
    d.choose_color("#336699")
    d.answers.setPlainText("When do you start?\nMonday.")
    got = d.make(folder=str(tmp / "page"))
    assert got and os.path.isfile(got["index"]) and os.path.isfile(got["zip"])
    assert d.open_btn.isEnabled()
    assert "3 file(s)" in d.state.text() and "1 answer(s)" in d.state.text()
    assert settings.get("client_page_color") == "#336699"
    text = open(got["index"], encoding="utf-8").read()
    assert "Dou &amp; Sons" in text and "--c:#336699" in text
    d.close()
