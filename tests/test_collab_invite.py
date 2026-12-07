"""Dec 5: Live Collaboration is one click to share and scan-and-go to join
(app/collab/invite.py, app/collab_dialog.py, collab/web/index.html).
Nobody types a relay address, token, certificate code, room or password:
one invite link (and its QR code) carries them, and the certificate in it
is still checked before anything is sent."""
import os
import socket
import ssl
import time

import pytest

pytest.importorskip("websockets")

from app import settings                                       # noqa: E402
from app.collab import invite, pin, relay, relaycert            # noqa: E402

WEB = os.path.join(os.path.dirname(relay.__file__), "web", "index.html")


@pytest.fixture(autouse=True)
def cfg(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)
    return tmp_path


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _handle(tls=True, token="t0k", ip="192.168.1.20"):
    h = relay.RelayHandle("0.0.0.0", 8765, 8766, token, tls)
    h.urls = lambda: (f"ws{'s' if tls else ''}://{ip}:8765",
                      (f"https://{ip}:8765/" if tls else
                       f"http://{ip}:8766/") + f"#t={token}")
    return h


FP = ":".join(["3F"] * 32)


# ---- the link -------------------------------------------------------------

def test_link_round_trip_carries_everything():
    link = invite.make(_handle(), "s-abc123", "k3y_-x", FP)
    assert link.startswith("https://192.168.1.20:8765/#t=t0k&r=s-abc123")
    assert ":" not in link.split("#", 1)[1]       # the code is compact
    info = invite.parse(link)
    assert info == {"url": "wss://192.168.1.20:8765", "token": "t0k",
                    "room": "s-abc123", "password": "k3y_-x",
                    "fp": "3F" * 32}


def test_link_from_chat_or_email_still_parses():
    link = invite.make(_handle(), "s-1", "key", FP)
    messy = "  " + link[:30] + "\n" + link[30:] + "  \n"
    assert invite.parse(messy)["room"] == "s-1"


def test_unencrypted_relay_link_names_its_websocket_port():
    link = invite.make(_handle(tls=False), "s-1", "key")
    assert link.startswith("http://192.168.1.20:8766/#")
    assert "c=" not in link and "w=8765" in link
    info = invite.parse(link)
    assert info["url"] == "ws://192.168.1.20:8765" and info["fp"] == ""


@pytest.mark.parametrize("text", [
    "", "hello", "https://example.com/", "https://10.0.0.1:8765/#t=abc",
    "https://10.0.0.1:8765/#r=room", "ftp://10.0.0.1/#r=a&k=b",
    "https://10.0.0.1:99999/#r=a&k=b"])
def test_not_an_invite(text):
    assert invite.parse(text) is None


def test_bad_certificate_part_is_dropped_not_trusted():
    info = invite.parse("https://10.0.0.1:8765/#r=a&k=b&c=!!notbase64")
    assert info["fp"] == ""
    assert invite.parse("https://10.0.0.1:8765/#r=a&k=b&c=QUJD")["fp"] == ""


def test_each_share_gets_a_new_room_and_key():
    seen = {invite.new_room() for _ in range(50)}
    assert len(seen) == 50
    room, key = next(iter(seen))
    assert room.startswith("s-") and len(key) >= 16


def test_accepting_a_link_pins_its_certificate():
    info = invite.parse(invite.make(_handle(), "s-1", "key", FP))
    invite.accept(info)
    assert pin.pinned("wss://192.168.1.20:8765") == "3F" * 32


def test_plain_words():
    assert invite.friendly("Wrong room password.").startswith(
        "This invite has ended")
    assert invite.friendly("Bad relay token.").startswith(
        "This invite has ended")
    assert "Too many" in invite.friendly(
        "Too many wrong passwords. Wait a minute and try again.")
    cert = ("The relay's certificate doesn't match the code you were "
            "given. Nothing was sent to it.")
    assert invite.friendly(cert) == cert
    assert "same network" in invite.friendly("[Errno 111] refused")
    assert invite.people_text(1) == "Waiting for people to join…"
    assert invite.people_text(2) == "1 other person is here."
    assert invite.people_text(4) == "3 other people are here."


def test_qr_code_reads_back_as_the_link():
    cv2 = pytest.importorskip("cv2")
    np = pytest.importorskip("numpy")
    link = invite.make(_handle(), *invite.new_room(),
                       relaycert.ensure()[2])
    rows = invite.qr_matrix(link)
    assert rows, "segno is in requirements.txt"
    img = np.array([[0 if d else 255 for d in r] for r in rows], np.uint8)
    img = cv2.resize(img, None, fx=8, fy=8, interpolation=cv2.INTER_NEAREST)
    text, _pts, _ = cv2.QRCodeDetector().detectAndDecode(img)
    assert text == link


def test_segno_is_a_requirement():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    req = open(os.path.join(root, "requirements.txt"), encoding="utf-8").read()
    assert "segno" in req


# ---- end to end over a real encrypted relay -------------------------------

def _wait(cond, secs=10):
    end = time.time() + secs
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.05)
    return False


def test_share_and_join_from_the_link_over_a_real_relay():
    """The host opens a room with the link's key; a second PC joins from
    the link alone (certificate pinned from it) and both see each other."""
    from app.collab.client import CollabClient
    _, ctx, fp = relaycert.plan()
    ws_port, http_port = _free_port(), _free_port()
    h = relay.start_background("127.0.0.1", ws_port, http_port,
                               token="t0k", ssl_ctx=ctx)
    room, key = invite.new_room()
    link = invite.make(h, room, key, fp)
    # the link names the LAN address; on this test machine use 127.0.0.1
    link = link.replace(h.urls()[1].split("/")[2],
                        f"127.0.0.1:{ws_port}", 1)
    relaycert.pin_local(ws_port, fp)
    host = CollabClient(f"wss://127.0.0.1:{ws_port}", room=room,
                        token=h.token, password=key)
    host.start()
    try:
        assert _wait(lambda: host.connected)
        info = invite.parse(link)
        settings.set("relay_pins", {})       # the joiner starts with nothing
        invite.accept(info)
        peer = CollabClient(info["url"], room=info["room"],
                            token=info["token"], password=info["password"])
        peer.start()
        try:
            assert _wait(lambda: peer.connected and peer.peer_count == 2)
            assert peer.error is None
        finally:
            peer.stop()
        # an old link (another key) is refused in plain words
        errors = []
        stale = CollabClient(info["url"], room=info["room"],
                             token=info["token"], password="old-key",
                             on_error=errors.append)
        stale.start()
        try:
            assert _wait(lambda: errors)
            assert invite.friendly(errors[0]).startswith(
                "This invite has ended")
        finally:
            stale.stop()
    finally:
        host.stop()


def test_link_from_an_impostor_sends_it_nothing(tmp_path):
    """A link whose certificate isn't the one answering: nothing at all
    (not the token, not the room key) reaches that server."""
    from test_relay_auto_cert import _FakeRelay
    from app.collab.client import CollabClient
    fake = _FakeRelay(tmp_path)
    try:
        h = _handle(ip="127.0.0.1")
        h.urls = lambda: ("", f"https://127.0.0.1:{fake.port}/#t=t0k")
        info = invite.parse(invite.make(h, "s-1", "the-room-key",
                                        relaycert.ensure()[2]))
        invite.accept(info)
        errors = []
        c = CollabClient(info["url"], room=info["room"], token=info["token"],
                         password=info["password"], on_error=errors.append)
        c.start()
        try:
            assert _wait(lambda: errors)
        finally:
            c.stop()
        assert "Nothing was sent" in errors[0]
        assert invite.friendly(errors[0]) == errors[0]
        assert fake.got == b""
    finally:
        fake.close()


# ---- the phone page -------------------------------------------------------

def _page():
    return open(WEB, encoding="utf-8").read()


def test_phone_page_asks_for_no_password():
    src = _page()
    assert 'id="pw"' not in src and 'type="password"' not in src
    assert "Password" not in src.split("<script", 1)[0]


def test_phone_page_reads_the_link_before_clearing_the_address_bar():
    src = _page()
    assert src.index("const INVITE") < src.index("history.replaceState")
    assert "token: INVITE.t" in src
    assert "joinInvite();" in src          # joins straight away


def test_phone_page_says_an_old_link_has_ended():
    assert "This invite has ended" in _page()


# ---- the desktop window ---------------------------------------------------

class _View:
    session = None


@pytest.fixture
def qapp():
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


def test_share_is_one_click(qapp, no_network):
    from app.collab_dialog import CollabDialog
    view = _View()
    fp = relaycert.ensure()[2]
    settings.set("relay_local_url", "wss://127.0.0.1:8765")
    calls = []

    def start():
        calls.append(1)
        return _handle(), fp
    dlg = CollabDialog(view, relay=None, start_relay=start)
    dlg.share_btn.click()
    s = view.session
    assert calls and no_network == [s]
    assert s.role == "host" and s.client.url == "wss://127.0.0.1:8765"
    assert s.client.token == "t0k" and s.client.password
    info = invite.parse(s.invite_link)
    assert info["room"] == s.client.room
    assert info["password"] == s.client.password
    assert info["fp"] == fp.replace(":", "")
    assert dlg.link.text() == s.invite_link
    assert s.phone_warning                    # own certificate: explain it
    from PySide6.QtWidgets import QLabel
    texts = " ".join(w.text() for w in dlg.findChildren(QLabel))
    for jargon in ("token", "relay", "certificate code", "Room “"):
        assert jargon not in texts
    assert "Not Private" in texts and "Show Details" in texts
    assert any(w.pixmap() is not None and not w.pixmap().isNull()
               for w in dlg.findChildren(QLabel))         # the QR code
    dlg._copy_link()
    from PySide6.QtWidgets import QApplication
    assert QApplication.clipboard().text() == s.invite_link
    dlg._disconnect()
    assert view.session is None


def test_share_twice_makes_a_new_link(qapp, no_network):
    from app.collab_dialog import CollabDialog
    links = []
    for _ in range(2):
        view = _View()
        CollabDialog(view, start_relay=lambda: (_handle(), FP)) \
            .share_btn.click()
        links.append(view.session.invite_link)
    assert links[0] != links[1]


def test_share_failure_is_said_plainly(qapp, no_network, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from app.collab_dialog import CollabDialog
    said = []
    monkeypatch.setattr(QMessageBox, "warning",
                        staticmethod(lambda *a, **k: said.append(a[2])))

    def boom():
        raise OSError("port 8765 is in use")
    view = _View()
    CollabDialog(view, start_relay=boom).share_btn.click()
    assert view.session is None
    assert said and "Couldn't start sharing" in said[0]


def test_join_is_paste_and_go(qapp, no_network):
    from app.collab_dialog import CollabDialog
    view = _View()
    link = invite.make(_handle(), "s-77", "room-key", FP)
    dlg = CollabDialog(view)
    dlg.invite.setText(link)
    dlg._join()
    s = view.session
    assert s.role == "peer" and s.client.url == "wss://192.168.1.20:8765"
    assert (s.client.room, s.client.password, s.client.token) == \
        ("s-77", "room-key", "t0k")
    assert pin.pinned("wss://192.168.1.20:8765") == "3F" * 32


def test_join_fills_in_a_copied_link(qapp, no_network):
    from PySide6.QtWidgets import QApplication
    from app.collab_dialog import CollabDialog
    link = invite.make(_handle(), "s-9", "k", FP)
    QApplication.clipboard().setText(link)
    assert CollabDialog(_View()).invite.text() == link


def test_join_with_something_else_explains(qapp, no_network):
    from app.collab_dialog import CollabDialog
    view = _View()
    dlg = CollabDialog(view)
    dlg.invite.setText("room default password 1234")
    dlg._join()
    assert view.session is None
    assert "isn't a QuantiSheet invite link" in dlg.join_err.text()


def test_by_hand_fields_are_tucked_away(qapp, no_network):
    from app.collab_dialog import CollabDialog
    dlg = CollabDialog(_View())
    assert not dlg.advanced.isVisibleTo(dlg)
    dlg.more.setChecked(True)
    assert dlg.advanced.isVisibleTo(dlg)
    assert dlg.url.text() and dlg.cert_code is not None
