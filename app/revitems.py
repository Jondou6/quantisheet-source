"""Revision changes as named items (Dec 29, gap 18 of the auto takeoff
gap list).

Compare Revisions finds the areas where two issues of a sheet differ
(overlay.changes). This names each area from the words on both issues:

    1  Dimension: 12'-0" -> 14'-6"
    2  Note added: "PROVIDE BLOCKING AT GRAB BARS"
    3  Tag removed: D-104
    4  Linework added

* items(): one item per change area, numbered per sheet, with its old and
  new value. Words are read from both issues (the older one moved onto the
  newer through the comparison's line-up); words on one side only are the
  change. An area with no changed words is linework: added, removed or
  changed by how many drawn paths each side has there.
* item_ops(): numbered clouds with a number tag and the item in the
  cloud's note, and a "Revision changes" summary box beside the sheet
  listing the numbers, so a cloud on the sheet and its line in the summary
  say the same thing (the Changes List in the Compare window goes to each
  one).
* architect_clouds() / not_clouded(): the revision clouds the architect
  drew on the newer issue, and the changes that sit under none of them.
* listed_sheets() / missing(): the sheet numbers a change list (the
  addendum narrative or the revision schedule) names, and the changes on
  sheets it doesn't name. Together they are "changes missing from the
  change list".

Pure PyMuPDF; the desktop (overlay_ui.py) and the web build
(webapi_pdf.compare_overlay, through Pyodide) run the same code.
"""
import re

import fitz

from . import overlay
from .dmoney import c2 as _c2

CHANGE_RGB = (0.85, 0.1, 0.6)
SUMMARY_TITLE = "Revision changes"
NUMBER_RGB = (0.85, 0.1, 0.6)
ARROW = "\u2192"

_DIM = re.compile(r"(\d+\s*'\s*-?\s*\d*(\s*\d+/\d+)?\s*\"?)|"
                  r"(\d+(\.\d+)?\s*(mm|m|cm)\b)|(\d+\s*\d*/\d+\s*\")|"
                  r"(\d+\s*\")", re.I)
_LEVEL = re.compile(r"^(EL\.?|ELEV\.?|INV\.?|IE|FFE|FF|TOC|TOW|BOF|T\.?O\.?)"
                    r"|^[+\-\u00b1]?\d{1,4}\.\d{1,3}'?$", re.I)
_TAG = re.compile(r"^[A-Z]{0,4}[-.]?\d{1,4}[A-Z]?$")
_SHEET = re.compile(r"\b([A-Z]{1,3}[-.]?\d{1,3}(?:\.\d{1,2})?[A-Z]?)\b")


# ---- naming the change areas ------------------------------------------------

def _words_in(page, rect, m=None):
    """The words whose box meets `rect` (in the newer page's points), in
    reading order. `m` = the line-up when `page` is the older issue."""
    out = []
    try:
        words = page.get_text("words")
    except Exception:                                     # noqa: BLE001
        return out
    for w in words:
        r = fitz.Rect(w[:4])
        if m is not None and not overlay.is_identity(m):
            r = fitz.Rect(overlay.map_rect(r, m))
        if r.intersects(rect):
            out.append((round(r.y0 / 4), r.x0, w[4]))
    out.sort()
    return [w for _y, _x, w in out]


def _line_box(page, rect, m=None):
    """The box round the whole text lines that `rect` touches (newer page's
    points), or an empty rect: a change found over part of a note ("CEDAR
    DECKING" -> "COMPOSITE DECKING" differs only where the words don't
    line up) is read over the whole line (Dec 30)."""
    out = fitz.Rect()
    try:
        words = page.get_text("words")
    except Exception:                                     # noqa: BLE001
        return out
    moved = m is not None and not overlay.is_identity(m)
    boxes = []
    for w in words:
        r = fitz.Rect(w[:4])
        if moved:
            r = fitz.Rect(overlay.map_rect(r, m))
        boxes.append((r, (w[5], w[6])))
    lines = {key for r, key in boxes if r.intersects(rect)}
    for r, key in boxes:
        if key in lines:
            out |= r
    return out


def _paths_in(page, rect, m=None):
    """How many drawn pieces (lines, curves, boxes) sit in `rect` (newer
    page's points): a CAD export often draws a whole sheet as one path, so
    its pieces are counted, not its paths."""
    n = 0
    try:
        drawings = page.get_drawings()
    except Exception:                                     # noqa: BLE001
        return 0
    moved = m is not None and not overlay.is_identity(m)
    for d in drawings:
        r = fitz.Rect(d.get("rect") or (0, 0, 0, 0))
        if moved:
            r = fitz.Rect(overlay.map_rect(r, m))
        if not r.intersects(rect):
            continue
        for x in d.get("items") or []:
            pts = [v for v in x[1:] if isinstance(v, fitz.Point)]
            if x[0] in ("re", "qu"):
                b = fitz.Rect(x[1]) if x[0] == "re" else fitz.Quad(x[1]).rect
                pts = [b.tl, b.br]
            if not pts:
                continue
            b = fitz.Rect(pts[0], pts[0])
            for q in pts[1:]:
                b |= q
            if moved:
                b = fitz.Rect(overlay.map_rect(b, m))
            b = fitz.Rect(b.x0 - 0.5, b.y0 - 0.5, b.x1 + 0.5, b.y1 + 0.5)
            if b.intersects(rect):
                n += 1
    return n


def _only(a, b):
    """The words of `a` that `b` hasn't (as a multiset), in a's order."""
    left = list(b)
    out = []
    for w in a:
        if w in left:
            left.remove(w)
        else:
            out.append(w)
    return out


def what_kind(text):
    """Dimension, Level, Tag or Note, from the words of a change."""
    t = (text or "").strip()
    if not t:
        return "Linework"
    if _LEVEL.search(t):
        return "Level"
    if _DIM.fullmatch(t) or (len(t) <= 14 and _DIM.search(t) and
                             not re.search(r"[A-Za-z]{3,}", t)):
        return "Dimension"
    if _TAG.match(t.upper()) and len(t) <= 8:
        return "Tag"
    return "Note"


def _short(text, most=60):
    text = " ".join((text or "").split())
    return text if len(text) <= most else text[:most - 1] + "\u2026"


def name_of(item):
    """'Dimension: 12'-0" -> 14'-6"', 'Note added: "..."', 'Linework added'."""
    kind, what = item["kind"], item["what"]
    old, new = _short(item.get("old")), _short(item.get("new"))
    if what == "Linework":
        return {"added": "Linework added", "removed": "Linework removed"}.get(
            kind, "Linework changed")
    q = (lambda s: f"\u201c{s}\u201d") if what == "Note" else (lambda s: s)
    if kind == "changed":
        return f"{what}: {q(old)} {ARROW} {q(new)}"
    if kind == "added":
        return f"{what} added: {q(new)}"
    return f"{what} removed: {q(old)}"


def items(old, new, results):
    """One named item per change area: [{"n", "sheet", "old_page",
    "new_page", "rect" (newer page's points), "kind" (changed / added /
    removed), "what" (Dimension, Level, Tag, Note, Linework), "old",
    "new", "name"}], numbered from 1 on each sheet, sheets in set order.
    `old` and `new` are the two documents compared, `results` what
    overlay.compare returned."""
    out = []
    for r in results or []:
        i, j = r.get("old"), r.get("new")
        if i is None or j is None:
            continue
        sheet = r.get("sheet") or f"Page {j + 1}"
        m = r.get("align") or overlay.IDENTITY
        op, np_ = old[i], new[j]
        for n, c in enumerate(r.get("changes") or [], 1):
            rect = fitz.Rect(c)
            look = fitz.Rect(rect.x0 - 2, rect.y0 - 2, rect.x1 + 2,
                             rect.y1 + 2)
            ow = _words_in(op, look, m)
            nw = _words_in(np_, look)
            gone, came = _only(ow, nw), _only(nw, ow)
            if not gone and not came and (ow or nw):
                wide = fitz.Rect(look) | _line_box(np_, look) | \
                    _line_box(op, look, m)
                ow, nw = _words_in(op, wide, m), _words_in(np_, wide)
                gone, came = _only(ow, nw), _only(nw, ow)
                if gone or came:
                    rect = rect | wide
            o_txt, n_txt = " ".join(gone), " ".join(came)
            if gone and came:
                kind = "changed"
            elif came:
                kind = "added"
            elif gone:
                kind = "removed"
            else:
                a, b = _paths_in(op, look, m), _paths_in(np_, look)
                kind = "added" if b > a else "removed" if a > b else \
                    "changed"
            what = what_kind(n_txt or o_txt)
            if what != "Linework" and kind == "changed" and \
                    what_kind(o_txt) != what:
                # "TYPE A" -> "12'-0"": call it by the newer reading
                what = what_kind(n_txt)
            it = {"n": n, "sheet": sheet, "old_page": i, "new_page": j,
                  "rect": [_c2(v) for v in rect], "kind": kind,
                  "what": what, "old": o_txt, "new": n_txt}
            it["name"] = name_of(it)
            out.append(it)
    return out


def line(it):
    """One line of the summary / Changes List: '3  Tag removed: D-104'."""
    return f"{it['n']}  {it['name']}"


# ---- marking them -------------------------------------------------------------

def _summary_rect(page, lines, size):
    """Where the summary box goes beside the sheet: the emptiest of the
    page's corners by how much ink the drawing has there (top right first,
    then top left, bottom left, bottom right: title blocks sit bottom
    right)."""
    w = max(fitz.get_text_length(s, fontsize=size) for s in lines) * 1.08 + 22
    w = min(w, page.rect.width * 0.45)
    h = (len(lines) + 0.3) * size * 1.25 + 8
    h = min(h, page.rect.height * 0.8)
    pad = 12
    R = page.rect
    spots = [fitz.Rect(R.x1 - pad - w, R.y0 + pad, R.x1 - pad, R.y0 + pad + h),
             fitz.Rect(R.x0 + pad, R.y0 + pad, R.x0 + pad + w, R.y0 + pad + h),
             fitz.Rect(R.x0 + pad, R.y1 - pad - h, R.x0 + pad + w, R.y1 - pad),
             fitz.Rect(R.x1 - pad - w, R.y1 - pad - h, R.x1 - pad, R.y1 - pad)]
    try:
        zoom = 24 / 72.0
        pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom),
                              colorspace=fitz.csGRAY, annots=True)
        data, pw, ph = pix.samples, pix.width, pix.height
    except Exception:                                     # noqa: BLE001
        return spots[0]

    def busy(s):
        r = fitz.Rect(s) * fitz.Matrix(zoom, zoom)
        x0, y0 = max(0, int(r.x0)), max(0, int(r.y0))
        x1, y1 = min(pw, int(r.x1) + 1), min(ph, int(r.y1) + 1)
        dark = 0
        for y in range(y0, y1):
            row = data[y * pw + x0:y * pw + x1]
            dark += sum(1 for v in row if v < 200)
        return dark

    scores = [busy(s) for s in spots]
    best = min(scores)
    # the first spot that is as empty as the emptiest (ties go top right)
    return spots[next(k for k, v in enumerate(scores) if v <= best * 1.5 + 10)]


def item_ops(page_items, pno, page, color=CHANGE_RGB, note_prefix="",
             summary=True):
    """(page, kind, payload) marks for one sheet's items on page `pno` of
    the document they are drawn on (`page`: that fitz page, for its size):
    a cloud per item with its number beside it and "n. name" as its note,
    and the summary box beside the sheet. Rects are the newer issue's; use
    on_older() first to draw on the older one."""
    marks = []
    if not page_items:
        return marks
    big = max(page.rect.width, page.rect.height)
    size = max(8.0, min(18.0, big / 140))
    pre = (note_prefix + " - ") if note_prefix else ""
    for it in page_items:
        r = fitz.Rect(it["rect"])
        marks.append((pno, "add_cloud", {
            "rect": list(r), "color": list(color),
            "subject": overlay.CHANGE_SUBJECT, "layer": overlay.CHANGE_LAYER,
            "note": f"{pre}{it['n']}. {it['name']} ({it['sheet']})",
            "revision_item": it["n"]}))
        pt = (max(page.rect.x0 + 2, r.x0 - size * 1.6), max(
            page.rect.y0 + size + 4, r.y0 - 2))
        marks.append((pno, "add_text", {
            "pt": [_c2(pt[0]), _c2(pt[1])], "text": str(it["n"]),
            "size": round(size, 1), "color": list(color),
            "subject": overlay.CHANGE_SUBJECT,
            "layer": overlay.CHANGE_LAYER}))
    if summary:
        lines = [f"{SUMMARY_TITLE} - {page_items[0]['sheet']}"] + \
            [line(it) for it in page_items]
        rect = _summary_rect(page, lines, size * 0.8)
        marks.append((pno, "add_textbox", {
            "rect": list(rect), "text": "\n".join(lines),
            "size": round(size * 0.8, 1), "color": list(color),
            "border": True, "subject": SUMMARY_TITLE,
            "layer": overlay.CHANGE_LAYER}))
    return marks


def on_older(it, results):
    """The item with its rect moved onto the older issue."""
    for r in results or []:
        if r.get("new") == it["new_page"] and r.get("old") == it["old_page"]:
            rect = overlay.map_rect(fitz.Rect(it["rect"]), r["align"], True)
            return dict(it, rect=[_c2(v) for v in rect])
    return it


def ops(doc, all_items, side="new", results=None, note_prefix=""):
    """item_ops for every sheet, on the `side` ("new" or "old") document
    `doc`."""
    marks = []
    by_page = {}
    for it in all_items or []:
        pno = it["new_page"] if side == "new" else it["old_page"]
        if side == "old":
            it = on_older(it, results)
        by_page.setdefault(pno, []).append(it)
    for pno in sorted(by_page):
        if pno is None or not 0 <= pno < doc.page_count:
            continue
        marks += item_ops(by_page[pno], pno, doc[pno],
                          note_prefix=note_prefix)
    return marks


def draw(page, page_items, color=CHANGE_RGB):
    """The same numbered clouds, numbers and summary drawn straight onto
    `page` as plain annotations (the overlay document, which has no undo
    history)."""
    for pno, kind, p in item_ops(page_items, page.number, page, color):
        r = fitz.Rect(p["rect"]) if "rect" in p else None
        if kind == "add_cloud":
            a = page.add_rect_annot(r)
            a.set_border(width=1.5, clouds=1)
            a.set_colors(stroke=color)
            a.set_info(subject=overlay.CHANGE_SUBJECT, content=p["note"])
            a.update()
        elif kind == "add_text":
            s = p["size"]
            x, y = p["pt"]
            w = fitz.get_text_length(p["text"], fontsize=s) + 8
            a = page.add_freetext_annot(
                fitz.Rect(x, y - s - 3, x + w, y + 3), p["text"],
                fontsize=s, text_color=color, fill_color=(1, 1, 1),
                border_width=1)
            a.set_info(subject=overlay.CHANGE_SUBJECT)
            a.update()
        elif kind == "add_textbox":
            a = page.add_freetext_annot(
                r, p["text"], fontsize=p["size"], text_color=color,
                fill_color=(1, 1, 1), border_width=1)
            a.set_info(subject=SUMMARY_TITLE)
            a.update()
            # each line a link to its change (Dec 30): lines are 1.2 x the
            # type size apart, the first a point under the box's top
            pitch = p["size"] * 1.2
            for k, it in enumerate(page_items, 1):
                y0 = r.y0 + 1 + k * pitch
                if y0 + pitch > r.y1:
                    break
                link = dict(overlay._spot(it["rect"]), page=page.number)
                link["from"] = fitz.Rect(r.x0, y0, r.x1, y0 + pitch)
                page.insert_link(link)


# ---- takeoff whose note changed (Dec 30) -------------------------------------
NEAR_PT = 108             # a note this close (1.5 in of paper) is "beside"


def _gap(a, b):
    dx = max(0.0, a.x0 - b.x1, b.x0 - a.x1)
    dy = max(0.0, a.y0 - b.y1, b.y0 - a.y1)
    return (dx * dx + dy * dy) ** 0.5


def note_why(it):
    """'note changed: "CEDAR" -> "COMPOSITE"' for a named text change."""
    o, n = _short(it.get("old") or "", 40), _short(it.get("new") or "", 40)
    what = it.get("what", "Note").lower()
    if o and n:
        return f"{what} changed: \u201c{o}\u201d \u2192 \u201c{n}\u201d"
    if n:
        return f"{what} added: \u201c{n}\u201d"
    return f"{what} removed: \u201c{o}\u201d"


def note_only(doc, all_items, results, side="old", near=NEAR_PT):
    """Takeoff measurements on `doc` (the `side` issue) with a note, spec or
    tag beside them that changed (chief's second pass on the takeoff
    videos, Dec 30: porch decking still 205 SF, but the note changed cedar
    to composite - listed as changed, not the same). Each text change goes
    to the nearest measurement within `near` points (one it sits inside is
    nearest). -> {(page, xref): {"page", "sheet", "type", "name", "value",
    "unit", "why", "n"}}"""
    by_page = {}
    for it in all_items or []:
        if it.get("what") == "Linework" or not (it.get("old") or
                                                 it.get("new")):
            continue
        pno = it["new_page"] if side == "new" else it["old_page"]
        if pno is None or not 0 <= pno < doc.page_count:
            continue
        by_page.setdefault(pno, []).append(
            it if side == "new" else on_older(it, results))
    got = {}
    for pno, notes in sorted(by_page.items()):
        meas = overlay.takeoff_on(doc, pno)
        if not meas:
            continue
        for it in notes:
            nr = fitz.Rect(it["rect"])
            best = min(meas, key=lambda m: _gap(m[0], nr))
            if _gap(best[0], nr) > near:
                continue
            key = (pno, best[1])
            row = got.get(key)
            if row is None:
                got[key] = dict(best[2], page=pno, sheet=it["sheet"],
                                why=note_why(it), n=it["n"])
            else:
                row["why"] += "; " + note_why(it)
    return got


# ---- changes missing from the change list -----------------------------------

def architect_clouds(page):
    """Rects of the revision clouds already on a sheet: cloud annotations
    (a markup with a cloudy border, or one whose subject says cloud) and
    clouds drawn into the drawing (a closed path of many small arcs)."""
    found = []
    for a in page.annots() or []:
        try:
            be = page.parent.xref_get_key(a.xref, "BE/S")
            subj = ((a.info or {}).get("subject") or "").lower()
        except Exception:                                 # noqa: BLE001
            be, subj = ("null", ""), ""
        if subj == overlay.CHANGE_SUBJECT.lower():
            continue                       # our own clouds don't count
        if be[1] == "/C" or "cloud" in subj:
            found.append(fitz.Rect(a.rect))
    try:
        drawings = page.get_drawings()
    except Exception:                                     # noqa: BLE001
        drawings = []
    for d in drawings:
        its = d.get("items") or []
        curves = [x for x in its if x[0] == "c"]
        if len(curves) < 8 or len(curves) < 0.6 * len(its):
            continue
        r = fitz.Rect(d["rect"])
        if r.width < 18 or r.height < 18:
            continue
        # each scallop is small next to the cloud
        size = max(abs(x[4].x - x[1].x) + abs(x[4].y - x[1].y)
                   for x in curves)
        if size > 0.35 * max(r.width, r.height):
            continue
        found.append(r)
    return found


def not_clouded(new, all_items, slack=12):
    """The items no revision cloud on the newer issue covers (the
    architect changed it without clouding it)."""
    cache = {}
    out = []
    for it in all_items or []:
        pno = it["new_page"]
        if pno not in cache:
            try:
                cache[pno] = architect_clouds(new[pno])
            except Exception:                             # noqa: BLE001
                cache[pno] = []
        r = fitz.Rect(it["rect"])
        r = fitz.Rect(r.x0 - slack, r.y0 - slack, r.x1 + slack, r.y1 + slack)
        if not any(r.intersects(c) for c in cache[pno]):
            out.append(it)
    return out


def _norm_sheet(s):
    return re.sub(r"[\s.\-]", "", s or "").upper()


def listed_sheets(text):
    """The sheet numbers a change list names (A-201, A201 and A.201 are the
    same sheet)."""
    return {_norm_sheet(m.group(1)) for m in _SHEET.finditer(text or "")}


def change_list_text(doc_or_path):
    """The words of a change list given as a PDF (path or open document)
    or as text."""
    if isinstance(doc_or_path, str) and not doc_or_path.lower().endswith(
            ".pdf"):
        return doc_or_path
    doc = fitz.open(doc_or_path) if isinstance(doc_or_path, str) else \
        doc_or_path
    try:
        return "\n".join(p.get_text() for p in doc)
    finally:
        if isinstance(doc_or_path, str):
            doc.close()


def missing(all_items, results, text):
    """What the change list doesn't name: {"sheets": [sheet, ...] changed
    or added but not on the list, "items": [the items on those sheets]}.
    A sheet only in the newer set counts as changed."""
    named = listed_sheets(text)
    sheets, seen = [], set()
    for r in results or []:
        s = r.get("sheet") or ""
        changed = r.get("changes") or (r.get("old") is None and
                                       r.get("new") is not None)
        if not s or not changed or s in seen:
            continue
        seen.add(s)
        if _norm_sheet(s) not in named:
            sheets.append(s)
    return {"sheets": sheets,
            "items": [it for it in all_items or [] if it["sheet"] in sheets]}


def check(new, all_items, results, list_text=None):
    """Both checks at once: {"not_clouded": [...], "not_listed": {...} or
    None when no change list was given}."""
    return {"not_clouded": not_clouded(new, all_items),
            "not_listed": missing(all_items, results, list_text)
            if list_text else None}


def export_rows(all_items, report=None):
    """Rows for a spreadsheet / CSV: sheet, number, change, old, new,
    clouded on the drawing, on the change list."""
    nc = {(i["sheet"], i["n"]) for i in (report or {}).get("not_clouded")
          or []}
    nl = (report or {}).get("not_listed")
    nls = set((nl or {}).get("sheets") or [])
    rows = [["Sheet", "#", "Change", "Old", "New",
             "Clouded on the drawing", "On the change list"]]
    for it in all_items or []:
        rows.append([it["sheet"], it["n"], it["name"], it["old"], it["new"],
                     "" if report is None else
                     ("No" if (it["sheet"], it["n"]) in nc else "Yes"),
                     "" if nl is None else
                     ("No" if it["sheet"] in nls else "Yes")])
    return rows
