"""Making a calculated field (Dec 11, the Acrobat gaps).

Document > Field Calculations gives a form's text fields a number format
(Number, Currency, Percent) and a calculation (sum, product, average,
minimum or maximum of fields, or a simplified field notation such as
Subtotal * (1 + Markup / 100)), written as the same scripts Acrobat
writes, so the form works itself out in Acrobat and other readers too."""
import os

import pytest

fitz = pytest.importorskip("fitz")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import annotate, formcalc  # noqa: E402
from test_gui import win, qapp  # noqa: E402,F401

NAMES = ["Labor", "Material", "Equipment", "Subtotal", "Markup %", "Total"]


def form(path=None):
    d = fitz.open()
    p = d.new_page()
    for i, n in enumerate(NAMES):
        w = fitz.Widget()
        w.field_type = fitz.PDF_WIDGET_TYPE_TEXT
        w.field_name = n
        w.rect = fitz.Rect(72, 72 + 30 * i, 220, 92 + 30 * i)
        p.add_widget(w)
    if path:
        d.save(path)
    return d


def values(doc):
    return {w.field_name: w.field_value for p in doc for w in p.widgets()}


def test_sum_and_notation_calculate_and_show_currency(tmp_path):
    d = form()
    assert formcalc.setup(d, "Subtotal", {"op": "SUM", "fields": [
        "Labor", "Material", "Equipment"]}, {"kind": "currency"})
    assert formcalc.setup(d, "Total", {
        "op": "SFN", "expr": "Subtotal * (1 + Markup % / 100)"},
        {"kind": "currency", "decimals": 2})
    for n, v in [("Labor", "1000"), ("Material", "500.25"),
                 ("Equipment", "100"), ("Markup %", "10")]:
        assert formcalc.fill(d[0], n, v)
    got = values(d)
    assert float(got["Subtotal"]) == pytest.approx(1600.25)
    assert float(got["Total"]) == pytest.approx(1760.275)
    out = tmp_path / "calc.pdf"
    d.save(out)
    text = fitz.open(out)[0].get_text()
    assert "$1,600.25" in text and "$1,760.28" in text   # its look


def test_scripts_are_acrobats_own():
    d = form()
    formcalc.setup(d, "Subtotal", {"op": "PRD", "fields": ["Labor",
                                                          "Material"]},
                   {"kind": "number", "decimals": 3})
    formcalc.setup(d, "Total", {"op": "SFN", "expr": "Subtotal + 5"},
                   {"kind": "percent", "decimals": 1})
    w = {x.field_name: x for x in d[0].widgets()}
    assert w["Subtotal"].script_calc == \
        'AFSimple_Calculate("PRD", new Array("Labor", "Material"));'
    assert w["Subtotal"].script_format == \
        'AFNumber_Format(3, 0, 0, 0, "", true);'
    assert w["Total"].script_calc.startswith(
        "/** BVCALC Subtotal + 5 EVCALC **/ event.value = ")
    assert w["Total"].script_format == "AFPercent_Format(1, 0);"
    # a calculated field is read-only, as in Acrobat
    assert w["Total"].field_flags & fitz.PDF_FIELD_IS_READ_ONLY
    assert formcalc.describe(d, "Subtotal")["calc"] == {
        "op": "PRD", "fields": ["Labor", "Material"]}
    assert formcalc.describe(d, "Total")["format"]["kind"] == "percent"


def test_calculation_order_puts_a_subtotal_before_its_total():
    d = form()
    formcalc.setup(d, "Total", {"op": "SUM", "fields": ["Subtotal",
                                                       "Markup %"]})
    formcalc.setup(d, "Subtotal", {"op": "SUM", "fields": ["Labor"]})
    co = d.xref_get_key(d.pdf_catalog(), "AcroForm/CO")[1]
    xr = {w.field_name: w.xref for w in d[0].widgets()}
    assert co.index(f"{xr['Subtotal']} 0 R") < co.index(f"{xr['Total']} 0 R")


@pytest.mark.parametrize("expr,why", [
    ("Labor +", "ends with an operator"),
    ("Labor Material", "Put + - * or /"),
    ("Labor + Foo", "not a field"),
    ("(Labor", "not closed"),
    ("Labor)", "without its ("),
    ("Total + 1", "own value"),
    ("", "Type a calculation"),
])
def test_bad_notation_is_refused_with_a_reason(expr, why):
    d = form()
    with pytest.raises(ValueError) as e:
        formcalc.setup(d, "Total", {"op": "SFN", "expr": expr})
    assert why in str(e.value)
    assert not [w for w in d[0].widgets() if w.script_calc]


def test_no_script_can_be_passed_in():
    """A peer's op only names fields and operators: the script is ours."""
    d = form()
    with pytest.raises(ValueError):
        formcalc.setup(d, "Total", {"op": "SFN",
                                    "expr": "app.launchURL('x')"})
    with pytest.raises(ValueError):
        formcalc.setup(d, "Total", {"op": "SUM", "fields": ['x");app.alert(']})
    with pytest.raises(ValueError):
        formcalc.setup(d, "Total", {"op": "EVAL"})
    # an op with a script in it is refused quietly
    assert annotate.apply_op(d, {"kind": "set_field_calc", "page": 0,
                                 "payload": {"name": "Total", "calc": {
                                     "op": "SFN", "expr": "1;app.alert(1)"
                                 }}}) is False


def test_names_with_spaces_and_backslashes():
    toks = formcalc.sfn_tokens(r"Markup\ % + Markup % * 2", NAMES)
    assert [v for k, v in toks if k == "field"] == ["Markup %", "Markup %"]


def test_clearing_a_calculation():
    d = form()
    formcalc.setup(d, "Total", {"op": "SUM", "fields": ["Labor"]},
                   {"kind": "currency"})
    formcalc.setup(d, "Total", {"op": "NONE"}, {"kind": "none"})
    w = {x.field_name: x for x in d[0].widgets()}["Total"]
    assert not w.script_calc and not w.script_format
    assert not w.field_flags & fitz.PDF_FIELD_IS_READ_ONLY
    assert formcalc.describe(d, "Total") == {
        "calc": None, "format": {"kind": "none", "decimals": 2,
                                 "symbol": ""}}


def test_field_calculations_window(win, tmp_path):
    if True:
        path = tmp_path / "form.pdf"
        form(str(path))
        assert win.open_path(str(path))
        assert win.command("Field Calculations") is not None
        dlg = win.field_calculations(show=False)
        assert dlg.names == NAMES
        dlg.fields.setCurrentRow(NAMES.index("Total"))
        dlg.r_sfn.setChecked(True)
        dlg.expr.setText("Labor + Material * 2")
        dlg.kind.setCurrentIndex(dlg.kind.findData("currency"))
        assert dlg.apply()
        assert "Total  =" in [dlg.fields.item(i).text()
                              for i in range(dlg.fields.count())]
        doc = win._view.doc
        formcalc.fill(doc[0], "Labor", "10")
        formcalc.fill(doc[0], "Material", "4")
        assert float(values(doc)["Total"]) == pytest.approx(18)
        # a bad one says why and changes nothing
        dlg.expr.setText("Labor +")
        assert not dlg.apply()
        assert "operator" in dlg.msg.text()
        # one Undo takes it off again
        win.undo()
        assert not formcalc.describe(win._view.doc, "Total")["calc"]
        dlg.close()


# ---- the web, iPhone, iPad and Android ----------------------------------------

def test_web_calls_make_and_list_calculations(tmp_path):
    import json
    from app import webapi
    p, o = str(tmp_path / "job.pdf"), str(tmp_path / "out.pdf")
    form(p)

    def c(call_name, **a):
        r = json.loads(webapi.call(call_name, json.dumps(a)))
        if "out" in a and r.get("ok"):
            os.replace(o, p)
        return r
    assert c("field_calc_check", path=p, expr="Labor + Material")["uses"] \
        == ["Labor", "Material"]
    bad = c("field_calc_check", path=p, expr="Labor +")
    assert not bad["valid"] and "operator" in bad["problem"]
    assert c("field_calc_set", path=p, out=o, name="Total",
             calc={"op": "SUM", "fields": ["Labor", "Material"]},
             fmt={"kind": "currency"})["ok"]
    got = {f["name"]: f for f in c("fields_calc_list", path=p)["fields"]}
    assert got["Total"]["calc"] == {"op": "SUM",
                                    "fields": ["Labor", "Material"]}
    r = c("field_calc_set", path=p, out=o, name="Total",
          calc={"op": "SFN", "expr": "Total + 1"})
    assert not r["ok"] and "own value" in r["error"]


def test_web_tools_ship_form_math():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    import sys
    sys.path.insert(0, os.path.join(root, "tools"))
    import build_web_app
    assert "web-formcalc.js" in build_web_app.SCRIPTS
    assert "app.formcalc" in build_web_app.web_modules()
    js = open(os.path.join(root, "web_app", "web-pdf.js"),
              encoding="utf-8").read()
    for name in ("fields_calc_list", "field_calc_check", "field_calc_set"):
        assert f'"{name}"' in js


def test_web_works_the_same_scripts_out_without_running_them():
    """web-formcalc.js reads Acrobat's calculations and formats and works
    them out itself (no eval); checked here in Node."""
    import shutil
    import subprocess
    node = shutil.which("node")
    if not node:
        pytest.skip("needs node")
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    js = os.path.join(root, "web_app", "web-formcalc.js")
    src = open(js, encoding="utf-8").read()
    assert "eval(" not in src and "new Function" not in src
    d = form()
    formcalc.setup(d, "Total", {"op": "SFN", "expr":
                                "Subtotal * (1 + Markup % / 100)"},
                   {"kind": "currency"})
    formcalc.setup(d, "Subtotal", {"op": "AVG", "fields": ["Labor",
                                                          "Material"]},
                   {"kind": "percent", "decimals": 1})
    w = {x.field_name: x for x in d[0].widgets()}
    probe = """
    globalThis.window = globalThis;
    require(%s);
    const F = window.QSFormCalc, out = {};
    const t = F.parseCalc(%s), s = F.parseCalc(%s);
    const vals = {"Subtotal": 1600.25, "Markup %%": 10};
    out.total = F.evaluate(F.tokens(t.expr, %s), (n) => vals[n]);
    out.avg = F.simple(s.op, s.fields.map((n) => ({"Labor": 10, "Material": null})[n]));
    out.money = F.format(out.total, F.parseFormat(%s));
    out.pct = F.format(0.12345, F.parseFormat(%s));
    out.neg = F.format(-5, {kind: "number", dec: 2, sep: 0, neg: 2, sym: "$", pre: true});
    out.read = [F.toNumber("$1,234.50"), F.toNumber("(12)"), F.toNumber("abc"), F.toNumber("")];
    console.log(JSON.stringify(out));
    """ % tuple(json_str for json_str in map(
        __import__("json").dumps,
        [js, w["Total"].script_calc, w["Subtotal"].script_calc, NAMES,
         w["Total"].script_format, w["Subtotal"].script_format]))
    r = subprocess.run([node, "-e", probe], capture_output=True, text=True,
                       timeout=60)
    assert r.returncode == 0, r.stderr
    got = __import__("json").loads(r.stdout)
    assert got["total"] == pytest.approx(1760.275)
    assert got["avg"] == 5
    assert got["money"] == "$1,760.28" and got["pct"] == "12.3%"
    assert got["neg"] == "($5.00)"
    assert got["read"] == [1234.5, -12, None, None]
