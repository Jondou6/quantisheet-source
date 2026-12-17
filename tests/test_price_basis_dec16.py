"""Gap release phase 2: every estimate price says its source and date."""
import csv
import datetime as dt

import fitz
import openpyxl
import pytest

from app import estimate, estimate_export, estimate_lines, pricebasis
from app.estimating import items


TODAY = dt.date.today().isoformat()


@pytest.fixture
def doc():
    d = fitz.open()
    d.new_page()
    yield d
    d.close()


def test_labels_and_cleaning():
    assert pricebasis.clean_date("2026-01-05T10:00") == "2026-01-05"
    assert pricebasis.clean_date("not a date") == ""
    assert pricebasis.label("Cost book A", "2026-01-01") == \
        "Cost book A, 2026-01-01"
    assert pricebasis.label("Typed on the line", "") == "Typed on the line"
    assert pricebasis.for_line({"source": "", "priced_on": ""}) == \
        (pricebasis.TYPED_LINE, "")
    assert pricebasis.for_takeoff({}) == (pricebasis.TYPED_PANEL, "")


def test_takeoff_price_dated_only_when_it_changes(doc):
    estimate.set_price(doc, "Outlets", "count", "ea", unit_cost=12.5)
    e = estimate.read_prices(doc)[estimate.key_of("Outlets", "count", "ea")]
    assert e["priced_on"] == TODAY and "price_source" not in e
    e["priced_on"] = "2025-01-01"
    estimate.write_prices(doc, {estimate.key_of("Outlets", "count", "ea"): e})
    estimate.set_price(doc, "Outlets", "count", "ea", unit_cost=12.5,
                       waste=5)
    e = estimate.read_prices(doc)[estimate.key_of("Outlets", "count", "ea")]
    assert e["priced_on"] == "2025-01-01"
    estimate.set_price(doc, "Outlets", "count", "ea", unit_cost=13,
                       price_source="Supplier quote 4411")
    e = estimate.read_prices(doc)[estimate.key_of("Outlets", "count", "ea")]
    assert e["priced_on"] == TODAY
    assert e["price_source"] == "Supplier quote 4411"


def test_every_line_in_exports_has_source_and_date(doc, tmp_path):
    ln = estimate_lines.new_line(desc="Made-up panel", qty=2, unit="ea",
                                 code="26 24 16", mat=900,
                                 source="Made-up Supply price list")
    estimate_lines.write(doc, [ln, estimate_lines.new_line(
        desc="Made-up cleanup", qty=1, unit="ls", sub=400)])
    lines = estimate_export.collect(doc)
    got = {x["desc"]: (x["price_source"], x["price_date"]) for x in lines}
    assert got["Made-up panel"] == ("Made-up Supply price list", TODAY)
    assert got["Made-up cleanup"] == (pricebasis.TYPED_LINE, TODAY)
    s = estimate_export.summary(doc)
    out = tmp_path / "e.csv"
    estimate_export.write_csv(str(out), s)
    rows = list(csv.reader(open(out, encoding="utf-8-sig")))
    head = rows[2]
    assert head[-2:] == ["Price Source", "Price Date"]
    body = [r for r in rows[3:] if len(r) == len(head) and r[3]]
    assert {(r[3], r[-2], r[-1]) for r in body} >= {
        ("Made-up panel", "Made-up Supply price list", TODAY)}
    x = tmp_path / "e.xlsx"
    estimate_export.write_xlsx(str(x), s)
    wl = openpyxl.load_workbook(x)["Lines"]
    head = [c.value for c in wl[1]]
    i, j = head.index("Price Source"), head.index("Price Date")
    vals = {r[2]: (r[i], r[j]) for r in wl.iter_rows(min_row=2,
                                                       values_only=True)}
    assert vals["Made-up cleanup"] == (pricebasis.TYPED_LINE, TODAY)
    # the totals formula still sums the Total column
    tot = [r for r in wl.iter_rows(min_row=2, values_only=True)
           if r[0] == "Total"][0]
    assert str(tot[head.index("Total")]).startswith("=SUM(")
    it = {i["desc"]: i for i in items.collect(doc)["items"]}
    assert it["Made-up panel"]["price_source"] == "Made-up Supply price list"
    assert it["Made-up panel"]["price_date"] == TODAY
