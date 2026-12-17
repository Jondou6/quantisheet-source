"""The assembly builder (Dec 11, Jon: "yes" to closing the
the template program gap): starter trade packs for drywall, framing, concrete and
flooring; the Parts Library (add parts instead of typing them, with the
properties their formulas need); the formula helper; and importing
takeoff templates and parts. All data here is made up."""
import io
import json
import os
import zipfile

import pytest

from app import assemblies, parts_library, tmpl_import as P, trade_packs
from test_gui import qapp                                   # noqa: F401


@pytest.fixture(autouse=True)
def _own_library(tmp_path, monkeypatch):
    """Each test its own assembly library and parts library."""
    monkeypatch.setattr(assemblies, "LIBRARY_PATH",
                        str(tmp_path / "assemblies.json"))
    monkeypatch.setattr(parts_library, "PATH", str(tmp_path / "parts.json"))


# ---- formulas ------------------------------------------------------------------

def test_conditions_with_and_or_not_and_new_functions():
    n = {"height": 12.0, "spacing": 16.0}
    assert assemblies.evaluate("1 if height > 10 and spacing == 16 else 0",
                               n) == 1
    assert assemblies.evaluate("1 if height < 10 or not spacing else 0",
                               n) == 0
    assert assemblies.evaluate("sqr(3) + hypot(3, 4) + trunc(2.7)", n) == 16


# ---- trade packs ---------------------------------------------------------------

SAMPLE = {"length": {"length": 100, "segments": 1},
          "area": {"area": 1000, "perimeter": 130},
          "count": {"count": 4}}


def test_every_pack_assembly_works_out_with_sensible_numbers():
    assert set(trade_packs.PACKS) == {"Drywall", "Framing", "Concrete",
                                      "Flooring"}
    for pack, items in trade_packs.PACKS.items():
        assert len(items) >= 4, pack
        for a in items:
            parts = assemblies.compute(a, SAMPLE[a["measure"]])
            assert parts and all(p["qty"] >= 0 for p in parts), a["name"]
            assert any(p["qty"] > 0 for p in parts), a["name"]
            assert a["trade"] == pack and a.get("csi")


def _q(a, meas, **props):
    a = dict(a, props={**a["props"], **props})
    return {p["name"]: p["qty"] for p in assemblies.compute(a, meas)}


def test_stud_spacing_mud_by_finish_level_and_rebar_by_spacing():
    wood = trade_packs.FRAMING[0]
    at16 = _q(wood, SAMPLE["length"])["Studs 2x4 (precut to height)"]
    at24 = _q(wood, SAMPLE["length"], Spacing=24)[
        "Studs 2x4 (precut to height)"]
    assert at16 == 79 and at24 == 54            # 75+1+1+2 / 50+1+1+2
    assert _q(wood, SAMPLE["length"], Height=12)["Fire Blocking 2x4"] > 0
    board = trade_packs.DRYWALL[0]
    mud4 = _q(board, SAMPLE["length"])["Joint Compound (4.5 gal pail)"]
    mud5 = _q(board, SAMPLE["length"], **{"Finish Level": 5})[
        "Joint Compound (4.5 gal pail)"]
    assert mud5 > mud4 == 5                     # 2000 sf x 0.138 / 61.7
    slab = trade_packs.CONCRETE[0]
    mesh = _q(slab, SAMPLE["area"])
    bars = _q(slab, SAMPLE["area"], **{"Rebar Spacing": 12})
    assert mesh["Welded Wire Mesh 6x6 W2.9"] == 1100 and \
        mesh["Rebar #4 (both ways)"] == 0
    assert bars["Welded Wire Mesh 6x6 W2.9"] == 0 and \
        bars["Rebar #4 (both ways)"] == pytest.approx(2200)
    lvp = trade_packs.FLOORING[2]
    assert _q(lvp, SAMPLE["area"], Diagonal=1)["LVP Boxes"] > \
        _q(lvp, SAMPLE["area"])["LVP Boxes"]


def test_installing_a_pack_keeps_an_assembly_you_changed():
    added, kept = trade_packs.install(["Concrete"])
    assert added == len(trade_packs.CONCRETE) and kept == 0
    lib = assemblies.library()
    assert all(a["name"] in lib for a in trade_packs.CONCRETE)
    mine = dict(lib[trade_packs.CONCRETE[0]["name"]])
    mine["props"] = {**mine["props"], "Thickness": 6}
    assemblies.save_to_library(mine)
    added, kept = trade_packs.install(["Concrete"])
    assert kept == 1 and added == len(trade_packs.CONCRETE) - 1
    assert assemblies.library()[mine["name"]]["props"]["Thickness"] == 6
    trade_packs.install(["Concrete"], replace=True)
    assert assemblies.library()[mine["name"]]["props"]["Thickness"] == 4
    assert trade_packs.installed()["Concrete"] == len(trade_packs.CONCRETE)


# ---- parts library -------------------------------------------------------------

def test_a_library_part_brings_the_properties_its_formula_needs():
    lib = parts_library.parts()
    sheets = [p for p in lib.values() if p["name"] == "Drywall Sheets"][0]
    hit = parts_library.search("rebar chairs")
    assert hit and hit[0]["name"] == "Rebar Chairs"
    line, new = parts_library.add_to({"Height": 9, "Waste": 5}, sheets)
    assert "Waste" not in new and line["qty"] == sheets["qty"]
    assert line["fv"] == 2
    slab = trade_packs.CONCRETE[0]
    entry = parts_library.from_assembly(slab, slab["parts"][4])
    assert entry["needs"] == {"Rebar Spacing": 0}
    line, new = parts_library.add_to({}, entry)
    assert new == {"Rebar Spacing": 0}


def test_your_own_parts_are_saved_and_win_over_built_in_ones():
    p = {"name": "Made-up Anchor", "unit": "ea", "qty": "ceil(Length/4)",
         "cost": 1.25, "labor": 0.02, "needs": {}}
    parts_library.save(p)
    got = parts_library.parts()["Made-up Anchor"]
    assert got["mine"] and got["cost"] == 1.25
    parts_library.save({**p, "cost": 1.5})
    assert parts_library.parts()["Made-up Anchor"]["cost"] == 1.5
    parts_library.remove("Made-up Anchor")
    assert "Made-up Anchor" not in parts_library.parts()


# ---- the template program import ----------------------------------------------------------

def _item(root, rel, cls, name, props):
    d = os.path.join(root, rel) if rel else root
    os.makedirs(d, exist_ok=True)
    ps = "".join(f'<Property Name="{k}">{v}</Property>'
                 for k, v in props.items())
    with open(os.path.join(d, "Data.xml"), "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>'
                f'<Item Class="{cls}" Name="{name}" GUID="{{0}}">'
                f'<Properties><Property Name="Name">{name}</Property>{ps}'
                '</Properties></Item>')


def make_templates(root):
    """A made-up Takeoff Templates folder, laid out as the template program does:
    every item a folder with a Data.xml, parts inside their item."""
    _item(root, "", "Folder", "Templates", {})
    _item(root, "Drywall", "Folder", "Drywall", {})
    w = "Drywall/Wall"
    _item(root, w, "Linear", "Made-up Partition", {
        "Height": "10", "Spacing": "16 in", "Color": "255",
        "Qty": "[Takeoff]"})
    _item(root, w + "/1", "Part", "Studs", {
        "OrderIndex": "1", "Qty": "Ceil([..]*12/[..\\Spacing])+1",
        "Units": "EA", "Price Each": "7.10", "Labor Hours": "0.1"})
    _item(root, w + "/2", "Part", "Board", {
        "OrderIndex": "2", "Qty": "Ceil([..\\Wall Area]*2/32)",
        "Units": "EA", "Price Each": "$19.40", "Waste %": "10",
        "Labor Each": "11"})
    _item(root, w + "/3", "Part", "Mud", {
        "OrderIndex": "3", "Qty": "[..Wall Area]*2/[Coverage]",
        "Coverage": "230", "Units": "PAIL", "Price Each": "21.5"})
    _item(root, w + "/4", "Part", "Blocking", {
        "OrderIndex": "4", "Units": "LF",
        "Qty": "If ([..\\Height] > 10) then result := [..] "
               "Else result := 0"})
    _item(root, w + "/5", "Part", "Odd", {
        "OrderIndex": "5", "Qty": "[!Sum(Price Total)]"})
    _item(root, "Concrete", "Folder", "Concrete", {})
    _item(root, "Concrete/Slab", "Area", "Made-up Slab", {
        "Depth": "4", "Qty": "[Takeoff]"})
    _item(root, "Concrete/Slab/A", "Assembly", "Slab parts", {})
    _item(root, "Concrete/Slab/A/C", "Part", "Concrete", {
        "Qty": "RoundUp([..\\..\\Area]*[..\\..\\Depth]/12/27,0)",
        "Units": "CY", "Price Each": "165"})
    _item(root, "Concrete/Slab/A/E", "Part", "Edge Form", {
        "Qty": "[..\\..\\Linear Total]", "Units": "LF"})
    _item(root, "Concrete/Pier", "Assembly", "Made-up Pier", {})
    _item(root, "Concrete/Pier/C", "Part", "Pier Concrete", {
        "Qty": "[..]*Pi*Sqr([Diameter]/2)*4/27", "Diameter": "1.5",
        "Units": "CY"})
    _item(root, "Parts", "Folder", "Parts", {})
    _item(root, "Parts/S", "Part", "Made-up Screw Box", {
        "Qty": "[..]/3000", "Units": "BOX", "Price Each": "32"})
    return root


def _by_name(got):
    return {a["name"]: a for a in got["assemblies"]}


def test_assembly_jobs_templates_become_assemblies_with_their_formulas(tmp_path):
    got = P.read(make_templates(str(tmp_path / "Templates")))
    a = _by_name(got)
    wall = a["Made-up Partition"]
    assert wall["measure"] == "length" and wall["trade"] == "Drywall"
    assert wall["props"] == {"Height": 10, "Spacing": 16, "Coverage": 230}
    assert [p["name"] for p in wall["parts"]] == [
        "Studs", "Board", "Mud", "Blocking", "Odd"]
    q = {p["name"]: p["qty"]
         for p in assemblies.compute(wall, {"length": 100, "segments": 1})}
    assert q["Studs"] == 76                     # ceil(1200/16)+1
    assert q["Board"] == pytest.approx(63 * 1.1)     # ceil(2000/32), waste
    assert q["Mud"] == pytest.approx(2000 / 230)
    assert q["Blocking"] == 0                   # Height 10 is not > 10
    wall12 = dict(wall, props={**wall["props"], "Height": 12})
    assert {p["name"]: p["qty"] for p in assemblies.compute(
        wall12, {"length": 100})}["Blocking"] == 100
    parts = {p["name"]: p for p in wall["parts"]}
    assert parts["Board"]["cost"] == 19.4
    assert parts["Board"]["labor"] == pytest.approx(11 / 55)   # $ -> hours
    assert parts["Studs"]["labor"] == 0.1
    # a template program-only function is kept, not guessed at
    assert parts["Odd"]["qty"] == "0"
    assert parts["Odd"]["ps_formula"] == "[!Sum(Price Total)]"
    assert any("Odd" in p for p in got["problems"])
    assert wall["color"] == [1.0, 0.0, 0.0]     # Delphi TColor 255 = red

    slab = a["Made-up Slab"]
    assert slab["measure"] == "area" and slab["trade"] == "Concrete"
    q = {p["name"]: p["qty"] for p in assemblies.compute(
        slab, {"area": 1000, "perimeter": 130})}
    assert q == {"Concrete": 13, "Edge Form": 130}     # ceil(12.35)
    pier = a["Made-up Pier"]
    assert pier["measure"] == "count" and "guessed" in pier["notes"]
    q = assemblies.compute(pier, {"count": 4})[0]["qty"]
    assert q == pytest.approx(4 * 3.14159265 * 0.5625 * 4 / 27, rel=1e-6)
    assert [p["name"] for p in got["parts"]] == ["Made-up Screw Box"]
    assert got["parts"][0]["trade"] == "Parts"


def test_assembly_jobs_from_a_zip_or_a_picked_data_xml(tmp_path):
    root = make_templates(str(tmp_path / "Templates"))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for d, _, files in os.walk(root):
            for f in files:
                full = os.path.join(d, f)
                z.write(full, os.path.relpath(full, str(tmp_path)))
    zp = tmp_path / "templates.zip"
    zp.write_bytes(buf.getvalue())
    from_zip = P.read(str(zp))
    from_dir = P.read(root)
    assert json.dumps(from_zip, sort_keys=True) == \
        json.dumps(from_dir, sort_keys=True)
    one = P.read(os.path.join(root, "Drywall", "Wall", "Data.xml"))
    assert [a["name"] for a in one["assemblies"]] == ["Made-up Partition"]


def test_assembly_jobs_import_refuses_unsafe_or_wrong_files(tmp_path):
    bad = tmp_path / "Data.xml"
    bad.write_text('<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]>'
                   '<Item Class="Part"/>')
    got = P.read(str(bad))
    assert got["assemblies"] == [] and "DOCTYPE" in got["problems"][0]
    z = tmp_path / "evil.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("../../Data.xml", "<Item Class='Linear' Name='x'/>")
    assert P.read(str(z))["assemblies"] == []
    nothing = tmp_path / "empty"
    nothing.mkdir()
    assert "No template takeoff items" in P.read(str(nothing))["problems"][0]


def test_assembly_jobs_import_saves_to_the_library_and_parts(tmp_path):
    got = P.import_to_library(make_templates(str(tmp_path / "T")))
    lib = assemblies.library()
    assert "Made-up Partition" in lib and lib["Made-up Partition"][
        "source"] == "tmpl"
    assert "Made-up Screw Box" in parts_library.parts()
    assert len(got["assemblies"]) == 3


# ---- the editor and library on a PC --------------------------------------------

def test_editor_adds_library_parts_inserts_names_and_saves_parts(qapp):
    from app import assembly_ui
    a = trade_packs.DRYWALL[0]
    d = assembly_ui.AssemblyEditor(a)
    n = d.parts.rowCount()
    d.lib_search.setText("rebar chairs")
    assert d.lib_list.count() == 1
    d.lib_list.setCurrentRow(0)
    assert d._add_library_part() == "Rebar Chairs"
    assert d.parts.rowCount() == n + 1
    assert d._current_props()["Rebar Spacing"] == "0"
    # dragging the same part in again adds a second, renamed row
    d.parts.on_drop("Rebar Chairs")
    assert d._cell(d.parts, n + 1, 0) == "Rebar Chairs (2)"
    # the formula helper lists measurements, properties and parts above
    d.parts.setCurrentCell(2, 2)
    texts = [d.insert.itemText(i) for i in range(d.insert.count())]
    assert "Length  (measured)" in texts
    assert "Sheet_Width  (property)" in texts
    assert "Drywall Sheets  (part above)" in texts
    assert "Corner Bead (10 ft)  (part above)" not in texts   # below
    i = texts.index("Height  (property)")
    before = d._cell(d.parts, 2, 2)
    d.insert.setCurrentIndex(i)
    assert d._cell(d.parts, 2, 2) == before + "*Height"
    assert d.insert.currentIndex() == 0 and d._preview()
    entry = d._save_part()
    assert entry["needs"] == {"Height": 10}
    assert parts_library.parts()[entry["name"]]["mine"]
    parts_library.remove(entry["name"])


def test_assembly_jobs_formula_kept_through_an_edit(qapp, tmp_path):
    from app import assembly_ui
    got = P.read(make_templates(str(tmp_path / "T")))
    wall = _by_name(got)["Made-up Partition"]
    d = assembly_ui.AssemblyEditor(wall)
    out = d.assembly()
    odd = [p for p in out["parts"] if p["name"] == "Odd"][0]
    assert odd["ps_formula"] == "[!Sum(Price Total)]"
    r = [d._cell(d.parts, i, 0) for i in range(d.parts.rowCount())] \
        .index("Odd")
    d.parts.item(r, 2).setText("Count")
    odd = [p for p in d.assembly()["parts"] if p["name"] == "Odd"][0]
    assert "ps_formula" not in odd                 # fixed: no longer kept


def test_trade_packs_window_installs_into_the_library(qapp, monkeypatch):
    from app import assembly_ui
    monkeypatch.setattr(assembly_ui.QMessageBox, "information",
                        lambda *a, **k: 0)
    t = assembly_ui.TradePacksDialog()
    for name, cb in t.boxes.items():
        cb.setChecked(name == "Flooring")
    t.accept()
    assert t.added >= 1 and t.first_name == trade_packs.FLOORING[0]["name"]
    assert trade_packs.installed()["Flooring"] == len(trade_packs.FLOORING)


def test_the_web_version_ships_the_builder():
    """The web, iPhone, iPad and Android build ships only the modules
    listed in tools/web_modules.txt."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    mods = open(os.path.join(root, "tools", "web_modules.txt")).read().split()
    for m in ("app.trade_packs", "app.parts_library", "app.tmpl_import",
              "app.assembly_ui", "app.assemblies_webui"):
        assert m in mods
