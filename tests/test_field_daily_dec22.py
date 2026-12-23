"""Daily logs kept inside the PDF (Dec 22): written on a phone (web build
Field > Daily Log) or on the desktop, with photos and voice notes, Draft
from Notes, PDF and Excel reports, and Copy to Project Center. Made-up
days, crews and photos."""
import io
import os

import fitz
import pytest

from app import fielddaily as fd
from app import fieldpins, settings

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture(autouse=True)
def cfg(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)
    from app.pm import store as pmstore
    monkeypatch.setattr(pmstore, "_OPEN", {})


def _doc():
    doc = fitz.open()
    doc.new_page(width=1224, height=792)
    return doc


def _jpg(color="red", size=(800, 600)):
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", size, color).save(b, "JPEG")
    return b.getvalue()


def _wav():
    import struct
    data = b"\0\0" * 8000
    return (b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVEfmt " +
            struct.pack("<IHHIIHH", 16, 1, 1, 8000, 16000, 2, 16) +
            b"data" + struct.pack("<I", len(data)) + data)


def test_a_day_is_kept_in_the_pdf_and_reads_back(tmp_path):
    doc = _doc()
    d = fd.save_day(doc, {"date": "2026-12-21", "weather": {
        "high": "41", "low": "30", "sky": "Cloudy", "precip": "0.2"},
        "manpower": [{"company": "Acme Drywall", "workers": "6",
                      "hours": "8", "notes": "Hanging L2"},
                     {"company": ""}],
        "work": "Framing L3", "safety": "Toolbox talk: ladders"})
    assert d["id"] == "DL-001" and d["status"] == "Draft"
    # the empty crew row is dropped; numbers are numbers
    assert d["manpower"] == [{"company": "Acme Drywall", "trade": "",
                              "workers": 6, "hours": 8, "location": "",
                              "notes": "Hanging L2"}]
    path = str(tmp_path / "job.pdf")
    doc.save(path)
    doc2 = fitz.open(path)
    got = fd.days(doc2)
    assert len(got) == 1 and got[0]["weather"]["sky"] == "Cloudy"
    out = fd.day_out(got[0])
    assert out["workers"] == 6 and out["man_hours"] == 48
    assert "Cloudy" in out["weather_text"] and out["weekday"] == "Mon"


def test_one_log_per_date_and_submitted_is_locked():
    doc = _doc()
    d = fd.save_day(doc, {"date": "2026-12-21"})
    with pytest.raises(fd.DailyError, match="already a daily log"):
        fd.save_day(doc, {"date": "2026-12-21"})
    fd.set_status(doc, d["id"], "Submitted")
    with pytest.raises(fd.DailyError, match="submitted"):
        fd.save_day(doc, {"work": "x"}, d["id"])
    with pytest.raises(fd.DailyError, match="submitted"):
        fd.add_photo(doc, d["id"], _jpg())
    with pytest.raises(fd.DailyError, match="submitted"):
        fd.remove_day(doc, d["id"])
    fd.set_status(doc, d["id"], "Draft")
    fd.save_day(doc, {"work": "Changed"}, d["id"])
    assert fd.get(doc, d["id"])["work"] == "Changed"
    with pytest.raises(fd.DailyError):
        fd.set_status(doc, d["id"], "Approved")


def test_photos_and_voice_notes_survive_pruning():
    doc = _doc()
    d = fd.save_day(doc, {"date": "2026-12-21"})
    ref = fd.add_photo(doc, d["id"], _jpg(), "north.jpg", "North wall")
    fd.add_voice(doc, d["id"], _wav(), "audio/wav", 1, "Slab poured")
    assert ref["caption"] == "North wall"
    # a punch item's prune must keep the daily log's media
    fieldpins.prune(doc)
    assert len(fieldpins.media_names(doc)) == 2
    assert fieldpins.get_media(doc, ref["sha"])[:2] == b"\xff\xd8"
    fd.remove_media(doc, d["id"], ref["sha"])
    assert len(fieldpins.media_names(doc)) == 1
    fd.remove_day(doc, d["id"])
    assert fieldpins.media_names(doc) == [] and fd.days(doc) == []


def test_draft_from_notes_sorts_the_day_and_never_counts_a_crew_twice():
    notes = ("Acme Drywall 6 guys hanging L2\nRain stopped work 2 hrs\n"
             "Delivered rebar from Nucor 9am\nCity inspector passed footing")
    got = fd.draft(notes, "2026-12-21")
    assert got["manpower"][0]["company"] == "Acme Drywall"
    assert got["manpower"][0]["workers"] == 6
    assert got["delays"][0]["cause"] == "Weather"
    assert got["delays"][0]["hours"] == 2
    assert got["deliveries"][0]["supplier"] == "Nucor"
    assert "inspector" in got["inspections_note"]
    day = {"manpower": [{"company": "acme drywall", "workers": 6,
                         "notes": ""}], "work": "Acme Drywall: hanging L2"}
    m = fd.merge_draft(day, got)
    assert len(m["manpower"]) == 1 and m["manpower"][0]["notes"]
    assert "work" not in m                       # already says it


def test_same_crew_as_last_time_and_known_names():
    doc = _doc()
    fd.save_day(doc, {"date": "2026-12-18", "manpower": [
        {"company": "Acme", "trade": "Drywall", "workers": 4,
         "notes": "L1"}], "equipment": [{"item": "Scissor lift"}]})
    fd.save_day(doc, {"date": "2026-12-19", "manpower": [
        {"company": "Bolt Electric", "workers": 2}]})
    crew = fd.last_crew(doc, "2026-12-21")
    assert [m["company"] for m in crew] == ["Bolt Electric"]
    assert fd.last_crew(doc, "2026-12-19")[0]["notes"] == ""
    k = fd.known(doc)
    assert k["companies"] == ["Acme", "Bolt Electric"]
    assert k["equipment"] == ["Scissor lift"] and k["trades"] == ["Drywall"]


def test_reports(tmp_path):
    doc = _doc()
    d = fd.save_day(doc, {"date": "2026-12-21", "manpower": [
        {"company": "Acme", "workers": 3}], "delays": [
        {"cause": "Weather", "hours": 2, "description": "Rain"}],
        "work": "Poured the L2 deck"})
    fd.add_photo(doc, d["id"], _jpg("blue"), "deck.jpg", "Deck")
    fd.save_day(doc, {"date": "2026-12-22", "work": "Stripped forms"})
    pdf = str(tmp_path / "r.pdf")
    fd.report_pdf(doc, pdf, project="Made-up Job")
    out = fitz.open(pdf)
    text = "".join(p.get_text() for p in out)
    assert "Poured the L2 deck" in text and "Stripped forms" in text
    assert "Delays" in text and "Photos (1)" in text
    assert any(p.get_images() for p in out)
    xlsx = str(tmp_path / "r.xlsx")
    fd.report_xlsx(doc, xlsx)
    import openpyxl
    wb = openpyxl.load_workbook(xlsx)
    assert wb.sheetnames[:3] == ["Daily Logs", "Manpower", "Delays"]
    rows = list(wb["Daily Logs"].values)
    assert rows[1][0] == "DL-001" and rows[1][10] == 3 and rows[1][12] == 2
    with pytest.raises(fd.DailyError):
        fd.report_pdf(_doc(), str(tmp_path / "none.pdf"))


def test_copy_to_project_center(tmp_path):
    from app.pm import store as pmstore
    folder = tmp_path / "Job"
    folder.mkdir()
    st = pmstore.open_store(str(folder))
    st.save(now=True)
    doc = _doc()
    d1 = fd.save_day(doc, {"date": "2026-12-21", "weather": {"high": "40"},
                           "manpower": [{"company": "Acme", "workers": 3}],
                           "work": "Forming", "notes": "typed in the field"})
    fd.add_photo(doc, d1["id"], _jpg(), "a.jpg")
    fd.add_voice(doc, d1["id"], _wav(), "audio/wav", 1, "Pump truck late")
    fd.save_day(doc, {"date": "2026-12-22", "work": "Pour"})
    # a day Project Center already has (written there by hand) is skipped
    st.save_record("daily", {"date": "2026-12-22", "work": "By hand"})
    got = fd.copy_to_store(doc, st)
    assert len(got["added"]) == 1 and len(got["skipped"]) == 1
    recs = [r for r in st.list("daily") if r["date"] == "2026-12-21"]
    assert len(recs) == 1
    r = recs[0]
    assert r["status"] == "Draft" and r["manpower"][0]["workers"] == 3
    assert r["weather"]["high"] == "40"
    assert "Pump truck late" in r["work"] and "typed in the field" in r["work"]
    assert len(r["photos"]) == 1
    assert os.path.isfile(st.attachment_path(r["photos"][0]))
    assert fd.get(doc, d1["id"])["copied"]["no"] == r["_no"]
    # copied again: the same record is updated, not a second one
    fd.save_day(doc, {"work": "Forming and stripping"}, d1["id"])
    got = fd.copy_to_store(doc, st, [d1["id"]])
    assert got["updated"] == [r["_no"]] and not got["added"]
    recs = [x for x in st.list("daily") if x["date"] == "2026-12-21"]
    assert len(recs) == 1 and recs[0]["work"].startswith("Forming and")


def test_web_calls(tmp_path):
    from app import webapi_field as wf
    path = str(tmp_path / "job.pdf")
    _doc().save(path)
    ph = tmp_path / "ph0.jpg"
    ph.write_bytes(_jpg())
    out = str(tmp_path / "next.pdf")
    r = wf.daily_save(path, out, {"date": "2026-12-21", "manpower": [
        {"company": "Acme", "workers": "4"}]}, None,
        [{"file": str(ph), "name": "ph.jpg"}], [])
    assert r["id"] == "DL-001" and len(r["photos"]) == 1 and r["bytes"] > 0
    lst = wf.daily_list(out)
    assert lst["days"][0]["workers"] == 4
    assert lst["known"]["companies"] == ["Acme"]
    r2 = wf.daily_draft(out, "Bolt Electric 2 men pulling wire", "2026-12-21",
                        "DL-001")
    assert [m["company"] for m in r2["fields"]["manpower"]] == [
        "Acme", "Bolt Electric"]
    out2 = str(tmp_path / "n2.pdf")
    wf.daily_status(out, out2, "DL-001", "Submitted")
    assert wf.daily_list(out2)["days"][0]["status"] == "Submitted"
    x = str(tmp_path / "d.xlsx")
    assert wf.daily_export(out2, x, "xlsx")["days"] == 1
    assert wf.daily_last_crew(out2, "2026-12-22")["manpower"][0][
        "company"] == "Acme"
    from app import webapi
    for n in ("daily_list", "daily_save", "daily_status", "daily_remove",
              "daily_remove_media", "daily_draft", "daily_last_crew",
              "daily_export"):
        assert n in webapi.CALLS


def test_web_build_ships_it():
    mods = open(os.path.join(ROOT, "tools", "web_modules.txt")).read().split()
    assert "app.fielddaily" in mods and "app.pmassist" in mods
    js = open(os.path.join(ROOT, "web_app", "web-field.js"),
              encoding="utf-8").read()
    for s in ('["Daily Log", () => daily()]', "qsDailyMenuBtn",
              '"daily_save"', '"daily_draft"', '"daily_export"',
              "Same crew as last time", "Draft from Notes"):
        assert s in js, s
    # the desktop's menu
    menus = open(os.path.join(ROOT, "app", "mw_menus.py"),
                 encoding="utf-8").read()
    assert "Daily Logs in This PDF…" in menus


def test_desktop_window(tmp_path, qapp=None):
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    assert app
    from app.fielddaily_ui import DayDialog, FieldDailyDialog, day_html
    doc = _doc()
    fd.save_day(doc, {"date": "2026-12-20", "manpower": [
        {"company": "Acme", "workers": 4}], "work": "Pour <slab>"})
    dlg = FieldDailyDialog(doc)
    assert dlg.table.rowCount() == 1 and dlg.btns["edit"].isEnabled()
    assert "Pour &lt;slab&gt;" in day_html(fd.days(doc)[0])
    dd = DayDialog(doc, None, dlg)
    dd.notes.setPlainText("Acme 5 guys forming L3\nRain 1 hr delay")
    dd.draft()
    dd.same_crew()
    assert len(dd.tables["manpower"].rows()) == 1
    assert dd.tables["delays"].rows()[0]["cause"] == "Weather"
    dd.save()
    assert dd.saved and dd.saved["delays"][0]["hours"] == 1
    dlg.refresh()
    assert dlg.table.rowCount() == 2
    p = dlg.export("xlsx", str(tmp_path / "x.xlsx"))
    assert p and os.path.isfile(p)
    dlg.table.selectRow(0)
    dlg.status("Submitted")
    assert dlg.btns["reopen"].isEnabled()
    assert not dlg.btns["edit"].isEnabled()


def test_guides_and_words():
    import json
    g = open(os.path.join(ROOT, "docs", "guide", "guide_src.txt"),
             encoding="utf-8").read()
    assert "Daily logs from the phone, kept in the PDF" in g
    assert "**Project > Daily Logs in This PDF**" in g
    ios = open(os.path.join(ROOT, "docs", "guide", "guide_src_ios.txt"),
               encoding="utf-8").read()
    assert "{{store<w8q|**Next update.** }}**Daily log:**" in ios
    assert "Draft from Notes" in ios
    from tools import build_web_app
    assert build_web_app.WEB_STAGE >= "w8q"
    for code in ("es", "fr"):
        w = json.load(open(os.path.join(ROOT, "app", "data", "lang",
                                        f"{code}.json"), encoding="utf-8"))
        for k in ("Daily Logs in This PDF", "New Day", "Draft from Notes",
                  "Same crew as last time", "Manpower", "Hours lost",
                  "Save and Submit", "Copy to Project Center"):
            assert k in w["strings"], (code, k)


# ---- works offline (Dec 22) ------------------------------------------------------

def test_offline_worker_lists_and_version(tmp_path, monkeypatch):
    from tools import build_web_app as b
    out = tmp_path / "dist"
    for rel in ("index.html", "web-qs.js", "web-offline.js", "lang/es.json",
                "pdfjs/build/pdf.mjs", "pdfjs/web/cmaps/A.bcmap",
                "pyodide/pyodide.asm.wasm", "pyodide/numpy-2.whl",
                "py/app.zip", "help/guide.pdf", "translate/x.bin",
                "ocr/eng.traineddata"):
        f = out / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b"x" * 1000)
    monkeypatch.setattr(b, "web_version", lambda: "1.1.70-w8r-test")
    shell_mb, ready_mb = b.offline_worker(str(out))
    sw = (out / "sw.js").read_text(encoding="utf-8")
    assert 'const VERSION = "1.1.70-w8r-test";' in sw
    import json
    import re
    shell = json.loads(re.search(r"const SHELL = (\[.*?\]);", sw).group(1))
    ready = json.loads(re.search(r"const READY = (\[.*?\]);", sw).group(1))
    assert shell == ["index.html", "lang/es.json", "pdfjs/build/pdf.mjs",
                     "web-offline.js", "web-qs.js"]
    assert ready == ["help/guide.pdf", "pdfjs/web/cmaps/A.bcmap",
                     "py/app.zip", "pyodide/pyodide.asm.wasm"]
    assert shell_mb == 0.0 and ready_mb == 0.0
    assert "__SHELL__" not in sw and "__READY__" not in sw


def test_offline_is_in_the_build_and_guide():
    from tools import build_web_app as b
    assert "web-offline.js" in b.SCRIPTS and b.WEB_STAGE >= "w8r"
    src = open(os.path.join(ROOT, "tools", "build_web_app.py"),
               encoding="utf-8").read()
    assert '"sw.js",' in src            # checked for private words
    sw = open(os.path.join(ROOT, "web_app", "sw.js"), encoding="utf-8").read()
    for s in ('"__VERSION__"', "__SHELL__", "__READY__", "skipWaiting",
              'k.startsWith("qs-app-") && k !== CACHE', "getReady"):
        assert s in sw, s
    # the service worker answers only its own site's /app/ files
    assert "u.origin === SCOPE.origin" in sw
    js = open(os.path.join(ROOT, "web_app", "web-offline.js"),
              encoding="utf-8").read()
    for s in ("Get Ready for Offline", "Offline Use", "qsUpdateBar",
              "if (!pdfOpen()) w.postMessage({ type: \"skipWaiting\" });"):
        assert s in js, s
    ios = open(os.path.join(ROOT, "docs", "guide", "guide_src_ios.txt"),
               encoding="utf-8").read()
    assert "{{store<w8r|**Next update.** }}**Works with no signal:**" in ios
