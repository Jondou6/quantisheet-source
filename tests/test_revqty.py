"""Revision Quantity Tracker (Dec 1, Jon): sheet by sheet, what a new set
did to the takeoff quantities and the bid. Made-up sheets, quantities and
rates only."""
from decimal import Decimal

from app import revqty


def test_a_sheet_reads_as_jon_wrote_it():
    rate = {("wall", "LF"): Decimal("75.7143"), ("door", "EA"): Decimal(0)}
    before = {("Wall", "ft"): 100.0, ("Door", "ea"): 4}
    after = {("Wall", "ft"): 142.0, ("Door", "ea"): 3}
    row = revqty.sheet_row({"sheet": "A-201", "old": 3, "new": 3,
                            "status": "changed"}, before, after, rate,
                           "measured")
    assert revqty.line(row) == "A-201: +42 LF Wall, -1 EA Door, +$3,180"
    assert row["dollars"] == Decimal("3180.00")
    assert row["priced_all"]


def test_a_quantity_the_estimate_does_not_price_says_so():
    row = revqty.sheet_row({"sheet": "E-101", "old": 0, "new": 0,
                            "status": "changed"},
                           {("Duplex Receptacle", "EA"): 10},
                           {("Duplex Receptacle", "EA"): 12}, {}, "measured")
    assert revqty.line(row) == "E-101: +2 EA Duplex Receptacle, not priced"
    assert row["dollars"] is None
    row = revqty.sheet_row({"sheet": "E-101", "status": "changed"},
                           {("A", "EA"): 1, ("B", "EA"): 1},
                           {("A", "EA"): 2, ("B", "EA"): 3},
                           {("a", "EA"): Decimal("10")}, "measured")
    assert row["dollars"] == Decimal("10.00") and not row["priced_all"]
    assert "(part not priced)" in revqty.line(row)


def test_names_in_another_case_or_unit_spelling_are_the_same_quantity():
    rows = revqty.diff({("Wall Type A", "ft"): 50.0},
                       {("wall  type a", "LF"): 50.0})
    assert rows == []
    rows = revqty.diff({("Slab", "sq ft"): 1000.0}, {("Slab", "SF"): 1100.0})
    assert [(r["name"], r["unit"], r["change"]) for r in rows] == \
        [("Slab", "SF", 100.0)]


def test_biggest_dollars_first():
    rate = {("a", "LF"): Decimal("1"), ("b", "LF"): Decimal("100")}
    rows = revqty.diff({("A", "LF"): 0, ("B", "LF"): 0},
                       {("A", "LF"): 500, ("B", "LF"): 10}, rate)
    assert [r["name"] for r in rows] == ["B", "A"]
    assert rows[1]["dollars"] == Decimal("500.00")


def test_money_is_whole_dollars_half_up():
    assert revqty.money(Decimal("3179.50")) == "+$3,180"
    assert revqty.money(Decimal("-412.49")) == "-$412"
    assert revqty.money(Decimal("0")) == "+$0"


def _pairs():
    return [{"old": 0, "new": 0, "sheet": "A-101", "changes": []},
            {"old": 1, "new": 1, "sheet": "A-201", "changes": [(0, 0, 1, 1)],
             "changed_pct": 4.0},
            {"old": None, "new": 2, "sheet": "A-301", "changes": []},
            {"old": 2, "new": None, "sheet": "E-101", "changes": []}]


class _Doc:
    def __init__(self, name):
        self.name = name

    def __iter__(self):
        return iter(())


def test_track_measures_only_what_changed_and_says_how():
    old, new = _Doc("old"), _Doc("new")
    ai_calls = []
    ai = {("old", 1): ({("Wall", "LF"): 100.0}, ""),
          ("new", 1): ({("Wall", "LF"): 142.0}, ""),
          ("new", 2): ({("Rooms", "SF"): 800.0}, ""),
          ("old", 2): ({}, "not a sheet AI Takeoff measures (schedule)")}

    def measure_ai(d, p):
        ai_calls.append((d.name, p))
        return ai[(d.name, p)]

    rep = revqty.track(old, new, rate={("wall", "LF"): Decimal("10")},
                       compare=lambda a, b: _pairs(), measure_ai=measure_ai,
                       measure_own=lambda d, p: {})
    assert ("old", 0) not in ai_calls and ("new", 0) not in ai_calls
    lines = [revqty.line(s) for s in rep["sheets"]]
    assert lines == ["A-101: no change",
                     "A-201: +42 LF Wall, +$420",
                     "A-301 (new sheet): +800 SF Rooms, not priced",
                     "E-101: removed - not measured - not a sheet AI "
                     "Takeoff measures (schedule) (not in the total)"]
    assert rep["sheets"][1]["source"] == "AI Takeoff, both sets"
    assert rep["dollars"] == Decimal("420.00")
    assert rep["changed"] == 3 and rep["same"] == 1 and rep["unpriced"] == 1
    assert revqty.summary(rep) == (
        "3 sheets changed, 1 unchanged. Bid price change: +$420 - "
        "INCOMPLETE: 1 of the 3 changed sheets could not be measured and is "
        "not in this total (1 quantity not priced in the estimate).")
    assert rep["unmeasured"] == 1


def test_re_measured_takeoff_on_both_sides_is_used_first():
    old, new = _Doc("old"), _Doc("new")
    own = {("old", 1): {("Wall", "LF"): 100.0},
           ("new", 1): {("Wall", "LF"): 90.0}}
    rep = revqty.track(
        old, new, rate={}, compare=lambda a, b: _pairs()[:2],
        measure_ai=lambda d, p: (_ for _ in ()).throw(AssertionError),
        measure_own=lambda d, p: own.get((d.name, p), {}))
    s = rep["sheets"][1]
    assert s["source"] == "measured"
    assert revqty.line(s) == "A-201: -10 LF Wall, not priced"


def test_stopping_part_way_is_reported():
    rep = revqty.track(_Doc("o"), _Doc("n"), rate={},
                       compare=lambda a, b: _pairs(),
                       measure_ai=lambda d, p: ({}, ""),
                       measure_own=lambda d, p: {},
                       progress=lambda k, n, t: k >= 1)
    assert rep["stopped"] and "stopped before the end" in \
        revqty.summary(rep)


def test_ai_totals_flatten_to_quantities():
    t = {"rooms_sf": 1200.0, "rooms": 4, "pipe": {'8" SS': 300.0},
         "structures": {"Manhole": 2}, "devices": {"Duplex": 12},
         "ducts": {}, "steel": {}, "schedules": {"Door": 6},
         "quantities": {("steel: W8x10", "LB"): 900.0},
         "finishes": {("Floor CPT-1", "SF"): 400.0},
         "walls": {("Wall Type A", "LF"): 120.0},
         "pending": {("Rooms in review", "SF"): 99.0},
         "existing": {"Old pipe": 50.0}}
    f = revqty.flat(t)
    assert f[("Rooms", "SF")] == 1200.0 and f[('8" SS', "LF")] == 300.0
    assert f[("Manhole", "EA")] == 2 and f[("Door", "EA")] == 6
    assert f[("Wall Type A", "LF")] == 120.0
    assert ("Rooms in review", "SF") not in f and ("Old pipe", "LF") not in f


def test_export_is_formula_safe(tmp_path):
    import openpyxl
    rep = revqty.track(_Doc("o"), _Doc("n"), rate={},
                       compare=lambda a, b: _pairs()[:2],
                       measure_ai=lambda d, p: (
                           {("=HYPERLINK(1)", "EA"): 1 if d.name == "n"
                            else 0}, ""),
                       measure_own=lambda d, p: {})
    path = revqty.export_xlsx(rep, str(tmp_path / "r.xlsx"))
    ws = openpyxl.load_workbook(path).active
    names = [ws.cell(row=r, column=4).value for r in range(4, ws.max_row + 1)]
    assert names == ["'=HYPERLINK(1)"]


def test_a_set_that_cannot_be_measured_never_looks_complete():
    """Chief's B3 (Dec 1): a plain architect set AI Takeoff can't measure,
    plus one removed sheet that had takeoff: the headline must say the
    total leaves the changed sheets out, and no half-measured sheet is
    priced as if all of it went away."""
    pairs = [{"old": i, "new": i, "sheet": f"A-10{i + 1}",
              "changes": [(0, 0, 1, 1)]} for i in range(3)] + \
        [{"old": 3, "new": None, "sheet": "A-105", "changes": []}]
    own = {("old", 3): {("Door", "EA"): 6.0}}

    def ai(d, p):
        if d.name == "old":
            return {("Wall", "LF"): 100.0}, ""      # the job measured fine
        return {}, "not a sheet AI Takeoff measures (plan)"

    rep = revqty.track(_Doc("old"), _Doc("new"),
                       rate={("door", "EA"): Decimal("121")},
                       compare=lambda a, b: pairs, measure_ai=ai,
                       measure_own=lambda d, p: own.get((d.name, p), {}))
    assert rep["dollars"] == Decimal("-726.00")
    assert rep["unmeasured"] == 3
    head = revqty.summary(rep)
    assert head.startswith("4 sheets changed, 0 unchanged. Bid price "
                           "change: -$726 - INCOMPLETE: 3 of the 4 changed "
                           "sheets could not be measured")
    # the walls are not priced as if they all went away
    assert all(not s["rows"] for s in rep["sheets"][:3])
    assert revqty.line(rep["sheets"][0]).startswith(
        "A-101: not measured - not a sheet AI Takeoff measures (plan)")
