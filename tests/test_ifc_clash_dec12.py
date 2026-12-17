"""Clash detection between IFC models (Dec 12, Jon: "build all" - what
model coordination programs find). Made-up models only."""
import os
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import ifcclash as ic  # noqa: E402

HEAD = """ISO-10303-21;
HEADER;
FILE_DESCRIPTION((''),'2;1');
FILE_NAME('m.ifc','2026-12-12T00:00:00',(''),(''),'','','');
FILE_SCHEMA(('IFC4'));
ENDSEC;
DATA;
#1=IFCPROJECT('p',$,'Clash test',$,$,$,$,$,#2);
#2=IFCUNITASSIGNMENT((#3));
#3=IFCSIUNIT(*,.LENGTHUNIT.,.MILLI.,.METRE.);
#9=IFCBUILDINGSTOREY('s',$,'Level 2',$,$,#90,$,$,.ELEMENT.,3000.);
#90=IFCLOCALPLACEMENT($,#91);
#91=IFCAXIS2PLACEMENT3D(#92,$,$);
#92=IFCCARTESIANPOINT((0.,0.,3000.));
#10=IFCCARTESIANPOINT((0.,0.,0.));
#11=IFCCARTESIANPOINT((0.,0.));
#12=IFCAXIS2PLACEMENT3D(#10,$,$);
#13=IFCAXIS2PLACEMENT2D(#11,$);
#14=IFCDIRECTION((0.,0.,1.));
#15=IFCDIRECTION((1.,0.,0.));
#16=IFCDIRECTION((0.,1.,0.));
"""


def box(eid, cls, name, x, y, z, dx, dy, dz, extra=""):
    """An element: a dx x dy outline at (x, y, z) above Level 2, dz high.
    A beam lies along x (extruded along x from a section)."""
    return f"""
#{eid}={cls}('g{eid}',$,'{name}',$,$,#{eid}1,#{eid}2,$,$);
#{eid}1=IFCLOCALPLACEMENT(#90,#{eid}3);
#{eid}3=IFCAXIS2PLACEMENT3D(#{eid}4,$,$);
#{eid}4=IFCCARTESIANPOINT(({x}.,{y}.,{z}.));
#{eid}2=IFCPRODUCTDEFINITIONSHAPE($,$,(#{eid}5));
#{eid}5=IFCSHAPEREPRESENTATION($,'Body','SweptSolid',(#{eid}6));
#{eid}6=IFCEXTRUDEDAREASOLID(#{eid}7,#{eid}8,#14,{dz}.);
#{eid}7=IFCRECTANGLEPROFILEDEF(.AREA.,$,#{eid}9,{dx}.,{dy}.);
#{eid}8=IFCAXIS2PLACEMENT3D(#10,$,$);
#{eid}9=IFCAXIS2PLACEMENT2D(#{eid}0,$);
#{eid}0=IFCCARTESIANPOINT(({dx / 2},{dy / 2}));
{extra}"""


def model(*parts):
    return HEAD + "".join(parts) + "\nENDSEC;\nEND-ISO-10303-21;\n"


STRUCT = model(
    box(100, "IFCBEAM", "Beam B1", 0, 0, 2500, 8000, 300, 500),
    box(110, "IFCCOLUMN", "Column C1", 0, 0, 0, 300, 300, 2500),   # touches
    box(120, "IFCWALL", "Wall W1", 0, 2000, 0, 8000, 200, 3000))
MEP = model(
    box(200, "IFCDUCTSEGMENT", "Duct D1", 4000, -500, 2600, 400, 1500, 300),
    box(210, "IFCPIPESEGMENT", "Pipe P1", 1000, 2050, 1000, 50, 100, 50),
    box(220, "IFCDUCTSEGMENT", "Duct D2", 6000, 1000, 1000, 400, 400, 300))


def _m(tmp_path, text, name):
    p = tmp_path / name
    p.write_text(text, encoding="utf-8")
    return ic.load(str(p))


def test_hard_clashes_between_two_models(tmp_path):
    a, b = _m(tmp_path, STRUCT, "s.ifc"), _m(tmp_path, MEP, "m.ifc")
    hits = ic.run(a, b)
    got = {(h["a"]["name"], h["b"]["name"]) for h in hits}
    # the duct through the beam; the pipe wholly inside the wall
    assert got == {("Beam B1", "Duct D1"), ("Wall W1", "Pipe P1")}
    h = next(h for h in hits if h["b"]["name"] == "Duct D1")
    assert h["kind"] == "hard" and h["storey"] == ""
    # the point is in feet, at the crossing, above Level 2 (3 m)
    assert 13 < h["point"][0] < 14.5 and 18 < h["point"][2] < 19


def test_touching_is_not_a_clash_and_clearance(tmp_path):
    s = _m(tmp_path, STRUCT, "s.ifc")
    assert ic.run(s, s) == []                 # the column only touches
    a, b = s, _m(tmp_path, MEP, "m.ifc")
    hits = ic.run(a, b, clearance_ft=2.0)
    clear = [h for h in hits if h["kind"] == "clearance"]
    # Duct D2 sits 600 mm from the wall: within 2 ft
    assert [(h["a"]["name"], h["b"]["name"]) for h in clear] == [
        ("Wall W1", "Duct D2")]
    assert 1.9 < clear[0]["distance"] < 2.0


def test_categories_and_hosted_doors(tmp_path):
    a, b = _m(tmp_path, STRUCT, "s.ifc"), _m(tmp_path, MEP, "m.ifc")
    assert ic.run(a, b, cats_a={"Beams"}, cats_b={"Duct"})[0]["a"][
        "name"] == "Beam B1"
    assert ic.run(a, b, cats_a={"Columns"}) == []
    door = box(300, "IFCDOOR", "Door 1", 1000, 1950, 0, 900, 300, 2100,
               "#301=IFCOPENINGELEMENT('o',$,'o',$,$,$,$,$,$);\n"
               "#302=IFCRELVOIDSELEMENT('v',$,$,$,#120,#301);\n"
               "#303=IFCRELFILLSELEMENT('f',$,$,$,#301,#300);\n")
    m = _m(tmp_path, model(box(120, "IFCWALL", "Wall W1", 0, 2000, 0, 8000,
                               200, 3000), door), "d.ifc")
    assert ic.run(m, m) == []


def test_reports(tmp_path):
    a, b = _m(tmp_path, STRUCT, "s.ifc"), _m(tmp_path, MEP, "m.ifc")
    hits = ic.run(a, b)
    assert ic.summary(hits) == [("Beams", "Duct", 1, 0),
                                ("Walls", "Pipe", 1, 0)]
    c = ic.to_csv(hits, str(tmp_path / "c.csv"))
    text = open(c, encoding="utf-8").read()
    assert "Beam B1" in text and "g100" in text
    bcf = ic.to_bcf(hits, str(tmp_path / "c.bcfzip"), "Clinic")
    with zipfile.ZipFile(bcf) as z:
        names = z.namelist()
        assert "bcf.version" in names
        markups = [n for n in names if n.endswith("markup.bcf")]
        assert len(markups) == 2
        vp = z.read(markups[0].replace("markup.bcf", "viewpoint.bcfv"))
        assert b'IfcGuid="g' in vp
    rows = ic.plain(hits)
    assert rows[0]["n"] == 1 and rows[0]["kind"] == "hard"
