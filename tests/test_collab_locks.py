"""Dec 12: several estimators measuring the same plan set at
once over the office relay - markup locks, sheet claims, who is where."""
import socket
import time

import pytest

from app.collab import locks as lk


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def _pair():
    clk = Clock()
    a = lk.LockTable("aaa", "Maria", clock=clk)
    b = lk.LockTable("bbb", "Dev", clock=clk)
    return a, b, clk


def _deliver(msg, *tables):
    if msg:
        for t in tables:
            t.apply(*msg)


def test_keys():
    assert lk.markup_key({"target": "abc"}) == "markup:abc"
    assert lk.markup_key({"xref": 12}) == "markup:x12"
    assert lk.markup_key({"xref": True}) == ""
    assert lk.markup_key({}) == ""
    assert lk.sheet_key(3) == "sheet:3"
    assert lk.sheet_key(3, "  Dry  Wall ") == "sheet:3:dry wall"
    assert lk.sheet_key(-1) == "" and lk.sheet_key("x") == ""


def test_lock_blocks_the_other_estimator_and_unlock_frees_it():
    a, b, _ = _pair()
    msg, other = a.claim("markup:m1", page=0, rect=[1, 2, 3, 4])
    assert other is None and msg[0] == "lock"
    _deliver(msg, b)
    e = b.blocked({"target": "m1"})
    assert e and e["name"] == "Maria" and e["rect"] == [1.0, 2.0, 3.0, 4.0]
    assert a.blocked({"target": "m1"}) is None      # my own lock
    # B can't take it while A has it
    msg2, held = b.claim("markup:m1")
    assert msg2 is None and held["holder"] == "aaa"
    assert [x["name"] for x in b.others_on_page(0)] == ["Maria"]
    _deliver(a.release(["markup:m1"]), b)
    assert b.blocked({"target": "m1"}) is None


def test_simultaneous_claims_agree_on_one_winner():
    a, b, _ = _pair()
    ma, _ = a.claim("sheet:2:drywall", page=2, what="Drywall")
    mb, _ = b.claim("sheet:2:drywall", page=2, what="Drywall")
    # both sent at stamp 1; both copies keep the lower (stamp, holder)
    _deliver(mb, a)
    _deliver(ma, b)
    assert a.entries["sheet:2:drywall"]["holder"] == "aaa"
    assert b.entries["sheet:2:drywall"]["holder"] == "aaa"
    assert b.lost and b.lost[0]["name"] == "Maria"   # Dev is told
    assert not a.lost


def test_lease_lapses_without_heartbeat_and_heartbeat_keeps_it():
    a, b, clk = _pair()
    _deliver(a.claim("markup:m1", page=0, rect=[0, 0, 5, 5])[0], b)
    clk.t += lk.LEASE - 1
    _deliver(a.heartbeat(), b)                       # renewed
    clk.t += lk.LEASE - 1
    assert b.blocked({"target": "m1"})
    clk.t += 5                                       # A's PC went away
    assert b.blocked({"target": "m1"}) is None
    assert b.expire() and "markup:m1" not in b.entries


def test_late_joiner_learns_locks_from_heartbeat_and_bye_drops():
    a, b, _ = _pair()
    a.claim("markup:m1", page=0, rect=[0, 0, 5, 5])
    a.claim("sheet:0", page=0)
    c = lk.LockTable("ccc", "Sam")
    _deliver(a.heartbeat(), c)
    assert c.blocked({"target": "m1"}) and c.claim_conflict(0, "Doors")
    assert c.drop("aaa") and not c.entries


def test_presence_and_roster():
    a, b, _ = _pair()
    a.page, a.trade = 0, "Drywall"
    b.apply("presence", {"holder": "aaa", "name": "Maria", "page": 4,
                         "trade": "Drywall"})
    _deliver(a.claim("sheet:4:drywall", page=4, what="Drywall")[0], b)
    _deliver(a.claim("markup:m9", page=4, rect=[0, 0, 1, 1])[0], b)
    rows = b.roster()
    assert rows[0]["name"] == "Dev (you)"
    maria = rows[1]
    assert maria["name"] == "Maria" and maria["page"] == 4
    assert maria["markups"] == 1 and maria["claims"][0]["what"] == "Drywall"
    assert lk.claim_text(maria["claims"][0]) == "Maria - Drywall on page 5"


def test_bad_messages_are_ignored():
    a, b, _ = _pair()
    for bad in ({"key": "rm -rf", "holder": "x"}, {"key": "markup:1"},
                {"key": "markup:1", "holder": "x" * 99},
                {"key": "markup:1", "holder": "x", "stamp": "nan?"},
                "not a dict", None):
        assert not b.apply("lock", bad)
    assert not b.apply("locks", {"entries": "nope"})
    assert not b.apply("unlock", {"keys": "markup:1", "holder": "x"})
    # someone can't unlock another person's lock
    _deliver(a.claim("markup:m1")[0], b)
    assert not b.apply("unlock", {"keys": ["markup:m1"], "holder": "zzz"})
    assert b.blocked({"target": "m1"})
    # a rect full of junk is dropped, the lock kept
    assert b.apply("lock", {"key": "markup:m2", "holder": "q", "stamp": 1,
                            "rect": [1, "x", 3, 4]})
    assert b.entries["markup:m2"]["rect"] is None


# ---- the session and the viewer's refusal ---------------------------------
fitz = pytest.importorskip("fitz")


class View:
    def __init__(self):
        self.doc = fitz.open()
        self.doc.new_page()
        self.page = 0
        self.updates = 0

    def _render(self):
        pass

    def update(self):
        self.updates += 1


def _session(name, sent):
    from app.collab.session import CollabSession
    s = CollabSession(View(), "ws://127.0.0.1:1", role="peer",
                      host_name=name)
    s.locks.name = name
    s.client.send_event = lambda n, p=None: sent.append((s, n, p))
    return s


def test_sessions_lock_claim_and_leave():
    sent = []
    a, b = _session("Maria", sent), _session("Dev", sent)

    def pump():
        while sent:
            src, n, p = sent.pop(0)
            for s in (a, b):
                if s is not src:
                    s._on_event({"name": n, "payload": p})
    assert a.hold(0, [({"target": "m1"}, [0, 0, 10, 10])]) == []
    pump()
    assert b.blocked({"target": "m1"})["name"] == "Maria"
    taken = b.hold(0, [({"target": "m1"}, [0, 0, 10, 10])])
    assert taken and taken[0]["name"] == "Maria"
    # selecting something else lets go of m1
    a.hold(0, [({"target": "m2"}, [0, 0, 1, 1])])
    pump()
    assert b.blocked({"target": "m1"}) is None
    assert b.blocked({"target": "m2"})
    # claims
    assert a.claim_sheet(0, "Drywall") is None
    pump()
    other = b.claim_sheet(0, "drywall")
    assert other and other["name"] == "Maria"
    assert b.claim_sheet(0, "Doors") is None          # other trade is fine
    pump()
    assert a.trade == "Drywall"
    # Maria leaves: everything she held goes at once
    a.client.stop = lambda: None
    a.stop()
    pump()
    assert b.blocked({"target": "m2"}) is None
    assert not [e for e in b.locks.claims() if e["holder"] == a.client.client_id]


def test_viewer_refuses_to_change_a_locked_markup(monkeypatch):
    pytest.importorskip("PySide6")
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from app import annotate
    from app.viewer import PdfView
    doc = fitz.open()
    doc.new_page()
    v = PdfView(doc)
    op = annotate.new_op("add_rect", 0, rect=[50, 50, 120, 120])
    annotate.apply_op(doc, op, fresh=True)
    sent = []
    s = _session("Dev", sent)
    s.view = v
    v.session = s
    msgs = []
    v.status.connect(msgs.append)
    # Maria (another PC) has it selected
    s._on_event({"name": "lock", "payload": {
        "key": "markup:" + op["id"], "holder": "maria", "name": "Maria",
        "stamp": 1, "page": 0, "rect": [50, 50, 120, 120]}})
    assert v.do_op("delete_annot", 0, target=op["id"]) is False
    assert "Maria" in msgs[-1]
    assert len(list(annotate.iter_annots(doc[0]))) == 1
    assert not [n for _s, n, _p in sent if n == "op"]   # nothing shared
    # she clicks off it: now it can go
    s._on_event({"name": "unlock", "payload": {
        "keys": ["markup:" + op["id"]], "holder": "maria"}})
    assert v.do_op("delete_annot", 0, target=op["id"])


# ---- over a real relay ------------------------------------------------------
def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _wait(cond, timeout=10):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.05)
    return False


def test_locks_cross_the_office_relay():
    pytest.importorskip("websockets")
    from app.collab import relay
    from app.collab.session import CollabSession
    ws_port, http_port = _free_port(), _free_port()
    relay.start_background("127.0.0.1", ws_port, http_port)
    url = f"ws://127.0.0.1:{ws_port}"
    a = CollabSession(View(), url, room="locks", password="pw",
                      role="host", host_name="Maria")
    b = CollabSession(View(), url, room="locks", password="pw",
                      role="peer", host_name="Dev")
    a.locks.name, b.locks.name = "Maria", "Dev"
    for s in (a, b):
        # callbacks run where they arrive (no Qt event loop in a test run;
        # the fake views are plain objects)
        s._gui = type("Direct", (), {"post": staticmethod(lambda fn: fn())})()
        s.client.on_event = (lambda s: lambda m: s._on_event(m))(s)
        s.client.on_connect = s._on_connect
        s.client.on_peers = s._on_peers
        s._timer = None
        s.client.start()
        time.sleep(0.2)
    try:
        assert _wait(lambda: a.client.connected and b.client.connected)
        a.hold(0, [({"target": "wall-7"}, [10, 10, 90, 40])])
        a.claim_sheet(0, "Framing")
        assert _wait(lambda: b.blocked({"target": "wall-7"}) is not None)
        assert _wait(lambda: b.locks.claim_conflict(0, "framing"))
        assert _wait(lambda: any(r["name"] == "Maria"
                                 for r in b.locks.roster()))
    finally:
        for s in (a, b):
            s.client.stop()
