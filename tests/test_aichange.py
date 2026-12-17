"""The AI changes the job from a typed request (Dec 10, 2026): the engine
(app/aichange.py), the AI connection's change tools (app/mcp_server.py
with --allow-changes) and the two windows (app/aichange_ui.py). Every
"AI" here is a pretend one: a fixed reply, no model is called."""
import json
import os

import pytest

fitz = pytest.importorskip("fitz")

from app import aichange as ac, annotate, mcp_server  # noqa: E402


def _job(path, pages=3):
    d = fitz.open()
    for i in range(pages):
        p = d.new_page(width=792, height=612)
        p.insert_text((100, 100), f"ROOM 10{i} BEDROOM", fontsize=12)
        p.insert_text((100, 300), "VERIFY IN FIELD", fontsize=10)
        p.insert_text((400, 300), "VERIFY IN FIELD", fontsize=10)
        p.insert_text((560, 560), f"A-10{i} FLOOR PLAN LEVEL {i}",
                      fontsize=10)
        p.insert_text((560, 580), 'SCALE: 1/4" = 1\'-0"', fontsize=8)
    a = d[0].add_rect_annot(fitz.Rect(300, 400, 380, 460))
    a.set_info(subject="Cloud+", content="Roger's note", title="Roger")
    a.update()
    d.save(str(path))
    d.close()
    return str(path)


@pytest.fixture
def home(tmp_path, monkeypatch):
    from app import settings
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "home"))
    return tmp_path


SQUARE = [[100, 100], [300, 100], [300, 250], [100, 250]]


# ---- the engine ------------------------------------------------------------------

def test_resolve_says_what_and_why_not(tmp_path):
    d = fitz.open(_job(tmp_path / "a.pdf"))
    items = ac.resolve(d, [
        {"do": "add_note", "page": 1, "text": "Check", "at_text": "ROOM 100"},
        {"do": "add_shape", "page": 2, "shape": "cloud",
         "around_text": "VERIFY IN FIELD", "all": True, "comment": "RFI"},
        {"do": "add_text", "page": 9, "text": "x", "at": [1, 1]},
        {"do": "add_measurement", "page": 3, "type": "area",
         "points": SQUARE},
        {"do": "add_shape", "page": 1, "shape": "highlight",
         "around_text": "not there"},
        {"do": "add_note", "page": 1, "text": "x", "at": [5000, 5]},
        {"do": "format_disk"}, "junk",
        {"do": "set_scale", "pages": [1], "scale": "about so big"},
    ], "AI (Assistant)")
    ok = [it["ok"] for it in items]
    assert ok == [True, True, False, False, False, False, False, False,
                  False]
    assert items[0]["text"] == "Add a note on page 1: “Check”"
    assert items[1]["text"].startswith("Draw 2 clouds on page 2")
    assert len(items[1]["marks"]) == 2
    assert "no page 9" in items[2]["error"]
    assert "no scale" in items[3]["error"]
    assert "isn't on page 1" in items[4]["error"]
    assert "off the page" in items[5]["error"]
    assert "isn't something the AI can do" in items[6]["error"]
    assert "isn't a scale" in items[8]["error"]
    assert not list(d[0].annots(types=[fitz.PDF_ANNOT_TEXT]))   # unchanged


def test_too_many_changes_refused(tmp_path):
    d = fitz.open(_job(tmp_path / "a.pdf"))
    with pytest.raises(ac.ChangeError, match="200"):
        ac.resolve(d, [{"do": "add_note"}] * 201)


def test_apply_save_reopen_undo(tmp_path, home):
    path = _job(tmp_path / "a.pdf")
    d = fitz.open(path)
    step1 = ac.apply(d, ac.resolve(d, [
        {"do": "add_note", "page": 1, "text": "Check", "at_text": "ROOM 100"},
        {"do": "set_scale", "pages": [1, 2], "scale": '1/4" = 1\'-0"'},
        {"do": "name_sheets", "sheets": [
            {"page": 1, "number": "A-100", "name": "FLOOR PLAN LEVEL 0"},
            {"page": 2, "number": "A-101", "name": "FLOOR PLAN LEVEL 1"}]},
    ], "AI (Assistant)"), "set it up", "AI (Assistant)")
    assert len(step1["changes"]) == 3 and not step1["failed"]
    assert d.get_toc() == [[1, "A-100 - FLOOR PLAN LEVEL 0", 1],
                           [1, "A-101 - FLOOR PLAN LEVEL 1", 2]]
    assert d[0].get_label() == "A-100 - FLOOR PLAN LEVEL 0"
    assert d[2].get_label() == "3"                    # the rest keep theirs
    assert annotate.read_scales(d)[0]["ppu"] == pytest.approx(18.0)
    d.saveIncr()

    ms = ac.markups(d)
    roger = next(m for m in ms if m["author"] == "Roger")
    note = next(m for m in ms if m["author"] == "AI (Assistant)")
    step2 = ac.apply(d, ac.resolve(d, [
        {"do": "add_measurement", "page": 1, "type": "area",
         "points": SQUARE, "subject": "Carpet"},
        {"do": "add_measurement", "page": 1, "type": "length",
         "points": [[100, 100], [300, 100]], "subject": "Wall"},
        {"do": "add_measurement", "page": 1, "type": "count",
         "points": [[100, 350], [200, 350]], "subject": "Door"},
        {"do": "edit_markup", "id": roger["id"], "comment": "Changed",
         "status": "Completed", "color": "blue"},
        {"do": "delete_markup", "id": note["id"]},
    ], "AI"), "measure", "AI")
    assert len(step2["changes"]) == 5
    d.saveIncr()
    d.close()

    d = fitz.open(path)
    took = annotate.takeoff_items(d)
    assert sorted(t["type"] for t in took) == ["area", "count", "count",
                                               "length"]
    # 200 x 150 pt at 18 pt/ft
    area = next(t for t in took if t["type"] == "area")
    assert area["value"] == pytest.approx(200 * 150 / 18 ** 2, abs=1e-3)
    assert all(t.get("pending") for t in took)        # wait for a person
    assert annotate.totals_items(d) == []             # so: in no total
    ms = ac.markups(d)
    assert not any(m["id"] == note["id"] for m in ms)
    r = next(m for m in ms if m["author"] == "Roger")
    assert (r["comment"], r["status"]) == ("Changed", "Completed")

    # undo the second step: the measurements go, the note is back, Roger's
    # cloud reads as it did
    res = ac.undo(d, json.loads(json.dumps(step2)))
    assert res == {"undone": True, "partly": False, "notes": []}
    assert annotate.takeoff_items(d) == []
    ms = ac.markups(d)
    assert any(m["id"] == note["id"] for m in ms)
    r = next(m for m in ms if m["author"] == "Roger")
    assert (r["comment"], r["status"]) == ("Roger's note", "")
    res = ac.undo(d, json.loads(json.dumps(step1)))
    assert res["undone"]
    assert d.get_toc() == [] and annotate.read_scales(d) == {}
    assert [m["author"] for m in ac.markups(d)] == ["Roger"]


def test_undo_after_the_page_moved_on(tmp_path):
    """A person marks the page up after the AI: undo still takes the AI's
    own markups out (by tag) and leaves the person's; what the AI edited
    stays, and the result says so."""
    path = _job(tmp_path / "a.pdf")
    d = fitz.open(path)
    roger = ac.markups(d)[0]
    step = ac.apply(d, ac.resolve(d, [
        {"do": "add_note", "page": 1, "text": "AI note", "at": [50, 50]},
        {"do": "edit_markup", "id": roger["id"], "comment": "AI was here"},
    ]), "x")
    annotate.apply_op(d, annotate.new_op("add_note", 0, pt=[400, 80],
                                         text="mine", author="Jon"))
    res = ac.undo(d, json.loads(json.dumps(step)))
    assert res["partly"] and not res["undone"]
    assert "Page 1" in res["notes"][0]
    got = {(m["author"], m["comment"]) for m in ac.markups(d)}
    assert got == {("Roger", "AI was here"), ("Jon", "mine")}


def test_ai_cannot_accept_its_own_measurement(tmp_path):
    d = fitz.open(_job(tmp_path / "a.pdf"))
    ac.apply(d, ac.resolve(d, [
        {"do": "set_scale", "pages": [1], "scale": '1/8" = 1\'-0"'}]))
    ac.apply(d, ac.resolve(d, [{"do": "add_measurement", "page": 1,
                                "type": "area", "points": SQUARE}]))
    m = next(m for m in ac.markups(d) if m.get("takeoff"))
    it = ac.resolve(d, [{"do": "edit_markup", "id": m["id"],
                         "status": "Accepted"}])[0]
    assert not it["ok"] and "by a person" in it["error"]


def test_rotated_page_places_on_the_words(tmp_path):
    d = fitz.open()
    p = d.new_page(width=792, height=612)
    p.insert_text((100, 100), "ROOM 100")
    p.set_rotation(90)
    step = ac.apply(d, ac.resolve(d, [
        {"do": "add_shape", "page": 1, "shape": "rectangle",
         "around_text": "ROOM 100"}]))
    assert step["changes"]
    seen = d[0].search_for("ROOM 100")[0]
    box = fitz.Rect(ac.markups(d)[0]["rect"])
    assert box.contains(seen)


def test_parse_plan_and_prompt(tmp_path):
    d = fitz.open(_job(tmp_path / "a.pdf"))
    pr = ac.plan_prompt(d, "cloud the verify notes", 0)
    assert "cloud the verify notes" in pr and "VERIFY IN FIELD" in pr
    assert "A-102 FLOOR PLAN LEVEL 2" in pr           # other pages' titles
    assert '"do":"add_shape"' in pr
    say, acts = ac.parse_plan('```json\n{"say": "ok", "actions": '
                              '[{"do": "add_note"}]}\n```')
    assert say == "ok" and acts == [{"do": "add_note"}]
    assert ac.parse_plan('Sure! {"say":"x","actions":[]} done')[1] == []
    with pytest.raises(ac.ChangeError):
        ac.parse_plan("I can't do that")
    with pytest.raises(ac.ChangeError):
        ac.plan_prompt(d, "  ", 0)


def test_log_keeps_steps_per_pdf(tmp_path, home):
    path = _job(tmp_path / "a.pdf")
    d = fitz.open(path)
    key = ac.doc_key(d, path)
    for i in range(3):
        step = ac.apply(d, ac.resolve(d, [
            {"do": "add_note", "page": 1, "text": f"n{i}", "at": [50, 50]}]),
            f"req {i}", "AI (Assistant)")
        ac.record_step(key, step, "a.pdf")
    steps = ac.read_log(key)
    assert [s["request"] for s in steps] == ["req 0", "req 1", "req 2"]
    ac.mark_undone(key, steps[1]["id"])
    steps = ac.read_log(key)
    assert steps[1]["undone"] and "pages" not in steps[1]
    assert set(ac.public_step(steps[0])) <= {
        "id", "at", "by", "request", "changes", "undone"}
    other = fitz.open(_job(tmp_path / "b.pdf", pages=1))
    assert ac.read_log(ac.doc_key(other, str(tmp_path / "b.pdf"))) == []


# ---- the AI connection -------------------------------------------------------------

def _call(server, name, **args):
    r = server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                       "params": {"name": name, "arguments": args}})
    res = r["result"]
    return res.get("structuredContent"), res["isError"], \
        res["content"][0]["text"]


def test_server_reads_only_unless_allowed(tmp_path, home):
    path = _job(tmp_path / "a.pdf")
    s = mcp_server.Server([str(tmp_path)])
    names = {t["name"] for t in s.tools}
    assert not names & {"make_changes", "undo_change", "list_changes"}
    out, err, text = _call(s, "make_changes", path=path, changes=[
        {"do": "add_note", "page": 1, "text": "x", "at": [5, 5]}])
    assert err and "No tool named" in text
    init = s.handle({"jsonrpc": "2.0", "id": 0, "method": "initialize",
                     "params": {}})
    assert "Nothing is changed" in init["result"]["instructions"]
    out, err, _ = _call(s, "find_text", path=path, query="ROOM 101")
    assert not err and out["hits"][0]["page"] == 2
    out, err, _ = _call(s, "page_lines", path=path, page=1)
    assert not err and any(ln[4] == "ROOM 100 BEDROOM" for ln in out["lines"])
    out, err, _ = _call(s, "list_markups", path=path)
    assert out["markups"][0]["id"].startswith("1:")


def test_server_changes_lists_and_undoes(tmp_path, home):
    path = _job(tmp_path / "a.pdf")
    before = open(path, "rb").read()
    s = mcp_server.Server([str(tmp_path)], allow_changes=True)
    s.handle({"jsonrpc": "2.0", "id": 0, "method": "initialize",
              "params": {"clientInfo": {"name": "assistant-ai"}}})
    changes = [
        {"do": "add_shape", "page": 1, "shape": "cloud",
         "around_text": "VERIFY IN FIELD", "all": True, "comment": "RFI"},
        {"do": "add_note", "page": 7, "text": "x", "at": [5, 5]}]
    out, err, _ = _call(s, "make_changes", path=path, changes=changes,
                        preview=True)
    assert not err and out["changed"] is False
    assert len(out["would_do"]) == 1 and out["cant"][0]["change"] == 2
    assert open(path, "rb").read() == before          # a preview: untouched

    out, err, _ = _call(s, "make_changes", path=path, changes=changes,
                        request="cloud the verify notes")
    assert not err and out["changed"] and out["cant"][0]["change"] == 2
    d = fitz.open(path)
    mine = [m for m in ac.markups(d) if m["author"] == "AI (Assistant)"]
    assert len(mine) == 2 and {m["comment"] for m in mine} == {"RFI"}
    d.close()
    assert open(path, "rb").read().startswith(before)  # added at the end

    out, err, _ = _call(s, "list_changes", path=path)
    assert out["changes"][0]["request"] == "cloud the verify notes"
    assert out["changes"][0]["by"] == "AI (Assistant)"
    assert "pages" not in out["changes"][0]            # no undo data to AI

    out, err, _ = _call(s, "undo_change", path=path)
    assert not err and out["undone"] and not out["partly"]
    d = fitz.open(path)
    assert [m["author"] for m in ac.markups(d)] == ["Roger"]
    d.close()
    out, err, text = _call(s, "undo_change", path=path)
    assert err and "no AI change to undo" in text
    out, _, _ = _call(s, "list_changes", path=path)
    assert out["changes"][0]["undone"] is True


def test_server_leaves_a_pdf_open_in_quantisheet_alone(tmp_path, home,
                                                       monkeypatch):
    from app import jobsafe
    path = _job(tmp_path / "a.pdf")
    before = open(path, "rb").read()
    monkeypatch.setattr(jobsafe, "who_has",
                        lambda p: {"user": "jon", "you": True})
    s = mcp_server.Server([], allow_changes=True)
    out, err, text = _call(s, "make_changes", path=path, changes=[
        {"do": "add_note", "page": 1, "text": "x", "at": [5, 5]}])
    assert err and "open in QuantiSheet" in text
    assert open(path, "rb").read() == before


def test_open_list_is_seen_by_another_program(tmp_path, home, monkeypatch):
    path = _job(tmp_path / "a.pdf")
    ac.note_open([path])
    assert not ac.open_in_app(path)                   # our own list
    monkeypatch.setattr(os, "getpid", lambda: 999_999_1)   # "the server"
    from app import jobsafe
    monkeypatch.setattr(jobsafe, "_alive", lambda pid: True)
    assert ac.open_in_app(path)
    assert not ac.open_in_app(str(tmp_path / "b.pdf"))
    s = mcp_server.Server([], allow_changes=True)
    _, err, text = _call(s, "make_changes", path=path, changes=[
        {"do": "add_note", "page": 1, "text": "x", "at": [5, 5]}])
    assert err and "open in QuantiSheet" in text
    monkeypatch.setattr(jobsafe, "_alive", lambda pid: False)   # it closed
    assert not ac.open_in_app(path)
    assert os.listdir(str(home / "home" / ac.OPEN_DIR)) == []


def test_server_keeps_to_its_folders_and_types(tmp_path, home):
    inside = tmp_path / "jobs"
    inside.mkdir()
    out_path = _job(tmp_path / "outside.pdf")
    s = mcp_server.Server([str(inside)], allow_changes=True)
    _, err, text = _call(s, "make_changes", path=out_path, changes=[
        {"do": "add_note", "page": 1, "text": "x", "at": [5, 5]}])
    assert err and "outside the folders" in text
    path = _job(inside / "a.pdf")
    _, err, text = _call(s, "make_changes", path=path, changes="all of it")
    assert err and "must be a list" in text
    _, err, text = _call(s, "make_changes", path=path, changes=[],
                         preview="yes")
    assert err and "true or false" in text


def test_cli_switch(tmp_path):
    import subprocess
    import sys
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    msgs = [{"jsonrpc": "2.0", "id": 1, "method": "initialize",
             "params": {"protocolVersion": "2025-06-18"}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}]
    data = "".join(json.dumps(m) + "\n" for m in msgs).encode()
    for flags, want in (([], False), (["--allow-changes"], True)):
        p = subprocess.run([sys.executable, os.path.join(
            root, "quantisheet.py"), "mcp", "--folder", str(tmp_path)]
            + flags, input=data, capture_output=True, timeout=120, cwd=root)
        lines = [json.loads(x) for x in p.stdout.splitlines() if x.strip()]
        names = {t["name"] for t in lines[1]["result"]["tools"]}
        assert ("make_changes" in names) is want, p.stderr[-400:]


# ---- the windows -------------------------------------------------------------------

@pytest.fixture
def win(tmp_path, monkeypatch):
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QMessageBox
    qapp = QApplication.instance() or QApplication([])
    from app import settings
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)
    for name in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, name,
                            staticmethod(lambda *a, **k: 0))
    from app.main_window import MainWindow
    w = MainWindow()
    w.resize(1200, 900)
    yield w
    if w._view is not None:
        w._view.dirty = False
    w.close()
    w.deleteLater()
    qapp.processEvents()


PLAN = json.dumps({"say": "I'll cloud both notes and add a reminder.",
                   "actions": [
    {"do": "add_shape", "page": 1, "shape": "cloud",
     "around_text": "VERIFY IN FIELD", "all": True, "comment": "RFI"},
    {"do": "add_note", "page": 1, "text": "Ask the architect",
     "at_text": "ROOM 100"},
    {"do": "add_note", "page": 44, "text": "x", "at": [1, 1]}]})


def test_window_plan_tick_make_undo(win, tmp_path):
    w = win
    path = _job(tmp_path / "a.pdf")
    w.open_path(path)
    v = w._view
    assert w.command("Ask AI to Make Changes…") is not None
    assert w.command("AI Changes (See and Undo)…") is not None
    seen = {}

    def pretend_ai(prompt):
        seen["prompt"] = prompt
        return PLAN

    dlg = w.ai_make_changes(show=False, planner=pretend_ai, wait=True)
    assert "Nothing leaves this PC" in dlg.privacy.text()
    items = dlg.plan("cloud the verify notes")
    assert "cloud the verify notes" in seen["prompt"]
    assert [it["ok"] for it in items] == [True, True, False]
    assert dlg.go_btn.isEnabled()
    assert len(ac.markups(v.doc)) == 1                # nothing changed yet
    from PySide6.QtCore import Qt
    dlg.list.item(1).setCheckState(Qt.Unchecked)      # not the note
    step = dlg.make()
    assert step and len(step["changes"]) == 1
    ms = ac.markups(v.doc)
    assert len(ms) == 3
    assert {m["author"] for m in ms} == {"Roger", "AI (Local AI)"}
    assert v.history.undo_label() == "AI Changes (2 items)"
    w.undo()                                          # Edit > Undo
    assert len(ac.markups(v.doc)) == 1
    w.redo()
    assert len(ac.markups(v.doc)) == 3

    w._ai_open_tick()                                 # the open list
    from app import settings
    rec = json.load(open(os.path.join(settings.DIR, ac.OPEN_DIR,
                                      f"{os.getpid()}.json")))
    assert rec["paths"] == [os.path.normcase(os.path.realpath(path))]

    log = w.ai_changes(show=False)
    assert len(log.steps) == 1 and log.undo_btn.isEnabled()
    assert "cloud the verify notes" in log.list.item(0).text()
    res = log.undo(confirm=False)
    assert res["undone"]
    assert [m["author"] for m in ac.markups(v.doc)] == ["Roger"]
    assert log.steps[0]["undone"] and not log.undo_btn.isEnabled()
    w.undo()                                          # the undo is undoable
    assert len(ac.markups(v.doc)) == 3
    v.dirty = False


def test_window_names_sheets_and_says_when_ai_is_silent(win, tmp_path):
    w = win
    w.open_path(_job(tmp_path / "a.pdf"))
    v = w._view
    plan = json.dumps({"say": "", "actions": [
        {"do": "name_sheets", "sheets": [
            {"page": i + 1, "number": f"A-10{i}",
             "name": f"FLOOR PLAN LEVEL {i}"} for i in range(3)]}]})
    dlg = w.ai_make_changes(show=False, planner=lambda p: plan, wait=True)
    dlg.plan("name the sheets")
    assert dlg.make()
    assert [t[1] for t in v.doc.get_toc()] == [
        f"A-10{i} - FLOOR PLAN LEVEL {i}" for i in range(3)]
    w.undo()
    assert v.doc.get_toc() == []

    def broken(prompt):
        raise RuntimeError("The local AI isn't running on this PC.")
    dlg = w.ai_make_changes(show=False, planner=broken, wait=True)
    assert dlg.plan("anything") is None
    assert "isn't running" in dlg.say.text()
    dlg = w.ai_make_changes(show=False, planner=lambda p: "no idea",
                            wait=True)
    assert dlg.plan("anything") is None
    assert "wasn't a list of changes" in dlg.say.text()
    v.dirty = False
