"""AI Takeoff as a queue of jobs with tickets and stop rules (gaps 41,
37; Dec 30)."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import ai_queue as aq, aitakeoff as ait  # noqa: E402
from test_gui import win, qapp  # noqa: E402,F401
from test_ai_features import _set  # noqa: E402


@pytest.fixture(scope="module")
def made():
    d, _truth = _set()
    return d, ait.plan_set(d)


def test_tickets_name_sheets_rules_checker_and_stop_rules(made):
    _d, rows = made
    cfg = aq.default_cfg()
    t = aq.ticket("plumbing", rows, cfg)
    assert t["sheets"] == ["P-101"]
    assert "Pipe runs" in t["rules"]
    assert t["limit"] == 15 and t["stop_missing"]
    assert "P-101" in aq.ticket_text(t) and "15% off" in aq.ticket_text(t)
    assert aq.ticket("rooms", rows, cfg)["sheets"] == ["A-101"]
    assert aq.ticket("site", rows, cfg)["sheets"] == ["C-201"]
    assert aq.ticket("electrical", rows, cfg)["sheets"] == []
    assert aq.picked(cfg)[-1] == aq.REVIEW


def test_job_rows_keep_only_the_jobs_sheets(made):
    _d, rows = made
    jr = {r["number"]: r["engines"] for r in aq.job_rows("plumbing", rows)}
    assert set(jr["P-101"]) == {"pipes", "devices"}
    assert jr["A-101"] == [] and jr["C-201"] == []


def test_stop_rules():
    t = {"job": "electrical", "title": "Electrical", "sheets": [],
         "stop_missing": True, "limit": 15.0}
    s = aq.missing(t)
    assert s["kind"] == "missing" and s["ask"] and "missing drawings" in \
        s["why"]
    t = dict(t, job="rooms", title="Rooms and finishes", sheets=["A-101"])
    assert aq.missing(t) is None
    res = {"checks": [{"name": "Interior wall length", "a": 100, "b": 140,
                       "unit": "LF", "off": -0.286, "ok": False,
                       "a_from": "tags", "b_from": "rooms"},
                      {"name": "Ceiling area", "a": 98, "b": 100,
                       "unit": "SF", "off": -0.02, "ok": True}],
           "scale_grades": {"A-101": {"grade": "F", "why": "doors 6'-0\""}}}
    got = aq.after(t, res)
    assert len(got) == 2
    assert "29% off" in got[0]["why"] and "15% limit" in got[0]["why"]
    assert "scale check failed" in got[1]["why"]
    assert aq.after(dict(t, limit=30.0), res)[0]["why"].startswith(
        "Rooms and finishes: A-101")


def test_settings_round_trip(tmp_path, monkeypatch):
    from app import settings
    monkeypatch.setattr(settings, "DIR", str(tmp_path))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)
    cfg = aq.default_cfg()
    cfg["hvac"]["on"] = False
    cfg["rooms"]["limit"] = 10
    aq.save(cfg)
    got = aq.load()
    assert not got["hvac"]["on"] and got["rooms"]["limit"] == 10
    assert got[aq.REVIEW]["on"]
    with pytest.raises(ValueError):
        aq.save({"rooms": {"limit": 0}})


def test_the_window_runs_the_queue_job_by_job(win, qapp, made, tmp_path,
                                               monkeypatch):
    d, _rows = made
    path = str(tmp_path / "set.pdf")
    d.save(path)
    win.open_path(path)
    dlg = win.ai_takeoff(show=False)
    dlg.read()
    assert dlg.queue_btn.isEnabled()
    asked = []
    dlg.queue_ask = lambda s: asked.append(s) or (
        "skip" if s["kind"] == "missing" else "continue")
    cfg = aq.default_cfg()
    for k in ("walls", "doors", "hvac", "structure", "envelope"):
        cfg[k]["on"] = False
    q = dlg.run_queue(cfg, wait=True)
    assert q["ended"] == "done"
    titles = [x["ticket"]["title"] for x in q["done"]]
    assert titles == ["Rooms and finishes", "Plumbing", "Electrical",
                      "Site and civil", "Review takeoff"]
    elec = q["done"][2]
    assert elec.get("skipped") and asked[0]["job"] == "electrical"
    assert q["done"][0]["added"] > 0 and q["done"][1]["added"] > 0
    text = dlg.summary.toPlainText()
    assert "== Rooms and finishes ==" in text and "AI job queue:" in text
    assert "Electrical: skipped" in text
    assert dlg.two_pass is not None                # the review ran


def test_stop_the_queue_when_asked(win, qapp, made, tmp_path):
    d, _rows = made
    path = str(tmp_path / "set2.pdf")
    d.save(path)
    win.open_path(path)
    dlg = win.ai_takeoff(show=False)
    dlg.read()
    dlg.queue_ask = lambda s: "stop"
    cfg = aq.default_cfg()
    for k in aq.ids():
        if k not in ("electrical", aq.REVIEW):
            cfg[k]["on"] = False
    q = dlg.run_queue(cfg, wait=True)
    assert q["ended"].startswith("Electrical: the set has no sheets")
    assert "The queue stopped" in dlg.summary.toPlainText()


def test_the_queue_in_the_apps(tmp_path):
    from test_web_auto import Job
    j = Job(tmp_path, scale=False)
    j.call("auto_ai_read")
    got = j.call("auto_ai_jobs", pages=[0, 1, 2, 3],
                 cfg={"rooms": {"limit": 20, "on": True}})
    jobs = {x["id"]: x for x in got["jobs"]}
    assert list(jobs)[-1] == "review"
    assert jobs["rooms"]["limit"] == 20 and jobs["rooms"]["sheets"]
    assert "20% off" in jobs["rooms"]["text"]
    assert jobs["structure"]["missing"]["kind"] == "missing"
    before = len(j.items())
    run = j.write("auto_ai_run", pages=[0, 1, 2, 3], job="rooms", limit=20)
    assert run["added"] > 0 and isinstance(run["stops"], list)
    groups = {i[2] for i in j.items()}
    assert "OFFICE" in groups and '2" CW' not in groups   # rooms only
    assert len(j.items()) > before
    assert "Unknown AI job" in j.fails("auto_ai_run", out=j.out,
                                       pages=[0], job="nope")


def test_queue_window_shows_tickets_and_reads_back(win, made):
    from app.takeoff_ask_ui import QueueDialog
    _d, rows = made
    cfg = aq.default_cfg()
    cfg["hvac"]["on"] = False
    dlg = QueueDialog(win, rows, cfg)
    assert dlg.table.rowCount() == len(aq.JOBS)
    assert not dlg.boxes["hvac"].isChecked()
    assert not dlg.boxes[aq.REVIEW].isEnabled()
    dlg.lims["rooms"].setValue(12)
    dlg.miss["site"].setChecked(False)
    got = dlg.cfg()
    assert got["rooms"]["limit"] == 12 and not got["site"]["stop_missing"]
    assert not got["hvac"]["on"] and got[aq.REVIEW]["on"]
    dlg.table.setCurrentCell(3, 1)
    assert "Plumbing: P-101" in dlg.ticket.text()
    dlg.close()
