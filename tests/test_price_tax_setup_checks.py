"""Dec 29 (gaps 23, 24, 25, 34): Estimate Error Check asks about price
units (per hundred / thousand, wire at run length, a quote on another
quantity), tax and burden (twice, on labor and fee), a cost book from
another region, and assembly setup (laps twice, no edge form). Made-up
data only."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import (annotate, assemblies, costbook, estimate,         # noqa: E402
                 estimate_lines as EL, jobinfo, proposal, settings)
from app.estimating import bidday, checks, guides, pricechecks     # noqa: E402
from estimate_helpers import area, blank_doc                       # noqa: E402

NEW = tuple(pricechecks.RULES)


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(assemblies, "LIBRARY_PATH",
                        str(tmp_path / "assemblies.json"))
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)


def run(doc, rule):
    return [f for f in checks.run(doc) if f["rule"] == rule]


def run_length(doc, group, ft, x=40):
    annotate.apply_op(doc, annotate.new_op(
        "add_polyline", 0, pts=[[x, 300], [x + 100, 300]],
        measure={"type": "length", "value": float(ft), "unit": "ft",
                 "group": group}))


def count(doc, group, n):
    for i in range(n):
        annotate.apply_op(doc, annotate.new_op(
            "add_count", 0, pt=[40 + i * 20, 500], n=1, color=[1, 0, 0],
            measure={"type": "count", "value": 1, "unit": "ea",
                     "group": group}))


def test_rules_are_listed_switchable_with_how_to_and_guide():
    for r in NEW:
        assert r in checks.RULES and checks.SEVERITY[r] == "warning"
        assert checks.HOW_TO[r].strip()[-1] == "."
        checks.set_rule_on(r, False)
        checks.set_rule_on(r, True)
    _t, text = guides.guide("check")
    for w in ("per hundred", "conductor", "tax", "region", "lap",
              "edge form"):
        assert w in text.lower(), w


def test_clean_estimate_has_no_new_findings():
    d = blank_doc()
    run_length(d, "Test branch circuit", 100)
    EL.add(d, [
        EL.new_line("Test 3#12 THHN", 1, "lf", mat="0.30",
                    link={"name": "Test branch circuit", "type": "length",
                          "unit": "ft", "formula": "qty * 3"}),
        EL.new_line("Test anchors", 400, "ea", mat="0.12"),
        EL.new_line("Test electrician", 10, "hr", lab="85"),
    ])
    proposal.write(d, dict(proposal.defaults(d), tax=8.25))
    assert not [f for f in checks.run(d) if f["rule"] in NEW]


# ---- gap 23 ----------------------------------------------------------------

def test_per_hundred_price_on_an_each_line_is_asked():
    d = blank_doc()
    EL.add(d, [EL.new_line("Test wire nuts $18/C", 500, "ea", mat="18"),
               EL.new_line("Test anchors", 400, "C", mat="21.50"),
               EL.new_line("Test lumber per MBF", 2, "lf", mat="650")])
    found = run(d, "price_unit")
    by = {f["item"]: f for f in found}
    assert set(by) == {"Test wire nuts $18/C", "Test anchors",
                       "Test lumber per MBF"}
    assert "100" in by["Test wire nuts $18/C"]["message"]
    assert "400" in by["Test anchors"]["message"] and \
        "4 C" in by["Test anchors"]["message"]
    assert all(f["question"] for f in found)
    # a sensible quantity in hundreds is fine
    d2 = blank_doc()
    EL.add(d2, [EL.new_line("Test anchors", 4, "C", mat="21.50")])
    assert not run(d2, "price_unit")


def test_per_m_following_feet_is_read_as_metres():
    d = blank_doc()
    run_length(d, "Test feeder", 1000)
    EL.add(d, [EL.new_line("Test feeder wire per M", 1, "M", mat="450",
                           link={"name": "Test feeder", "type": "length",
                                 "unit": "ft"})])
    found = run(d, "price_unit")
    assert len(found) == 1 and "metres" in found[0]["message"]


def test_wire_at_run_length_is_asked_and_conductors_read():
    assert pricechecks.conductors("3#12 THHN") == 3
    assert pricechecks.conductors("(4) #10 CU") == 4
    assert pricechecks.conductors("#12 THHN, 3 conductors") == 3
    assert pricechecks.is_wire("#12 THHN") and not pricechecks.is_wire(
        "12/2 MC cable") and not pricechecks.is_wire("Tie wire for rebar")
    d = blank_doc()
    run_length(d, "Test branch circuit", 100)
    link = {"name": "Test branch circuit", "type": "length", "unit": "ft"}
    EL.add(d, [EL.new_line("Test 3#12 THHN", 1, "lf", mat="0.30",
                           link=link),
               EL.new_line("Test #12 THHN copper wire", 1, "lf", mat="0.30",
                           link=link),
               EL.new_line("Test 12/2 MC cable", 1, "lf", mat="1.10",
                           link=link)])
    by = {f["item"]: f for f in run(d, "wire_runs")}
    assert set(by) == {"Test 3#12 THHN", "Test #12 THHN copper wire"}
    assert "3 conductors" in by["Test 3#12 THHN"]["message"]
    assert "300" in by["Test 3#12 THHN"]["message"]


def test_wire_group_priced_without_its_conductors():
    d = blank_doc()
    run_length(d, "Test 4#10 THHN feeder", 50)
    estimate.set_price(d, "Test 4#10 THHN feeder", "length", "ft",
                       unit_cost=0.5)
    assert len(run(d, "wire_runs")) == 1
    estimate.set_price(d, "Test 4#10 THHN feeder", "length", "ft",
                       unit_cost=0.5, multiplier=4)
    assert not run(d, "wire_runs")


def test_quote_on_another_quantity_than_the_takeoff():
    d = blank_doc()
    count(d, "Test disconnect", 18)
    groups = estimate.lines(d)
    scope = bidday.scope_from_takeoff(groups)
    scope[0]["qty"] = "19"
    bidday.save(d, bidday.new_sheet("Test electrical gear", scope, [
        {"name": "Test Supply Co", "kind": "supplier",
         "prices": {"1": "9500"}}]))
    found = run(d, "supplier_qty")
    assert len(found) == 1
    assert "19" in found[0]["message"] and "18" in found[0]["message"]
    assert "Test Supply Co" in found[0]["message"]
    scope[0]["qty"] = "18"
    bidday.save(d, bidday.new_sheet("Test electrical gear", scope, []))
    assert not run(d, "supplier_qty")


# ---- gap 24 ----------------------------------------------------------------

def test_tax_in_markups_and_as_a_line_is_twice():
    d = blank_doc()
    EL.add(d, [EL.new_line("Test fixtures", 10, "ea", mat="100"),
               EL.new_line("Sales tax", 1, "ls", cost_type="Other",
                           sub="82.50")])
    assert not run(d, "tax_twice")
    proposal.write(d, dict(proposal.defaults(d), tax=8.25))
    found = run(d, "tax_twice")
    assert len(found) == 1 and "8.25%" in found[0]["message"]
    assert "differ by state" in found[0]["message"]


def test_price_that_includes_tax_gets_tax_again():
    d = blank_doc()
    EL.add(d, [EL.new_line("Test panel (price incl. tax)", 1, "ea",
                           mat="2400")])
    proposal.write(d, dict(proposal.defaults(d), tax=7))
    found = run(d, "tax_twice")
    assert len(found) == 1 and "taxed twice" in found[0]["message"]
    # payroll tax is burden, not sales tax; exempt is left alone
    assert not pricechecks.is_tax("Payroll taxes")
    assert not pricechecks.is_tax("Tax exempt owner-furnished")


def test_tax_charged_on_labor_and_fee():
    d = blank_doc()
    EL.add(d, [EL.new_line("Test material", 1, "ls", mat="10000"),
               EL.new_line("Test labor", 1, "ls", lab="40000"),
               # 8% of 50,000 (labor too), 40% of the material
               EL.new_line("Sales tax 8%", 1, "ls", cost_type="Other",
                           sub="4000")])
    found = run(d, "tax_on_labor")
    assert len(found) == 1
    assert "40.0% of the material" in found[0]["message"]
    assert "8.0% of all costs" in found[0]["message"]
    # tax on the material only is fine
    d2 = blank_doc()
    EL.add(d2, [EL.new_line("Test material", 1, "ls", mat="10000"),
                EL.new_line("Test labor", 1, "ls", lab="40000"),
                EL.new_line("Sales tax 8%", 1, "ls", cost_type="Other",
                            sub="800")])
    assert not run(d2, "tax_on_labor")


def test_two_tax_lines_are_asked():
    d = blank_doc()
    EL.add(d, [EL.new_line("Test material", 1, "ls", mat="10000"),
               EL.new_line("State sales tax", 1, "ls", sub="600"),
               EL.new_line("Sales tax", 1, "ls", sub="600")])
    found = run(d, "tax_twice")
    assert len(found) == 1 and "2 tax lines" in found[0]["message"]


def test_labor_burden_line_on_burdened_rates():
    d = blank_doc()
    EL.add(d, [EL.new_line("Test electrician", 100, "hr", lab="85"),
               EL.new_line("Labor burden 35%", 1, "ls", sub="2975")])
    found = run(d, "burden_twice")
    assert len(found) == 1 and "35%" in found[0]["message"]
    d2 = blank_doc()
    EL.add(d2, [EL.new_line("Labor burden", 1, "ls", sub="100")])
    assert not run(d2, "burden_twice")     # no labor to burden twice


# ---- gap 25 ----------------------------------------------------------------

def _book():
    return costbook.Book({
        "name": "Test Regional Book", "effective": "2026-01-01",
        "region": "national",
        "index": {"national": 1.0, "Ohio": 0.95, "Sri Lanka Test": 0.4},
        "items": {"05 12 23.10": {"desc": "Test steel", "unit": "lb",
                                  "material": 1.2}}})


def test_cost_book_from_another_region_than_the_job():
    d = blank_doc()
    book = _book()
    costbook.save(book)
    assemblies.set_costbook(d, book, region="Sri Lanka Test")
    assert not run(d, "costbook_region")        # no job location yet
    jobinfo.write(d, location_region="Ohio", job_zip="")
    found = run(d, "costbook_region")
    assert len(found) == 1
    assert "Ohio" in found[0]["message"] and \
        "Sri Lanka Test" in found[0]["message"]
    assemblies.set_costbook(d, book, region="Ohio")
    assert not run(d, "costbook_region")


def test_lines_from_another_cost_book():
    d = blank_doc()
    book = _book()
    costbook.save(book)
    other = costbook.Book({"name": "Test Other Book", "items": {}})
    costbook.save(other)
    assemblies.set_costbook(d, book)
    EL.add(d, [EL.new_line("Test beam", 10, "lb", mat="3.9",
                           source="Test Other Book"),
               EL.new_line("Test steel", 10, "lb", mat="1.2",
                           source="Test Regional Book")])
    found = run(d, "costbook_region")
    assert len(found) == 1 and "Test Other Book" in found[0]["message"]


# ---- gap 34 ----------------------------------------------------------------

def _bind(doc, group, a):
    job = assemblies.read_job(doc)
    job["assemblies"][group] = a
    assemblies.write_job(doc, job)


def test_laps_counted_twice_in_an_assembly():
    d = blank_doc()
    run_length(d, "Test footing", 100)
    _bind(d, "Test footing", {
        "name": "Test footing", "measure": "length", "trade": "Concrete",
        "props": {"Lap": 1.25},
        "parts": [
            {"name": "Bars #5", "unit": "lf",
             "qty": "Length*3*(1+Lap/20)", "cost": 1.0},
            {"name": "Lap splices #5", "unit": "lf", "qty": "Length/20*3*2",
             "cost": 1.0},
            {"name": "Edge form", "unit": "lf", "qty": "Length*2",
             "cost": 1.0},
            {"name": "Concrete", "unit": "cy", "qty": "Length/9", "cost": 1}]})
    found = run(d, "asm_laps")
    assert len(found) == 1 and "twice" in found[0]["message"]
    assert not run(d, "asm_edge_form")


def test_concrete_assembly_without_edge_form():
    d = blank_doc()
    area(d, "Test SOG", 20, 20)
    slab = assemblies.library()["Slab on Grade - 4\""]
    no_form = dict(slab, parts=[p for p in slab["parts"]
                                if p["name"] != "Edge Form"])
    _bind(d, "Test SOG", no_form)
    found = run(d, "asm_edge_form")
    assert len(found) == 1 and "edge form" in found[0]["message"]
    _bind(d, "Test SOG", slab)                 # the built-in has one
    assert not run(d, "asm_edge_form")
    # earth-formed footings are left alone
    _bind(d, "Test SOG", dict(no_form, name="Test footing, earth-formed"))
    assert not run(d, "asm_edge_form")


def test_every_finding_is_a_question_and_exports():
    d = blank_doc()
    EL.add(d, [EL.new_line("Test fixtures", 10, "ea", mat="100"),
               EL.new_line("Sales tax", 1, "ls", sub="82.50")])
    proposal.write(d, dict(proposal.defaults(d), tax=8.25))
    found = [f for f in checks.run(d) if f["rule"] in NEW]
    assert found and all(f.get("question") for f in found)
    assert checks.summary(found)["errors"] == 0


# ---- every platform ----------------------------------------------------------

def test_desktop_window_and_standalone_check(qtbot):
    from app.estimating import ui
    d = blank_doc()
    EL.add(d, [EL.new_line("Test fixtures", 10, "ea", mat="100"),
               EL.new_line("Sales tax", 1, "ls", sub="82.50")])
    proposal.write(d, dict(proposal.defaults(d), tax=8.25))
    dlg = ui.ErrorCheckDialog(d)
    qtbot.addWidget(dlg)
    assert any(f["rule"] == "tax_twice" for f in dlg.page.found)
    tools = ui.EstimatingTools(None, d, "check")
    qtbot.addWidget(tools)
    tools.page("check").run()
    assert any(f["rule"] == "tax_twice" for f in tools.page("check").found)


def test_web_build_hosts_the_error_check(tmp_path):
    """iPhone, iPad, Android and the website: Estimate > More tools >
    Estimate Error Check runs the same check on the job."""
    from test_webqt import _run
    d = blank_doc()
    EL.add(d, [EL.new_line("Test wire nuts $18/C", 500, "ea", mat="18")])
    p = str(tmp_path / "job.pdf")
    d.save(p)
    got = _run("""
from app import webapi
call = lambda n, **a: json.loads(webapi.call(n, json.dumps(a)))
s = call("dlg_open", name="errorcheck", path=%r)
t = [r for r in s.get("rows") or [] if r["kind"] == "table"]
cells = json.dumps(t[0]["rows"]) if t else ""
print(json.dumps({"ok": s.get("ok"), "title": s.get("title"),
                  "found": "hundred" in cells or "Per hundred" in cells
                  or "per hundred" in cells}))
""" % p, tmp_path)
    assert got["ok"] and got["title"] == "Estimate Error Check", got
    assert got["found"], got
    with open(os.path.join(os.path.dirname(__file__), os.pardir, "web_app",
                           "web-estimate.js"), encoding="utf-8") as f:
        assert "value='errorcheck'" in f.read()
