"""The live link (Dec 29, 2026: the AI takeoff videos' gap 7, "let the AI
work on the drawing that is open"). Until now the AI connection
(app/mcp_server.py) read PDFs from disk and left a PDF alone while it was
open in QuantiSheet, since the open window's next save would have written
over the change. Now, while Review > Connect AI Apps' "Let AI apps work on
the PDFs open here" is ticked, the running QuantiSheet listens on a local
pipe, and the AI connection hands it every request for a PDF that is open:

  * reads see the open document as it is on screen, unsaved markups
    included;
  * changes are made in the open window, as Review > Ask AI to Make
    Changes makes them: one step in Edit > Undo, logged in Review > AI
    Changes with Undo This Change, every measurement dashed with the AI
    badge and out of every total until the person accepts it. They are
    on screen at once and saved when the person saves.

The pipe is a local socket (a named pipe on Windows), open to this user
only (QLocalServer.UserAccessOption), and every request must carry the
ticket the window wrote into the per-user folder, which only this user
can read. It is not a network port: nothing on the network can reach it.
It is off unless the person ticks it, and the IT department's DisableAI
policy keeps it off.

LiveServer runs in the window; client() is what the AI connection uses.
"""
import hmac
import json
import logging
import os
import secrets

from . import mcp_server

log = logging.getLogger(__name__)

TICKETS = "ai_live"                    # in settings.DIR
SETTING = "ai_live"                    # the window's tick box
MAX_LINE = mcp_server.MAX_LINE


def _folder():
    from . import settings
    return os.path.join(settings.DIR, TICKETS)


def _same(p):
    try:
        return os.path.normcase(os.path.realpath(p))
    except (OSError, TypeError, ValueError):
        return ""


def enabled():
    from . import policy, settings
    return bool(settings.get(SETTING, False)) and policy.allowed("ai")


# ---- in the window -------------------------------------------------------------

class _Borrowed:
    """The open window's document, lent to the read tools: they close
    what they open, and this one must stay open."""

    def __init__(self, doc, path):
        object.__setattr__(self, "_d", doc)
        object.__setattr__(self, "_p", path)

    def __getattr__(self, k):
        if k == "name":
            return self._p or self._d.name
        return getattr(self._d, k)

    def __getitem__(self, i):
        return self._d[i]

    def __len__(self):
        return len(self._d)

    def __iter__(self):
        return iter(self._d)

    def close(self):
        pass

    @property
    def is_closed(self):
        return self._d.is_closed


class LiveTools(mcp_server.Server):
    """The AI connection's tools on a document open in the window."""

    def __init__(self, win, view, client="", allow_changes=False):
        super().__init__((), allow_changes)
        self.win, self.view, self.client = win, view, client

    def _route(self, name, args):
        return None                    # already here

    def _open(self, path=None):
        return _Borrowed(self.view.doc, getattr(self.view, "_path", None))

    def _path(self):
        return getattr(self.view, "_path", None) or ""

    def make_changes(self, path=None, changes=(), request="",
                     preview=False):
        from . import aichange, aichange_ui
        doc = self.view.doc
        by = aichange.by_line(self.client)
        try:
            items = aichange.resolve(doc, changes, by)
        except aichange.ChangeError as e:
            raise mcp_server.ToolError(str(e)) from None
        cant = [{"change": it["n"], "why": it["error"]}
                for it in items if not it["ok"]]
        ready = [it for it in items if it["ok"]]
        if preview or not ready:
            return {"changed": False, "preview": bool(preview),
                    "would_do": [it["text"] for it in ready], "cant": cant}
        step = aichange_ui.apply_items(self.win, ready, request, by,
                                       view=self.view)
        if not step or not step.get("changes"):
            return {"changed": False, "cant": cant + [
                {"change": t, "why": "QuantiSheet couldn't make it."}
                for t in (step or {}).get("failed", [])]}
        _tell(self.win, f"{by} made {len(step['changes'])} change"
              f"{'s' if len(step['changes']) != 1 else ''} to "
              f"{os.path.basename(self._path()) or 'the open PDF'}: "
              + "; ".join(step["changes"][:3])
              + ("; …" if len(step["changes"]) > 3 else "")
              + ". Review > AI Changes lists them; Edit > Undo takes them "
              "back.")
        out = {"changed": True, "change_id": step["id"],
               "did": step["changes"], "figures": mcp_server.FIGURES,
               "cant": cant, "live": True,
               "saved": False,
               "undo": "undo_change takes this back; in QuantiSheet, "
                       "Edit > Undo or Review > AI Changes.",
               "note": "Made in the PDF open in QuantiSheet: the user sees "
                       "it now. It is saved to the file when they save."}
        if step.get("failed"):
            out["failed"] = step["failed"]
        if any(it.get("do") == "add_measurement" for it in ready):
            out["note"] += (" The measurements wait for the user to "
                            "accept them (Takeoff > Check Takeoff) and are "
                            "in no total until then.")
        return out

    def list_changes(self, path=None):
        from . import aichange
        steps = aichange.read_log(aichange.doc_key(self.view.doc,
                                                   self._path() or None))
        return {"changes": [aichange.public_step(s)
                            for s in reversed(steps)]}

    def undo_change(self, path=None, change_id=None):
        from . import aichange, aichange_ui
        key = aichange.doc_key(self.view.doc, self._path() or None)
        steps = [s for s in aichange.read_log(key) if not s.get("undone")]
        if change_id:
            steps = [s for s in steps if s.get("id") == change_id]
        if not steps:
            raise mcp_server.ToolError(
                "There is no AI change to undo in that PDF." if not
                change_id else "No change with that id is waiting to be "
                "undone (see list_changes).")
        step = steps[-1]
        res = aichange_ui.undo_step(self.win, step, view=self.view)
        if not (res["undone"] or res["partly"]):
            return {"undone": False, "notes": res["notes"] or [
                "Nothing of that change is left in the PDF."]}
        _tell(self.win, "An AI change was undone in "
              f"{os.path.basename(self._path()) or 'the open PDF'}.")
        return {"undone": True, "partly": res["partly"],
                "took_back": step.get("changes", []),
                "notes": res["notes"], "live": True, "saved": False}


def _tell(win, words):
    try:
        win.statusBar().showMessage(words, 15000)
    except Exception:                                     # noqa: BLE001
        pass


def open_list(win):
    """The PDFs open in the window: path, name, pages, the page shown
    (from 1), which one is in front, unsaved changes."""
    out = []
    try:
        views = win._all_views()
    except Exception:                                     # noqa: BLE001
        views = []
    for v in views:
        p = getattr(v, "_path", None) or ""
        doc = getattr(v, "doc", None)
        if doc is None or getattr(doc, "is_closed", False):
            continue
        out.append({"path": p, "name": os.path.basename(p) or "Untitled",
                    "pages": doc.page_count,
                    "page": int(getattr(v, "page", 0)) + 1,
                    "looking_at": v is getattr(win, "_view", None),
                    "unsaved_changes": bool(getattr(v, "dirty", False))})
    return out


def _view_for(win, path):
    views = win._all_views()
    if not path:
        v = getattr(win, "_view", None)
        return v if v in views else None
    want = _same(path)
    for v in views:
        if getattr(v, "_path", None) and _same(v._path) == want:
            return v
    return None


def handle(win, req, token):
    """One request from the AI connection. Returns the reply."""
    if not isinstance(req, dict) or not hmac.compare_digest(
            str(req.get("token", "")), token):
        return {"ok": False, "error": "not allowed"}
    op = req.get("op")
    if op == "hello":
        from . import __version__
        return {"ok": True, "result": {"app": "QuantiSheet",
                                       "version": __version__,
                                       "pid": os.getpid()}}
    if op == "open":
        return {"ok": True, "result": open_list(win)}
    if op == "call":
        v = _view_for(win, req.get("path"))
        if v is None:
            return {"ok": False, "error": "That PDF isn't open in "
                    "QuantiSheet any more."}
        tools = LiveTools(win, v, client=str(req.get("client") or "")[:40],
                          allow_changes=bool(req.get("allow_changes")))
        try:
            return {"ok": True, "result": tools.call_tool(
                req.get("name"), req.get("args") or {})}
        except mcp_server.ToolError as e:
            return {"ok": False, "error": str(e)}
        except Exception as e:                            # noqa: BLE001
            log.warning("live tool failed", exc_info=True)
            return {"ok": False, "error": "QuantiSheet couldn't do that "
                    f"({e.__class__.__name__})."}
    return {"ok": False, "error": "unknown request"}


class LiveServer:
    """The window's end of the pipe. start() / stop(); one per window."""

    def __init__(self, win):
        self.win = win
        self.srv = None
        self.token = ""
        self.name = ""

    def running(self):
        return self.srv is not None and self.srv.isListening()

    def start(self):
        from PySide6.QtNetwork import QLocalServer
        from . import singleinstance
        if self.running():
            return True
        self.token = secrets.token_hex(24)
        self.name = f"{singleinstance.name()}-ai-{os.getpid()}"
        srv = QLocalServer()
        srv.setSocketOptions(QLocalServer.UserAccessOption)
        if not srv.listen(self.name):
            QLocalServer.removeServer(self.name)
            if not srv.listen(self.name):
                log.info("live link: can't listen (%s)", srv.errorString())
                return False
        srv.newConnection.connect(self._incoming)
        self.srv = srv
        if not self._write_ticket():
            self.stop()
            return False
        return True

    def stop(self):
        if self.srv is not None:
            self.srv.close()
            self.srv = None
        try:
            os.remove(self._ticket())
        except OSError:
            pass

    def _ticket(self):
        return os.path.join(_folder(), f"{os.getpid()}.json")

    def _write_ticket(self):
        path = self._ticket()
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            try:
                os.chmod(os.path.dirname(path), 0o700)
            except OSError:
                pass
            tmp = path + ".tmp"
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"pid": os.getpid(), "name": self.name,
                           "token": self.token}, f)
            os.replace(tmp, path)
            return True
        except OSError:
            log.warning("live link: ticket not written", exc_info=True)
            return False

    def _incoming(self):
        while self.srv is not None and self.srv.hasPendingConnections():
            c = self.srv.nextPendingConnection()
            buf = {"b": b""}

            def read(c=c, buf=buf):
                buf["b"] += bytes(c.readAll())
                if len(buf["b"]) > MAX_LINE:
                    c.disconnectFromServer()
                    return
                while b"\n" in buf["b"]:
                    line, buf["b"] = buf["b"].split(b"\n", 1)
                    try:
                        req = json.loads(line)
                    except ValueError:
                        reply = {"ok": False, "error": "bad request"}
                    else:
                        reply = handle(self.win, req, self.token)
                    c.write(json.dumps(reply, ensure_ascii=False,
                                       default=str).encode("utf-8") + b"\n")
                    c.flush()

            c.readyRead.connect(read)
            c.disconnected.connect(c.deleteLater)
            read()


def install(win):
    """Start the live link when the tick box is on (called once when the
    menus are built). Returns the window's LiveServer."""
    import atexit
    live = getattr(win, "_ai_live", None) or LiveServer(win)
    win._ai_live = live
    if enabled():
        live.start()
    atexit.register(live.stop)
    return live


def set_enabled(win, on):
    """The tick box: start or stop the live link now and remember it."""
    from . import settings
    settings.set(SETTING, bool(on))
    live = getattr(win, "_ai_live", None) or install(win)
    if on and enabled():
        return live.start()
    live.stop()
    return False


# ---- in the AI connection ------------------------------------------------------

def _tickets():
    from . import jobsafe
    folder = _folder()
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return []
    out = []
    for n in names:
        if not n.endswith(".json"):
            continue
        try:
            with open(os.path.join(folder, n), encoding="utf-8") as f:
                t = json.load(f)
            pid = int(t["pid"])
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if pid != os.getpid() and jobsafe._alive(pid):
            out.append(t)
    return out


class Client:
    """The AI connection's end: one request at a time, each answered."""

    def __init__(self, ticket):
        self.ticket = ticket
        self.sock = None

    def connect(self, timeout_ms=1500):
        from PySide6.QtNetwork import QLocalSocket
        s = QLocalSocket()
        s.connectToServer(self.ticket["name"])
        if not s.waitForConnected(timeout_ms):
            return False
        self.sock = s
        return True

    def ask(self, op, timeout_ms=10000, **kw):
        """The reply's result, or raises mcp_server.ToolError."""
        from PySide6.QtNetwork import QLocalSocket
        s = self.sock
        if s is None or s.state() != QLocalSocket.ConnectedState:
            if not self.connect():
                raise mcp_server.ToolError("QuantiSheet isn't answering.")
            s = self.sock
        s.write(json.dumps({"token": self.ticket["token"], "op": op, **kw},
                           ensure_ascii=False).encode("utf-8") + b"\n")
        s.flush()
        buf, left = b"", timeout_ms
        while b"\n" not in buf:
            if left <= 0:
                raise mcp_server.ToolError(
                    "QuantiSheet didn't answer in time (a window may be "
                    "open there waiting for you).")
            if not s.waitForReadyRead(min(250, left)):
                if s.state() != QLocalSocket.ConnectedState:
                    self.sock = None
                    raise mcp_server.ToolError("QuantiSheet closed the "
                                               "link.")
            buf += bytes(s.readAll())
            left -= 250
        try:
            reply = json.loads(buf.split(b"\n", 1)[0])
        except ValueError:
            raise mcp_server.ToolError("QuantiSheet's answer couldn't be "
                                       "read.") from None
        if not reply.get("ok"):
            raise mcp_server.ToolError(reply.get("error") or "Refused.")
        return reply.get("result")


def client():
    """A connected Client for the running QuantiSheet, or None when none
    is listening (closed, or the tick box is off)."""
    for t in _tickets():
        try:
            c = Client(t)
            if c.connect():
                return c
        except Exception:                                 # noqa: BLE001
            log.debug("live link: no answer", exc_info=True)
    return None
