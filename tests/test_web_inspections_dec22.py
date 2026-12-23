"""Three-phase inspections on phones, tablets and the web (Dec 22): the
desktop's own app/qa.py through app/webapi_field.py, kept inside the PDF,
and the page's Field > Inspections (web-field.js)."""
import os

import fitz

from app import qa, webapi_field as wf

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _job(tmp_path):
    p = tmp_path / "job.pdf"
    d = fitz.open()
    d.new_page(width=612, height=792)
    d.save(p)
    return str(p)


def test_an_inspection_from_start_to_the_next_phase(tmp_path):
    job = _job(tmp_path)
    got = wf.insp_list(job)
    assert got["items"] == [] and [k for k, _ in got["phases"]] == list(qa.PHASES)
    assert got["templates"]["preparatory"] and got["results"] == list(qa.RESULTS)
    out = str(tmp_path / "a.pdf")
    i = wf.insp_new(job, out, "preparatory", "Metal stud framing, Level 2", area="L2",
                    trade="Drywall", checks=["Submittals approved", "Layout checked", "Mockup"])
    assert i["id"] == "QI-001" and i["inspector"] == ""
    assert [x["check"] for x in i["items"]] == ["Submittals approved", "Layout checked", "Mockup"]
    # answers saved, not closed
    out2 = str(tmp_path / "b.pdf")
    s = wf.insp_save(out, out2, i["id"], answers=[{"result": "pass"}, {"result": "fail", "note": "Off 1/2 in"}, {"result": ""}])
    assert s["status"] == "open" and s["answered"] == 2 and s["fails"] == 1
    # closing with a check left open is refused
    try:
        wf.insp_save(out2, str(tmp_path / "x.pdf"), i["id"], answers=[{"result": "pass"}, {"result": "fail"}, {"result": ""}], close=True)
        raise AssertionError("closed with a check unanswered")
    except qa.QAError as e:
        assert "Answer every check" in str(e)
    out3 = str(tmp_path / "c.pdf")
    c = wf.insp_save(out2, out3, i["id"], answers=[{"result": "pass"}, {"result": "fail", "note": "Off 1/2 in"}, {"result": "n/a"}],
                     notes="Recheck Friday", close=True, page=0)
    assert c["status"] == "failed" and len(c["punch"]) == 1
    doc = fitz.open(out3)
    pun = qa.read(doc)["punch"]
    assert pun[0]["source"] == i["id"] and "Layout checked - Off 1/2 in" in pun[0]["description"]
    doc.close()
    out4 = str(tmp_path / "d.pdf")
    n = wf.insp_next(out3, out4, i["id"])
    assert n["phase"] == "initial" and n["feature"] == "Metal stud framing, Level 2" and n["status"] == "open"
    assert [x["id"] for x in wf.insp_list(out4)["items"]] == [n["id"], i["id"]]
    pdf = str(tmp_path / "insp.pdf")
    r = wf.insp_pdf(out4, pdf, i["id"])
    assert r["bytes"] > 1000
    text = fitz.open(pdf)[0].get_text()
    assert "Preparatory Phase Inspection" in text and "Layout checked" in text


def test_the_page_offers_inspections():
    js = open(os.path.join(ROOT, "web_app", "web-field.js"), encoding="utf-8").read()
    for name in ("insp_list", "insp_new", "insp_save", "insp_next", "insp_pdf"):
        assert 'call("' + name + '"' in js, name
    assert '["Inspections", () => inspections()]' in js
    api = open(os.path.join(ROOT, "app", "webapi.py"), encoding="utf-8").read()
    assert '"insp_list", "insp_new", "insp_save", "insp_next", "insp_pdf")' in api
