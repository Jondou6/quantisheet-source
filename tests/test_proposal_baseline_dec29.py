"""The bid as the proposal went out (Dec 29, gap 18 of the auto takeoff
comparison): Create Proposal pins a baseline, and Review > Revision Log >
Since Proposal lists only the estimate lines that moved since - on a PC
and on phones, tablets and the web (the same window through webqt)."""
import os
import sys

import fitz
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import annotate, assemblies, revisions                 # noqa: E402
from test_gui import win, qapp                                   # noqa: E402,F401
from test_assembly_jobs import _job, SLAB                        # noqa: E402


@pytest.fixture(autouse=True)
def _own_settings(tmp_path, monkeypatch):
    from app import settings
    monkeypatch.setattr(assemblies, "LIBRARY_PATH",
                        str(tmp_path / "assemblies.json"))
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)


def _shrink_slab(d):
    page = d[0]
    for a in list(page.annots()):
        if (a.info or {}).get("subject", "").split(":")[4:5] == [SLAB]:
            page.delete_annot(a)
    side = 18 * 600 ** 0.5
    annotate.apply_op(d, annotate.new_op(
        "add_polygon", 0, pts=[[800, 200], [800 + side, 200],
                               [800 + side, 200 + side], [800, 200 + side]],
        measure={"type": "area", "value": 600, "unit": "sq ft",
                 "group": SLAB}))


def test_drift_since_the_baseline():
    d = _job()
    assert revisions.drift(d) is None
    assert revisions.pin_proposal(d, {"number": "P-12"})["label"] == \
        "Proposal P-12"
    got = revisions.drift(d)
    assert got["items"] == [] and got["change"] == 0
    _shrink_slab(d)
    got = revisions.drift(d)
    assert [i["name"] for i in got["items"]] == [SLAB]
    assert got["items"][0]["qty_before"] == pytest.approx(1000)
    assert got["items"][0]["qty_after"] == pytest.approx(600)
    assert got["change"] < 0 and got["after"] < got["before"]
    # kept in the PDF, beside the revision log
    d2 = fitz.open("pdf", d.tobytes())
    assert revisions.baseline(d2)["label"] == "Proposal P-12"
    assert revisions.read(d2)["revisions"] == []


def test_create_proposal_pins_it_and_the_log_shows_what_moved(win, tmp_path):
    d = _job()
    p = tmp_path / "job.pdf"
    d.save(str(p))
    win.open_path(str(p))
    from app import proposal
    doc, view = win._view.doc, win._view
    data = dict(proposal.read(doc), number="P-7", project="Test job")
    win.create_proposal(data=data, comp={"name": "Acme"})
    win.tabs.setCurrentIndex(win.tabs.indexOf(view) if win.tabs.indexOf(
        view) >= 0 else win.tabs.count() - 2)
    assert revisions.baseline(doc)["label"] == "Proposal P-7"
    _shrink_slab(doc)
    dlg = win.revision_log(show=False)
    got = dlg.show_drift()
    assert dlg.detail.rowCount() == 1
    assert dlg.detail.item(0, 0).text() == SLAB
    assert "Since Proposal P-7" in dlg.drift_note.text()
    assert got["change"] < 0
    dlg.pin("After addendum")
    assert dlg.detail.rowCount() == 0
    assert revisions.baseline(doc)["label"] == "After addendum"
    dlg.show_detail()
    assert not dlg.drift_note.isVisible()


def test_since_proposal_on_the_web(tmp_path):
    from test_webqt import _run
    d = _job()
    revisions.pin_proposal(d, {"number": "P-3"})
    _shrink_slab(d)
    job = str(tmp_path / "job.pdf")
    d.save(job)
    got = _run("""
from app import webapi, webqt
call = lambda n, **a: json.loads(webapi.call(n, json.dumps(a)))
o = {}
s = call("dlg_open", name="revlog", path=%r)
btn = [r for r in s["rows"] if r["kind"] == "button" and r["text"] == "Since Proposal"]
s = call("dlg_set", id=btn[0]["id"], value=True)
o["labels"] = [r.get("text", "") for r in s["rows"] if r["kind"] == "label"]
tables = [r for r in s["rows"] if r["kind"] == "table"]
o["rows"] = [[c["text"] for c in r][:1] for r in tables[1]["rows"]]
print(json.dumps(o))
""" % job, tmp_path)
    assert any("Since Proposal P-3" in t for t in got["labels"]), got
    assert got["rows"] == [[SLAB]], got
