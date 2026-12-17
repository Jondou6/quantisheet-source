"""Live collaboration for one open document.

Protocol (all messages go through the relay):
  op             one new edit, broadcast as it happens
  ops            a client's whole log, sent on (re)connect and when someone
                 joins; receivers ignore ops they already have
  request_snapshot / snapshot + snapshot_ops
                 a joining peer gets the host's document, plus the ids of the
                 ops already baked into it, then replays anything else
  ended          the host stopped sharing: guests leave
  who            {name, company, role}: who this is (Dec 10). Everyone says
                 it again whenever the number of people changes, so each
                 copy can list who is in the review

Every client applies ops in the same Lamport order, and applying is
idempotent (see app.annotate), so all copies converge without duplicates.
"""
import logging

import fitz

from .client import CollabClient
from .oplog import OpLog
from . import locks as lk
from . import merge

log = logging.getLogger(__name__)

try:
    from PySide6.QtCore import QObject, Signal, Slot

    class _GuiBridge(QObject):
        """Runs callables on the GUI thread (where this object was made)."""
        call = Signal(object)

        def __init__(self):
            super().__init__()
            self.call.connect(self._run)

        @Slot(object)
        def _run(self, fn):
            try:
                fn()
            except Exception:
                log.exception("collab callback failed")

        def post(self, fn):
            self.call.emit(fn)
except ImportError:                     # headless use (tests)
    class _GuiBridge:
        def post(self, fn):
            fn()


def _my_name(fallback):
    """The name others see next to my locks: Settings > your name."""
    try:
        from .. import settings
        n = settings.author()
    except Exception:                                     # noqa: BLE001
        n = ""
    if not n or n in ("peer", "host"):
        n = "" if fallback in ("peer", "host") else fallback
    if not n:
        import getpass
        try:
            n = getpass.getuser()
        except Exception:                                 # noqa: BLE001
            n = ""
    return n or "Estimator"
def who_am_i(role="peer"):
    """This person's name and company for the others' "who is here"."""
    from .. import settings
    name = company = ""
    try:
        name = str(settings.author() or "")
    except Exception:                                     # noqa: BLE001
        pass
    try:
        # the company details filled in for proposals (proposal.company)
        company = str((settings.get("company") or {}).get("name") or "")
    except Exception:                                     # noqa: BLE001
        pass
    return {"name": name[:60], "company": company[:60],
            "role": "host" if role == "host" else "guest", "app": "desktop"}


class CollabSession:
    def __init__(self, view, url, room="default", token=None, password=None,
                 host_name="peer", role="peer", on_status=None):
        self.view = view
        self.role = role
        self.host_name = host_name
        self.on_status = on_status
        self.log = OpLog()
        self._gui = _GuiBridge()
        post = self._gui.post
        self.client = CollabClient(
            url, room=room, token=token, password=password,
            host=role == "host",
            on_snapshot=lambda data: post(lambda: self._on_snapshot(data)),
            on_peers=lambda n: post(lambda: self._on_peers(n)),
            on_cursor=lambda m: post(lambda: self._on_cursor(m)),
            on_event=lambda m: post(lambda: self._on_event(m)),
            on_connect=lambda: post(self._on_connect),
            on_error=lambda e: post(lambda: self._status(e)))
        self.peers = []
        self.names = {}                     # client id -> "Name (Company)"
        self.me = who_am_i(role)
        self._peer_count = 0
        self._applied = set()               # op ids reflected in view.doc
        self.ended = False                  # the host ended the review
        self._have_snapshot = role == "host"
        self._force_next = False
        self._skip_snapshot_ops = False
        # markup locks and sheet claims (Dec 12, multi-estimator takeoff)
        self.locks = lk.LockTable(self.client.client_id, _my_name(host_name))
        self.trade = ""               # what I said I'm measuring
        self.on_locks = None          # called after the table changes
        self._last_beat = 0.0
        self._last_presence = (None, None, 0.0)
        self._timer = None

    def start(self):
        self.client.start()
        try:
            from PySide6.QtCore import QTimer
            self._timer = QTimer()
            self._timer.timeout.connect(self.tick)
            self._timer.start(5000)
        except Exception:                                 # noqa: BLE001
            self._timer = None      # headless: callers tick() themselves

    def stop(self):
        if getattr(self, "_timer", None) is not None:
            self._timer.stop()
            self._timer = None
        locks = getattr(self, "locks", None)
        if locks is not None:
            msg = locks.release(list(locks.mine()))
            if msg:
                self.client.send_event(*msg)
            self.client.send_event("bye", {"holder": self.client.client_id})
        # the host says the review is over, so guests' pages close it
        # instead of waiting for a host who won't come back (Dec 10)
        bye = None
        if self.role == "host":
            bye = {"type": "event", "name": "ended",
                   "client_id": self.client.client_id, "payload": {}}
        if bye:
            self.client.stop(bye)
        else:
            self.client.stop()

    # ---- locks and claims (Dec 12) ---------------------------------------
    def _send(self, msg):
        if msg:
            self.client.send_event(*msg)

    def hold(self, page, items):
        """Lock the markups now selected ([(ref, screen rect)]) and let go
        of the ones no longer selected. Returns others' entries for the
        markups someone else already holds."""
        if getattr(self, "locks", None) is None:
            return []
        want = {}
        for ref, rect in items:
            k = lk.markup_key(ref)
            if k:
                want[k] = rect
        self._send(self.locks.release([k for k in self.locks.mine("markup:")
                                       if k not in want]))
        taken = []
        for k, rect in want.items():
            msg, other = self.locks.claim(k, page=page, rect=rect,
                                          what="editing")
            self._send(msg)
            if other:
                taken.append(other)
        if taken or want:
            self._changed()
        return taken

    def blocked(self, ref):
        """Someone else's lock on markup `ref`, or None."""
        locks = getattr(self, "locks", None)
        return locks.blocked(ref) if locks is not None else None

    def claim_sheet(self, page, trade=""):
        """Claim a sheet (optionally one trade on it). Returns the other
        person's entry when they have it already, else None."""
        key = lk.sheet_key(page, trade)
        other = self.locks.claim_conflict(page, trade)
        if other:
            return other
        msg, other = self.locks.claim(key, page=page, what=trade)
        if other:
            return other
        self.trade = lk._text(trade)
        self._send(msg)
        self._presence(force=True)
        self._changed()
        return None

    def release_sheets(self, keys=None):
        keys = list(keys) if keys is not None else self.locks.mine("sheet:")
        self._send(self.locks.release(keys))
        if not self.locks.mine("sheet:"):
            self.trade = ""
        self._presence(force=True)
        self._changed()

    def _presence(self, force=False):
        import time
        page = getattr(self.view, "page", None)
        page = page if isinstance(page, int) else None
        last_page, last_trade, at = self._last_presence
        now = time.monotonic()
        if not force and page == last_page and self.trade == last_trade \
                and now - at < 20:
            return
        self._last_presence = (page, self.trade, now)
        self.locks.page = page
        self.locks.trade = self.trade
        self.client.send_event("presence", {
            "holder": self.client.client_id, "name": self.locks.name,
            "page": page, "trade": self.trade})

    def tick(self):
        """Every few seconds: lapse dead locks, renew mine, say where I
        am."""
        import time
        changed = self.locks.expire()
        now = time.monotonic()
        if now - self._last_beat >= lk.HEARTBEAT:
            self._last_beat = now
            msg = self.locks.heartbeat()
            if msg[1]["entries"]:
                self._send(msg)
        self._presence()
        if changed:
            self._changed()

    def _changed(self):
        lost, self.locks.lost = self.locks.lost, []
        for e in lost:
            self._status(f"{e['name']} got there first - "
                         + ("that markup is theirs while they edit it"
                            if e["key"].startswith("markup:") else
                            lk.claim_text(e)))
        try:
            self.view.update()
        except Exception:                                 # noqa: BLE001
            pass
        if self.on_locks:
            try:
                self.on_locks()
            except Exception:                             # noqa: BLE001
                log.exception("lock listener failed")

    def _status(self, text):
        if self.on_status:
            self.on_status(text)

    # ---- local edits ----
    def local_op(self, kind, page, **payload):
        """Log and broadcast a local edit; returns the op for the caller to
        apply to the document."""
        op = self.prepare_op(kind, page, **payload)
        self.publish_op(op)
        return op

    def prepare_op(self, kind, page, **payload):
        """Log a local edit without sending it: the caller applies it first
        and then publish_op()s it, or discard_op()s it if applying failed,
        so peers never get an edit this copy doesn't have (review 3b B2)."""
        o = self.log.add_local(kind, page, **payload)
        self._applied.add(o.id)
        return o.to_dict()

    def publish_op(self, op):
        self.client.send_event("op", {"op": op})

    def discard_op(self, op):
        self.log.ops.pop(op["id"], None)
        self._applied.discard(op["id"])

    def on_local_op(self, kind, page, **payload):   # older name
        return self.local_op(kind, page, **payload)

    def send_cursor(self, page, x, y):
        self.client.send_cursor(page, x, y)

    def _send_who(self):
        self.client.send_event("who", self.me)

    def people(self):
        """The others' names, for "3 other people are here: ..."."""
        return sorted(n for n in self.names.values() if n)

    def _send_full_log(self):
        if self.log.ops:
            self.client.send_event("ops", {"ops": self.log.to_list()})

    # ---- inbound (always on the GUI thread) ----
    def _on_connect(self):
        self._status("connected")
        self._send_who()
        self._send_full_log()               # covers anything sent while away
        self._send(self.locks.heartbeat())  # my locks, after a reconnect
        self._presence(force=True)
        if self.role == "peer" and not self._have_snapshot:
            self.client.send_event("request_snapshot")

    def _on_snapshot(self, data):
        if self.role == "host":
            return                          # the host's copy is the source
        # A snapshot sent for a newcomer reaches everyone; peers that already
        # have the document keep it unless the host forced a resend.
        accept = not self._have_snapshot or self._force_next
        self._force_next = False
        self._skip_snapshot_ops = not accept
        if not accept:
            return
        try:
            doc = fitz.open(stream=data, filetype="pdf")
        except Exception:
            log.exception("could not open snapshot from host")
            self._status("received a document that could not be opened")
            return
        if hasattr(self.view, "replace_document"):
            self.view.replace_document(doc)
        else:
            self.view.doc.close()
            self.view.doc = doc
            self.view.page = max(0, min(self.view.page, doc.page_count - 1))
            self.view._render()
        self._applied = set()               # filled in by snapshot_ops
        self._have_snapshot = True
        self._status("received document from host")

    def _on_snapshot_ops(self, payload):
        self.log.merge(payload.get("ops", []))
        if self._skip_snapshot_ops:         # we ignored the snapshot itself
            self._skip_snapshot_ops = False
        else:
            ids = payload.get("ids", [])
            self._applied = {i for i in ids if isinstance(i, str)}
        self._apply_pending()

    def _on_peers(self, count):
        prev, self._peer_count = self._peer_count, count
        self.peers = [f"peer{i}" for i in range(max(0, count - 1))]
        if count != prev:
            # someone came or went: everyone says who they are again, so
            # the list never keeps a person who left
            self.names = {}
            self._send_who()
        if count > prev and prev:           # someone else joined
            self._send_full_log()
            self._send(self.locks.heartbeat())   # they learn who holds what
            self._presence(force=True)
            # the host may have just arrived after us
            if self.role == "peer" and not self._have_snapshot:
                self.client.send_event("request_snapshot")
        self._status(f"connected — {count} in room")

    def _on_cursor(self, msg):
        if msg.get("client_id") == self.client.client_id:
            return
        try:
            self.view.paint_remote_cursor(int(msg.get("page", 0)),
                                          float(msg.get("x", 0)),
                                          float(msg.get("y", 0)))
        except (TypeError, ValueError):
            pass

    def _on_event(self, msg):
        name = msg.get("name")
        payload = msg.get("payload") or {}
        if not isinstance(payload, dict):
            return
        if name == "who":
            cid = str(msg.get("client_id") or "")
            if cid and cid != self.client.client_id and len(self.names) < 200:
                from .invite import display_name
                self.names[cid] = display_name(payload) or "Guest"
                self._status(f"connected — {self._peer_count} in room")
        elif name == "ended" and self.role != "host":
            self.ended = True
            self.client.stop()
            self._status("the person sharing ended the review")
        elif name == "request_snapshot" and self.role == "host":
            self.push_document()
        elif name == "snapshot_incoming" and self.role != "host":
            self._force_next = bool(payload.get("force"))
        elif name == "snapshot_ops" and self.role != "host":
            self._on_snapshot_ops(payload)
        elif name == "op":
            op = payload.get("op")
            if op:
                self._merge_remote([op])
        elif name == "ops":
            ops = payload.get("ops", [])
            if isinstance(ops, list):
                self._merge_remote(ops)
        elif name in ("lock", "unlock", "locks", "presence"):
            if self.locks.apply(name, payload):
                self._changed()
        elif name == "bye":
            h = payload.get("holder")
            if isinstance(h, str) and h != self.client.client_id and \
                    self.locks.drop(h):
                self._changed()

    def _merge_remote(self, op_dicts):
        if self.log.merge(op_dicts):
            self._apply_pending()

    def _apply_pending(self):
        """Apply every logged op not yet in the document, in shared order."""
        allops = self.log.to_list()
        dead = merge.tombstones(allops)
        latest = merge.latest_fields(allops)
        pages = set()
        for o in self.log.ordered():
            if o.id in self._applied:
                continue
            self._applied.add(o.id)
            if o.id in dead:
                continue
            d = merge.effective(o.to_dict(), latest)
            if d is not None and merge.apply_op(self.view.doc, d):
                pages.add(o.page)
        if pages:
            if hasattr(self.view, "mark_dirty"):
                self.view.mark_dirty()
            self.view._render()
            sig = getattr(self.view, "page_changed", None)
            for p in pages:
                if sig is not None:
                    sig.emit(p)

    # ---- host sends the full document ----
    def push_document(self, force=False):
        """Send the document. force=True makes peers that already have one
        replace it (e.g. the host opened a different file)."""
        try:
            self.client.send_event("snapshot_incoming", {"force": force})
            self.client.send_snapshot(self.view.doc.tobytes())
            self.client.send_event("snapshot_ops", {
                "ids": sorted(self._applied), "ops": self.log.to_list()})
        except Exception:
            log.exception("could not send snapshot")
            self._status("could not send the document")
