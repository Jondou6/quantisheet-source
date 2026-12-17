"""Sync Folder (Dec 12, Jon: phones, tablets and PCs share the same job
data automatically, through a folder you already have - OneDrive,
Dropbox, Google Drive, iCloud Drive or a network share - with no
QuantiSheet server). This also ends "each device keeps its own Bid Board".

The folder (QuantiSheet Sync inside the one you pick):

    QuantiSheet Sync/
        devices/<device id>.json   each device's copy of the shared data;
                                   a device writes ONLY its own file, so
                                   two devices never write the same file
        Jobs/                      job PDFs every device can open
        README.txt

What is shared: the Bid Board (every bid, its status, meeting notes,
Go/No-Go) and your own Location Factors rows (the regional cost database
edits). Jobs are the PDFs in Jobs/ (each job carries its takeoff,
estimate and settings inside it, as always).

How changes come together, field by field: every field of every record
carries a clock (a time that only goes forward, plus the device that
wrote it). A sync reads every device's file, takes the newest value of
each field, writes the result here and into this device's own file.
Two devices editing different fields of the same bid: both edits are
kept. The same field edited on two devices before they synced: the later
edit wins, and the other value is kept in Sync Conflicts with who, when
and what, to put back in one click - nothing is ever lost silently. A bid
deleted on one device but changed on another stays (the change is newer
than what was deleted), and says so.

Job PDFs: a job opened from Jobs/ is checked before it is saved; if
another device saved it since it was opened, this one is saved beside it
as "<job> (from <device> <time>).pdf" instead of over it. Copies a cloud
service made when two devices saved at once ("Job (1).pdf", "Job-PC.pdf",
"conflicted copy") are found and listed.

Pure Python, no Qt: the same code runs in the browser (web build), where
Chrome and Edge can sync a folder directly and an iPhone, iPad or Android
phone syncs one file (see bundle()/take_bundle()).
"""
import datetime as _dt
import hashlib
import json
import logging
import os
import re
import socket
import time
import uuid

log = logging.getLogger(__name__)

FORMAT = 1
DIRNAME = "QuantiSheet Sync"
DEVICES = "devices"
JOBS = "Jobs"
STATE = "sync_state.json"
CONFLICTS = "sync_conflicts.json"
KEY = "sync_folder"
NAME_KEY = "sync_device_name"
BUNDLE = "QuantiSheet Sync.qssync"
MAX_CONFLICTS = 300
# a cloud service's copy when two devices saved one file at once
CLOUD_COPY = re.compile(
    r"(\s\(\d+\)|-[A-Za-z0-9_-]+-?\d*|\s\([^)]*conflicted copy[^)]*\)|"
    r"\sconflicted copy.*|\s-\sCopy|\s\(Conflict[^)]*\)|"
    r"\s\(from [^)]*\))$", re.I)
README = """QuantiSheet Sync
================

QuantiSheet keeps its shared data here so every computer, phone and tablet
that uses this folder sees the same Bid Board and the same cost edits.

* devices/  one file per device. Each device writes only its own file.
            Don't edit these by hand.
* Jobs/     job PDFs. Open them from QuantiSheet (File > Sync Folder) on
            any device; each job carries its takeoff and estimate inside.

Nothing here is sent anywhere by QuantiSheet: the folder is synced by the
service you already use (OneDrive, Dropbox, Google Drive, iCloud Drive or
a network share).
"""


class SyncError(ValueError):
    pass


def _settings():
    from . import settings
    return settings


# ---- this device ---------------------------------------------------------------

def _state_path():
    return os.path.join(_settings().DIR, STATE)


def load_state():
    try:
        with open(_state_path(), encoding="utf-8") as f:
            st = json.load(f)
        if isinstance(st, dict) and st.get("device"):
            st.setdefault("clock", 0)
            st.setdefault("collections", {})
            return st
    except (OSError, ValueError):
        pass
    return {"device": uuid.uuid4().hex[:12], "clock": 0, "collections": {}}


def save_state(st):
    _atomic_json(_state_path(), st)


def device_id():
    st = load_state()
    if not os.path.exists(_state_path()):
        save_state(st)
    return st["device"]


def device_name():
    n = str(_settings().get(NAME_KEY) or "").strip()
    if n:
        return n[:60]
    import sys
    if sys.platform == "emscripten":
        return "Web browser"
    try:
        return socket.gethostname()[:60] or "This computer"
    except OSError:
        return "This computer"


def _atomic_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
    os.replace(tmp, path)


# ---- the folder ------------------------------------------------------------------

def folder():
    """The chosen folder (the one holding "QuantiSheet Sync"), or ""."""
    return str(_settings().get(KEY) or "")


def root(base=None):
    base = base if base is not None else folder()
    if not base:
        return ""
    return base if os.path.basename(os.path.normpath(base)) == DIRNAME \
        else os.path.join(base, DIRNAME)


def set_folder(path):
    """Use `path` (OneDrive, Dropbox... or a share) from now on; the
    QuantiSheet Sync folder is made in it. "" turns syncing off."""
    path = str(path or "").strip()
    if not path:
        _settings().set(KEY, "")
        return ""
    if not os.path.isdir(path):
        raise SyncError(f"That folder isn't there: {path}")
    r = root(path)
    for d in (r, os.path.join(r, DEVICES), os.path.join(r, JOBS)):
        os.makedirs(d, exist_ok=True)
    rd = os.path.join(r, "README.txt")
    if not os.path.exists(rd):
        with open(rd, "w", encoding="utf-8") as f:
            f.write(README)
    _settings().set(KEY, path)
    return r


def suggest_folders():
    """Folders of sync services found on this computer (OneDrive,
    Dropbox, Google Drive, iCloud Drive), as [(label, path)]."""
    home = os.path.expanduser("~")
    out = []
    cands = [("OneDrive", os.environ.get("OneDrive") or ""),
             ("OneDrive (work)", os.environ.get("OneDriveCommercial") or ""),
             ("OneDrive", os.path.join(home, "OneDrive")),
             ("Dropbox", os.path.join(home, "Dropbox")),
             ("Google Drive", os.path.join(home, "Google Drive")),
             ("Google Drive", "G:\\My Drive"),
             ("iCloud Drive", os.path.join(home, "Library", "Mobile "
                                           "Documents", "com~apple~"
                                           "CloudDocs")),
             ("iCloud Drive", os.path.join(home, "iCloudDrive"))]
    cloud = os.path.join(home, "Library", "CloudStorage")
    try:
        for n in sorted(os.listdir(cloud)):
            lab = "OneDrive" if n.startswith("OneDrive") else \
                "Dropbox" if n.startswith("Dropbox") else \
                "Google Drive" if n.startswith("GoogleDrive") else n
            cands.append((lab, os.path.join(cloud, n)))
    except OSError:
        pass
    seen = set()
    for lab, p in cands:
        if p and os.path.isdir(p) and os.path.abspath(p) not in seen:
            seen.add(os.path.abspath(p))
            out.append((lab, p))
    return out


# ---- clocks and records ---------------------------------------------------------------

def _tick(st, at_least=0):
    """The next clock value: milliseconds now, but always past anything
    this device has seen (a phone with its time set wrong can't make an
    old edit look new for long)."""
    now = int(time.time() * 1000)
    st["clock"] = max(now, int(st.get("clock") or 0) + 1, at_least + 1)
    return st["clock"]


def _newer(a, b):
    """a and b are [clock, device] (or None): True when a is newer."""
    if not a:
        return False
    if not b:
        return True
    return (int(a[0]), str(a[1])) > (int(b[0]), str(b[1]))


def _canon(v):
    return json.dumps(v, sort_keys=True, ensure_ascii=False)


def stamp_local(coll_state, local, st):
    """Fold this device's edits since the last sync into its records:
    each changed field gets a new clock. Returns the records."""
    me = st["device"]
    recs = {k: {"v": dict(r.get("v") or {}), "t": dict(r.get("t") or {}),
                "del": r.get("del")} for k, r in coll_state.items()}
    for rid, fields in local.items():
        r = recs.get(rid)
        if r is None or r.get("del") and not _alive(r):
            r = recs.setdefault(rid, {"v": {}, "t": {}, "del": None})
            if r.get("del"):        # deleted, then made again here
                r["del"] = None
        for f, v in fields.items():
            if f not in r["v"] or _canon(r["v"][f]) != _canon(v):
                r["v"][f] = v
                r["t"][f] = [_tick(st), me]
        for f in [f for f in r["v"] if f not in fields]:
            r["v"].pop(f)                   # a field cleared here
            r["t"][f] = [_tick(st), me]
    for rid, r in recs.items():
        if rid not in local and _alive(r):
            r["del"] = [_tick(st), me]
    return recs


def _alive(r):
    """A record is there unless its delete is newer than every edit."""
    d = r.get("del")
    if not d:
        return True
    return any(_newer(t, d) for f, t in (r.get("t") or {}).items()
               if f in (r.get("v") or {}))


def merge_records(mine, others, base, title=lambda rid, v: rid):
    """Merge this device's records with every other copy. `base` is what
    this device had at its last sync (to tell a fresh edit from an old
    one). Returns (records, conflicts)."""
    out = {k: {"v": dict(r["v"]), "t": dict(r["t"]), "del": r.get("del")}
           for k, r in mine.items()}
    conflicts = []
    for who, recs in others:
        for rid, r in (recs or {}).items():
            if not isinstance(r, dict):
                continue
            cur = out.setdefault(rid, {"v": {}, "t": {}, "del": None})
            old = base.get(rid) or {"v": {}, "t": {}}
            for f, t in (r.get("t") or {}).items():
                if not isinstance(t, list) or len(t) != 2:
                    continue
                has = f in (r.get("v") or {})
                ct = cur["t"].get(f)
                if _newer(t, ct):
                    # theirs is newer. A conflict when mine was a fresh
                    # edit here too (not the value from the last sync)
                    mine_fresh = ct and _newer(ct, old["t"].get(f)) and \
                        str(ct[1]) != str(t[1])
                    if mine_fresh and f in cur["v"] and has and \
                            _canon(cur["v"][f]) != _canon(r["v"][f]):
                        conflicts.append(_conflict(
                            rid, f, cur["v"][f], ct, r["v"][f], t, who,
                            title(rid, cur["v"])))
                    if has:
                        cur["v"][f] = r["v"][f]
                    else:
                        cur["v"].pop(f, None)
                    cur["t"][f] = list(t)
                elif ct and _newer(ct, t) and has and f in cur["v"] and \
                        _canon(cur["v"][f]) != _canon(r["v"][f]) and \
                        _newer(t, old["t"].get(f)) and \
                        str(ct[1]) != str(t[1]):
                    # mine is newer, theirs was also a fresh edit: theirs
                    # is the one kept aside
                    conflicts.append(_conflict(
                        rid, f, r["v"][f], t, cur["v"][f], ct, who,
                        title(rid, cur["v"]), kept_mine=True))
            d = r.get("del")
            if d and _newer(d, cur.get("del")):
                cur["del"] = list(d)
    for rid, r in out.items():
        d = r.get("del")
        if d and _alive(r):
            # deleted somewhere, changed later elsewhere: kept (said once -
            # the delete stays on the record, so it isn't news next time)
            bd = (base.get(rid) or {}).get("del")
            if not bd or _newer(d, bd):
                conflicts.append({
                    "record": rid, "title": title(rid, r["v"]),
                    "field": "", "kind": "kept",
                    "text": "Deleted on one device but changed on another "
                            "afterwards: it was kept."})
    return out, conflicts


def _conflict(rid, field, lost, lost_t, kept, kept_t, who, title,
              kept_mine=False):
    return {"record": rid, "title": title, "field": field, "kind": "field",
            "lost": lost, "lost_at": _when(lost_t), "lost_by": lost_t[1],
            "kept": kept, "kept_at": _when(kept_t), "kept_by": kept_t[1],
            "from": who, "kept_mine": kept_mine}


def _when(t):
    try:
        return _dt.datetime.fromtimestamp(int(t[0]) / 1000).strftime(
            "%Y-%m-%d %H:%M")
    except (TypeError, ValueError, OSError, OverflowError):
        return ""


# ---- what is shared ------------------------------------------------------------------

class Collection:
    name = ""
    label = ""

    def load(self):                      # {id: {field: value}}
        raise NotImplementedError

    def store(self, items):              # write the merged {id: fields}
        raise NotImplementedError

    def title(self, rid, v):
        return rid


class BidBoard(Collection):
    name, label = "bidboard", "Bid Board"

    def load(self):
        from . import bidboard
        out = {}
        for o in bidboard._read()["items"]:
            if isinstance(o, dict) and o.get("id"):
                out[str(o["id"])] = {k: v for k, v in o.items()
                                     if k != "id"}
        return out

    def store(self, items):
        from . import bidboard
        data = bidboard._read()
        order = [str(o.get("id")) for o in data["items"]
                 if isinstance(o, dict)]
        ids = [i for i in order if i in items] + sorted(
            i for i in items if i not in order)
        data["items"] = [dict(items[i], id=i) for i in ids]
        bidboard._write(data)

    def title(self, rid, v):
        p = str((v or {}).get("project") or "")
        gc = str((v or {}).get("gc") or "")
        return f"{p} ({gc})" if p and gc else p or rid


class LocationFactors(Collection):
    name, label = "locations", "Location Factors"
    FIELDS = ("region", "state", "cities", "zips", "materials", "labor",
              "equipment", "source")

    def load(self):
        from . import pricedb
        try:
            rows = pricedb.location_rows()
        except Exception:                                 # noqa: BLE001
            return {}
        out = {}
        for r in rows:
            if r.get("deleted"):
                continue
            out[str(r["region"]).lower()] = {
                k: (str(r.get(k) if r.get(k) is not None else "")
                    if k not in ("materials", "labor", "equipment") else
                    _f(r.get(k))) for k in self.FIELDS}
        return out

    def store(self, items):
        from . import locfactors
        cur = self.load()
        rows = [dict(v) for k, v in items.items()
                if _canon(cur.get(k)) != _canon(v)]
        if rows:
            locfactors.save(rows, note="Sync Folder")
        for k in cur:
            if k not in items:
                locfactors.remove(cur[k]["region"], note="Sync Folder")

    def title(self, rid, v):
        return str((v or {}).get("region") or rid)


def _f(v):
    try:
        return round(float(v), 4)
    except (TypeError, ValueError):
        return None


COLLECTIONS = (BidBoard(), LocationFactors())


# ---- the device files -----------------------------------------------------------------

def _device_files(r):
    d = os.path.join(r, DEVICES)
    try:
        names = sorted(os.listdir(d))
    except OSError:
        return []
    return [os.path.join(d, n) for n in names if n.lower().endswith(
        ".json") and not n.startswith(".")]


def read_devices(r, skip=None):
    """[(device name, {collection: records})] from every device file in
    the folder (cloud services' copies of one included)."""
    out = []
    for p in _device_files(r):
        try:
            with open(p, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            log.warning("sync file unreadable (still syncing?): %s", p)
            continue
        if not isinstance(data, dict) or data.get("format") != FORMAT:
            continue
        if skip and data.get("device") == skip and \
                os.path.basename(p) == f"{skip}.json":
            continue                    # my own file: my state is newer
        out.append((str(data.get("name") or data.get("device") or "?"),
                    data.get("records") or {}))
    return out


def devices(r=None):
    """[{"device", "name", "updated", "bids"}] - who syncs here."""
    r = r or root()
    out = []
    for p in _device_files(r):
        try:
            with open(p, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            continue
        recs = (data.get("records") or {}).get("bidboard") or {}
        out.append({"device": data.get("device", ""),
                    "name": data.get("name", ""),
                    "updated": data.get("updated", ""),
                    "file": os.path.basename(p),
                    "bids": sum(1 for x in recs.values()
                                if isinstance(x, dict) and _alive(x))})
    return out


# ---- one sync ----------------------------------------------------------------------

def sync_records(others, st=None, collections=COLLECTIONS):
    """Merge this device's data with `others` ([(name, {collection:
    records})]), store the result here and return (my records,
    conflicts, counts)."""
    st = st or load_state()
    mine_all, conflicts, counts = {}, [], {}
    for c in collections:
        base = st["collections"].get(c.name) or {}
        try:
            local = c.load()
        except Exception as e:                            # noqa: BLE001
            log.warning("sync: %s unreadable: %s", c.name, e)
            continue
        mine = stamp_local(base, local, st)
        theirs = [(who, (recs or {}).get(c.name) or {})
                  for who, recs in others]
        merged, conf = merge_records(mine, theirs, base, c.title)
        for x in conf:
            x["collection"] = c.label
        conflicts += conf
        # the highest clock seen moves this device's clock past it
        top = max([int(t[0]) for r in merged.values()
                   for t in (r.get("t") or {}).values()
                   if isinstance(t, list)] + [0])
        st["clock"] = max(int(st.get("clock") or 0), top)
        alive = {k: dict(r["v"]) for k, r in merged.items() if _alive(r)}
        before = {k: _canon(v) for k, v in local.items()}
        changed = sum(1 for k, v in alive.items()
                      if before.get(k) != _canon(v)) + \
            sum(1 for k in local if k not in alive)
        if changed:
            c.store(alive)
        counts[c.name] = {"here": len(alive), "changed": changed}
        st["collections"][c.name] = merged
        mine_all[c.name] = merged
    return mine_all, conflicts, counts


def sync(base=None):
    """Sync with the folder now. Returns {"ok", "folder", "devices",
    "changed": {collection: n}, "conflicts": [...], "at"}."""
    r = root(base)
    if not r:
        raise SyncError("Pick a sync folder first (File > Sync Folder).")
    if not os.path.isdir(r):
        if base is None and folder() and os.path.isdir(folder()):
            set_folder(folder())
        else:
            raise SyncError(
                "The sync folder can't be reached right now (offline, or "
                f"the drive isn't connected): {r}. Nothing was changed; "
                "QuantiSheet tries again later.")
    st = load_state()
    others = read_devices(r, skip=st["device"])
    mine, conflicts, counts = sync_records(others, st)
    st["synced"] = _dt.datetime.now().isoformat(timespec="seconds")
    save_state(st)
    _atomic_json(os.path.join(r, DEVICES, f"{st['device']}.json"),
                 {"format": FORMAT, "device": st["device"],
                  "name": device_name(), "updated": st["synced"],
                  "app": _app_version(), "records": mine})
    if conflicts:
        add_conflicts(conflicts)
    return {"ok": True, "folder": r, "devices": len(others) + 1,
            "changed": {k: v["changed"] for k, v in counts.items()},
            "counts": counts, "conflicts": conflicts, "at": st["synced"],
            "copies": cloud_copies(r)}


def _app_version():
    try:
        from . import __version__
        return __version__
    except Exception:                                     # noqa: BLE001
        return ""


# ---- one file instead of a folder (phones and tablets in a browser) ----------------

def bundle():
    """This device's shared data as one file's text, for a device that
    can only open and save single files (iPhone, iPad, Android in a
    browser). It holds every device's merged data."""
    st = load_state()
    mine, _c, _n = sync_records([], st)
    save_state(st)
    return json.dumps({"format": FORMAT, "bundle": True,
                       "device": st["device"], "name": device_name(),
                       "updated": _dt.datetime.now().isoformat(
                           timespec="seconds"),
                       "records": mine}, ensure_ascii=False)


def take_bundle(text):
    """Merge a sync file opened on this device (another device's bundle,
    or one a PC wrote into the folder). Returns the same as sync() and
    the merged bundle to save back."""
    try:
        data = json.loads(text)
    except ValueError as e:
        raise SyncError("That isn't a QuantiSheet sync file.") from e
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise SyncError("That isn't a QuantiSheet sync file.")
    st = load_state()
    others = [(str(data.get("name") or "?"), data.get("records") or {})]
    for d in data.get("devices") or []:
        if isinstance(d, dict) and d.get("device") != st["device"]:
            others.append((str(d.get("name") or "?"), d.get("records") or
                           {}))
    mine, conflicts, counts = sync_records(others, st)
    st["synced"] = _dt.datetime.now().isoformat(timespec="seconds")
    save_state(st)
    if conflicts:
        add_conflicts(conflicts)
    out = json.dumps({"format": FORMAT, "bundle": True,
                      "device": st["device"], "name": device_name(),
                      "updated": st["synced"], "records": mine},
                     ensure_ascii=False)
    return {"ok": True, "changed": {k: v["changed"] for k, v in
                                    counts.items()},
            "counts": counts, "conflicts": conflicts, "at": st["synced"],
            "bundle": out}


def write_bundle(r=None):
    """A PC keeps QuantiSheet Sync.qssync in the folder up to date, so a
    phone opening that one file gets everyone's data; a bundle a phone
    saved there is merged first (it shows up as its own device file)."""
    r = r or root()
    p = os.path.join(r, BUNDLE)
    if os.path.isfile(p):
        try:
            with open(p, encoding="utf-8") as f:
                data = json.load(f)
            dev = str(data.get("device") or "")
            if dev and dev != load_state()["device"] and \
                    data.get("format") == FORMAT:
                # a phone's bundle: keep it as that device's file
                _atomic_json(os.path.join(r, DEVICES, f"{dev}.json"),
                             dict(data, bundle=False))
        except (OSError, ValueError):
            pass
    text = bundle()
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, p)
    return p


# ---- conflicts kept to look at --------------------------------------------------------

def _conf_path():
    return os.path.join(_settings().DIR, CONFLICTS)


def conflicts():
    try:
        with open(_conf_path(), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def add_conflicts(new):
    cur = conflicts()
    stamp = _dt.datetime.now().isoformat(timespec="seconds")
    for c in new:
        cur.append(dict(c, seen=stamp, id=uuid.uuid4().hex[:10]))
    _atomic_json(_conf_path(), cur[-MAX_CONFLICTS:])


def dismiss_conflict(cid):
    _atomic_json(_conf_path(), [c for c in conflicts() if c.get("id") !=
                                cid])


def use_other_value(cid):
    """Put back the value a conflict set aside (it becomes a new edit on
    this device, which the next sync shares). Returns the conflict."""
    c = next((x for x in conflicts() if x.get("id") == cid), None)
    if not c or c.get("kind") != "field":
        return None
    coll = next((x for x in COLLECTIONS if x.label == c.get("collection")),
                None)
    if coll is None:
        return None
    items = coll.load()
    rec = items.get(c["record"])
    if rec is None:
        return None
    rec[c["field"]] = c["lost"]
    coll.store(items)
    dismiss_conflict(cid)
    return c


def describe_conflict(c):
    if c.get("kind") != "field":
        return f"{c.get('collection', '')}: {c.get('title', '')}: " \
               f"{c.get('text', '')}"
    return (f"{c.get('collection', '')}: {c.get('title', '')}, "
            f"{c.get('field', '')}: kept {_short(c.get('kept'))!s} "
            f"({c.get('kept_at', '')}); set aside {_short(c.get('lost'))} "
            f"from {c.get('from') or c.get('lost_by')} "
            f"({c.get('lost_at', '')})")


def _short(v):
    t = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
    return t if len(t) <= 60 else t[:57] + "..."


# ---- job PDFs ---------------------------------------------------------------------

def jobs_dir(r=None):
    r = r or root()
    return os.path.join(r, JOBS) if r else ""


def jobs(r=None):
    """The job PDFs in the folder: [{"name", "path", "size", "modified",
    "copy_of"}] - copy_of names the job a cloud service's copy belongs to
    (two devices saved at once)."""
    d = jobs_dir(r)
    try:
        names = sorted(os.listdir(d), key=str.lower)
    except OSError:
        return []
    pdfs = [n for n in names if n.lower().endswith(".pdf")]
    stems = {os.path.splitext(n)[0].lower(): n for n in pdfs}
    out = []
    for n in pdfs:
        p = os.path.join(d, n)
        try:
            st = os.stat(p)
        except OSError:
            continue
        stem = os.path.splitext(n)[0]
        orig = ""
        m = CLOUD_COPY.search(stem)
        if m:
            o = stem[:m.start()].lower()
            if o in stems and stems[o] != n:
                orig = stems[o]
        out.append({"name": n, "path": p, "size": st.st_size,
                    "modified": _dt.datetime.fromtimestamp(
                        st.st_mtime).strftime("%Y-%m-%d %H:%M"),
                    "copy_of": orig})
    return out


def cloud_copies(r=None):
    return [j for j in jobs(r) if j["copy_of"]]


def fingerprint(path):
    try:
        st = os.stat(path)
        h = hashlib.sha1()
        with open(path, "rb") as f:
            h.update(f.read(1 << 16))
            if st.st_size > 1 << 16:
                f.seek(-(1 << 16), os.SEEK_END)
                h.update(f.read())
        return [st.st_size, st.st_mtime_ns, h.hexdigest()[:16]]
    except OSError:
        return None


def save_target(path, seen, now=None):
    """Where a job opened from the folder may be saved: `path` itself when
    nobody saved it since `seen` (its fingerprint at open), else a new
    name beside it - never over another device's save."""
    cur = fingerprint(path)
    if seen is None or cur is None or list(cur) == list(seen):
        return path, ""
    stem, ext = os.path.splitext(path)
    t = (now or _dt.datetime.now()).strftime("%Y-%m-%d %H%M")
    alt = f"{stem} (from {_safe(device_name())} {t}){ext}"
    n = 2
    while os.path.exists(alt):
        alt = f"{stem} (from {_safe(device_name())} {t} {n}){ext}"
        n += 1
    return alt, (f"Another device saved {os.path.basename(path)} after "
                 "you opened it. Your copy was saved beside it as "
                 f"{os.path.basename(alt)}, so neither is lost.")


def _safe(t):
    return "".join(c for c in str(t) if c not in '\\/:*?"<>|').strip() or \
        "this device"


def add_job(src):
    """Copy a job PDF into the folder's Jobs (a new name if one is there
    already). Returns the new path."""
    import shutil
    d = jobs_dir()
    if not d:
        raise SyncError("Pick a sync folder first.")
    os.makedirs(d, exist_ok=True)
    stem, ext = os.path.splitext(os.path.basename(src))
    dest = os.path.join(d, stem + ext)
    n = 2
    while os.path.exists(dest):
        dest = os.path.join(d, f"{stem} ({n}){ext}")
        n += 1
    shutil.copy2(src, dest)
    return dest


def status():
    """A plain summary for the window and the web page."""
    st = load_state()
    r = root()
    return {"folder": folder(), "root": r, "device": st["device"],
            "name": device_name(), "synced": st.get("synced", ""),
            "reachable": bool(r) and os.path.isdir(r),
            "devices": devices(r) if r and os.path.isdir(r) else [],
            "conflicts": len(conflicts())}
