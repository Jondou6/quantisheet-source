"""Project Analysis on phones, tablets and the web (Dec 22): the desktop's
own window, run through app/webqt.py as the web version runs it."""
import os

import fitz

from test_webqt import _run

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPEC = """SECTION 00 11 13 - INVITATION TO BID
Sealed bids will be received until 2:00 PM local time on January 15, 2027.
A bid bond in the amount of 5% of the bid is required.
Liquidated damages shall be $500 per calendar day.
The work shall be substantially complete within 180 calendar days after notice to proceed."""


def test_project_analysis_on_the_web(tmp_path):
    job = tmp_path / "spec.pdf"
    d = fitz.open()
    d.new_page().insert_text((50, 60), SPEC, fontsize=9)
    d.save(str(job))
    got = _run("""
from app import webapi
call = lambda n, **a: json.loads(webapi.call(n, json.dumps(a)))
s = call("dlg_open", name="projanalysis", path=%r)
t = [r for r in s["rows"] if r["kind"] == "table"][0]
ans = {row[0]["text"]: row[1]["text"] for row in t["rows"]}
btn = next(r for r in s["rows"] if r["kind"] == "button" and r["text"].startswith("Export PDF"))
s2 = call("dlg_set", id=btn["id"], value=True)
print(json.dumps({"title": s["title"], "ans": ans, "dl": [x["name"] for x in s2.get("downloads") or []]}))
""" % str(job), tmp_path)
    assert got["title"] == "Project Analysis"
    assert got["ans"]["7. Bid date"] == "January 15, 2027, 2:00 PM"
    assert got["ans"]["5. Liquidated damages"] == "$500 per day"
    assert got["ans"]["Bid bond"] == "5% of the bid"
    assert got["dl"] == ["Project Analysis.pdf"]


def test_the_web_lists_it():
    est = open(os.path.join(ROOT, "web_app", "web-estimate.js"), encoding="utf-8").read()
    assert "<option value='projanalysis'>" in est
    from app import webapi
    assert webapi.DIALOGS["projanalysis"][:2] == ("app.bidterms_ui", "ProjectAnalysisDialog")
    mods = open(os.path.join(ROOT, "tools", "web_modules.txt"), encoding="utf-8").read().split()
    assert "app.projanalysis" in mods
    guide = open(os.path.join(ROOT, "docs", "guide", "guide_src_ios.txt"), encoding="utf-8").read()
    assert "**Project Analysis**" in guide
    # the web has no AI on this PC and its own Bid Board: those buttons stay off there
    src = open(os.path.join(ROOT, "app", "bidterms_ui.py"), encoding="utf-8").read()
    assert 'web = sys.platform == "emscripten"' in src
    # ...the page puts its own two in their place (Dec 22)
    calc = open(os.path.join(ROOT, "web_app", "web-calc.js"), encoding="utf-8").read()
    assert '"pa_ai_prompt", "pa_ai_finish"' in calc and 'call("pa_board"' in calc
    board = open(os.path.join(ROOT, "web_app", "web-bidboard.js"), encoding="utf-8").read()
    assert "window.QSBidBoard = { open, close, addFrom," in board
    assert "**Summarize with AI** adds" in guide and "are on a computer (the Bid Board" not in guide


def test_the_web_summary_and_bid_board(tmp_path):
    job = tmp_path / "spec.pdf"
    d = fitz.open()
    d.new_page().insert_text((50, 60), SPEC, fontsize=9)
    d.save(str(job))
    got = _run("""
from app import webapi
call = lambda n, **a: json.loads(webapi.call(n, json.dumps(a)))
out = {}
call("dlg_open", name="projanalysis", path=%r)
req = call("pa_ai_prompt")
out["req"] = [sorted(k for k in req if k != "ok"), "liquidated damages" in req["prompt"].lower()]
out["max"] = req.get("max_tokens")
bad = call("pa_ai_finish", text="A 99 storey tower.")
out["bad"] = bad.get("error", "")
st = call("pa_ai_finish", text="A new school building with site work.")
t = [r for r in st["rows"] if r["kind"] == "table"][0]
out["row"] = [[c["text"] for c in row[:2]] for row in t["rows"] if row[0]["text"].startswith("6. Summary (")]
out["changed"] = st["changed"]
b = call("pa_board")
out["board"] = b
print(json.dumps(out))
""" % str(job), tmp_path)
    assert got["req"] == [["max_tokens", "prompt", "system"], True]
    # room for a small model's thinking as well as the summary (chief's live test, Dec 22)
    assert got["max"] >= 1000
    assert "added a number" in got["bad"]
    assert got["row"] == [["6. Summary (Cloud AI)", "A new school building with site work."]]
    assert "quantisheet_project_analysis.json" in got["changed"]
    item = got["board"]["item"]
    assert item["status"] == "Undecided" and item["due"] == "2027-01-15" and item["due_time"]
    assert "due" in got["board"]["found"]
