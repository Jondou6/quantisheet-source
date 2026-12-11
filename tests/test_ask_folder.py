"""Ask the Project over a whole job folder (made-up specs and reports)."""
import os

import fitz
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import askproject as ap, settings                    # noqa: E402


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)


def _pdf(path, pages):
    d = fitz.open()
    for text in pages:
        pg = d.new_page()
        if text:
            pg.insert_textbox(fitz.Rect(50, 50, 550, 700), text, fontsize=11)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    d.save(path)
    d.close()


@pytest.fixture
def job(tmp_path):
    root = tmp_path / "Job 3059"
    _pdf(str(root / "Specs" / "07 Roofing.pdf"), [
        "SECTION 07 54 23 TPO ROOFING. General requirements apply.",
        "WARRANTY. The roofing manufacturer shall provide a twenty year "
        "no dollar limit warranty covering membrane and flashings."])
    _pdf(str(root / "Reports" / "Geotech.pdf"), [
        "Groundwater was encountered at a depth of 6 feet in boring B-2. "
        "Allowable soil bearing pressure is 2500 psf."])
    _pdf(str(root / "Drawings" / "scan.pdf"), ["", ""])
    (root / "notes.txt").write_text(
        "Owner meeting: liquidated damages are 500 dollars per day.",
        encoding="utf-8")
    (root / "~$temp.pdf").write_bytes(b"junk")
    (root / "photo.jpg").write_bytes(b"junk")
    (root / "broken.pdf").write_bytes(b"not a pdf at all")
    return str(root)


def test_folder_is_read_and_answers_cite_file_and_page(job):
    seen = []
    chunks, report = ap.folder_sources(
        job, progress=lambda i, n, name: seen.append(name))
    assert report["files"] == 4 and report["pages"] == 6
    assert report["no_text"] == 1
    assert [n for n, _ in report["skipped"]] == ["broken.pdf"]
    assert len(seen) == 5 and not any("~$" in s or ".jpg" in s for s in seen)
    hit = ap.search("How long is the roofing warranty?", chunks)[0]
    assert hit["where"] == "Specs/07 Roofing.pdf p. 2"
    assert hit["ref"][0] == "file" and hit["ref"][2] == 1
    assert hit["ref"][1].endswith("07 Roofing.pdf")
    assert "twenty year" in hit["text"]
    assert ap.search("groundwater depth", chunks)[0]["where"] == \
        "Reports/Geotech.pdf p. 1"
    assert ap.search("liquidated damages", chunks)[0]["where"] == "notes.txt"
    txt = ap.folder_report_text(report)
    assert "4 file(s), 6 page(s)" in txt and "1 have no text" in txt
    assert "broken.pdf" in txt


def test_second_time_comes_from_memory_and_changed_files_are_reread(
        job, monkeypatch):
    ap.folder_sources(job)
    read = []
    real = ap._file_pages
    monkeypatch.setattr(ap, "_file_pages",
                        lambda p: (read.append(os.path.basename(p)),
                                   real(p))[1])
    chunks, report = ap.folder_sources(job)
    assert read == ["broken.pdf"] and report["files"] == 4
    assert ap.search("bearing pressure", chunks)
    p = os.path.join(job, "notes.txt")
    with open(p, "w", encoding="utf-8") as f:
        f.write("Retainage is ten percent until substantial completion.")
    os.utime(p, (1_900_000_000, 1_900_000_000))
    read.clear()
    chunks, _ = ap.folder_sources(job)
    assert "notes.txt" in read
    assert ap.search("retainage", chunks)[0]["where"] == "notes.txt"
    assert not ap.search("liquidated", chunks)


def test_cancel_reads_nothing_more(job):
    n = []
    chunks, report = ap.folder_sources(
        job, progress=lambda i, t, name: n.append(name),
        cancelled=lambda: len(n) >= 2)
    assert report["files"] <= 2


def test_window_adds_the_folder(qtbot, job):
    from app import askproject_ui as ui
    dlg = ui.AskDialog(None, None, None)
    qtbot.addWidget(dlg)
    assert dlg.add_folder(os.path.join(job, "nope")) is None
    report = dlg.add_folder(job)
    assert report["files"] == 4
    assert "Job 3059" in dlg.folder_lbl.text()
    assert settings.get("ask_folder") == job
    dlg.use_ai.setChecked(False)
    res = dlg.ask("What warranty does the roofing manufacturer give?")
    assert res["hits"][0]["where"] == "Specs/07 Roofing.pdf p. 2"
    path, page = dlg.go(0)
    assert path.endswith("07 Roofing.pdf") and page == 1
