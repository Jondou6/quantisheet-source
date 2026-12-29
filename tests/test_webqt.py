"""The web version runs the desktop's own calculators (web stage W5, Dec 1:
Jon, "Build stage 5") through app/webqt.py, a headless stand-in for the
Qt widgets - the same code, so the same numbers and wording. These run in
a fresh Python with the stand-in forced in, as in the browser."""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PRELUDE = """
import sys, json
sys.path.insert(0, %r)
from app import webqt
assert webqt.install(force=True)
""" % ROOT


def _run(code, tmp_path):
    # its own settings folder: nothing of this computer's is read or written
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", QUANTISHEET_NO_AUTO_PRINTER="1",
               APPDATA=str(tmp_path), LOCALAPPDATA=str(tmp_path), HOME=str(tmp_path),
               USERPROFILE=str(tmp_path), XDG_CONFIG_HOME=str(tmp_path))
    r = subprocess.run([sys.executable, "-c", PRELUDE + code], cwd=str(tmp_path),
                       capture_output=True, text=True, timeout=120, env=env)
    assert r.returncode == 0, r.stderr[-3000:]
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_every_calculator_tab_works_headless_with_the_desktops_numbers(tmp_path):
    got = _run("""
from app import calculators_ui as C, calculators as calc
d = C.CalculatorDialog(None, None, 0)
out = {}
for i in range(d.tabs.count()):
    d.tabs.setCurrentIndex(i)
    t = d._tab()
    rows, reg = webqt.form(t)
    out[d.tabs.tabText(i)] = [len(rows), t.out.text()]
# the concrete slab: 20 x 20 x 4 in, 5% waste, from the engine itself
want = calc.concrete("slab", 1, 5.0, length=20, width=20, thick_in=4)
out["want"] = round(want["cy_with_waste"], 2)
print(json.dumps(out))
""", tmp_path)
    assert len(got) == 37                 # + Spacing, Lumber, Ramp, Egress, Retaining Wall (QuantiCalc 0.6, Dec 28), + Stairs, Right Triangle, Rafter, Circles & Arcs, Fence, Deck, Pavers, Parking Lot, Siding (Dec 23), + Calculator (Dec 19), + Electrical, Ductwork (Dec 12), Haul (Dec 15), five more (Dec 18)
    for name, v in got.items():
        if name == "want":
            continue
        n, txt = v
        assert n > 1 and txt and "Error" not in txt, (name, v)
    assert f"{got['want']:,.2f} cubic yards" in got["Concrete"][1]


def test_the_web_calls_change_fields_fill_from_takeoff_and_add_to_the_estimate(tmp_path):
    from test_webapi import _path
    job = _path(tmp_path)
    got = _run("""
from app import webapi
call = lambda n, **a: json.loads(webapi.call(n, json.dumps(a)))
p = %r
s = call("calc_open", tab=0, path=p)
assert s["ok"], s
out = {"tabs": s["tabs"], "first": s["result"]}
shape = [r for r in s["rows"] if r["label"] == "Shape"][0]
s = call("calc_set", id=shape["id"], value=2)          # a wall
out["wall_labels"] = [r["label"] for r in s["rows"]]
length = [r for r in s["rows"] if r["label"] == "Length"][0]
s = call("calc_set", id=length["id"], value=80)
out["wall"] = s["result"]
out["takeoff"] = [r.get("options") for r in s["rows"] if r["label"] == "From takeoff"]
a = call("calc_add", path=p, out="next.pdf")
out["added"] = [a["ok"], len(a.get("ids") or []), a.get("error")]
est = call("estimate", path="next.pdf")
out["lines"] = [i["desc"] for i in est["items"] if i["kind"] == "line"]
s = call("calc_tab", tab=1)
out["tab1"] = s["tab"]
print(json.dumps(out))
""" % job, tmp_path)
    assert got["tabs"][0] == "Concrete" and "Brick & Block" in got["tabs"]
    assert "Height" in got["wall_labels"] and "Width" not in got["wall_labels"]
    assert "cubic yards" in got["wall"] and got["wall"] != got["first"]
    assert got["added"][:2] == [True, 1], got["added"]
    assert got["lines"] == ["Concrete - Wall"]
    assert got["tab1"] == 1


def test_the_desktops_dialogs_run_on_the_web_and_write_only_their_job_data(tmp_path):
    """dlg_open / dlg_set / dlg_save: the Wood Sheathing Helper adds its
    line, Bid Build-up's OK writes the proposal markups, Escalation and
    Placeholders read the job, the Date Calculators need no job. What a
    dialog changed goes into the job's data files; nothing else is."""
    from test_webapi import _path
    job = _path(tmp_path)
    got = _run("""
from app import webapi
call = lambda n, **a: json.loads(webapi.call(n, json.dumps(a)))
p = %r
out = {}
find = lambda s, kind, txt: [r for r in s["rows"] if r["kind"] == kind and
                             txt in (r.get("label", "") + r.get("text", ""))]
# the date calculators, no job
s = call("dlg_open", name="datecalc")
assert s["ok"], s
out["date_tabs"] = find(s, "tabs", "")[0]["options"]
start = [r for r in s["rows"] if r["kind"] == "date"][0]
s = call("dlg_set", id=start["id"], value="2026-12-24")
out["date_result"] = [r["text"] for r in s["rows"] if r["kind"] == "label"][0]
bad = call("dlg_set", id=start["id"], value="not a date")
out["bad_date"] = bad.get("error")
# sheathing: add to estimate, then save into the job
s = call("dlg_open", name="sheathing", path=p)
assert s["ok"], s
out["sheathing_labels"] = [r["label"] for r in s["rows"]]
s = call("dlg_set", id=find(s, "button", "Add to Estimate")[0]["id"], value=True)
out["sheathing_changed"] = s["changed"]
sv = call("dlg_save", path=p, out="next.pdf")
out["saved"] = [sv["ok"], sv.get("changed"), sv.get("error")]
est = call("estimate", path="next.pdf")
out["lines"] = [i["desc"] for i in est["items"] if i["kind"] == "line"]
# bid build-up: overhead 17%%, OK writes the proposal
s = call("dlg_open", name="bidbuild", path="next.pdf")
assert s["ok"], s
out["build_labels"] = [r["label"] for r in s["rows"] if r["label"]]
oh = [r for r in s["rows"] if r["kind"] == "number" and r["label"].lower().startswith("overhead")][0]
s = call("dlg_set", id=oh["id"], value=17)
s = call("dlg_set", id=find(s, "button", "OK")[0]["id"], value=True)
out["build_closed"] = [s["closed"], s["changed"]]
call("dlg_save", path="next.pdf", out="next2.pdf")
out["overhead"] = call("proposal_get", path="next2.pdf")["fields"]["overhead"]
# escalation and placeholders read the job
s = call("dlg_open", name="escalation", path="next2.pdf")
out["esc"] = [s["ok"], [r["heads"] for r in s["rows"] if r["kind"] == "table"]]
s = call("dlg_open", name="placeholders", path="next2.pdf")
out["ph"] = [s["ok"], s.get("error")]
out["no_such"] = call("dlg_open", name="nope").get("error")
print(json.dumps(out))
""" % job, tmp_path)
    assert got["date_tabs"][0].startswith("Days") or len(got["date_tabs"]) >= 4, got["date_tabs"]
    assert "calendar days" in got["date_result"]
    assert "year-month-day" in got["bad_date"]
    assert got["sheathing_changed"] == ["quantisheet_estimate_lines.json"], got
    assert got["saved"][0] and got["saved"][1] == [], got["saved"]
    assert len(got["lines"]) == 1, got["lines"]
    assert got["build_closed"] == ["accepted", ["quantisheet_proposal.json"]], got
    assert got["overhead"] == 17.0
    assert got["esc"][0] and got["esc"][1] and got["esc"][1][0][0] == "Cost type", got["esc"]
    assert got["ph"][0], got["ph"]
    assert "No such dialog" in got["no_such"]


def test_every_web_dialog_opens_on_a_job_and_create_proposal_gives_the_pdf(tmp_path):
    """Every dialog in webapi.DIALOGS builds on a made-up job; Create
    Proposal's OK hands back the proposal PDF and keeps the details in the
    job, as on a PC."""
    from test_webapi import _path
    from app import webapi
    job = _path(tmp_path)
    got = _run("""
from app import webapi
call = lambda n, **a: json.loads(webapi.call(n, json.dumps(a)))
out = {}
for name in webapi.DIALOGS:
    s = call("dlg_open", name=name, path=%r)
    out[name] = [s["ok"], len(s.get("rows") or []), s.get("title"), s.get("error")]
s = call("dlg_open", name="heavy", path=%r, tab=5)
out["heavy_tab"] = [r["value"] for r in s["rows"] if r["kind"] == "tabs"][:1]
s = call("dlg_open", name="proposal", path=%r)
ok = [r for r in s["rows"] if r["kind"] == "button" and r["text"] in ("OK", "Create Proposal", "Create")]
out["proposal_buttons"] = [r["text"] for r in s["rows"] if r["kind"] == "button"]
if ok:
    s = call("dlg_set", id=ok[0]["id"], value=True)
    out["proposal_done"] = [s["ok"], s.get("closed"), s.get("changed"), s.get("downloads"), s.get("error")]
    import fitz
    d = s.get("downloads") or []
    out["pdf_pages"] = fitz.open(d[0]["path"]).page_count if d else 0
print(json.dumps(out))
""" % (job, job, job), tmp_path)
    for name in webapi.DIALOGS:
        assert got[name][0] and got[name][1] > 0, (name, got[name])
    assert got["heavy_tab"] == [5]
    assert "proposal_done" in got, got["proposal_buttons"]
    ok, closed, changed, downloads, err = got["proposal_done"]
    assert ok and closed == "accepted", got["proposal_done"]
    assert "quantisheet_proposal.json" in changed
    assert downloads and downloads[0]["name"].lower().endswith(".pdf")
    assert got["pdf_pages"] >= 1


def test_a_dialogs_questions_go_to_the_page_and_its_answers_come_back(tmp_path):
    """Chief, Dec 2: Cost Books > New From This Job did nothing on the web
    (its name prompt and its "no cost codes" message were swallowed). A
    question now comes back as {"ask"}; the page sends the same press again
    with the answers; messages come back as notes. Submittal's Make Bid
    Package asks yes / no when items aren't ticked, as on a PC."""
    from test_webapi import _path
    job = _path(tmp_path)
    got = _run("""
from app import webapi
call = lambda n, **a: json.loads(webapi.call(n, json.dumps(a)))
out = {}
s = call("dlg_open", name="costbooks", path=%r)
b = [r for r in s["rows"] if r["kind"] == "button" and r["text"].startswith("New From This Job")][0]
s = call("dlg_set", id=b["id"], value=True)
out["ask"] = s.get("ask")
s = call("dlg_answer", value="Made-up Book")
out["after"] = [s["ok"], s.get("ask"), [n["text"][:40] for n in s.get("notes", [])],
                any("Made-up Book" in str(r.get("options", "")) or "Made-up Book" in str(r.get("text", ""))
                    for r in s["rows"])]
s = call("dlg_set", id=b["id"], value=True)
s = call("dlg_answer", value=None)
out["cancel"] = [s["ok"], s.get("ask")]
s = call("dlg_open", name="submittal", path=%r)
go = [r for r in s["rows"] if r["kind"] == "button" and r["text"] == "Make Bid Package"][0]
s = call("dlg_set", id=go["id"], value=True)
out["sub_ask"] = (s.get("ask") or {}).get("kind")
s = call("dlg_answer", value=True)
out["sub_done"] = [s.get("closed"), s.get("changed")]
print(json.dumps(out))
""" % (job, job), tmp_path)
    assert got["ask"]["kind"] == "text" and got["ask"]["label"] == "Name:"
    assert got["ask"]["value"] == "My Prices"
    ok, ask, notes, listed = got["after"]
    assert ok and ask is None and (listed or any("cost code" in n for n in notes)), got["after"]
    assert got["cancel"] == [True, None]
    assert got["sub_ask"] == "yesno"
    assert got["sub_done"][0] == "accepted" and got["sub_done"][1], got["sub_done"]



def test_the_assemblies_panel_on_the_web_with_its_editor_and_library(tmp_path):
    """Dec 2 (Jon: "it is a go"): the Assemblies panel in a window of its
    own. Its editor and library are dialogs it opens and waits for: each is
    shown in its place, and when the person closes it the panel takes the
    answer as on a PC. Take Off hands the assembly to the page."""
    from test_webapi import _path
    job = _path(tmp_path)
    got = _run("""
from app import webapi
call = lambda n, **a: json.loads(webapi.call(n, json.dumps(a)))
out = {}
s = call("dlg_open", name="assemblies", path=%r)
assert s["ok"], s
out["title"] = s["title"]
btn = lambda s, t: [r for r in s["rows"] if r["kind"] == "button" and r["text"].startswith(t)][0]
tree = [r for r in s["rows"] if r["kind"] == "tree"]
out["tree"] = [len(tree), len(tree[0]["rows"]) if tree else 0]
# the library opens in the panel's place
s = call("dlg_set", id=btn(s, "Assembly Library")["id"], value=True)
out["lib"] = [s["depth"], s["title"]]
# New... opens the editor on top of the library
s = call("dlg_set", id=btn(s, "New")["id"], value=True)
out["editor"] = [s["depth"], s["title"]]
name = [r for r in s["rows"] if r["kind"] == "text"][0]
s = call("dlg_set", id=name["id"], value="Made-up Wall Assembly")
s = call("dlg_set", id=btn(s, "OK")["id"], value=True)
out["after_ok"] = [s["ok"], s["depth"], s["title"], s.get("error"),
                   [n["text"][:60] for n in s.get("notes", [])]]
lib_text = json.dumps(s["rows"])
out["in_library"] = "Made-up Wall Assembly" in lib_text
# Close the library: back to the panel
close = [r for r in s["rows"] if r["kind"] == "button" and r["text"] in ("Close", "Cancel")]
s = call("dlg_set", id=close[0]["id"], value=True)
out["back"] = [s["depth"], s["title"], s["closed"]]
print(json.dumps(out))
""" % job, tmp_path)
    assert got["title"] == "Assemblies" and got["tree"][0] == 1, got
    assert got["lib"][0] == 1 and got["editor"][0] == 2, got
    ok, depth, title, err, notes = got["after_ok"]
    assert ok and depth == 1, got["after_ok"]
    assert got["in_library"], got
    assert got["back"][0] == 0 and got["back"][1] == "Assemblies" and got["back"][2] is None


def test_the_service_desk_runs_on_the_web(tmp_path):
    """Dec 2 (Jon: "can we add the service features to it too?"): the 19
    service windows (app/service/menu.py) open with no job; a work order
    is kept in the per-user folder; a "Save as..." (Phone ticket PDF) is
    handed to the page to download; a file a window asks for comes from
    the page (QFileDialog -> NeedAnswer, kind "file")."""
    got = _run("""
import os
from app import webapi, settings
call = lambda n, **a: json.loads(webapi.call(n, json.dumps(a)))
out = {}
tools = call("svc_list")["tools"]
out["n"] = len(tools)
out["open"] = {}
for t in tools:
    s = call("dlg_open", name=t["name"])
    out["open"][t["name"]] = [s["ok"], len(s.get("rows") or []), s.get("error")]
s = call("dlg_open", name="svc_workorder")
ph = lambda s, p: [r for r in s["rows"] if r.get("placeholder") == p][0]
for p, v in (("Customer", "Made-up Customer LLC"), ("Site", "1 Made-up St"),
             ("Complaint", "No cooling")):
    s = call("dlg_set", id=ph(s, p)["id"], value=v)
add = [r for r in s["rows"] if r["kind"] == "button" and r["text"] == "Add ticket"][0]
s = call("dlg_set", id=add["id"], value=True)
tbl = [r for r in s["rows"] if r["kind"] == "table"][0]
out["ticket"] = [c["text"] for c in tbl["rows"][0]][:3] if tbl["rows"] else []
s = call("dlg_set", id=tbl["id"], value={"r": 0, "c": 0})
pdf = [r for r in s["rows"] if r["kind"] == "button" and r["text"].startswith("Phone ticket")][0]
s = call("dlg_set", id=pdf["id"], value=True)
out["download"] = [(d["name"], d["type"], os.path.getsize(d["path"])) for d in s.get("downloads", [])]
out["kept"] = sorted(n for n in os.listdir(settings.DIR) if "work" in n.lower() or "service" in n.lower())
print(json.dumps(out))
""", tmp_path)
    assert got["n"] == 24          # + Dispatch Calendar, Technician Day, Reminders & Reviews, Online Booking & Payments, Customer Campaigns (Dec 12)
    bad = {k: v for k, v in got["open"].items() if not (v[0] and v[1] > 1)}
    assert not bad, bad
    assert got["ticket"][1:3] == ["Made-up Customer LLC", "1 Made-up St"], got["ticket"]
    assert got["download"] and got["download"][0][0].lower().endswith(".pdf"), got
    assert got["download"][0][2] > 500
    assert got["kept"], got


def test_an_invoice_goes_to_the_office_by_email_from_the_web(tmp_path):
    """Dec 2 (Jon: options 1 and 2): the web's Email invoice to office -
    the invoices a work order made, the office address kept, the invoice
    PDF with its subject and text, and a mark once it's sent."""
    got = _run("""
import os
from app import webapi
from app.service import workorder
call = lambda n, **a: json.loads(webapi.call(n, json.dumps(a)))
store = workorder.load()
wo = workorder.add(store, {}, customer="Made-up Customer LLC", site="1 Made-up St",
                   complaint="No cooling", tech="Made-up Tech")
workorder.add_time(store, wo, "Made-up Tech", "1")
workorder.set_no_parts(store, wo) if hasattr(workorder, "set_no_parts") else None
workorder.save(store)
out = {}
out["empty"] = call("svc_invoices")
out["bad"] = call("svc_office", email="not an address").get("error")
out["good"] = call("svc_office", email="office@example.com").get("office")
s = call("dlg_open", name="svc_workorder")
tbl = [r for r in s["rows"] if r["kind"] == "table"][0]
s = call("dlg_set", id=tbl["id"], value={"r": 0, "c": 0})
for t in ("No parts used",):
    b = [r for r in s["rows"] if r["kind"] == "button" and r["text"] == t]
    if b:
        s = call("dlg_set", id=b[0]["id"], value=True)
notes = [r for r in s["rows"] if r["kind"] == "textarea"][0]
s = call("dlg_set", id=notes["id"], value="Replaced capacitor (made-up).")
close = [r for r in s["rows"] if r["kind"] == "button" and r["text"] == "Close and invoice"][0]
s = call("dlg_set", id=close["id"], value=True)
if s.get("ask"):
    s = call("dlg_answer", value=True)
inv = call("svc_invoices")
out["list"] = [inv["office"], len(inv["invoices"]), inv["invoices"][0]["emailed"] if inv["invoices"] else "none"]
i0 = inv["invoices"][0]["id"]
os.makedirs("out", exist_ok=True)
pdf = call("svc_invoice_pdf", id=i0, out_dir=os.path.abspath("out"))
out["pdf"] = [pdf["ok"], pdf["name"], os.path.getsize(pdf["path"]), pdf["subject"], "Total:" in pdf["body"], pdf["office"]]
out["mark"] = call("svc_invoice_emailed", id=i0)["ok"]
out["after"] = bool(call("svc_invoices")["invoices"][0]["emailed"])
print(json.dumps(out))
""", tmp_path)
    assert got["empty"]["invoices"] == [] and got["empty"]["office"] == ""
    assert "email address" in got["bad"] and got["good"] == "office@example.com"
    assert got["list"][:2] == ["office@example.com", 1] and got["list"][2] is None, got
    ok, name, size, subject, has_total, office = got["pdf"]
    assert ok and name.startswith("Invoice ") and name.endswith(".pdf") and size > 500
    assert subject.startswith("Invoice ") and "Made-up Customer LLC" in subject and has_total
    assert office == "office@example.com"
    assert got["mark"] and got["after"]


def test_the_assembly_builder_on_the_web_packs_parts_and_tmpl(tmp_path):
    """Dec 11 (Jon: "yes" to the template program gap): on the web and phones the
    Assembly Library installs trade packs, the editor adds parts from the
    Parts Library (pick, then Add - there's no dragging on a phone), and
    Import Takeoff Templates takes a .zip of the Templates folder (a browser can't
    pick a folder)."""
    import io
    import zipfile
    from test_webapi import _path
    from test_assembly_builder import make_templates
    job = _path(tmp_path)
    root = make_templates(str(tmp_path / "Templates"))
    zp = str(tmp_path / "templates.zip")
    with zipfile.ZipFile(zp, "w") as z:
        for d, _, files in os.walk(root):
            for f in files:
                full = os.path.join(d, f)
                z.write(full, os.path.relpath(full, root))
    got = _run("""
from app import webapi
call = lambda n, **a: json.loads(webapi.call(n, json.dumps(a)))
out = {}
btn = lambda s, t: [r for r in s["rows"] if r["kind"] == "button" and r["text"].startswith(t)][0]
s = call("dlg_open", name="assemblies", path=%r)
s = call("dlg_set", id=btn(s, "Assembly Library")["id"], value=True)
s = call("dlg_set", id=btn(s, "Trade Packs")["id"], value=True)
out["packs"] = [s["depth"], s["title"], [r["text"][:9] for r in s["rows"] if r["kind"] == "check"]]
s = call("dlg_set", id=btn(s, "Install")["id"], value=True)
out["installed"] = [s["depth"], s["title"], [n["text"][:30] for n in s.get("notes", [])]]
lst = [r for r in s["rows"] if r["kind"] == "list"][0]
out["listed"] = any(o.strip().startswith("Carpet Tile 24") for o in lst["options"])
i = [k for k, o in enumerate(lst["options"]) if o.strip().startswith("Carpet Tile 24")][0]
s = call("dlg_set", id=lst["id"], value=i)
s = call("dlg_set", id=btn(s, "Edit")["id"], value=True)
out["editor"] = [s["depth"], s["title"]]
tables = [r for r in s["rows"] if r["kind"] == "table"]
n_before = len(tables[1]["rows"])
search = [r for r in s["rows"] if r.get("placeholder", "").startswith("Search parts")][0]
s = call("dlg_set", id=search["id"], value="thinset")
plist = [r for r in s["rows"] if r["kind"] == "list"][0]
out["found"] = plist["options"][:1]
s = call("dlg_set", id=plist["id"], value=0)
s = call("dlg_set", id=btn(s, "Add to Assembly")["id"], value=True)
tables = [r for r in s["rows"] if r["kind"] == "table"]
out["added"] = [len(tables[1]["rows"]) - n_before, tables[1]["rows"][-1][0]["text"]]
s = call("dlg_set", id=btn(s, "OK")["id"], value=True)
out["saved"] = [s["ok"], s["depth"]]
s = call("dlg_set", id=btn(s, "Import Takeoff Templates")["id"], value=True)
out["ask"] = (s.get("ask") or {}).get("kind")
s = call("dlg_answer", value=%r)
out["imported"] = [s["ok"], [n["text"][:40] for n in s.get("notes", [])]]
lst = [r for r in s["rows"] if r["kind"] == "list"][0]
out["ps_listed"] = any("Made-up Partition" in o for o in lst["options"])
print(json.dumps(out))
""" % (job, zp), tmp_path)
    assert got["packs"][0] == 2 and got["packs"][1] == "Trade Packs", got
    assert len(got["packs"][2]) == 5, got           # 4 packs + Replace
    assert got["installed"][0] == 1 and got["listed"], got
    assert got["editor"][0] == 2, got
    assert got["found"] and got["found"][0].startswith("Thinset"), got
    assert got["added"] == [1, "Thinset (50 lb bag)"], got
    assert got["saved"] == [True, 1], got
    assert got["ask"] == "file", got
    assert got["imported"][0] and any("Added 3 assemblies" in n
                                      for n in got["imported"][1]), got
    assert got["ps_listed"], got


def test_the_service_desk_windows_run_on_the_web(tmp_path):
    """Dec 12 (Jon: "yes" to the service desk features): on the web the Dispatch
    Calendar shows the week as a table and moves a ticket from the picker;
    Technician Day clocks in with the location the page got from the
    phone; a text opens as an sms: link the page hands to Messages; the
    booking page downloads; pay links say they're made on a computer."""
    got = _run("""
import os
from app import webapi
from app.service import workorder, schedule
call = lambda n, **a: json.loads(webapi.call(n, json.dumps(a)))
by = lambda s, k, t: [r for r in s["rows"] if r["kind"] == k and (r.get("text") or r.get("placeholder") or r.get("label") or "").startswith(t)][0]
store = workorder.load()
a = workorder.add(store, customer="Pat Example", site="1 Made-up Rd", complaint="No heat")
b = workorder.add(store, customer="Lee Example", site="2 Made-up Rd", complaint="Leak")
schedule.move(store, a, "Made-up Tech", "2026-12-14", start="9")
schedule.set_location(store, a, "41.08, -81.52")
workorder.save(store)
out = {}
s = call("dlg_open", name="svc_calendar")
wk = [r for r in s["rows"] if r["kind"] == "date" and r["label"] == "Week of"][0]
s = call("dlg_set", id=wk["id"], value="2026-12-14")
tbl = [r for r in s["rows"] if r["kind"] == "table"][0]
out["week"] = [[c["text"] for c in row][:1] for row in tbl["rows"]]
tk = [r for r in s["rows"] if r["kind"] == "choice" and r["label"] == "Ticket"][0]
s = call("dlg_set", id=tk["id"], value=[i for i, o in enumerate(tk["options"]) if "Lee Example" in o][0])
tech = [r for r in s["rows"] if r["kind"] == "combo" and r["label"] == "Tech"][0]
s = call("dlg_set", id=tech["id"], value="Made-up Tech")
s = call("dlg_set", id=by(s, "button", "Move / save")["id"], value=True)
out["moved"] = workorder.get(workorder.load(), b)["tech"]
s = call("dlg_set", id=by(s, "button", "Directions")["id"], value=True)
out["links"] = s.get("links")

s = call("dlg_open", name="svc_techday")
me = [r for r in s["rows"] if r["kind"] == "combo" and r["label"] == "I am"][0]
s = call("dlg_set", id=me["id"], value="Made-up Tech")
fix = by(s, "text", "Filled from this phone")
day = [r for r in s["rows"] if r["kind"] == "date"][0]
s = call("dlg_set", id=day["id"], value="2026-12-14")
tbl = [r for r in s["rows"] if r["kind"] == "table"][0]
out["stops"] = len(tbl["rows"])
s = call("dlg_set", id=tbl["id"], value={"r": 0, "c": 0})
s = call("dlg_set", id=fix["id"], value="41.0801, -81.5201, 9")
s = call("dlg_set", id=by(s, "button", "Clock in")["id"], value=True)
p = workorder.get(workorder.load(), a)["clock"][0]
out["gps"] = [p["in_gps"]["lat"], p["in_gps"]["acc"], p.get("flag")]

s = call("dlg_open", name="svc_messages")
out["msg_rows"] = len([r for r in s["rows"] if r["kind"] == "table"][0]["rows"])

s = call("dlg_open", name="svc_online", tab=1)
out["pay_note"] = any("made in QuantiSheet on a computer" in (r.get("text") or "") for r in s["rows"])
out["no_key"] = not any("the card processor secret key" in (r.get("placeholder") or "") for r in s["rows"])
s = call("dlg_open", name="svc_online")
em = by(s, "text", "Email booking requests")
s = call("dlg_set", id=em["id"], value="office@example.com")
s = call("dlg_set", id=by(s, "button", "Save booking page")["id"], value=True)
out["page"] = [d["name"] for d in s.get("downloads", [])]
print(json.dumps(out))
""", tmp_path)
    assert got["week"][0] == ["Unassigned"] and ["Made-up Tech"] in got["week"], got
    assert got["moved"] == "Made-up Tech"
    assert got["links"] and got["links"][0].startswith("https://www.google.com/maps/dir/")
    assert got["stops"] == 2          # Pat at 9, and Lee moved onto that day above
    assert got["gps"] == [41.0801, 9, None], got
    assert got["msg_rows"] >= 0
    assert got["pay_note"] and got["no_key"]
    assert got["page"] == ["booking.html"]
