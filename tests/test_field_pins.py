"""Field pins (photos and voice notes on punch items), Site Walk 360
photos, the subs' punch packets and links with read receipts, and XER /
the scheduling program schedule import (Dec 12). Made-up files."""
import base64
import io
import json
import os
import tempfile

import fitz
import pytest

from app import annotate, fieldpins, punchpacket, qa, sitewalk


def _sheet(path=None, pages=2):
    d = fitz.open()
    for i in range(pages):
        p = d.new_page(width=1728, height=1152)
        p.insert_text((1300, 1100), f"A{i + 1}.1", fontsize=20)
    if path:
        d.save(path)
        d.close()
        return path
    return d


def _jpeg(w=800, h=600, color=(200, 80, 40), exif_date=False):
    from PIL import Image
    im = Image.new("RGB", (w, h), color)
    b = io.BytesIO()
    if exif_date:
        ex = Image.Exif()
        ex[0x0132] = "2026:12:01 09:41:00"
        im.save(b, "JPEG", exif=ex)
    else:
        im.save(b, "JPEG")
    return b.getvalue()


def _pano(w=4000, h=2000):
    """A made-up equirectangular photo: a red wall straight ahead (the
    photo's middle), blue behind."""
    import numpy as np
    from PIL import Image
    a = np.zeros((h, w, 3), dtype=np.uint8)
    a[:, :] = (30, 60, 200)
    a[:, w * 3 // 8: w * 5 // 8] = (220, 30, 30)
    b = io.BytesIO()
    Image.fromarray(a).save(b, "JPEG", quality=90)
    return b.getvalue()


M4A = b"\x00\x00\x00\x18ftypM4A " + b"\x00" * 200
WEBM = b"\x1a\x45\xdf\xa3" + b"\x00" * 200


# ---- photos and voice notes on punch items -------------------------------------

def test_punch_here_pins_the_item_with_photos_and_voice():
    d = _sheet()
    it = fieldpins.punch_here(
        d, 1, (300, 200), {"description": "Cracked tile", "trade": "Tile",
                           "assignee": "ABC Tile"},
        photos=[{"data": _jpeg(4000, 3000), "name": "a.jpg"}],
        voice=[{"data": M4A, "mime": "audio/mp4", "secs": 4.2,
                "text": "shower curb"}])
    assert it["id"] == "P-001" and it["page"] == 1 and it["ref"]
    ph = it["photos"][0]
    assert max(ph["w"], ph["h"]) == fieldpins.PHOTO_SIDE    # kept smaller
    assert it["voice"][0]["mime"] == "audio/mp4"
    assert it["voice"][0]["secs"] == 4.2
    pg = d[1]                       # kept: its markups live on it
    a = annotate.find_annots(pg, it["ref"])[0]
    assert a.info["content"] == ("P-001: Cracked tile [Open] · 1 photo · "
                                 "1 voice note")
    assert abs(a.rect.x0 - 300) < 2
    assert qa.item_for_annot(d, 1, a)["id"] == "P-001"
    # the pin's text follows the status
    qa.set_status(d, "P-001", "ready")
    pg = d[1]
    a = annotate.find_annots(pg, it["ref"])[0]
    assert "[Ready for review]" in a.info["content"]


def test_media_survive_saving_and_are_pruned(tmp_path):
    d = _sheet()
    it = fieldpins.punch_here(d, 0, (100, 100), {"description": "Paint"},
                              photos=[{"data": _jpeg()}],
                              voice=[{"data": WEBM}])
    assert it["voice"][0]["mime"] == "audio/webm"  # from its bytes
    p = str(tmp_path / "j.pdf")
    d.save(p)
    d2 = fitz.open(p)
    got = qa.get_punch(d2, "P-001")
    assert fieldpins.get_media(d2, got["voice"][0]["sha"]) == WEBM
    assert fieldpins.get_media(d2, got["photos"][0]["sha"])[:3] == \
        b"\xff\xd8\xff"
    assert len(fieldpins.media_names(d2)) == 2
    fieldpins.remove_media(d2, "P-001", got["photos"][0]["sha"])
    assert len(fieldpins.media_names(d2)) == 1
    assert qa.get_punch(d2, "P-001")["photos"] == []


def test_bad_files_are_refused_and_add_nothing():
    d = _sheet()
    with pytest.raises(fieldpins.FieldPinError):
        fieldpins.punch_here(d, 0, (10, 10), {"description": "x"},
                             voice=[{"data": b"not a sound"}])
    with pytest.raises(fieldpins.FieldPinError):
        fieldpins.punch_here(d, 0, (10, 10), {"description": ""})
    assert qa.read(d)["punch"] == []


def test_photo_date_and_model_link():
    d = _sheet()
    it = fieldpins.punch_here(d, 0, (10, 10), {"description": "Door"},
                              photos=[{"data": _jpeg(exif_date=True)}])
    assert it["photos"][0]["taken"] == "2026-12-01T09:41"
    m = fieldpins.set_model(d, "P-001", {"file": "arch.ifc",
                                         "guid": "2O2Fr$t4X7Zf8NOew3FLOH",
                                         "name": "Door D-104"})
    assert m["guid"] == "2O2Fr$t4X7Zf8NOew3FLOH"
    assert "model: Door D-104" in qa.pin_text(qa.get_punch(d, "P-001"))


# ---- Site Walk 360 photos -------------------------------------------------------------

def test_360_photos_make_spots_that_keep_each_walk():
    d = _sheet()
    pano = _pano()
    s1 = sitewalk.add(d, 0, (500, 500), pano, caption="Lobby",
                      walk="2026-12-01")
    assert s1["is360"] and s1["spot"] == "V-001" and s1["w"] == 4000
    s2 = sitewalk.add(d, 0, (510, 506), pano, walk="2026-12-08")
    assert s2["spot"] == "V-001"                    # same spot, next walk
    s3 = sitewalk.add(d, 0, (900, 300), _jpeg(), walk="2026-12-08")
    assert s3["spot"] == "V-003" and not s3["is360"]
    sps = sitewalk.spots(d)
    assert [sp["spot"] for sp in sps] == ["V-001", "V-003"]
    assert [s["walk"] for s in sps[0]["shots"]] == ["2026-12-01",
                                                    "2026-12-08"]
    pg = d[0]
    a = annotate.find_annots(pg, sps[0]["ref"])[0]
    assert a.info["content"] == "360 V-001 · Lobby · 2 walks · last " \
        "Dec 8, 2026"
    assert sitewalk.spot_for_annot(d, 0, a)["spot"] == "V-001"
    assert sitewalk.walks(d) == {"2026-12-08": 2, "2026-12-01": 1}
    # the first shot goes: the spot keeps its name and pin
    sitewalk.remove(d, "V-001")
    sp = sitewalk.spots(d)[0]
    assert sp["spot"] == "V-001" and len(sp["shots"]) == 1
    # the last shot of a spot takes its pin
    ref = sitewalk.spots(d)[1]["ref"]
    sitewalk.remove(d, "V-003")
    pg = d[0]
    assert not annotate.find_annots(pg, ref)


def test_360_needs_a_photo_and_report_pdf(tmp_path):
    d = _sheet()
    with pytest.raises(sitewalk.SiteWalkError):
        sitewalk.add(d, 0, (1, 1), b"%PDF-1.4 not a photo")
    with pytest.raises(sitewalk.SiteWalkError):
        sitewalk.report_pdf(d, str(tmp_path / "w.pdf"))
    sitewalk.add(d, 1, (300, 300), _pano(), caption="Corridor")
    out = sitewalk.report_pdf(d, str(tmp_path / "w.pdf"), "Riverbend")
    r = fitz.open(out)
    assert r.page_count == 1
    assert "Site Walk V-001" in r[0].get_text()


def test_xmp_marks_a_360_photo_whatever_its_shape():
    data = _jpeg(1200, 900)
    xmp = b'<x:xmpmeta><rdf:Description GPano:ProjectionType="' \
          b'equirectangular"/></x:xmpmeta>'
    tagged = data[:2] + b"\xff\xe1" + (len(xmp) + 2).to_bytes(2, "big") + \
        xmp + data[2:]
    assert sitewalk.is_360(tagged, 1200, 900)
    assert not sitewalk.is_360(data, 1200, 900)


def test_pano_view_looks_where_it_is_turned():
    from app.sitewalk_ui import _array, project
    pano = _array(_pano())
    ahead = project(pano, 0, 0, 60, 64, 48)
    behind = project(pano, 180, 0, 60, 64, 48)
    assert ahead[24, 32][0] > 180 and ahead[24, 32][2] < 80     # red
    assert behind[24, 32][2] > 150 and behind[24, 32][0] < 80   # blue


# ---- the subs: packet files and relay links ----------------------------------------

def _two_subs():
    d = _sheet()
    fieldpins.punch_here(d, 0, (300, 200), {"description": "Cracked tile",
                                            "assignee": "ABC Tile"},
                         photos=[{"data": _jpeg()}], voice=[{"data": M4A}])
    fieldpins.punch_here(d, 0, (600, 400), {"description": "Touch up paint",
                                            "assignee": "Pro Paint"})
    return d


def test_packet_file_and_its_reply(tmp_path):
    d = _two_subs()
    assert punchpacket.subs(d) == [("ABC Tile", 1), ("Pro Paint", 1)]
    out = str(tmp_path / "abc.html")
    got = punchpacket.make(d, out, "ABC Tile", "Acme GC", "pm@acme.test",
                           "Riverbend")
    assert got["items"] == 1
    page = open(out, encoding="utf-8").read()
    assert "Cracked tile" in page and "Touch up paint" not in page
    assert page.count("<audio") == 1 and "data:image/png;base64," in page
    assert "Email about this item" in page           # no-script fallback
    assert punchpacket.seen_text(d, "P-001") == "Sent, not opened"
    reply = {"kind": punchpacket.KIND, "token": got["token"],
             "opened": "2026-12-12T09:41",
             "viewed": {"P-001": "2026-12-12T09:42", "P-002": "x"},
             "items": {"P-001": {"done": True, "note": "Replaced",
                                 "at": "2026-12-12T10:00",
                                 "photos": ["data:image/jpeg;base64," +
                                            base64.b64encode(_jpeg())
                                            .decode()]},
                       "P-002": {"done": True, "note": "not theirs"}}}
    raw = json.dumps(reply).encode()
    r = punchpacket.take_reply(d, raw)
    assert r == {"items": 1, "done": 1, "photos": 1, "sub": "ABC Tile"}
    p = qa.get_punch(d, "P-001")
    assert p["status"] == "ready" and p["replies"][0]["note"] == "Replaced"
    assert qa.get_punch(d, "P-002")["status"] == "open"   # not in packet
    assert punchpacket.seen_text(d, "P-001") == "Seen Dec 12 9:42 AM"
    assert punchpacket.take_reply(d, raw)["items"] == 0   # once only
    with pytest.raises(punchpacket.PacketError):
        punchpacket.take_reply(d, json.dumps(dict(reply, token="x"))
                               .encode())
    with pytest.raises(punchpacket.PacketError):
        punchpacket.take_reply(d, b"{}")


def test_packet_page_runs_in_a_browser(tmp_path):
    """The packet's own script: Done, a note, Send Back's reply file."""
    pw = pytest.importorskip("playwright.sync_api")
    d = _two_subs()
    out = str(tmp_path / "abc.html")
    got = punchpacket.make(d, out, "ABC Tile", "Acme", "", "Riverbend")
    try:
        with pw.sync_playwright() as p:
            try:
                b = p.chromium.launch()
            except Exception:                             # noqa: BLE001
                exe = os.environ.get("QS_CHROMIUM") or \
                    "/opt/pw-browsers/chromium"
                if not os.path.exists(exe):
                    raise
                b = p.chromium.launch(executable_path=exe)
            ctx = b.new_context(accept_downloads=True)
            page = ctx.new_page()
            errs = []
            page.on("pageerror", lambda e: errs.append(str(e)))
            page.goto("file://" + out)
            page.check(".donebox")
            page.fill(".item textarea", "Replaced the tile")
            with page.expect_download() as dl:
                page.click("#send")
            raw = open(dl.value.path(), "rb").read()
            b.close()
    except Exception as e:                                # noqa: BLE001
        if "Executable doesn't exist" in str(e) or "BrowserType" in str(e):
            pytest.skip("no browser")
        raise
    assert not errs
    r = punchpacket.take_reply(d, raw)
    assert r["done"] == 1
    reply = json.loads(raw)
    assert reply["token"] == got["token"] and "P-001" in reply["viewed"]


class _Client:
    def __init__(self):
        from app.collab.hub import Hub
        self.hub = Hub(tempfile.mkdtemp())

    def call(self, op, **a):
        return self.hub.call(op, a)


def test_relay_link_read_receipts_and_answers():
    from app.collab.hub import HubError
    d = _two_subs()
    c = _Client()
    got = punchpacket.post_to_hub(d, c, "ABC Tile", "Acme", "", "Job")
    tok = got["token"]
    assert got["link"] == f"/punch.html?t={tok}"
    h = c.hub
    # the sub's page (no relay token)
    info = h.call("pk.open", {"token": tok}, authed=False)
    it = info["items"][0]
    assert it["id"] == "P-001" and it["plan"] and len(it["photos"]) == 1
    assert len(it["voice"]) == 1
    assert h.get(f"/hub/pk/{tok}/{it['plan']}")[:2] == (200, "image/png")
    assert h.get(f"/hub/pk/{tok}/{it['voice'][0]['sha']}")[1] == \
        "audio/mp4"
    assert h.get(f"/hub/pk/{tok}/{'0' * 64}")[0] == 403
    h.call("pk.seen", {"token": tok, "item": "P-001"}, authed=False)
    with pytest.raises(HubError):
        h.call("pk.seen", {"token": tok, "item": "P-002"}, authed=False)
    with pytest.raises(HubError):                 # office calls need it
        h.call("pk.status", {"tokens": [tok]}, authed=False)
    with pytest.raises(HubError):
        h.call("pk.open", {"token": "x" * 20}, authed=False)
    h.call("pk.respond", {"token": tok, "item": "P-001", "done": True,
                          "note": "Fixed",
                          "photos": [base64.b64encode(_jpeg()).decode()]},
           authed=False)
    r = punchpacket.check_hub(d, c)
    assert r == {"packets": 1, "items": 1, "done": 1, "photos": 1,
                 "opened": 1}
    p = qa.get_punch(d, "P-001")
    assert p["status"] == "ready" and p["replies"][0]["via"] == "relay"
    assert punchpacket.seen_text(d, "P-001").startswith("Seen ")
    assert punchpacket.check_hub(d, c)["items"] == 0      # nothing new


def test_server_hub_copy_is_in_step():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    a = open(os.path.join(root, "app", "collab", "hub.py"), "rb").read()
    b = open(os.path.join(root, "server", "hub.py"), "rb").read()
    assert a == b


# ---- the web (app/webapi_field.py, run by web-field.js) ------------------------------

def test_web_punch_pin_media_and_walk(tmp_path):
    from app import webapi
    src = _sheet(str(tmp_path / "j.pdf"))
    ph = str(tmp_path / "m0.jpg")
    open(ph, "wb").write(_jpeg())
    vo = str(tmp_path / "v0.webm")
    open(vo, "wb").write(WEBM)
    out = str(tmp_path / "j2.pdf")
    got = json.loads(webapi.call("punch_pin", json.dumps({
        "path": src, "out": out, "page": 0, "x": 200, "y": 900,
        "fields": {"description": "Ceiling stain", "assignee": "Roofer"},
        "photos": [{"file": ph, "name": "m0.jpg"}],
        "voice": [{"file": vo, "mime": "audio/webm", "secs": 3}]})))
    assert got["ok"], got
    assert got["id"] == "P-001" and len(got["photos"]) == 1
    d2 = fitz.open(out)
    p = qa.get_punch(d2, "P-001")
    pg = d2[0]
    a = annotate.find_annots(pg, p["ref"])[0]
    # PDF space (200, 900) is the unrotated page's (200, 1152 - 900)
    assert abs(a.rect.x0 - 200) < 2 and abs(a.rect.y0 - 252) < 2
    lst = json.loads(webapi.call("punch_list", json.dumps({"path": out})))
    assert lst["items"][0]["voice"][0]["mime"] == "audio/webm"
    m = str(tmp_path / "m.out")
    json.loads(webapi.call("punch_media", json.dumps({
        "path": out, "sha": p["voice"][0]["sha"], "out": m})))
    assert open(m, "rb").read() == WEBM
    out2 = str(tmp_path / "j3.pdf")
    st = json.loads(webapi.call("punch_status", json.dumps({
        "path": out, "out": out2, "pid": "P-001", "status": "ready"})))
    assert st["status"] == "ready"
    pano = str(tmp_path / "p.jpg")
    open(pano, "wb").write(_pano())
    out3 = str(tmp_path / "j4.pdf")
    w = json.loads(webapi.call("walk_add", json.dumps({
        "path": out2, "out": out3, "page": 1, "x": 400, "y": 400,
        "file": pano, "caption": "Hall", "walk": "2026-12-12"})))
    assert w["ok"] and w["is360"] and w["spot"] == "V-001"
    lst = json.loads(webapi.call("walk_list", json.dumps({"path": out3})))
    assert lst["spots"][0]["shots"][0]["caption"] == "Hall"
    pk = str(tmp_path / "roofer.html")
    r = json.loads(webapi.call("punch_packet", json.dumps({
        "path": out3, "out": pk, "assignee": "Roofer", "project": "J"})))
    assert r["ok"] and r["items"] == 1 and os.path.exists(r["job"])


def test_web_modules_list_has_the_field_code():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    mods = open(os.path.join(root, "tools", "web_modules.txt")).read()
    for m in ("app.qa", "app.fieldpins", "app.sitewalk", "app.punchpacket",
              "app.webapi_field"):
        assert m in mods.split()


# ---- schedules: XER-style XML, XER calendars, .mpp ----------------------------------------

def _xer_ns():
    from app import extnames                  # the format's namespace
    return extnames.XER_XML_NS.replace("V25.12", "V23.12")


XERXML = """<?xml version="1.0" encoding="UTF-8"?>
<APIBusinessObjects xmlns="NS">
 <Calendar><ObjectId>7</ObjectId><Name>Standard</Name><IsDefault>true</IsDefault>
  <HolidayOrExceptions>
   <HolidayOrException><Date>2026-12-25T00:00:00</Date></HolidayOrException>
   <HolidayOrException><Date>2026-12-26T00:00:00</Date><WorkTime><Start>08:00:00</Start><Finish>12:00:00</Finish></WorkTime></HolidayOrException>
  </HolidayOrExceptions></Calendar>
 <Project><ObjectId>1</ObjectId><Name>Riverbend</Name>
  <ActivityDefaultCalendarObjectId>7</ActivityDefaultCalendarObjectId>
  <WBS><ObjectId>10</ObjectId><Name>Building</Name></WBS>
  <WBS><ObjectId>11</ObjectId><ParentObjectId>10</ParentObjectId><Name>Level 1</Name></WBS>
  <Activity><ObjectId>100</ObjectId><Id>A1000</Id><Name>Footings</Name>
   <WBSObjectId>11</WBSObjectId><PlannedDuration>40</PlannedDuration>
   <PlannedStartDate>2026-12-01T08:00:00</PlannedStartDate>
   <PhysicalPercentComplete>50</PhysicalPercentComplete>
   <ActualStartDate>2026-12-01T08:00:00</ActualStartDate>
   <Type>Task Dependent</Type></Activity>
  <Activity><ObjectId>101</ObjectId><Id>A1010</Id><Name>Slab on grade</Name>
   <WBSObjectId>11</WBSObjectId><PlannedDuration>24</PlannedDuration>
   <Type>Task Dependent</Type></Activity>
  <Activity><ObjectId>102</ObjectId><Id>M100</Id><Name>Slab done</Name>
   <WBSObjectId>10</WBSObjectId><PlannedDuration>0</PlannedDuration>
   <Type>Finish Milestone</Type></Activity>
  <Relationship><PredecessorActivityObjectId>100</PredecessorActivityObjectId>
   <SuccessorActivityObjectId>101</SuccessorActivityObjectId>
   <Type>Finish to Start</Type><Lag>16</Lag></Relationship>
 </Project>
 <Relationship><PredecessorActivityObjectId>101</PredecessorActivityObjectId>
  <SuccessorActivityObjectId>102</SuccessorActivityObjectId>
  <Type>Finish to Finish</Type><Lag>0</Lag></Relationship>
</APIBusinessObjects>
"""


@pytest.fixture
def store(tmp_path, monkeypatch):
    from app import settings
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)
    from app.pm.store import ProjectStore
    return ProjectStore(str(tmp_path / "job"))


def test_xer_xml_import(tmp_path, store):
    from app.pm import schedule
    x = tmp_path / "xer.xml"
    x.write_text(XERXML.replace("NS", _xer_ns(), 1), encoding="utf-8")
    assert schedule.kind_of(str(x)) == "xerxml"
    assert schedule.import_any(store, str(x)) == 3
    acts = {a["name"]: a for a in store.list("activity")}
    f = acts["Footings"]
    assert f["area"] == "Building / Level 1" and f["duration"] == 5
    assert f["source_id"] == "A1000" and f["percent"] == "50"
    assert f["actual_start"] == "2026-12-01"
    s = acts["Slab on grade"]
    assert s["preds"] == [{"id": f["_no"], "type": "FS", "lag": 2.0}]
    m = acts["Slab done"]
    assert m["duration"] == 0
    assert m["preds"][0]["type"] == "FF"
    assert store.setting("holidays") == ["2026-12-25"]
    # again: updated in place, not added twice
    assert schedule.import_any(store, str(x)) == 3
    assert len(store.list("activity")) == 3


def test_xer_calendar_holidays_and_mpp(tmp_path, store):
    from app.pm import schedule
    xer = tmp_path / "xer.xer"
    xer.write_text(
        "ERMHDR\t19.12\n%T\tCALENDAR\n%F\tclndr_id\tdefault_flag\t"
        "clndr_data\n%R\t5\tY\t(0||CalendarData()((0||DaysOfWeek()())"
        "(0||Exceptions()((0||0(d|46016)())(0||1(d|46017)((0||0(s|08:00|f|"
        "12:00)()))))))\n%T\tPROJWBS\n%F\twbs_id\twbs_name\n%R\t1\tSite\n"
        "%T\tTASK\n%F\ttask_id\ttask_code\ttask_name\twbs_id\tclndr_id\t"
        "target_drtn_hr_cnt\ttarget_start_date\n%R\t1\tA1\tClear site\t1\t5"
        "\t16\t2026-12-01 08:00\n%E\n", encoding="cp1252")
    assert schedule.kind_of(str(xer)) == "xer"
    assert schedule.import_any(store, str(xer)) == 1
    # 46016 = Dec 25, 2025 (counted from Dec 30, 1899): a day off; 46017
    # has working hours
    assert store.setting("holidays") == ["2025-12-25"]
    mpp = tmp_path / "job.mpp"
    mpp.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 600)
    with pytest.raises(ValueError, match="Save As"):
        schedule.import_any(store, str(mpp))


# ---- the desktop ----------------------------------------------------------------------

@pytest.fixture
def win(tmp_path, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6.QtWidgets")
    from PySide6.QtWidgets import QApplication, QMessageBox
    from app import settings
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)
    for name in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: 0))
    monkeypatch.setattr(QMessageBox, "exec", lambda self: 0)
    monkeypatch.setenv("QUANTISHEET_SMOKE", "1")
    from app.main_window import MainWindow
    w = MainWindow()
    w.resize(1300, 900)
    yield w, tmp_path, app
    for v in w._all_views():
        v.dirty = False
    for attr in ("_quality_dlg", "_walk_dlg"):
        dlg = getattr(w, attr, None)
        if dlg is not None:
            dlg.close()
    w.close()
    w.deleteLater()
    app.processEvents()


def test_desktop_new_punch_item_here(win, monkeypatch):
    from app import fieldpins_ui
    w, tmp, app = win
    assert w.open_path(_sheet(str(tmp / "p.pdf")))
    app.processEvents()
    v = w._view
    pt = fitz.Point(300, 400)
    p = w.new_punch_at(pt, {"description": "Cracked tile",
                            "assignee": "ABC Tile"},
                       {"photos": [{"data": _jpeg(), "name": "a.jpg"}],
                        "voice": [{"data": M4A, "mime": "audio/mp4",
                                   "secs": 2}]})
    assert p["id"] == "P-001" and p["ref"] and len(p["photos"]) == 1
    a = annotate.find_annots(v.pg, p["ref"])[0]
    want = annotate.to_page(v.pg, pt)
    assert abs(a.rect.x0 - want.x) < 2 and abs(a.rect.y0 - want.y) < 2
    # right-click the pin: Open Punch Item P-001…
    v.select(a)
    from PySide6.QtWidgets import QMenu
    m = QMenu()
    v._field_menu(m)
    assert [x.text() for x in m.actions()] == ["Open Punch Item P-001…"]
    # the Punch List shows it with its media and opens it
    dlg = w.quality(0)
    assert dlg.pl.item(0, 9).text() == "1 photo(s), 1 voice"
    item = dlg.edit_item("P-001", show=False)
    assert item.media_list.count() == 2
    item.desc.setText("Cracked tile at the curb")
    item.add_photos([_save(tmp / "b.jpg", _jpeg(color=(1, 2, 3)))])
    item.save()
    got = qa.get_punch(v.doc, "P-001")
    assert got["description"] == "Cracked tile at the curb"
    assert len(got["photos"]) == 2
    assert isinstance(fieldpins_ui.microphones(), list)


def _save(path, data):
    open(path, "wb").write(data)
    return str(path)


def test_desktop_undo_takes_back_pin_and_item(win):
    w, tmp, app = win
    assert w.open_path(_sheet(str(tmp / "p.pdf")))
    app.processEvents()
    v = w._view
    p = w.new_punch_at(fitz.Point(200, 200), {"description": "Gap"}, {})
    assert v.history.undo_label() == "New Punch Item Here (P-001)"
    w.undo()
    v = w._view
    assert qa.read(v.doc)["punch"] == []
    pg = v.doc[0]
    assert not annotate.find_annots(pg, p["ref"])


def test_desktop_add_360_and_site_walk(win, monkeypatch):
    w, tmp, app = win
    assert w.open_path(_sheet(str(tmp / "p.pdf")))
    app.processEvents()
    v = w._view
    pano = _save(tmp / "pano.jpg", _pano())
    s = w.add_360_at(fitz.Point(500, 300), pano, "Lobby")
    assert s["is360"] and s["spot"] == "V-001"
    s2 = w.add_360_at(fitz.Point(505, 303), pano, "")
    assert s2["spot"] == "V-001"
    sp = sitewalk.spots(v.doc)[0]
    a = annotate.find_annots(v.pg, sp["ref"])[0]
    v.select(a)
    from PySide6.QtWidgets import QMenu
    m = QMenu()
    v._field_menu(m)
    assert [x.text() for x in m.actions()] == ["Open 360 Photo V-001…"]
    dlg = w.open_field_pin("walk", "V-001")
    assert dlg.spots.count() == 1 and dlg.walk.count() == 2
    dlg.compare.setChecked(True)
    app.processEvents()
    assert dlg.view.pano is not None and dlg.view2.isVisibleTo(dlg)
    img = dlg.view.frame(80, 60)
    assert img.width() == 80
    dlg.view.set_view(90, 10, 70, quiet=False)
    assert dlg.view2.yaw == 90                     # both turn together
    out = dlg.report(str(tmp / "walk.pdf"))
    assert fitz.open(out).page_count == 2


def test_desktop_send_to_subs_packet_and_reply(win, monkeypatch):
    w, tmp, app = win
    assert w.open_path(_sheet(str(tmp / "p.pdf")))
    app.processEvents()
    w.new_punch_at(fitz.Point(200, 200), {"description": "Gap",
                                          "assignee": "Caulk Co"}, {})
    q = w.quality(0)
    dlg = q.send_to_subs(show=False)
    assert dlg.table.rowCount() == 1
    dlg.file.setChecked(True)
    res = dlg.send(folder=str(tmp))
    assert len(res) == 1 and res[0][1].endswith(".html")
    tok = punchpacket.packets(w._view.doc)[0]["token"]
    rp = _save(tmp / "r.qspunch", json.dumps({
        "kind": punchpacket.KIND, "token": tok,
        "viewed": {"P-001": "2026-12-12T08:00"},
        "items": {"P-001": {"done": True, "note": "Caulked"}}}).encode())
    got = q.import_reply(rp)
    assert got["done"] == 1
    assert q.pl.item(0, 10).text().startswith("Says done")
    # relay links: through a hub client
    c = _Client()
    dlg.relay.setChecked(True)
    monkeypatch.setattr("app.collab.hubclient.web_base",
                        lambda url=None: "https://relay.test")
    res = dlg.send(client=c)
    assert res[0][1].startswith("https://relay.test/punch.html?t=")
    assert q.check_replies(client=c)["packets"] == 1


def test_web_punch_list_exports_pdf_and_excel(tmp_path):
    """Chief's buyer test (Dec 16): the web's Punch List downloads a PDF
    report and an Excel workbook, as the desktop's does."""
    import openpyxl
    from app import webapi
    src = _sheet(str(tmp_path / "j.pdf"))
    out = str(tmp_path / "j2.pdf")
    got = json.loads(webapi.call("punch_pin", json.dumps({
        "path": src, "out": out, "page": 0, "x": 200, "y": 900,
        "fields": {"description": "Ceiling stain", "assignee": "Roofer"}})))
    assert got["ok"], got
    pdf = str(tmp_path / "punch.pdf")
    r = json.loads(webapi.call("punch_export", json.dumps(
        {"path": out, "out": pdf, "kind": "pdf"})))
    assert r["ok"] and r["items"] == 1, r
    text = "".join(pg.get_text() for pg in fitz.open(pdf))
    assert "Ceiling stain" in text and "Roofer" in text
    xl = str(tmp_path / "punch.xlsx")
    r = json.loads(webapi.call("punch_export", json.dumps(
        {"path": out, "out": xl, "kind": "xlsx"})))
    assert r["ok"], r
    rows = list(openpyxl.load_workbook(xl).active.iter_rows(values_only=True))
    assert rows[0][1] == "Description" and rows[1][1] == "Ceiling stain"
