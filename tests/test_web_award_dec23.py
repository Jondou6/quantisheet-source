"""PR 253 on phones, tablets and the web (Dec 23): Generate Client
Proposal from Leveled Award through app/webapi.py, and the desktop's
Create Proposal window run through app/webqt.py with its Payment Schedule
tab and Create Signature Packet (a download with the Sign Here boxes
placed). Made-up data only."""
import os

import fitz
import pytest

from app import esign, proposal
from app.estimating import bidday
from test_award_packet import _board, _takeoff, _library  # noqa: F401
from test_webqt import _run

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture
def job(tmp_path):
    d = fitz.open()
    d.new_page(width=1224, height=2600)
    _takeoff(d)
    d.new_page().insert_text((50, 60), "Retainage of 10% shall be withheld "
                             "from each progress payment.", fontsize=9)
    pkg = _board(d)
    p = tmp_path / "job.pdf"
    d.save(str(p))
    return str(p), pkg


def test_award_on_the_web(job, tmp_path):
    from app import webapi
    path, pkg = job
    info = webapi.level_award_info(path, pkg)
    assert info["bidders"][0]["name"] == "Bravo Interiors"
    nxt = str(tmp_path / "next.pdf")
    got = webapi.level_award(path, nxt, pkg, None, False)
    assert got["bidder"] == "Bravo Interiors" and got["alternates"] == 2
    assert any("exclusions" in n for n in got["notes"])
    d = fitz.open(nxt)
    data = proposal.read(d)
    assert "Acoustic ceiling" in data["exclusions"]
    assert bidday.load(d, pkg).get("applied", {}).get("bidder") == \
        "Bravo Interiors"
    # priced at our plugs instead: the ceiling isn't excluded
    got = webapi.level_award(path, str(tmp_path / "n2.pdf"), pkg, None, True)
    assert "Acoustic ceiling" not in proposal.read(
        fitz.open(str(tmp_path / "n2.pdf"))).get("exclusions", "")


def test_signature_packet_downloads_from_the_web_window(job, tmp_path):
    path, _pkg = job
    got = _run("""
import fitz
from app import webapi, esign
call = lambda n, **a: json.loads(webapi.call(n, json.dumps(a)))
row = lambda s, k, t: next(r for r in s["rows"] if r["kind"] == k and (r.get("label") or r.get("text") or "").startswith(t))
out = {}
s = call("dlg_open", name="proposal", path=%r)
t = [r for r in s["rows"] if r["kind"] == "tabs"][0]
out["tabs"] = t["options"]
s = call("dlg_set", id=row(s, "text", "Company")["id"], value="Acme Builders")
s = call("dlg_set", id=row(s, "button", "Create Signature Packet")["id"], value=True)
dl = s.get("downloads") or []
out["dl"] = [x["name"] for x in dl]
out["fields"] = [[f["kind"], f["signer"]] for f in esign.fields(fitz.open(dl[0]["path"]))] if dl else []
print(json.dumps(out))
""" % path, tmp_path)
    assert "Payment Schedule" in got["tabs"] and "Alternates" in got["tabs"]
    assert len(got["dl"]) == 1 and got["dl"][0].endswith(
        " - for signature.pdf")
    assert got["fields"] == [["signature", 0], ["date", 0],
                             ["signature", 1], ["date", 1]]


def test_the_web_and_the_guides_list_it():
    bid = open(os.path.join(ROOT, "web_app", "web-bid.js"),
               encoding="utf-8").read()
    assert "Client Proposal from Award" in bid and "level_award" in bid
    ios = open(os.path.join(ROOT, "docs", "guide", "guide_src_ios.txt"),
               encoding="utf-8").read()
    assert "**Client Proposal from Award**" in ios
    assert "**Create Signature Packet**" in ios
    desk = open(os.path.join(ROOT, "docs", "guide", "guide_src.txt"),
                encoding="utf-8").read()
    assert "**Generate Client Proposal from Leveled Award**" in desk
    assert "**Payment Schedule**" in desk
