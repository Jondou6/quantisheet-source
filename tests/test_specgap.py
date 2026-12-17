"""Bid-Day Spec Checklist (Dec 1, Jon): what the spec book requires that
the takeoff never counted. Made-up spec text and takeoff only."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import specgap                                      # noqa: E402
from test_gui import win, qapp                               # noqa: E402,F401

SEC = {"number": "09 21 16", "title": "Gypsum Board Assemblies",
       "division": "09", "start": 0, "end": 1}
LINES = """SECTION 09 21 16 - GYPSUM BOARD ASSEMBLIES
PART 1 - GENERAL
1.1 RELATED DOCUMENTS
A. Drawings and general provisions of the Contract apply.
1.2 SUMMARY
A. Section Includes:
1. Interior gypsum board walls.
2. Sound attenuation blankets.
3. Fire-rated shaft wall assemblies.
B. Related Requirements:
1. Section 061000 "Rough Carpentry" for wood blocking.
1.3 SUBMITTALS
A. Product Data: For each type of product.
PART 2 - PRODUCTS
2.1 MANUFACTURERS
A. Made-up Gypsum Company.
2.2 GYPSUM BOARD, GENERAL
2.3 ACOUSTICAL JOINT SEALANT
2.4 TRIM ACCESSORIES
2.5 SOURCE QUALITY CONTROL
PART 3 - EXECUTION
3.1 EXAMINATION
A. Examine areas for compliance.
END OF SECTION 09 21 16""".splitlines()


def _lines():
    return [(t, 0 if i < 14 else 1, (72, 72 + 12 * i, 400, 84 + 12 * i))
            for i, t in enumerate(LINES)]


def test_what_a_section_requires():
    items = specgap.section_items(_lines(), SEC)
    got = [(i["kind"], i["text"]) for i in items]
    assert got == [("includes", "Interior gypsum board walls"),
                   ("includes", "Sound attenuation blankets"),
                   ("includes", "Fire-rated shaft wall assemblies"),
                   ("product", "Gypsum Board, General"),
                   ("product", "Acoustical Joint Sealant"),
                   ("product", "Trim Accessories")]
    assert items[0]["section"] == "09 21 16" and items[0]["page"] == 0
    assert items[-1]["page"] == 1 and items[0]["rect"][1] > 0


def _vocab():
    def v(name, code="", via=""):
        from app.estimating import subgaps
        return {"name": name, "words": set(specgap._words(name)),
                "division": code[:2], "families":
                set(subgaps.families_of(name)), "via": via}
    return [v("Gypsum board walls 5/8 Type X", "092116"),
            v("Corner bead and trim", "092116", "Gypsum board walls"),
            v("Smoke Detector", "283100"),
            v("Acoustical sealant", "079200")]


def test_what_the_takeoff_counted_and_what_it_never_did():
    rows = specgap.check(specgap.section_items(_lines(), SEC), _vocab())
    by = {r["text"]: (r["counted"], r["by"]) for r in rows}
    assert by["Interior gypsum board walls"] == \
        (True, "Gypsum board walls 5/8 Type X")
    assert by["Trim Accessories"] == \
        (True, "Corner bead and trim in Gypsum board walls")
    assert by["Sound attenuation blankets"][0] is False
    assert by["Fire-rated shaft wall assemblies"][0] is False
    # the sealant in the takeoff is coded to division 07: not this one
    assert by["Acoustical Joint Sealant"][0] is False


def test_a_scope_family_alone_is_only_a_maybe():
    """Chief's B1 (Dec 1): horn/strobes in the takeoff don't count the fire
    alarm panel nobody took off - it's shown to be checked."""
    fa = {"number": "28 31 00", "title": "Fire Detection and Alarm",
          "division": "28"}
    lines = [("1.2 SUMMARY", 0, (0, 0, 1, 1)),
             ("A. Fire alarm control panel.", 0, (0, 0, 1, 1)),
             ("B. Smoke detectors.", 0, (0, 0, 1, 1)),
             ("C. Horn/strobe notification appliances.", 0, (0, 0, 1, 1)),
             ("C. Duct smoke detectors.", 0, (0, 0, 1, 1)),
             ("PART 2 - PRODUCTS", 0, (0, 0, 1, 1)),
             ("2.1 MANUAL PULL STATIONS", 0, (0, 0, 1, 1)),
             ("2.2 ANNUNCIATOR PANEL", 0, (0, 0, 1, 1))]
    rows = specgap.check(specgap.section_items(lines, fa), _vocab() + [
        {"name": "Horn/Strobe", "words": set(specgap._words("Horn/Strobe")),
         "division": "28", "families": {"fire alarm"}, "via": ""},
        {"name": "Fire alarm wire", "words": set(specgap._words(
            "Fire alarm wire")), "division": "28",
         "families": {"fire alarm"}, "via": ""}])
    got = {r["text"]: (r["counted"], r["maybe"]) for r in rows}
    assert got["Smoke detectors"] == (True, False)
    assert got["Duct smoke detectors"] == (True, False)
    # the panels: nobody named them - a maybe, not counted
    assert got["Fire alarm control panel"] == (False, True)
    assert got["Annunciator Panel"] == (False, True)
    assert got["Manual Pull Stations"] == (False, True)
    rep = specgap.checklist(None, items=specgap.section_items(lines, fa),
                            secs=[], vocab=_vocab())
    assert rep["open"] == sum(1 for r in rep["rows"] if not r["counted"])
    assert "same kind in the takeoff - check them" in specgap.summary(rep)


def test_checklist_decisions_and_summary(tmp_path):
    fitz = pytest.importorskip("fitz")
    doc = fitz.open()
    doc.new_page()
    items = specgap.section_items(_lines(), SEC)
    secs = [SEC, {"number": "08 71 00", "title": "Door Hardware",
                  "division": "08", "start": 2, "end": 3},
            {"number": "01 50 00", "title": "Temporary Facilities",
             "division": "01", "start": 4, "end": 4}]
    rep = specgap.checklist(doc, items=items, secs=secs, vocab=_vocab())
    assert rep["total"] == 6 and rep["counted"] == 3 and rep["open"] == 3
    assert [r["counted"] for r in rep["rows"]][:3] == [False] * 3
    assert [s["number"] for s in rep["empty"]] == ["08 71 00"]
    blank = next(r for r in rep["rows"]
                 if r["text"] == "Sound attenuation blankets")
    specgap.decide(doc, blank, "by a sub", "Insulation sub carries it")
    rep = specgap.checklist(doc, items=items, secs=secs, vocab=_vocab())
    assert rep["open"] == 2 and rep["decided"] == 1
    r = next(r for r in rep["rows"] if r["text"] == blank["text"])
    assert r["decision"] == "by a sub" and "Insulation" in r["note"]
    assert specgap.summary(rep) == (
        "6 required items read from the spec book: 3 counted in the "
        "takeoff, 3 not counted (2 still open, 1 decided). 1 section with "
        "nothing of their division in the takeoff.")
    # kept inside the PDF
    d2 = fitz.open("pdf", doc.tobytes())
    assert specgap.read(d2)["decisions"]
    specgap.decide(doc, blank, "")
    assert specgap.read(doc)["decisions"] == {}
    # Chief's B2: a note typed before any decision is kept
    specgap.decide(doc, blank, "", "ask the insulation sub")
    rep = specgap.checklist(doc, items=items, secs=secs, vocab=_vocab())
    r = next(r for r in rep["rows"] if r["text"] == blank["text"])
    assert r["note"] == "ask the insulation sub" and r["decision"] == ""
    assert rep["decided"] == 0 and rep["open"] == 3
    specgap.decide(doc, blank, "", "")
    assert specgap.read(doc)["decisions"] == {}
    with pytest.raises(ValueError):
        specgap.decide(doc, blank, "maybe")
    out = specgap.export_xlsx(rep, str(tmp_path / "s.xlsx"))
    assert os.path.getsize(out) > 2000


def test_a_real_page_is_read_in_order():
    fitz = pytest.importorskip("fitz")
    doc = fitz.open()
    pg = doc.new_page()
    for i, t in enumerate(LINES[:9]):
        pg.insert_text((50, 60 + 14 * i), t, fontsize=9)
    items, secs = specgap.read_book(doc, sections=[dict(SEC, end=0)])
    assert [i["text"] for i in items] == [
        "Interior gypsum board walls", "Sound attenuation blankets",
        "Fire-rated shaft wall assemblies"]
    # divisions 00 and 01 are left out unless asked for
    assert specgap.read_book(doc, sections=[dict(SEC, division="01",
                                                 end=0)])[0] == []


def _spec_pdf(path):
    import fitz
    d = fitz.open()
    pg = d.new_page()
    for i, t in enumerate(LINES):
        pg.insert_text((50, 50 + 13 * i), t, fontsize=9)
    d.save(str(path))
    return str(path)


def test_checklist_window(qapp, win, tmp_path, monkeypatch):
    from app import assemblies, settings
    from test_assembly_jobs import _job
    monkeypatch.setattr(assemblies, "LIBRARY_PATH",
                        str(tmp_path / "assemblies.json"))
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)
    job = tmp_path / "job.pdf"
    _job().save(str(job))
    spec = _spec_pdf(tmp_path / "spec book.pdf")
    win.open_path(str(job))
    dlg = win.spec_checklist(spec_path=spec, show=False)
    rep = dlg.run()
    assert rep and rep["total"] == 6, rep and rep["rows"]
    texts = [dlg.table.item(i, 1).text() for i in range(dlg.table.rowCount())]
    assert "Sound attenuation blankets" in texts
    assert "required items read from the spec book" in dlg.head.text()
    i = texts.index("Sound attenuation blankets")
    row = dlg._rows[i][1]
    dlg.set_decision(row, "RFI sent", "RFI 4")
    assert dlg.report["decided"] == 1
    # the spec book is remembered with the job
    from app import specgap
    assert specgap.read(win._view.doc)["spec"] == spec
    assert os.path.getsize(dlg.export(str(tmp_path / "c.xlsx"))) > 2000
    dlg.show_counted.setChecked(True)
    assert dlg.table.rowCount() >= 6
    dlg.done(0)
    assert win.command("Bid-Day Spec Checklist") is not None
