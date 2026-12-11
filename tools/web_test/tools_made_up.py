"""Made-up tool set files for tools_run.js and tests/test_web_tools.py:

    python3 tools/web_test/tools_made_up.py WORK

writes WORK/Crew Tools.qstools (as a computer's Tool Chest saves a set)
and WORK/Estimating.btx (shaped like a Bluebeam tool set: an area, a
count, a length and a cloud)."""
import json
import os
import sys
import zlib


def _pack(text):
    return zlib.compress(text.encode("latin-1")).hex().upper()


def _item(type_name, raw):
    return ('<ToolChestItem Version="1"><Resource />'
            f"<Type>Bluebeam.PDF.Annotations.{type_name}</Type>"
            "<X>0</X><Y>0</Y><Index>0</Index><Mode>properties</Mode>"
            f"<Raw>{_pack(raw)}</Raw></ToolChestItem>")


AREA = ("<</Type/Annot/Subtype/Polygon/IT/PolygonDimension"
        "/Subj(Carpet Tile)/C[0 0.5 1]/IC[0 0.5 1]/CA 0.4"
        "/BS<</W 2/S/S>>/Measure<</Type/Measure/Subtype/RL"
        "/X[<</U(ft)/C 1/D 100>>]>>>>")
COUNT = ("<</Type/Annot/Subtype/Circle/IT/PolygonCount"
         "/Subj(Duplex Outlet)/C[1 0 0]>>")
LENGTH = ("<</Type/Annot/Subtype/PolyLine/IT/PolyLineDimension"
          "/Subj(Wall Type A)/C[0.2 0.2 0.2]/BS<</W 3>>>>")
CLOUD = "<</Type/Annot/Subtype/Polygon/IT/PolygonCloud/Subj(Rev 2)/C[1 0 0]>>"


def make(work):
    os.makedirs(work, exist_ok=True)
    qs = os.path.join(work, "Crew Tools.qstools")
    with open(qs, "w", encoding="utf-8") as f:
        json.dump({"format": "quantisheet-tool-sets", "version": 1, "sets": {
            "Crew Tools": [
                {"name": "EMT 3/4", "tool": "measure_polylength",
                 "color": [0.1, 0.3, 0.85], "width": 3, "subject": "EMT 3/4",
                 "rise": "8'", "unit_cost": 2.15},
                {"name": "Slab on Grade", "tool": "measure_volume",
                 "color": [0.5, 0.5, 0.5], "subject": "Slab", "depth": "4\""},
                {"name": "Panels", "tool": "count", "color": [0.9, 0.45, 0],
                 "subject": "Panels"}]}}, f, indent=2)
    bt = os.path.join(work, "Estimating.btx")
    xml = ('<?xml version="1.0" encoding="utf-8"?>\n'
           f'<BluebeamRevuToolSet Version="1"><Title>{_pack("Estimating Tools")}'
           "</Title>" + _item("AnnotationMeasureArea", AREA) +
           _item("AnnotationMeasureCount", COUNT) +
           _item("AnnotationMeasurePerimeter", LENGTH) +
           _item("AnnotationPolygon", CLOUD) + "</BluebeamRevuToolSet>")
    with open(bt, "w", encoding="utf-8") as f:
        f.write(xml)
    return qs, bt


if __name__ == "__main__":
    for p in make(sys.argv[1] if len(sys.argv) > 1 else "."):
        print(p)
