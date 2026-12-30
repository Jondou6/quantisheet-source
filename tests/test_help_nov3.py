"""Nov 3: Help Center, What's New and the tour cover Select Text / Copy
as Table, Report an Issue and the Package Tracker."""
import json
import os

from app import helpcenter, tour
from rival_names import NAMES


def _text(i):
    t = next(t for t in helpcenter.T if t["id"] == i)
    assert len(t["steps"]) >= 3 and t["tips"] and t["try"]
    return " ".join([t["goal"]] + t["steps"] + t["tips"])


def test_new_tutorials():
    for i, words in (("copytext", ["Select Text", "Ctrl+C", "Ctrl+A",
                                   "Copy as Table", "Ctrl+Shift+C", "OCR"]),
                     ("reportissue", ["Report an Issue", "Retake",
                                      "Attach this drawing", "Send",
                                      "Don't Ask About Freezes"]),
                     ("packages", ["Package Tracker", "Track", "LATE",
                                   "Change Carrier"])):
        s = _text(i)
        assert all(w in s for w in words), (i, words)


def test_shortcuts_and_tour():
    keys = dict(helpcenter.SHORTCUTS)
    assert keys["Select Text tool"] == "I"
    assert "Ctrl+Shift+C" in keys["Copy a schedule for Excel"]
    assert any("Select Text" in s[2] and "Package Tracker" in s[2]
               for s in tour.STOPS)


def test_whats_new_106():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.0.6"]
    for w in ("Select Text", "Report an Issue", "Package Tracker", "pan"):
        assert w in s
    assert not any(n in s for n in NAMES)


def test_whats_new_111():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.1"]
    for w in ("opened it twice", "Quick bar", "Service tab", "Back Office",
              "Check for Updates Now", "Also new since 1.0.6"):
        assert w in s
    assert not any(n in s for n in NAMES)
    from app import __version__
    assert __version__ == "1.1.77"


def test_whats_new_1165():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    d = json.load(open(p, encoding="utf-8"))
    s = d["1.1.65"]
    assert "@" not in s
    for w in ("Export To > Excel", "rows and columns", "check register",
              "real dates", "Make Searchable (OCR)",
              "PDF Tools > Pages > Export to Excel", "v1.1.65"):
        assert w in s
    for bad in (*NAMES, "Chief", "Beta",
                "Consensus", "Dougherty", "hotmail", "Debbie"):
        assert bad not in s


def test_whats_new_112():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.2"]
    for w in ("PDF Management", "sales tax", "rounds the normal way",
              "takeoff line", "Stop Now", "have not yet been reviewed"):
        assert w in s
    for w in (*NAMES, "XER", "Manual J"):
        assert w not in s
    root = os.path.dirname(os.path.dirname(helpcenter.__file__))
    notes = open(os.path.join(root, "docs", "TEAM_NOTES_1.1.2.txt"),
                 encoding="utf-8").read()
    assert notes.startswith("QuantiSheet 1.1.2\n")
    assert "quantisheet-source/tree/v1.1.2" in notes


def test_whats_new_113():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.3"]
    for w in ("Auto Takeoff rooms", "pen by pen", "pay application",
              "still a draft to check"):
        assert w in s
    for w in (*NAMES, "XER", "Manual J"):
        assert w not in s
    root = os.path.dirname(os.path.dirname(helpcenter.__file__))
    notes = open(os.path.join(root, "docs", "TEAM_NOTES_1.1.3.txt"),
                 encoding="utf-8").read()
    assert notes.startswith("QuantiSheet 1.1.3\n")
    assert "quantisheet-source/tree/v1.1.3" in notes


def test_whats_new_114():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.4"]
    for w in ("Exclusions side by side", "ONLY ONE", "License expires",
              "Show Source", "word for word", "nothing leaves the computer",
              "still a draft to check"):
        assert w in s
    for w in (*NAMES, "XER", "Manual J",
              "Model Cloud", "Forma"):
        assert w not in s
    root = os.path.dirname(os.path.dirname(helpcenter.__file__))
    notes = open(os.path.join(root, "docs", "TEAM_NOTES_1.1.4.txt"),
                 encoding="utf-8").read()
    assert notes.startswith("QuantiSheet 1.1.4\n")
    assert "quantisheet-source/tree/v1.1.4" in notes


def test_whats_new_115():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.5"]
    for w in ("Variance", "HIGH or LOW", "A blank is not $0.00",
              "no estimate", "to the cent", "Scope item",
              "Project-wide lines", "update it so bidders see",
              "Bid Board", "Go / No-Go", "Fill From the Job and Sign",
              "never kept or filled", "not a certificate signature",
              "encrypted for your Windows account"):
        assert w in s
    for w in (*NAMES, "XER", "Manual J",
              "Model Cloud", "Forma"):
        assert w not in s
    root = os.path.dirname(os.path.dirname(helpcenter.__file__))
    notes = open(os.path.join(root, "docs", "TEAM_NOTES_1.1.5.txt"),
                 encoding="utf-8").read()
    assert notes.startswith("QuantiSheet 1.1.5\n")
    assert "quantisheet-source/tree/v1.1.5" in notes


def test_whats_new_1120():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.20"]
    for w in ("Watch Plan Folder", "Open Plan Set in QuantiSheet",
              "Bid Submittal Checklist"):
        assert w in s
    for bad in (*NAMES, "Repro", "template program", "HMB"):
        assert bad not in s
    root = os.path.dirname(os.path.dirname(helpcenter.__file__))
    notes = open(os.path.join(root, "docs", "TEAM_NOTES_1.1.20.txt"),
                 encoding="utf-8").read()
    assert notes.startswith("QuantiSheet 1.1.20\n")
    assert "quantisheet-source/tree/v1.1.20" in notes


def test_whats_new_1119():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.19"]
    assert "Rotate All" in s and "blank" in s
    root = os.path.dirname(os.path.dirname(helpcenter.__file__))
    notes = open(os.path.join(root, "docs", "TEAM_NOTES_1.1.19.txt"),
                 encoding="utf-8").read()
    assert notes.startswith("QuantiSheet 1.1.19\n")
    assert "quantisheet-source/tree/v1.1.19" in notes


def test_whats_new_1118():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.18"]
    for w in ("Fillable forms", "work out their own totals",
              "Video Tutorials"):
        assert w in s
    for bad in (*NAMES, "template program", "HMB",
                "Harbor", "Metro"):
        assert bad not in s
    root = os.path.dirname(os.path.dirname(helpcenter.__file__))
    notes = open(os.path.join(root, "docs", "TEAM_NOTES_1.1.18.txt"),
                 encoding="utf-8").read()
    assert notes.startswith("QuantiSheet 1.1.18\n")
    assert "quantisheet-source/tree/v1.1.18" in notes


def test_whats_new_1117():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.17"]
    for w in ("Compare with Earlier Set", "Revision Log", "Bid Board",
              "four times faster", "click into a field"):
        assert w in s
    for bad in (*NAMES, "template program", "HMB", "Harbor", "Metro"):
        assert bad not in s
    root = os.path.dirname(os.path.dirname(helpcenter.__file__))
    notes = open(os.path.join(root, "docs", "TEAM_NOTES_1.1.17.txt"),
                 encoding="utf-8").read()
    assert notes.startswith("QuantiSheet 1.1.17\n")
    assert "quantisheet-source/tree/v1.1.17" in notes


def test_whats_new_1116():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.16"]
    for w in ("made searchable first", "1/8", "in the estimate once"):
        assert w in s
    for bad in (*NAMES, "template program", "HMB", "Harbor", "Metro"):
        assert bad not in s
    root = os.path.dirname(os.path.dirname(helpcenter.__file__))
    notes = open(os.path.join(root, "docs", "TEAM_NOTES_1.1.16.txt"),
                 encoding="utf-8").read()
    assert notes.startswith("QuantiSheet 1.1.16\n")
    assert "quantisheet-source/tree/v1.1.16" in notes


def test_whats_new_1115():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.15"]
    for w in ("work notes", "scanned floor plans", "Export Bid Package",
              "Estimate panel follows"):
        assert w in s
    for bad in (*NAMES, "template program", "HMB", "Harbor", "Metro"):
        assert bad not in s
    root = os.path.dirname(os.path.dirname(helpcenter.__file__))
    notes = open(os.path.join(root, "docs", "TEAM_NOTES_1.1.15.txt"),
                 encoding="utf-8").read()
    assert notes.startswith("QuantiSheet 1.1.15\n")
    assert "quantisheet-source/tree/v1.1.15" in notes


def test_whats_new_1114():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.14"]
    for w in ("barbed wire", "twice as fast"):
        assert w in s
    root = os.path.dirname(os.path.dirname(helpcenter.__file__))
    notes = open(os.path.join(root, "docs", "TEAM_NOTES_1.1.14.txt"),
                 encoding="utf-8").read()
    assert notes.startswith("QuantiSheet 1.1.14\n")
    assert "quantisheet-source/tree/v1.1.14" in notes


def test_whats_new_1113():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.13"]
    for w in ("marked TYP", "Gate Openings", "Add to Estimate"):
        assert w in s
    root = os.path.dirname(os.path.dirname(helpcenter.__file__))
    notes = open(os.path.join(root, "docs", "TEAM_NOTES_1.1.13.txt"),
                 encoding="utf-8").read()
    assert notes.startswith("QuantiSheet 1.1.13\n")
    assert "quantisheet-source/tree/v1.1.13" in notes


def test_whats_new_1112():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.12"]
    for w in ("Keep a Copy and Start Fresh", "Check for Updates"):
        assert w in s
    root = os.path.dirname(os.path.dirname(helpcenter.__file__))
    notes = open(os.path.join(root, "docs", "TEAM_NOTES_1.1.12.txt"),
                 encoding="utf-8").read()
    assert notes.startswith("QuantiSheet 1.1.12\n")
    assert "quantisheet-source/tree/v1.1.12" in notes


def test_whats_new_1111():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.11"]
    for w in ("feeder tags", "One-line diagram", "marked TYP"):
        assert w in s
    root = os.path.dirname(os.path.dirname(helpcenter.__file__))
    notes = open(os.path.join(root, "docs", "TEAM_NOTES_1.1.11.txt"),
                 encoding="utf-8").read()
    assert notes.startswith("QuantiSheet 1.1.11\n")
    assert "quantisheet-source/tree/v1.1.11" in notes


def test_whats_new_1110():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.10"]
    for w in ("Microsoft Store copy", "No update is waiting",
              "updates come through the Store"):
        assert w in s
    root = os.path.dirname(os.path.dirname(helpcenter.__file__))
    notes = open(os.path.join(root, "docs", "TEAM_NOTES_1.1.10.txt"),
                 encoding="utf-8").read()
    assert notes.startswith("QuantiSheet 1.1.10\n")
    assert "quantisheet-source/tree/v1.1.10" in notes


def test_whats_new_119():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.9"]
    for w in ("symbol's drawn shape", "duct number in a circle",
              "lighter than the walls'", "keeps its floor"):
        assert w in s
    for w in (*NAMES, "XER", "Manual J",
              "Model Cloud", "Forma", "HMB", "Harbor", "Metro", "template program"):
        assert w not in s
    root = os.path.dirname(os.path.dirname(helpcenter.__file__))
    notes = open(os.path.join(root, "docs", "TEAM_NOTES_1.1.9.txt"),
                 encoding="utf-8").read()
    assert notes.startswith("QuantiSheet 1.1.9\n")
    assert "quantisheet-source/tree/v1.1.9" in notes


def test_whats_new_118():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.8"]
    for w in ("scanned plans", "two face lines", "partitions are kept",
              "without a warning", "casework or shelving"):
        assert w in s
    for w in (*NAMES, "XER", "Manual J",
              "Model Cloud", "Forma", "HMB", "Harbor", "Metro", "template program"):
        assert w not in s
    root = os.path.dirname(os.path.dirname(helpcenter.__file__))
    notes = open(os.path.join(root, "docs", "TEAM_NOTES_1.1.8.txt"),
                 encoding="utf-8").read()
    assert notes.startswith("QuantiSheet 1.1.8\n")
    assert "quantisheet-source/tree/v1.1.8" in notes


def test_whats_new_117():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.7"]
    for w in ("Work Notes Takeoff", "summary table", "keyed notes",
              "measured as drawn", "Choose Specification",
              "is not applied", "Nothing is added to your takeoff"):
        assert w in s
    for w in (*NAMES, "XER", "Manual J",
              "Model Cloud", "Forma", "HMB", "Harbor", "Metro", "template program",
              "the template program"):
        assert w not in s
    root = os.path.dirname(os.path.dirname(helpcenter.__file__))
    notes = open(os.path.join(root, "docs", "TEAM_NOTES_1.1.7.txt"),
                 encoding="utf-8").read()
    assert notes.startswith("QuantiSheet 1.1.7\n")
    assert "quantisheet-source/tree/v1.1.7" in notes


def test_whats_new_116():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.6"]
    for w in ("drawn solid on wall layers", "stall's door", "Auto Area",
              "2'-6", "quicker on dense sheets"):
        assert w in s
    for w in (*NAMES, "XER", "Manual J",
              "Model Cloud", "Forma", "HMB", "Harbor"):
        assert w not in s
    root = os.path.dirname(os.path.dirname(helpcenter.__file__))
    notes = open(os.path.join(root, "docs", "TEAM_NOTES_1.1.6.txt"),
                 encoding="utf-8").read()
    assert notes.startswith("QuantiSheet 1.1.6\n")
    assert "quantisheet-source/tree/v1.1.6" in notes


def test_whats_new_1121():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.21"]
    for w in ("Make Searchable", "graphic scale", "stations",
              "Wood Sheathing Helper", "NEW SSMH"):
        assert w in s
    for bad in (*NAMES, "Repro", "template program", "HMB",
                "Harbor", "Metro", "Dillon", "AECOM"):
        assert bad not in s
    root = os.path.dirname(os.path.dirname(helpcenter.__file__))
    notes = open(os.path.join(root, "docs", "TEAM_NOTES_1.1.21.txt"),
                 encoding="utf-8").read()
    assert notes.startswith("QuantiSheet 1.1.21\n")
    assert "quantisheet-source/tree/v1.1.21" in notes


def test_whats_new_1122():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.22"]
    for w in ("Reduced Size PDF", "Find Bid Terms",
              "Competition is manageable", "must hold"):
        assert w in s
    for bad in (*NAMES, "Repro", "template program", "HMB",
                "PlanHub", "Harbor", "Metro"):
        assert bad not in s
    root = os.path.dirname(os.path.dirname(helpcenter.__file__))
    notes = open(os.path.join(root, "docs", "TEAM_NOTES_1.1.22.txt"),
                 encoding="utf-8").read()
    assert notes.startswith("QuantiSheet 1.1.22\n")


def test_whats_new_1123():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.23"]
    for w in ("Rebar", "Beam / Header", "Column / Post", "Footing Size",
              "preliminary", "Metal Studs", "Structural Steel"):
        assert w in s
    for bad in (*NAMES, "Repro", "template program", "HMB",
                "Calcs.com", "ClearCalcs", "Harbor", "Metro"):
        assert bad not in s
    root = os.path.dirname(os.path.dirname(helpcenter.__file__))
    notes = open(os.path.join(root, "docs", "TEAM_NOTES_1.1.23.txt"),
                 encoding="utf-8").read()
    assert notes.startswith("QuantiSheet 1.1.23\n")


def test_whats_new_1124():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.24"]
    for w in ("Add to Estimate", "Manufacturers in Specs",
              "Manhole rehabilitation"):
        assert w in s
    for bad in (*NAMES, "Repro", "template program", "HMB",
                "PlanHub", "Calcs.com", "Dillon", "AECOM", "Harbor", "Metro"):
        assert bad not in s
    root = os.path.dirname(os.path.dirname(helpcenter.__file__))
    notes = open(os.path.join(root, "docs", "TEAM_NOTES_1.1.24.txt"),
                 encoding="utf-8").read()
    assert notes.startswith("QuantiSheet 1.1.24\n")


def test_whats_new_1125():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.25"]
    for w in ("Project Analysis", "Earthwork", "Drywall", "Paint",
              "not found", "newest addendum"):
        assert w in s
    for bad in (*NAMES, "Repro", "template program", "HMB",
                "PlanHub", "Calcs.com", "Dillon", "AECOM", "Harbor", "Metro"):
        assert bad not in s
    root = os.path.dirname(os.path.dirname(helpcenter.__file__))
    notes = open(os.path.join(root, "docs", "TEAM_NOTES_1.1.25.txt"),
                 encoding="utf-8").read()
    assert notes.startswith("QuantiSheet 1.1.25\n")


def test_whats_new_1126():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.26"]
    for w in ("Project Analysis", "Local AI", "Send to Bid Board",
              "Fill From Specs", "Only empty fields"):
        assert w in s
    for bad in (*NAMES, "Repro", "template program", "HMB",
                "PlanHub", "Calcs.com", "Dillon", "AECOM", "Harbor", "Metro"):
        assert bad not in s
    root = os.path.dirname(os.path.dirname(helpcenter.__file__))
    notes = open(os.path.join(root, "docs", "TEAM_NOTES_1.1.26.txt"),
                 encoding="utf-8").read()
    assert notes.startswith("QuantiSheet 1.1.26\n")


def test_whats_new_1127():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.27"]
    for w in ("3D Model Quantities", "IFC", "Ask the Project",
              "Draft Daily Log", "Check Submittal", "Risk Flags"):
        assert w in s
    for bad in (*NAMES, "Repro", "template program", "HMB",
                "PlanHub", "Calcs.com", "Dillon", "AECOM", "Harbor", "Metro"):
        assert bad not in s
    root = os.path.dirname(os.path.dirname(helpcenter.__file__))
    notes = open(os.path.join(root, "docs", "TEAM_NOTES_1.1.27.txt"),
                 encoding="utf-8").read()
    assert notes.startswith("QuantiSheet 1.1.27\n")


def test_whats_new_1128():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.28"]
    for w in ("password-protected", "Remove Security",
              "Signature Requests", "your own time"):
        assert w in s
    for bad in (*NAMES, "Repro", "template program", "HMB",
                "PlanHub", "Calcs.com", "Dillon", "AECOM", "Harbor", "Metro"):
        assert bad not in s
    root = os.path.dirname(os.path.dirname(helpcenter.__file__))
    notes = open(os.path.join(root, "docs", "TEAM_NOTES_1.1.28.txt"),
                 encoding="utf-8").read()
    assert notes.startswith("QuantiSheet 1.1.28\n")


def test_whats_new_1129():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.29"]
    for w in ("Features and How-To Guide", "read-only", "Auto Scale",
              "close up", "counted once", "QuantiSheet red"):
        assert w in s
    for bad in (*NAMES, "Repro", "template program", "HMB",
                "PlanHub", "Calcs.com", "Dillon", "AECOM", "Harbor", "Metro"):
        assert bad not in s
    root = os.path.dirname(os.path.dirname(helpcenter.__file__))
    notes = open(os.path.join(root, "docs", "TEAM_NOTES_1.1.29.txt"),
                 encoding="utf-8").read()
    assert notes.startswith("QuantiSheet 1.1.29\n")


def test_whats_new_1130():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.30"]
    for w in ("QuantiSheet red", "Done, won, ready and OK", "gray"):
        assert w in s
    for bad in (*NAMES, "Repro", "template program", "HMB",
                "PlanHub", "Calcs.com", "Dillon", "AECOM", "Harbor", "Metro"):
        assert bad not in s
    root = os.path.dirname(os.path.dirname(helpcenter.__file__))
    notes = open(os.path.join(root, "docs", "TEAM_NOTES_1.1.30.txt"),
                 encoding="utf-8").read()
    assert notes.startswith("QuantiSheet 1.1.30\n")
    assert "since 1.1.25" in notes and len(notes) < 4000
    for bad in ("Dillon", "AECOM", "Harbor", "HMB", "Metro"):
        assert bad not in notes


def test_whats_new_1131():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.31"]
    for w in ("original look", "teal-green", "splash"):
        assert w in s
    for bad in (*NAMES, "Repro", "template program", "HMB",
                "PlanHub", "Calcs.com", "Dillon", "AECOM", "Harbor", "Metro",
                "Consensus"):
        assert bad not in s


def test_whats_new_1132():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.32"]
    for w in ("Send with QuantiLink", "share links", "shared key"):
        assert w in s
    for bad in (*NAMES, "Repro", "template program", "HMB",
                "PlanHub", "Calcs.com", "Dillon", "AECOM", "Harbor", "Metro",
                "Consensus"):
        assert bad not in s


def test_whats_new_1133():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.33"]
    for w in ("export windows", "Export My Estimate", "Bid Summary",
              "Auto Scale"):
        assert w in s
    for bad in (*NAMES, "Repro", "template program", "HMB",
                "PlanHub", "Calcs.com", "Dillon", "AECOM", "Harbor", "Metro"):
        assert bad not in s


def test_whats_new_1134():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.34"]
    for w in ("Faster OCR", "Auto Scale", "smaller program", "v1.1.34"):
        assert w in s
    for bad in (*NAMES, "Repro", "template program", "HMB",
                "PlanHub", "Calcs.com", "Dillon", "AECOM", "Harbor", "Metro",
                "Consensus"):
        assert bad not in s


def test_whats_new_1135():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.35"]
    for w in ("SCALE: NONE", "who pressed Send",
              "Send Error Reports Automatically", "v1.1.35"):
        assert w in s
    for bad in (*NAMES, "Repro", "template program", "HMB",
                "PlanHub", "Calcs.com", "Dillon", "AECOM", "Harbor", "Metro",
                "Consensus"):
        assert bad not in s


def test_whats_new_1136():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.36"]
    for w in ("Terms of Service (version 1.1)", "clickable",
              "browser add-on", "v1.1.36"):
        assert w in s
    for bad in (*NAMES, "Repro", "template program", "HMB",
                "PlanHub", "Calcs.com", "Dillon", "AECOM", "Harbor", "Metro",
                "Consensus", "Chrome", "Edge"):
        assert bad not in s


def test_whats_new_1137():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.37"]
    for w in ("browser add-on", "v1.1.37"):
        assert w in s
    for bad in (*NAMES, "Repro", "template program", "HMB",
                "PlanHub", "Calcs.com", "Dillon", "AECOM", "Harbor", "Metro",
                "Consensus", "Chrome", "Edge", "Brave"):
        assert bad not in s


def test_whats_new_1138():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.38"]
    for w in ("browser add-on", "v1.1.38"):
        assert w in s
    for bad in (*NAMES, "Repro", "template program", "HMB",
                "PlanHub", "Calcs.com", "Dillon", "AECOM", "Harbor", "Metro",
                "Consensus", "Chrome", "Edge", "Brave"):
        assert bad not in s


def test_whats_new_1139():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.39"]
    for w in ("browser add-on", "Ctrl+Z", "v1.1.39"):
        assert w in s
    for bad in (*NAMES, "Repro", "template program", "HMB",
                "PlanHub", "Calcs.com", "Dillon", "AECOM", "Harbor", "Metro",
                "Consensus", "Chrome", "Edge", "Brave"):
        assert bad not in s


def test_whats_new_1140():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.40"]
    for w in ("Outlook", "drag", "v1.1.40"):
        assert w in s
    for bad in (*NAMES, "Repro", "template program", "HMB",
                "PlanHub", "Calcs.com", "Dillon", "AECOM", "Harbor", "Metro",
                "Consensus", "Chrome", "Edge", "Brave"):
        assert bad not in s


def test_whats_new_1141():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.41"]
    for w in ("browser add-on", "Cut-outs", "v1.1.41"):
        assert w in s
    for bad in (*NAMES, "Repro", "template program", "HMB",
                "PlanHub", "Calcs.com", "Dillon", "AECOM", "Harbor", "Metro",
                "Consensus", "Chrome", "Edge", "Brave"):
        assert bad not in s


def test_whats_new_1142():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.42"]
    for w in ("Outlook", "colour", "v1.1.42"):
        assert w in s
    for bad in (*NAMES, "Repro", "template program", "HMB",
                "PlanHub", "Calcs.com", "Dillon", "AECOM", "Harbor", "Metro",
                "Consensus", "Chrome", "Edge", "Brave"):
        assert bad not in s


def test_whats_new_1143():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.43"]
    for w in ("whole email", "Outlook", "v1.1.43"):
        assert w in s
    for bad in (*NAMES, "Repro", "template program", "HMB",
                "PlanHub", "Calcs.com", "Dillon", "AECOM", "Harbor", "Metro",
                "Consensus", "Chrome", "Edge", "Brave"):
        assert bad not in s


def test_whats_new_1144():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.44"]
    for w in ("half-sent", "never touched", "v1.1.44"):
        assert w in s
    for bad in (*NAMES, "Repro", "template program", "HMB",
                "PlanHub", "Calcs.com", "Dillon", "AECOM", "Harbor", "Metro",
                "Consensus", "Chrome", "Edge", "Brave"):
        assert bad not in s


def test_whats_new_1145():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.45"]
    for w in ("Zipped bid sets", ".zip", "new Outlook", "v1.1.45"):
        assert w in s
    for bad in (*NAMES, "Repro", "template program", "HMB",
                "PlanHub", "Calcs.com", "Dillon", "AECOM", "Harbor", "Metro",
                "Consensus", "Chrome", "Edge", "Brave"):
        assert bad not in s


def test_whats_new_1146():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.46"]
    for w in ("new Outlook", "promise", "Explorer", "v1.1.46"):
        assert w in s
    for bad in (*NAMES, "Repro", "template program", "HMB",
                "PlanHub", "Calcs.com", "Dillon", "AECOM", "Harbor", "Metro",
                "Consensus", "Chrome", "Edge", "Brave"):
        assert bad not in s


def test_whats_new_1147():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.47"]
    for w in ("Saved emails", ".eml", "File > Open", "v1.1.47"):
        assert w in s
    for bad in (*NAMES, "Repro", "template program", "HMB",
                "PlanHub", "Calcs.com", "Dillon", "AECOM", "Harbor", "Metro",
                "Consensus", "Chrome", "Edge", "Brave"):
        assert bad not in s


def test_whats_new_1148():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.48"]
    for w in (".msg", "project folder", "v1.1.48"):
        assert w in s
    for bad in (*NAMES, "Repro", "template program", "HMB",
                "PlanHub", "Calcs.com", "Dillon", "AECOM", "Harbor", "Metro",
                "Consensus", "Chrome", "Edge", "Brave"):
        assert bad not in s


def test_whats_new_1149():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.49"]
    for w in ("several PDFs at once", "saved email", "v1.1.49"):
        assert w in s
    for bad in (*NAMES, "Repro", "template program", "HMB",
                "PlanHub", "Calcs.com", "Dillon", "AECOM", "Harbor", "Metro",
                "Consensus", "Chrome", "Edge", "Brave", "Chief"):
        assert bad not in s


def test_whats_new_1150():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.50"]
    for w in ("already open", "saved email", "v1.1.50"):
        assert w in s
    for bad in (*NAMES, "Repro", "template program", "HMB",
                "PlanHub", "Calcs.com", "Dillon", "AECOM", "Harbor", "Metro",
                "Consensus", "Chrome", "Edge", "Brave", "Chief"):
        assert bad not in s


def test_whats_new_1151():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.51"]
    for w in ("add-on store", "v1.1.51"):
        assert w in s
    for bad in (*NAMES, "Repro", "template program", "HMB",
                "PlanHub", "Calcs.com", "Dillon", "AECOM", "Harbor", "Metro",
                "Consensus", "Chrome", "Edge", "Brave", "Chief"):
        assert bad not in s


def test_whats_new_1152():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.52"]
    for w in ("Organize Pages", "Pages panel", "v1.1.52"):
        assert w in s
    for bad in (*NAMES, "Repro", "template program", "HMB",
                "PlanHub", "Calcs.com", "Dillon", "AECOM", "Harbor", "Metro",
                "Consensus", "Chrome", "Edge", "Brave", "Chief"):
        assert bad not in s


def test_whats_new_1153():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.53"]
    for w in ("several pages", "takeoff data", "Organize Pages", "v1.1.53"):
        assert w in s
    for bad in (*NAMES, "Repro", "template program", "HMB",
                "PlanHub", "Calcs.com", "Dillon", "AECOM", "Harbor", "Metro",
                "Consensus", "Chrome", "Edge", "Brave", "Chief"):
        assert bad not in s


def test_whats_new_1154():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.54"]
    for w in ("Organize Pages", "scale", "memory", "v1.1.54"):
        assert w in s
    for bad in (*NAMES, "Repro", "template program", "HMB",
                "PlanHub", "Calcs.com", "Dillon", "AECOM", "Harbor", "Metro",
                "Consensus", "Chrome", "Edge", "Brave", "Chief"):
        assert bad not in s


def test_whats_new_1155():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.55"]
    for w in ("QuantiSheet printer", "added by itself", "DontAddPrinter",
              "v1.1.55"):
        assert w in s
    for bad in (*NAMES, "Repro", "template program", "HMB",
                "PlanHub", "Calcs.com", "Dillon", "AECOM", "Harbor", "Metro",
                "Consensus", "Chrome", "Edge", "Brave", "Chief"):
        assert bad not in s


def test_whats_new_1156():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.56"]
    for w in ("Bid-Day Spec Checklist", "Revision Quantity Tracker",
              "Gaps vs my takeoff", "v1.1.56"):
        assert w in s
    for bad in (*NAMES, "Repro", "template program", "HMB",
                "PlanHub", "Calcs.com", "Dillon", "AECOM", "Harbor", "Metro",
                "Consensus", "Chrome", "Edge", "Brave", "Chief"):
        assert bad not in s


def test_whats_new_1157():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.57"]
    for w in ("INCOMPLETE", "CHECK", "note typed before a decision",
              "pipe insulation", "v1.1.57"):
        assert w in s
    for bad in (*NAMES, "Repro", "template program", "HMB",
                "PlanHub", "Calcs.com", "Dillon", "AECOM", "Harbor", "Metro",
                "Consensus", "Chrome", "Edge", "Brave", "Chief"):
        assert bad not in s


def test_whats_new_1158():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.58"]
    for w in ("White-out", "box colour", "Deduct From This Area",
              "Open with", "update by themselves", "v1.1.58"):
        assert w in s
    for bad in (*NAMES, "Repro", "template program", "HMB",
                "PlanHub", "Calcs.com", "Dillon", "AECOM", "Harbor", "Metro",
                "Consensus", "Chrome", "Edge", "Brave", "Chief", "Beta"):
        assert bad not in s


def test_whats_new_1159():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.59"]
    for w in ("Edit Text", "fillable form field", "Cover group",
              "NO SCALE", "Store copy", "v1.1.59"):
        assert w in s
    for bad in (*NAMES, "Repro", "template program", "HMB",
                "PlanHub", "Calcs.com", "Dillon", "AECOM", "Harbor", "Metro",
                "Consensus", "Chrome", "Edge", "Brave", "Chief", "Allstate",
                "Beta"):
        assert bad not in s


def test_whats_new_1160():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.60"]
    for w in ("installs when you close", "nothing to click", "v1.1.60"):
        assert w in s
    for bad in (*NAMES, "Chrome", "Edge", "Brave",
                "Chief", "Beta", "Consensus"):
        assert bad not in s


def test_whats_new_1161():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.61"]
    for w in ("yellow oval", "plain rectangle", "Search This PDF",
              "Fill Bid Form from Excel", "Just PDFs",
              "Sealed Markup History", "v1.1.61"):
        assert w in s
    for bad in (*NAMES, "Chrome", "Edge", "Brave",
                "Chief", "Beta", "Consensus"):
        assert bad not in s


def test_whats_new_1162():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.62"]
    for w in ("Help > About", "developer and publisher",
              "Allstate Services LLC", "v1.1.62", "Extract (Ctrl+E)",
              "Calculators card"):
        assert w in s
    for bad in (*NAMES, "Chrome", "Edge", "Brave",
                "Chief", "Beta", "Consensus", "Dougherty"):
        assert bad not in s


def test_whats_new_1176():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.76"]
    for w in ("Calculators window", "closed unexpectedly", "v1.1.76"):
        assert w in s
    for bad in (*NAMES, "Chrome", "Edge", "Brave",
                "Chief", "Beta", "Consensus", "Dougherty"):
        assert bad not in s


def test_whats_new_1177():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.77"]
    for w in ("AI Takeoff", "External Issue", "unit cost", "v1.1.77"):
        assert w in s
    for bad in (*NAMES, "Chrome", "Edge", "Brave",
                "Chief", "Beta", "Consensus", "Dougherty"):
        assert bad not in s


def test_whats_new_1175():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.75"]
    for w in ("box zoom", "drag the page", "Properties panel",
              "print preview", "web, iPhone, iPad and Android", "v1.1.75"):
        assert w in s
    for bad in (*NAMES, "Chrome", "Edge", "Brave",
                "Chief", "Beta", "Consensus", "Dougherty"):
        assert bad not in s


def test_whats_new_1174():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.74"]
    for w in ("closed before its window opened", "Microsoft Store",
              "web, iPhone, iPad and Android", "v1.1.74"):
        assert w in s
    for bad in (*NAMES, "Chrome", "Edge", "Brave",
                "Chief", "Beta", "Consensus", "Dougherty"):
        assert bad not in s


def test_whats_new_1173():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.73"]
    for w in ("Smart Symbol Count", "Symbol Tray", "Read the Sheet",
              "Price With an Assembly", "Auto Area", "Stairs",
              "Ramps (ADA)", "Terms of Use",
              "web, iPhone, iPad and Android", "v1.1.73"):
        assert w in s
    for bad in (*NAMES, "Chrome", "Edge", "Brave",
                "Chief", "Beta", "Consensus", "Dougherty"):
        assert bad not in s


def test_whats_new_1172():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.72"]
    for w in ("Rest of the quote's stated total", "unpriced and flagged",
              "Generate Client Proposal from Leveled Award",
              "Create Signature Packet", "Arc Length", "Count in an Area",
              "Takeoff Areas", "Approvals Log", "Mark Up Photo",
              "web, iPhone, iPad and Android", "v1.1.72"):
        assert w in s
    for bad in (*NAMES, "Chrome", "Edge", "Brave",
                "Chief", "Beta", "Consensus", "Dougherty"):
        assert bad not in s


def test_whats_new_1171():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.71"]
    for w in ("Spanish and French", "Batch Compliance & Redaction",
              "Script font", "Whole Bid Folder", "associated files",
              "Drawing Color",
              "web, iPhone, iPad and Android", "v1.1.71"):
        assert w in s
    for bad in (*NAMES, "Chrome", "Edge", "Brave",
                "Chief", "Beta", "Consensus", "Dougherty"):
        assert bad not in s


def test_whats_new_1170():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.70"]
    for w in ("Calculators", "answer first", "Imperial / Metric",
              "Tiles & Flooring", "Plaster & Stucco", "Framing & Lumber",
              "Unit Converter", "web, iPhone, iPad and Android", "v1.1.70"):
        assert w in s
    for bad in (*NAMES, "Chrome", "Edge", "Brave",
                "Chief", "Beta", "Consensus", "Dougherty"):
        assert bad not in s


def test_whats_new_1169():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.69"]
    for w in ("side panel tabs", "bold", "Ribbon Changed", "Count",
              "web, iPhone, iPad and Android", "Screen readers", "v1.1.69"):
        assert w in s
    for bad in (*NAMES, "Chrome", "Edge", "Brave",
                "Chief", "Beta", "Consensus", "Dougherty"):
        assert bad not in s


def test_whats_new_1168():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.68"]
    for w in ("green tiles", "Compact Tiles", "Large Tiles", "Tool Chest",
              "Properties", "v1.1.68"):
        assert w in s
    for bad in (*NAMES, "Chrome", "Edge", "Brave",
                "Chief", "Beta", "Consensus", "Dougherty"):
        assert bad not in s


def test_whats_new_1167():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.67"]
    for w in ("Screen Space", "Properties", "slim ribbon", "Full Screen",
              "scrolling like a PDF reader", "v1.1.67"):
        assert w in s
    for bad in (*NAMES, "Chrome", "Edge", "Brave",
                "Chief", "Beta", "Consensus", "Dougherty"):
        assert bad not in s


def test_whats_new_1166():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.66"]
    for w in ("Bid Prep", "cited", "Watch List", "Haul", "v1.1.66"):
        assert w in s
    for bad in (*NAMES, "Chrome", "Edge", "Brave",
                "Chief", "Beta", "Consensus", "Dougherty"):
        assert bad not in s


def test_whats_new_1163():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    s = json.load(open(p, encoding="utf-8"))["1.1.63"]
    # no address spelled out: the public build's scan stops on any e-mail
    # address in the program's data (tools/build_installer.py, EMAIL_OK)
    assert "@" not in s
    for w in ("Report an Issue", "QuantiSheet support", "Help > About",
              "v1.1.63"):
        assert w in s
    for bad in (*NAMES, "Chief", "Beta",
                "Consensus", "Dougherty", "hotmail"):
        assert bad not in s


def test_whats_new_1164():
    p = os.path.join(os.path.dirname(helpcenter.__file__), "data",
                     "whats_new.json")
    d = json.load(open(p, encoding="utf-8"))
    s = d["1.1.64"]
    assert "@" not in s            # the public build's scan (see 1.1.63)
    for w in ("network drive", "Access is denied", "Save As", "Voice",
              "microphone", "Lily", "Bid Prep", "Ask the Project",
              "v1.1.64"):
        assert w in s
    for bad in (*NAMES, "Chief", "Beta",
                "Consensus", "Dougherty", "hotmail"):
        assert bad not in s
    # 1.1.63 reads as it shipped: Lily and the rebuilt Bid Prep came later
    assert "Lily" not in d["1.1.63"] and "is rebuilt" not in d["1.1.63"]
