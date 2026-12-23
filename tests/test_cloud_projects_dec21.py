"""Cloud projects nobody has to host (Dec 21): one relay, many companies.

app/collab/tenants.py keeps the company list; server/relay_server.py with
TENANTS_FILE gives each company its own address (/c/<id>/), key, projects,
rooms and storage limit; Project Center > Share has QuantiSheet Cloud.
"""
import asyncio
import importlib.util
import json
import os
import socket
import urllib.error
import urllib.request

import pytest

from app.collab import hub as hubmod
from app.collab import hubclient, tenants

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ------------------------------------------------------------ company list
def test_add_find_and_switch_off_a_company(tmp_path):
    path = str(tmp_path / "tenants.json")
    cid, key = tenants.add(path, "Example Builders", quota_mb=5)
    assert tenants.ID_RE.fullmatch(cid) and key.startswith("qsc_")
    with open(path, encoding="utf-8") as f:
        assert key not in f.read()             # only the key's hash is kept
    t = tenants.Tenants(path, str(tmp_path / "data"))
    assert t.by_key(key) == cid and t.key_ok(cid, key)
    assert not t.key_ok(cid, "qsc_wrong") and t.by_key("") is None
    other, okey = tenants.add(path, "Other Co")
    assert t.by_key(okey) == other             # re-read without a restart
    assert not t.key_ok(cid, okey)             # one company's key only
    tenants.set_disabled(path, cid)
    os.utime(path, (1, 1))                     # a change the clock can see
    assert t.company(cid) is None and t.by_key(key) is None
    tenants.set_disabled(path, cid, off=False)
    os.utime(path, (2, 2))
    new = tenants.new_key(path, cid)
    os.utime(path, (3, 3))
    assert t.key_ok(cid, new) and not t.key_ok(cid, key)


def test_paths_name_the_company():
    assert tenants.split_path("/c/ab12cd34/punch.html?t=x") == \
        ("ab12cd34", "/punch.html?t=x")
    assert tenants.split_path("/c/ab12cd34/") == ("ab12cd34", "/")
    assert tenants.split_path("/c/ab12cd34") == ("ab12cd34", "/")
    assert tenants.split_path("/punch.html") == (None, "/punch.html")
    assert tenants.split_path("/c/../../etc/") == (None, "/c/../../etc/")
    assert tenants.split_path("/c/AB12CD34/")[0] is None


def test_command_line(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("TENANTS_FILE", str(tmp_path / "t.json"))
    assert tenants.main(["add", "Acme", "Paving", "--quota-mb", "100"]) == 0
    out = capsys.readouterr().out
    assert "wss://cloud.quantisheet.com/c/" in out and "qsc_" in out
    assert tenants.main(["list"]) == 0
    assert "Acme Paving  100 MB" in capsys.readouterr().out


def test_a_full_company_can_read_but_not_add(tmp_path):
    h = hubmod.Hub(str(tmp_path))
    h.room_left = lambda: 0
    with pytest.raises(hubmod.HubError, match="storage is full"):
        h.call("rec.put", {"project": "Job"})
    with pytest.raises(hubmod.HubError, match="storage is full"):
        h.call("proj.put_begin", {"project": "Job", "size": 10})
    h.room_left = lambda: 100
    with pytest.raises(hubmod.HubError, match="storage is full"):
        h.call("proj.put_begin", {"project": "Job", "size": 500})
    # reading isn't stopped by the limit (it fails here only for the
    # project that doesn't exist)
    h.room_left = lambda: 0
    with pytest.raises(hubmod.HubError) as e:
        h.call("proj.files", {"project": "Job"})
    assert "storage" not in str(e.value)


def test_storage_is_counted_per_company(tmp_path):
    path = str(tmp_path / "t.json")
    cid, _ = tenants.add(path, "A", quota_mb=1)
    t = tenants.Tenants(path, str(tmp_path / "data"),
                        make_hub=hubmod.Hub, make_rooms=dict)
    t.hub(cid)
    with open(os.path.join(t.folder(cid), "big.bin"), "wb") as f:
        f.write(b"x" * 600_000)
    assert 600_000 <= t.used(cid) < 700_000
    assert t.room_left(cid) < 1024 * 1024 - 600_000 + 1


# ----------------------------------------------------- the desktop's side
def test_cloud_address_from_what_was_pasted():
    assert hubclient.cloud_address("ab12cd34") == \
        "wss://cloud.quantisheet.com/c/ab12cd34/"
    assert hubclient.cloud_address(" https://cloud.quantisheet.com/c/"
                                   "AB12CD34 ") == \
        "wss://cloud.quantisheet.com/c/ab12cd34/"
    assert hubclient.cloud_address("wss://relay.acme.test/") == ""
    assert hubclient.cloud_address("") == ""
    assert hubclient.is_cloud("wss://cloud.quantisheet.com/c/ab12cd34/")
    assert not hubclient.is_cloud("wss://relay.acme.test/")
    # the company's pages and links stay under its own address
    assert hubclient.web_base("wss://cloud.quantisheet.com/c/ab12cd34/") \
        == "https://cloud.quantisheet.com/c/ab12cd34"


def test_share_dialog_offers_quantisheet_cloud(qapp, monkeypatch):
    from PySide6.QtWidgets import QWidget
    from app import settings
    from app.pm import center
    monkeypatch.setattr(settings, "get", lambda k, d=None: d)
    monkeypatch.setattr(settings, "set", lambda *a: None)
    monkeypatch.setattr(center.QMessageBox, "information", lambda *a: None)

    class Store:
        name = "Job"
        got = None

        def connect(self, url, name, pw, token=None, email=None):
            Store.got = (url, token)
            return {"sent": 0, "received": 0}
    parent = QWidget()
    parent.store = Store()
    d = center.ShareDialog(parent)
    assert d.own.isChecked() and d.url_label.text() == "Relay address"
    d.cloud.setChecked(True)
    assert d.url_label.text() == "Company address"
    assert d.token_label.text() == "Company key"
    d.url.setText("wss://relay.acme.test/")
    d.token.setText("qsc_k")
    d._go()
    assert "a QuantiSheet Cloud company address" in d.msg.text()
    d.url.setText("ab12cd34")
    d._go()
    assert Store.got == ("wss://cloud.quantisheet.com/c/ab12cd34/", "qsc_k")


@pytest.fixture
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


# -------------------------------------------------- the hosted relay itself
websockets = pytest.importorskip("websockets")


def _load():
    spec = importlib.util.spec_from_file_location(
        "relay_server_cloud", os.path.join(ROOT, "server", "relay_server.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def test_two_companies_on_one_relay_never_meet(tmp_path, monkeypatch):
    path = str(tmp_path / "tenants.json")
    a, akey = tenants.add(path, "A Builders")
    b, bkey = tenants.add(path, "B Builders")
    web = tmp_path / "web"
    web.mkdir()
    (web / "punch.html").write_text("<h1>punch</h1>")
    rs = _load()
    monkeypatch.setattr(rs, "WEB_DIR", str(web))
    port = _port()
    relay = rs.Relay(data_dir=str(tmp_path / "data"), tenants_file=path)
    base = f"ws://127.0.0.1:{port}"

    async def api(ws, op, **args):
        await ws.send(json.dumps({"id": 1, "op": op, "args": args}))
        return json.loads(await asyncio.wait_for(ws.recv(), 5))

    async def run():
        async with rs.serve(relay.handler, "127.0.0.1", port,
                            process_request=rs.process_request):
            loop = asyncio.get_running_loop()

            def get(p):
                try:
                    return urllib.request.urlopen(
                        f"http://127.0.0.1:{port}{p}").read()
                except urllib.error.HTTPError as e:
                    return e.code
            assert await loop.run_in_executor(
                None, get, f"/c/{a}/punch.html") == b"<h1>punch</h1>"
            assert await loop.run_in_executor(None, get, "/punch.html") == 404
            assert await loop.run_in_executor(
                None, get, "/c/zzzzzzzz/punch.html") == 404
            assert await loop.run_in_executor(None, get, "/healthz") == b"ok"
            conn = websockets.connect
            # company A makes a project with its own key
            async with conn(f"{base}/c/{a}/") as ws:
                await ws.send(json.dumps({"type": "api", "token": akey}))
                assert json.loads(await ws.recv())["authed"] is True
                r = await api(ws, "proj.open", project="Riverbend",
                              password="password-one")
                assert r["ok"], r
            # A's key at B's address is no key at all
            async with conn(f"{base}/c/{b}/") as ws:
                await ws.send(json.dumps({"type": "api", "token": akey}))
                assert json.loads(await ws.recv())["authed"] is False
            # B, with its own key, has no Riverbend: a new one is B's own
            async with conn(f"{base}/c/{b}/") as ws:
                await ws.send(json.dumps({"type": "api", "token": bkey}))
                assert json.loads(await ws.recv())["authed"] is True
                r = await api(ws, "proj.open", project="Riverbend",
                              password="password-two")
                assert r["ok"], r
            assert os.path.isdir(os.path.join(tmp_path, "data", "companies",
                                              a))
            # a live session needs the company's key
            async with conn(f"{base}/c/{a}/") as ws:
                await ws.send(json.dumps({"type": "hello", "room": "job",
                                          "password": "pw", "token": bkey}))
                assert "Bad company key" in await ws.recv()
            async with conn(f"{base}/c/{a}/") as one, \
                    conn(f"{base}/c/{a}/") as two:
                hello = {"type": "hello", "room": "job", "password": "pw",
                         "token": akey}
                await one.send(json.dumps(dict(hello, client_id="1")))
                await asyncio.sleep(0.1)
                await two.send(json.dumps(dict(hello, client_id="2")))
                msgs = [json.loads(await asyncio.wait_for(one.recv(), 5))
                        for _ in range(2)]
                assert any(m["type"] == "peer_join" for m in msgs)
            # no company in the address: refused
            async with conn(f"{base}/") as ws:
                await ws.send(json.dumps({"type": "api", "token": akey}))
                assert "No such company" in await ws.recv()

    asyncio.run(run())


def test_server_copies_and_docker_include_tenants():
    import subprocess
    import sys
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tools",
                                                     "sync_server.py"),
                        "--check"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    with open(os.path.join(ROOT, "server", "Dockerfile")) as f:
        assert "tenants.py" in f.read()
