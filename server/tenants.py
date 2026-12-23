"""Cloud projects nobody has to host (Dec 21): one relay, many companies.

A company that doesn't want to run its own relay gets a place on
QuantiSheet's hosted relay instead. Each company has

* an id (8 letters and digits) that is part of its relay address,
  ``wss://<cloud host>/c/<id>/``, and of every link its relay pages give
  out (``https://<cloud host>/c/<id>/punch.html?...``);
* a company key, given once when the company is added, that QuantiSheet
  uses as the relay token. Only its SHA-256 is kept here;
* its own folder of projects, signature requests and punch items
  (``DATA_DIR/companies/<id>``) and its own live-session rooms, so one
  company never sees another's;
* a storage limit (``quota_mb``); a full company can still read and work,
  it just can't add files until it has room.

The list lives in one JSON file (``TENANTS_FILE``) that this module also
edits from the command line on the server::

    python tenants.py add "Example Builders" [--quota-mb 10240]
    python tenants.py list
    python tenants.py disable <id>   |   enable <id>
    python tenants.py new-key <id>

The relay re-reads the file when it changes, so adding a company needs no
restart. A relay without ``TENANTS_FILE`` works exactly as before (one
company, one ``RELAY_TOKEN``).
"""
import datetime
import hashlib
import hmac
import json
import os
import re
import secrets
import sys
import threading
import time

ID_RE = re.compile(r"[a-z0-9]{8}")
PATH_RE = re.compile(r"^/c/([a-z0-9]{8})(/.*)?$")
DEFAULT_QUOTA_MB = 10 * 1024
USAGE_TTL = 60                      # seconds a storage figure is reused


def split_path(path):
    """("abc12345", "/punch.html?t=...") for "/c/abc12345/punch.html?t=...",
    (None, path) for any other path."""
    path = str(path or "/")
    m = PATH_RE.match(path.split("?", 1)[0])
    if not m:
        return None, path
    rest = path[len("/c/" + m.group(1)):] or "/"
    if not rest.startswith("/"):
        rest = "/" + rest
    return m.group(1), rest


def key_hash(key):
    return hashlib.sha256(str(key or "").encode("utf-8")).hexdigest()


def _now():
    return datetime.datetime.now(datetime.timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ")


def _read(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return {"companies": {}}
    if not isinstance(data, dict) or not isinstance(
            data.get("companies"), dict):
        raise ValueError(f"{path} is not a company list")
    return data


def _write(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, sort_keys=True)
    os.replace(tmp, path)


def _folder_size(path):
    total = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += os.path.getsize(os.path.join(root, name))
            except OSError:
                pass
    return total


class Tenants:
    """The companies on a hosted relay, each with its own hub and rooms."""

    def __init__(self, path, data_dir, make_hub=None, make_rooms=None):
        self.path = os.path.abspath(path)
        self.data_dir = os.path.abspath(data_dir)
        self._make_hub = make_hub
        self._make_rooms = make_rooms
        self._lock = threading.Lock()
        self._mtime = None
        self._companies = {}
        self._by_hash = {}
        self._hubs = {}
        self._rooms = {}
        self._usage = {}
        self._load()

    # ------------------------------------------------------------- the list
    def _load(self):
        try:
            mtime = os.path.getmtime(self.path)
        except OSError:
            mtime = None
        if mtime == self._mtime and self._mtime is not None:
            return
        data = _read(self.path)
        comps = {}
        for cid, rec in data["companies"].items():
            if ID_RE.fullmatch(cid) and isinstance(rec, dict) and \
                    re.fullmatch(r"[0-9a-f]{64}", str(rec.get("key_sha256"))):
                comps[cid] = rec
        self._companies = comps
        self._by_hash = {rec["key_sha256"]: cid for cid, rec in comps.items()}
        self._mtime = mtime

    def _fresh(self):
        with self._lock:
            try:
                self._load()
            except (OSError, ValueError):
                pass                    # keep the last good list

    def company(self, cid):
        """The company's record, or None when it isn't there or is off."""
        self._fresh()
        rec = self._companies.get(str(cid or ""))
        if rec is None or rec.get("disabled"):
            return None
        return rec

    def key_ok(self, cid, key):
        """True when key is this company's key."""
        rec = self.company(cid)
        if rec is None or not key:
            return False
        return hmac.compare_digest(rec["key_sha256"], key_hash(key))

    def by_key(self, key):
        """The id of the company whose key this is, or None."""
        if not key:
            return None
        self._fresh()
        cid = self._by_hash.get(key_hash(key))
        return cid if cid and self.company(cid) else None

    # --------------------------------------------------- each company's own
    def folder(self, cid):
        if not ID_RE.fullmatch(str(cid or "")):
            raise ValueError("bad company id")
        return os.path.join(self.data_dir, "companies", cid)

    def hub(self, cid):
        with self._lock:
            hub = self._hubs.get(cid)
            if hub is None:
                os.makedirs(self.folder(cid), exist_ok=True)
                hub = self._make_hub(self.folder(cid))
                hub.room_left = lambda c=cid: self.room_left(c)
                self._hubs[cid] = hub
            return hub

    def rooms(self, cid):
        with self._lock:
            rooms = self._rooms.get(cid)
            if rooms is None:
                rooms = self._rooms[cid] = self._make_rooms()
            return rooms

    def used(self, cid):
        """Bytes the company's folder holds (worked out at most once a
        minute: walking a big folder on every upload would be slow)."""
        hit = self._usage.get(cid)
        if hit and time.time() - hit[0] < USAGE_TTL:
            return hit[1]
        n = _folder_size(self.folder(cid))
        self._usage[cid] = (time.time(), n)
        return n

    def room_left(self, cid):
        """Bytes the company may still add."""
        rec = self.company(cid) or {}
        quota = int(rec.get("quota_mb") or DEFAULT_QUOTA_MB) * 1024 * 1024
        return quota - self.used(cid)


# ------------------------------------------------------- server's own tools
def add(path, name, quota_mb=DEFAULT_QUOTA_MB):
    """Add a company: returns (id, key). The key is shown only now."""
    name = str(name or "").strip()
    if not name or len(name) > 120:
        raise ValueError("Give the company's name (up to 120 letters).")
    data = _read(path)
    while True:
        cid = "".join(secrets.choice("abcdefghjkmnpqrstuvwxyz23456789")
                      for _ in range(8))
        if cid not in data["companies"]:
            break
    key = "qsc_" + secrets.token_urlsafe(32)
    data["companies"][cid] = {"name": name, "key_sha256": key_hash(key),
                              "quota_mb": int(quota_mb), "created": _now()}
    _write(path, data)
    return cid, key


def new_key(path, cid):
    """Replace a company's key (the old one stops working at once)."""
    data = _read(path)
    rec = data["companies"].get(cid)
    if rec is None:
        raise KeyError(cid)
    key = "qsc_" + secrets.token_urlsafe(32)
    rec["key_sha256"] = key_hash(key)
    rec["key_changed"] = _now()
    _write(path, data)
    return key


def set_disabled(path, cid, off=True):
    data = _read(path)
    rec = data["companies"].get(cid)
    if rec is None:
        raise KeyError(cid)
    if off:
        rec["disabled"] = _now()
    else:
        rec.pop("disabled", None)
    _write(path, data)


def address(host, cid):
    """The relay address a company types into QuantiSheet."""
    return f"wss://{host.rstrip('/')}/c/{cid}/"


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    path = os.environ.get("TENANTS_FILE") or "tenants.json"
    host = os.environ.get("CLOUD_HOST") or "cloud.quantisheet.com"
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    cmd, rest = argv[0], argv[1:]
    if cmd == "add" and rest:
        quota = DEFAULT_QUOTA_MB
        if "--quota-mb" in rest:
            i = rest.index("--quota-mb")
            quota = int(rest[i + 1])
            rest = rest[:i] + rest[i + 2:]
        cid, key = add(path, " ".join(rest), quota)
        print(f"Company id:   {cid}\nRelay address: {address(host, cid)}\n"
              f"Company key:  {key}\n(The key is shown only now.)")
    elif cmd == "list":
        data = _read(path)
        for cid, rec in sorted(data["companies"].items()):
            off = "  (off)" if rec.get("disabled") else ""
            print(f"{cid}  {rec.get('name', '')}  "
                  f"{rec.get('quota_mb', DEFAULT_QUOTA_MB)} MB{off}")
    elif cmd in ("disable", "enable") and rest:
        set_disabled(path, rest[0], cmd == "disable")
        print(f"{rest[0]} {cmd}d")
    elif cmd == "new-key" and rest:
        print(f"New company key for {rest[0]}: {new_key(path, rest[0])}")
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
