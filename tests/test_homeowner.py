"""Leads and Homeowner Packets (Dec 12): the sales list, the one-file
packet a homeowner answers in any browser, the reply read back, the
decisions PDF, the web calls and the desktop window. Made-up people and
jobs only."""
import hashlib
import json
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import homeowner as H, leads as L, settings          # noqa: E402

PNG = ("data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJ"
       "AAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)
    return tmp_path


def _packet():
    p = H.new(project="Test Kitchen", client="Pat Example",
              client_email="pat@example.com")
    p["contract"] = "45,000"
    p["selections"] = [
        {"category": "Flooring", "location": "Kitchen", "allowance": "4000",
         "options": [{"name": "White oak", "price": "4500"},
                     {"name": "Vinyl plank", "price": "3200"}]},
        {"category": "Paint colours", "options": []}]
    p["change_orders"] = [
        {"number": "1", "title": "Pantry outlet", "amount": "350",
         "days": "1", "status": "Sent"},
        {"number": "2", "title": "Skylight", "amount": "2,400",
         "status": "Draft"}]
    p["schedule"] = [{"what": "Demolition", "start": "12/15/2026",
                      "status": "Planned"}]
    p["payments"] = [{"what": "Deposit", "amount": "$5,000",
                      "due": "2026-12-20", "status": "Due"}]
    return H.save(p)


def _reply(p, **over):
    d = H.packet_data(p)
    sel = d["selections"][0]
    co = (d["change_orders"] or [{"id": "", "h": ""}])[0]
    r = {"kind": H.REPLY_KIND, "v": 1, "packet": p["id"], "made": d["made"],
         "project": p["project"], "from": "Pat Example",
         "at": "2026-12-12T18:00:00.000Z", "agent": "Test Browser",
         "questions": "When is demolition?",
         "selections": [{"id": sel["id"], "h": sel["h"],
                         "option": sel["options"][-1]["id"], "note": ""}],
         "change_orders": [{"id": co["id"], "h": co["h"],
                            "decision": "Approved", "name": "Pat Example",
                            "image": PNG, "note": ""}]}
    r.update(over)
    raw = json.dumps(r, ensure_ascii=False, separators=(",", ":"))
    r["seal"] = hashlib.sha256(raw.encode()).hexdigest()
    return json.dumps(r)


# ---- leads -------------------------------------------------------------------

def test_a_lead_moves_along_with_its_follow_ups():
    import datetime as dt
    day = dt.date(2026, 12, 12)
    o = L.save({"name": "Pat Example", "value": "45k", "source": "Referral",
                "project_type": "Kitchen remodel"}, today=day)
    assert o["value"] == 45000 and o["stage"] == "New"
    assert (o["next_date"], o["next_what"]) == ("2026-12-13", "Call back")
    o = L.set_stage(o["id"], "Site visit", today=day)
    assert (o["next_date"], o["next_what"]) == ("2026-12-14",
                                               "Send the estimate")
    assert o["activity"][-1]["what"] == "New → Site visit"
    # a date typed in is kept when the stage changes with it
    o = L.save(dict(o, stage="Estimate sent", next_date="12/30/2026"),
               today=day)
    assert o["next_date"] == "2026-12-30"
    assert L.due(today=dt.date(2026, 12, 31))[0][1] == 1
    assert L.due(today=day) == []
    o = L.done_follow_up(o["id"], today=day)
    assert o["next_date"] == "2026-12-17"
    o = L.set_stage(o["id"], "Won", today=day)
    assert o["won_at"] == "2026-12-12" and o["next_date"] == ""
    L.save({"name": "Sam Sample", "source": "Website", "stage": "Lost",
            "lost_reason": "Price"}, today=day)
    s = L.summary(today=day)
    assert (s["won"], s["lost"], s["rate"]) == (1, 1, 50.0)
    assert {r["source"]: r["rate"] for r in s["sources"]} == {
        "Referral": 100.0, "Website": 0.0}
    assert s["lost_reasons"] == [("Price", 1)]


def test_lead_checks_and_email():
    with pytest.raises(L.LeadError, match="name"):
        L.save({"name": ""})
    with pytest.raises(L.LeadError, match="isn't a date"):
        L.save({"name": "A", "next_date": "soon"})
    with pytest.raises(L.LeadError, match="email"):
        L.save({"name": "A", "email": "not-an-email"})
    o = L.save({"name": "Pat Example", "email": "pat@example.com",
                "project_type": "deck", "stage": "Estimate sent"})
    subject, body, link = L.follow_up_email(o, {"name": "Made-Up Builders"},
                                            "Jo")
    assert subject == "Any questions on the estimate?"
    assert body.startswith("Hi Pat,") and "Made-Up Builders" in body
    assert link.startswith("mailto:pat@example.com?subject=Any%20questions")


def test_leads_csv_in_and_out():
    r = L.from_csv("First Name,Last Name,Email,How did you hear about us,"
                   "Message,Budget\nPat,Example,pat@example.com,Website,"
                   "New deck,15000\nPat,Example,pat@example.com,Website,"
                   "again,\n,,x@example.com,,,\nSam,Sample,,Referral,,=1+1\n")
    assert (r["added"], r["skipped"]) == (2, 1)
    assert any("no name" in x for x in r["problems"])
    by = {o["name"]: o for o in L.load()}
    assert by["Pat Example"]["source"] == "Website"
    assert by["Pat Example"]["value"] == 15000
    assert by["Pat Example"]["notes"] == "New deck"
    out = L.to_csv()
    assert out.splitlines()[0].startswith("Name,Phone,Email")
    L.save({"name": "=HYPERLINK(1)"})
    assert "'=HYPERLINK(1)" in L.to_csv()


# ---- packets -------------------------------------------------------------------

def test_packet_file_has_everything_and_asks_nothing_of_the_internet(tmp_path):
    p = _packet()
    r = H.make(p["id"], str(tmp_path / "p.html"),
               {"name": "Made-Up Builders", "email": "office@example.com"})
    assert r["asks"] == 2 and r["drafts"] == 1
    text = open(r["path"], encoding="utf-8").read()
    assert "Test Kitchen" in text and "Made-Up Builders" in text
    assert "Skylight" not in text                  # a draft stays out
    assert "connect-src 'none'" in text and "http://" not in text.replace(
        "http://www.w3.org", "")
    assert "Payments are not taken on this page" in text
    d = H.packet_data(H.get(p["id"]))
    assert [s["category"] for s in d["selections"]] == ["Flooring"]
    assert H.get(p["id"])["made"]
    assert H.file_name(p) == "Test Kitchen - Homeowner Packet.html"


def test_reply_is_brought_in_with_the_signature(tmp_path):
    p = _packet()
    r = H.apply_reply(_reply(p))
    assert r["seal_ok"] is True and not r["skipped"]
    assert r["applied"] == ["Flooring (Kitchen): Vinyl plank ($3,200.00)",
                            "Change order 1: approved by Pat Example"]
    assert r["questions"] == "When is demolition?"
    p = H.get(p["id"])
    assert p["selections"][0]["choice"]["name"] == "Vinyl plank"
    co = p["change_orders"][0]
    assert co["status"] == "Approved" and co["signed"]["image"] == PNG
    assert co["signed"]["agent"] == "Test Browser"
    t = H.totals(p)
    assert (t["difference"], t["approved"], t["days"]) == (-800, 350, 1)
    assert t["new_contract"] == 45000 + 350 - 800
    # the same reply again changes nothing and says why
    r = H.apply_reply(_reply(p))
    assert r["applied"] == [] and "already approved" in r["skipped"][0]
    # the decisions PDF carries the signature
    import fitz
    out = H.decisions_pdf(p["id"], str(tmp_path / "d.pdf"),
                          {"name": "Made-Up Builders"})
    doc = fitz.open(out)
    words = doc[0].get_text()
    assert "Approved by Pat Example" in words and "Vinyl plank" in words
    assert doc[0].get_images()                    # the drawn signature
    assert "$44,550.00" in words


def test_a_reply_to_something_changed_since_is_not_applied():
    p = _packet()
    reply = _reply(p)
    p["selections"][0]["options"][1]["price"] = "3900"
    p["change_orders"][0]["amount"] = "450"
    p = H.save(p)
    r = H.apply_reply(reply)
    assert r["applied"] == []
    assert "prices changed after the packet was sent" in r["skipped"][0]
    assert "amount or days changed" in r["skipped"][1]
    assert H.get(p["id"])["selections"][0]["choice"] is None


def test_reply_checks():
    p = _packet()
    with pytest.raises(H.PacketError, match="qsreply"):
        H.apply_reply("<html>")
    with pytest.raises(H.PacketError, match="isn't on this computer"):
        H.apply_reply(_reply(p, packet="nope"))
    # approved without a drawn signature: not applied
    d = H.packet_data(p)
    co = d["change_orders"][0]
    r = H.apply_reply(_reply(p, selections=[], change_orders=[
        {"id": co["id"], "h": co["h"], "decision": "Approved",
         "name": "Pat Example", "image": ""}]))
    assert "without a typed name and a signature" in r["skipped"][0]
    # a reply edited after it was saved is pointed out
    raw = json.loads(_reply(p))
    raw["questions"] = "changed"
    assert H.apply_reply(json.dumps(raw))["seal_ok"] is False


def test_a_signed_change_order_cant_be_reworded_or_removed():
    p = _packet()
    H.apply_reply(_reply(p))
    p = H.get(p["id"])
    q = json.loads(json.dumps(p))
    q["change_orders"][0]["amount"] = "999"
    with pytest.raises(H.PacketError, match="signed"):
        H.save(q)
    q = json.loads(json.dumps(p))
    q["change_orders"] = q["change_orders"][1:]
    with pytest.raises(H.PacketError, match="Void"):
        H.save(q)
    q = json.loads(json.dumps(p))
    q["change_orders"][0]["status"] = "Void"
    assert H.save(q)["change_orders"][0]["status"] == "Void"


def test_packet_checks_and_photos(tmp_path):
    with pytest.raises(H.PacketError, match="project"):
        H.save({"project": ""})
    with pytest.raises(H.PacketError, match="amount"):
        H.save({"project": "A", "selections": [
            {"category": "Tile", "allowance": "lots"}]})
    import fitz
    pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 3000, 2000), 0)
    pix.clear_with(200)
    src = str(tmp_path / "big.png")
    pix.save(src)
    name = H.store_photo(src)
    assert H.photo_path(name)
    back = fitz.Pixmap(H.photo_path(name))
    assert max(back.width, back.height) <= H.MAX_PHOTO
    with pytest.raises(H.PacketError, match="picture"):
        H.store_photo(b"not a picture")
    p = H.new(project="Photos")
    p["updates"] = [{"date": "2026-12-12", "text": "Framing done",
                     "photos": [name, "../../etc/passwd"]}]
    p = H.save(p)
    assert p["updates"][0]["photos"] == [name]
    html = H.page_html(p)
    assert "data:image/jpeg;base64," in html


def test_a_lead_becomes_a_packet():
    o = L.save({"name": "Pat Example", "email": "pat@example.com",
                "project_type": "Basement", "value": "60000"})
    p = H.from_lead(o)
    assert (p["client"], p["client_email"], p["lead"], p["contract"]) == (
        "Pat Example", "pat@example.com", o["id"], 60000)


# ---- the web calls -------------------------------------------------------------

def test_web_calls(tmp_path):
    from app import webapi, webapi_homeowner as W
    for n in W.CALLS:
        assert n in webapi.CALLS, n
    o = W.lead_save({"name": "Pat Example", "email": "pat@example.com",
                     "project_type": "Kitchen"})["item"]
    got = W.leads_list()
    assert got["items"][0]["id"] == o["id"] and "Won" in got["stages"]
    assert W.lead_email(o["id"])["link"].startswith("mailto:")
    g = W.packet_new(lead=o["id"])
    pk = g["packet"]
    pk["selections"][0]["options"] = [{"name": "Oak", "price": "10"}]
    g = W.packet_save(pk)
    assert L.get(o["id"])["packet"] == g["packet"]["id"]
    r = W.packet_make(g["packet"]["id"], str(tmp_path / "x.html"))
    assert os.path.exists(r["path"]) and r["file"].endswith(".html")
    rp = tmp_path / "r.json"
    rp.write_text(_reply(H.get(g["packet"]["id"]), change_orders=[]),
                  encoding="utf-8")
    back = W.packet_reply(str(rp))
    assert back["applied"] == ["Flooring: Oak ($10.00)"]
    W.company_set({"name": "Made-Up Builders", "email": "o@example.com"})
    assert W.company_get()["company"]["name"] == "Made-Up Builders"
    with pytest.raises(ValueError, match="project"):
        W.packet_save({"project": ""})


def test_web_build_lists_the_new_files():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    mods = open(os.path.join(root, "tools", "web_modules.txt")).read()
    for m in ("app.leads", "app.homeowner", "app.webapi_homeowner"):
        assert m + "\n" in mods
    build = open(os.path.join(root, "tools", "build_web_app.py")).read()
    assert build.count('"web-homeowner.js"') == 2
    phone = open(os.path.join(root, "web_app", "web-phone.js")).read()
    assert '"qsWebHome"' in phone and "qsWebHome:" in phone


# ---- the desktop window -------------------------------------------------------

def test_the_window(qtbot):
    from app import homeowner_ui as U
    p = _packet()
    H.apply_reply(_reply(p))
    L.save({"name": "Pat Example", "stage": "Contacted"})
    d = U.HomeownersDialog(None)
    qtbot.addWidget(d)
    assert d.leads.table.rowCount() == 1
    assert d.packets.table.rowCount() == 1
    assert "1 open lead" in d.leads.info.text()
    pd = U.PacketDialog(d, H.get(p["id"]))
    qtbot.addWidget(pd)
    v = pd.values()
    assert v["change_orders"][0]["status"] == "Approved"
    assert v["selections"][0]["choice"]["name"] == "Vinyl plank"
    # the signed change order's row is locked
    from PySide6.QtCore import Qt
    assert not pd.cos.t.item(0, 1).flags() & Qt.ItemIsEditable
    pd.sels.add()
    pd.sels.cat.setText("Tile")
    pd.sels.add_opt()
    pd.sels.opts.item(0, 0).setText("Subway")
    pd.sels.opts.item(0, 1).setText("900")
    pd.sched.add({"what": "Framing", "status": "Planned"})
    assert pd.save(quiet=True)
    got = H.get(p["id"])
    assert [s["category"] for s in got["selections"]] == [
        "Flooring", "Paint colours", "Tile"]
    assert got["selections"][2]["options"][0]["price"] == 900
    assert got["change_orders"][0]["signed"]["image"] == PNG
    assert "Approved by Pat Example" in pd.cos.t.item(0, 5).text()


def test_menu_and_start_card():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    menus = open(os.path.join(root, "app", "mw_menus.py"),
                 encoding="utf-8").read()
    assert '"Leads && Homeowners…"' in menus
    from app import startpage
    assert any(c[0] == "Leads & Homeowners" for c in startpage.START_CARDS)
