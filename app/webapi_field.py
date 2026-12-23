"""Field pins and Site Walk on the web (web-field.js): punch items with
photos and voice notes dropped on the plan, and 360 photos tied to spots
on the plan, and daily logs kept in the PDF (Dec 22) - the desktop's own
app/qa.py, app/fieldpins.py, app/sitewalk.py and app/fielddaily.py, run
in the browser. Photos and voice notes come in as
files the page wrote (paths), and go back out the same way.
"""
import os

from . import fielddaily, fieldpins, qa, sitewalk


def _open(path):
    from .webapi import _raw
    return _raw(path)


def _save(doc, out):
    from .webapi import _save as save
    return save(doc, out)


def _read(p):
    if not p or not os.path.isfile(str(p)):
        raise ValueError("A photo or voice note went missing - add it again.")
    with open(p, "rb") as f:
        return f.read()


def _pdf_pt(doc, pno, x, y):
    """PDF.js's point (PDF space, origin bottom left) -> the unrotated
    page point the desktop's code takes."""
    import fitz
    return fitz.Point(float(x), float(y)) * doc[pno].transformation_matrix


def _names(doc):
    return qa._sheet_names(doc)


def punch_pin(path, out, page, x, y, fields=None, photos=None, voice=None):
    """New Punch Item Here: the item, its pin, photos and voice notes."""
    doc = _open(path)
    try:
        pno = int(page)
        if not 0 <= pno < doc.page_count:
            raise ValueError("No such page.")
        pt = _pdf_pt(doc, pno, x, y)
        ph = [{"data": _read(p.get("file")), "name": p.get("name")}
              for p in photos or []]
        vo = [{"data": _read(v.get("file")), "mime": v.get("mime"),
               "secs": v.get("secs"), "text": v.get("text")}
              for v in voice or []]
        it = fieldpins.punch_here(doc, pno, (pt.x, pt.y), fields or {},
                                  ph, vo)
        return dict(fieldpins.item_out(doc, it, _names(doc)),
                    **_save(doc, out))
    finally:
        doc.close()


def punch_list(path):
    doc = _open(path)
    try:
        names = _names(doc)
        return {"items": [fieldpins.item_out(doc, p, names)
                          for p in qa.read(doc)["punch"]],
                "summary": qa.summary(doc)}
    finally:
        doc.close()


def punch_media(path, sha, out):
    """One photo or voice note, written to `out` for the page to read."""
    doc = _open(path)
    try:
        data = fieldpins.get_media(doc, sha)
    finally:
        doc.close()
    with open(out, "wb") as f:
        f.write(data)
    return {"out": out, "bytes": len(data)}


def punch_add_media(path, out, pid, photos=None, voice=None):
    doc = _open(path)
    try:
        for p in photos or []:
            fieldpins.attach_photo(doc, pid, _read(p.get("file")),
                                   p.get("name"))
        for v in voice or []:
            fieldpins.attach_voice(doc, pid, _read(v.get("file")),
                                   v.get("mime"), v.get("secs"),
                                   v.get("text"))
        return dict(fieldpins.item_out(doc, qa.get_punch(doc, pid),
                                       _names(doc)), **_save(doc, out))
    finally:
        doc.close()


def punch_status(path, out, pid, status, note=""):
    doc = _open(path)
    try:
        qa.set_status(doc, pid, status, note)
        return dict(fieldpins.item_out(doc, qa.get_punch(doc, pid),
                                       _names(doc)), **_save(doc, out))
    finally:
        doc.close()


def punch_edit(path, out, pid, fields=None):
    doc = _open(path)
    try:
        qa.update_punch(doc, pid, **{k: v for k, v in (fields or {}).items()
                                     if k in ("description", "location",
                                              "trade", "assignee", "due",
                                              "priority")})
        return dict(fieldpins.item_out(doc, qa.get_punch(doc, pid),
                                       _names(doc)), **_save(doc, out))
    finally:
        doc.close()


def punch_remove_media(path, out, pid, sha):
    doc = _open(path)
    try:
        fieldpins.remove_media(doc, pid, sha)
        return dict(fieldpins.item_out(doc, qa.get_punch(doc, pid),
                                       _names(doc)), **_save(doc, out))
    finally:
        doc.close()


def punch_packet(path, out, assignee="", gc="", gc_email="", project="",
                 ids=None, lang="en"):
    """The sub's punch packet (app/punchpacket.py): one HTML file they
    open in any browser, no account. lang: en or es (Dec 21)."""
    from . import punchpacket
    doc = _open(path)
    try:
        got = punchpacket.make(doc, out, assignee=assignee, gc=gc,
                               gc_email=gc_email, project=project, ids=ids,
                               lang=lang)
        tmp = out + ".job.pdf"
        saved = _save(doc, tmp)
        return dict(got, job=tmp, job_bytes=saved["bytes"])
    finally:
        doc.close()


def punch_reply(path, out, reply):
    """A sub's reply file (read on the page) taken into the punch list."""
    from . import punchpacket
    doc = _open(path)
    try:
        got = punchpacket.take_reply(doc, _read(reply))
        return dict(got, **_save(doc, out))
    finally:
        doc.close()


# ---- Site Walk ----------------------------------------------------------------

def walk_add(path, out, page, x, y, file, name="", caption="", walk=""):
    doc = _open(path)
    try:
        pno = int(page)
        if not 0 <= pno < doc.page_count:
            raise ValueError("No such page.")
        pt = _pdf_pt(doc, pno, x, y)
        s = sitewalk.add(doc, pno, (pt.x, pt.y), _read(file), name=name,
                         caption=caption, walk=walk or None)
        return dict(sitewalk.shot_out(s, _names(doc)), **_save(doc, out))
    finally:
        doc.close()


def walk_list(path):
    doc = _open(path)
    try:
        names = _names(doc)
        out = []
        for sp in sitewalk.spots(doc):
            out.append({"spot": sp["spot"], "page": sp["page"],
                        "sheet": names.get(sp["page"], ""),
                        "shots": [sitewalk.shot_out(s, names)
                                  for s in sp["shots"]]})
        return {"spots": out, "walks": sitewalk.walks(doc)}
    finally:
        doc.close()


def walk_update(path, out, sid, caption=None, walk=None):
    doc = _open(path)
    try:
        s = sitewalk.update(doc, sid, caption=caption, walk=walk)
        return dict(sitewalk.shot_out(s, _names(doc)), **_save(doc, out))
    finally:
        doc.close()


def walk_remove(path, out, sid):
    doc = _open(path)
    try:
        sitewalk.remove(doc, sid)
        return _save(doc, out)
    finally:
        doc.close()


def walk_report(path, out, project=""):
    doc = _open(path)
    try:
        sitewalk.report_pdf(doc, out, project)
        return {"out": out, "bytes": os.path.getsize(out)}
    finally:
        doc.close()


def punch_export(path, out, kind="pdf", project=""):
    """The punch list as a PDF report or an Excel workbook, the same as the
    desktop's Project > Punch List > PDF / Excel (chief's buyer test,
    Dec 16)."""
    doc = _open(path)
    try:
        if kind == "xlsx":
            qa.punch_xlsx(doc, out)
        else:
            qa.punch_pdf(doc, out, project=project or "")
        return {"out": out, "bytes": os.path.getsize(out),
                "items": len(qa.read(doc)["punch"])}
    finally:
        doc.close()


# ---- Daily Log (Dec 22) -----------------------------------------------------------

def daily_list(path):
    """Every day in the PDF, newest first, and the crews and equipment
    already used (for the form to offer)."""
    doc = _open(path)
    try:
        return {"days": [fielddaily.day_out(d) for d in fielddaily.days(doc)],
                "known": fielddaily.known(doc)}
    finally:
        doc.close()


def daily_save(path, out, fields=None, did=None, photos=None, voice=None):
    """A new day (no did) or changes to one, with any new photos and voice
    notes, saved into the PDF."""
    doc = _open(path)
    try:
        d = fielddaily.save_day(doc, fields or {}, did or None)
        for p in photos or []:
            fielddaily.add_photo(doc, d["id"], _read(p.get("file")),
                                 p.get("name"), p.get("caption"))
        for v in voice or []:
            fielddaily.add_voice(doc, d["id"], _read(v.get("file")),
                                 v.get("mime"), v.get("secs"), v.get("text"))
        return dict(fielddaily.day_out(fielddaily.get(doc, d["id"])),
                    **_save(doc, out))
    finally:
        doc.close()


def daily_status(path, out, did, status):
    doc = _open(path)
    try:
        d = fielddaily.set_status(doc, did, status)
        return dict(fielddaily.day_out(d), **_save(doc, out))
    finally:
        doc.close()


def daily_remove(path, out, did):
    doc = _open(path)
    try:
        fielddaily.remove_day(doc, did)
        return _save(doc, out)
    finally:
        doc.close()


def daily_remove_media(path, out, did, sha):
    doc = _open(path)
    try:
        fielddaily.remove_media(doc, did, sha)
        return dict(fielddaily.day_out(fielddaily.get(doc, did)),
                    **_save(doc, out))
    finally:
        doc.close()


def daily_draft(path, notes, date="", did=None):
    """Draft from Notes: the field notes sorted into the day's parts, added
    to what the day already says (nothing saved until Save)."""
    got = fielddaily.draft(notes, date or None)
    day = {}
    if did:
        doc = _open(path)
        try:
            day = fielddaily.get(doc, did)
        finally:
            doc.close()
    return {"fields": fielddaily.merge_draft(day, got) if day else got}


def daily_last_crew(path, before=""):
    doc = _open(path)
    try:
        return {"manpower": fielddaily.last_crew(doc, before or None)}
    finally:
        doc.close()


def daily_export(path, out, kind="pdf", ids=None, project=""):
    """The daily logs as a PDF report (with photos) or an Excel workbook."""
    doc = _open(path)
    try:
        if kind == "xlsx":
            fielddaily.report_xlsx(doc, out, ids)
        else:
            fielddaily.report_pdf(doc, out, ids, project or "")
        return {"out": out, "bytes": os.path.getsize(out),
                "days": len(ids) if ids else len(fielddaily.read(doc)["days"])}
    finally:
        doc.close()


def field_merge(path, out, other):
    """Merge Another Copy (Dec 22): the punch items, daily logs, photos and
    voice notes of another copy of this job PDF brought into this one,
    item by item, nothing overwritten (app/fieldmerge.py)."""
    import fitz
    from . import fieldmerge
    doc = _open(path)
    try:
        try:
            oth = fitz.open(stream=_read(other), filetype="pdf")
        except Exception:                                 # noqa: BLE001
            raise ValueError("That file isn't a PDF QuantiSheet can read.")
        try:
            if oth.needs_pass:
                raise ValueError("That copy has a password: open it, take "
                                 "the password off, and try again.")
            rep = fieldmerge.merge(doc, oth)
        finally:
            oth.close()
        return dict(rep, summary=fieldmerge.summary(rep), **_save(doc, out))
    finally:
        doc.close()


# ---- Three-phase inspections (Dec 22) ---------------------------------------------

def _insp_out(i):
    return dict(i, phase_label=qa.PHASE_LABEL.get(i.get("phase"), i.get("phase")),
                answered=sum(1 for x in i.get("items", []) if x.get("result")),
                fails=sum(1 for x in i.get("items", []) if x.get("result") == "fail"))


def insp_list(path):
    """The job's inspections (newest first), and the checklists a new one
    starts from (the built-in ones or the desktop's own)."""
    doc = _open(path)
    try:
        items = [_insp_out(i) for i in qa.inspections(doc)]
        return {"items": items[::-1], "templates": qa.templates(),
                "phases": [[k, qa.PHASE_LABEL[k]] for k in qa.PHASES],
                "results": list(qa.RESULTS)}
    finally:
        doc.close()


def insp_new(path, out, phase, feature, area="", trade="", spec="",
             attendees="", inspector="", date="", checks=None):
    """A new inspection of one definable feature of work."""
    doc = _open(path)
    try:
        iid = qa.new_inspection(doc, phase, feature, area=area, trade=trade,
                                date=date or None, inspector=inspector,
                                checks=checks, spec=spec, attendees=attendees)
        if not str(inspector or "").strip():
            # the browser has no user name: left blank, not a made-up one
            data = qa.read(doc)
            qa._insp(data, iid)["inspector"] = ""
            qa.write(doc, data)
        return dict(_insp_out(qa.get_inspection(doc, iid)), **_save(doc, out))
    finally:
        doc.close()


def insp_save(path, out, iid, answers=None, notes=None, close=False,
              due="", page=None):
    """The checks' results and notes as the form has them; with close,
    the inspection is closed and its failed checks become punch items."""
    doc = _open(path)
    try:
        i = qa.get_inspection(doc, iid)
        if i["status"] == "open":
            for n, a in enumerate(answers or []):
                if n >= len(i["items"]) or not isinstance(a, dict):
                    continue
                qa.answer(doc, iid, n, a.get("result") or "",
                          a.get("note") if a.get("note") is not None else None)
            if notes is not None:
                data = qa.read(doc)
                qa._insp(data, iid)["notes"] = str(notes)
                qa.write(doc, data)
            if close:
                pg = int(page) if page not in (None, "") else None
                qa.close_inspection(doc, iid, notes=notes or "", page=pg,
                                    due=due or "")
        return dict(_insp_out(qa.get_inspection(doc, iid)), **_save(doc, out))
    finally:
        doc.close()


def insp_next(path, out, iid):
    """The following phase for the same feature of work."""
    doc = _open(path)
    try:
        nid = qa.next_phase(doc, iid)
        return dict(_insp_out(qa.get_inspection(doc, nid)), **_save(doc, out))
    finally:
        doc.close()


def insp_pdf(path, out, iid, project=""):
    """The inspection as a signed-off form (the desktop's Print)."""
    doc = _open(path)
    try:
        qa.inspection_pdf(doc, iid, out, project=project or "")
        return {"out": out, "bytes": os.path.getsize(out)}
    finally:
        doc.close()


CALLS = {"punch_pin": punch_pin, "punch_export": punch_export, "punch_list": punch_list,
         "punch_media": punch_media, "punch_add_media": punch_add_media,
         "punch_status": punch_status, "punch_edit": punch_edit,
         "punch_remove_media": punch_remove_media,
         "punch_packet": punch_packet, "punch_reply": punch_reply,
         "walk_add": walk_add, "walk_list": walk_list,
         "walk_update": walk_update, "walk_remove": walk_remove,
         "walk_report": walk_report,
         "daily_list": daily_list, "daily_save": daily_save,
         "daily_status": daily_status, "daily_remove": daily_remove,
         "daily_remove_media": daily_remove_media, "daily_draft": daily_draft,
         "daily_last_crew": daily_last_crew, "daily_export": daily_export,
         "field_merge": field_merge,
         "insp_list": insp_list, "insp_new": insp_new, "insp_save": insp_save,
         "insp_next": insp_next, "insp_pdf": insp_pdf}
