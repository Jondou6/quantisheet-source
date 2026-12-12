"""Starter trade packs: ready-made assemblies for drywall, framing, concrete
and flooring, written the way a trade estimator would build them in a
formula-driven assembly tool (stud spacing, sheet sizes, waste, mud and
tape by level of finish, rebar by spacing, flooring cartons...).

Each pack is a list of ordinary assemblies (see app/assemblies.py), so
everything about them can be changed in the Assembly Editor. Installing a
pack copies its assemblies into your library (~/.quantisheet/
assemblies.json); a pack assembly you already changed is kept unless you
ask to replace it.

Prices and labor hours are starting points (US averages, Dec 2026) - put
your own in, or price the parts from a cost book by their cost code.
Every property is a plain number so a formula can use it; a yes/no
property is 1 or 0.
"""
import copy

PACK_VERSION = 1


def _p(name, unit, qty, cost=0.0, labor=0.0, code=""):
    part = {"name": name, "unit": unit, "qty": qty, "cost": cost,
            "labor": labor, "fv": 2}
    if code:
        part["code"] = code
    return part


def _a(pack, name, measure, csi, color, props, parts, notes=""):
    a = {"name": name, "measure": measure, "trade": pack, "csi": csi,
         "color": color, "props": props, "parts": parts, "pack": pack,
         "pack_version": PACK_VERSION}
    if notes:
        a["notes"] = notes
    return a


# mud by level of finish (USG: ~138 lb all-purpose per 1,000 sf at level 4)
_MUD_FACTOR = ("(0.6 if Finish_Level <= 2 else 0.85 if Finish_Level == 3 "
               "else 1.35 if Finish_Level >= 5 else 1)")

DRYWALL = [
    _a("Drywall", "Drywall - Wall Board 5/8\" Type X, Taped (by level)",
       "length", "09 29 00", [0.85, 0.25, 0.25],
       {"Height": 10, "Sides": 2, "Layers": 1, "Sheet Width": 4,
        "Sheet Length": 12, "Waste": 10, "Finish Level": 4,
        "Outside Corners": 0},
       [_p("Board Area", "sf", "Length*Height*Sides*Layers", 0, 0),
        _p("Drywall Sheets", "ea",
           "ceil(Board_Area/(Sheet_Width*Sheet_Length)*(1+Waste/100))",
           19.40, 0.38),
        _p("Drywall Screws 1-5/8\"", "lb",
           "roundup(Board_Area/300, 1)", 7.10),
        _p("Joint Tape (500 ft roll)", "roll",
           "ceil(Length*Height*Sides*0.37/500) if Finish_Level >= 2 else 0",
           6.25),
        _p("Joint Compound (4.5 gal pail)", "pail",
           f"ceil(Length*Height*Sides*0.138*{_MUD_FACTOR}/61.7) "
           "if Finish_Level >= 1 else 0", 21.50),
        _p("Corner Bead (10 ft)", "ea",
           "Outside_Corners*ceil(Height/10)", 3.40, 0.15),
        _p("Tape & Finish Labor", "sf",
           "Length*Height*Sides if Finish_Level >= 1 else 0", 0, 0.011)],
       notes="Finish Level 0-5 sets the mud (level 5 uses about a third "
             "more than level 4). Sides 1 or 2; Layers for double-layer "
             "rated walls."),
    _a("Drywall", "Drywall - Ceiling Board 5/8\" on Framing", "area",
       "09 29 00", [0.95, 0.55, 0.55],
       {"Sheet Width": 4, "Sheet Length": 12, "Waste": 12,
        "Finish Level": 4},
       [_p("Drywall Sheets", "ea",
           "ceil(Area/(Sheet_Width*Sheet_Length)*(1+Waste/100))",
           19.40, 0.48),
        _p("Drywall Screws 1-5/8\"", "lb", "roundup(Area*1.25/300, 1)",
           7.10),
        _p("Joint Tape (500 ft roll)", "roll", "ceil(Area*0.37/500)",
           6.25),
        _p("Joint Compound (4.5 gal pail)", "pail",
           f"ceil(Area*0.138*{_MUD_FACTOR}/61.7)", 21.50),
        _p("Trim at Walls (L-bead)", "lf", "Perimeter", 0.55, 0.02),
        _p("Tape & Finish Labor", "sf", "Area", 0, 0.014)],
       notes="Ceilings take more screws (12\" o.c. field) and more "
             "hanging time than walls."),
    _a("Drywall", "Drywall - Furring on Masonry, 1 Side", "length",
       "09 22 16", [0.8, 0.4, 0.2],
       {"Height": 10, "Spacing": 16, "Sheet Width": 4, "Sheet Length": 10,
        "Waste": 10, "Finish Level": 4},
       [_p("Hat Channel 7/8\" (12 ft)", "ea",
           "(ceil(Length*12/Spacing)+1)*ceil(Height/12)", 6.90, 0.12),
        _p("Concrete Fasteners", "ea",
           "ceil(Height*12/24)*(ceil(Length*12/Spacing)+1)", 0.28),
        _p("Drywall Sheets", "ea",
           "ceil(Length*Height/(Sheet_Width*Sheet_Length)*(1+Waste/100))",
           19.40, 0.38),
        _p("Drywall Screws 1-1/4\"", "lb", "roundup(Length*Height/300, 1)",
           7.10),
        _p("Joint Tape (500 ft roll)", "roll",
           "ceil(Length*Height*0.37/500)", 6.25),
        _p("Joint Compound (4.5 gal pail)", "pail",
           f"ceil(Length*Height*0.138*{_MUD_FACTOR}/61.7)", 21.50),
        _p("Tape & Finish Labor", "sf", "Length*Height", 0, 0.011)]),
    _a("Drywall", "Drywall - Soffit / Bulkhead", "length", "09 29 00",
       [0.7, 0.3, 0.5],
       {"Width": 2, "Drop": 2, "Waste": 15, "Finish Level": 4},
       [_p("Board Area", "sf", "Length*(Width+Drop*2)", 0, 0),
        _p("Metal Stud & Track 3-5/8\"", "lf",
           "Length*4 + ceil(Length*12/16)*(Width+Drop)", 1.05, 0.03),
        _p("Drywall Sheets", "ea", "ceil(Board_Area/48*(1+Waste/100))",
           19.40, 0.55),
        _p("Corner Bead (10 ft)", "ea", "ceil(Length*2/10)", 3.40, 0.15),
        _p("Joint Compound (4.5 gal pail)", "pail",
           f"ceil(Board_Area*0.16*{_MUD_FACTOR}/61.7)", 21.50),
        _p("Tape & Finish Labor", "sf", "Board_Area", 0, 0.018)]),
]

FRAMING = [
    _a("Framing", "Wood Wall - 2x4 Studs, Double Top Plate", "length",
       "06 11 00", [0.75, 0.5, 0.15],
       {"Height": 9, "Spacing": 16, "Plates": 3, "Corners and Tees": 1,
        "Openings": 0, "Header Length": 3.5, "Waste": 10},
       [_p("Studs 2x4 (precut to height)", "ea",
           "ceil(Length*12/Spacing)+1+Segments+Corners_and_Tees*2"
           "+Openings*4", 4.85, 0.12),
        _p("Plates 2x4 (16 ft)", "ea",
           "ceil(Length*Plates/16*(1+Waste/100))", 9.60, 0.10),
        _p("Headers 2x10 (doubled)", "lf",
           "Openings*(Header_Length+0.5)*2", 2.45, 0.05),
        _p("Fire Blocking 2x4", "lf",
           "Length*(1+Waste/100) if Height > 10 else 0", 0.60, 0.03),
        _p("Framing Nails 16d", "lb", "roundup(Length*0.12, 1)", 2.40)],
       notes="Studs: one every Spacing inches plus one to close each run, "
             "two at each corner or tee, and kings and jacks at each "
             "opening. Walls over 10 ft get a row of fire blocking."),
    _a("Framing", "Wood Wall - 2x6 Exterior with Sheathing & Wrap",
       "length", "06 11 00", [0.65, 0.4, 0.1],
       {"Height": 9, "Spacing": 16, "Plates": 3, "Corners and Tees": 1,
        "Openings": 0, "Header Length": 3.5, "Waste": 10},
       [_p("Studs 2x6 (precut to height)", "ea",
           "ceil(Length*12/Spacing)+1+Segments+Corners_and_Tees*2"
           "+Openings*4", 7.90, 0.14),
        _p("Plates 2x6 (16 ft)", "ea",
           "ceil(Length*Plates/16*(1+Waste/100))", 15.80, 0.11),
        _p("Headers 2x12 (doubled)", "lf",
           "Openings*(Header_Length+0.5)*2", 3.40, 0.06),
        _p("OSB Sheathing 7/16\" (4x8)", "ea",
           "ceil(Length*Height/32*(1+Waste/100))", 16.50, 0.30),
        _p("House Wrap", "sf", "Length*Height*1.1", 0.18, 0.004),
        _p("Framing Nails 16d", "lb", "roundup(Length*0.15, 1)", 2.40),
        _p("Sheathing Nails 8d", "lb", "roundup(Length*Height/100, 1)",
           2.60)]),
    _a("Framing", "Metal Stud Wall - 3-5/8\" 20 ga", "length",
       "09 22 16", [0.6, 0.6, 0.65],
       {"Height": 10, "Spacing": 16, "Openings": 0, "Waste": 5},
       [_p("Studs 3-5/8\" 20 ga (cut to height)", "ea",
           "ceil(Length*12/Spacing)+1+Segments+Openings*2", 7.10, 0.10),
        _p("Track 3-5/8\" 20 ga", "lf", "Length*2*(1+Waste/100)", 1.20,
           0.02),
        _p("Bridging Channel 3/4\"", "lf",
           "Length*max(0, ceil(Height/5)-1)", 0.65, 0.02),
        _p("Framing Screws #8 Pan Head", "ea",
           "(ceil(Length*12/Spacing)+1)*4", 0.03),
        _p("Powder Fasteners at Track", "ea", "ceil(Length*12/24)*2", 0.35)],
       notes="Bridging: a row every 5 ft of height above the first."),
    _a("Framing", "Floor Joists 2x10 @ Spacing with 3/4\" Subfloor", "area",
       "06 11 00", [0.55, 0.35, 0.1],
       {"Span": 14, "Spacing": 16, "Hung Joists": 1, "Waste": 10},
       [_p("Joists 2x10", "ea", "ceil(Area/Span*12/Spacing)+1", 0, 0),
        _p("Joist Lumber 2x10", "lf", "Joists_2x10*(Span+1)", 2.45, 0.03),
        _p("Rim Board", "lf", "Perimeter*(1+Waste/100)", 3.10, 0.05),
        _p("Joist Hangers", "ea", "Joists_2x10*2 if Hung_Joists else 0",
           2.15, 0.08),
        _p("Blocking 2x10", "lf",
           "max(0, ceil(Span/8)-1)*Area/Span", 2.45, 0.04),
        _p("Subfloor 3/4\" T&G (4x8)", "ea",
           "ceil(Area/32*(1+Waste/100))", 38.50, 0.35),
        _p("Subfloor Adhesive (28 oz)", "tube", "ceil(Area/60)", 7.80)],
       notes="Span is the joist length in feet. Set Hung Joists to 0 when "
             "joists bear on a beam or wall instead of hangers."),
    _a("Framing", "Roof Sheathing & Underlayment (by pitch)", "area",
       "06 16 00", [0.45, 0.3, 0.2],
       {"Pitch": 6, "Waste": 10},
       [_p("Roof Area (on slope)", "sf", "Area*sqrt(144+Pitch**2)/12",
           0, 0),
        _p("OSB Roof Sheathing 1/2\" (4x8)", "ea",
           "ceil(Roof_Area_on_slope/32*(1+Waste/100))", 19.80, 0.32),
        _p("Synthetic Underlayment (10 sq roll)", "roll",
           "ceil(Roof_Area_on_slope*1.1/1000)", 115.0, 1.5),
        _p("Drip Edge (10 ft)", "ea", "ceil(Perimeter/10)", 8.20, 0.1),
        _p("H-Clips", "ea", "ceil(Roof_Area_on_slope/32)*2", 0.20)],
       notes="Measure the roof's plan area; Pitch is the rise in inches "
             "per 12 and turns plan area into area on the slope."),
]

CONCRETE = [
    _a("Concrete", "Slab on Grade - by Thickness, Mesh or Rebar", "area",
       "03 30 00", [0.55, 0.55, 0.55],
       {"Thickness": 4, "Base Stone": 4, "Waste": 5, "Vapor Barrier": 1,
        "Rebar Spacing": 0, "Joint Spacing": 12},
       [_p("Concrete 4000 psi", "cy",
           "roundup(Area*Thickness/12/27*(1+Waste/100), 0.25)", 172.0, 0,
           "03 31 00"),
        _p("Base Stone (#57)", "ton",
           "roundup(Area*Base_Stone/12/27*1.4, 0.5)", 32.0, 0.25),
        _p("Vapor Barrier 15 mil", "sf",
           "Area*1.1 if Vapor_Barrier else 0", 0.21, 0.002),
        _p("Welded Wire Mesh 6x6 W2.9", "sf",
           "Area*1.1 if Rebar_Spacing == 0 else 0", 0.38, 0.004),
        _p("Rebar #4 (both ways)", "lf",
           "2*Area*12/Rebar_Spacing*1.1 if Rebar_Spacing > 0 else 0", 0.95,
           0.012),
        _p("Rebar Chairs", "ea",
           "ceil(Area/16) if Rebar_Spacing > 0 else ceil(Area/25)", 0.30),
        _p("Edge Form", "lf", "Perimeter", 1.80, 0.05),
        _p("Saw-Cut Control Joints", "lf", "Area*2/Joint_Spacing", 0.85,
           0.01),
        _p("Place, Finish & Cure", "sf", "Area", 0.12, 0.022)],
       notes="Rebar Spacing 0 uses welded wire mesh; set it to 12, 16 or "
             "18 for #4 bars both ways. Joint Spacing in feet (24 to 36 "
             "times the thickness in inches is the usual rule)."),
    _a("Concrete", "Continuous Footing", "length", "03 30 00",
       [0.45, 0.45, 0.5],
       {"Width": 24, "Depth": 12, "Long Bars": 3, "Dowel Spacing": 24,
        "Waste": 5},
       [_p("Excavation", "cy",
           "roundup(Length*(Width/12+1)*(Depth/12+0.5)/27, 0.5)", 0, 0.08),
        _p("Concrete 3000 psi", "cy",
           "roundup(Length*Width/12*Depth/12/27*(1+Waste/100), 0.25)",
           165.0, 0.0, "03 31 00"),
        _p("Footing Forms (both sides)", "sfca", "Length*Depth/12*2", 2.10,
           0.09),
        _p("Rebar #5 Continuous (10% laps)", "lf",
           "Length*Long_Bars*1.1", 1.35, 0.012),
        _p("Dowels #4 x 4 ft", "ea", "ceil(Length*12/Dowel_Spacing)+1",
           3.80, 0.05)]),
    _a("Concrete", "Foundation Wall - Formed", "length", "03 30 00",
       [0.4, 0.4, 0.45],
       {"Height": 8, "Thickness": 8, "Vertical Spacing": 16,
        "Horizontal Spacing": 24, "Waste": 5},
       [_p("Concrete 4000 psi", "cy",
           "roundup(Length*Height*Thickness/12/27*(1+Waste/100), 0.25)",
           172.0, 0.0, "03 31 00"),
        _p("Wall Forms (both faces)", "sfca", "Length*Height*2", 2.60,
           0.11),
        _p("Vertical Rebar #5", "lf",
           "(ceil(Length*12/Vertical_Spacing)+1)*(Height+1)", 1.35, 0.012),
        _p("Horizontal Rebar #5", "lf",
           "ceil(Height*12/Horizontal_Spacing)*Length*1.1", 1.35, 0.012),
        _p("Form Ties", "ea", "ceil(Length*Height/4)", 1.10),
        _p("Dampproofing", "sf", "Length*Height", 0.45, 0.006)]),
    _a("Concrete", "Spread Footing (each)", "count", "03 30 00",
       [0.5, 0.4, 0.4],
       {"Footing Width": 3, "Footing Length": 3, "Depth": 12,
        "Bar Spacing": 12, "Waste": 5},
       [_p("Concrete 3000 psi", "cy",
           "roundup(Count*Footing_Width*Footing_Length*Depth/12/27"
           "*(1+Waste/100), 0.25)", 165.0, 0.0, "03 31 00"),
        _p("Footing Forms", "sfca",
           "Count*(Footing_Width+Footing_Length)*2*Depth/12", 2.10, 0.09),
        _p("Rebar #5 Mat (both ways)", "lf",
           "Count*((ceil(Footing_Width*12/Bar_Spacing)+1)*Footing_Length"
           "+(ceil(Footing_Length*12/Bar_Spacing)+1)*Footing_Width)",
           1.35, 0.012),
        _p("Excavation", "cy",
           "roundup(Count*(Footing_Width+1)*(Footing_Length+1)"
           "*(Depth/12+0.5)/27, 0.5)", 0, 0.08)]),
    _a("Concrete", "Sidewalk - 4\" Broom Finish", "area", "32 13 13",
       [0.65, 0.65, 0.6],
       {"Thickness": 4, "Joint Spacing": 5, "Expansion Joint Every": 30,
        "Waste": 5},
       [_p("Concrete 4000 psi Air-Entrained", "cy",
           "roundup(Area*Thickness/12/27*(1+Waste/100), 0.25)", 178.0, 0.0,
           "03 31 00"),
        _p("Base Stone", "ton", "roundup(Area*4/12/27*1.4, 0.5)", 32.0,
           0.25),
        _p("Edge Form", "lf", "Perimeter", 1.80, 0.05),
        _p("Tooled Control Joints", "lf", "Area/Joint_Spacing", 0, 0.01),
        _p("Expansion Joint Filler", "lf",
           "Area/Expansion_Joint_Every", 1.25, 0.02),
        _p("Place, Broom Finish & Cure", "sf", "Area", 0.10, 0.028)]),
]

FLOORING = [
    _a("Flooring", "Carpet Tile 24\" with Rubber Base", "area", "09 68 13",
       [0.25, 0.45, 0.75],
       {"Tile Size": 24, "Tiles per Carton": 12, "Waste": 5,
        "Door Openings": 1, "Base": 1},
       [_p("Carpet Tiles", "ea",
           "ceil(Area/((Tile_Size/12)**2)*(1+Waste/100))", 0, 0),
        _p("Carpet Tile Cartons", "carton",
           "ceil(Carpet_Tiles/Tiles_per_Carton)", 165.0, 0.30),
        _p("Pressure-Sensitive Adhesive", "gal", "ceil(Area/250)", 38.0),
        _p("Rubber Base 4\"", "lf",
           "max(0, Perimeter-Door_Openings*3)*(1+Waste/100) if Base else 0",
           1.35, 0.04),
        _p("Base Adhesive (30 oz)", "tube",
           "ceil(max(0, Perimeter-Door_Openings*3)/40) if Base else 0",
           6.50),
        _p("Floor Prep", "sf", "Area", 0.05, 0.004)],
       notes="Base runs the room's perimeter less 3 ft at each door."),
    _a("Flooring", "Broadloom Carpet 12 ft with Pad", "area", "09 68 16",
       [0.35, 0.35, 0.7],
       {"Waste": 12, "Seam Every": 12},
       [_p("Carpet", "sy", "ceil(Area/9*(1+Waste/100))", 28.0, 0.12),
        _p("Pad 7/16\" 8 lb", "sy", "ceil(Area/9*(1+Waste/100))", 5.20,
           0.03),
        _p("Tack Strip", "lf", "Perimeter", 0.22, 0.01),
        _p("Seam Tape", "lf", "max(0, Area/Seam_Every)", 0.45, 0.02),
        _p("Transition Strips", "ea", "1", 18.0, 0.25)]),
    _a("Flooring", "Luxury Vinyl Plank (glue-down)", "area", "09 65 19",
       [0.2, 0.6, 0.35],
       {"Box SF": 23.6, "Waste": 8, "Diagonal": 0, "Door Openings": 1},
       [_p("LVP Boxes", "box",
           "ceil(Area*(1+(Waste+(7 if Diagonal else 0))/100)/Box_SF)",
           79.0, 0.0),
        _p("Install LVP", "sf", "Area", 0, 0.025),
        _p("Flooring Adhesive (4 gal)", "pail", "ceil(Area/600)", 118.0),
        _p("Skim Coat Floor Prep", "sf", "Area", 0.18, 0.006),
        _p("Transitions", "ea", "Door_Openings", 22.0, 0.3)],
       notes="Diagonal 1 adds 7% waste for a diagonal layout."),
    _a("Flooring", "Porcelain Tile 12x24 Thinset", "area", "09 30 13",
       [0.85, 0.75, 0.35],
       {"Waste": 10, "Thinset Coverage": 60, "Grout Coverage": 120,
        "Membrane": 1, "Cove Base": 0},
       [_p("Porcelain Tile", "sf", "ceil(Area*(1+Waste/100))", 4.25, 0.09),
        _p("Thinset (50 lb bag)", "bag", "ceil(Area/Thinset_Coverage)",
           24.0),
        _p("Grout (25 lb bag)", "bag", "ceil(Area/Grout_Coverage)", 28.0,
           0.2),
        _p("Crack Isolation Membrane", "sf",
           "Area*1.05 if Membrane else 0", 1.10, 0.01),
        _p("Tile Cove Base", "lf",
           "Perimeter*(1+Waste/100) if Cove_Base else 0", 8.50, 0.12)],
       notes="Thinset coverage is sf per bag (large tile with a 1/2\" "
             "notch covers about 60)."),
    _a("Flooring", "Rubber Base 4\" (by length)", "length", "09 65 13",
       [0.3, 0.3, 0.3],
       {"Waste": 5, "Outside Corners": 0},
       [_p("Rubber Base 4\"", "lf", "Length*(1+Waste/100)", 1.35, 0.04),
        _p("Preformed Outside Corners", "ea", "Outside_Corners", 2.10,
           0.05),
        _p("Base Adhesive (30 oz)", "tube", "ceil(Length/40)", 6.50)]),
    _a("Flooring", "Self-Leveling Underlayment", "area", "03 54 16",
       [0.6, 0.5, 0.3],
       {"Depth": 0.25, "Bag Coverage at 1/8 in": 50, "Waste": 5},
       [_p("Primer", "gal", "ceil(Area/300)", 42.0, 0.0),
        _p("Self-Leveler (50 lb bag)", "bag",
           "ceil(Area*(Depth/0.125)/Bag_Coverage_at_1_8_in*(1+Waste/100))",
           46.0, 0.15),
        _p("Mix & Pour Labor", "sf", "Area", 0, 0.008)],
       notes="Depth in inches."),
]

PACKS = {"Drywall": DRYWALL, "Framing": FRAMING, "Concrete": CONCRETE,
         "Flooring": FLOORING}

BLURB = {
    "Drywall": "Wall and ceiling board by sheet size, screws, tape and mud "
               "by level of finish, corner bead, furring and soffits",
    "Framing": "Wood and metal stud walls by spacing with plates, headers "
               "and blocking; floor joists with subfloor; roof sheathing "
               "by pitch",
    "Concrete": "Slabs with mesh or rebar by spacing, footings, formed "
                "walls, spread footings and sidewalks",
    "Flooring": "Carpet tile by carton, broadloom, LVP by box, porcelain "
                "tile with thinset and grout, base and floor leveler",
}


def packs():
    """{pack name: [assembly, ...]} - copies, safe to change."""
    return {k: copy.deepcopy(v) for k, v in PACKS.items()}


def installed(lib=None):
    """{pack: how many of its assemblies are already in your library}."""
    if lib is None:
        from . import assemblies
        lib = assemblies.library()
    return {k: sum(1 for a in v if a["name"] in lib)
            for k, v in PACKS.items()}


def install(names, replace=False, lib=None):
    """Copy the named packs into your library. An assembly already there
    with changes of yours is kept unless replace=True. Returns
    (added, kept) counts."""
    from . import assemblies
    if lib is None:
        lib = assemblies.library()
    add, kept = [], 0
    for n in names:
        for a in PACKS.get(n, []):
            have = lib.get(a["name"])
            if have is not None and not replace and have != a:
                kept += 1
                continue
            add.append(copy.deepcopy(a))
    if add:
        assemblies.save_many_to_library(add)
    return len(add), kept
