"""Sync Folder and Excel Live Sync for QuantiSheet on the web (Dec 12):
the desktop's own syncfolder.py and xlsync.py run in the browser by
web-sync.js through web-py.js.

The browser can't see a OneDrive or Dropbox folder by itself, so the page
does the file work and Python does the merging:

* Chrome and Edge (Windows, Mac, Linux, ChromeOS): the person picks the
  folder once; the page copies its devices/*.json into /sync here, calls
  sync_run, and writes back this device's own file (and the one-file
  copy phones use). Every 90 seconds while the page is open.
* iPhone, iPad, Android (no folder access in a browser): one file,
  "QuantiSheet Sync.qssync", opened from the Files app (OneDrive, Google
  Drive, Dropbox and iCloud Drive all show there), merged (sync_take),
  and saved back with the share sheet (sync_make). A PC keeps that file
  current in the folder.

    sync_status     {}                      device name, last sync, folder
    sync_name       {name}                  this device's name
    sync_run        {}                      merge /sync's device files
    sync_take       {text}                  merge an opened sync file;
                                            the merged file to save back
    sync_make       {}                      this device's sync file
    sync_conflicts  {}                      what two devices changed at once
    sync_put_back   {id}                    use the value set aside
    sync_dismiss    {id}

    xl_link         {path}                  the job's linked workbook
    xl_sync         {path, out, sheet}      one round both ways: the job
                                            saved to out, the workbook
                                            rewritten in place when needed
    xl_resolve      {path, out, sheet, choices: [[key, field, side]]}
    xl_new          {out}                   a fresh workbook
    xl_unlink       {path, out}
"""
import os

from . import settings, syncfolder, xlsync

MOUNT = "/sync"


def _folder():
    """The page's copy of the chosen folder."""
    os.makedirs(os.path.join(MOUNT, syncfolder.DIRNAME, syncfolder.DEVICES),
                exist_ok=True)
    if syncfolder.folder() != MOUNT:
        settings.set(syncfolder.KEY, MOUNT)
    return MOUNT


def sync_ready():
    """Make the page's /sync folder, so the device files can be copied in."""
    return {"root": os.path.join(_folder(), syncfolder.DIRNAME)}


def sync_status():
    st = syncfolder.load_state()
    return {"device": st["device"], "name": syncfolder.device_name(),
            "synced": st.get("synced", ""),
            "conflicts": len(syncfolder.conflicts()),
            "file": f"{st['device']}.json", "bundle": syncfolder.BUNDLE,
            "devices_dir": syncfolder.DEVICES}


def sync_name(name=""):
    settings.set(syncfolder.NAME_KEY, str(name or "").strip()[:60])
    return sync_status()


def sync_run(names=None):
    """Merge the device files the page copied into /sync (`names`: the
    files the folder has now; older copies here are dropped); the page
    writes back `mine` (this device's file) and `bundle`."""
    _folder()
    if names is not None:
        d = os.path.join(syncfolder.root(), syncfolder.DEVICES)
        keep = {str(n) for n in names}
        for n in os.listdir(d):
            if n not in keep:
                os.remove(os.path.join(d, n))
    r = syncfolder.sync()
    p = syncfolder.write_bundle()
    st = syncfolder.load_state()
    mine = os.path.join(syncfolder.root(), syncfolder.DEVICES,
                        f"{st['device']}.json")
    with open(mine, encoding="utf-8") as f:
        text = f.read()
    with open(p, encoding="utf-8") as f:
        bundle = f.read()
    return {"changed": r["changed"], "conflicts": _plain(r["conflicts"]),
            "devices": r["devices"], "at": r["at"], "mine": text,
            "mine_name": os.path.basename(mine), "bundle": bundle}


def sync_take(text=""):
    r = syncfolder.take_bundle(text)
    return {"changed": r["changed"], "conflicts": _plain(r["conflicts"]),
            "at": r["at"], "bundle": r["bundle"]}


def sync_make():
    return {"bundle": syncfolder.bundle(), "name": syncfolder.BUNDLE}


def sync_conflicts():
    return {"conflicts": [dict(c, text=syncfolder.describe_conflict(c))
                          for c in reversed(syncfolder.conflicts())]}


def sync_put_back(id=""):                                  # noqa: A002
    return {"done": bool(syncfolder.use_other_value(id)),
            **sync_conflicts()}


def sync_dismiss(id=""):                                   # noqa: A002
    syncfolder.dismiss_conflict(id)
    return sync_conflicts()


def _plain(conf):
    return [dict(c, text=syncfolder.describe_conflict(c)) for c in conf]


# ---- Excel Live Sync -----------------------------------------------------------

def _docs(path):
    """(the job with the browser's takeoff applied - for quantities, the
    job as it is - written and saved)."""
    import fitz
    from . import webapi
    return webapi._open(path), webapi._raw(path)


def xl_link(path=""):
    import fitz
    doc = fitz.open(path)
    try:
        link = xlsync.read_link(doc)
    finally:
        doc.close()
    if link:
        link = {k: link.get(k) for k in ("sheet", "synced", "total",
                                         "conflicts")}
        for c in link.get("conflicts") or []:
            c["text"] = xlsync.describe_conflict(c)
    return {"link": link}


def _link_core(link):
    """(the link without its last-synced time - that alone is no reason
    to reopen the job)"""
    return {k: v for k, v in (link or {}).items() if k != "synced"}


def _round(path, out, sheet, fn):
    if not sheet or not os.path.isfile(sheet):
        raise ValueError("Pick the workbook first.")
    doc, raw = _docs(path)
    try:
        before = xlsync.signature(sheet)
        link0 = _link_core(xlsync.read_link(raw))
        r = fn(doc, raw)
        link1 = _link_core(xlsync.read_link(raw))
        raw.save(out, garbage=1, deflate=True)
    finally:
        doc.close()
        raw.close()
    r = dict(r)
    r["sheet_changed"] = xlsync.signature(sheet) != before
    # the browser reopens the job only when something in it changed
    r["doc_changed"] = bool(r.get("to_qs") or r.get("changed_qs")
                            or link0 != link1)
    for c in r.get("conflicts") or []:
        c["text"] = xlsync.describe_conflict(c)
    return r


def xl_sync(path="", out="", sheet=""):
    return _round(path, out, sheet,
                  lambda doc, raw: xlsync.sync(doc, sheet, write_doc=raw))


def xl_resolve(path="", out="", sheet="", choices=None):
    return _round(path, out, sheet, lambda doc, raw: xlsync.resolve(
        doc, sheet, choices or [], write_doc=raw))


def xl_new(out=""):
    xlsync.new_workbook(out)
    return {"out": out}


def xl_unlink(path="", out=""):
    import fitz
    doc = fitz.open(path)
    try:
        xlsync.unlink(doc)
        doc.save(out, garbage=1, deflate=True)
    finally:
        doc.close()
    return {"out": out}


CALLS = {"sync_ready": sync_ready, "sync_status": sync_status, "sync_name": sync_name,
         "sync_run": sync_run, "sync_take": sync_take,
         "sync_make": sync_make, "sync_conflicts": sync_conflicts,
         "sync_put_back": sync_put_back, "sync_dismiss": sync_dismiss,
         "xl_link": xl_link, "xl_sync": xl_sync, "xl_resolve": xl_resolve,
         "xl_new": xl_new, "xl_unlink": xl_unlink}
