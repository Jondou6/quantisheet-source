"""Dec 4: Start Relay makes its own certificate (app/collab/relaycert.py)
and pins it per relay address (app/collab/pin.py relay_pins), so live
collaboration is encrypted by default."""
import os
import socket
import ssl
import sys

import pytest

from app import settings
from app.collab import pin, relay, relaycert


@pytest.fixture(autouse=True)
def cfg(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)
    return tmp_path


def test_ensure_makes_once_and_keeps_it():
    cert, key, fp = relaycert.ensure()
    assert cert.startswith(settings.DIR) and os.path.isfile(cert)
    assert os.path.isfile(key)
    if sys.platform != "win32":
        assert oct(os.stat(key).st_mode & 0o777) == "0o600"
    assert len(fp.replace(":", "")) == 64
    assert relaycert.ensure()[2] == fp           # same certificate again


def test_ensure_replaces_an_expiring_certificate(monkeypatch):
    fp = relaycert.ensure()[2]
    monkeypatch.setattr(relaycert, "_expired", lambda path: True)
    assert relaycert.ensure()[2] != fp


def test_plan_auto_by_default():
    mode, ctx, fp = relaycert.plan()
    assert mode == "auto" and isinstance(ctx, ssl.SSLContext) and fp


def test_plan_plain_only_with_in_house_switch():
    settings.set(relaycert.RESET_MARK, True)    # ticked on purpose
    settings.set("collab_allow_plain_lan", True)
    assert relaycert.plan() == ("plain", None, None)
    assert not os.path.exists(relaycert.paths()[0])   # nothing made


def test_plan_it_certificate_wins(cfg):
    cert, key, _ = relaycert.ensure()
    settings.set("relay_cert", cert)
    settings.set("relay_key", key)
    settings.set("collab_allow_plain_lan", True)
    mode, ctx, fp = relaycert.plan()
    assert mode == "it" and ctx is not None and fp is None


def test_pins_are_per_address():
    fp = "AB:" * 31 + "AB"
    assert pin.remember("wss://10.0.0.5:8765", fp) == "AB" * 32
    assert pin.pinned("wss://10.0.0.5:8765/") == "AB" * 32
    assert pin.pinned("wss://10.0.0.6:8765") == ""
    assert pin.pinned() == ""                       # no IT-wide pin
    assert pin.context("wss://10.0.0.6:8765") is None   # no pin, no probe
    assert pin.address("wss://Relay.Example.test/") == "relay.example.test:443"


def test_it_wide_pin_wins_over_per_address():
    pin.remember("wss://10.0.0.5:8765", "AB" * 32)
    settings.set("relay_cert_sha256", "CD" * 32)
    assert pin.pinned("wss://10.0.0.5:8765") == "CD" * 32


def test_bad_code_is_not_kept():
    assert pin.remember("wss://10.0.0.5:8765", "not a code") == ""
    assert pin.pinned("wss://10.0.0.5:8765") == ""


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_encrypted_relay_end_to_end():
    """A relay started with the auto certificate accepts a client that
    holds its code and refuses one that holds another code."""
    from websockets.sync.client import connect
    _, ctx, fp = relaycert.plan()
    ws_port, http_port = _free_port(), _free_port()
    relay.start_background("127.0.0.1", ws_port, http_port, token="t0k",
                           ssl_ctx=ctx)
    url = f"wss://127.0.0.1:{ws_port}"

    pin.remember(url, fp)
    with connect(url, ssl=pin.context(url), open_timeout=10,
                 additional_headers=[("Authorization", "Bearer t0k")]) as ws:
        assert pin.check_socket(ws.socket, url) is True

    # a wrong code is refused before the handshake that carries the token
    pin.remember(url, "AA" * 32)
    with pytest.raises(pin.PinMismatch) as e:
        pin.context(url)
    assert "Nothing was sent" in str(e.value)


def test_hub_uses_the_local_encrypted_address():
    from app.collab import hubclient
    settings.set("relay_local_url", "wss://127.0.0.1:8765")
    assert hubclient.default_url() == "wss://127.0.0.1:8765"


def test_encrypted_relay_serves_phone_pages_on_its_own_port():
    """Dec 4: an encrypted relay serves the phone pages over https:// on
    the relay port, so a phone accepts one certificate for the page and
    its wss:// connection."""
    import urllib.request
    _, ctx, fp = relaycert.plan()
    ws_port, http_port = _free_port(), _free_port()
    h = relay.start_background("127.0.0.1", ws_port, http_port, token="t0k",
                               ssl_ctx=ctx)
    web = h.urls()[1]
    assert web.startswith("https://") and f":{ws_port}/#t=t0k" in web
    client_ctx = ssl.create_default_context()
    client_ctx.check_hostname = False
    client_ctx.verify_mode = ssl.CERT_NONE
    with urllib.request.urlopen(f"https://127.0.0.1:{ws_port}/",
                                context=client_ctx, timeout=10) as r:
        assert r.status == 200 and b"<html" in r.read().lower()
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(f"https://127.0.0.1:{ws_port}/../settings.py",
                               context=client_ctx, timeout=10)
    assert e.value.code == 404


def test_phone_pages_pick_wss_on_https():
    root = os.path.join(os.path.dirname(relay.__file__), "web")
    for name in ("bid.html", "project.html", "sign.html"):
        src = open(os.path.join(root, name), encoding="utf-8").read()
        assert 'location.protocol === "https:" ? "wss" : "ws"' in src
        assert "return `ws://${location.hostname}:8765`" not in src
    idx = open(os.path.join(root, "index.html"), encoding="utf-8").read()
    # served by the relay itself, or a company's /c/<id>/ on a hosted relay
    assert "`wss://${location.host}${" in idx


# ---- Chief's PR 19 review (Dec 4) ------------------------------------------

class _FakeRelay:
    """A TLS server with a certificate of its own that records every byte
    a client sends after the TLS handshake (a fake relay on the LAN)."""

    def __init__(self, tmp_path):
        import threading
        cert = str(tmp_path / "fake.crt")
        key = str(tmp_path / "fake.key")
        relaycert._make(cert, key)
        self.ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.ctx.load_cert_chain(cert, key)
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(5)
        self.sock.settimeout(0.5)
        self.port = self.sock.getsockname()[1]
        self.got = b""
        self.handshakes = 0
        self._stop = False
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        while not self._stop:
            try:
                raw, _ = self.sock.accept()
            except OSError:
                continue
            # Dec 5 (Chief's PR 19 re-check): count a client's TLS hello
            # when it arrives, not a finished server-side handshake. The
            # probe hangs up as soon as it has the certificate; on Windows
            # that reset can reach the server before its handshake is done,
            # so counting finished handshakes saw 0 there
            try:
                raw.settimeout(2.0)
                if raw.recv(1, socket.MSG_PEEK) == b"\x16":  # TLS handshake
                    self.handshakes += 1
            except OSError:
                raw.close()
                continue
            try:
                with self.ctx.wrap_socket(raw, server_side=True) as tls:
                    tls.settimeout(1.0)
                    while True:
                        data = tls.recv(4096)
                        if not data:
                            break
                        self.got += data
            except (OSError, ssl.SSLError):
                pass

    def close(self):
        self._stop = True
        self.thread.join(3)
        self.sock.close()


def test_fake_relay_never_sees_the_token(tmp_path):
    """The relay token travels in the WebSocket handshake, so the pin
    must be checked before it: a fake relay gets nothing at all."""
    from app.collab import hubclient
    fake = _FakeRelay(tmp_path)
    try:
        url = f"wss://127.0.0.1:{fake.port}"
        pin.remember(url, relaycert.ensure()[2])     # the real relay's code
        c = hubclient.HubClient(url, token="s3cret-token", timeout=5)
        with pytest.raises(Exception) as e:
            c._connect()
        assert "Nothing was sent" in str(e.value)
        import time
        for _ in range(40):
            if fake.handshakes:
                break
            time.sleep(0.05)
        assert fake.handshakes >= 1
        assert b"s3cret-token" not in fake.got and fake.got == b""
    finally:
        fake.close()


def test_live_client_sends_nothing_to_a_fake_relay(tmp_path):
    import time
    from app.collab import client
    fake = _FakeRelay(tmp_path)
    errors = []
    try:
        url = f"wss://127.0.0.1:{fake.port}"
        pin.remember(url, relaycert.ensure()[2])
        c = client.CollabClient(url, token="s3cret-token",
                                password="room-pass",
                                on_error=errors.append)
        c.start()
        for _ in range(100):
            if errors:
                break
            time.sleep(0.05)
        c.stop()
        assert errors and "Nothing was sent" in errors[0]
        assert fake.got == b""
    finally:
        fake.close()


def test_pinned_context_refuses_another_certificate_in_the_handshake(
        tmp_path):
    """Even if the relay swaps certificates after the check, the context
    trusts only the checked one, so the handshake itself fails."""
    from websockets.sync.client import connect
    _, ctx, fp = relaycert.plan()
    ws_port, http_port = _free_port(), _free_port()
    relay.start_background("127.0.0.1", ws_port, http_port, token="t0k",
                           ssl_ctx=ctx)
    url = f"wss://127.0.0.1:{ws_port}"
    pin.remember(url, fp)
    good = pin.context(url)
    fake = _FakeRelay(tmp_path)
    try:
        with pytest.raises(ssl.SSLError):
            connect(f"wss://127.0.0.1:{fake.port}", ssl=good,
                    open_timeout=5,
                    additional_headers=[("Authorization", "Bearer t0k")])
        assert fake.got == b""
    finally:
        fake.close()


def test_old_unencrypted_switch_is_cleared_once():
    settings.set("collab_allow_plain_lan", True)       # the old silent Yes
    assert relaycert.forget_old_plain_optin() is True
    assert not settings.get("collab_allow_plain_lan")
    settings.set("collab_allow_plain_lan", True)       # ticked on purpose
    assert relaycert.forget_old_plain_optin() is False
    assert settings.get("collab_allow_plain_lan") is True


def test_start_relay_clears_the_old_switch():
    settings.set("collab_allow_plain_lan", True)
    assert relaycert.plan()[0] == "auto"


def test_old_saved_local_address_is_upgraded():
    from app.collab import hubclient
    settings.set("relay_local_url", "wss://127.0.0.1:8765")
    pin.remember("wss://127.0.0.1:8765", "AB" * 32)
    settings.set("collab_relay", "ws://localhost:8765")
    assert hubclient.default_url() == "wss://localhost:8765"
    assert pin.pinned("wss://localhost:8765") == "AB" * 32
    settings.set("hub_url", "ws://127.0.0.1:8765/hub")
    assert hubclient.default_url() == "wss://127.0.0.1:8765/hub"
    # another PC's relay, or another port, is left alone
    assert relaycert.own_relay_url("ws://10.9.9.9:8765") == \
        "ws://10.9.9.9:8765"
    assert relaycert.own_relay_url("ws://127.0.0.1:9999") == \
        "ws://127.0.0.1:9999"
    # nothing changes while this PC's relay is unencrypted
    settings.set("relay_local_url", "ws://127.0.0.1:8765")
    assert relaycert.own_relay_url("ws://localhost:8765") == \
        "ws://localhost:8765"


def test_phone_text_is_honest_about_the_code():
    class H:
        tls, token = True, "t"

        def urls(self):
            return "wss://10.0.0.2:8765", "https://10.0.0.2:8765/#t=t"
    text = relaycert.summary(H(), "AB:CD", True)
    assert "Phones can't check the relay certificate code" in text
    assert "own office network" in text


def test_websockets_minimum_is_13():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for name in ("requirements.txt", "pyproject.toml"):
        with open(os.path.join(root, name), encoding="utf-8") as f:
            text = f.read()
        assert "websockets>=13" in text and "websockets>=12" not in text


def test_it_certificate_is_pinned_for_local_addresses(tmp_path):
    """wss://127.0.0.1 with IT's certificate: the name usually doesn't
    match, so this PC pins IT's certificate for its own addresses."""
    cert, key = str(tmp_path / "it.crt"), str(tmp_path / "it.key")
    relaycert._make(cert, key)
    settings.set("relay_cert", cert)
    settings.set("relay_key", key)
    fp = relaycert.pin_local(8765)
    assert fp == relaycert.fingerprint(cert)
    for h in ("127.0.0.1", "localhost"):
        assert pin.pinned(f"wss://{h}:8765") == fp.replace(":", "")


def test_auto_certificate_is_pinned_for_local_addresses():
    fp = relaycert.ensure()[2]
    assert relaycert.pin_local(9100, fp) == fp
    assert pin.pinned("wss://localhost:9100") == fp.replace(":", "")


def test_clearing_the_code_forgets_the_pin():
    src = open(os.path.join(os.path.dirname(relaycert.__file__), "..",
                            "collab_dialog.py"), encoding="utf-8").read()
    assert 'pin.remember(url, "")' in src


# ---- Chief's PR 19 re-check (Dec 5) ----------------------------------------

def test_hubclient_wraps_pin_errors(tmp_path, monkeypatch):
    """With a pin set, a refused connection or another certificate comes
    out as HubClientError, so callers that catch only that don't crash."""
    from app.collab import hubclient
    port = _free_port()                     # nothing listens here
    url = f"wss://127.0.0.1:{port}"
    pin.remember(url, "AB" * 32)
    with pytest.raises(hubclient.HubClientError) as e:
        hubclient.HubClient(url, token="t", timeout=5)._connect()
    assert "Can't reach the relay" in str(e.value)

    fake = _FakeRelay(tmp_path)
    try:
        url = f"wss://127.0.0.1:{fake.port}"
        pin.remember(url, "AB" * 32)
        with pytest.raises(hubclient.HubClientError) as e:
            hubclient.HubClient(url, token="t", timeout=5)._connect()
        assert "Nothing was sent" in str(e.value)
        assert isinstance(e.value.__cause__, pin.PinMismatch)
    finally:
        fake.close()


def test_probe_runs_off_the_window_thread(monkeypatch):
    """pin.context() (the probe, up to 8 s) runs on a worker thread when
    the hub is called from the window's thread."""
    import threading
    from app.collab import hubclient
    seen = []
    monkeypatch.setattr(hubclient, "_on_ui_thread", lambda: True)
    # a QApplication like the GUI tests' (a bare QCoreApplication here
    # would break every later test that needs widgets)
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def fake_context(url):
        seen.append(threading.current_thread() is threading.main_thread())
        raise ConnectionRefusedError("refused")
    monkeypatch.setattr(pin, "context", fake_context)
    with pytest.raises(hubclient.HubClientError):
        hubclient.HubClient("wss://127.0.0.1:1", token="t")._connect()
    assert seen == [False]


def test_plain_relay_port_answers_no_pages():
    """Without encryption the pages stay on the page port; the WebSocket
    port answers a plain GET with 426 and a pointer only."""
    import urllib.error
    import urllib.request
    ws_port, http_port = _free_port(), _free_port()
    relay.start_background("127.0.0.1", ws_port, http_port, token="t0k")
    import time
    for _ in range(50):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{ws_port}/",
                                   timeout=5)
        except urllib.error.HTTPError as e:
            assert e.code == 426
            assert str(http_port).encode() in e.read()
            break
        except OSError:
            time.sleep(0.1)
            continue
        pytest.fail("plain GET on the relay port got a page")
    else:
        pytest.fail("relay didn't start")


# ---- iPhone join (Dec 5): certificate lifetime -----------------------------

def _validity(cert_path):
    from cryptography import x509
    with open(cert_path, "rb") as f:
        c = x509.load_pem_x509_certificate(f.read())
    return c.not_valid_before_utc, c.not_valid_after_utc


def test_relay_certificate_fits_apple_limits():
    """iPhones refuse a server certificate valid for more than 825 days
    (NotAfter - NotBefore); ours lasts 397 from a start 5 minutes back."""
    import datetime
    cert = relaycert.ensure()[0]
    start, end = _validity(cert)
    life = end - start
    assert life <= datetime.timedelta(days=825)
    assert life <= datetime.timedelta(days=397)
    assert life == datetime.timedelta(days=relaycert.DAYS)
    now = datetime.datetime.now(datetime.timezone.utc)
    assert datetime.timedelta(0) < now - start < datetime.timedelta(minutes=6)


def _old_825_day_certificate(monkeypatch):
    import datetime
    from cryptography import x509
    real = x509.CertificateBuilder.not_valid_after

    def longer(self, when):              # what e5dde9b made
        return real(self, when + datetime.timedelta(days=825 - 397,
                                                    minutes=5))
    monkeypatch.setattr(x509.CertificateBuilder, "not_valid_after", longer)
    cert, _, fp = relaycert.ensure()
    monkeypatch.setattr(x509.CertificateBuilder, "not_valid_after", real)
    start, end = _validity(cert)
    assert end - start > datetime.timedelta(days=825)
    return fp


def test_too_long_certificate_is_replaced_and_host_is_told(monkeypatch):
    import datetime
    old = _old_825_day_certificate(monkeypatch)
    cert, _, fp = relaycert.ensure()
    assert fp != old and relaycert.last_made == "too_long"
    start, end = _validity(cert)
    assert end - start == datetime.timedelta(days=397)
    h = relay.RelayHandle("127.0.0.1", 8765, 8766, token="t", tls=True)
    text = relaycert.summary(h, fp, True)
    assert "certificate code changed" in text and "iPhones" in text
    # the next start keeps the new one and says nothing about a change
    assert relaycert.ensure()[2] == fp and relaycert.last_made == ""
    assert "code changed" not in relaycert.summary(h, fp, True)


def test_cert_tool_caps_the_lifetime(tmp_path):
    import datetime
    import importlib.util
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    spec = importlib.util.spec_from_file_location(
        "relay_cert_tool", os.path.join(root, "tools", "relay_cert.py"))
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    assert tool.DEFAULT_DAYS == 397
    with pytest.raises(ValueError):
        tool.generate(str(tmp_path / "a.crt"), str(tmp_path / "a.key"),
                      days=826)
    tool.generate(str(tmp_path / "b.crt"), str(tmp_path / "b.key"))
    start, end = _validity(str(tmp_path / "b.crt"))
    assert end - start == datetime.timedelta(days=397)
