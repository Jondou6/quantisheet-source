"""Markup locks and sheet claims for live multi-estimator takeoff (Dec 12:
"several estimators measuring the same plan set at once").

Live Collaboration already merges everyone's markups (oplog.py). What it
lacked was a way to keep two estimators off the same markup, and to see
who is measuring what. This table adds both, with no server of its own:
everything travels as relay "event" messages, so the office relay that
Live Collaboration already uses (relay.py, server/relay_server.py) carries
it unchanged, and no cloud is involved.

Two kinds of key:

  markup:<target or xref>   held while an estimator has a markup selected
                            (reshaping, moving, retyping, deleting). Others
                            can see it but can't change or delete it.
  sheet:<page>[:<trade>]    a claim: "I'm doing Drywall on A-101". A claim
                            doesn't stop anyone drawing; it shows on every
                            screen and warns someone about to measure the
                            same trade on that sheet.

Every claim carries a stamp (a counter, like the op log's Lamport clock).
When two people claim the same key at the same moment, both copies keep the
one with the lower (stamp, holder) - so everyone agrees on the winner
without asking a server - and the other person is told who got it first.

Locks are leases: a holder renews them (heartbeat) while connected, and a
lock not renewed for LEASE seconds lapses, so a PC that crashes or drops off
the network never leaves a markup locked for good. Leaving the room sends
"unlock" for everything at once.

Messages (payload of a relay "event"):
  lock     {key, holder, name, stamp, page, rect, what}
  unlock   {keys: [...], holder}
  locks    {entries: [...]}      everything I hold, on join and on heartbeat
  presence {holder, name, page, trade}

Pure Python, no Qt: tests/test_collab_locks.py runs it directly.
"""
import time

LEASE = 90.0          # seconds a lock lives without a heartbeat
HEARTBEAT = 30.0      # how often a holder renews
PRESENCE_LEASE = 75.0
MAX_ENTRIES = 5000    # one peer can't fill the table
MAX_TEXT = 80


def markup_key(ref):
    """The lock key of a markup ref ({"target": id} or {"xref": n})."""
    if not isinstance(ref, dict):
        return ""
    t = ref.get("target")
    if isinstance(t, str) and t:
        return "markup:" + t[:120]
    x = ref.get("xref")
    if isinstance(x, int) and not isinstance(x, bool):
        return f"markup:x{x}"
    return ""


def sheet_key(page, trade=""):
    try:
        p = int(page)
    except (TypeError, ValueError):
        return ""
    if p < 0:
        return ""
    t = " ".join(str(trade or "").split()).lower()[:MAX_TEXT]
    return f"sheet:{p}:{t}" if t else f"sheet:{p}"


def _text(v):
    return " ".join(str(v or "").split())[:MAX_TEXT]


def _rect(v):
    if not isinstance(v, (list, tuple)) or len(v) != 4:
        return None
    try:
        r = [float(x) for x in v]
    except (TypeError, ValueError):
        return None
    if any(x != x or abs(x) > 1e7 for x in r):       # NaN, absurd
        return None
    return r


def _clean(e):
    """A lock entry from the network, checked; None if it isn't one."""
    if not isinstance(e, dict):
        return None
    key, holder = e.get("key"), e.get("holder")
    if not isinstance(key, str) or not key.startswith(("markup:", "sheet:")):
        return None
    if not isinstance(holder, str) or not holder or len(holder) > 64:
        return None
    try:
        stamp = int(e.get("stamp", 0))
    except (TypeError, ValueError):
        return None
    page = e.get("page")
    if not isinstance(page, int) or isinstance(page, bool) or page < 0:
        page = None
    return {"key": key[:200], "holder": holder, "name": _text(e.get("name"))
            or "Someone", "stamp": max(0, stamp), "page": page,
            "rect": _rect(e.get("rect")), "what": _text(e.get("what"))}


class LockTable:
    def __init__(self, me, name="", clock=time.monotonic):
        self.me = me
        self.name = _text(name) or "Me"
        self.clock = clock
        self.stamp = 0
        self.entries = {}         # key -> entry (+ "seen": clock time)
        self.people = {}          # holder -> {name, page, trade, seen}
        self.lost = []            # my claims someone else won (to tell me)
        self.page = None          # where I am (for the roster)
        self.trade = ""

    # ---- mine ------------------------------------------------------------
    def _tick(self, other=0):
        self.stamp = max(self.stamp, int(other or 0)) + 1
        return self.stamp

    def claim(self, key, page=None, rect=None, what=""):
        """Take `key` for me. Returns (message to send or None, holder
        entry when someone else already has it)."""
        if not key:
            return None, None
        self.expire()
        cur = self.entries.get(key)
        if cur and cur["holder"] != self.me:
            return None, cur
        if cur:                    # already mine: keep its stamp, renew
            cur["seen"] = self.clock()
            if rect is not None:
                cur["rect"] = _rect(rect)
            return None, None
        e = {"key": key, "holder": self.me, "name": self.name,
             "stamp": self._tick(), "page": page, "rect": _rect(rect),
             "what": _text(what), "seen": self.clock()}
        self.entries[key] = e
        return ("lock", self._wire(e)), None

    def release(self, keys):
        """Let go of `keys` (those that are mine). Returns the message to
        send, or None."""
        mine = [k for k in keys if (self.entries.get(k) or {}).get(
            "holder") == self.me]
        for k in mine:
            del self.entries[k]
        return ("unlock", {"keys": mine, "holder": self.me}) if mine \
            else None

    def mine(self, prefix=""):
        return sorted(k for k, e in self.entries.items()
                      if e["holder"] == self.me and k.startswith(prefix))

    def heartbeat(self):
        """Renew my locks; the message carries all of them so a peer that
        missed one (joined late, dropped a packet) catches up."""
        now = self.clock()
        out = []
        for e in self.entries.values():
            if e["holder"] == self.me:
                e["seen"] = now
                out.append(self._wire(e))
        return ("locks", {"entries": out, "holder": self.me})

    @staticmethod
    def _wire(e):
        return {k: e.get(k) for k in ("key", "holder", "name", "stamp",
                                      "page", "rect", "what")}

    # ---- theirs ----------------------------------------------------------
    def apply(self, name, payload):
        """A lock / unlock / locks / presence message from the relay.
        Returns True when the table changed (repaint)."""
        if not isinstance(payload, dict):
            return False
        if name == "lock":
            return self._take(payload)
        if name == "locks":
            got = payload.get("entries")
            if not isinstance(got, list):
                return False
            changed = False
            for e in got[:MAX_ENTRIES]:
                changed = self._take(e) or changed
            return changed
        if name == "unlock":
            holder = payload.get("holder")
            keys = payload.get("keys")
            if not isinstance(keys, list) or holder == self.me:
                return False
            changed = False
            for k in keys[:MAX_ENTRIES]:
                cur = self.entries.get(k) if isinstance(k, str) else None
                if cur and cur["holder"] == holder:
                    del self.entries[k]
                    changed = True
            return changed
        if name == "presence":
            holder = payload.get("holder")
            if not isinstance(holder, str) or not holder or \
                    holder == self.me or len(holder) > 64:
                return False
            if len(self.people) >= 500 and holder not in self.people:
                return False
            page = payload.get("page")
            if not isinstance(page, int) or isinstance(page, bool):
                page = None
            self.people[holder] = {"name": _text(payload.get("name"))
                                   or "Someone", "page": page,
                                   "trade": _text(payload.get("trade")),
                                   "seen": self.clock()}
            return True
        return False

    def _take(self, raw):
        e = _clean(raw)
        if e is None or e["holder"] == self.me:
            return False
        self._tick(e["stamp"])
        e["seen"] = self.clock()
        cur = self.entries.get(e["key"])
        if cur is None:
            if len(self.entries) >= MAX_ENTRIES:
                return False
            self.entries[e["key"]] = e
            return True
        if cur["holder"] == e["holder"]:
            cur.update(e)            # a renewal (maybe moved)
            return True
        # two holders for one key: the lower (stamp, holder) wins everywhere
        if (e["stamp"], e["holder"]) < (cur["stamp"], cur["holder"]):
            if cur["holder"] == self.me:
                self.lost.append(dict(e))
            self.entries[e["key"]] = e
            return True
        return False

    def drop(self, holder):
        """Forget everything `holder` held (they left)."""
        gone = [k for k, e in self.entries.items() if e["holder"] == holder]
        for k in gone:
            del self.entries[k]
        self.people.pop(holder, None)
        return bool(gone)

    def expire(self):
        """Drop others' locks not renewed within LEASE. Returns True when
        any went."""
        now = self.clock()
        gone = [k for k, e in self.entries.items()
                if e["holder"] != self.me and now - e["seen"] > LEASE]
        for k in gone:
            del self.entries[k]
        for h in [h for h, p in self.people.items()
                  if now - p["seen"] > PRESENCE_LEASE]:
            del self.people[h]
        return bool(gone)

    # ---- questions -------------------------------------------------------
    def holder_of(self, key):
        """The entry of someone else holding `key`, or None."""
        e = self.entries.get(key)
        if e is None or e["holder"] == self.me:
            return None
        if self.clock() - e["seen"] > LEASE:
            return None
        return e

    def blocked(self, ref):
        """Someone else's lock entry on markup `ref`, or None."""
        return self.holder_of(markup_key(ref))

    def others_on_page(self, page):
        """Others' markup locks on `page` (to outline them)."""
        now = self.clock()
        return [e for e in self.entries.values()
                if e["holder"] != self.me and e["page"] == page and
                e["key"].startswith("markup:") and e["rect"] and
                now - e["seen"] <= LEASE]

    def claims(self, page=None):
        """Sheet claims (everyone's, mine too), optionally for one page."""
        out = [e for e in self.entries.values()
               if e["key"].startswith("sheet:") and
               (page is None or e["page"] == page)]
        return sorted(out, key=lambda e: (e["page"] or 0, e["what"],
                                          e["name"]))

    def claim_conflict(self, page, trade):
        """Someone else's claim on this sheet for this trade - or on the
        whole sheet - or None."""
        for key in (sheet_key(page, trade), sheet_key(page)):
            e = self.holder_of(key) if key else None
            if e:
                return e
        return None

    def roster(self):
        """Who is in the room and what they hold: [{holder, name, page,
        trade, markups, claims}], me first."""
        rows = {self.me: {"holder": self.me, "name": self.name + " (you)",
                          "page": self.page, "trade": self.trade,
                          "markups": 0,
                          "claims": []}}
        for h, p in self.people.items():
            rows[h] = {"holder": h, "name": p["name"], "page": p["page"],
                       "trade": p["trade"], "markups": 0, "claims": []}
        for e in self.entries.values():
            r = rows.setdefault(e["holder"], {
                "holder": e["holder"], "name": e["name"], "page": None,
                "trade": "", "markups": 0, "claims": []})
            if e["key"].startswith("markup:"):
                r["markups"] += 1
            else:
                r["claims"].append(e)
        mine = rows.pop(self.me)
        return [mine] + sorted(rows.values(), key=lambda r: r["name"])


def claim_text(e, label=None):
    """"Maria - Drywall on A-101" for a sheet claim entry."""
    page = e.get("page")
    sheet = label(page) if (label and page is not None) else \
        (f"page {page + 1}" if page is not None else "a sheet")
    what = e.get("what") or "everything"
    return f"{e.get('name') or 'Someone'} - {what} on {sheet}"
