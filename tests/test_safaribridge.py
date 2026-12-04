"""Safari bridge (Dec 4, Mac port): the Unix socket speaks the same
framed JSON protocol as the Chrome native-messaging host."""
import base64
import json
import os
import shutil
import tempfile
import socket
import struct
import sys
import time

import pytest

from app import safaribridge

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


def _frame(obj):
    body = json.dumps(obj).encode("utf-8")
    return struct.pack("<I", len(body)) + body


def _read_frame(sock):
    head = b""
    while len(head) < 4:
        got = sock.recv(4 - len(head))
        if not got:
            return None
        head += got
    (n,) = struct.unpack("<I", head)
    body = b""
    while len(body) < n:
        got = sock.recv(n - len(body))
        if not got:
            return None
        body += got
    return json.loads(body.decode("utf-8"))


@pytest.fixture
def bridge(tmp_path, monkeypatch):
    # macOS sockaddr_un.sun_path is 104 bytes including a trailing NUL.
    # pytest's tmp_path on the GitHub runner was 131 characters
    # (run 47425290093) and bind() failed, so start() returned None.
    sock_dir = tempfile.mkdtemp(prefix="qs-sf-")
    sock_path = os.path.join(sock_dir, "s")
    monkeypatch.setenv("QUANTISHEET_SAFARI_SOCKET", sock_path)
    opened = []
    path = safaribridge.start(deliver=opened.append)
    assert path == sock_path
    try:
        yield sock_path, opened, tmp_path
    finally:
        safaribridge.stop()
        shutil.rmtree(sock_dir, ignore_errors=True)


def _connect(path):
    c = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    for _ in range(50):
        try:
            c.connect(path)
            return c
        except OSError:
            time.sleep(0.05)
    raise AssertionError("could not connect to safari bridge")


def test_app_group_is_macos_style_team_prefix():
    assert safaribridge.APP_GROUP == "U92FU2PF24.com.quantisheet"
    assert not safaribridge.APP_GROUP.startswith("group.")
    assert safaribridge.container_dir("/Users/jon") == os.path.join(
        "/Users/jon", "Library", "Group Containers",
        "U92FU2PF24.com.quantisheet")


def test_hello_begin_data_end_saves_and_hands_over(bridge, monkeypatch):
    sock_path, opened, tmp_path = bridge
    downloads = tmp_path / "dl"
    from app import browserhost
    monkeypatch.setattr(browserhost, "folder", lambda: str(downloads))
    c = _connect(sock_path)
    try:
        c.sendall(_frame({"type": "hello"}))
        hello = _read_frame(c)
        assert hello["ok"] is True and hello["version"]
        c.sendall(_frame({"type": "begin", "name": "A-101 Plan.pdf"}))
        assert _read_frame(c) == {"ok": True}
        c.sendall(_frame({"type": "data",
                          "b64": base64.b64encode(PDF).decode()}))
        data = _read_frame(c)
        assert data["ok"] is True and data["got"] == len(PDF)
        c.sendall(_frame({"type": "end"}))
        end = _read_frame(c)
        assert end["ok"] is True
        saved = end["path"]
        assert os.path.isfile(saved)
        assert open(saved, "rb").read() == PDF
    finally:
        c.close()
    for _ in range(50):
        if opened:
            break
        time.sleep(0.05)
    assert opened == [saved]


def test_abort_does_not_keep_a_half_sent_file(bridge, monkeypatch):
    sock_path, opened, tmp_path = bridge
    from app import browserhost
    monkeypatch.setattr(browserhost, "folder", lambda: str(tmp_path / "dl"))
    c = _connect(sock_path)
    try:
        c.sendall(_frame({"type": "begin", "name": "plan.pdf"}))
        assert _read_frame(c)["ok"] is True
        c.sendall(_frame({"type": "data",
                          "b64": base64.b64encode(PDF[:8]).decode()}))
        _read_frame(c)
        c.sendall(_frame({"type": "abort"}))
        assert _read_frame(c) == {"ok": True}
    finally:
        c.close()
    time.sleep(0.1)
    dl = tmp_path / "dl"
    leftovers = list(dl.glob("*")) if dl.exists() else []
    assert leftovers == []
    assert opened == []


def test_off_macos_without_override_does_not_listen(monkeypatch, tmp_path):
    monkeypatch.delenv("QUANTISHEET_SAFARI_SOCKET", raising=False)
    monkeypatch.setattr(sys, "platform", "linux")
    safaribridge.stop()
    assert safaribridge.start() is None


def test_too_long_socket_path_returns_none(monkeypatch):
    """bind() cannot use a path longer than sockaddr_un.sun_path."""
    safaribridge.stop()
    long_path = os.path.join("/tmp", "q" * 90, "browserhost.sock")
    assert len(long_path) > 104
    monkeypatch.setenv("QUANTISHEET_SAFARI_SOCKET", long_path)
    assert safaribridge.start() is None
