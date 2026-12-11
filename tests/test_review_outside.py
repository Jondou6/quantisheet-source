"""Dec 10: guests from another company join a review from a browser
(Live Collaboration > Share with people outside the office).

The review goes through QuantiSheet's review server
(cloudflare/review-relay-worker.js, Cloudflare's Free plan) instead of the
PC's own relay, which only the office network can reach. The desktop
(Windows, Mac, Linux), the guests' browser page (app/collab/web/index.html)
and the web version (web_app/web-review.js: iPhone, iPad, Android, the
website) all speak the same messages.

The Worker's own rules: `node cloudflare/test_review_relay.mjs`. A whole
review in real browsers: `node tools/web_test/review_run.js DIR`."""
import asyncio
import http.server
import importlib.util
import json
import os
import re
import shutil
import socket
import subprocess
import threading
import time

import pytest

pytest.importorskip("websockets")

from app import policy, settings                               # noqa: E402
from app.collab import client, invite                          # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


WORKER = _read("cloudflare", "review-relay-worker.js")
PAGE = _read("app", "collab", "web", "index.html")
WEB = _read("web_app", "web-review.js")


@pytest.fixture(autouse=True)
def cfg(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)
    return tmp_path


def _port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


# ---- the link ---------------------------------------------------------------

def test_outside_link_round_trip():
    room, key = invite.new_room(hosted=True)
    link = invite.make_hosted(room, key)
    assert link == f"https://review.quantisheet.com/#r={room}&k={key}"
    info = invite.parse(link)
    assert info == {"url": "wss://review.quantisheet.com:443", "token": None,
                    "room": room, "password": key, "fp": ""}
    assert invite.is_hosted(info["url"])
    assert not invite.is_hosted("wss://192.168.1.20:8765")
    assert invite.review_ws() == "wss://review.quantisheet.com"


def test_outside_rooms_are_the_kind_the_server_opens():
    """The server opens only rooms named and keyed as Share makes them."""
    room_re = re.search(r"const ROOM_RE = /(.+?)/;", WORKER).group(1)
    min_key = int(re.search(r"const MIN_KEY = (\d+);", WORKER).group(1))
    for _ in range(50):
        room, key = invite.new_room(hosted=True)
        assert re.match(room_re, room) and len(key) >= min_key
    # a room for the office network keeps its short name: never opened there
    room, key = invite.new_room()
    assert not re.match(room_re, room) and len(key) < min_key
    # the web version makes the same kind
    assert '"s-" + randomHex(8)' in WEB and "randomKey()" in WEB


def test_a_company_can_name_its_own_review_server():
    settings.set("review_server", "wss://review.example.com/")
    assert invite.review_server() == "https://review.example.com"
    assert invite.make_hosted("s-1", "k").startswith(
        "https://review.example.com/#r=s-1")
    assert invite.is_hosted("wss://review.example.com:443")


def test_the_room_is_named_in_the_address():
    """The server picks the room before the first message, so the address
    carries it; this PC's own relay ignores it."""
    assert client.room_url("wss://review.quantisheet.com", "s-ab12") == \
        "wss://review.quantisheet.com/?r=s-ab12"
    assert client.room_url("ws://127.0.0.1:8765/", "job 1") == \
        "ws://127.0.0.1:8765/?r=job%201"
    assert 'u.searchParams.set("r", S.room)' in PAGE
    assert 'u.searchParams.set("r", R.room)' in WEB
    assert 'searchParams.get("r")' in WORKER


def test_who_is_here_in_words():
    assert invite.people_text(1) == "Waiting for people to join…"
    assert invite.people_text(2) == "1 other person is here."
    assert invite.people_text(2, ["Dana Reyes (Acme Plumbing)"]) == \
        "1 other person is here: Dana Reyes (Acme Plumbing)."
    assert invite.people_text(4, ["A", "B"]) == \
        "3 other people are here: A, B and 1 more."
    assert invite.display_name({"name": " Dana  Reyes ", "company": "Acme"}) \
        == "Dana Reyes (Acme)"
    assert invite.display_name({"name": "x" * 200})[:61] == "x" * 60
    assert invite.display_name("nonsense") == ""


def test_plain_words_when_it_goes_wrong():
    ended = "There's no session called 's-1' yet. The host has to start it first."
    assert "isn't running" in invite.friendly(ended, hosted=True)
    assert "internet connection" in invite.friendly("timed out", hosted=True)
    assert "same network" in invite.friendly("timed out")
    assert invite.friendly("This review is full.", True) == "This review is full."
    # the server says these in the very words the desktop and the page map
    for words in ("Wrong room password.", "Bad relay token.",
                  "Too many wrong passwords. Wait a minute and try again.",
                  "There's no session called", "This review is full."):
        assert words in WORKER, words
    assert "This review isn't running" in PAGE


def test_a_big_pdf_goes_through_the_server_in_small_parts():
    """The Free plan gives the server 10 ms of processor time a message:
    a PDF goes through it 1 MB at a time, and is never parsed there."""
    from app.collab import relaycore
    pdf = b"%PDF" + b"x" * (3 * 1024 * 1024)
    out = client.CollabClient("wss://review.quantisheet.com", room="s-1")
    out.send_snapshot(pdf)
    parts = list(out._outbox)
    assert len(parts) == 5 and all(
        len(m["data"]) <= relaycore.SMALL_PART for m in parts)
    asm = relaycore.Assembler()
    whole = [asm.add(m) for m in parts][-1]
    assert client.decode_pdf(whole) == pdf
    lan = client.CollabClient("wss://192.168.1.20:8765", room="s-1")
    lan.send_snapshot(pdf)
    assert len(lan._outbox) == 1                 # the office relay: as before
    assert relaycore.Assembler.MAX_PARTS * relaycore.SMALL_PART >= \
        192 * 1024 * 1024 * 4 // 3               # a 192 MB PDF still fits
    assert "SNAPSHOT_RE.test(message.slice(0, 64))" in WORKER


# ---- is the server there? -----------------------------------------------------

class _Health(http.server.BaseHTTPRequestHandler):
    body = b"ok"

    def do_GET(self):
        self.send_response(200 if self.path == "/healthz" else 404)
        self.end_headers()
        self.wfile.write(self.body)

    def log_message(self, *a):
        pass


def test_reachable_asks_only_whether_the_server_is_up():
    port = _port()
    srv = http.server.HTTPServer(("127.0.0.1", port), _Health)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        assert invite.review_reachable(f"http://127.0.0.1:{port}") == ""
        _Health.body = b"<html>some other site</html>"
        why = invite.review_reachable(f"http://127.0.0.1:{port}")
        assert "can't be reached" in why and "Share with people here" in why
    finally:
        _Health.body = b"ok"
        srv.shutdown()
    why = invite.review_reachable(f"http://127.0.0.1:{_port()}", timeout=2)
    assert "can't be reached" in why


def test_offline_mode_turns_outside_sharing_off(monkeypatch):
    assert policy.NETWORK["review"] == (None, ["review.quantisheet.com"])
    monkeypatch.setattr(policy, "on", lambda name: name == "OfflineMode")
    assert not policy.allowed("review")
    assert "IT department" in invite.review_reachable("http://127.0.0.1:9")


# ---- a review, live, through a stand-in for the server -----------------------

def _relay_module():
    spec = importlib.util.spec_from_file_location(
        "relay_server_review", os.path.join(ROOT, "server", "relay_server.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class _Relay:
    """server/relay_server.py on this computer: the same messages as the
    Cloudflare Worker."""

    def __enter__(self):
        self.port = _port()
        rs = _relay_module()
        relay = rs.Relay(token=None)
        self.loop = asyncio.new_event_loop()
        ready = threading.Event()

        async def run():
            self.stop = asyncio.get_running_loop().create_future()
            async with rs.serve(relay.handler, "127.0.0.1", self.port,
                                process_request=rs.process_request,
                                max_size=rs.MAX_MESSAGE):
                ready.set()
                await self.stop
        self.thread = threading.Thread(
            target=lambda: self.loop.run_until_complete(run()), daemon=True)
        self.thread.start()
        assert ready.wait(10)
        return self

    def __exit__(self, *a):
        self.loop.call_soon_threadsafe(
            lambda: self.stop.done() or self.stop.set_result(None))
        self.thread.join(5)


class _View:
    def __init__(self, text=None):
        import fitz
        self.doc = fitz.open()
        page = self.doc.new_page()
        if text:
            page.insert_text((72, 72), text)
        self.page = 0

    def _render(self):
        pass

    def paint_remote_cursor(self, *a):
        pass


def _pump(seconds, until):
    # a QApplication, as the window tests below need one (only one per run)
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        if until():
            return True
        time.sleep(0.02)
    return False


def test_a_review_shows_names_and_ends_for_everyone(tmp_path):
    pytest.importorskip("PySide6")
    from app.collab.session import CollabSession
    settings.set("author", "Jon Made-Up")
    settings.set("company", {"name": "Made-Up Builders"})
    with _Relay() as relay:
        url = f"ws://127.0.0.1:{relay.port}"
        room, key = invite.new_room(hosted=True)
        host = CollabSession(_View("MADE-UP SHEET A-101"), url, room=room,
                             password=key, role="host")
        assert host.me == {"name": "Jon Made-Up", "company": "Made-Up Builders",
                           "role": "host", "app": "desktop"}
        assert host.client.host is True
        host.start()
        assert _pump(10, lambda: host.client.connected), host.client.error
        settings.set("author", "Dana Reyes")
        settings.set("company", {"name": "Acme Plumbing"})
        guest = CollabSession(_View(), url, room=room, password=key,
                              role="peer")
        assert guest.client.host is False
        guest.start()
        assert _pump(10, lambda: host.people() and guest.people()
                     and guest._have_snapshot)
        assert host.people() == ["Dana Reyes (Acme Plumbing)"]
        assert guest.people() == ["Jon Made-Up (Made-Up Builders)"]
        assert "MADE-UP SHEET A-101" in guest.view.doc[0].get_text()
        assert invite.people_text(host.client.peer_count, host.people()) == \
            "1 other person is here: Dana Reyes (Acme Plumbing)."
        # a third person comes and goes: the list never keeps who left
        settings.set("author", "Sam Third")
        third = CollabSession(_View(), url, room=room, password=key,
                              role="peer")
        third.start()
        assert _pump(10, lambda: len(host.people()) == 2)
        third.stop()
        assert _pump(10, lambda: host.people() ==
                     ["Dana Reyes (Acme Plumbing)"])
        # the host stops sharing: the guest is told, and leaves
        host.stop()
        assert _pump(10, lambda: guest.ended)
        assert _pump(10, lambda: not guest.client.connected)


def test_a_guests_markup_carries_the_guests_name():
    """The page puts the author on each markup; the desktop writes it into
    the annotation (annotate._apply_common)."""
    import fitz
    from app import annotate
    assert "payload = Object.assign({ author }, payload)" in PAGE
    doc = fitz.open()
    doc.new_page()
    op = {"id": "a" * 32, "kind": "add_rect", "client_id": "g", "seq": 1,
          "page": 0, "lamport": 1,
          "payload": {"author": "Dana Reyes (Acme Plumbing)",
                      "rect": [100, 150, 300, 250]}}
    assert annotate.apply_op(doc, op)
    a = next(doc[0].annots())
    assert a.info["title"] == "Dana Reyes (Acme Plumbing)"


# ---- the window ---------------------------------------------------------------

@pytest.fixture
def qapp():
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def no_network(monkeypatch):
    from app.collab import session as sess
    started = []
    monkeypatch.setattr(sess.CollabSession, "start",
                        lambda self: started.append(self))
    monkeypatch.setattr(sess.CollabSession, "stop", lambda self: None)
    return started


class _DlgView:
    session = None


def test_share_outside_is_one_click(qapp, no_network, monkeypatch):
    from PySide6.QtWidgets import QLabel
    from app.collab_dialog import CollabDialog
    asked = []
    monkeypatch.setattr(invite, "review_reachable",
                        lambda base=None, timeout=6: asked.append(base) or "")
    view = _DlgView()
    started_relay = []
    dlg = CollabDialog(view, relay=None,
                       start_relay=lambda: started_relay.append(1))
    before = " ".join(w.text() for w in dlg.findChildren(QLabel))
    assert "nothing to install and no account" in before
    assert "keeps no copy" in before          # said before anything is sent
    dlg.share_out_btn.click()
    s = view.session
    assert no_network == [s] and not started_relay    # this PC's relay: unused
    assert asked == ["https://review.quantisheet.com"]
    assert s.role == "host" and s.hosted and s.client.host
    assert s.client.url == "wss://review.quantisheet.com"
    assert s.client.token is None
    info = invite.parse(s.invite_link)
    assert (info["room"], info["password"]) == (s.client.room,
                                                s.client.password)
    assert dlg.link.text() == s.invite_link
    texts = " ".join(w.text() for w in dlg.findChildren(QLabel))
    assert "outside the office" in texts and "any browser" in texts
    assert "Not Private" not in texts          # a public certificate: no warning
    for jargon in ("token", "relay", "certificate code", "Room “"):
        assert jargon not in texts
    # names in the status line
    s.client.connected, s.client.peer_count = True, 3
    s.names = {"a": "Dana Reyes (Acme Plumbing)", "b": "Sam Third"}
    dlg._refresh_status()
    assert dlg.status.text() == ("2 other people are here: Dana Reyes "
                                 "(Acme Plumbing), Sam Third.")
    dlg._disconnect()
    assert view.session is None


def test_share_outside_says_so_when_the_server_is_down(qapp, no_network,
                                                       monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from app.collab_dialog import CollabDialog
    monkeypatch.setattr(invite, "review_reachable",
                        lambda base=None, timeout=6: "can't be reached (test)")
    said = []
    monkeypatch.setattr(QMessageBox, "warning",
                        lambda *a, **k: said.append(a[2]))
    view = _DlgView()
    dlg = CollabDialog(view, relay=None, start_relay=lambda: None)
    dlg.share_out_btn.click()
    assert said == ["can't be reached (test)"]
    assert view.session is None and not no_network     # nothing was sent


def test_joining_an_outside_link_from_the_desktop(qapp, no_network):
    from app.collab_dialog import CollabDialog
    view = _DlgView()
    dlg = CollabDialog(view, relay=None, start_relay=lambda: None)
    dlg.invite.setText("https://review.quantisheet.com/#r=s-0123456789abcdef"
                       "&k=abcdefghijklmnopqrstuvwx")
    dlg._join()
    s = view.session
    assert s.role == "peer" and s.hosted and not s.client.host
    assert s.client.url == "wss://review.quantisheet.com:443"
    s.ended = True
    dlg._refresh_status()
    assert "ended this review" in dlg.status.text()


# ---- the guests' page ---------------------------------------------------------

def test_guest_page_asks_who_you_are_once_then_joins_straight_away():
    assert 'id="myName"' in PAGE and 'id="myCompany"' in PAGE
    assert "Join without a name" in PAGE         # a name is never required
    assert 'store.set("quantisheet.asked", "1")' in PAGE
    assert 'sendEvent("who"' in PAGE and 'name === "who"' in PAGE
    assert "S.names.clear(); sendWho();" in PAGE  # the list drops who left
    assert 'name === "ended"' in PAGE
    # nothing to install, and no password box (test_collab_invite checks too)
    assert 'type="password"' not in PAGE


def test_guest_page_keeps_a_quiet_connection_open():
    assert """S.ws.send('{"type":"ping"}')""" in PAGE
    assert '''const PING = '{"type":"ping"}', PONG = '{"type":"pong"}';''' in WORKER


# ---- the server's files -------------------------------------------------------

def test_worker_is_set_up_for_the_free_plan():
    toml = _read("cloudflare", "wrangler-review.toml")
    assert 'main = "review-relay-worker.js"' in toml
    assert 'new_sqlite_classes = ["ReviewRoom"]' in toml     # Free plan's kind
    assert 'class_name = "ReviewRoom"' in toml and 'name = "ROOMS"' in toml
    assert 'directory = "../app/collab/web"' in toml
    assert "run_worker_first = true" in toml
    assert "review.quantisheet.com" in toml
    assert invite.REVIEW_SERVER == "https://review.quantisheet.com"
    assert "export class ReviewRoom" in WORKER
    # the pages that need a project hub aren't published there
    ignore = _read("app", "collab", "web", ".assetsignore").split()
    assert {"sign.html", "bid.html", "project.html"} <= set(ignore)
    assert "index.html" not in ignore
    readme = _read("cloudflare", "README.md")
    assert "wrangler-review.toml" in readme and "Free plan" in readme


def test_worker_never_stores_the_review():
    """Only the room's password check is kept, and only while it is open."""
    puts = re.findall(r"storage\.put\((.+?)\)", WORKER)
    assert puts == ["{ salt, pw }"]
    assert "storage.deleteAll()" in WORKER
    assert "env.R2" not in WORKER and "KV" not in WORKER


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node.js")
def test_worker_rules_in_node():
    r = subprocess.run(["node", os.path.join(ROOT, "cloudflare",
                                             "test_review_relay.mjs")],
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0 and "all ok" in r.stdout, r.stdout + r.stderr


# ---- the web version (iPhone, iPad, Android, the website) --------------------

def test_web_version_ships_review_with_others():
    spec = importlib.util.spec_from_file_location(
        "build_web_app_review", os.path.join(ROOT, "tools", "build_web_app.py"))
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    assert "web-review.js" in tool.SCRIPTS
    assert tool.SCRIPTS.index("web-review.js") > \
        tool.SCRIPTS.index("web-protect.js")
    assert 'const SERVER = "https://review.quantisheet.com"' in WEB
    # it says the PDF is sent, before anything is
    assert "Nothing is sent until you press Start the review" in WEB
    assert "The server keeps no copy" in WEB
    # the phone's full bottom bar is left alone: it is in the More sheet
    assert "html body.qsPhone #qsEditBar>#qsEditReview{display:none!important}" in WEB
    assert 'b.dataset.qsReview = "1"' in WEB
    assert os.path.isfile(os.path.join(ROOT, "tools", "web_test",
                                       "review_run.js"))


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node.js")
def test_web_version_writes_guest_markups_as_real_annotations(tmp_path):
    """web-review.js addMarkups (pdf-lib), read back by PyMuPDF: the same
    places, the guest's name, the desktop's tag - so adding twice, here or
    on a PC, never doubles a markup."""
    import fitz
    from app import annotate
    src, out = tmp_path / "in.pdf", tmp_path / "out.pdf"
    doc = fitz.open()
    doc.new_page()
    doc.new_page()
    doc[1].set_cropbox(fitz.Rect(50, 100, 562, 692))      # a cropped sheet
    doc.save(str(src))
    who = "Dana Reyes (Acme Plumbing)"

    def op(num, kind, page, **payload):
        return {"id": f"{num:032x}", "kind": kind, "client_id": "g",
                "seq": num, "page": page, "lamport": num,
                "payload": dict(payload, author=who)}
    ops = [op(1, "add_rect", 0, rect=[100, 150, 300, 250]),
           op(2, "add_highlight", 0, rect=[72, 60, 200, 80], color=[0, 1, 0]),
           op(3, "add_note", 0, pt=[400, 400], text="Move this drain 2 ft east"),
           op(4, "add_ellipse", 1, rect=[10, 20, 110, 80]),
           op(5, "add_underline", 0, rect=[72, 300, 200, 312]),
           op(6, "add_cloud", 0, rect=[300, 500, 400, 560]),
           op(7, "add_count", 0, pt=[10, 10], n=3),          # desktop-only kind
           op(8, "add_rect", 0, rect=[1, 1, 5, 5]),
           {"id": "f" * 32, "kind": "delete_annot", "client_id": "g", "seq": 9,
            "page": 0, "lamport": 9, "payload": {"target": f"{8:032x}"}},
           op(10, "add_rect", 7, rect=[1, 1, 50, 50]),       # no such page
           {"kind": "add_rect"}]                             # nonsense
    js = """
const fs = require('fs');
const L = require(process.argv[1]);
const R = require(process.argv[2]);
(async () => {
  const ops = JSON.parse(process.argv[5]);
  const one = await R.addMarkups(L, new Uint8Array(fs.readFileSync(process.argv[3])), ops);
  const two = await R.addMarkups(L, one.bytes, ops);
  fs.writeFileSync(process.argv[4], two.bytes);
  console.log(JSON.stringify({ added: one.added.length, skipped: one.skipped.length,
    again: two.added.length, already: two.already.length }));
})().catch((e) => { console.error(e); process.exit(1); });
"""
    r = subprocess.run(
        ["node", "-e", js, os.path.join(ROOT, "web_app", "pdf-lib.min.js"),
         os.path.join(ROOT, "web_app", "web-review.js"), str(src), str(out),
         json.dumps(ops)], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    got = json.loads(r.stdout)
    assert got == {"added": 6, "skipped": 2, "again": 0, "already": 6}
    d = fitz.open(str(out))
    page0, page1 = d[0], d[1]           # kept: annotations die with their page
    on0 = list(page0.annots())
    p0 = {a.type[1]: a for a in on0}
    assert set(p0) == {"Square", "Highlight", "Text", "Underline"}
    assert len(on0) == 5                              # two squares: box, cloud
    for a in on0:
        assert a.info["title"] == who
    sq = min((a for a in on0 if a.type[1] == "Square"),
             key=lambda a: a.rect.y0)
    assert [round(v) for v in sq.rect] == [98, 148, 302, 252]
    assert [round(v) for v in p0["Highlight"].rect] == [72, 60, 200, 80]
    assert tuple(p0["Highlight"].colors["stroke"]) == (0.0, 1.0, 0.0)
    assert p0["Text"].info["content"] == "Move this drain 2 ft east"
    assert [round(v) for v in p0["Text"].rect][:2] == [400, 400]
    # on the cropped sheet the place is measured from the crop, as the
    # desktop and the guests' page measure it
    el = next(page1.annots())
    assert el.type[1] == "Circle"
    assert [round(v) for v in el.rect] == [8, 18, 112, 82]
    # every one draws in a viewer that doesn't make its own appearance
    for a in on0 + [el]:
        if a.type[1] != "Text":
            assert d.xref_get_key(a.xref, "AP")[0] != "null"
    pix = page0.get_pixmap(clip=fitz.Rect(96, 146, 304, 254))
    assert pix.color_count() > 1                      # the box is drawn
    del on0, p0, sq, el, page0, page1
    # the desktop sees them as already applied: no doubles on a PC either
    assert not annotate.apply_op(d, ops[0])
    assert len(list(d[0].annots())) == 5


def test_web_version_reads_invite_links_like_the_desktop():
    if not shutil.which("node"):
        pytest.skip("needs Node.js")
    js = """
const R = require(process.argv[1]);
const out = {
  ok: R.inviteUrl(' https://review.quantisheet.com/#r=s-1\\n&k=abc '),
  lan: R.inviteUrl('https://192.168.1.20:8765/#t=tok&r=s-1&k=abc&c=xyz'),
  no: [R.inviteUrl('https://example.com/'), R.inviteUrl('hello'), R.inviteUrl('ftp://x/#r=1&k=2')],
  link: R.makeLink('https://review.quantisheet.com/', 's-0123456789abcdef', 'a_b-c'),
  parts: R.splitSnapshot('x'.repeat(1024 * 1024 + 5), 'sid').map((m) => [m.type, m.i, m.n, m.data.length]),
  small: R.splitSnapshot('abc', 'sid'),
  people: R.peopleText(3, ['Dana Reyes (Acme Plumbing)']),
};
console.log(JSON.stringify(out));
"""
    r = subprocess.run(["node", "-e", js,
                        os.path.join(ROOT, "web_app", "web-review.js")],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    got = json.loads(r.stdout)
    assert got["ok"] == "https://review.quantisheet.com/#r=s-1&k=abc"
    assert got["lan"].startswith("https://192.168.1.20:8765/#t=tok")
    assert got["no"] == ["", "", ""]
    assert got["link"] == ("https://review.quantisheet.com/"
                           "#r=s-0123456789abcdef&k=a_b-c")
    assert invite.parse(got["link"])["password"] == "a_b-c"
    from app.collab import relaycore
    assert got["parts"] == [["snapshot_part", 0, 2, relaycore.SMALL_PART],
                            ["snapshot_part", 1, 2, 5]]
    assert got["small"] == [{"type": "snapshot", "data": "abc"}]
    assert got["people"] == invite.people_text(3, ["Dana Reyes (Acme Plumbing)"])


def test_guest_page_gives_up_in_plain_words_when_nobody_is_sharing():
    """Dec 10: the bare address + Connect by hand + room "default" looped on
    "disconnected - retrying" for ever. Three tries with no word from the
    server and the page says nobody is sharing; on the review server there
    is nothing to connect by hand at all."""
    assert "Nobody is sharing this yet" in PAGE
    assert "++S.misses >= 3" in PAGE
    assert "its key isn't right" in PAGE
    assert 'HOSTED ? "" : "default"' in PAGE
    assert "open the link the person sharing sent you" in PAGE
