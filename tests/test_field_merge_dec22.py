"""Merge field work from another copy of the job PDF (Dec 22): the
phone's copy and the office's both changed; the other copy's punch items,
daily logs, photos and voice notes come in item by item and nothing is
overwritten. Made-up jobs, items and photos."""
import io
import os

import fitz
import pytest

from app import fielddaily as fd
from app import fieldmerge as fm
from app import fieldpins, qa, settings

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture(autouse=True)
def cfg(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)


def _jpg(color="green"):
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (400, 300), color).save(b, "JPEG")
    return b.getvalue()


def _two_copies():
    base = fitz.open()
    for _ in range(2):
        base.new_page(width=1224, height=792)
    fieldpins.punch_here(base, 0, (300, 300), {"description": "Cracked tile",
                                               "assignee": "Tile Co"})
    fd.save_day(base, {"date": "2026-12-20", "work": "Pour"})
    raw = base.tobytes()
    return fitz.open("pdf", raw), fitz.open("pdf", raw)


def _changed(a, b):
    # the phone (b): a new item with a photo, P-001 marked ready later,
    # a new day, and the shared day added to
    fieldpins.punch_here(b, 1, (500, 400), {"description":
                                            "Missing outlet cover"},
                         [{"data": _jpg(), "name": "o.jpg"}])
    qa.set_status(b, "P-001", "ready", "done")
    d = qa.read(b)
    d["punch"][0]["history"][-1]["when"] = "2099-01-01T00:00"
    qa.write(b, d)
    fd.save_day(b, {"date": "2026-12-21", "manpower": [
        {"company": "Acme", "workers": 3}]})
    fd.save_day(b, {"work": "Pour and finish", "safety": "Wet floor",
                    "manpower": [{"company": "Bolt", "workers": 2}],
                    "weather": {"sky": "Rain"}}, "DL-001")
    # the office (a): its own new item (same number) and day
    fieldpins.punch_here(a, 0, (700, 500), {"description": "Paint touch-up"})
    fd.save_day(a, {"date": "2026-12-22", "work": "Strip"})
    fd.save_day(a, {"safety": "Toolbox talk", "weather": {"sky": "Cloudy",
                                                          "high": "41"}},
                "DL-001")


def test_merge_brings_everything_and_overwrites_nothing():
    a, b = _two_copies()
    _changed(a, b)
    rep = fm.merge(a, b)
    assert rep["punch"]["added"] == ["P-003 (P-002 in the other copy)"]
    assert rep["punch"]["updated"] == ["P-001"]
    assert rep["daily"]["added"] == ["DL-003 (2026-12-21)"]
    assert rep["daily"]["merged"] == ["DL-001 (2026-12-20)"]
    assert rep["media"] == 1
    items = {p["id"]: p for p in qa.read(a)["punch"]}
    assert items["P-002"]["description"] == "Paint touch-up"   # kept
    assert items["P-003"]["description"] == "Missing outlet cover"
    assert items["P-001"]["status"] == "ready"                 # later wins
    assert any(h["action"] == "merged from another copy"
               for h in items["P-001"]["history"])
    # the new item's pin is on the same spot, and its photo came along
    page = a[1]
    pins = [(x.info.get("subject"), tuple(x.rect)) for x in page.annots()]
    assert pins == [("Punch P-003", (500.0, 400.0, 516.0, 416.0))]
    sha = items["P-003"]["photos"][0]["sha"]
    assert fieldpins.get_media(a, sha)[:2] == b"\xff\xd8"
    days = {d["date"]: d for d in fd.days(a)}
    d = days["2026-12-20"]
    assert d["work"] == "Pour and finish"
    assert d["safety"] == "Toolbox talk\n\nFrom the other copy:\nWet floor"
    assert d["weather"]["sky"] == "Cloudy" and d["weather"]["high"] == "41"
    assert [m["company"] for m in d["manpower"]] == ["Bolt"]
    assert days["2026-12-21"]["id"] == "DL-003"
    assert "added" in fm.summary(rep)
    # again: nothing new, nothing doubled
    rep2 = fm.merge(a, b)
    assert fm.summary(rep2).startswith("Nothing new")
    assert len(qa.read(a)["punch"]) == 3 and len(fd.days(a)) == 3


def test_older_change_in_the_other_copy_does_not_win():
    a, b = _two_copies()
    qa.set_status(a, "P-001", "closed", "checked")
    d = qa.read(b)
    d["punch"][0]["assignee"] = "Someone else"
    d["punch"][0]["history"].append({"when": "2000-01-01T00:00", "who": "x",
                                     "action": "edited", "note": ""})
    qa.write(b, d)
    fm.merge(a, b)
    p = qa.get_punch(a, "P-001")
    assert p["status"] == "closed" and p["assignee"] == "Tile Co"
    assert any(h["action"] == "edited" for h in p["history"])   # joined


def test_submitted_stays_submitted_and_wrong_pdf_is_refused():
    a, b = _two_copies()
    fd.set_status(b, "DL-001", "Submitted")
    fm.merge(a, b)
    assert fd.get(a, "DL-001")["status"] == "Submitted"
    other = fitz.open()
    other.new_page()
    with pytest.raises(fm.MergeError, match="same job PDF"):
        fm.merge(a, other)


def test_web_call(tmp_path):
    from app import webapi, webapi_field as wf
    a, b = _two_copies()
    _changed(a, b)
    pa, pb = str(tmp_path / "a.pdf"), str(tmp_path / "b.pdf")
    a.save(pa)
    b.save(pb)
    out = str(tmp_path / "out.pdf")
    got = wf.field_merge(pa, out, pb)
    assert got["punch"]["added"] and got["bytes"] > 0
    assert "punch item(s) added" in got["summary"]
    assert len(qa.read(fitz.open(out))["punch"]) == 3
    bad = tmp_path / "x.pdf"
    bad.write_bytes(b"not a pdf")
    with pytest.raises(ValueError, match="isn't a PDF"):
        wf.field_merge(pa, out, str(bad))
    assert "field_merge" in webapi.CALLS


def test_desktop_command(tmp_path):
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from app import main_window  # noqa: F401  (mw_field needs it first)
    from app.mw_field import FieldToolsMixin
    a, b = _two_copies()
    _changed(a, b)
    pb = str(tmp_path / "b.pdf")
    b.save(pb)

    class V:
        doc = a

    class W(FieldToolsMixin):
        _view = V()
        _path = str(tmp_path / "a.pdf")
        edited = 0

        def _project_edited(self):
            self.edited += 1

    w = W()
    rep = w.merge_field_copy(pb, quiet=True)
    assert rep["daily"]["added"] and w.edited == 1


def test_in_the_build_menus_and_guides():
    mods = open(os.path.join(ROOT, "tools", "web_modules.txt")).read().split()
    assert "app.fieldmerge" in mods
    js = open(os.path.join(ROOT, "web_app", "web-field.js"),
              encoding="utf-8").read()
    assert '["Merge Another Copy", () => merge()]' in js
    assert '"field_merge"' in js
    menus = open(os.path.join(ROOT, "app", "mw_menus.py"),
                 encoding="utf-8").read()
    assert "Merge Field Work From Another Copy…" in menus
    g = open(os.path.join(ROOT, "docs", "guide", "guide_src.txt"),
             encoding="utf-8").read()
    assert "**Project > Merge Field Work From Another Copy**" in g
    ios = open(os.path.join(ROOT, "docs", "guide", "guide_src_ios.txt"),
               encoding="utf-8").read()
    assert "{{store<w8s|**Next update.** }}**Merge Another Copy:**" in ios
