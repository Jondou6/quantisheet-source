"""AI on phones with the person's own Cloud AI key (Dec 22): AI
Connection in the web build's >> menu keeps the key encrypted on the
device, and Clean Up with AI (Daily Log), Word It with AI (punch items)
and Sum Up with AI (Ask the Project) send their prompts from the device
straight to the AI. The same buttons are on the desktop, with the AI
picked in Review > AI Connection. Whatever the AI sends back is checked:
it may reword, never add a number. A stand-in AI throughout."""
import json
import os
import re

import fitz
import pytest

from app import extnames, fieldai, webapi

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(*p):
    return open(os.path.join(ROOT, *p), encoding="utf-8").read()


DAY = {"date": "2026-12-22", "notes": "acme 6 guys hung board L2\nrain stopped work 2 hrs",
       "work": "hung board L2", "safety": "", "inspections_note": "city guy passed footing",
       "manpower": [{"company": "Acme Drywall", "workers": 6, "trade": "Drywall"}]}


def test_daily_prompt_and_check():
    with pytest.raises(fieldai.AIReplyError):
        fieldai.daily_prompt({"date": "2026-12-22"})
    req = fieldai.daily_prompt(DAY)
    assert "Acme Drywall 6" in req["prompt"] and "city guy passed footing" in req["prompt"]
    assert "JSON" in req["system"] and req["max_tokens"] > 0
    good = json.dumps({"work": "Acme Drywall (6 workers) hung board on Level 2.",
                       "safety": "", "inspections_note": "City inspector passed the footing."})
    got = fieldai.daily_check(DAY, "```json\n" + good + "\n```")
    assert got["work"].startswith("Acme Drywall") and got["safety"] == ""
    # a number the notes didn't have: not used
    bad = json.dumps({"work": "Acme Drywall (8 workers) hung board on Level 2."})
    with pytest.raises(fieldai.AIReplyError, match="8"):
        fieldai.daily_check(DAY, bad)
    with pytest.raises(fieldai.AIReplyError):
        fieldai.daily_check(DAY, "Sorry, I can't help with that.")
    with pytest.raises(fieldai.AIReplyError):
        fieldai.daily_check(DAY, json.dumps({"work": "", "safety": ""}))


def test_punch_prompt_and_check():
    with pytest.raises(fieldai.AIReplyError):
        fieldai.punch_prompt({"description": " "})
    f = {"description": "tile crackd at shower curb unit 204", "location": "", "trade": ""}
    req = fieldai.punch_prompt(f)
    assert "tile crackd" in req["prompt"] and "trade" in req["prompt"]
    got = fieldai.punch_check(f, 'Here: {"description": "Replace the cracked tile at the shower curb in Unit 204.", "trade": "Tile"}')
    assert got == {"description": "Replace the cracked tile at the shower curb in Unit 204.", "trade": "Tile"}
    with pytest.raises(fieldai.AIReplyError):
        fieldai.punch_check(f, '{"description": "Replace 3 cracked tiles in Unit 204.", "trade": "Tile"}')


def test_web_calls(tmp_path):
    # the page's own Python: the prompt, then the check (the field calls
    # carry the job's path; these don't need it)
    p = str(tmp_path / "job.pdf")
    d = fitz.open(); d.new_page(); d.save(p)
    r = json.loads(webapi.call("ai_daily_prompt", json.dumps({"path": p, "fields": DAY})))
    assert r["ok"] and "NOTES:" in r["prompt"]
    text = json.dumps({"work": "Acme Drywall hung board on Level 2.", "safety": "", "inspections_note": ""})
    r = json.loads(webapi.call("ai_daily_check", json.dumps({"path": p, "fields": DAY, "text": text})))
    assert r["ok"] and r["fields"]["work"].startswith("Acme")
    r = json.loads(webapi.call("ai_punch_check", json.dumps({"path": p, "fields": {"description": "x"},
                                                             "text": '{"description": "Fix 9 things"}'})))
    assert not r["ok"] and "number" in r["error"]
    r = json.loads(webapi.call("ai_models", "{}"))
    assert [m["id"] for m in r["models"]] == [m for m, _w in extnames.CLOUD_AI_MODELS]


def test_ask_the_project_summary(tmp_path):
    p = str(tmp_path / "specs.pdf")
    d = fitz.open()
    pg = d.new_page()
    pg.insert_text((72, 100), "Liquidated damages shall be 500 dollars per calendar day of delay.", fontsize=10)
    pg.insert_text((72, 130), "Contract time is 180 calendar days from notice to proceed.", fontsize=10)
    d.save(p)
    req = webapi.ask_ai_prompt(p, "liquidated damages", "Specs")
    assert "Liquidated damages shall be 500" in req["prompt"]
    ok = webapi.ask_ai_finish(p, "liquidated damages", "Liquidated damages are 500 dollars per calendar day [1].", "Specs")
    assert ok["answer"].startswith("Liquidated damages") and not ok["error"]
    bad = webapi.ask_ai_finish(p, "liquidated damages", "They are 900 dollars a day [1].", "Specs")
    assert not bad["answer"] and "number" in bad["error"]
    with pytest.raises(ValueError):
        webapi.ask_ai_prompt(p, "roofing warranty manufacturer", "Specs")


def test_web_page_parts():
    ai = _read("web_app", "web-ai.js")
    # the key: encrypted with a browser key that can't be taken out
    assert '"AES-GCM"' in ai and "generateKey" in ai and ", false, [" in ai and "indexedDB" in ai
    assert "AI Connection" in ai and "Forget Key" in ai and "qsAIMenuBtn" in ai
    # no program's name, no address in the page itself (web-extnames.js has them)
    assert not re.search(r"anthropic|claude", ai, re.I)
    ext = _read("web_app", "web-extnames.js")
    for mid, what in extnames.CLOUD_AI_MODELS:
        assert '["' + mid + '", "' + what + '"]' in ext
    assert "https://" + extnames.CLOUD_AI_HOST + "/v1/messages" in ext
    assert "https://" + extnames.CLOUD_AI_HOST in _read("cloudflare", "site", "app-csp.txt")
    field = _read("web_app", "web-field.js")
    assert "Clean Up with AI" in field and "Word It with AI" in field and "Use This" in field and "Keep Mine" in field
    assert '"ai_daily_prompt", "ai_daily_check"' in field and '"ai_punch_prompt", "ai_punch_check"' in field
    ask = _read("web_app", "web-ask.js")
    assert "Sum Up with AI" in ask and '"ask_ai_prompt", "ask_ai_finish"' in ask
    build = _read("tools", "build_web_app.py")
    assert build.count('"web-ai.js"') >= 2
    assert "app.fieldai" in _read("tools", "web_modules.txt")


def test_desktop_buttons(monkeypatch):
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    assert QApplication.instance() or QApplication([])
    import app.main_window  # noqa: F401  (import order)
    from app.fielddaily_ui import DayDialog
    from app.fieldpins_ui import PunchItemDialog
    sent = []

    def stand_in(req):
        sent.append(req)
        if "punch list item" in req["prompt"]:
            return '{"description": "Replace the cracked tile at the shower curb.", "trade": "Tile"}'
        return json.dumps({"work": "Acme Drywall hung board on Level 2.", "safety": "",
                           "inspections_note": "The city inspector passed the footing."})
    monkeypatch.setattr(fieldai, "ask_desktop", stand_in)
    monkeypatch.setattr(fieldai, "offer", lambda parent, title, rows: True)
    doc = fitz.open(); doc.new_page()
    dd = DayDialog(doc, dict(DAY, id="DL-001", status="Draft", weekday="Tue"))
    dd.ai_clean()
    assert dd.texts["work"].toPlainText() == "Acme Drywall hung board on Level 2."
    assert dd.texts["inspections_note"].toPlainText().startswith("The city inspector")
    pd = PunchItemDialog(None, doc, page=0)
    pd.desc.setText("tile crackd at shower curb")
    pd.ai_word()
    assert pd.desc.text() == "Replace the cracked tile at the shower curb." and pd.trade.text() == "Tile"
    # Keep Mine leaves what was typed
    monkeypatch.setattr(fieldai, "offer", lambda parent, title, rows: False)
    pd.desc.setText("door sticks"); pd.trade.setText("")
    pd.ai_word()
    assert pd.desc.text() == "door sticks" and len(sent) == 3
