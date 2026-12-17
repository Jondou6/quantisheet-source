"""The desktop's estimating for the web version (app/webapi.py, web stage
W3): the same code, JSON in and JSON out, on a made-up priced job."""
import json
import os
from decimal import Decimal

import pytest

from app import assemblies, webapi
from test_assembly_jobs import _job, SLAB, WALL


@pytest.fixture(autouse=True)
def _own_settings(tmp_path, monkeypatch):
    from app import settings
    monkeypatch.setattr(assemblies, "LIBRARY_PATH",
                        str(tmp_path / "assemblies.json"))
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)


def _call(fn, **args):
    return json.loads(webapi.call(fn, json.dumps(args)))


def _path(tmp_path):
    p = tmp_path / "Made-up Job.pdf"
    _job().save(str(p))
    return str(p)


def test_the_estimate_is_the_desktops_to_the_cent(tmp_path):
    from app.estimating import items
    import fitz
    p = _path(tmp_path)
    got = _call("estimate", path=p)
    assert got["ok"], got
    want = items.collect(fitz.open(p))
    assert Decimal(got["total"]) == want["total"] and Decimal(got["total"]) > 0
    assert isinstance(got["total"], str)            # money as text
    names = [i["desc"] for i in got["items"]]
    assert any(WALL in n for n in names) and any(SLAB in n for n in names)


def test_groups_and_proposal(tmp_path):
    p = _path(tmp_path)
    g = _call("groups", path=p)
    assert g["ok"] and {x["name"] for x in g["groups"]} >= {WALL, SLAB}
    pr = _call("proposal", path=p)
    assert pr["ok"] and pr["total"] and pr["lines"]


def test_the_files(tmp_path):
    import openpyxl
    p = _path(tmp_path)
    a = _call("assemblies_xlsx", path=p, out=str(tmp_path / "a.xlsx"))
    assert a["ok"] and a["bytes"] > 2000
    e = _call("estimate_xlsx", path=p, out=str(tmp_path / "e.xlsx"))
    assert e["ok"] and e["items"] >= 2
    ws = openpyxl.load_workbook(str(tmp_path / "e.xlsx")).active
    # a line priced quantity x unit cost is a formula; an assembly's
    # total (its parts) is the number (Dec 2: totals add up to the cent)
    g2 = ws.cell(row=2, column=7).value
    assert g2 == "=ROUND(D2*F2,2)" or isinstance(g2, (int, float))
    # the Total row (the bid build-up follows it since Dec 16)
    tot = next(r for r in range(2, ws.max_row + 1) if ws.cell(r, 2).value == "Total")
    assert ws.cell(row=tot, column=7).value.startswith("=SUM(G2:G")
    pdf = _call("proposal_pdf", path=p, out=str(tmp_path / "p.pdf"))
    assert pdf["ok"] and pdf["bytes"] > 1000


def test_what_cant_be_done_says_why(tmp_path):
    p = _path(tmp_path)
    # Civil Estimating export is desktop only (Jon, Dec 2)
    h = _call("civilest", path=p, folder=str(tmp_path / "hb"))
    assert not h["ok"] and "civilest" not in webapi.CALLS
    assert not _call("nothing")["ok"]
    assert not _call("estimate", path=str(tmp_path / "missing.pdf"))["ok"]


def test_no_desktop_only_imports():
    src = open(webapi.__file__, encoding="utf-8").read()
    for bad in ("PySide", "QtWidgets", "requests", "urllib", "socket"):
        assert bad not in src, bad


def test_the_browsers_takeoff_inside_the_job_is_counted(tmp_path):
    """A job saved on the web carries its takeoff as
    quantisheet_webmarks.json; the estimate counts it as the desktop
    would after opening the job."""
    import fitz
    from app import webmarks
    p = tmp_path / "Web Job.pdf"
    d = fitz.open()
    d.new_page(width=612, height=792)
    data = {"v": 1, "scales": [{"page": 0, "ppu": 18.0, "unit": "ft",
                                "name": "1/4", "all": False}],
            "marks": [{"page": 0, "type": "length", "group": "Walls",
                       "pts": [[72, 700], [252, 700]]}]}
    d.embfile_add(webmarks.EMBEDDED, json.dumps(data).encode())
    d.save(str(p))
    g = _call("groups", path=str(p))
    assert g["ok"], g
    walls = [x for x in g["groups"] if x["name"] == "Walls"]
    assert walls and walls[0]["quantity"] == pytest.approx(10.0)


def test_a_price_set_on_the_web_is_the_desktops(tmp_path):
    """The web's Estimate sets a group's unit cost the way the desktop's
    Estimate panel does, inside the job; the estimate then prices it."""
    import fitz
    from app import estimate as est, webmarks
    p = tmp_path / "Web Job.pdf"
    d = fitz.open()
    d.new_page(width=612, height=792)
    data = {"v": 1, "scales": [{"page": 0, "ppu": 18.0, "unit": "ft",
                                "name": "1/4", "all": False}],
            "marks": [{"page": 0, "type": "length", "group": "Walls",
                       "pts": [[72, 700], [252, 700]]}]}
    d.embfile_add(webmarks.EMBEDDED, json.dumps(data).encode())
    d.save(str(p))
    out = str(tmp_path / "priced.pdf")
    got = _call("set_price", path=str(p), out=out, name="Walls",
                mtype="length", unit="ft", unit_cost="12.50", code="09 21 16")
    assert got["ok"], got
    # the web takeoff is still inside, not turned into measurements
    d2 = fitz.open(out)
    assert webmarks.EMBEDDED in d2.embfile_names()
    assert est.read_prices(d2)[est.key_of("Walls", "length", "ft")][
        "unit_cost"] == 12.5
    e = _call("estimate", path=out)
    walls = [i for i in e["items"] if i["desc"] == "Walls"]
    assert walls and Decimal(walls[0]["total"]) == Decimal("125.00")


# ---- bid tools (web stage W4) ------------------------------------------------

def _pdf(path, lines):
    import fitz
    d = fitz.open()
    pg = d.new_page(width=612, height=792)
    y = 60
    for ln in lines:
        pg.insert_text((50, y), ln, fontsize=10)
        y += 14
    d.save(str(path))
    return str(path)


SPEC = ["SECTION 09 21 16 - GYPSUM BOARD ASSEMBLIES", "PART 1 - GENERAL",
        "1.2 SUMMARY", "A. Section Includes:",
        "1. Interior gypsum board walls.", "2. Sound attenuation blankets.",
        "PART 2 - PRODUCTS", "2.1 GYPSUM BOARD, GENERAL",
        "END OF SECTION 09 21 16"]


def test_spec_checklist_and_a_decision_kept_in_the_job(tmp_path):
    p = _path(tmp_path)
    spec = _pdf(tmp_path / "Made-up spec.pdf", SPEC)
    got = _call("spec_checklist", path=p, spec=spec)
    assert got["ok"], got
    texts = [r["text"] for r in got["rows"]]
    assert "Sound attenuation blankets" in texts
    assert "required items read from the spec book" in got["summary"]
    out = str(tmp_path / "decided.pdf")
    d = _call("spec_decide", path=p, out=out, section="09 21 16",
              text="Sound attenuation blankets", decision="by a sub",
              note="insulation sub")
    assert d["ok"], d
    again = _call("spec_checklist", path=out, spec=spec)
    r = next(r for r in again["rows"]
             if r["text"] == "Sound attenuation blankets")
    assert r["decision"] == "by a sub" and r["note"] == "insulation sub"
    assert not _call("spec_checklist", path=p, spec="")["ok"]


def test_prebid_check(tmp_path):
    got = _call("prebid_check", path=_path(tmp_path))
    assert got["ok"], got
    assert got["counts"]["sheets"] == 1 and "ok_to_lock" in got


def test_revisions_between_two_sets(tmp_path):
    import fitz
    from app import annotate
    from test_assembly_jobs import SLAB
    p = _path(tmp_path)
    newer = fitz.open(p)
    page = newer[0]
    for a in list(page.annots()):
        if SLAB in (a.info or {}).get("subject", ""):
            page.delete_annot(a)
    side = 18 * 600 ** 0.5
    annotate.apply_op(newer, annotate.new_op(
        "add_polygon", 0, pts=[[800, 200], [800 + side, 200],
                               [800 + side, 200 + side], [800, 200 + side]],
        measure={"type": "area", "value": 600, "unit": "sq ft",
                 "group": SLAB}))
    page.draw_rect(fitz.Rect(800, 200, 800 + side, 200 + side), width=4)
    other = str(tmp_path / "newer.pdf")
    newer.save(other)
    got = _call("revisions", path=p, other=other)
    assert got["ok"], got
    s = got["sheets"][0]
    assert s["status"] == "changed" and s["source"] == "measured"
    assert "-400 SF" in s["line"] and Decimal(got["dollars"]) < 0


def test_leveling_board_with_a_quote_and_gaps(tmp_path):
    p = _path(tmp_path)
    pk = _call("level_packages", path=p)
    assert pk["ok"] and pk["trades"], pk
    div = pk["trades"][0]["division"]
    out = str(tmp_path / "board.pdf")
    made = _call("level_new", path=p, out=out, division=div)
    assert made["ok"], made
    pkg = made["package"]
    quote = _pdf(tmp_path / "Made-up quote.pdf", [
        "MADE-UP BUILDERS LLC", "PROPOSAL",
        "Interior walls   1 LS   $2,000.00",
        "Total: $2,000.00", "Exclusions:", "- Permits and fees"])
    out2 = str(tmp_path / "quoted.pdf")
    q = _call("level_quote", path=out, out=out2, package=pkg, quote=quote)
    assert q["ok"], q
    b = _call("level_board", path=out2, package=pkg)
    assert b["ok"], b
    assert any(x["name"] == "MADE-UP BUILDERS LLC"
               for x in b["board"]["bidders"])
    assert any("permits" in g["text"].lower() for g in b["gaps"])


# ---- estimate settings (web stage W5) ------------------------------------------

def test_overhead_profit_and_added_lines_from_the_web(tmp_path):
    p = _path(tmp_path)
    before = _call("proposal", path=p)
    out = str(tmp_path / "set.pdf")
    got = _call("proposal_set", path=p, out=out,
                fields={"overhead": "15", "profit": "5", "client": "Made-up Owner",
                        "nonsense": "x"})
    assert got["ok"], got
    f = _call("proposal_get", path=out)["fields"]
    assert f["overhead"] == 15.0 and f["profit"] == 5.0
    assert f["client"] == "Made-up Owner" and "nonsense" not in f
    after = _call("proposal", path=out)
    assert after["total"] != before["total"]
    bad = _call("proposal_set", path=p, out=out, fields={"profit": "-3"})
    assert not bad["ok"]
    out2 = str(tmp_path / "line.pdf")
    a = _call("line_add", path=out, out=out2, desc="Dumpster", qty=2,
              unit="ea", sub="450")
    assert a["ok"], a
    est = _call("estimate", path=out2)
    line = [i for i in est["items"] if i["desc"] == "Dumpster"]
    assert line and Decimal(line[0]["total"]) == Decimal("900.00")
    out3 = str(tmp_path / "gone.pdf")
    assert _call("line_delete", path=out2, out=out3, ids=[a["id"]])["ok"]
    assert not [i for i in _call("estimate", path=out3)["items"]
                if i["desc"] == "Dumpster"]


def test_the_estimate_workbook_adds_up_to_the_apps_total(tmp_path):
    """Chief, Dec 2: =Qty*UnitCost on the unrounded quantity summed $0.16
    over the app's total. The quantity goes in as the estimate prices it
    (2 places) and the line is rounded to the cent, so Excel's sum is the
    app's to the cent."""
    import openpyxl
    from decimal import ROUND_HALF_UP
    p = _path(tmp_path)
    # an awkward unit cost on every group, so a thousandth of a foot shows
    for g in _call("groups", path=p)["groups"]:
        got = _call("set_price", path=p, out=p + ".n.pdf", name=g["name"],
                    mtype=g["type"], unit=g["unit"], unit_cost="13.37")
        assert got["ok"], got
        os.replace(p + ".n.pdf", p)
    est = _call("estimate", path=p)
    out = str(tmp_path / "e.xlsx")
    assert _call("estimate_xlsx", path=p, out=out)["ok"]
    ws = openpyxl.load_workbook(out).active
    total = Decimal(0)
    tot = next(r for r in range(2, ws.max_row + 1) if ws.cell(r, 2).value == "Total")
    for r in range(2, tot):
        g = ws.cell(r, 7).value
        if isinstance(g, str) and g.startswith("=ROUND("):
            q, u = Decimal(str(ws.cell(r, 4).value)), Decimal(str(ws.cell(r, 6).value))
            total += (q * u).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        else:
            total += Decimal(str(g))
    assert total == Decimal(est["total"]), (total, est["total"])
    assert ws.cell(tot, 7).value.startswith("=SUM(")
