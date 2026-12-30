"""PDF Tools for QuantiSheet on the web (Dec 7): links, your own stamps,
bookmark editing, page clean-up, word count, tags and alternate text -
the same code the desktop runs (pdflinks, stampkit, bookmark_tools,
pageclean, a11y_tags), here in the browser through Pyodide, so phones,
iPads and the desktop give the same result on the same PDF.

Registered into webapi.CALLS. Calls that change the PDF read `path` and
write `out` (the page reloads with it, so Save Job keeps the change).
Nothing here talks to a server.
"""
import base64
import logging
import os

from . import webapi

log = logging.getLogger(__name__)


_OPEN = []           # the documents a call opened, closed when it returns


def _doc(path):
    doc = webapi._raw(path)
    _OPEN.append(doc)
    return doc


def _closing(fn):
    """The call, with every document it opened closed after it: on
    Windows an open file can't be replaced or removed (chief's test run,
    Dec 15: "Access is denied")."""
    import functools

    @functools.wraps(fn)
    def call(*a, **k):
        mark = len(_OPEN)
        try:
            return fn(*a, **k)
        finally:
            while len(_OPEN) > mark:
                d = _OPEN.pop()
                try:
                    d.close()
                except Exception:                         # noqa: BLE001
                    pass
    return call


def _save(doc, out, **extra):
    got = webapi._save(doc, out)
    got.update(extra)
    return got


# ---- links -----------------------------------------------------------------------

def links_list(path):
    from . import pdflinks
    doc = _doc(path)
    return {"links": pdflinks.links(doc), "pages": doc.page_count,
            "problems": pdflinks.check(doc)}


def link_words(path, out, text, url=None, page=None):
    from . import pdflinks
    doc = _doc(path)
    n = pdflinks.link_text(doc, text, url=url or None,
                           page=None if url else page)
    return _save(doc, out, count=n)


def links_auto(path, out):
    from . import pdflinks
    doc = _doc(path)
    made = pdflinks.autolink(doc)
    return _save(doc, out, count=len(made))


def links_remove_web(path, out):
    from . import pdflinks
    doc = _doc(path)
    return _save(doc, out, count=pdflinks.remove_web_links(doc))


def link_delete(path, out, page, index):
    from . import pdflinks
    doc = _doc(path)
    pdflinks.delete(doc, int(page), int(index))
    return _save(doc, out)


def link_change(path, out, page, index, url=None, to_page=None):
    from . import pdflinks
    doc = _doc(path)
    pdflinks.change(doc, int(page), int(index), url=url or None,
                    page=None if url else to_page)
    return _save(doc, out)


def links_codes(path, out):
    from . import pdflinks
    doc = _doc(path)
    got = pdflinks.from_codes(doc)
    return _save(doc, out, linked=len(got["linked"]),
                 other=[o["text"][:60] for o in got["other"][:10]])


def _corner(pg, w, h, where, m=30.0):
    """A w x h box at one of five spots of the page as seen, in the
    page's own (unturned) coordinates."""
    import fitz
    r = pg.rect                      # as seen (rotation included)
    x0, y0 = {"Top right": (r.x1 - w - m, r.y0 + m),
              "Top left": (r.x0 + m, r.y0 + m),
              "Bottom right": (r.x1 - w - m, r.y1 - h - m),
              "Bottom left": (r.x0 + m, r.y1 - h - m),
              "Center": ((r.width - w) / 2, (r.height - h) / 2)}.get(
                  where, (r.x1 - w - m, r.y0 + m))
    box = fitz.Rect(x0, y0, x0 + w, y0 + h)
    if pg.rotation:
        box = fitz.Rect(box * pg.derotation_matrix).normalize()
    return box


def link_add(path, out, page, pdf_rect, url=None, to_page=None):
    """A link over a box dragged on the page; `pdf_rect` is in the PDF's
    own units (PDF.js's convertToPdfPoint: from the bottom left)."""
    import fitz
    from . import pdflinks
    doc = _doc(path)
    pno = int(page)
    if not 0 <= pno < doc.page_count:
        raise ValueError("That page isn't in this PDF.")
    r = (fitz.Rect(pdf_rect) * doc[pno].transformation_matrix).normalize()
    pdflinks.add(doc, pno, r, url=url or None,
                 page=None if url else (int(to_page) if to_page is not None
                                        else None))
    return _save(doc, out)


def qr_add(path, out, page, url, caption="", where="Bottom right",
           size=1.0):
    """A QR code (real page content, with a link over it) at one of five
    spots; size 1 is about an inch and a half."""
    from . import pdflinks
    doc = _doc(path)
    pno = int(page)
    if not 0 <= pno < doc.page_count:
        raise ValueError("That page isn't in this PDF.")
    side = 108.0 * max(0.5, min(3.0, float(size or 1)))
    box = _corner(doc[pno], side + 40, side + (16 if caption else 0), where)
    if doc[pno].rotation % 180:
        # the code is square; keep the caption room under it as seen
        box = _corner(doc[pno], side + 40, side + (16 if caption else 0),
                      where)
    pdflinks.add_qr(doc, pno, box, url, caption)
    return _save(doc, out)


def links_csv(path):
    from . import pdflinks
    return {"csv": pdflinks.to_csv(_doc(path))}


# ---- stamps ------------------------------------------------------------------------

def _preview(s):
    from . import stampkit
    try:
        return base64.b64encode(stampkit.preview_png(s)).decode("ascii")
    except Exception:                                   # noqa: BLE001
        return ""


def stamps_list():
    from . import stampkit
    out = []
    for s in stampkit.library() + stampkit.standard():
        out.append({"id": s["id"], "name": s["name"], "kind": s["kind"],
                    "text": s.get("text", ""), "preview": _preview(s),
                    # a stamp that counts up: what the next one will show
                    "next": (stampkit.next_number(s)
                             if stampkit.counts(s) else None)})
    return {"stamps": out,
            "colors": list(stampkit.COLORS),
            "blanks": [list(b) for b in stampkit.BLANKS[:4]]}


def stamp_add_text(name, text, color="Red"):
    from . import stampkit
    s = stampkit.add_text(name or str(text).splitlines()[0][:40], text,
                          color)
    return {"id": s["id"]}


def stamp_add_picture(name, file, clear=True):
    from . import stampkit
    with open(file, "rb") as f:
        data = f.read()
    s = stampkit.add_picture(name, data, see_through_white=bool(clear))
    return {"id": s["id"]}


def stamp_set_next(id, next):  # noqa: A002 - the page's words
    """Start a counting stamp ({number} or {letter}) somewhere else."""
    from . import stampkit
    return {"next": stampkit.next_number(stampkit.set_next(id, next))}


def stamp_remove(id):  # noqa: A002 - the page's word
    from . import stampkit
    return {"removed": stampkit.remove(id)}


SPOTS = ("Top right", "Top left", "Bottom right", "Bottom left", "Center")


def stamp_place(path, out, id, page, where="Top right",  # noqa: A002
                size=1.0, author=None):
    """Put a stamp on a page at one of five spots (on a phone a corner is
    easier to hit than a dragged box); `size` scales its own size."""
    import fitz
    from . import stampkit
    doc = _doc(path)
    pno = int(page)
    if not 0 <= pno < doc.page_count:
        raise ValueError("That page isn't in this PDF.")
    s = next((x for x in stampkit.library() + stampkit.standard()
              if x["id"] == id), None)
    if s is None:
        raise ValueError("That stamp isn't in the library any more.")
    pg = doc[pno]
    if s["kind"] == "standard":
        w, h = 160.0, 50.0
    else:
        _png, w, h = stampkit.picture(s, name=author, page=pno + 1)
    k = max(0.25, min(4.0, float(size or 1)))
    w, h = w * k, h * k
    r = pg.rect                      # as seen (rotation included)
    m = 30.0
    x0, y0 = {"Top right": (r.x1 - w - m, r.y0 + m),
              "Top left": (r.x0 + m, r.y0 + m),
              "Bottom right": (r.x1 - w - m, r.y1 - h - m),
              "Bottom left": (r.x0 + m, r.y1 - h - m),
              "Center": ((r.width - w) / 2, (r.height - h) / 2)}.get(
                  where, (r.x1 - w - m, r.y0 + m))
    box = fitz.Rect(x0, y0, x0 + w, y0 + h)
    if pg.rotation:
        box = fitz.Rect(box * pg.derotation_matrix).normalize()
    stampkit.place(doc, pno, box, s, author=author)
    return _save(doc, out)


# ---- bookmarks ---------------------------------------------------------------------

def bm_get(path):
    from . import bookmark_tools
    doc = _doc(path)
    return {"bookmarks": [[e[0], e[1], e[2]] for e in
                          bookmark_tools.load(doc)],
            "pages": doc.page_count}


def bm_text(path):
    from . import bookmark_tools
    return {"text": bookmark_tools.to_text(bookmark_tools.load(_doc(path)))}


def bm_op(path, out, op, index=None, title=None, page=None, find=None,
          replace=None, how=None, n=None, text=None, mode="replace"):
    """One bookmark change. op: move_up move_down indent outdent rename
    remove add add_child point sort every_n highlights find_replace case
    merge import remove_all."""
    from . import bookmark_tools as B
    doc = _doc(path)
    toc = B.load(doc)
    i = None if index is None else int(index)
    sel = i
    info = {}
    if op in ("move_up", "move_down", "indent", "outdent"):
        toc, sel = getattr(B, op)(toc, i)
    elif op == "rename":
        toc = B.rename(toc, i, title)
    elif op == "remove":
        toc = B.remove(toc, i)
        sel = None
    elif op in ("add", "add_child"):
        toc, sel = B.add(toc, title, int(page), after=i,
                         child=op == "add_child")
    elif op == "point":
        toc = B.set_page(toc, i, int(page))
    elif op == "sort":
        toc = B.sort_by_page(toc)
    elif op == "every_n":
        toc = B.sort_by_page(toc + B.every_n(doc.page_count, int(n or 1),
                                             title or "Page {n}"))
    elif op == "highlights":
        got = B.from_highlights(doc)
        info["count"] = len(got)
        toc = B.sort_by_page(toc + got)
    elif op == "find_replace":
        toc, info["count"] = B.find_replace(toc, find or "", replace or "")
    elif op == "case":
        toc = B.change_case(toc, how)
    elif op == "merge":
        toc, info["count"] = B.merge_duplicates(toc)
    elif op == "import":
        new, info["problems"] = B.from_text(text or "", doc.page_count)
        toc = new if mode == "replace" else toc + new
        info["count"] = len(new)
    elif op == "remove_all":
        toc = []
    else:
        raise ValueError(f"No such bookmark change: {op}")
    B.save(doc, toc)
    return _save(doc, out, selected=sel, **info)


# ---- pages -------------------------------------------------------------------------

def pages_blank(path):
    from . import pageclean
    doc = _doc(path)
    return {"pages": pageclean.blank_pages(doc), "count": doc.page_count}


def pages_delete(path, out, pages):
    from . import pageclean
    doc = _doc(path)
    if len(set(pages)) >= doc.page_count:
        raise ValueError("A PDF must keep at least one page.")
    return _save(doc, out, count=pageclean.delete_pages(doc, pages))


def pages_trim(path, out, pages=None):
    from . import pageclean
    doc = _doc(path)
    done = pageclean.crop_white(doc, pages)
    return _save(doc, out, count=len(done))


def pages_straighten(path, out, pages=None):
    """Straighten Scanned Pages (scan_straighten.py), all pages or the
    0-based ones given."""
    from . import scan_straighten
    doc = _doc(path)
    res = scan_straighten.straighten(doc, pages)
    if not res["done"]:
        return {"count": 0, "lines": scan_straighten.summary(res),
                "unchanged": True}
    return _save(doc, out, count=len(res["done"]),
                 lines=scan_straighten.summary(res))


def _compare(old, new, max_pages=60):
    """Compare Revisions' sheet pairs, lined up, with their changes (as
    overlay_ui does it): ([{"old", "new", "sheet", "align", "changes",
    "changed_pct"}], sheets left out past max_pages)."""
    from . import overlay
    pairs = overlay.pair_pages(old, new, True)
    left_out = max(0, len(pairs) - int(max_pages))
    results = []
    for i, j, sheet in pairs[:int(max_pages)]:
        r = {"old": i, "new": j, "sheet": sheet, "align": overlay.IDENTITY,
             "changes": [], "changed_pct": 0.0}
        if i is not None and j is not None:
            try:
                r["align"], r["align_poor"] = overlay.checked_align(
                    old[i], new[j])
                r["changes"], r["changed_pct"] = overlay.changes(
                    old[i], new[j], r["align"])
            except Exception:
                log.exception("comparing %s", sheet)
                r["failed"] = True
        results.append(r)
    return results, left_out


_LAST_COMPARE = {}      # the last compare_overlay, for compare_change_list


def compare_change_list(path, change_list, other=None):
    """Changes Missing From the Change List (Dec 29, revitems.py), after
    compare_overlay: which changed sheets the change list (a PDF: the
    addendum narrative or the revision list) doesn't name. -> {"sheets",
    "items": ["A-102 #1 Linework added", ...], "not_clouded": [...]}"""
    import fitz
    from . import revitems
    last = _LAST_COMPARE
    if not last.get("results"):
        raise ValueError("Compare the revisions first.")
    if not change_list or not os.path.isfile(change_list):
        raise ValueError("Pick the change list (a PDF).")
    here = _doc(path)
    there = fitz.open(other if other and os.path.isfile(other)
                      else last["other"])
    _OPEN.append(there)
    new = here if last["open_is_newer"] else there
    rep = revitems.check(new, last["items"], last["results"],
                         revitems.change_list_text(change_list))
    nl = rep["not_listed"]
    return {"sheets": nl["sheets"],
            "items": [f"{i['sheet']} #{i['n']} {i['name']}"
                      for i in nl["items"]],
            "not_clouded": [f"{i['sheet']} #{i['n']} {i['name']}"
                            for i in rep["not_clouded"]]}


def compare_overlay(path, other, out, open_is_newer=True, max_pages=60,
                    change_list=None):
    """Compare Revisions (overlay.py, as Review > Compare Revisions on a
    computer): the open PDF against another issue of the same set. Sheets
    are paired by sheet number, lined up, and written as a new PDF at
    `out` with the older drawing red, the newer green and each change
    clouded. The open PDF itself is only read. -> {"rows": [{"sheet",
    "what", "changes", "pct"}], "pages", "changed", "left_out"}.

    Dec 29 (revitems.py): each change is also named with its old and new
    value ("items"), its cloud numbered with a summary beside the sheet;
    "not_clouded" counts the changes the architect drew no cloud round,
    and with `change_list` (a PDF of the addendum narrative or revision
    list) "missing" says which changed sheets it doesn't name."""
    import fitz
    from . import overlay
    if not other or not os.path.isfile(other):
        raise ValueError("Pick the other issue of the set first.")
    here = _doc(path)
    try:
        there = fitz.open(other)
    except Exception:
        raise ValueError("That file isn't a PDF QuantiSheet can open.")
    if there.needs_pass:
        raise ValueError("The other PDF has a password. Remove it first "
                         "(Password & Split).")
    old, new = (there, here) if open_is_newer else (here, there)
    results, left_out = _compare(old, new, max_pages)
    # the takeoff a change runs through (Dec 16, a buyer's test): the open
    # PDF's own measurements and the browser's, read on a copy
    from . import revitems
    try:
        named = revitems.items(old, new, results)
    except Exception:                                     # noqa: BLE001
        log.info("naming the changes", exc_info=True)
        named = []
    affected = []
    try:
        mine = fitz.open(stream=here.tobytes(), filetype="pdf")
        webapi.take_web(mine)
        # with the notes beside a measurement that changed (Dec 30)
        affected = overlay.affected_takeoff(
            mine, results, "new" if open_is_newer else "old", named)
        mine.close()
    except Exception:                                     # noqa: BLE001
        log.info("affected takeoff", exc_info=True)
    try:
        lst = revitems.change_list_text(change_list) \
            if change_list and os.path.isfile(change_list) else None
        report = revitems.check(new, named, results, lst)
    except Exception:                                     # noqa: BLE001
        log.info("checking the change list", exc_info=True)
        report = {"not_clouded": [], "not_listed": None}
    _LAST_COMPARE.clear()
    _LAST_COMPARE.update(other=other, open_is_newer=open_is_newer,
                         results=results, items=named)
    doc = overlay.overlay_document(old, new, results, items=named)
    rows = []
    for k, r in enumerate(results):
        i, j = r["old"], r["new"]
        what = ("added sheet" if i is None else "removed sheet" if j is None
                else "could not be lined up" if r.get("failed")
                else "no change found" if not r["changes"]
                else f"{len(r['changes'])} change(s)")
        rows.append({"sheet": r["sheet"] or
                     f"Page {(j if j is not None else i) + 1}",
                     "what": what, "changes": len(r["changes"]),
                     "lined_up": overlay.align_note(r),
                     "poor": bool(r.get("align_poor")),
                     "pct": round(float(r["changed_pct"]), 1),
                     "page": k + 1})
    out_page = {(r["old"], r["new"]): k + 1 for k, r in enumerate(results)}
    doc.save(out, garbage=3, deflate=True)
    pages = doc.page_count
    doc.close()
    there.close()
    return {"rows": rows, "pages": pages, "left_out": left_out,
            "affected": affected,
            "items": [{k: it[k] for k in ("n", "sheet", "name", "what",
                                          "kind", "old", "new")} |
                      {"page": out_page.get((it["old_page"], it["new_page"]),
                                            0)} for it in named],
            "not_clouded": len(report["not_clouded"]),
            "not_clouded_items": [f"{it['sheet']} #{it['n']}"
                                  for it in report["not_clouded"]],
            "missing": {"sheets": report["not_listed"]["sheets"]}
            if report.get("not_listed") is not None else None,
            "changed": sum(1 for r in rows if r["changes"] or
                           "sheet" in r["what"])}


def _flag_web_marks(doc, results):
    """The browser's measurements on a changed area get "revised": true in
    the job's web takeoff (webmarks.py), so the page shows them as "Check -
    drawing revised" and a computer opening the job gives them that status.
    Returns how many."""
    import json
    import fitz
    from . import embfiles, overlay, webmarks
    data = webmarks.read_embedded(doc)
    if not data or not isinstance(data.get("marks"), list):
        return 0
    zones = {}
    for r in results:
        if r["old"] is not None and r["changes"]:
            zones[r["old"]] = [fitz.Rect(overlay.map_rect(c, r["align"], True))
                               for c in r["changes"]]
    n = 0
    for m in data["marks"]:
        try:
            pno = m.get("page")
            if pno not in zones or pno >= doc.page_count:
                continue
            mat = doc[pno].transformation_matrix
            ps = [fitz.Point(float(x), float(y)) * mat for x, y in m.get("pts") or []]
            if not ps:
                continue
            box = fitz.Rect(ps[0], ps[0])
            for q in ps[1:]:
                box |= q
            box = fitz.Rect(box.x0 - 6, box.y0 - 6, box.x1 + 6, box.y1 + 6)
            if any(box.intersects(z) for z in zones[pno]):
                if m.get("revised") is not True:
                    m["revised"] = True
                n += 1
        except Exception:                                 # noqa: BLE001
            continue
    if n:
        embfiles.put(doc, webmarks.EMBEDDED, json.dumps(data).encode())
    return n

def slip_sheet(path, other, out, label="", other_label="", max_pages=60):
    """Compare Revisions > Slip Sheet: Update This Set to the Newer
    Revision, as the desktop does it (overlay_ui.slip, which Takeoff >
    Carry Takeoff Forward opens). The open PDF is the older set with the
    takeoff; `other` is the newer issue. Each paired sheet gets the newer
    drawing, lined up under the takeoff and markups; the old drawing stays
    as the hidden layer "Previous drawing (<label>)"; new sheets go at the
    end; every change is clouded; the desktop's own takeoff on a changed
    area is marked "Check - drawing revised"; the revision goes into the
    Revision Log with the bid as it stood and the price at risk. The
    browser's takeoff stays where it was (it is lined up with the page),
    and the measurements on changed areas are listed to re-measure.
    -> {"replaced", "added", "flagged", "affected", "at_risk", "rows",
    "left_out"} plus the saved job."""
    import fitz
    from . import annotate, overlay, revisions
    if not other or not os.path.isfile(other):
        raise ValueError("Pick the newer issue of the set first.")
    here = _doc(path)
    try:
        there = fitz.open(other)
    except Exception:
        raise ValueError("That file isn't a PDF QuantiSheet can open.")
    _OPEN.append(there)
    if there.needs_pass:
        raise ValueError("The other PDF has a password. Remove it first "
                         "(Password & Split).")
    label = (label or "previous").strip()[:60]
    other_label = (other_label or "the newer issue").strip()[:80]
    results, left_out = _compare(here, there, max_pages)
    if not any(r["old"] is not None and r["new"] is not None
               for r in results):
        raise ValueError("No sheet of the newer issue matches a sheet of "
                         "this set, so nothing was changed.")
    # the job with the browser's takeoff as measurements, as the desktop
    # sees it: the bid before, the takeoff on changed areas and its price
    mine = fitz.open(stream=here.tobytes(), filetype="pdf")
    _OPEN.append(mine)
    webapi.take_web(mine)
    affected = overlay.affected_takeoff(mine, results, "old")
    before = revisions.snapshot(mine)
    refs = [p[2] for p in overlay.flag_ops(mine, results, "old")]
    refs = [{k: v for k, v in r.items() if k != "status"}
            if isinstance(r, dict) else r for r in refs]
    sheets = [r["sheet"] or f"page {(r['new'] or 0) + 1}"
              for r in results if r["changes"] or r["old"] is None]
    entry = revisions.record(mine, other_label, sheets, refs, before)
    revisions.write(here, revisions.read(mine))
    web_flagged = _flag_web_marks(here, results)
    from . import revitems
    try:                       # named before the drawings change (Dec 29)
        named = revitems.items(here, there, results)
    except Exception:                                     # noqa: BLE001
        log.info("naming the changes", exc_info=True)
        named = None
    res = overlay.slip_sheet(here, there, results, label)
    # clouds on every change, numbered with a summary beside the sheet
    # (Dec 29), and the desktop's own takeoff there flagged
    marks = revitems.ops(here, named, "old", results,
                         "Changed in " + other_label) \
        if named is not None else \
        overlay.cloud_ops(results, "old", "Changed in " + other_label)
    flags = overlay.flag_ops(here, results, "old")
    for pno, kind, payload in marks + flags:
        try:
            annotate.apply_op(here, annotate.new_op(kind, pno, **payload),
                              fresh=True)
        except Exception:                                 # noqa: BLE001
            log.info("slip sheet mark", exc_info=True)
    done = overlay.reopen(here)
    _OPEN.append(done)
    rows = [{"sheet": r["sheet"] or f"Page {(r['old'] if r['old'] is not None else r['new']) + 1}",
             "what": ("added at the end" if r["old"] is None
                      else "not in the newer issue (left as it was)" if r["new"] is None
                      else "could not be lined up" if r.get("failed")
                      else f"updated, {len(r['changes'])} change(s)" if r["changes"]
                      else "updated, no change found")}
            for r in results]
    return _save(done, out, replaced=res["replaced"], added=res["added"],
                 flagged=len(flags) + web_flagged, affected=affected,
                 at_risk=float(entry.get("at_risk") or 0), rows=rows,
                 left_out=left_out, layer=f"Previous drawing ({label})")

def toolset_read(file):
    """A .btx (or a .qstools) tool set file for the web Tool
    Chest (web-tools.js): {"sets": {name: [tool]}, "skipped": n}."""
    from . import toolchest
    try:
        got = toolchest.read_sets(file)
    except toolchest.ToolSetError as e:
        raise ValueError(str(e)) from None
    return {"sets": got["sets"], "skipped": got.get("skipped", 0)}


def pages_duplicates(path):
    from . import pageclean
    return {"groups": pageclean.duplicates(_doc(path))}


def pages_reverse(path, out):
    from . import pageclean
    doc = _doc(path)
    pageclean.reverse(doc)
    return _save(doc, out)


def export_excel(path, out):
    """File > Export To > Excel, as the desktop does it (pdfcore.py):
    ruled tables on their own sheets, every other page's text in its rows
    and columns. {"sheets", "scanned" (pages from 1 with no text), "note"
    (what to tell the person about them, or "")}."""
    from . import pdfcore
    doc = _doc(path)
    n = pdfcore.export_excel(doc, out)
    scanned = list(n.scanned)
    note = pdfcore.scan_note(scanned, doc.page_count) if scanned else ""
    return {"sheets": int(n), "scanned": scanned,
            "empty": bool(scanned) and len(scanned) >= doc.page_count,
            "note": note.replace("Document > Make Searchable (OCR)",
                                 "Make Searchable (OCR)")}


def word_count(path):
    from . import pageclean
    got = pageclean.word_count(_doc(path))
    got["pages"] = [list(p) for p in got["pages"]]
    return got


# ---- tags and alternate text ---------------------------------------------------------

def tags_get(path, show="all", page=-1, start_page=None):
    """The tags, narrowed to one kind and/or one page (page -1: every
    page; a big set - over 200 tags - opens on `start_page`)."""
    from . import a11y_tags
    doc = _doc(path)
    rows = a11y_tags.elements(doc)
    pg = None if page is None or int(page) < 0 else int(page)
    if pg is None and start_page is not None and len(rows) > 200:
        pg = int(start_page)
    # the words inside each tag come from MuPDF's structure reading,
    # which the browser's (older) PDF engine doesn't give yet
    words = not rows or any(e.get("text") for e in rows)
    return {"info": a11y_tags.info(doc),
            "tags": a11y_tags.pick(rows, show, pg)[:1500],
            "total": len(rows), "summary": a11y_tags.summary(rows),
            "page": -1 if pg is None else pg, "pages": doc.page_count,
            "show": [list(x) for x in a11y_tags.SHOW], "words": words,
            "roles": [list(r) for r in a11y_tags.ROLES],
            "languages": [list(x) for x in a11y_tags.LANGUAGES]}


def tag_picture(path, xref):
    from . import a11y_tags
    doc = _doc(path)
    el = next((e for e in a11y_tags.elements(doc) if e["xref"] == int(xref)),
              None)
    png = a11y_tags.figure_png(doc, el) if el else None
    return {"png": base64.b64encode(png).decode("ascii") if png else ""}


def tags_set(path, out, xref=None, alt=None, role=None, move=None,
             title=None, language=None, autotag=False):
    from . import a11y_tags
    doc = _doc(path)
    if autotag:
        from . import autotag as at
        at.tag(doc)
    if xref is not None:
        x = int(xref)
        if alt is not None:
            a11y_tags.set_alt(doc, x, alt)
        if role:
            a11y_tags.set_role(doc, x, role)
        if move:
            a11y_tags.move(doc, x, int(move))
    if title is not None or language is not None:
        a11y_tags.set_info(doc, title, language)
    return _save(doc, out)


# ---- form calculations (Dec 11, formcalc.py) -----------------------------------

def fields_calc_list(path):
    """The form's text fields with their calculation and number format."""
    from . import formcalc
    doc = _doc(path)
    return {"fields": [dict(name=n, **(formcalc.describe(doc, n) or {}))
                       for n in formcalc.text_fields(doc)],
            "ops": formcalc.OPS, "formats": formcalc.FORMATS}


def field_calc_check(path, expr, name=""):
    """A simplified field notation checked: {"valid", "uses", "problem"}."""
    from . import formcalc
    names = formcalc.text_fields(_doc(path))
    try:
        toks = formcalc.sfn_tokens(expr, names)
    except ValueError as e:
        return {"valid": False, "problem": str(e), "uses": []}
    used = sorted({v for k, v in toks if k == "field"})
    if name in used:
        return {"valid": False, "uses": used,
                "problem": "A field can't use its own value."}
    return {"valid": True, "uses": used, "problem": ""}


def field_calc_set(path, out, name, calc=None, fmt=None):
    """Give field `name` a calculation and / or a format (the desktop's
    formcalc.setup; a ValueError's words go back to the page)."""
    from . import formcalc
    doc = _doc(path)
    formcalc.setup(doc, name, calc, fmt)
    return _save(doc, out, name=name)


def word_export(path, out):
    """The PDF as a Word file that keeps its layout (docx_export: columns,
    pictures, fonts, tables), written to `out` for the page to download."""
    from . import pdfcore
    doc = _doc(path)
    pdfcore.export_word(doc, out)
    return {"pages": doc.page_count}


def print_check(path, profile="PDF/X-4"):
    """Preflight for print against a profile (the desktop's Preflight /
    PDF/X and Action Wizard step): what it finds, with the pages."""
    from . import preflight
    issues = preflight.preflight(_doc(path), profile)
    return {"profiles": list(preflight.PROFILES), "profile": profile,
            "summary": preflight.summary(issues), "issues": issues}


def print_fix(path, out, profile="PDF/X-4"):
    """Fix what preflight can and make the PDF a PDF/X file (no
    Ghostscript here, so PDF/X-1a's colour conversion is left listed)."""
    from . import preflight
    got = preflight.export_pdfx(_doc(path), out, profile,
                                use_ghostscript=False)
    return {"done": got["done"],
            "remaining": got["remaining"]}


webapi.CALLS.update({
    "print_check": print_check, "print_fix": print_fix,
    "slip_sheet": slip_sheet,
    "word_export": word_export,
    "fields_calc_list": fields_calc_list,
    "field_calc_check": field_calc_check, "field_calc_set": field_calc_set,
})


webapi.CALLS.update({
    "links_list": links_list, "link_words": link_words,
    "links_auto": links_auto, "links_remove_web": links_remove_web,
    "link_delete": link_delete, "link_change": link_change,
    "links_codes": links_codes, "links_csv": links_csv,
    "link_add": link_add, "qr_add": qr_add,
    "stamps_list": stamps_list, "stamp_add_text": stamp_add_text,
    "stamp_add_picture": stamp_add_picture, "stamp_remove": stamp_remove,
    "stamp_place": stamp_place, "stamp_set_next": stamp_set_next,
    "bm_get": bm_get, "bm_text": bm_text, "bm_op": bm_op,
    "pages_blank": pages_blank, "pages_delete": pages_delete,
    "pages_trim": pages_trim, "pages_duplicates": pages_duplicates,
    "pages_straighten": pages_straighten,
    "compare_overlay": compare_overlay, "toolset_read": toolset_read,
    "compare_change_list": compare_change_list,
    "pages_reverse": pages_reverse, "word_count": word_count,
    "export_excel": export_excel,
    "tags_get": tags_get, "tag_picture": tag_picture, "tags_set": tags_set,
})


# ---- find and replace text, enhance scans (Dec 12):
# findreplace.py and scanfix.py, the desktop's own -------------------------

def text_find(path, text, case=False, whole=False):
    from . import findreplace
    doc = _doc(path)
    hits = findreplace.find(doc, text, bool(case), bool(whole))
    return {"hits": [{"id": h["id"], "page": h["page"], "rect": h["rect"],
                      "before": h["text"][:h["start"]][-40:],
                      "match": h["text"][h["start"]:h["end"]],
                      "after": h["text"][h["end"]:][:40]} for h in hits],
            "pages": doc.page_count}


def text_replace(path, out, text, new="", case=False, whole=False,
                 only=None):
    from . import findreplace
    doc = _doc(path)
    n = findreplace.replace(doc, text, new, bool(case), bool(whole),
                            only=only)
    return _save(doc, out, count=n)


def scans_enhance(path, out, pages=None, deskew=True, despeckle=True,
                  whiten=True, black_white=False):
    from . import scanfix
    doc = _doc(path)
    todo = None if pages is None else [int(p) for p in pages]
    got = scanfix.enhance(doc, todo, bool(deskew), bool(despeckle),
                          bool(whiten), bool(black_white))
    done = [r for r in got if "skipped" not in r]
    if not done:
        return {"count": 0, "report": got}
    return _save(doc, out, count=len(done), report=got)


def scan_quality(path, languages=("eng",)):
    """Document > Check Scan Quality, as the desktop does it
    (scan_check.py): which scanned pages will read badly in OCR (coarse,
    tilted, blank, solid black), page by page, before anyone trusts their
    text. Nothing is changed. The web's OCR brings its own English data,
    so the language pack question is answered for it.
    -> {"rows": [{"page", "dpi", "skew", "reasons"}], "summary": [lines],
    "scans", "poor", "skipped", "tilted": [0-based pages]}."""
    from . import scan_check
    res = scan_check.check(_doc(path), languages=list(languages or ["eng"]))
    rows = [r for r in res["pages"] if r["scan"]]
    return {"rows": rows, "summary": scan_check.summary(res),
            "scans": res["scans"], "poor": res["poor"],
            "skipped": res["skipped"],
            "tilted": [r["page"] - 1 for r in rows
                       if r["skew"] is not None and abs(r["skew"]) >= 0.3]}


def stitch_find(path):
    """Takeoff > Stitch Sheets at Match Lines, as the desktop does it
    (stitch.py): the runs of sheets that share match lines.
    -> {"runs": [{"pages": [0-based], "label"}]}."""
    from . import stitch
    doc = _doc(path)
    edges = stitch.pairs(doc)
    runs = []
    for run in stitch.chains(edges):
        ats = [stitch._edge(edges, a, b)[2] for a, b in zip(run, run[1:])]
        runs.append({"pages": run, "label": f"{len(run)} sheets: pages " +
                     ", ".join(str(i + 1) for i in run) +
                     "  (joined at " + ", ".join(ats) + ")"})
    return {"runs": runs}


def stitch_make(path, out, pages):
    """The strip: the sheets of one run joined at their match lines, as a
    new one-page PDF at `out` (the job isn't changed). The scale comes from
    the first sheet, the web takeoff's own scale included.
    -> {"lines": [summary], "pages", "size", "scale"}."""
    from . import stitch
    doc = webapi._open(path)
    _OPEN.append(doc)
    run = [int(p) for p in pages]
    try:
        strip, info = stitch.stitch(doc, run, stitch.pairs(doc, run))
    except stitch.StitchError as e:
        raise ValueError(str(e))
    try:
        strip.save(out, garbage=3, deflate=True)
    finally:
        strip.close()
    return {"lines": [stitch.summary(info)], "pages": info["pages"],
            "size": [round(info["size"][0] / 72), round(info["size"][1] / 72)],
            "scale": info["scale"]}


def _flatten_counts(doc):
    from . import annotate
    marks = sum(1 for pg in doc for _a in pg.annots())
    fields = sum(1 for pg in doc for _w in pg.widgets())
    try:
        take = len(annotate.totals_items(doc))
    except Exception:                                     # noqa: BLE001
        take = 0
    return {"markups": marks, "fields": fields, "takeoff": take}


def flatten_info(path):
    """What Document > Flatten Markups & Fields would burn in:
    {"markups", "fields", "takeoff" (measurements made on a computer,
    which would become plain drawing)}. Takeoff made here is kept apart
    in the job and stays a takeoff."""
    return _flatten_counts(_doc(path))


def flatten(path, out, markups=True, fields=True):
    """Document > Flatten Markups & Fields, as the desktop does it
    (pdfcore.flatten): markups and/or form fields burnt into the pages so
    they can't change. -> {"markups", "fields", "takeoff"} as they were."""
    from . import pdfcore
    doc = _doc(path)
    got = _flatten_counts(doc)
    if not ((markups and got["markups"]) or (fields and got["fields"])):
        return dict(got, unchanged=True)
    pdfcore.flatten(doc, annots=bool(markups), fields=bool(fields))
    return _save(doc, out, **got)


def header_footer(path, out, texts, size=9, margin=24, start=1, file=""):
    """Document > Header & Footer and Page Numbers, as the desktop does
    them (pdfcore.header_footer): text in up to six places on every page,
    with {page}, {pages}, {date} and {file} filled in. `file` is the name
    the person sees (the web job's own file is always job.pdf)."""
    from . import pdfcore
    keep = {p: str(t).replace("{file}", str(file or ""))
            for p, t in (texts or {}).items()
            if p in pdfcore.POSITIONS and str(t).strip()}
    if not keep:
        raise ValueError("Type the text for at least one place.")
    doc = _doc(path)
    n = pdfcore.header_footer(doc, keep, size=max(5, min(48, int(size))),
                              margin=max(4, min(144, int(margin))),
                              start=max(0, int(start)))
    return _save(doc, out, count=n)


def bates(path, out, prefix="DOC", start=1):
    """Document > Bates Numbering, as the desktop does it
    (page_ops.bates_number): PREFIX000001 at the bottom right of each
    page. -> {"count", "first", "last"}."""
    from . import page_ops
    prefix, start = str(prefix or ""), max(0, int(start))
    doc = _doc(path)
    n = page_ops.bates_number(doc, prefix, start)
    return _save(doc, out, count=n, first=f"{prefix}{start:06d}",
                 last=f"{prefix}{start + n - 1:06d}")


def watermark(path, out, text="DRAFT", opacity=25):
    """Document > Watermark, as the desktop does it (page_ops.add_watermark):
    see-through grey words across every page."""
    from . import page_ops
    text = str(text or "").strip()
    if not text:
        raise ValueError("Type the watermark's words.")
    doc = _doc(path)
    page_ops.add_watermark(doc, text, max(5, min(100, int(opacity))) / 100)
    return _save(doc, out, count=doc.page_count)


def reduce_size(path, out, dpi=150):
    """File > Reduce File Size, as the desktop does it (pdfcore.reduce_size):
    a smaller copy at `out` - pictures brought down to `dpi`, everything
    compressed - kept only when it is smaller. The job isn't changed.
    -> {"before", "after"} in bytes, or {"not_smaller": why}."""
    import os
    from . import pdfcore, safeio
    dpi = max(72, min(300, int(dpi)))
    before = os.path.getsize(path)
    doc = _doc(path)
    try:
        after = pdfcore.reduce_size(doc, out, image_dpi=dpi, original=before,
                                    in_place=True)
    except pdfcore.NotSmaller as e:
        return {"not_smaller": str(e), "before": before}
    except safeio.UnprotectedCopyError as e:
        raise ValueError(str(e))
    return {"before": before, "after": after, "out": out}


def markups_export(path, out):
    """File > Export > Export Markups (XFDF), as the desktop does it
    (xfdf.export): the markups as an XFDF file for other PDF programs.
    -> {"count"}."""
    from . import xfdf
    return {"count": xfdf.export(_doc(path), out), "out": out}


def markups_import(path, out, other, name=""):
    """File > Import > Import Markups (PDF or XFDF), as the desktop does it:
    every markup of another copy of the PDF (or of an XFDF file) put on
    the same pages here. -> {"count"} or {"count": 0, "unchanged"}."""
    import fitz
    from . import annotate, xfdf
    doc = _doc(path)
    if str(name or other).lower().endswith((".xfdf", ".xml")):
        try:
            marks = xfdf.import_marks(doc, other)
        except Exception as e:                            # noqa: BLE001
            raise ValueError(f"Couldn't read that XFDF file: {e}")
    else:
        try:
            src = fitz.open(other)
        except Exception as e:                            # noqa: BLE001
            raise ValueError(f"Couldn't open that PDF: {e}")
        _OPEN.append(src)
        marks = annotate.import_ops(doc, src)
    n = 0
    for pno, kind, payload in marks:
        if annotate.apply_op(doc, annotate.new_op(kind, pno, **payload),
                             fresh=True):
            n += 1
    if not n:
        return {"count": 0, "unchanged": True}
    return _save(doc, out, count=n)


def pages_replace(path, out, other, first, count=1, src_first=0):
    """Pages > Replace Pages, as the desktop does it (pdfcore2.replace_pages):
    `count` pages from `first` (0-based) swapped for pages of another PDF
    from its page `src_first` - a revised sheet from an addendum. A
    replaced sheet keeps its scale; the desktop's markups on it go with the
    old page. The browser's own measurements stay on the new sheet and are
    flagged "Check - drawing revised". -> {"count", "flagged"}."""
    import json
    from . import embfiles, pdfcore2, webmarks
    doc = _doc(path)
    first, count, src_first = int(first), int(count), int(src_first)
    if not 0 <= first < doc.page_count:
        raise ValueError(f"This PDF has pages 1 to {doc.page_count}.")
    if count < 1 or src_first < 0:
        raise ValueError("Replace at least one page.")
    n = pdfcore2.replace_pages(doc, first, count, other, src_first)
    flagged = 0
    data = webmarks.read_embedded(doc)
    if data and isinstance(data.get("marks"), list):
        for m in data["marks"]:
            if isinstance(m, dict) and isinstance(m.get("page"), int) and \
                    first <= m["page"] < first + n:
                m["revised"] = True
                flagged += 1
        if flagged:
            embfiles.put(doc, webmarks.EMBEDDED, json.dumps(data).encode())
    return _save(doc, out, count=n, flagged=flagged)


def compare_text(path, other, out, most=400):
    """File > Compare > Compare Text With, as the desktop does it
    (versions.compare): the words that changed between this PDF and another
    issue, page by page - removed lines (-) and added lines (+) - and the
    report PDF at `out`. -> {"pages": [{"page", "lines": [[sign, text]]}],
    "changed" (pages with changes), "removed", "added", "shown", "total"}."""
    import difflib
    import fitz
    from . import versions
    a = _doc(path)
    b = fitz.open(other)
    _OPEN.append(b)
    pages, removed, added, shown = [], 0, 0, 0
    for i in range(max(a.page_count, b.page_count)):
        la = a[i].get_text().splitlines() if i < a.page_count else []
        lb = b[i].get_text().splitlines() if i < b.page_count else []
        lines = []
        for d in difflib.ndiff(la, lb):
            if d[:2] in ("- ", "+ ") and d[2:].strip():
                if d[0] == "-":
                    removed += 1
                else:
                    added += 1
                if shown < most:
                    lines.append([d[0], d[2:]])
                    shown += 1
        if lines:
            pages.append({"page": i + 1, "lines": lines})
    versions.compare(path, other, out)
    changed = len(pages)
    return {"pages": pages, "changed": changed, "removed": removed,
            "added": added, "shown": shown, "total": removed + added,
            "out": out}


def booklet(path, out, mode="booklet", paper="auto", gutter=0, creep=0,
            flip_back=False, markups=True):
    """Pages > Booklet / N-up, as the desktop does it (booklet.write): the
    pages laid out for printing in a new PDF at `out` - a fold-and-staple
    booklet, or 2 or 4 pages per sheet. The job isn't changed.
    -> {"sides", "sheets"}."""
    from . import booklet as bk
    if mode not in bk.MODES:
        raise ValueError("Pick a layout: booklet, 2 or 4 pages per sheet.")
    if paper not in bk.PAPER:
        raise ValueError("Pick a sheet size.")
    sides = bk.write(_doc(path), out, mode=mode, paper=paper,
                     gutter=max(0.0, min(144.0, float(gutter))),
                     creep=max(0.0, min(10.0, float(creep))) if mode == "booklet" else 0,
                     flip_back=bool(flip_back), markups=bool(markups))
    return {"sides": sides, "sheets": sides // 2 if mode == "booklet" else sides,
            "out": out}


webapi.CALLS.update({
    "booklet": booklet,
    "compare_text": compare_text,
    "pages_replace": pages_replace,
    "markups_export": markups_export, "markups_import": markups_import,
    "reduce_size": reduce_size,
    "header_footer": header_footer, "bates": bates, "watermark": watermark,
    "flatten_info": flatten_info, "flatten": flatten,
    "stitch_find": stitch_find, "stitch_make": stitch_make,
    "text_find": text_find, "text_replace": text_replace,
    "scans_enhance": scans_enhance, "scan_quality": scan_quality,
})



# ---- Remove Hidden Information (Dec 22) -------------------------------------------

def sanitize(path, out):
    """PDF Management > Remove Hidden Information, as the desktop does it
    (main_window.sanitize): metadata, attached files, scripts, hidden
    text, links and thumbnails go; markups, form entries and QuantiSheet's
    job data stay. Then the cleaned file is checked item by item:
    {"rows": [[status, item, detail]], "failed": [steps], "proof_bad",
    "bad"} plus the saved file."""
    from . import pdfcore2
    doc = _doc(path)
    hid = pdfcore2._has_hidden_text(doc)
    failed = pdfcore2.sanitize(doc, hidden_text=hid) or []
    rows = [list(r) for r in pdfcore2.verify_clean(doc, hidden_text=hid)]
    proof = [r for r in rows if r[1].startswith("Redaction proof")]
    return _save(doc, out, rows=rows, failed=list(failed),
                 hidden_text=bool(hid),
                 proof_bad=any(r[0] != "PASS" for r in proof),
                 bad=any(r[0] != "PASS" for r in rows))



def external_issue(path, out):
    """File > Export > External Issue (strip pricing), as the desktop does
    it (mw_exchange.export_external): a copy for subs, owners and other
    outsiders with QuantiSheet's job data (estimate, prices, margins,
    audit trail, scales) and hidden information left out. The browser's
    takeoff is turned into measurements first, as the desktop would have
    them, so the copy shows the same markups. The job isn't changed.
    Then the copy is opened again and checked: {"left_out": [labels],
    "rows": [[status, item, detail]], "bad", "pages"}."""
    import fitz
    from . import jobdata, pdfcore2, safeio
    doc = webapi._open(path)
    _OPEN.append(doc)
    labels = [label for _n, label in jobdata.describe(doc)]
    try:
        pdfcore2.external_issue(doc, out, allow_unprotected=not doc.is_encrypted)
    except safeio.UnprotectedCopyError as e:
        raise ValueError(str(e))
    copy = fitz.open(out)
    _OPEN.append(copy)
    left = jobdata.names(copy)
    files = max(copy.embfile_count(), pdfcore2._file_streams(copy))
    meta = {k: v for k, v in (copy.metadata or {}).items()
            if k in pdfcore2.PROPERTY_KEYS and v}
    rows = [["PASS" if not left else "FAIL", "Job data (estimate, prices, margins, audit trail)",
             ", ".join(left)],
            ["PASS" if not files else "FAIL", "Attached files",
             f"{files} found" if files else ""],
            ["PASS" if not meta else "FAIL", "Document properties (author, title, software...)",
             ", ".join(sorted(meta))],
            ["PASS" if len(copy) == len(doc) else "FAIL", "Every page is there",
             f"{len(copy)} of {len(doc)}"]]
    # Dec 29: a markup's unit cost, scope and audit record are gone too
    keys = sum(1 for pg in copy for a in (pg.annots() or [])
               for k in pdfcore2.MARKUP_PRIVATE_KEYS
               if copy.xref_get_key(a.xref, k)[0] != "null")
    rows.insert(1, ["PASS" if not keys else "FAIL",
                    "Price and cost fields on markups",
                    f"{keys} found" if keys else ""])
    return {"out": out, "left_out": labels, "rows": rows, "pages": len(copy),
            "bytes": os.path.getsize(out),
            "bad": any(r[0] != "PASS" for r in rows)}



def review_copy(path, out, drawings=True):
    """File > Export > Review Copy (no unit prices), Dec 29 (gap 32), as the
    desktop does it (reviewcopy.make): the drawings with the takeoff
    markups, then a quantity list, with every unit price taken out of the
    file. The browser's takeoff is turned into measurements first. The
    saved copy is opened again and searched for each unit price; when one
    is found the copy is deleted ("bad"). The job isn't changed.
    -> {"out", "lines", "prices", "left_out", "dropped", "rows", "bad",
    "message"}"""
    from . import reviewcopy
    doc = webapi._open(path)
    _OPEN.append(doc)
    r = reviewcopy.make(doc, out, allow_unprotected=not doc.is_encrypted,
                        drawings=bool(drawings))
    r["dropped"] = [list(x) for x in r["dropped"]]
    r["message"] = reviewcopy.message(r, os.path.basename(out))
    return r


webapi.CALLS.update({"sanitize": sanitize, "external_issue": external_issue,
                     "review_copy": review_copy})

for _name, _fn in list(webapi.CALLS.items()):
    if getattr(_fn, "__module__", "") == __name__ and \
            not hasattr(_fn, "__wrapped__"):
        webapi.CALLS[_name] = _closing(_fn)
