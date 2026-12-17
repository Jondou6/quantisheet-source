"""Leads and Homeowner Packets for QuantiSheet on the web (Dec 12): the
desktop's own leads.py and homeowner.py, run in the browser by
web-homeowner.js through web-py.js. Everything is kept in the per-user
folder, which the web build keeps in the browser's own storage
(IndexedDB) - never uploaded.

    leads_list   {}                       every lead, those due, the
                                          pipeline summary, the lists
    lead_save    {item}                   add or change one lead
    lead_remove  {id}
    lead_stage   {id, stage, lost_reason?}
    lead_note    {id, what}               a line in its activity
    lead_done    {id, what?}              follow-up made; the next one set
    lead_email   {id, me?}                the ready-written email (mailto)
    leads_csv    {}                       every lead as CSV text
    leads_import {text}                   leads from a CSV's text
    packets_list {}                       every packet, what is waiting
    packet_get   {id}                     one packet, its photos (small)
    packet_new   {lead?}                  a starting packet (not kept yet)
    packet_save  {packet}
    packet_remove {id}
    packet_photo {path}                   keep a picked photo; its name
    packet_make  {id, out}                the packet .html file at `out`
    packet_reply {path}                   bring a reply file in
    packet_pdf   {id, out}                the decisions PDF at `out`
    company_get  {} / company_set {company}  name, email, phone for the
                                          packet's header and footer
"""
import base64

from . import homeowner as H
from . import leads as L


def _err(fn, *a, **k):
    try:
        return fn(*a, **k)
    except (H.PacketError, L.LeadError) as e:
        raise ValueError(str(e)) from None


def _company():
    from . import proposal
    return proposal.company()


# ---- leads -----------------------------------------------------------------

def leads_list():
    items = sorted(L.load(), key=L.sort_key)
    return {"items": items,
            "due": [{"id": o["id"], "late": late}
                    for o, late in L.due(items)],
            "summary": L.summary(items), "stages": list(L.STAGES),
            "open": list(L.OPEN), "sources": list(L.SOURCES),
            "lost_reasons": list(L.LOST_REASONS)}


def lead_save(item):
    if not isinstance(item, dict):
        raise ValueError("item must be an object")
    return {"item": _err(L.save, item)}


def lead_remove(id):                                         # noqa: A002
    L.remove(str(id))
    return {"removed": str(id)}


def lead_stage(id, stage, lost_reason=""):                   # noqa: A002
    return {"item": _err(L.set_stage, str(id), stage, lost_reason)}


def lead_note(id, what):                                     # noqa: A002
    return {"item": _err(L.note, str(id), what)}


def lead_done(id, what=""):                                  # noqa: A002
    return {"item": _err(L.done_follow_up, str(id), what)}


def lead_email(id, me=""):                                   # noqa: A002
    o = _err(L.get, str(id))
    subject, body, link = L.follow_up_email(o, _company(), me)
    return {"subject": subject, "body": body, "link": link,
            "to": o["email"]}


def leads_csv():
    return {"text": L.to_csv()}


def leads_import(text):
    return _err(L.from_csv, text)


# ---- packets ---------------------------------------------------------------

def _row(p):
    return {"id": p["id"], "project": p["project"], "client": p["client"],
            "made": p["made"], "lead": p["lead"], "waiting": H.waiting(p),
            "totals": H.totals(p), "replies": len(p["replies"])}


def packets_list():
    return {"items": [_row(p) for p in H.load()]}


def _thumbs(p):
    """Small copies of the packet's photos for the editor (data URLs)."""
    import fitz
    names = {o["photo"] for s in p["selections"] for o in s["options"]
             if o["photo"]}
    names |= {n for u in p["updates"] for n in u["photos"]}
    out = {}
    for n in names:
        fp = H.photo_path(n)
        if not fp:
            continue
        try:
            pix = fitz.Pixmap(fp)
            while max(pix.width, pix.height) > 320:
                pix.shrink(1)
            out[n] = "data:image/jpeg;base64," + base64.b64encode(
                pix.tobytes("jpeg", jpg_quality=70)).decode()
        except Exception:                                 # noqa: BLE001
            pass
    return out


def _full(p):
    return {"packet": p, "thumbs": _thumbs(p), "totals": H.totals(p),
            "waiting": H.waiting(p), "file": H.file_name(p),
            "co_status": list(H.CO_STATUS),
            "schedule_status": list(H.SCHEDULE_STATUS),
            "pay_status": list(H.PAY_STATUS)}


def packet_get(id):                                          # noqa: A002
    return _full(_err(H.get, str(id)))


def packet_new(lead=""):
    if lead:
        p = H.from_lead(_err(L.get, str(lead)))
    else:
        p = H.new()
    return _full(p)


def packet_save(packet):
    if not isinstance(packet, dict):
        raise ValueError("packet must be an object")
    p = _err(H.save, packet)
    if p["lead"]:
        try:
            if L.get(p["lead"])["packet"] != p["id"]:
                L.link_packet(p["lead"], p["id"])
        except L.LeadError:
            pass
    return _full(p)


def packet_remove(id):                                       # noqa: A002
    H.remove(str(id))
    return {"removed": str(id)}


def packet_photo(path):
    name = _err(H.store_photo, str(path))
    return {"photo": name, "thumb": _thumbs({"selections": [], "updates": [
        {"photos": [name]}]}).get(name, "")}


def packet_make(id, out):                                    # noqa: A002
    r = _err(H.make, str(id), str(out), _company())
    r["file"] = H.file_name(H.get(str(id)))
    return r


def packet_reply(path):
    with open(str(path), "rb") as f:
        raw = f.read()
    r = _err(H.apply_reply, raw)
    return {"applied": r["applied"], "skipped": r["skipped"],
            "questions": r["questions"], "from": r["from"],
            "seal_ok": r["seal_ok"], "id": r["packet"]["id"],
            "project": r["packet"]["project"]}


def packet_pdf(id, out):                                     # noqa: A002
    _err(H.decisions_pdf, str(id), str(out), _company())
    p = H.get(str(id))
    return {"file": (H.file_name(p).replace(" - Homeowner Packet.html",
                                            " - Homeowner Decisions.pdf"))}


def company_get():
    c = _company()
    return {"company": {k: c.get(k, "") for k in ("name", "email", "phone",
                                                    "address", "license")}}


def company_set(company):
    from . import proposal
    if not isinstance(company, dict):
        raise ValueError("company must be an object")
    c = proposal.company()
    for k in ("name", "email", "phone", "address", "license"):
        if k in company:
            c[k] = " ".join(str(company[k] or "").split())[:300]
    proposal.save_company(c)
    return company_get()


CALLS = {n: globals()[n] for n in (
    "leads_list", "lead_save", "lead_remove", "lead_stage", "lead_note",
    "lead_done", "lead_email", "leads_csv", "leads_import", "packets_list",
    "packet_get", "packet_new", "packet_save", "packet_remove",
    "packet_photo", "packet_make", "packet_reply", "packet_pdf",
    "company_get", "company_set")}
