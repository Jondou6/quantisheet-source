"""The drawing's RFI log (rfilog.py, inside the PDF) linked to the Project
Center's RFI list (pm/store.py, in the job folder) - Dec 12, chief's
recommendation, Jon's yes: an RFI made on a drawing (a New RFI Here pin,
from a markup, the log's New RFI, or the web's RFI Pin) shows up in the
project's main RFI list, where people look.

A PDF belongs to a project when its folder (or the folder above) is a
Project Center job folder - the same rule Project > Project Center uses.

sync(doc, path) runs both ways and is safe to call often:
- a drawing RFI with no Project Center RFI gets one (numbered by Project
  Center), and the drawing item remembers it (pc_id, pc_no);
- a change made on the drawing since the last sync goes to Project Center;
- a change made in Project Center (answered, closed, due date moved)
  comes back to the drawing, and the pin's "[RFI-004 · ...]" label
  follows it;
- both changed: Project Center wins (it is the main list);
- the Project Center RFI deleted: the drawing item is unlinked, not
  deleted; a drawing RFI deleted (or a New RFI Here undone) takes its
  Project Center RFI with it only while nobody has changed that one in
  Project Center - otherwise it stays, marked "no longer on the drawing".
Submittals stay in the drawing's log (Project Center keeps its own,
built by spec section).
"""
import hashlib
import json
import logging
import os

from . import rfilog

log = logging.getLogger(__name__)

COLL = "rfi"
# drawing field -> Project Center field
MAP = (("title", "subject"), ("question", "question"), ("assigned", "to"),
       ("due", "due"), ("sent", "sent"), ("answer", "answer"),
       ("spec", "spec"), ("sheet", "drawing"),
       ("cost_impact", "cost_impact"), ("schedule_impact", "schedule_impact"))
_IMPACT_TO_PC = {"": "Undetermined", "Possible": "Undetermined",
                 "Yes": "Yes", "None": "No", "No": "No"}
_IMPACT_FROM_PC = {"Undetermined": "Possible", "Yes": "Yes", "No": "None"}


def store_for(path):
    """The Project Center store of the job this PDF is in, or None."""
    if not path:
        return None
    try:
        from .pm.store import ProjectStore, open_store
        d = os.path.dirname(os.path.abspath(path))
        for folder in (d, os.path.dirname(d)):
            if ProjectStore.exists(folder):
                return open_store(folder)
    except Exception:                                     # noqa: BLE001
        log.debug("no Project Center for %s", path, exc_info=True)
    return None


def _status_to_pc(s):
    return {"Draft": "Draft", "Answered": "Closed",
            "Closed": "Closed"}.get(s or "", "Open")


def _status_from_pc(pc, current):
    s = pc.get("status") or "Open"
    if s == "Closed":
        # answered in Project Center: "Answered" on the drawing when it
        # has an answer and the drawing said Answered before, else Closed
        return "Answered" if current == "Answered" else "Closed"
    return s if s in ("Draft", "Open") else "Open"


def to_pc(it, rel):
    """Project Center fields for a drawing RFI."""
    rec = {}
    for a, b in MAP:
        v = it.get(a) or ""
        if a in ("cost_impact", "schedule_impact"):
            v = _IMPACT_TO_PC.get(v, "Undetermined")
        rec[b] = v
    if not rec["subject"]:
        rec["subject"] = (it.get("question") or "Question")[:120]
    if not rec["question"]:
        rec["question"] = rec["subject"]
    rec["status"] = _status_to_pc(it.get("status"))
    page = it.get("page")
    if isinstance(page, int):
        rec["location"] = (f"Page {page + 1}" +
                           (", RFI pin" if it.get("markup") else ""))
    rec["pdf_rfi"] = {"file": rel, "id": it.get("id"),
                      "number": it.get("number"), "page": page,
                      "markup": it.get("markup"), "sig": _sig(rec)}
    if it.get("chat"):          # the web posted it to Team Chat already
        rec["pdf_rfi"]["chat"] = it["chat"]
    return rec


SIG_KEYS = [b for _, b in MAP] + ["status", "location"]


def _sig(pc):
    """What sync wrote into a Project Center RFI: a different one now
    means someone changed it there."""
    raw = json.dumps({k: pc.get(k) for k in SIG_KEYS}, sort_keys=True,
                     default=str)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def from_pc(pc, it):
    """Drawing fields from a Project Center RFI."""
    out = {}
    for a, b in MAP:
        v = pc.get(b)
        if v is None:
            continue
        if isinstance(v, list):
            v = ", ".join(str(x) for x in v)
        if a in ("cost_impact", "schedule_impact"):
            v = _IMPACT_FROM_PC.get(v, it.get(a) or "")
            if v == "Possible" and not it.get(a):
                v = ""              # left blank on the drawing: keep it so
        out[a] = str(v)
    out["status"] = _status_from_pc(pc, it.get("status"))
    if pc.get("answered") and not it.get("returned"):
        out["returned"] = pc["answered"]
    return out


def _hash(it):
    keys = [a for a, _ in MAP] + ["status", "page", "markup"]
    raw = json.dumps({k: it.get(k) for k in keys}, sort_keys=True,
                     default=str)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def _pc_stamp(pc):
    """What the Project Center RFI says (its fields, not when it was
    saved: two saves in one second look the same by the clock)."""
    raw = json.dumps({k: v for k, v in pc.items()
                      if not k.startswith("_") and k != "pdf_rfi"},
                     sort_keys=True, default=str)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def _rel(store, path):
    try:
        return os.path.relpath(os.path.abspath(path), store.folder)
    except ValueError:                       # another drive (Windows)
        return os.path.abspath(path)


def sync(doc, path, store=None):
    """Bring the drawing's RFIs and Project Center's in step. Returns
    {"created": n, "pushed": n, "pulled": n, "unlinked": n} or None when
    the PDF is not in a Project Center job. Never raises."""
    try:
        store = store or store_for(path)
        if store is None or doc is None or doc.is_closed:
            return None
        return _sync(doc, path, store)
    except Exception:                                     # noqa: BLE001
        log.warning("RFI log not synced with Project Center", exc_info=True)
        return None


def _sync(doc, path, store):
    rel = _rel(store, path)
    out = {"created": 0, "pushed": 0, "pulled": 0, "unlinked": 0,
           "removed": 0}
    for it in rfilog.items(doc):
        if it.get("kind") != "RFI":
            continue
        link = it.get("pc_sync") if isinstance(it.get("pc_sync"), dict) \
            else {}
        pc = store.get(COLL, it.get("pc_id")) if it.get("pc_id") else None
        if pc is not None and pc.get("_deleted") and \
                (pc.get("pdf_rfi") or {}).get("auto_removed"):
            pc = None           # taken out by an Undo, back by a Redo
        if it.get("pc_id") and (pc is None or pc.get("_deleted")):
            if pc is not None:
                # deleted in Project Center: unlink, keep the drawing's
                rfilog.update(doc, it["id"], pc_id="", pc_no="",
                              pc_sync=None)
                out["unlinked"] += 1
                continue
            pc = None                        # another project's id
        if pc is None:
            rec = store.save_record(COLL, to_pc(it, rel))
            new = rfilog.update(doc, it["id"], pc_id=rec["_id"],
                                pc_no=rec.get("_no", ""))
            _same_number(doc, it["id"], rec.get("_no"))
            new = rfilog.get(doc, it["id"])
            rfilog.update(doc, it["id"], pc_sync={
                "hash": _hash(new), "pc": _pc_stamp(rec)})
            out["created"] += 1
            continue
        mine = _hash(it) != link.get("hash")
        theirs = _pc_stamp(pc) != link.get("pc")
        if theirs:
            new = rfilog.update(doc, it["id"], **from_pc(pc, it))
            # what came back may differ from what Project Center holds
            # (a number or a list made text): send that back only when
            # the drawing had its own change too
            rfilog.update(doc, it["id"], pc_sync={
                "hash": _hash(new), "pc": _pc_stamp(pc)})
            out["pulled"] += 1
        elif mine:
            rec = store.save_record(COLL, dict(to_pc(it, rel), _id=pc["_id"]))
            rfilog.update(doc, it["id"], pc_sync={
                "hash": _hash(it), "pc": _pc_stamp(rec)})
            out["pushed"] += 1
        _same_number(doc, it["id"], (pc or {}).get("_no"))
    # Project Center RFIs of drawing RFIs that are gone from this PDF
    here = {it.get("id") for it in rfilog.items(doc)}
    for pc in store.list(COLL):
        link = pc.get("pdf_rfi")
        if not isinstance(link, dict) or link.get("file") != rel or \
                link.get("id") in here or link.get("gone"):
            continue
        if link.get("sig") == _sig(pc):
            store.save_record(COLL, dict(pc, pdf_rfi=dict(
                link, auto_removed=True)))
            store.delete(COLL, pc["_id"])         # untouched: take it too
            out["removed"] += 1
        else:
            store.save_record(COLL, dict(pc, pdf_rfi=dict(link, gone=True),
                                         location=(pc.get("location") or "")
                                         + " (no longer on the drawing)"))
            out["unlinked"] += 1
    return out


def _same_number(doc, item_id, no):
    """One number everywhere: the drawing's RFI takes Project Center's
    (RFI-007), so the pin, the log and the main list agree. A shared
    project's "RFI-new-3" waits for the hub's number."""
    if not no or "new-" in no:
        return
    it = rfilog.get(doc, item_id)
    if it is None:
        return
    if it.get("pc_no") != no:
        rfilog.update(doc, item_id, pc_no=no)
    if it.get("number") != no and not any(
            x.get("number") == no and x.get("id") != item_id
            for x in rfilog.items(doc)):
        rfilog.update(doc, item_id, number=no)


def find_item(store, pc):
    """(PDF path, page, markup ref) of a Project Center RFI made on a
    drawing, or None."""
    link = pc.get("pdf_rfi") if isinstance(pc, dict) else None
    if not isinstance(link, dict) or not link.get("file"):
        return None
    p = link["file"]
    if not os.path.isabs(p):
        p = os.path.join(store.folder, p)
    if not os.path.isfile(p):
        return None
    return p, link.get("page"), link.get("markup")
