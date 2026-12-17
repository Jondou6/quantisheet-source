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


def compare_overlay(path, other, out, open_is_newer=True, max_pages=60):
    """Compare Revisions (overlay.py, as Review > Compare Revisions on a
    computer): the open PDF against another issue of the same set. Sheets
    are paired by sheet number, lined up, and written as a new PDF at
    `out` with the older drawing red, the newer green and each change
    clouded. The open PDF itself is only read. -> {"rows": [{"sheet",
    "what", "changes", "pct"}], "pages", "changed", "left_out"}."""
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
    pairs = overlay.pair_pages(old, new, True)
    left_out = max(0, len(pairs) - int(max_pages))
    results = []
    for i, j, sheet in pairs[:int(max_pages)]:
        r = {"old": i, "new": j, "sheet": sheet, "align": overlay.IDENTITY,
             "changes": [], "changed_pct": 0.0}
        if i is not None and j is not None:
            try:
                r["align"] = overlay.align(old[i], new[j])
                r["changes"], r["changed_pct"] = overlay.changes(
                    old[i], new[j], r["align"])
            except Exception:
                log.exception("comparing %s", sheet)
                r["failed"] = True
        results.append(r)
    # the takeoff a change runs through (Dec 16, a buyer's test): the open
    # PDF's own measurements and the browser's, read on a copy
    affected = []
    try:
        mine = fitz.open(stream=here.tobytes(), filetype="pdf")
        webapi.take_web(mine)
        affected = overlay.affected_takeoff(
            mine, results, "new" if open_is_newer else "old")
        mine.close()
    except Exception:                                     # noqa: BLE001
        log.info("affected takeoff", exc_info=True)
    doc = overlay.overlay_document(old, new, results)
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
                     "pct": round(float(r["changed_pct"]), 1),
                     "page": k + 1})
    doc.save(out, garbage=3, deflate=True)
    pages = doc.page_count
    doc.close()
    there.close()
    return {"rows": rows, "pages": pages, "left_out": left_out,
            "affected": affected,
            "changed": sum(1 for r in rows if r["changes"] or
                           "sheet" in r["what"])}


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


webapi.CALLS.update({
    "text_find": text_find, "text_replace": text_replace,
    "scans_enhance": scans_enhance,
})


for _name, _fn in list(webapi.CALLS.items()):
    if getattr(_fn, "__module__", "") == __name__ and \
            not hasattr(_fn, "__wrapped__"):
        webapi.CALLS[_name] = _closing(_fn)
