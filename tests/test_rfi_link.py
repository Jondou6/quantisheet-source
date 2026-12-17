"""The drawing's RFI log linked to the Project Center's RFI list (Dec 12).
Made-up job folders and drawings."""
import os

import fitz
import pytest

from app import annotate, rfilink, rfilog, settings
from app.pm import actions, store as pmstore


@pytest.fixture(autouse=True)
def cfg(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)
    monkeypatch.setattr(pmstore, "_OPEN", {})
    return tmp_path


def _job(tmp_path, sub="Drawings"):
    folder = tmp_path / "Job 12"
    folder.mkdir()
    st = pmstore.open_store(str(folder))
    st.save(now=True)
    d = folder / sub if sub else folder
    d.mkdir(exist_ok=True)
    path = str(d / "A-set.pdf")
    doc = fitz.open()
    for i in range(2):
        p = doc.new_page(width=1728, height=1152)
        p.insert_text((1300, 1100), f"A{i + 1}.1", fontsize=20)
    doc.save(path)
    doc.close()
    return st, path


def test_not_in_a_job_does_nothing(tmp_path):
    p = str(tmp_path / "loose.pdf")
    d = fitz.open()
    d.new_page()
    d.save(p)
    assert rfilink.store_for(p) is None
    assert rfilink.sync(fitz.open(p), p) is None


def test_a_pinned_rfi_shows_up_in_project_center(tmp_path):
    st, path = _job(tmp_path)
    st.save_record("rfi", {"subject": "Older RFI", "question": "q",
                           "to": "Architect"})          # RFI-001 there
    doc = fitz.open(path)
    it = rfilog.add_pin(doc, 1, (300, 400), title="Footing at C-4",
                        question="Depth?", assigned="Architect",
                        due="2026-12-20")
    got = rfilink.sync(doc, path)
    assert got["created"] == 1
    recs = st.find("rfi", subject="Footing at C-4")
    assert len(recs) == 1
    r = recs[0]
    assert r["question"] == "Depth?" and r["to"] == "Architect"
    assert r["due"] == "2026-12-20" and r["drawing"] == "A2.1"
    assert r["status"] == "Open" and "RFI pin" in r["location"]
    assert r["pdf_rfi"]["file"] == os.path.join("Drawings", "A-set.pdf")
    # one number everywhere: the drawing takes Project Center's
    now = rfilog.get(doc, it["id"])
    assert r["_no"] == "RFI-002" and now["number"] == "RFI-002"
    pg = doc[1]
    a = annotate.find_annots(pg, now["markup"])[0]
    assert a.info["content"].startswith("[RFI-002 · Open]")
    # again: nothing new
    got = rfilink.sync(doc, path)
    assert got["created"] == 0 and len(st.list("rfi")) == 2


def test_answered_in_project_center_comes_back_to_the_pin(tmp_path):
    st, path = _job(tmp_path)
    doc = fitz.open(path)
    it = rfilog.add_pin(doc, 0, (300, 400), title="Q1")
    rfilink.sync(doc, path)
    r = st.find("rfi", subject="Q1")[0]
    st.save_record("rfi", dict(r, answer="Use 36 in.", status="Closed",
                               answered="2026-12-14"))
    got = rfilink.sync(doc, path)
    assert got["pulled"] == 1
    now = rfilog.get(doc, it["id"])
    assert now["answer"] == "Use 36 in." and now["status"] == "Closed"
    assert now["returned"] == "2026-12-14"
    pg = doc[0]
    a = annotate.find_annots(pg, now["markup"])[0]
    assert a.info["content"].startswith(f"[{now['number']} · Closed]")
    assert rfilink.sync(doc, path)["pulled"] == 0      # settled


def test_changed_on_the_drawing_goes_to_project_center(tmp_path):
    st, path = _job(tmp_path, sub=None)        # PDF in the job folder
    doc = fitz.open(path)
    it = rfilog.add(doc, "RFI", title="From the log", sheet="A1.1",
                    question="Which?")
    rfilink.sync(doc, path)
    rfilog.update(doc, it["id"], due="2027-01-05", status="Answered",
                  answer="This one.")
    got = rfilink.sync(doc, path)
    assert got["pushed"] == 1
    r = st.find("rfi", subject="From the log")[0]
    assert r["due"] == "2027-01-05" and r["status"] == "Closed"
    assert r["answer"] == "This one."
    assert rfilink.sync(doc, path) == {"created": 0, "pushed": 0,
                                       "pulled": 0, "unlinked": 0,
                                       "removed": 0}
    # Answered on the drawing stays Answered (Project Center says Closed)
    assert rfilog.get(doc, it["id"])["status"] == "Answered"


def test_submittals_stay_on_the_drawing(tmp_path):
    st, path = _job(tmp_path)
    doc = fitz.open(path)
    rfilog.add(doc, "Submittal", title="Door hardware")
    rfilink.sync(doc, path)
    assert st.list("rfi") == []


def test_deleted_in_project_center_unlinks(tmp_path):
    st, path = _job(tmp_path)
    doc = fitz.open(path)
    it = rfilog.add_pin(doc, 0, (100, 100), title="Gone there")
    rfilink.sync(doc, path)
    st.delete("rfi", rfilog.get(doc, it["id"])["pc_id"])
    assert rfilink.sync(doc, path)["unlinked"] == 1
    now = rfilog.get(doc, it["id"])
    assert now and not now["pc_id"]


def test_deleted_on_the_drawing_takes_an_untouched_one_only(tmp_path):
    st, path = _job(tmp_path)
    doc = fitz.open(path)
    a = rfilog.add(doc, "RFI", title="Untouched")
    b = rfilog.add(doc, "RFI", title="Worked on")
    rfilink.sync(doc, path)
    rb = st.find("rfi", subject="Worked on")[0]
    st.save_record("rfi", dict(rb, reason="Clarification", to="Engineer"))
    rfilink.sync(doc, path)                   # pulled the new "to"
    rfilog.delete(doc, a["id"])
    rfilog.delete(doc, b["id"])
    got = rfilink.sync(doc, path)
    assert got["removed"] == 1
    assert st.find("rfi", subject="Untouched") == []
    left = st.find("rfi", subject="Worked on")
    assert len(left) == 1 and left[0]["pdf_rfi"]["gone"]
    assert "no longer on the drawing" in left[0]["location"]


def test_show_on_drawing(tmp_path):
    st, path = _job(tmp_path)
    doc = fitz.open(path)
    it = rfilog.add_pin(doc, 1, (300, 400), title="Where")
    rfilink.sync(doc, path)
    r = st.find("rfi", subject="Where")[0]
    shown = []
    ctx = actions.Ctx(st, mail=False,
                      show_on_drawing=lambda *a: shown.append(a))
    labels = [a[0] for a in actions.ACTIONS["rfi"] if a[2](r)]
    assert "Show on Drawing" in labels
    assert actions.run(ctx, "rfi", r, "Show on Drawing") is None
    assert shown == [(path, 1, rfilog.get(doc, it["id"])["markup"])]


# ---- the desktop ------------------------------------------------------------

@pytest.fixture
def win(tmp_path, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6.QtWidgets")
    from PySide6.QtWidgets import QApplication, QMessageBox
    app = QApplication.instance() or QApplication([])
    for name in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: 0))
    monkeypatch.setattr(QMessageBox, "exec", lambda self: 0)
    monkeypatch.setenv("QUANTISHEET_SMOKE", "1")
    from app.main_window import MainWindow
    w = MainWindow()
    w.resize(1300, 900)
    yield w, app
    for v in w._all_views():
        v.dirty = False
    w.close()
    w.deleteLater()
    app.processEvents()


def test_desktop_new_rfi_here_reaches_project_center(win, tmp_path,
                                                     monkeypatch):
    from app import rfi_ui
    w, app = win
    st, path = _job(tmp_path)
    monkeypatch.setattr(rfi_ui.RfiDialog, "exec", lambda self: 1)
    assert w.open_path(path)
    app.processEvents()
    it = w.new_rfi_at(fitz.Point(300, 400))
    recs = st.list("rfi")
    assert len(recs) == 1 and recs[0]["_no"] == it["number"] == "RFI-001"
    # closed in Project Center: the open drawing follows
    st.save_record("rfi", dict(recs[0], status="Closed", answer="OK"))
    app.processEvents()
    app.processEvents()
    now = rfilog.get(w._view.doc, it["id"])
    assert now["status"] == "Closed" and now["answer"] == "OK"
    # Undo New RFI Here: the untouched-in-Project-Center rule keeps it
    # (it was answered there); a fresh one undone leaves the list
    it2 = w.new_rfi_at(fitz.Point(600, 500))
    assert len(st.list("rfi")) == 2
    w.undo()
    assert [r["_no"] for r in st.list("rfi")] == [recs[0]["_no"]]
    assert it2["number"] not in [x["number"]
                                 for x in rfilog.items(w._view.doc)]
