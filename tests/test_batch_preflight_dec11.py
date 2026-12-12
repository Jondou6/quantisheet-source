"""Preflight in the Action Wizard (Dec 11): a profile, an optional
"fix and save as PDF/X", and a report for the whole batch."""
import os

import fitz
import pytest

from app import acrobat2, preflight

FONT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(
    __file__))), "app", "data", "fonts", "LiberationSans-Regular.ttf")


@pytest.fixture
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _pdf(path, rgb=False, markup=False):
    d = fitz.open()
    p = d.new_page(width=612, height=792)
    # an embedded font, as print files have (the batch doesn't embed fonts)
    p.insert_text((72, 100), "Sheet A-101", fontname="F0", fontfile=FONT)
    if rgb:
        p.draw_rect(fitz.Rect(100, 200, 300, 300), color=(1, 0, 0),
                    fill=(0, 0, 1))
    if markup:
        p.add_text_annot((200, 400), "check this")
    d.save(str(path))
    return str(path)


def test_preflight_is_a_batch_action():
    assert ("preflight", "Preflight check for print") in \
        acrobat2.BATCH_ACTIONS
    assert acrobat2.BATCH_ACTIONS[-1][0] == "preflight"


def test_check_only_writes_a_report(tmp_path):
    a = _pdf(tmp_path / "a.pdf")
    b = _pdf(tmp_path / "b.pdf", rgb=True, markup=True)
    out = tmp_path / "out"
    res = acrobat2.run_batch([a, b], ["preflight"], str(out),
                             {"profile": "PDF/X-1a"})
    assert all(not str(r).startswith("ERROR") for _s, r in res), res
    report = out / acrobat2.PREFLIGHT_REPORT
    html = report.read_text(encoding="utf-8")
    assert "a.pdf" in html and "b.pdf" in html
    assert "PDF/X-1a" in html
    assert "RGB colours in drawings" in html          # X-1a: CMYK only
    assert "No output intent" in html
    assert "2 file(s): 0 passed, 2 with errors" in html
    # only checked, not changed: no output intent was added
    with fitz.open(res[0][1]) as d:
        assert d.xref_get_key(d.pdf_catalog(), "OutputIntents")[0] == "null"


def test_fix_and_save_as_pdfx(tmp_path):
    b = _pdf(tmp_path / "b.pdf", markup=True)
    out = tmp_path / "fixed"
    res = acrobat2.run_batch([b], ["preflight"], str(out),
                             {"profile": "PDF/X-4", "pdfx": True})
    path = res[0][1]
    with fitz.open(path) as d:
        assert d.xref_get_key(d.pdf_catalog(), "OutputIntents")[0] != "null"
        errors = [i for i in preflight.preflight(d, "PDF/X-4")
                  if i["severity"] == "error"]
    assert not errors, errors
    html = (out / acrobat2.PREFLIGHT_REPORT).read_text(encoding="utf-8")
    assert "Fixed:" in html and "1 file(s): " in html
    assert "with errors" in html and "0 with errors" in html


def test_preflight_after_other_actions_and_with_a_password(tmp_path):
    a = _pdf(tmp_path / "a.pdf")
    out = tmp_path / "o"
    res = acrobat2.run_batch([a], ["watermark", "protect", "preflight"],
                             str(out), {"password": "pw", "pdfx": True})
    with fitz.open(res[0][1]) as d:
        assert d.needs_pass                    # the password wins
    html = (out / acrobat2.PREFLIGHT_REPORT).read_text(encoding="utf-8")
    assert "The file is encrypted (Password protect)" in html


def test_summary_counts():
    e = {"severity": "error", "rule": "x", "text": "", "pages": []}
    w = dict(e, severity="warning")
    i = dict(e, severity="info")
    checks = [("a", "a", "p", [], []), ("b", "b", "p", [e, w], []),
              ("c", "c", "p", [w, i], []), ("d", "d", "p", [i], [])]
    assert acrobat2.preflight_summary(checks) == (2, 1, 1)


def test_wizard_dialog_has_the_profile_and_pdfx(qapp):
    from app.acrobat2_dialogs import BatchDialog
    dlg = BatchDialog()
    assert [dlg.profile.itemText(i) for i in range(dlg.profile.count())] \
        == list(preflight.PROFILES)
    dlg.add_paths(["/tmp/x.pdf"])
    dlg.out.setText("/tmp/out")
    dlg.checks["preflight"].setChecked(True)
    dlg.checks["protect"].setChecked(True)
    dlg.password.setText("pw")
    dlg.pdfx.setChecked(True)
    dlg._check()
    assert "can't have a password" in dlg.msg.text()
    dlg.pdfx.setChecked(False)
    dlg.profile.setCurrentText("PDF/X-1a")
    _paths, actions, _out, opts = dlg.job()
    assert "preflight" in actions and opts["profile"] == "PDF/X-1a"
    assert opts["pdfx"] is False
    dlg.deleteLater()


# ---- the web, iPhone, iPad and Android ----------------------------------------

def test_web_print_check_and_fix(tmp_path):
    import json
    from app import webapi
    p, o = _pdf(tmp_path / "job.pdf", markup=True), str(tmp_path / "o.pdf")

    def c(call_name, **a):
        return json.loads(webapi.call(call_name, json.dumps(a)))
    r = c("print_check", path=p, profile="PDF/X-4")
    assert r["profiles"] == list(preflight.PROFILES)
    assert "No output intent" in [i["text"] for i in r["issues"]]
    f = c("print_fix", path=p, out=o, profile="PDF/X-4")
    assert f["ok"] and not f["remaining"]
    assert any("Output intent" in x for x in f["done"])
    again = c("print_check", path=o, profile="PDF/X-4")
    assert not [i for i in again["issues"] if i["severity"] == "error"]


def test_web_tools_offer_print_check():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, "web_app", "web-pdf.js"),
              encoding="utf-8") as f:
        js = f.read()
    assert 'btn("Print Check", { a: "print" })' in js
    assert 'call("print_check"' in js and 'write("print_fix"' in js
    with open(os.path.join(root, "tools", "web_modules.txt"),
              encoding="utf-8") as f:
        mods = f.read().split()
    assert {"app.preflight", "app.pdfa"} <= set(mods)


def test_preflight_survives_a_broken_object(tmp_path):
    d = fitz.open()
    d.new_page()
    x = d.get_new_xref()          # in the table, never written
    assert x
    issues = preflight.preflight(d)
    assert "No output intent" in [i["text"] for i in issues]
