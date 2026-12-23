"""Talk to the hub on a relay (ours or a hosted one) from QuantiSheet.

    c = HubClient("wss://relay.example.com/", token="...")
    c.call("env.status", env_id=..., sender_key=...)

Uses the relay address and token from Live Collaboration's settings unless
given. Every call opens a short connection, so nothing is left running.
"""
import logging
import base64
import hashlib
import itertools
import json
import os

from .. import settings
from .hub import MAX_CHUNK

log = logging.getLogger(__name__)
_ids = itertools.count(1)


class HubClientError(RuntimeError):
    pass


def default_url():
    from .. import policy
    from .relaycert import own_relay_url
    # an old ws:// address of this PC's own relay, saved before Start
    # Relay made its certificate, is upgraded to wss:// (relaycert)
    return own_relay_url(
        policy.get("RelayURL") or settings.get("hub_url") or
        settings.get("collab_relay") or
        # this PC's own relay: wss:// once Start Relay made its
        # certificate (relaycert), else the old plain address
        settings.get("relay_local_url") or "ws://127.0.0.1:8765").strip()


def default_token():
    from .. import policy
    return policy.get("RelayToken") or settings.get(
        "hub_token", settings.get("collab_token", "")) or ""


# Cloud projects nobody has to host (Dec 21): QuantiSheet's own relay keeps
# each company apart at wss://<CLOUD_HOST>/c/<company id>/ with its own
# company key (server: app/collab/tenants.py)
CLOUD_HOST = "cloud.quantisheet.com"


def cloud_host():
    from .. import policy
    return str(policy.get("CloudHost") or settings.get("cloud_host") or
               CLOUD_HOST).strip().rstrip("/").split("://", 1)[-1]


def cloud_address(text):
    """The relay address for what a person pasted: the full address
    QuantiSheet sent, or just the 8-letter company id. "" when it is
    neither."""
    import re
    t = str(text or "").strip()
    if re.fullmatch(r"[a-z0-9]{8}", t.lower()):
        return f"wss://{cloud_host()}/c/{t.lower()}/"
    m = re.fullmatch(r"(?:wss|https)://([^/\s]+)/c/([a-z0-9]{8})/?", t,
                     re.IGNORECASE)
    if m:
        return f"wss://{m.group(1).lower()}/c/{m.group(2).lower()}/"
    return ""


def is_cloud(url):
    """True for a company's address on a hosted relay."""
    import re
    return bool(re.search(r"/c/[a-z0-9]{8}/?$", str(url or "")))


def web_base(url=None):
    """http(s) address of the relay's web pages for a ws(s) relay address.
    Our own relay serves pages one port up (8765 -> 8766)."""
    url = (url or default_url()).rstrip("/")
    base = settings.get("hub_web")
    if base:
        return base.rstrip("/")
    if url.startswith("wss://"):
        return "https://" + url[6:]
    if url.startswith("ws://"):
        host = url[5:]
        if host.endswith(":8765"):
            host = host[:-5] + ":8766"
        return "http://" + host
    return url


def _on_ui_thread():
    """True when called on the Qt window thread (a QApplication exists)."""
    import sys
    import threading
    if "PySide6.QtCore" not in sys.modules:
        return False
    try:
        from PySide6.QtCore import QCoreApplication, QThread
        app = QCoreApplication.instance()
        return app is not None and QThread.currentThread() is app.thread()
    except Exception:                                     # noqa: BLE001
        return threading.current_thread() is threading.main_thread()


def _off_ui(fn):
    """fn() run on a worker thread when called on the window's thread, so
    a slow network step can't freeze the window: it keeps repainting
    (user input waits, so nothing else starts meanwhile). Elsewhere fn()
    just runs. Returns fn()'s result or raises what it raised."""
    if not _on_ui_thread():
        return fn()
    import threading
    from PySide6.QtCore import QEventLoop, QCoreApplication
    out = {}

    def work():
        try:
            out["result"] = fn()
        except BaseException as e:                        # noqa: BLE001
            out["error"] = e

    t = threading.Thread(target=work, daemon=True, name="relay-probe")
    t.start()
    while t.is_alive():
        QCoreApplication.processEvents(
            QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents, 50)
        t.join(0.02)
    if "error" in out:
        raise out["error"]
    return out.get("result")


class HubClient:
    def __init__(self, url=None, token=None, timeout=60):
        self.url = url or default_url()
        self.token = default_token() if token is None else token
        self.timeout = timeout

    def _connect(self):
        try:
            from websockets.sync.client import connect
        except ImportError:
            raise HubClientError("The 'websockets' package (12 or newer) is "
                                 "needed to reach the relay.")
        from .client import InsecureRelay, check_url
        from .relaycore import auth_headers
        try:
            check_url(self.url)
        except InsecureRelay as e:
            raise HubClientError(str(e))
        from . import pin               # PR 16: pinned relay certificate
        # Dec 5 (Chief's PR 19 re-check): pin.context() probes the relay
        # (up to 8 s), so it runs off the window's thread, and whatever it
        # raises (PinMismatch, a refused or timed-out connection, a TLS
        # error) comes out as HubClientError like every other failure here
        try:
            ctx = _off_ui(lambda: pin.context(self.url))
        except pin.PinMismatch as e:
            raise HubClientError(str(e)) from e
        except Exception as e:                            # noqa: BLE001
            raise HubClientError(f"Can't reach the relay at {self.url} "
                                 f"({e}).") from e

        def open_(headers):
            kw = {"ssl": ctx} if ctx is not None else {}
            ws = connect(self.url, max_size=64 * 1024 * 1024,
                         open_timeout=15, close_timeout=5,
                         additional_headers=headers, **kw).__enter__()
            if ctx is not None:
                try:
                    pin.check_socket(ws.socket, self.url)
                except pin.PinMismatch:
                    ws.close()
                    raise
            return ws
        self.send_token = bool(self.token)
        try:
            try:
                return open_(auth_headers(self.token))
            except Exception as e:
                if not (self.token and "401" in str(e)):
                    raise
                # wrong relay token: carry on without it, as a phone would
                # (project passwords still work), like older versions did
                log.warning("relay token refused by %s", self.url)
                self.send_token = False
                return open_([])
        except Exception as e:
            raise HubClientError(f"Can't reach the relay at {self.url} "
                                 f"({e}).")

    def session(self):
        return _Session(self)

    def call(self, op, **args):
        with self.session() as s:
            return s.call(op, **args)

    # ---------------------------------------------------------- files
    def upload(self, key, project, path, name=None, base_version=None,
               note="", user=None, force=False, progress=None):
        name = name or os.path.basename(path)
        size = os.path.getsize(path)
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for block in iter(lambda: f.read(1 << 20), b""):
                h.update(block)
        user = user or settings.author()
        with self.session() as s:
            up = s.call("proj.put_begin", project=project, key=key,
                        name=name, size=size, sha256=h.hexdigest(),
                        base_version=base_version, note=note, user=user,
                        force=force)["upload"]
            off = 0
            with open(path, "rb") as f:
                while True:
                    data = f.read(MAX_CHUNK)
                    if not data:
                        break
                    s.call("proj.put_chunk", project=project, key=key,
                           upload=up, offset=off,
                           data=base64.b64encode(data).decode("ascii"))
                    off += len(data)
                    if progress:
                        progress(off, size)
            return s.call("proj.put_end", project=project, key=key,
                          upload=up)

    def download(self, key, project, name, dest, version=None,
                 progress=None):
        tmp = dest + ".part"
        with self.session() as s, open(tmp, "wb") as f:
            off, total, v = 0, None, version
            while total is None or off < total:
                r = s.call("proj.get_chunk", project=project, key=key,
                           name=name, version=v, offset=off)
                data = base64.b64decode(r["data"])
                total, v = r["total"], r["version"]
                f.write(data)
                off += len(data)
                if progress:
                    progress(off, total)
                if not data:
                    break
        os.replace(tmp, dest)
        return v


class _Session:
    def __init__(self, client):
        self.c = client
        self.ws = None

    def __enter__(self):
        self.ws = self.c._connect()
        self.ws.send(json.dumps({"type": "api", "token": self.c.token
                                 if getattr(self.c, "send_token", True)
                                 else None,
                                 "client_id": settings.author()}))
        try:
            hello = json.loads(self.ws.recv(timeout=15))
        except Exception as e:
            self.ws.close()
            raise HubClientError(f"The relay didn't answer ({e}). Is it a "
                                 "QuantiSheet relay from this version?")
        if hello.get("type") != "api_ready":
            self.ws.close()
            raise HubClientError(hello.get("msg") or
                                 "The relay refused the connection.")
        self.authed = hello.get("authed", True)
        return self

    def __exit__(self, *exc):
        try:
            self.ws.close()
        except Exception:
            logging.getLogger(__name__).debug("ignored error", exc_info=True)

    def call(self, op, **args):
        rid = next(_ids)
        self.ws.send(json.dumps({"id": rid, "op": op, "args": args}))
        while True:
            try:
                msg = json.loads(self.ws.recv(timeout=self.c.timeout))
            except TimeoutError:
                raise HubClientError("The relay took too long to answer.")
            except Exception as e:
                raise HubClientError(f"Lost the relay connection ({e}).")
            if msg.get("type") == "api_reply" and msg.get("id") == rid:
                break
        if not msg.get("ok"):
            raise HubClientError(msg.get("error") or "Request failed.")
        return msg.get("result")
