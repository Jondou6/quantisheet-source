"""Dec 23: a leveled award into a client proposal, and the proposal into a
signature packet. Made-up data; the relay is the test hub, in memory."""
import os
import re
from decimal import Decimal

import fitz
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import annotate, assemblies, bidterms, esign        # noqa: E402
from app import estimate_lines as EL, proposal               # noqa: E402
from app.estimating import bidday, levelboard as LB          # noqa: E402
from test_esign import SIG, env                              # noqa: E402,F401
from test_gui import win, qapp                              # noqa: E402,F401
from estimate_helpers import area                             # noqa: E402

COMP = {"name": "Acme Builders", "address": "1 Main St", "phone": "",
        "email": "bids@acme.example", "website": "", "license": "",
        "logo": "", "signer": "Pat Morgan", "title": "Estimator"}
QUOTE = {"bidder": "Bravo Interiors",
         "lines": [{"desc": "Gypsum board walls", "amount": 2200.0}],
         "exclusions": ["Acoustic ceiling", "Scaffold rental by others.",
                        "Concrete slab"],
         "alternates": [{"no": "1", "desc": "Level 5 finish",
                         "amount": 500.0},
                        {"no": "2", "desc": "Omit corner beads",
                         "amount": -100.0}]}


@pytest.fixture(autouse=True)
def _library(tmp_path, monkeypatch):
    monkeypatch.setattr(assemblies, "LIBRARY_PATH",
                        str(tmp_path / "assemblies.json"))


def _board(doc, quote=QUOTE):
    pkg = LB.start_board(doc, LB.scope_sheet(doc, "09"))
    LB.import_quote(doc, pkg, parsed=quote)
    return pkg


def _takeoff(d):
    """Our own takeoff and unit costs: walls $2,500, ceiling $1,600 (both
    division 09) and a slab, $5,400, that is no part of the package."""
    from app import estimate
    for i, (name, ft, code, cost) in enumerate((
            ("Gypsum board walls", (10, 100), "09 21 16", 2.5),
            ("Acoustic ceiling", (10, 40), "09 51 13", 4.0),
            ("Concrete slab", (10, 90), "03 30 00", 6.0))):
        area(d, name, *ft, x0=40 + 250 * i)
        estimate.set_price(d, name, "area", "sq ft", code=code,
                           unit_cost=cost)


SLAB = 5400


def _row(doc, pkg, desc):
    return next(r["id"] for r in LB.board(doc, pkg)["rows"]
                if r["desc"] == desc)


@pytest.fixture
def doc():
    d = fitz.open()
    d.new_page(width=1224, height=2600)
    _takeoff(d)
    d.new_page().insert_text((50, 60), "Retainage of 10% shall be withheld "
                             "from each progress payment.", fontsize=9)
    return d


def _text(pdf):
    return "\n".join(pg.get_text() for pg in pdf)


def test_gap_is_excluded_and_not_priced(doc):
    pkg = _board(doc)
    got = LB.award_to_proposal(doc, pkg)
    assert got["bidder"] == "Bravo Interiors"
    assert got["total"] == Decimal("2200.00")              # not the plug
    data = proposal.read(doc)
    ex = data["exclusions"].splitlines()
    assert "Acoustic ceiling" in ex and "Scaffold rental" in ex
    assert "Permits, fees and bonds" in ex                 # yours are kept
    assert "Concrete slab" not in ex             # in our takeoff: only told
    assert any("Concrete slab" in n or "concrete slab" in n
               for n in got["notes"])
    p = proposal.price(doc, data)
    # the sub's number in place of our own for that work, not on top of it
    assert p["direct"] == pytest.approx(SLAB + 2200)
    assert p["total"] == pytest.approx((SLAB + 2200) * 1.1 * 1.1)
    items = {ln["trade"]: ln["items"] for ln in p["lines"]}
    assert items == {"Finishes": ["Gypsum board walls"],
                     "Concrete": ["Concrete slab"]}
    text = _text(proposal.make_pdf(doc, data, COMP))
    assert "Bravo" not in text and "$2,200.00" not in text


def test_gap_priced_at_our_plug_is_not_excluded(doc):
    pkg = _board(doc)
    got = LB.award_to_proposal(doc, pkg, price_gaps=True)
    assert got["total"] == Decimal("3800.00")              # 2,200 + 1,600
    data = proposal.read(doc)
    assert "Acoustic ceiling" not in data["exclusions"]
    assert proposal.price(doc, data)["direct"] == pytest.approx(SLAB + 3800)


def test_taking_the_quote_out_brings_our_own_price_back(doc):
    before = proposal.price(doc, proposal.read(doc))["direct"]
    assert before == pytest.approx(SLAB + 2500 + 1600)
    pkg = _board(doc)
    LB.award_to_proposal(doc, pkg)
    LB.set_status(doc, pkg, "Bravo Interiors",
                  _row(doc, pkg, "Gypsum board walls"), LB.YELLOW)
    assert proposal.price(doc, proposal.read(doc))["direct"] == \
        pytest.approx(SLAB + 2200)              # still once after an edit
    EL.write(doc, [])                           # its lines deleted by hand
    assert proposal.price(doc, proposal.read(doc))["direct"] == before
    LB.award_to_proposal(doc, pkg)
    bidday.remove_quote(doc, pkg)
    assert proposal.price(doc, proposal.read(doc))["direct"] == before


def test_our_assembly_on_awarded_work_is_not_priced_twice():
    from test_assembly_jobs import SLAB as ASM, _job
    d = _job()
    name = {r["name"] for r in assemblies.rollup(d)[0]}
    assert ASM in name
    bidday.save(d, bidday.new_sheet("Slab", [
        {"id": "1", "desc": ASM, "unit": "sq ft", "qty": "1000", "group":
         {"name": ASM, "type": "area", "unit": "sq ft"}}],
        [{"name": "Echo", "prices": {"1": "7000"}}]))
    LB.award_to_proposal(d, "Slab")
    rows = assemblies.rollup(d)[0]
    assert [(r["name"], r["total"]) for r in rows if r["name"] == ASM] == \
        [(ASM, 7000.0)]
    assert name <= {r["name"] for r in rows}          # the rest unchanged


def test_again_replaces_what_it_put_in(doc):
    pkg = _board(doc)
    LB.award_to_proposal(doc, pkg)
    LB.award_to_proposal(doc, pkg)
    data = proposal.read(doc)
    assert data["exclusions"].count("Acoustic ceiling") == 1
    assert len(data["alternates"]) == 2 and len(EL.read(doc)) == 1
    LB.set_status(doc, pkg, "Bravo Interiors", _row(doc, pkg, "Acoustic "
                                                    "ceiling"), LB.GREEN, "1500")
    got = LB.award_to_proposal(doc, pkg)
    assert got["total"] == Decimal("3700.00")
    assert "Acoustic ceiling" not in proposal.read(doc)["exclusions"]


def test_lump_sum_quote_is_carried_whole(doc):
    pkg = _board(doc, {"bidder": "Delta", "total": 9000.0, "lines": [],
                       "exclusions": []})
    got = LB.award_to_proposal(doc, pkg, "Delta")
    assert got["total"] == Decimal("9000.00")
    assert proposal.price(doc, proposal.read(doc))["direct"] == \
        pytest.approx(SLAB + 9000)


def test_other_quoted_lines_are_carried(doc):
    q = dict(QUOTE, lines=QUOTE["lines"] + [
        {"desc": "Mobilization", "amount": 300.0}])
    pkg = _board(doc, q)
    got = LB.award_to_proposal(doc, pkg)
    assert got["total"] == Decimal("2500.00")


def test_left_out_gap_is_not_stale_nor_counted_as_priced(doc):
    pkg = _board(doc)
    LB.award_to_proposal(doc, pkg)
    assert bidday.applied_problems(doc) == []
    names = {k[0] for k in bidday.applied_groups(doc)}
    assert names == {"Gypsum board walls"}


def test_linked_line_on_the_same_work_is_flagged(doc):
    EL.add(doc, [EL.new_line("Tape and mud", 1, "sf", mat=1, link={
        "name": "Gypsum board walls", "type": "area", "unit": "sq ft"})])
    got = LB.award_to_proposal(doc, _board(doc))
    assert got["notes"][0].startswith("CHECK THE PRICE")
    assert "Gypsum board walls" in got["notes"][0]


def test_terms_and_alternates(doc):
    pkg = _board(doc)
    LB.award_to_proposal(doc, pkg)
    data = proposal.read(doc)
    assert "Retainage: 10% (bid documents, page 2)." in data["terms"]
    assert "Alternates" not in _text(proposal.make_pdf(doc, data, COMP))
    data["alternates"][0]["on"] = True
    proposal.write(doc, data)
    LB.award_to_proposal(doc, pkg)                   # the tick is kept
    text = _text(proposal.make_pdf(doc, proposal.read(doc), COMP))
    assert "No. 1: Level 5 finish" in text and "Add $605.00" in text
    assert "corner beads" not in text


def test_hold_days_lengthen_the_proposal(doc):
    found = [{"key": "hold_days", "value": "90 days", "page": 0}]
    LB.award_to_proposal(doc, _board(doc), found=found)
    assert proposal.read(doc)["valid_days"] == 90
    assert bidterms.proposal_terms(found) == []


def test_unknown_bidder_is_a_plain_message(doc):
    with pytest.raises(bidday.BidDayError, match="Nobody"):
        LB.award_to_proposal(doc, _board(doc), "Nobody")


def _on_line(pdf, f, line):
    """The box sits on its signature line, clear of all printed words."""
    r = fitz.Rect(f["rect"])
    assert line.x0 - 1 <= r.x0 < r.x1 <= line.x1 + 1
    assert 0 <= line.y1 - r.y1 < 4
    assert not [w[4] for w in pdf[f["page"]].get_text("words")
                if fitz.Rect(w[:4]).intersects(r) and
                w[4] != "QuantiSheet"]                   # the watermark


@pytest.mark.parametrize("scope_lines", [1, 24, 34, 60])
def test_leveling_to_proposal_to_signed(doc, env, scope_lines):    # noqa: F811
    tmp, H, Client = env
    LB.award_to_proposal(doc, _board(doc))
    data = proposal.read(doc)
    data.update(client="Aiken County", milestones=proposal.
                STANDARD_MILESTONES, scope="\n".join(
                    f"Work item {i}" for i in range(scope_lines)))
    pdf, spots = proposal.make_packet(doc, data, COMP)
    for pno, kind, payload in esign.acceptance_marks(spots):
        annotate.apply_op(pdf, annotate.new_op(kind, pno, **payload))
    fl = esign.fields(pdf)
    assert [(f["signer"], f["kind"]) for f in fl] == [
        (0, "signature"), (0, "date"), (1, "signature"), (1, "date")]
    page = pdf[fl[0]["page"]]
    assert "Acceptance" in page.get_text()
    lines = sorted((d["rect"] for d in page.get_drawings()
                    if abs(d["rect"].width - 226) < 1 and
                    d["rect"].height < 1), key=lambda r: r.x0)
    assert len(lines) == 2
    for f in fl:
        _on_line(pdf, f, lines[f["signer"]])
    path = str(tmp / "packet.pdf")
    pdf.save(path)
    assert esign.registry() == {}                      # nothing sent so far
    e = esign.send(path, [
        {"name": "Lee Owner", "email": "lee@owner.example", "order": 1},
        {"name": "Pat Morgan", "email": "pat@acme.example", "order": 2}],
        client=Client())
    for i, s in enumerate(e["signers"]):
        ids = {f["kind"]: f["id"] for f in e["fields"] if f["signer"] == i}
        at = {"ip": "198.51.100.4"}
        H.call("sign.open", {"token": s["token"]}, at, authed=False)
        H.call("sign.submit", {"token": s["token"], "consent": True,
                               "values": {ids["signature"]: SIG,
                                          ids["date"]: {"kind": "date",
                                                        "text": "12/23/2026"}
                                          }}, at, authed=False)
    out = fitz.open(esign.finish(e, st=esign.status(e, Client()), seal=False))
    assert not esign.fields(out)
    signed = out[fl[0]["page"]]
    assert len(signed.get_images()) >= 1
    assert len(re.findall(r"^\d{4}-\d\d-\d\d$", signed.get_text(),
                          re.M)) == 2              # the hub dates it
    assert "Certificate of Completion" in out[-1].get_text()


def test_in_the_app_award_to_packet_sends_nothing(
        win, tmp_path, monkeypatch):                             # noqa: F811
    from app import mail, settings
    from app.collab import hubclient
    from app.proposal_ui import ProposalDialog
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)
    monkeypatch.setattr(mail, "OUTBOX", [])

    def no_network(*a, **k):
        raise AssertionError("the relay was touched")
    monkeypatch.setattr(hubclient, "HubClient", no_network)
    seen = {}

    def press_packet(self):
        seen["note"] = self.warning_label.text()
        self.d["client"].setText("Aiken County")
        self.d["client_email"].setText("owner@aiken.example")
        self.c["signer"].setText("Pat Morgan")
        self.c["email"].setText("pat@acme.example")
        self.packet_btn.click()
        return self.result()
    monkeypatch.setattr(ProposalDialog, "exec", press_packet)
    job = win._view
    _takeoff(job.doc)
    _board(job.doc)
    board = win.leveling_board(show=False)
    assert not board.award_btn.isHidden()
    got = board.to_proposal()
    assert got["bidder"] == "Bravo Interiors"
    assert "Bravo Interiors" in seen["note"] and \
        "Acoustic ceiling" in seen["note"]
    assert win._view is not job
    assert os.path.isfile(win._path) and not win._view.dirty
    assert len(esign.fields(fitz.open(win._path))) == 4
    d = win._esign_dlg
    assert [(s["name"], s["email"], s["order"]) for s in d.signer_list()] \
        == [("Aiken County", "owner@aiken.example", 1),
            ("Pat Morgan", "pat@acme.example", 2)]
    assert "4 field" in d.count.text()
    assert mail.OUTBOX == [] and esign.registry() == {}
    d.close()
    for i in range(win.tabs.count()):
        win.tabs.widget(i).view.dirty = False
