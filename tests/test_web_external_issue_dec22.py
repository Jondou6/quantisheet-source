"""External Issue on phones, tablets and the web (Dec 22), and the /AF
leak it found in Remove Hidden Information on every platform.
Browser runs: tools/web_test/external_run.js, tools/web_test/hidden_run.js."""
import json
import os

import fitz

from app import pdfcore2, webapi

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PRICE = b"98765.43"


def _job(tmp_path):
    d = fitz.open()
    for name in ("A1.1", "A2.1"):
        d.new_page(width=1728, height=1152).insert_text((72, 100), name, fontsize=28)
    d.set_metadata({"author": "Pat Madeup"})
    d.embfile_add("quantisheet_estimate.json",
                  json.dumps({"items": [{"name": "Slab", "price": 98765.43}]}).encode())
    d.embfile_add("quantisheet_webmarks.json", json.dumps({
        "v": 1, "scales": [{"page": 0, "all": True, "ppu": 10, "unit": "ft", "name": "made up"}],
        "marks": [{"page": 0, "type": "area", "group": "Slab",
                   "pts": [[200, 300], [800, 300], [800, 900], [200, 900]]}]}).encode())
    p = str(tmp_path / "job.pdf")
    d.save(p)
    return p


def _with_af(tmp_path, data=b"private bid notes"):
    """A PDF whose attachment is also listed under the catalog's /AF, as
    pdf-lib's attach() writes it."""
    d = fitz.open()
    d.new_page().insert_text((72, 72), "A1.1")
    d.embfile_add("notes.txt", data)
    stream = [x for x in range(1, d.xref_length())
              if d.xref_get_key(x, "Type") == ("name", "/EmbeddedFile")][0]
    spec = d.get_new_xref()
    d.update_object(spec, f"<< /Type /Filespec /F (notes.txt) /EF << /F {stream} 0 R >> >>")
    d.xref_set_key(d.pdf_catalog(), "AF", f"[{spec} 0 R]")
    p = str(tmp_path / "af.pdf")
    d.save(p)
    return p


def test_external_issue_strips_prices_keeps_takeoff(tmp_path):
    src = _job(tmp_path)
    out = str(tmp_path / "out.pdf")
    r = webapi.CALLS["external_issue"](src, out)
    assert not r["bad"] and r["pages"] == 2
    assert "estimate and prices" in r["left_out"]
    o = fitz.open(out)
    assert o.embfile_names() == [] and not o.metadata.get("author")
    assert any((a.info.get("subject") or "").startswith("Takeoff:area")
               for a in o[0].annots())
    assert PRICE not in open(out, "rb").read()
    # the job itself isn't changed
    assert "quantisheet_estimate.json" in fitz.open(src).embfile_names()


def test_sanitize_removes_associated_files(tmp_path):
    src = _with_af(tmp_path)
    doc = fitz.open(src)
    assert pdfcore2._file_streams(doc) == 1
    pdfcore2.sanitize(doc)
    rows = pdfcore2.verify_clean(doc)
    assert all(r[0] == "PASS" for r in rows), rows
    out = str(tmp_path / "clean.pdf")
    doc.save(out, garbage=1, deflate=False)
    assert b"private bid notes" not in open(out, "rb").read()


def test_verify_clean_catches_a_file_left_in_af(tmp_path):
    doc = fitz.open(_with_af(tmp_path))
    doc.scrub(attached_files=True, embedded_files=True)      # leaves /AF
    rows = {r[1]: r for r in pdfcore2.verify_clean(doc)}
    assert rows["Attached files"][0] == "FAIL"


def test_web_page_wiring():
    js = open(os.path.join(ROOT, "web_app", "web-pdf.js"), encoding="utf-8").read()
    assert 'call("external_issue"' in js and " - external.pdf" in js
