"""Dec 12 (Jon: "yes" to job updates in a job's team chat channel; "need more workflow built in"): Team Chat. The chats
themselves are faked: urlopen is replaced, so nothing leaves the PC."""
import datetime as dt
import io
import json
import os
import urllib.error

import pytest

from app import chatpost, extnames as X, policy, secretstore, settings, weblink
from app.pm.store import ProjectStore

A_HOST, C_HOST = X.CHAT_A_HOST, X.CHAT_C_HOST
CHAT_A = f"https://{A_HOST}{X.CHAT_A_PATH}T000/B000/madeupmadeup"
CHAT_B = (f"https://prod-12.westus{X.CHAT_B_HOST_ENDS[0]}:443/workflows/abc/"
         "triggers/manual/paths/invoke?api-version=2016-06-01&sig=x")
CHAT_B2 = (f"https://default1234.ab.environment.api{X.CHAT_B_HOST_ENDS[1]}:443/"
          "powerautomate/automations/direct/workflows/abc/triggers/manual/"
          "paths/invoke?sig=x")
CHAT_C = (f"https://{C_HOST}{X.CHAT_C_PATH}AAAAmadeup/messages"
         "?key=k&token=t")


class _Resp(io.BytesIO):
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass


class FakeChat:
    def __init__(self):
        self.posts = []
        self.down = False
        self.refuse = None

    def __call__(self, req, timeout=None):
        if self.down:
            raise urllib.error.URLError("no route to host")
        if self.refuse:
            raise urllib.error.HTTPError(req.full_url, self.refuse, "no",
                                         {}, io.BytesIO(b"no_service"))
        self.posts.append((req.full_url, json.loads(req.data)))
        return _Resp(b"ok" if A_HOST in req.full_url else b"{}")

    def bodies(self, host=""):
        return [b for u, b in self.posts if host in u]


def _plain(t):
    """A card's title without its leading picture (an emoji)."""
    return t.split(" ", 1)[1] if t and not t[0].isalnum() else t


@pytest.fixture
def chat(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", {"author": "Pat Morgan"})
    vault = {}
    monkeypatch.setattr(secretstore, "set_secret",
                        lambda k, v: vault.__setitem__(k, v))
    monkeypatch.setattr(secretstore, "get_secret",
                        lambda k: vault.get(k, ""))
    fake = FakeChat()
    monkeypatch.setattr(chatpost, "_urlopen", fake)

    # send on this thread, not a new one
    monkeypatch.setattr(chatpost, "_background", lambda fn: fn())
    fake.vault = vault
    return fake


def test_only_the_three_chats_own_webhook_addresses():
    assert chatpost.kind_of(CHAT_A) == "chat_a"
    assert chatpost.kind_of(CHAT_B) == "chat_b"
    assert chatpost.kind_of(CHAT_B2) == "chat_b"
    assert chatpost.kind_of(CHAT_C) == "chat_c"
    for bad in (f"http://{A_HOST}/services/a",        # not https
                f"https://{A_HOST}.evil.example/services/a",
                f"https://evil.example/{A_HOST}/services/a",
                f"https://user:pw@{A_HOST}/services/a",
                f"https://{C_HOST}/v1/spaces/A/members",
                f"https://example{X.CHAT_B_HOST_ENDS[0]}/other", "", None):
        assert chatpost.kind_of(bad) == "", bad
    assert "workflow link" in chatpost.why_not(
        f"https://{A_HOST}/workflows/T/A/1/x")
    assert chatpost.why_not(CHAT_A) == ""


def test_nothing_is_sent_until_a_channel_is_added(chat, tmp_path):
    assert not chatpost.active()
    st = ProjectStore(str(tmp_path / "job"))
    st.save_record("rfi", {"subject": "Footing depth", "question": "How "
                           "deep?", "to": "Ann Arch", "status": "Open"})
    assert chat.posts == [] and chatpost.waiting() == 0


def test_the_webhook_is_a_secret_not_a_setting(chat):
    ch = chatpost.add_channel("#job-104", CHAT_A)
    assert ch["kind"] == "chat_a"
    assert CHAT_A not in json.dumps(settings._cache)
    assert chat.vault[f"team_chat_url_{ch['id']}"] == CHAT_A
    chatpost.remove_channel(ch["id"])
    assert chat.vault[f"team_chat_url_{ch['id']}"] == ""
    assert chatpost.config()["channels"] == []
    with pytest.raises(chatpost.ChatError):
        chatpost.add_channel("x", "https://example.com/hook")


def _store(tmp_path, name="Riverbend Library"):
    st = ProjectStore(str(tmp_path / "job"))
    st.data["name"] = name
    return st


def test_rfi_new_and_answered_go_to_the_job_channel_once(chat, tmp_path):
    chatpost.add_channel("#job-104", CHAT_A, jobs=["Riverbend Library"])
    chatpost.add_channel("#other-job", CHAT_C, jobs=["Other Job"])
    c = chatpost.config()
    c["people"] = {"Ann Arch": {"chat_a": "U0ANN", "chat_c": "users/42",
                                "chat_b": "ann@arch.example"}}
    chatpost.save_config(c)
    st = _store(tmp_path)
    r = st.save_record("rfi", {"subject": "Footing depth at C-4",
                               "question": "How deep is F3?",
                               "to": "Ann Arch", "due": "2026-12-20",
                               "status": "Draft"})
    assert chat.posts == []                     # a draft says nothing
    r = st.save_record("rfi", dict(r, status="Open"))
    assert len(chat.posts) == 1
    url, body = chat.posts[0]
    assert url == CHAT_A
    text = json.dumps(body)
    assert "New RFI: RFI-001 Footing depth at C-4" in text
    assert "<@U0ANN>" in body["blocks"][0]["text"]["text"]   # the ball
    btn = body["blocks"][-1]["elements"][0]
    assert btn["text"]["text"] == "Answer RFI" and btn["style"] == "primary"
    assert btn["url"].startswith("https://quantisheet.com/app/open.html#")
    assert "tool=rfi" in btn["url"] and f"id={r['_id']}" in btn["url"]
    assert "do=answer" in btn["url"]
    # the link carries no path of this computer
    assert str(tmp_path) not in text
    # the same change saved again: not posted again
    st.save_record("rfi", dict(r, status="Open", due="2026-12-21"))
    assert len(chat.posts) == 1
    st.save_record("rfi", dict(st.get("rfi", r["_id"]),
                               answer="36 in. below grade"))
    assert len(chat.posts) == 2
    assert "RFI answered" in json.dumps(chat.posts[1][1])
    assert "36 in. below grade" in json.dumps(chat.posts[1][1])
    st.save_record("rfi", dict(st.get("rfi", r["_id"]), status="Closed"))
    assert len(chat.posts) == 2                 # "answered" is said once


def test_each_chat_gets_its_own_card(chat):
    m = chatpost.card("New RFI: RFI-001 Footing", "Job 104", "How deep?",
                      [("Due", "2026-12-20")],
                      [("Answer RFI", "https://quantisheet.com/app/open."
                                      "html#x")], "rfi_new", ["Ann"])
    people = {"Ann": {"chat_a": "U1", "chat_c": "users/9",
                      "chat_b": "ann@arch.example"}}
    s = chatpost.payload("chat_a", m, people, "@here")
    assert s["blocks"][0]["text"]["text"].startswith("<@U1> <!here>")
    assert s["text"].startswith("<@U1> <!here> New RFI")
    g = chatpost.payload("chat_c", m, people)
    assert g["text"].startswith("<users/9>")
    w = g["cardsV2"][0]["card"]["sections"][0]["widgets"]
    assert w[-1]["buttonList"]["buttons"][0]["onClick"]["openLink"]["url"]
    t = chatpost.payload("chat_b", m, people)
    card = t["attachments"][0]["content"]
    assert t["type"] == "message" and card["type"] == "AdaptiveCard"
    assert card["actions"][0]["type"] == "Action.OpenUrl"
    assert card["msteams"]["entities"][0]["mentioned"]["id"] == \
        "ann@arch.example"
    assert "<at>Ann</at>" in card["body"][0]["text"]
    # chat A's own markup in a title can't ping anyone
    s = chatpost.payload("chat_a", dict(m, title="<!channel> & co"))
    assert "&lt;!channel&gt; &amp; co" in s["blocks"][0]["text"]["text"]


def test_submittals_punch_daily_and_change_events(chat, tmp_path):
    chatpost.add_channel("Chat B", CHAT_B, events=list(chatpost.EVENTS))
    st = _store(tmp_path)
    s = st.save_record("submittal", {"title": "Door hardware",
                                      "spec": "08 71 00",
                                      "status": "Not Submitted"})
    st.save_record("submittal", dict(s, status="In Review"))
    st.save_record("submittal", dict(st.get("submittal", s["_id"]),
                                     status="Revise and Resubmit"))
    p = st.save_record("punch", {"title": "Touch up paint", "assignee":
                                 "Sam Sub", "status": "Work Required"})
    st.save_record("punch", dict(p, status="Ready for Review"))
    st.save_record("punch", dict(st.get("punch", p["_id"]), status="Closed"))
    d = st.save_record("daily", {"date": "2026-12-12", "work": "Poured "
                                 "footings on grid C", "manpower": [
                                     {"company": "Acme", "workers": 6}],
                                 "status": "Draft"})
    st.save_record("daily", dict(d, status="Submitted"))
    e = st.save_record("event", {"title": "Extra footing", "status": "Open",
                                 "lines": [{"price": 1200}]})
    st.save_record("event", dict(e, status="Approved"))
    titles = [_plain(b["attachments"][0]["content"]["body"][0]["text"])
              for b in chat.bodies(X.CHAT_B_HOST_ENDS[0])]
    assert titles == [
        "Submittal for review: 08 71 00-001 Door hardware",
        "Submittal revise and resubmit: 08 71 00-001 Door hardware",
        "Punch item assigned: P-0001 Touch up paint",
        "Ready for review: P-0001 Touch up paint",
        "Punch item closed: P-0001 Touch up paint",
        "Daily log 2026-12-12",
        "Change event opened: CE-001 Extra footing",
        "Change event approved: CE-001 Extra footing"]
    daily = json.dumps(chat.bodies()[5])
    assert "Poured footings on grid C" in daily and '"6"' in daily
    assert "$1,200.00" in json.dumps(chat.bodies()[7])


def test_workflow_rfi_with_cost_impact_starts_a_change_event(chat,
                                                              tmp_path):
    chatpost.add_channel("#job", CHAT_A, events=["rfi_answered",
                                                "change_new"])
    st = _store(tmp_path)
    r = st.save_record("rfi", {"subject": "Footing depth", "question": "?",
                               "to": "Ann", "status": "Open"})
    st.save_record("rfi", dict(r, answer="Go to 48 in.", cost_impact="Yes",
                               cost_amount=2500, schedule_days=2))
    evs = st.list("event")
    assert len(evs) == 1
    ev = evs[0]
    assert ev["rfi"] == r["_id"] and ev["status"] == "Open"
    assert ev["lines"][0]["price"] == 2500.0 and ev["days"] == 2
    assert st.get("rfi", r["_id"])["change_event"] == ev["_id"]
    said = [_plain(b["text"]) for b in chat.bodies()]
    assert said[0].startswith("RFI answered") and \
        said[1].startswith("Change event opened")
    # closing it later doesn't start a second one
    st.save_record("rfi", dict(st.get("rfi", r["_id"]), status="Closed"))
    assert len(st.list("event")) == 1
    # turned off: an answered RFI with a cost impact starts nothing
    c = chatpost.config()
    c["flows"]["rfi_to_change"] = False
    chatpost.save_config(c)
    r2 = st.save_record("rfi", {"subject": "B", "question": "?",
                                "status": "Open"})
    st.save_record("rfi", dict(r2, answer="x", cost_impact="Yes"))
    assert len(st.list("event")) == 1


def test_no_connection_waits_in_the_outbox(chat):
    ch = chatpost.add_channel("#job", CHAT_A)
    chat.down = True
    res = chatpost.post(ch, chatpost.test_card(ch), wait=True)
    assert res == {"sent": 0, "waiting": 1, "failed": []}
    chat.down = False
    assert chatpost.flush()["sent"] == 1 and chatpost.waiting() == 0
    # two days later it is dropped, and the log says so
    chat.down = True
    chatpost.post(ch, chatpost.test_card(ch), wait=True)
    res = chatpost.flush(now=dt.datetime.now() + dt.timedelta(hours=49))
    assert res["waiting"] == 0 and len(res["failed"]) == 1
    assert "dropped" in chatpost.config()["log"][-1]["result"]


def test_a_removed_webhook_says_what_to_do(chat):
    ch = chatpost.add_channel("#job", CHAT_A)
    chat.refuse = 404
    res = chatpost.post(ch, chatpost.test_card(ch), wait=True)
    assert "removed" in res["failed"][0] and chatpost.waiting() == 0


def test_it_can_turn_it_off(chat, monkeypatch, tmp_path):
    chatpost.add_channel("#job", CHAT_A)
    monkeypatch.setattr(policy, "all_set", lambda: {"DisableTeamChat": 1})
    assert not chatpost.active()
    st = _store(tmp_path)
    st.save_record("rfi", {"subject": "x", "question": "?",
                           "status": "Open"})
    assert chat.posts == []
    with pytest.raises(policy.Blocked):
        chatpost.send_now(CHAT_A, {"text": "x"})
    assert "teamchat" in policy.NETWORK
    assert A_HOST in policy.NETWORK["teamchat"][1]


def test_paused_and_other_jobs_say_nothing(chat, tmp_path):
    chatpost.add_channel("#job", CHAT_A, jobs=["Another Job"])
    st = _store(tmp_path)
    st.save_record("rfi", {"subject": "x", "question": "?", "status": "Open"})
    assert chat.posts == []
    chatpost.add_channel("#all", CHAT_C)
    c = chatpost.config()
    c["paused"] = True
    chatpost.save_config(c)
    st.save_record("rfi", {"subject": "y", "question": "?", "status": "Open"})
    assert chat.posts == []


def test_bid_won_and_lost(chat, monkeypatch, tmp_path):
    from app import bidboard
    chatpost.add_channel("#estimating", CHAT_A, events=["bid_result"])
    o = bidboard.save({"project": "Riverbend Library", "gc": "Example GC",
                       "amount": "412000", "status": "Submitted",
                       "estimator": "Lee"})
    assert chat.posts == []
    bidboard.set_status(o["id"], "Won")
    assert _plain(chat.bodies()[0]["text"]) == "Bid won: Riverbend Library"
    assert "$412,000.00" in json.dumps(chat.bodies()[0])
    bidboard.set_status(o["id"], "Won")
    assert len(chat.posts) == 1


def test_morning_summary_names_whats_late_and_who_has_it(chat, tmp_path,
                                                         monkeypatch):
    chatpost.add_channel("#job", CHAT_A, events=["digest", "bid_due"])
    st = _store(tmp_path)
    today = dt.date(2026, 12, 14)                       # a Monday
    st.save_record("rfi", {"subject": "Footing", "question": "?",
                           "to": "Ann Arch", "status": "Open",
                           "due": "2026-12-10"})
    st.save_record("punch", {"title": "Paint", "assignee": "Sam",
                             "status": "Work Required",
                             "due": "2026-12-16"})
    st.save_record("rfi", {"subject": "Closed one", "question": "?",
                           "status": "Closed", "due": "2026-12-01"})
    chat.posts.clear()
    late, soon = chatpost.summary_rows(st, today)
    assert [t for _, t, _ in late] == ["RFI-001 Footing (4 days late, "
                                       "Ann Arch)"]
    assert [t for _, t, _ in soon] == ["P-0001 Paint (due 2026-12-16, "
                                       "Sam)"]
    from app import bidboard
    bidboard.save({"project": "Pool House", "gc": "GC", "due": "2026-12-15",
                   "status": "Accepted"})
    now = dt.datetime(2026, 12, 14, 7, 5)
    assert chatpost.digest_due(now=now)
    n = chatpost.run_digest([st.folder], now=now,
                            open_store=lambda f: st)
    assert n == 2
    first = json.dumps(chat.bodies()[0])
    assert "Morning summary: Riverbend Library" in first
    assert "4 days late" in first
    assert _plain(chat.bodies()[1]["text"]) == "Bid due tomorrow: Pool House"
    assert not chatpost.digest_due(now=now)             # once a day
    assert not chatpost.digest_due(now=dt.datetime(2026, 12, 19, 8))  # Sat


def test_addenda_arriving_in_the_plan_folder(chat):
    chatpost.add_channel("#job", CHAT_A, events=["addendum"])
    items = [{"rel": "Addendum 02.pdf", "kind": "Addenda", "mtime": 1},
             {"rel": "A-101 rev 3.pdf", "kind": "Drawings", "mtime": 2}]
    assert chatpost.on_plan_files("Riverbend", items, 1, "C:/x/set.pdf") == 1
    t = json.dumps(chat.bodies()[0])
    assert "1 addendum file(s) arrived: Riverbend" in t
    assert "Logged in the Addenda Gate" in t
    assert chatpost.on_plan_files("Riverbend", items, 1) == 0   # once


def test_a_drawing_rfi_the_web_posted_is_not_posted_again(chat, tmp_path):
    import fitz
    from app import rfilink, rfilog
    chatpost.add_channel("#job", CHAT_A)
    folder = tmp_path / "job"
    st = ProjectStore(str(folder))
    st.save(now=True)
    doc = fitz.open()
    doc.new_page()
    it = rfilog.add_pin(doc, 0, (100, 100), title="Pinned on a phone",
                        question="?", source="web", chat="web")
    pdf = str(folder / "set.pdf")
    doc.save(pdf)
    rfilink.sync(doc, pdf, st)
    assert st.list("rfi")[0]["pdf_rfi"]["chat"] == "web"
    assert chat.posts == []
    it2 = rfilog.add_pin(doc, 0, (200, 100), title="Pinned on the PC",
                         question="?")
    rfilink.sync(doc, pdf, st)
    assert len(chat.posts) == 1
    body = json.dumps(chat.posts[0][1])
    assert "Pinned on the PC" in body and "Open on Drawing" in body
    assert "file=set.pdf" in body and "page=1" in body
    assert it and it2


def test_item_links_from_the_chat_buttons():
    ok = weblink.item_from("quantisheet://item?job=Riverbend%20Library&"
                           "tool=rfi&id=ab12&no=RFI-004&do=answer")
    assert ok["job"] == "Riverbend Library" and ok["tool"] == "rfi"
    assert ok["id"] == "ab12" and ok["do"] == "answer"
    p = weblink.item_from("quantisheet://item?tool=pdf&file=set.pdf&page=3")
    assert p["file"] == "set.pdf" and p["page"] == "3"
    for bad in ("quantisheet://item?tool=pdf&file=..%2F..%2Fx.pdf",
                "quantisheet://item?tool=pdf&file=C%3A%5Cx.pdf",
                "quantisheet://item?tool=pdf&file=set.exe",
                "quantisheet://item?tool=pdf&page=3a",
                "quantisheet://item?tool=r%20m",
                "quantisheet://item?job=a",
                "quantisheet://open?path=x", "https://item?tool=rfi"):
        assert weblink.item_from(bad) is None, bad
    assert weblink.item_links(["qs", "quantisheet://item?tool=rfi&id=1",
                               "x.pdf"]) == ["quantisheet://item?tool=rfi&"
                                             "id=1"]


def test_the_link_page_is_in_the_web_build_and_opens_the_app():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    page = open(os.path.join(root, "web_app", "open.html"),
                encoding="utf-8").read()
    js = open(os.path.join(root, "web_app", "open.js"),
              encoding="utf-8").read()
    assert '<script src="open.js">' in page and "<script>" not in page
    assert "quantisheet://item?" in js and "location.hash" in js
    for word in ("fetch(", "XMLHttpRequest", "localStorage", "sendBeacon"):
        assert word not in js               # nothing leaves the phone
    assert "open.html" in open(os.path.join(root, "tools",
                                            "build_web_app.py")).read()


def test_web_cards_are_the_desktops(chat):
    from app import webapi
    j = webapi.chat_card("chat_a", {"type": "rfi_new", "job": "Job 104",
                                   "number": "RFI-004", "title": "Footing",
                                   "question": "How deep?", "page": 2,
                                   "file": "set.pdf", "sheet": "S-101"})["body"]
    t = json.dumps(j)
    assert "New RFI: RFI-004 Footing" in t and "Open on Drawing" in t
    assert "Answer RFI" not in t and "page=3" in t
    u = webapi.chat_card("chat_c", {"type": "update", "kind": "daily",
                                   "job": "Job 104", "text": "6 on site",
                                   "sheet": "A-101", "page": 4,
                                   "file": "set.pdf"})["body"]
    assert u["cardsV2"][0]["card"]["header"]["title"].startswith(
        "\U0001F4CB Field report: Job 104")
    assert webapi.chat_check(CHAT_A) == {"kind": "chat_a", "why": ""}
    # what the page gets: the card under "body", not mixed with the call's
    # own "ok" (Chat C refuses fields it doesn't know)
    got = json.loads(webapi.call("chat_card", json.dumps(
        {"kind": "chat_c", "card": {"type": "test"}})))
    assert got["ok"] and set(got["body"]) == {"text", "cardsV2"}


def test_post_to_team_chat_on_a_record(chat, tmp_path):
    from app.pm import actions
    st = _store(tmp_path)
    r = st.save_record("rfi", {"subject": "Footing", "question": "?",
                               "status": "Draft"})
    assert "Post to Team Chat" not in [a[0] for a in
                                       actions.available("rfi", r)]
    chatpost.add_channel("#job", CHAT_A, events=[])  # takes nothing by itself
    assert "Post to Team Chat" in [a[0] for a in actions.available("rfi", r)]
    said = []
    ctx = actions.Ctx(st, notify=said.append)
    actions.run(ctx, "rfi", r, "Post to Team Chat")
    assert said[-1] == "Posted to #job."
    assert "New RFI: RFI-001 Footing" in json.dumps(chat.posts[-1][1])


def test_team_chat_window(chat, monkeypatch, tmp_path):
    from PySide6.QtWidgets import QApplication, QMessageBox
    QApplication.instance() or QApplication([])
    monkeypatch.setattr(QMessageBox, "question",
                        staticmethod(lambda *a, **k: QMessageBox.Yes))
    from app import chatpost_ui
    d = chatpost_ui.TeamChatDialog()
    assert d.list.count() == 0 and not d.b_test.isEnabled()
    d.name.setText("#job-104")
    d.url.setText("https://example.com/not-a-hook")
    assert d.save_channel() is None and "isn't a team chat" in d.status.text()
    d.url.setText(CHAT_C)
    assert d.kind.text() == "Chat C"
    d.jobs.setText("Riverbend Library, Pool House")
    ch = d.save_channel()
    assert ch["jobs"] == ["Riverbend Library", "Pool House"]
    assert d.list.count() == 1 and d.b_test.isEnabled()
    assert d.send_test(wait=True)
    assert "connected" in json.dumps(chat.bodies(C_HOST)[-1])
    # who's who
    d._add_person_row("Ann Arch", {"chat_a": "U0ANN"})
    assert d.save_people() == {"Ann Arch": {"chat_a": "U0ANN", "chat_c": "",
                                            "chat_b": ""}}
    # workflow
    d.flow["addenda_gate"].setChecked(True)
    d.link_base.setText("http://insecure.example/open.html")
    assert d.save_flows() is None
    d.link_base.setText(chatpost.LINK_BASE)
    assert d.save_flows()["flows"]["addenda_gate"] is True
    # sent log and the outbox
    d.refresh()
    assert d.sent.rowCount() >= 1
    chat.down = True
    chatpost.post(chatpost.config()["channels"][0],
                  chatpost.test_card(ch), wait=True)
    chat.down = False
    assert d.flush_now()["sent"] == 1
    d.remove_channel()
    assert chatpost.config()["channels"] == []


def test_a_chat_button_opens_the_item(chat, monkeypatch, tmp_path):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from app import chatpost_ui
    from app.pm import center
    st = _store(tmp_path)
    st.save(now=True)
    r = st.save_record("punch", {"title": "Paint", "status": "Draft"})
    st.flush(force=True)
    opened = {}

    class W:
        def __init__(self):
            self.store = st

        def show(self):
            pass
        raise_ = activateWindow = show

        def open_record(self, tool, rid):
            opened["rec"] = (tool, rid)

        def show_tool(self, tool):
            opened["tool"] = tool
    monkeypatch.setattr(center, "open_center", lambda f, p=None: W())
    said = []

    class Main:
        _path = None
        _view = None

        def _flash(self, t, ms=0):
            said.append(t)
    item = weblink.item_from("quantisheet://item?job=Riverbend%20Library&"
                             f"tool=punch&id={r['_id']}&no=P-0001")
    assert chatpost_ui.open_link(Main(), item, folders=[st.folder])
    assert opened["rec"] == ("punch", r["_id"])
    item["job"] = "Some Other Job"
    assert chatpost_ui.open_link(Main(), item, folders=[st.folder]) is None
    assert "isn't among this computer's recent" in said[-1]
    # a drawing: found by its name in the job's folder, opened at the page
    pdf = os.path.join(st.folder, "Drawings", "set.pdf")
    os.makedirs(os.path.dirname(pdf))
    open(pdf, "wb").write(b"%PDF-1.4")

    class View:
        def __init__(self):
            self.page = 0

        def go_to(self, p):
            self.page = p

    class Main2(Main):
        def __init__(self):
            self._view = View()
            self.opened = []

        def open_path(self, p):
            self.opened.append(p)
    m = Main2()
    item = weblink.item_from("quantisheet://item?job=Riverbend%20Library&"
                             "tool=pdf&file=set.pdf&page=3")
    assert chatpost_ui.open_link(m, item, folders=[st.folder]) == pdf
    assert m.opened == [pdf] and m._view.page == 2
