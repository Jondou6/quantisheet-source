"""Dec 29: QuantiCore reads its own field names (golden_g1.json, checked
against the real quanticore.dll 0.1.0 on Jon's PC). The old names
(length, height, spacing) came back as "height and stud spacing must be
positive". An error from QuantiCore leaves the formulas pricing the wall."""
import json
import os
import shutil
import subprocess

import pytest

from app import quanticore_link as q

WALL_KEYS = {"length_in", "height_in", "oc_spacing_in", "material_system",
             "wall_class", "structural", "bearing", "bottom_plates",
             "top_plates", "corner_count", "intersection_count",
             "blocking_rows", "waste_factor", "stock_lengths_ft",
             "plate_stock_ft", "kerf_in"}
FRAMING = {"name": 'Interior Wall - 2x4 @ 16" O.C.', "props": {}}


def test_request_uses_quanticores_names():
    req = q.wall_request(20, 9, 16)
    w = req["wall"]
    assert set(w) == WALL_KEYS
    assert (w["length_in"], w["height_in"], w["oc_spacing_in"]) == (240, 108, 16)
    assert w["material_system"] == "wood_2x4" and w["wall_class"] == "interior"
    assert not {"length", "height", "spacing", "stud"} & set(w)
    assert q.wall_request(20, stud="2x6")["wall"]["material_system"] == "wood_2x6"
    o = q.opening("D1", 48, 36, 80)
    assert set(o) == {"id", "type", "mark", "offset_in", "unit_width_in",
                      "unit_height_in", "rough_clearance_in", "header"}
    assert o["header"]["kind"] == "auto" and o["rough_clearance_in"]["w"] == 2
    assert q.opening("W1", 36, 48, 48, sill_in=36)["sill_height_in"] == 36
    assert set(o["rough_clearance_in"]) == {"w", "h"}
    assert set(o["header"]) == {"kind", "plies"}
    json.dumps(req)


def test_summary_reads_the_totals():
    res = {"ok": True, "totals": {"plate_lf": 60, "header_lf": 16.5,
           "member_count_ex_plates": 28, "board_feet": 253.65972222,
           "gross_sf": 180, "opening_sf": 38.3125, "net_sf": 141.6875,
           "sheathing_sheets": 5}, "flags": ["a", "b"]}
    s = q.summary(res)
    assert s.startswith("28 studs and members, 60 LF plate, 16.5 LF header")
    assert "253.7 board feet" in s and s.endswith("- 2 to check")
    assert q.summary({"ok": True, "totals": {}}) == "done"


FAKE = r'''
#include <stdlib.h>
#include <string.h>
const char* qc_version(void){return "0.1.0";}
char* qc_generate(const char* j){
  const char* ok="{\"ok\":true,\"totals\":{\"plate_lf\":60,\"member_count_ex_plates\":17,\"board_feet\":96.5},\"flags\":[]}";
  const char* bad="{\"ok\":false,\"error\":\"height and stud spacing must be positive\"}";
  const char* r = strstr(j, "\"height_in\": 108") ? ok : bad;
  char* o = malloc(strlen(r) + 1); strcpy(o, r); return o;}
void qc_free(void* p){free(p);}
'''


@pytest.fixture
def fake_dll(tmp_path, monkeypatch):
    """A stand-in library with QuantiCore's C interface: it answers ok for
    a 9 ft wall in QuantiCore's names and an error for anything else."""
    cc = shutil.which("cc") or shutil.which("gcc")
    if not cc or os.name == "nt":
        pytest.skip("needs a C compiler")
    src = tmp_path / "f.c"
    src.write_text(FAKE)
    lib = tmp_path / "libquanticore.so"
    subprocess.run([cc, "-shared", "-fPIC", "-o", str(lib), str(src)], check=True)
    monkeypatch.setenv("QUANTICORE_DLL", str(lib))
    return lib


def test_cut_list_line_from_quanticore(fake_dll):
    assert q.available() == (True, "QuantiCore 0.1.0")
    note = q.framing_note(FRAMING, 20)
    assert note == "QuantiCore 0.1.0 cut list: 17 studs and members, 60 LF plate, 96.5 board feet"


def test_quanticore_error_falls_back_to_the_formulas(fake_dll):
    note = q.framing_note({"name": FRAMING["name"], "props": {"Height": 10}}, 20)
    assert note == ("QuantiCore 0.1.0: height and stud spacing must be "
                    "positive; formulas used.")


def test_pc_test_script_carries_todays_hook():
    """tools/qs_quanticore_hook_test.py (run beside the real DLL on Jon's
    PC) embeds app/quanticore_link.py; the two stay the same."""
    import ast
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    tool = open(os.path.join(root, "tools", "qs_quanticore_hook_test.py"),
                encoding="utf-8").read()
    src = next(n.value.value for n in ast.parse(tool).body
               if isinstance(n, ast.Assign) and
               getattr(n.targets[0], "id", "") == "HOOK_SRC")
    app = open(os.path.join(root, "app", "quanticore_link.py"),
               encoding="utf-8").read()
    stub = src[src.index("class settings:"):src.index("log = logging")]
    assert src.replace(stub, "from . import settings\n\n\n") == app or \
        src.replace(stub, "from . import settings\n\n") == app


def test_material_systems_are_quanticores_own_strings():
    """The exact strings in QuantiCore's src/framing.cpp (chief, Dec 29)."""
    assert q.system_for("362S") == "metal_362S162"
    assert q.system_for("600S") == "metal_600S162"
    assert q.system_for("250S") == "metal_250S162"
    assert q.system_for("2x8") == "wood_2x8"
    assert q.system_for("2x10") == ""
    w = q.wall_request(20, 9, 16, "362S", "metal")["wall"]
    assert w["material_system"] == "metal_362S162" and w["top_plates"] == 1
    assert q.HEADER_KIND in ("auto", "2x", "lvl", "steel")


def test_metal_walls_ask_quanticore(fake_dll):
    note = q.framing_note({"name": 'Interior Wall - 3-5/8" Metal Stud',
                           "props": {}}, 20)
    assert note.startswith("QuantiCore 0.1.0 cut list:")
