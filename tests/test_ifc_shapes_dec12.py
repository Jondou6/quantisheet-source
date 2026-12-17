"""3D model takeoff from shapes, zipped models and the model against the
drawings (Dec 12, Jon: "build it all"). Made-up model text only: millimetres, no quantity sets."""
import os
import sys
import zipfile
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import ifcmodel as im  # noqa: E402
from app import ifcgeom as ig  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from test_gui import win, qapp  # noqa: F401,E402
except Exception:                                         # noqa: BLE001
    pass

HEAD = """ISO-10303-21;
HEADER;
FILE_DESCRIPTION(('ViewDefinition [ReferenceView]'),'2;1');
FILE_NAME('shapes.ifc','2026-12-12T00:00:00',(''),(''),'','','');
FILE_SCHEMA(('IFC4'));
ENDSEC;
DATA;
#1=IFCPROJECT('p',$,'Shapes',$,$,$,$,$,#2);
#2=IFCUNITASSIGNMENT((#3));
#3=IFCSIUNIT(*,.LENGTHUNIT.,.MILLI.,.METRE.);
#9=IFCBUILDINGSTOREY('s',$,'Level 1',$,$,$,$,$,.ELEMENT.,0.);
#10=IFCCARTESIANPOINT((0.,0.,0.));
#11=IFCCARTESIANPOINT((0.,0.));
#12=IFCAXIS2PLACEMENT3D(#10,$,$);
#13=IFCAXIS2PLACEMENT2D(#11,$);
#14=IFCDIRECTION((0.,0.,1.));
#15=IFCDIRECTION((1.,0.,0.));
#16=IFCAXIS2PLACEMENT3D(#10,#15,$);
"""
BODY = """
#100=IFCWALL('w',$,'Wall A',$,$,$,#101,$,$);
#101=IFCPRODUCTDEFINITIONSHAPE($,$,(#102));
#102=IFCSHAPEREPRESENTATION($,'Body','SweptSolid',(#103));
#103=IFCEXTRUDEDAREASOLID(#104,#12,#14,3000.);
#104=IFCRECTANGLEPROFILEDEF(.AREA.,$,#13,10000.,200.);
#110=IFCOPENINGELEMENT('o',$,'Door hole',$,$,$,#111,$,$);
#111=IFCPRODUCTDEFINITIONSHAPE($,$,(#112));
#112=IFCSHAPEREPRESENTATION($,'Body','SweptSolid',(#113));
#113=IFCEXTRUDEDAREASOLID(#114,#12,#14,500.);
#114=IFCRECTANGLEPROFILEDEF(.AREA.,$,#13,1000.,2100.);
#115=IFCRELVOIDSELEMENT('v',$,$,$,#100,#110);
#200=IFCSLAB('sl',$,'Slab',$,$,$,#201,$,.FLOOR.);
#201=IFCPRODUCTDEFINITIONSHAPE($,$,(#202));
#202=IFCSHAPEREPRESENTATION($,'Body','SweptSolid',(#203));
#203=IFCEXTRUDEDAREASOLID(#204,#12,#14,200.);
#204=IFCARBITRARYCLOSEDPROFILEDEF(.AREA.,$,#205);
#205=IFCPOLYLINE((#206,#207,#208,#209,#206));
#206=IFCCARTESIANPOINT((0.,0.));
#207=IFCCARTESIANPOINT((10000.,0.));
#208=IFCCARTESIANPOINT((10000.,8000.));
#209=IFCCARTESIANPOINT((0.,8000.));
#300=IFCBEAM('b',$,'W8',$,$,$,#301,$,$);
#301=IFCPRODUCTDEFINITIONSHAPE($,$,(#302));
#302=IFCSHAPEREPRESENTATION($,'Body','SweptSolid',(#303));
#303=IFCEXTRUDEDAREASOLID(#304,#16,#14,6000.);
#304=IFCISHAPEPROFILEDEF(.AREA.,'W8',#13,200.,300.,10.,15.,$,$,$);
#400=IFCBUILDINGELEMENTPROXY('x',$,'Block',$,$,$,#401,$,$);
#401=IFCPRODUCTDEFINITIONSHAPE($,$,(#402));
#402=IFCSHAPEREPRESENTATION($,'Body','Tessellation',(#403));
#403=IFCTRIANGULATEDFACESET(#404,$,.T.,((1,3,2),(1,4,3),(5,6,7),(5,7,8),(1,2,6),(1,6,5),(2,3,7),(2,7,6),(3,4,8),(3,8,7),(4,1,5),(4,5,8)),$);
#404=IFCCARTESIANPOINTLIST3D(((0.,0.,0.),(1000.,0.,0.),(1000.,1000.,0.),(0.,1000.,0.),(0.,0.,1000.),(1000.,0.,1000.),(1000.,1000.,1000.),(0.,1000.,1000.)));
#500=IFCCOLUMN('c',$,'Round column',$,$,$,#501,$,$);
#501=IFCPRODUCTDEFINITIONSHAPE($,$,(#502));
#502=IFCSHAPEREPRESENTATION($,'Body','MappedRepresentation',(#503));
#503=IFCMAPPEDITEM(#504,#507);
#504=IFCREPRESENTATIONMAP(#12,#505);
#505=IFCSHAPEREPRESENTATION($,'Body','SweptSolid',(#506));
#506=IFCEXTRUDEDAREASOLID(#508,#12,#14,1500.);
#507=IFCCARTESIANTRANSFORMATIONOPERATOR3D($,$,#10,2.,$);
#508=IFCCIRCLEPROFILEDEF(.AREA.,$,#13,100.);
#600=IFCPIPESEGMENT('pp',$,'Pipe',$,$,$,#601,$,$);
#601=IFCPRODUCTDEFINITIONSHAPE($,$,(#602));
#602=IFCSHAPEREPRESENTATION($,'Body','AdvancedSweptSolid',(#603));
#603=IFCSWEPTDISKSOLID(#604,50.,$,$,$);
#604=IFCPOLYLINE((#10,#605,#606));
#605=IFCCARTESIANPOINT((5000.,0.,0.));
#606=IFCCARTESIANPOINT((5000.,5000.,0.));
#700=IFCROOF('r',$,'Roof',$,$,$,#701,$,$);
#701=IFCPRODUCTDEFINITIONSHAPE($,$,(#702));
#702=IFCSHAPEREPRESENTATION($,'Body','Clipping',(#703));
#703=IFCBOOLEANCLIPPINGRESULT(.DIFFERENCE.,#704,#706);
#704=IFCEXTRUDEDAREASOLID(#705,#12,#14,300.);
#705=IFCRECTANGLEPROFILEDEF(.AREA.,$,#13,5000.,4000.);
#706=IFCHALFSPACESOLID($,.F.);
#800=IFCWINDOW('wi',$,'Win',$,$,$,$,$,1200.,900.,$,$,$);
#900=IFCRELCONTAINEDINSPATIALSTRUCTURE('c1',$,$,$,(#100,#200,#300,#400,#500,#600,#700,#800),#9);
ENDSEC;
END-ISO-10303-21;
"""
MODEL = HEAD + BODY
SF = Decimal("10.7639104167")      # sf per m2
CY = Decimal("1.30795061931")      # cy per m3


def _rows(tmp_path, text=MODEL, name="shapes.ifc"):
    p = tmp_path / name
    p.write_text(text, encoding="utf-8")
    return {r["category"]: r for r in im.read(str(p))}, str(p)


def near(a, b, tol="0.01"):
    return abs(Decimal(a) - Decimal(b)) < Decimal(tol)


def test_wall_from_extrusion_with_its_opening_taken_out(tmp_path):
    w = _rows(tmp_path)[0]["Walls"]
    assert w["shape"] == 1 and not w["approx"]
    assert near(w["length"], Decimal("32.8084"))              # 10 m
    assert near(w["area"], Decimal("27.9") * SF)              # 30 - 2.1 m2
    # 6 m3 less the door hole through the 200 thick wall only
    assert near(w["volume"], Decimal("5.58") * CY)


def test_slab_beam_column_pipe_and_mesh(tmp_path):
    by = _rows(tmp_path)[0]
    s = by["Slabs and floors"]
    assert near(s["area"], 80 * SF) and near(s["volume"], 16 * CY)
    assert s["length"] == 0
    b = by["Beams"]                                  # lying down, 6 m
    assert near(b["length"], Decimal("19.685"))
    area = (2 * 200 * 15 + 270 * 10) / 1e6           # m2 of the I shape
    assert near(b["volume"], Decimal(repr(area * 6)) * CY)
    c = by["Columns"]                                # mapped, scaled x2
    assert near(c["length"], Decimal("9.8425"))      # 3 m
    p = by["Pipe"]
    assert near(p["length"], Decimal("32.8084"))     # 5 m + 5 m
    x = by["Other elements"]                         # a 1 m cube mesh
    assert near(x["volume"], CY)


def test_clipped_roof_is_marked_approx_and_window_area(tmp_path):
    by, p = _rows(tmp_path)
    r = by["Roofs"]
    assert r["approx"] and near(r["area"], 20 * SF)
    assert near(by["Windows"]["area"], Decimal("1.08") * SF)
    info = im.summary(p)
    assert info["from_shape"] == 8 and info["approx"] == 1
    assert info["with_qty"] == 0 and info["count_only"] == 0


def test_quantity_sets_still_win(tmp_path):
    text = MODEL.replace("ENDSEC;\nEND-ISO", """#950=IFCQUANTITYAREA('NetSideArea',$,$,10.,$);
#951=IFCELEMENTQUANTITY('q',$,'Qto_WallBaseQuantities',$,$,(#950));
#952=IFCRELDEFINESBYPROPERTIES('r',$,$,$,(#100),#951);
ENDSEC;
END-ISO""")
    w = _rows(tmp_path, text)[0]["Walls"]
    assert near(w["area"], 10 * SF)                   # the model's number
    assert near(w["length"], Decimal("32.8084"))      # the rest from shape


def test_zipped_model(tmp_path):
    z = tmp_path / "shapes.ifczip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("folder/shapes.ifc", MODEL)
    rows = im.read(str(z))
    assert any(r["category"] == "Walls" for r in rows)
    e = tmp_path / "empty.ifczip"
    with zipfile.ZipFile(e, "w") as f:
        f.writestr("readme.txt", "x")
    import pytest
    with pytest.raises(im.IfcError, match="no .ifc"):
        im.read(str(e))


def test_curves_and_profiles():
    ents = im.parse(HEAD + """
#20=IFCINDEXEDPOLYCURVE(#21,(IFCLINEINDEX((1,2,3)),IFCARCINDEX((3,4,1))),$);
#21=IFCCARTESIANPOINTLIST2D(((0.,0.),(2.,0.),(2.,2.),(1.,3.)));
#30=IFCARBITRARYCLOSEDPROFILEDEF(.AREA.,$,#20);
#31=IFCLSHAPEPROFILEDEF(.AREA.,$,#13,100.,100.,10.,$,$,$);
ENDSEC;
END-ISO-10303-21;
""")
    pts = ig.curve_points(ents, ("#", 20))
    assert pts[0] == (0.0, 0.0) and len(pts) > 4
    a = ig.profile(ents, ("#", 30))["area"]
    assert 7.5 < a < 8.1          # a triangle and the arc's bulge (8.08)
    assert abs(ig.profile(ents, ("#", 31))["area"] - 1900) < 1e-6
    assert abs(ig.thin_length(10 * 0.2, 2 * 10.2) - 10) < 1e-9


def test_model_against_the_drawings(tmp_path):
    by, p = _rows(tmp_path)
    rows = im.read(p)
    groups = [
        {"name": "Interior Walls", "type": "area", "unit": "SF",
         "quantity": 300.0},
        {"name": "Slab on grade", "type": "area", "unit": "sq ft",
         "quantity": 700.0},
        {"name": "Outlets", "type": "count", "unit": "ea", "quantity": 12},
        {"name": "Ceiling grid", "type": "area", "unit": "SF",
         "quantity": 50.0},
    ]
    cmp = {(c["category"], c["unit"]): c for c in im.compare(rows, groups)}
    w = cmp[("Walls", "sf")]
    assert w["status"] == "match" and w["groups"] == ["Interior Walls"]
    s = cmp[("Slabs and floors", "sf")]
    assert s["status"] == "check" and s["diff_pct"] < -10
    assert cmp[("Beams", "lf")]["status"] == "model only"
    assert cmp[("Coverings (ceilings, flooring, cladding)", "sf")][
        "status"] == "drawings only"
    assert not any(c[0] is None for c in cmp)


def test_window_from_column_and_model_vs_drawings(win, tmp_path):
    from app import annotate  # noqa: F401
    by, p = _rows(tmp_path)
    dlg = win.model_quantities(p, show=False)
    froms = {dlg.table.item(i, 0).text(): dlg.table.item(i, 7).text()
             for i in range(dlg.table.rowCount())}
    assert froms["Walls"] == "shape" and froms["Roofs"] == "shape (approx)"
    assert "8 worked out from their shapes" in dlg.intro.text()
    assert "approx" in dlg.intro.text()
    got = dlg.compare()
    assert dlg.tabs.currentIndex() == 1
    assert dlg.cmp.rowCount() == len(got)
    assert all(r["status"] == "model only" for r in got)   # no 2D takeoff
    dlg.close()


def test_clash_window(win, tmp_path):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import test_ifc_clash_dec12 as tc
    a = tmp_path / "s.ifc"
    a.write_text(tc.STRUCT, encoding="utf-8")
    b = tmp_path / "m.ifc"
    b.write_text(tc.MEP, encoding="utf-8")
    assert win.command("Check Model Clashes (IFC)…") is not None
    dlg = win.model_clashes(str(a), str(b), show=False)
    hits = dlg.run()
    assert len(hits) == 2 and dlg.table.rowCount() == 2
    assert "2 hard clash" in dlg.status.text()
    assert dlg.export_bcf(str(tmp_path / "c.bcfzip"))
    assert os.path.exists(dlg.export_csv(str(tmp_path / "c.csv")))
    dlg.use_same()
    assert dlg.run() == []
    dlg.close()
