"""Dec 11 (Bluebeam gaps): takeoff on a big, marked-up set reads each
sheet's markups once and again only when that sheet changes; and the Tool
Chest gets recent tools, Apply to Selected (Bluebeam's Properties mode)
and shared tool sets that follow a file on a shared drive."""
import json
import os
import time

import pytest

fitz = pytest.importorskip("fitz")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import annotate, toolchest  # noqa: E402

op = annotate.new_op


def _job(pages=6, per=4):
    doc = fitz.open()
    for _ in range(pages):
        doc.new_page(width=600, height=400)
    annotate.apply_op(doc, op("set_scale", 0, ppu=10, unit="ft",
                              pages=list(range(pages))))
    for p in range(pages):
        for k in range(per):
            x = 40 + k * 120
            annotate.apply_op(doc, op(
                "add_polyline", p, pts=[[x, 50], [x + 100, 50]],
                measure={"type": "length", "value": 10.0, "unit": "ft",
                         "group": "Wall"}))
            annotate.apply_op(doc, op(
                "add_count", p, pt=[x, 200],
                measure={"type": "count", "value": 1, "unit": "ea",
                         "group": "Doors"}))
    return doc


def _fresh(doc):
    """What a full read without the memo gives."""
    out = []
    for pno, page in annotate.pages_of(doc):
        out.extend(annotate._takeoff_page(doc, pno, page, False, {}))
    return out


def _strip(items):
    return sorted((it["page"], it["type"], it["group"], round(it["value"], 4),
                   it.get("multiplier"), it.get("pending"), it["status"]
                   if "status" in it else None) for it in items)


# ---- takeoff memo ------------------------------------------------------------

def test_memo_matches_a_full_read_and_reads_only_changed_sheets(monkeypatch):
    doc = _job()
    first = annotate.takeoff_items(doc)
    assert len(first) == 6 * 4 * 2
    assert _strip(first) == _strip(_fresh(doc))
    reads = []
    real = annotate._takeoff_page
    monkeypatch.setattr(annotate, "_takeoff_page",
                        lambda d, pno, *a: reads.append(pno) or
                        real(d, pno, *a))
    annotate.takeoff_items(doc)
    assert reads == []                       # nothing changed: no sheet
    annotate.apply_op(doc, op("add_count", 3, pt=[500, 300],
                              measure={"type": "count", "value": 1,
                                       "unit": "ea", "group": "Doors"}))
    got = annotate.takeoff_items(doc)
    assert reads == [3]                      # only the sheet that changed
    assert _strip(got) == _strip(_fresh(doc))


def test_changes_made_outside_apply_op_are_seen():
    """A key written straight into a markup (a multiplier, a review
    status) or onto a sheet (a typical-floor multiplier) - no edit counter
    bumped - still shows in the next read."""
    doc = _job(pages=3, per=2)
    annotate.takeoff_items(doc)
    a = next(x for x in annotate.iter_annots(doc[1])
             if (x.info or {}).get("subject", "").startswith(
                 annotate.TAKEOFF + ":length"))
    doc.xref_set_key(a.xref, annotate.MULT_KEY, "3")
    annotate.set_page_multiplier(doc, 2, 4)
    got = annotate.takeoff_items(doc)
    assert _strip(got) == _strip(_fresh(doc))
    assert any(it["page"] == 1 and it.get("multiplier") == 3 for it in got)
    assert all(it.get("page_multiplier") == 4 for it in got
               if it["page"] == 2)


def test_rename_delete_and_page_delete_are_seen():
    doc = _job(pages=4, per=2)
    annotate.takeoff_items(doc)
    a = next(x for x in annotate.iter_annots(doc[0])
             if (x.info or {}).get("subject", "").startswith(
                 annotate.TAKEOFF + ":length"))
    annotate.apply_op(doc, op("set_annot", 0, xref=a.xref,
                              group="Exterior Wall"))
    got = annotate.takeoff_items(doc)
    assert any(it["group"] == "Exterior Wall" for it in got)
    b = next(x for x in annotate.iter_annots(doc[1])
             if (x.info or {}).get("subject", "").startswith(
                 annotate.TAKEOFF + ":count"))
    annotate.apply_op(doc, op("delete_annot", 1, xref=b.xref))
    doc.delete_page(3)
    got = annotate.takeoff_items(doc)
    assert _strip(got) == _strip(_fresh(doc))
    assert max(it["page"] for it in got) == 2


def test_callers_cannot_change_the_memo():
    doc = _job(pages=1, per=1)
    got = annotate.takeoff_items(doc)
    got[0]["value"] = 999
    got[0]["rect"][0] = -5
    again = annotate.takeoff_items(doc)
    assert again[0]["value"] != 999 and again[0]["rect"][0] != -5


def test_warm_up_fills_the_memo_ahead(monkeypatch):
    doc = _job(pages=5, per=2)
    annotate.warm_takeoff(doc, range(5))
    reads = []
    real = annotate._takeoff_page
    monkeypatch.setattr(annotate, "_takeoff_page",
                        lambda d, pno, *a: reads.append(pno) or
                        real(d, pno, *a))
    assert len(annotate.takeoff_items(doc)) == 20
    assert reads == []


def test_big_job_second_read_is_quick():
    """Plan-set size check, small enough for every test run: 60 sheets
    with 40 measurements each; an unchanged second read takes a fraction
    of the first."""
    doc = _job(pages=60, per=20)
    t = time.perf_counter()
    annotate.takeoff_items(doc)
    cold = time.perf_counter() - t
    t = time.perf_counter()
    annotate.takeoff_items(doc)
    warm = time.perf_counter() - t
    assert warm < cold / 3


# ---- Tool Chest --------------------------------------------------------------

@pytest.fixture
def cfg(tmp_path, monkeypatch):
    from app import settings
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(toolchest, "PATH", str(tmp_path / "cfg" / "tc.json"))
    monkeypatch.setattr(toolchest, "RECENT_PATH",
                        str(tmp_path / "cfg" / "recent.json"))
    monkeypatch.setattr(toolchest, "LINKS_PATH",
                        str(tmp_path / "cfg" / "links.json"))
    return tmp_path


WALL = {"name": "Exterior Wall", "tool": "measure_polylength",
        "color": [0.1, 0.3, 0.85], "width": 3, "subject": "Exterior Wall"}
CLOUD = {"name": "Revision Cloud", "tool": "add_cloud", "color": [0.9, 0, 0],
         "width": 2, "subject": "Revision"}


def test_recent_tools_newest_first_once_each(cfg):
    for t in (WALL, CLOUD, WALL):
        toolchest.note_recent(t)
    assert [t["name"] for t in toolchest.recent()] == ["Exterior Wall",
                                                      "Revision Cloud"]
    for k in range(12):
        toolchest.note_recent(dict(CLOUD, name=f"C{k}"))
    assert len(toolchest.recent()) == toolchest.RECENT_MAX


def test_a_tool_fits_markups_of_its_own_kind():
    assert toolchest.fits(WALL, "length")
    assert not toolchest.fits(WALL, "area")
    assert not toolchest.fits(WALL, "count")
    assert toolchest.fits({"tool": "measure_wall"}, "area")
    assert toolchest.fits(CLOUD, "plain")
    assert not toolchest.fits(CLOUD, "length")      # never renames takeoff
    assert toolchest.apply_payload(WALL, True) == {
        "color": [0.1, 0.3, 0.85], "width": 3.0, "group": "Exterior Wall"}
    assert toolchest.apply_payload(CLOUD, False)["subject"] == "Revision"


def _qstools(path, sets):
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"format": toolchest.FORMAT, "version": 1, "sets": sets},
                  f)


def test_shared_set_follows_its_file(cfg):
    shared = str(cfg / "Office Tools.qstools")
    _qstools(shared, {"Office": [WALL]})
    chest = {}
    assert toolchest.link_file(chest, shared) == ["Office"]
    assert toolchest.linked_path("Office") == os.path.abspath(shared)
    # someone else changes the shared file: it comes in on the next check
    _qstools(shared, {"Office": [WALL, CLOUD], "Office Review": [CLOUD]})
    os.utime(shared, (time.time() + 5, time.time() + 5))
    updated, problems = toolchest.sync_links(chest)
    assert updated == {"Office", "Office Review"} and not problems
    assert [t["name"] for t in chest["Office"]] == ["Exterior Wall",
                                                    "Revision Cloud"]
    # unchanged: not read again
    assert toolchest.sync_links(chest) == (set(), {})
    # changed here: written back for everyone
    chest["Office"].append(dict(CLOUD, name="Hold"))
    assert toolchest.push_link(chest, "Office") == os.path.abspath(shared)
    with open(shared, encoding="utf-8") as f:
        assert [t["name"] for t in json.load(f)["sets"]["Office"]][-1] == \
            "Hold"
    # the shared drive is offline: the sets stay as they were
    os.remove(shared)
    updated, problems = toolchest.sync_links(chest)
    assert not updated and "Office" in problems
    assert len(chest["Office"]) == 3
    assert toolchest.unlink("Office")
    assert toolchest.linked_path("Office") is None


def test_a_btx_file_cannot_be_followed(cfg, tmp_path):
    p = tmp_path / "x.btx"
    p.write_text("<x/>")
    with pytest.raises(toolchest.ToolSetError):
        toolchest.link_file({}, str(p))


def test_set_annot_adds_markups_list_values():
    doc = _job(pages=1, per=1)
    a = next(iter(annotate.iter_annots(doc[0])))
    annotate.set_fields(doc, a, {"Product": "Type X"})
    annotate.apply_op(doc, op("set_annot", 0, xref=a.xref,
                              fields={"Unit Cost": 4.5}))
    a = next(iter(annotate.iter_annots(doc[0])))
    assert annotate.fields_of(doc, a) == {"Product": "Type X",
                                          "Unit Cost": 4.5}


# ---- in the window -------------------------------------------------------------

from test_gui import win, qapp  # noqa: E402,F401


def _length(v, group, x=100):
    v.apply_marks([(v.page, "set_scale", {"ppu": 10.0, "unit": "ft"})])
    v.apply_marks([(v.page, "add_polyline", {
        "pts": [[x, 300], [x + 80, 300]], "label": group,
        "measure": {"type": "length", "value": 8.0, "unit": "ft",
                    "group": group}})])
    for a in annotate.iter_annots(v.pg):
        if (a.info or {}).get("subject", "").endswith(":" + group):
            return annotate.ref(a)
    raise AssertionError("not drawn")


def test_apply_to_selected_renames_and_restyles(win, monkeypatch, tmp_path):
    monkeypatch.setattr(toolchest, "RECENT_PATH", str(tmp_path / "r.json"))
    monkeypatch.setattr(toolchest, "LINKS_PATH", str(tmp_path / "l.json"))
    v = win._view
    r1 = _length(v, "Wall A", 100)
    r2 = _length(v, "Wall B", 300)
    v.multi = [r1, r2]
    win.chest.apply_mode.setChecked(True)
    win.chest.pick(dict(WALL, fields={"Product": "8in CMU"}))
    got = [it for it in annotate.takeoff_items(v.doc)
           if it["page"] == v.page and it["type"] == "length"]
    assert {it["group"] for it in got} == {"Exterior Wall"}
    assert all(round(it["value"], 2) == 8.0 for it in got)  # kept its size
    for a in annotate.iter_annots(v.pg):
        if (a.info or {}).get("subject", "").endswith(":Exterior Wall"):
            assert annotate.fields_of(v.doc, a).get("Product") == "8in CMU"
    win.undo()
    groups = {it["group"] for it in annotate.takeoff_items(v.doc)
              if it["page"] == v.page and it["type"] == "length"}
    assert groups == {"Wall A", "Wall B"}                  # one undo step
    assert toolchest.recent()[0]["name"] == "Exterior Wall"
    win.chest.apply_mode.setChecked(False)


def test_apply_leaves_other_kinds_alone(win, monkeypatch, tmp_path):
    monkeypatch.setattr(toolchest, "RECENT_PATH", str(tmp_path / "r.json"))
    v = win._view
    r1 = _length(v, "Wall A", 100)
    v.multi = [r1]
    area_tool = {"name": "Flooring", "tool": "measure_area",
                 "subject": "Flooring"}
    assert win.apply_chest_tool(area_tool) == 0
    assert any(it["group"] == "Wall A"
               for it in annotate.takeoff_items(v.doc))


def test_panel_finds_tools_and_shows_shared_sets(win, monkeypatch, tmp_path):
    monkeypatch.setattr(toolchest, "RECENT_PATH", str(tmp_path / "r.json"))
    monkeypatch.setattr(toolchest, "LINKS_PATH", str(tmp_path / "l.json"))
    panel = win.chest
    shared = str(tmp_path / "Shared.qstools")
    _qstools(shared, {"Office": [WALL]})
    assert panel.link_dialog(shared) == ["Office"]
    tops = [panel.tree.topLevelItem(i).text(0)
            for i in range(panel.tree.topLevelItemCount())]
    assert "Office  (shared)" in tops
    panel.filter.setText("exterior")
    names = [panel.tree.topLevelItem(i).child(j).text(0)
             for i in range(panel.tree.topLevelItemCount())
             for j in range(panel.tree.topLevelItem(i).childCount())]
    assert names and all("Exterior" in n for n in names)
    panel.filter.setText("")
    # an edit to a shared set goes back to the shared file
    i = list(panel.chest).index("Office")
    assert i >= 0
    panel.edit_tool("Office", 0, values={"name": "Ext Wall",
                                         "subject": "Exterior Wall"})
    with open(shared, encoding="utf-8") as f:
        assert json.load(f)["sets"]["Office"][0]["name"] == "Ext Wall"
    toolchest.unlink("Office")
    panel.chest.pop("Office", None)


# ---- the web version's Tool Chest (iPhone, iPad, Android, browser add-on) ----

import subprocess  # noqa: E402

TAKEOFF_JS = os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "browser_extension", "takeoff.js")


def _node(js):
    r = subprocess.run(["node", "-e", js, TAKEOFF_JS], capture_output=True,
                       text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


needs_node = pytest.mark.skipif(
    subprocess.run(["node", "--version"], capture_output=True).returncode
    != 0 if __import__("shutil").which("node") else True,
    reason="node isn't installed")


@needs_node
def test_web_default_tools_are_the_desktops():
    got = _node("const t = require(process.argv[1]);"
                "console.log(JSON.stringify(t.DEFAULT_SETS))")
    desk = {t["name"]: t for t in toolchest.DEFAULT["Takeoff"]}
    for t in got["Takeoff"]:
        d = desk[t["name"]]
        assert (t["tool"], t["color"], t["subject"]) == (
            d["tool"], d["color"], d["subject"])


@needs_node
def test_web_and_desktop_read_each_others_tool_set_files(tmp_path):
    # a file the desktop saved opens on the web, and the web's file opens
    # on the desktop, with every key kept
    desk = str(tmp_path / "Office.qstools")
    toolchest.export_sets({"Office": [dict(WALL, fields={"Product": "CMU"},
                                           unit_cost=12.5), CLOUD]},
                          ["Office"], desk)
    with open(desk, encoding="utf-8") as f:
        text = f.read()
    out = _node("const t = require(process.argv[1]);"
                f"const got = t.readSets({json.dumps(text)});"
                "console.log(JSON.stringify({got, back: t.writeSets("
                "got.sets, ['Office'])}))")
    assert out["got"]["sets"]["Office"][0]["fields"] == {"Product": "CMU"}
    web = tmp_path / "web.qstools"
    web.write_text(out["back"], encoding="utf-8")
    again = toolchest.read_sets(str(web))
    assert again["sets"]["Office"] == toolchest.read_sets(desk)["sets"][
        "Office"]


@needs_node
def test_web_apply_mode_and_colours():
    out = _node(r"""
const t = require(process.argv[1]);
const len = { page: 0, type: 'length', pts: [[0,0],[10,0]], group: 'Wall' };
const area = { page: 0, type: 'area', pts: [[0,0],[10,0],[10,10]], group: '' };
const wall = { name: 'Exterior Wall', tool: 'measure_polylength',
               color: [0.1, 0.3, 0.85], subject: 'Exterior Wall' };
const okLen = t.applyTool(wall, len), okArea = t.applyTool(wall, area);
t.state.marks = [len];
let bad = null;
try { t.readSets('{"format":"nope"}'); } catch (e) { bad = e.message; }
console.log(JSON.stringify({ okLen, okArea, len, area: area.group,
  colour: t.colorFor(len), sent: t.data().marks[0], bad,
  cleaned: t.cleanTool({ name: ' X ', tool: 'count', color: [2, 0, 0],
                         width: 3, evil: '<script>' }) }));
""")
    assert out["okLen"] and not out["okArea"]
    assert out["len"]["group"] == "Exterior Wall"
    assert out["area"] == ""
    assert out["colour"] == "rgb(26,77,217)"
    assert out["sent"]["color"] == [0.1, 0.3, 0.85]
    assert out["bad"] == "That file isn't a QuantiSheet tool set."
    assert out["cleaned"] == {"name": "X", "tool": "count", "width": 3}


def test_a_web_tools_colour_reaches_the_desktop_markup():
    from app import webmarks
    doc = fitz.open()
    doc.new_page(width=600, height=400)
    data = webmarks.clean({"v": 1, "scales": [
        {"page": 0, "ppu": 10, "unit": "ft", "all": True}], "marks": [
        {"page": 0, "type": "length", "pts": [[10, 10], [110, 10]],
         "group": "Exterior Wall", "color": [0.1, 0.3, 0.85]},
        {"page": 0, "type": "count", "pts": [[50, 50]], "group": "Doors",
         "color": [9, 0, 0]}]})
    assert data["marks"][0]["color"] == [0.1, 0.3, 0.85]
    assert "color" not in data["marks"][1]            # not a colour: left out
    marks, skipped = webmarks.build(doc, data)
    assert not skipped
    by = {k: pay for _p, k, pay in marks}
    assert by["add_line"]["color"] == [0.1, 0.3, 0.85]
    assert by["add_count"]["color"] == webmarks.color_for("count", "Doors")
