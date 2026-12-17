"""RFI and submittal log, kept inside the PDF (quantisheet_log.json), so it
travels with the drawings and with QuantiSheet's other job data.

Each item: number (RFI-001 / SUB-001), kind, title, question, answer, spec
section, sheet, page and linked markup, assigned to, ball in court,
status, dates sent / due / returned, cost and schedule impact, notes.
"""
import datetime
import json
import logging
import uuid

import fitz
from . import safecell
from . import embfiles

log = logging.getLogger(__name__)

FILE = "quantisheet_log.json"
KINDS = {"RFI": "RFI", "Submittal": "SUB"}
STATUSES = {
    "RFI": ["Draft", "Open", "Answered", "Closed"],
    "Submittal": ["Open", "Approved", "Approved as Noted",
                  "Revise & Resubmit", "Rejected", "Closed"],
}
CLOSED = {"Answered", "Closed", "Approved", "Approved as Noted", "Rejected"}
FIELDS = ("number", "kind", "title", "question", "answer", "spec", "sheet",
          "page", "markup", "assigned", "ball_in_court", "status", "sent",
          "due", "returned", "cost_impact", "schedule_impact", "notes",
          "created", "source", "pc_id", "pc_no", "pc_sync",
          # Dec 12: posted to Team Chat when it was pinned (the web)
          "chat")
COLUMNS = [("number", "No."), ("kind", "Type"), ("title", "Title"),
           ("sheet", "Sheet"), ("spec", "Spec"), ("assigned", "Assigned To"),
           ("ball_in_court", "Ball in Court"), ("status", "Status"),
           ("sent", "Sent"), ("due", "Due"), ("returned", "Returned"),
           ("cost_impact", "Cost Impact"),
           ("schedule_impact", "Schedule Impact")]


def read(doc):
    try:
        if FILE in doc.embfile_names():
            d = json.loads(doc.embfile_get(FILE).decode("utf-8"))
            if isinstance(d, dict):
                d.setdefault("items", [])
                d.setdefault("next", {})
                return d
    except Exception:
        log.warning("could not read the RFI log", exc_info=True)
    return {"items": [], "next": {}}


def write(doc, data):
    raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
    embfiles.put(doc, FILE, raw, "QuantiSheet RFI and submittal log")


def items(doc):
    return read(doc)["items"]


def get(doc, item_id):
    for it in items(doc):
        if it.get("id") == item_id:
            return it
    return None


def _today():
    return datetime.date.today().isoformat()


def _clean(fields):
    out = {}
    for k in FIELDS:
        if k in fields:
            v = fields[k]
            if k == "page":
                try:
                    v = int(v) if v not in (None, "") else None
                except (TypeError, ValueError):
                    v = None
            elif k in ("markup", "pc_sync"):
                v = v if isinstance(v, dict) else None
            else:
                # long questions/answers were cut at 4000 characters
                # without a word (nit); keep up to 50,000, log any cut
                cap = 50000 if k in ("question", "answer") else 4000
                v = "" if v is None else str(v)
                if len(v) > cap:
                    log.warning("RFI %s cut to %d characters", k, cap)
                    v = v[:cap]
            out[k] = v
    return out


def add(doc, kind="RFI", **fields):
    """A new numbered item. Returns it."""
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {list(KINDS)}")
    d = read(doc)
    n = int(d["next"].get(kind) or 0) + 1
    used = {it.get("number") for it in d["items"]}
    while f"{KINDS[kind]}-{n:03d}" in used:
        n += 1
    d["next"][kind] = n
    it = {k: "" for k in FIELDS}
    it.update({"id": uuid.uuid4().hex, "kind": kind, "page": None,
               "markup": None, "number": f"{KINDS[kind]}-{n:03d}",
               "status": STATUSES[kind][0] if kind == "Submittal"
               else "Open", "created": _today()})
    it.update(_clean(fields))
    it["kind"] = kind
    d["items"].append(it)
    write(doc, d)
    tag_markup(doc, it)
    return it


def update(doc, item_id, **fields):
    d = read(doc)
    for it in d["items"]:
        if it.get("id") == item_id:
            before = (it.get("page"), it.get("markup"))
            it.update(_clean(fields))
            write(doc, d)
            if before != (it.get("page"), it.get("markup")):
                tag_markup(doc, dict(it, page=before[0], markup=before[1]),
                           remove=True)         # linked somewhere else now
            tag_markup(doc, it)
            return it
    return None


def delete(doc, item_id):
    d = read(doc)
    gone = [it for it in d["items"] if it.get("id") == item_id]
    keep = [it for it in d["items"] if it.get("id") != item_id]
    if len(keep) == len(d["items"]):
        return False
    d["items"] = keep
    write(doc, d)
    for it in gone:
        tag_markup(doc, it, remove=True)
    return True


# ---- the markup shows its item's number and status ---------------------------
# (plan item 18, step 4) The markup an RFI or submittal was raised from
# carries "[RFI-003 · Open]" as the first line of its comment, kept in step
# whenever the item is added, changed or deleted, so the Markups List and
# the note on the drawing say where the question stands.
import re                                                   # noqa: E402

TAG = re.compile(r"^\[(?:RFI|SUB)-\d+ · [^\]\n]*\]\n?")


def tag_of_item(it):
    return f"[{it.get('number')} · {it.get('status') or 'Open'}]"


def tag_markup(doc, it, remove=False):
    """Write (or take off) the item's tag on its linked markup. Returns
    True when the markup's comment changed. Never raises: a markup that
    was deleted since just has nothing to tag."""
    ref, pno = it.get("markup"), it.get("page")
    if not isinstance(ref, dict) or not isinstance(pno, int):
        return False
    try:
        from . import annotate
        if not 0 <= pno < doc.page_count:
            return False
        page = doc[pno]                 # kept: the markup lives on it
        found = annotate.find_annots(page, ref)
        if not found:
            return False
        a = found[0]
        info = a.info or {}
        old = info.get("content") or ""
        m = TAG.match(old)
        if m and it.get("number") and \
                not m.group(0).startswith(f"[{it['number']} "):
            if remove:
                return False            # another item's tag: leave it
        body = TAG.sub("", old, count=1)
        new = body if remove else \
            tag_of_item(it) + ("\n" + body if body else "")
        if new == old:
            return False
        a.set_info(content=new)
        a.update()
        return True
    except Exception:                                     # noqa: BLE001
        log.warning("markup tag not written", exc_info=True)
        return False


def sync_markups(doc):
    """Bring every linked markup's tag up to date (for logs made before
    tags existed). Returns how many markups changed."""
    return sum(1 for it in items(doc) if tag_markup(doc, it))


# ---- New RFI Here drops a pin (Dec 12, chief's audit, Jon's yes) ----
# Right-click the drawing (long-press, or RFI Pin then a tap, on the web) >
# New RFI Here: a red RFI note pin goes where you clicked, the new RFI is
# linked to it (its sheet, page and the pin), the pin reads
# "[RFI-004 · Open]" and the question, and Go To in the RFI log comes
# back to it. Right-click the pin > Open RFI-004 opens the item.
PIN_SUBJECT = "RFI"
PIN_COLOR = (0.86, 0.12, 0.12)


def pin_text(fields):
    """What the pin says under its tag: the title, then the question."""
    title = str(fields.get("title") or "").strip()
    q = str(fields.get("question") or "").strip()
    if q and q != title:
        return f"{title}\n{q}" if title else q
    return title


def pin_payload(pt, text=""):
    """The add_note op payload for a pin at page point `pt` (x, y)."""
    return {"pt": [float(pt[0]), float(pt[1])], "text": str(text or ""),
            "color": list(PIN_COLOR), "subject": PIN_SUBJECT}


def is_pin(doc, annot):
    """True for a pin New RFI Here dropped."""
    try:
        kind = doc.xref_get_key(annot.xref, "PSKind")[1]
        return kind == "add_note" and \
            (annot.info or {}).get("subject") == PIN_SUBJECT
    except Exception:                                     # noqa: BLE001
        return False


def item_for_annot(doc, pno, annot):
    """The log item a markup is linked to (by its link, else by the
    "[RFI-004 · ...]" tag in its comment), or None."""
    from . import annotate
    ref = annotate.ref(annot)
    its = items(doc)
    for it in its:
        if it.get("page") == pno and it.get("markup") == ref:
            return it
    m = TAG.match((annot.info or {}).get("content") or "")
    if m:
        num = m.group(0)[1:].split(" ", 1)[0]
        for it in its:
            if it.get("number") == num and it.get("page") == pno:
                return it
    return None


def sheet_of(doc, pno):
    from . import sheets
    try:
        return sheets.label_for(doc[pno]) or f"Page {pno + 1}"
    except Exception:                                     # noqa: BLE001
        return f"Page {pno + 1}"


def add_pin(doc, pno, pt, **fields):
    """New RFI Here without a viewer (the web, scripts): drop the pin at
    page point `pt` on page `pno` and add its RFI, linked. Returns the
    item. (The desktop drops the pin through the viewer, so Undo and
    shared sessions see it, then calls add() with the pin's link.)"""
    from . import annotate
    if not 0 <= int(pno) < doc.page_count:
        raise ValueError("no such page")
    pno = int(pno)
    page = doc[pno]
    r = page.rect
    x = min(max(float(pt[0]), r.x0 + 2), r.x1 - 22)
    y = min(max(float(pt[1]), r.y0 + 2), r.y1 - 22)
    fields = {k: v for k, v in fields.items() if k in FIELDS}
    fields.setdefault("title", "Question")
    fields.setdefault("sheet", sheet_of(doc, pno))
    op = annotate.new_op("add_note", pno,
                         **pin_payload((x, y), pin_text(fields)))
    annotate.apply_op(doc, op, fresh=True)
    fields.update(page=pno, markup={"target": op["id"]})
    return add(doc, "RFI", **fields)


def is_open(it):
    return it.get("status") not in CLOSED


def days_open(it, today=None):
    try:
        start = datetime.date.fromisoformat(it.get("sent") or
                                            it.get("created"))
    except (TypeError, ValueError):
        return None
    end = today or datetime.date.today()
    if not is_open(it) and it.get("returned"):
        try:
            end = datetime.date.fromisoformat(it["returned"])
        except ValueError:
            pass
    return (end - start).days


def is_overdue(it, today=None):
    if not is_open(it) or not it.get("due"):
        return False
    try:
        due = datetime.date.fromisoformat(it["due"])
    except ValueError:
        return False
    return due < (today or datetime.date.today())


def from_markup(doc, pno, annot):
    """Fields for an RFI raised from a markup on page `pno`."""
    from . import annotate, sheets
    info = annot.info or {}
    text = TAG.sub("", info.get("content") or "", count=1).strip()
    subj = info.get("subject") or ""
    if subj.startswith(annotate.TAKEOFF + ":"):
        subj = (subj.split(":", 5) + [""] * 6)[4]
    try:
        sheet = sheets.label_for(doc[pno])
    except Exception:
        sheet = ""
    title = (text.splitlines()[0] if text else subj or "Question")[:120]
    return {"title": title, "question": text, "sheet": sheet or
            f"Page {pno + 1}", "page": pno, "markup": annotate.ref(annot)}


# ---- exports -----------------------------------------------------------------

def _row(it, today=None):
    out = [it.get(k, "") or "" for k, _ in COLUMNS]
    d = days_open(it, today)
    out.append("" if d is None else str(d))
    out.append("Overdue" if is_overdue(it, today) else "")
    return out


def headers():
    return [h for _, h in COLUMNS] + ["Days Open", "Overdue"]


def export_csv(doc, path):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = safecell.writer(f)
        w.writerow(headers() + ["Question", "Answer", "Notes"])
        for it in items(doc):
            w.writerow(_row(it) + [it.get("question", ""),
                                   it.get("answer", ""), it.get("notes", "")])
    return path


def export_xlsx(doc, path):
    from . import pdfcore
    rows = [headers() + ["Question", "Answer", "Notes"]]
    for it in items(doc):
        rows.append(_row(it) + [it.get("question", ""), it.get("answer", ""),
                                it.get("notes", "")])
    pdfcore.write_xlsx(path, [("RFI & Submittal Log", rows)])
    return path


def export_pdf(doc, path, title="RFI & Submittal Log", project=""):
    from .forms import flow_text, write_box
    """A printable log: landscape tabloid table, then each item's
    question and answer."""
    out = fitz.open()
    W, H = 1224, 792                           # 17 x 11 in
    cols = [("No.", 70), ("Type", 60), ("Title", 260), ("Sheet", 150),
            ("Assigned", 110), ("Status", 100), ("Sent", 70), ("Due", 70),
            ("Returned", 70), ("Days", 40), ("Cost/Sched.", 120)]
    rows = []
    for it in items(doc):
        d = days_open(it)
        impact = " / ".join(x for x in (it.get("cost_impact"),
                                         it.get("schedule_impact")) if x)
        rows.append(([it.get("number", ""), it.get("kind", ""),
                      it.get("title", ""), it.get("sheet", ""),
                      it.get("assigned", ""), it.get("status", ""),
                      it.get("sent", ""), it.get("due", ""),
                      it.get("returned", ""), "" if d is None else str(d),
                      impact], is_overdue(it)))
    y, page = 0, None

    def new_page():
        p = out.new_page(width=W, height=H)
        p.insert_text((36, 44), title, fontsize=16, fontname="hebo")
        sub = f"{project}   " if project else ""
        p.insert_text((36, 62), f"{sub}Printed {_today()}   "
                      f"{len(rows)} item(s)", fontsize=9)
        x = 36
        for name, w in cols:
            p.draw_rect(fitz.Rect(x, 74, x + w, 90), color=(0, 0, 0),
                        fill=(0.85, 0.88, 0.95), width=0.5)
            write_box(p, (x + 3, 77, x + w - 2, 90), name, 8, True)
            x += w
        return p, 90
    page, y = new_page()
    for vals, overdue in rows:
        if y + 16 > H - 36:
            page, y = new_page()
        x = 36
        for (name, w), v in zip(cols, vals):
            page.draw_rect(fitz.Rect(x, y, x + w, y + 16), color=(0.6,) * 3,
                           fill=(1, 0.9, 0.9) if overdue else None, width=0.3)
            write_box(page, (x + 3, y + 3, x + w - 2, y + 16), str(v)[:60],
                      7.5)
            x += w
        y += 16
    # details
    for it in items(doc):
        if not (it.get("question") or it.get("answer")):
            continue
        if y + 120 > H - 36:
            page, y = out.new_page(width=W, height=H), 36
        y += 18
        page.insert_text((36, y), f"{it.get('number')}  {it.get('title')}",
                         fontsize=10, fontname="hebo")
        for label, key in (("Question", "question"), ("Answer", "answer")):
            text = it.get(key) or ""
            if not text:
                continue
            y += 6
            # the whole text, over as many pages as it needs (3b C11)
            page, y = flow_text(page, 36, W - 36, y, f"{label}: {text}",
                                8.5, lambda: (out.new_page(width=W,
                                                           height=H), 36),
                                H - 36)
    out.save(path)
    out.close()
    return path
