"""Field pins and Site Walk on the web (web-field.js): punch items with
photos and voice notes dropped on the plan, and 360 photos tied to spots
on the plan - the desktop's own app/qa.py, app/fieldpins.py and
app/sitewalk.py, run in the browser. Photos and voice notes come in as
files the page wrote (paths), and go back out the same way.
"""
import os

from . import fieldpins, qa, sitewalk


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
                 ids=None):
    """The sub's punch packet (app/punchpacket.py): one HTML file they
    open in any browser, no account."""
    from . import punchpacket
    doc = _open(path)
    try:
        got = punchpacket.make(doc, out, assignee=assignee, gc=gc,
                               gc_email=gc_email, project=project, ids=ids)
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


CALLS = {"punch_pin": punch_pin, "punch_export": punch_export, "punch_list": punch_list,
         "punch_media": punch_media, "punch_add_media": punch_add_media,
         "punch_status": punch_status, "punch_edit": punch_edit,
         "punch_remove_media": punch_remove_media,
         "punch_packet": punch_packet, "punch_reply": punch_reply,
         "walk_add": walk_add, "walk_list": walk_list,
         "walk_update": walk_update, "walk_remove": walk_remove,
         "walk_report": walk_report}
