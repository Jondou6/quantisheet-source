"""Automatic takeoff for QuantiSheet on the web (Dec 10, Jon: the web
version does AI takeoff in a browser tab).

The desktop's own engines, run in the browser by Pyodide with PyMuPDF,
numpy and OpenCV - nothing is uploaded, and nothing here is a language
model: the sheets' own linework and text are read, as on the desktop.

    auto_info        {path}                 pages, each page's scale
    auto_scale       {path, pages}          Auto Scale rows for the pages
    auto_count_begin {path, page, rect}     Count Symbol: the sample boxed
    auto_count_page  {path, page, ...}      ... looked for on one page
    auto_count_label {path, label}          Count by Label (the words)
    auto_count_add   {path, out, name, picks}
    auto_rooms       {path, page, types, wall_height?, paint_sides?}
                                            rooms, walls, doors, wall paint
    auto_rooms_add   {path, out, picks}
    auto_room_at     {path, out, page, pt, name?}   Auto Area: one tap
    auto_trade       {path, page, kind}     pipes | ducts | steel | legend
    auto_trade_add   {path, out, kind, picks}
    auto_ai_read     {path}                 AI Takeoff: the sheet list
    auto_ai_run      {path, out, pages}     ... taken off, written in
    auto_ai_queue    {path}                 ... what waits for review
    auto_ai_decide   {path, out, decisions} ... accepted / denied
    auto_wall_options {options?}            AI Takeoff's wall choices
    auto_similar_items {path, page}         the sheet's rooms and walls
                                            measured, to pick one from
    auto_similar     {path, page, i}        Find Similar: ones like it
    auto_similar_add {path, out, picks}
    auto_symbols     {path, page}           symbols with no legend or sample
    auto_symbols_add {path, out, picks}

How it fits the web page (web_app/web-auto.js):

* Points and boxes cross the boundary in the browser's PDF coordinates
  (as app/webmarks.py takes them); inside, the engines use page
  coordinates.
* A page's scale is the one set in the browser (carried in the job as
  quantisheet_webmarks.json), else the one the drawing carries. The
  browser's scales are put on the working document so every engine sees
  them the way it sees a desktop scale.
* What is found is listed for review first. Only what the person ticks
  is written, as the same measurements the desktop writes (same method,
  confidence, label and value), into `out`; the page reloads with it.
* A find's results wait here (in this module, in the page's memory)
  until they are added or the next find replaces them.
* Long work is cut into steps the page calls one at a time where it can
  be (a sheet of Auto Scale, a sheet of Count Symbol), so the page shows
  how far it is and can stop. AI Takeoff over a set and the legend count
  are one call each: the page can't repaint until they end, and says so.

Registered into webapi.CALLS.
"""
import base64
import logging
import time

from . import webapi
from .dmoney import c2 as _c2

log = logging.getLogger(__name__)

_S = {}                 # the last find of each tool, kept until it is used
MAX_THUMBS = 400        # hit pictures sent to the page for one count
NEED_SCALE = ("Set this page's scale first: Auto Scale here, or Scale in "
              "the Takeoff column.")


# ---- the job, with the browser's scales on it -------------------------------

def _web_scales(doc):
    """{page: {"ppu", "unit", "name"}} set in the browser for this job."""
    from . import webmarks
    data = webmarks.clean(webmarks.read_embedded(doc) or {})
    out = {}
    if not data:
        return out
    for s in data["scales"]:
        if s["all"]:
            for p in range(doc.page_count):
                out.setdefault(p, s)
    for s in data["scales"]:
        if not s["all"] and s["page"] < doc.page_count:
            out[s["page"]] = s
    return out


def _job(path, pages=None):
    """The job as it is, with the browser's scales set on it (in memory)
    the way the desktop sets a scale - so plan_set, the rooms engine and
    the rest read one scale, wherever it was set. `pages`: only those
    pages' scales are needed (a step that reads one sheet of a big set);
    [] for none."""
    from . import annotate
    doc = webapi._raw(path)
    if pages is not None and not pages:
        return doc
    have = annotate.read_scales(doc)
    for p, s in sorted(_web_scales(doc).items()):
        if pages is not None and p not in pages:
            continue
        h = have.get(p)
        if h and abs(h["ppu"] - s["ppu"]) < 1e-6 and h["unit"] == s["unit"]:
            continue
        annotate.apply_op(doc, annotate.new_op(
            "set_scale", p, ppu=s["ppu"], unit=s["unit"],
            name=s.get("name") or ""), fresh=True)
    return doc


def _scale(doc, pno, pts=None):
    from . import annotate
    sc = annotate.scale_at(doc, pno, pts)
    return sc if sc and sc.get("ppu") else None


def _need_scale(doc, pno):
    sc = _scale(doc, pno)
    if not sc:
        raise ValueError(NEED_SCALE)
    return sc


def _page(doc, page):
    if not isinstance(page, int) or isinstance(page, bool) or \
            not 0 <= page < doc.page_count:
        raise ValueError("No such page.")
    return doc[page]


def _pages(doc, pages):
    """Page indexes from the page's list (None: every page)."""
    if pages is None:
        return list(range(doc.page_count))
    out = []
    for p in pages:
        if isinstance(p, int) and not isinstance(p, bool) and \
                0 <= p < doc.page_count and p not in out:
            out.append(p)
    return out


# ---- coordinates ----------------------------------------------------------------

def _to_web(page, x, y):
    """Page (op) coordinates -> the browser's PDF coordinates."""
    import fitz
    q = fitz.Point(x, y) * ~page.transformation_matrix
    return [_c2(q.x), _c2(q.y)]


def _from_web(page, x, y):
    import fitz
    return fitz.Point(float(x), float(y)) * page.transformation_matrix


def _rect_web(page, rect):
    """An op rect as the browser's [x0, y0, x1, y1], or None."""
    if not rect:
        return None
    a = _to_web(page, rect[0], rect[1])
    b = _to_web(page, rect[2], rect[3])
    return [min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]),
            max(a[1], b[1])]


def _rect_from_web(page, rect):
    import fitz
    if not isinstance(rect, (list, tuple)) or len(rect) != 4:
        raise ValueError("Drag a box first.")
    a, b = _from_web(page, rect[0], rect[1]), _from_web(page, rect[2], rect[3])
    return fitz.Rect(a, b).normalize()


# ---- writing ----------------------------------------------------------------------

def _apply(doc, marks):
    from . import annotate
    n = 0
    for p, kind, payload in marks:
        try:                        # one bad mark mustn't drop the rest
            if annotate.apply_op(doc, annotate.new_op(kind, p, **payload),
                                 fresh=True):
                n += 1
        except Exception:                                 # noqa: BLE001
            log.exception("auto takeoff: %s on page %s not added", kind, p)
    return n


def _save(doc, out, **extra):
    got = webapi._save(doc, out)
    got.update(extra)
    return got


def _name(v, default=""):
    v = "".join(c for c in str(v or "") if c.isprintable()).strip()[:60]
    return v or default


# ---- progress ------------------------------------------------------------------

def tick(text=""):
    """A step of one long call. The browser's Python runs on the page's
    own thread, so the page can't repaint or take a tap until the call
    ends (pausing Python part-way was tried, Dec 10: it stopped the engine
    for good in the browser used for the tests). So long work is cut into
    calls where it can be - a sheet of Auto Scale, a sheet of Count Symbol
    - and where it can't (AI Takeoff over a set, the legend count) the
    page says so before it starts. True: keep going."""
    return True


# ---- what the job has -------------------------------------------------------------

def auto_info(path):
    from . import annotate
    doc = _job(path)
    have = annotate.read_scales(doc)
    scales = {}
    for p, s in have.items():
        scales[str(p)] = {"ppu": s["ppu"], "unit": s.get("unit", "ft"),
                          "name": s.get("name") or ""}
    pending = 0
    try:
        from . import review_queue
        pending = len(review_queue.build(doc, _S.get("ai_res")))
    except Exception:                                     # noqa: BLE001
        log.debug("review queue not read", exc_info=True)
    return {"pages": doc.page_count, "scales": scales, "pending": pending}


# ---- Auto Scale -------------------------------------------------------------------

def auto_scale(path, pages=None):
    """Auto Scale rows for `pages` (the page calls a few pages at a time
    and shows how far it is). Nothing is set here: the page sets the
    rows the person confirms."""
    from . import autoscale
    doc = _job(path, pages)
    want = _pages(doc, pages)
    # no OCR program in the browser: a scanned sheet is read after Make
    # Searchable has given it words
    rows = autoscale.detect(doc, pages=want, use_ocr=False)
    out = []
    for r in rows:
        pg = doc[r["page"]]
        has_text = bool(pg.get_text().strip())
        note = r.get("note") or ""
        if not r.get("ppu") and not has_text:
            note = ("a scanned sheet with no words to read - run Make "
                    "Searchable (OCR) first, then Auto Scale again, or set "
                    "the scale by hand")
        ex = r.get("existing")
        out.append({"page": r["page"], "label": r.get("label") or "",
                    "ppu": r.get("ppu"), "unit": r.get("unit") or "ft",
                    "source": r.get("source") or "",
                    "status": r.get("status") or "none", "note": note,
                    "why": r.get("why") or "",
                    "existing": ex if isinstance(ex, (int, float)) else
                    ((ex or {}).get("ppu") if isinstance(ex, dict)
                     else None)})
    return {"rows": out,
            "presets": [[lab, ppu, unit]
                        for lab, ppu, unit in autoscale.preset_labels()]}


# ---- Count Symbol -----------------------------------------------------------------

def _thumb(doc, hit, pad=6.0, zoom=2.0):
    """A small PNG of a hit, as text for an <img>."""
    import fitz
    page = doc[hit["page"]]
    r = fitz.Rect(hit["rect"]) + (-pad, -pad, pad, pad)
    clip = (r * page.rotation_matrix).normalize() & page.rect
    if clip.is_empty:
        return ""
    k = min(zoom, 96.0 / max(clip.width, clip.height, 1.0))
    pix = page.get_pixmap(matrix=fitz.Matrix(k, k), clip=clip,
                          colorspace=fitz.csGRAY, alpha=False)
    return "data:image/png;base64," + base64.b64encode(
        pix.tobytes("png")).decode("ascii")


def _hit_rows(doc, hits, start, thumbs=True):
    out = []
    for i, h in enumerate(hits):
        page = doc[h["page"]]
        row = {"i": start + i, "page": h["page"],
               "rect": _rect_web(page, h["rect"]),
               "score": h.get("score"), "band": h.get("band") or "high"}
        if thumbs and start + i < MAX_THUMBS:
            try:
                row["img"] = _thumb(doc, h)
            except Exception:                             # noqa: BLE001
                row["img"] = ""
        out.append(row)
    return out


def auto_count_begin(path, page, rect):
    """Count Symbol, step 1: the sample the person boxed on `page`."""
    from . import annotate, autocount
    doc = _job(path, [])
    pg = _page(doc, page)
    r = _rect_from_web(pg, rect)
    if r.width < 3 or r.height < 3:
        raise ValueError("That box is too small - drag it around one "
                         "whole symbol.")
    if r.width > 0.5 * pg.rect.width and r.height > 0.5 * pg.rect.height:
        raise ValueError("That box covers most of the sheet - drag it "
                         "around one symbol only.")
    screen = annotate.from_page(pg, r)
    tpl = autocount.symbol_template(pg, screen)
    _S["count"] = {"tpl": tpl, "hits": [], "page": page,
                   "sample": list(r), "method": None}
    sample = {"page": page, "rect": list(r)}
    return {"sample": _thumb(doc, sample, pad=0.0, zoom=3.0)}


def auto_count_page(path, page, any_angle=False, tag="", mirrors=False):
    """Count Symbol, step 2: the sample looked for on one page. The page
    calls this once per sheet, so it can show how far it is and stop."""
    from . import autocount
    st = _S.get("count")
    if not st or not st.get("tpl"):
        raise ValueError("Box a sample symbol first.")
    doc = _job(path, [])
    _page(doc, page)
    t0 = time.time()
    hits = autocount.find(doc, st["tpl"], pages=[page],
                          any_angle=bool(any_angle), mirrors=bool(mirrors),
                          tag=_name(tag) or None)
    start = len(st["hits"])
    st["hits"] += hits
    return {"hits": _hit_rows(doc, hits, start),
            "seconds": round(time.time() - t0, 1)}


def auto_count_label(path, label, pages=None):
    """Count by Label: every place the words `label` are on the plans
    (title blocks, schedules, legends and notes left out, as on the
    desktop). Sheets with no words are not read here (no OCR program in
    the browser): Make Searchable first."""
    from . import autocount
    label = _name(label)
    if not label:
        raise ValueError("Type the label to count, for example WC-1.")
    doc = _job(path, [])
    info = {}
    hits = autocount.find_by_label(doc, label, use_ocr=False, info=info)
    want = set(_pages(doc, pages))
    hits = [dict(h, score=None, band="high", method="count by label")
            for h in hits if h["page"] in want]
    no_text = sum(1 for p in sorted(want)
                  if not doc[p].get_text().strip())
    _S["count"] = {"tpl": None, "hits": hits, "page": None,
                   "method": "count by label"}
    return {"hits": _hit_rows(doc, hits, 0), "label": label,
            "left_out": info.get("left_out", 0), "no_text": no_text}


def auto_count_add(path, out, name, picks):
    """The ticked hits become count measurements named `name`."""
    from . import autocount
    st = _S.get("count")
    if not st:
        raise ValueError("Nothing was counted yet.")
    doc = _job(path, [])
    name = _name(name, "Count")
    want = {int(i) for i in picks or [] if isinstance(i, int)}
    hits = [h for i, h in enumerate(st["hits"]) if i in want]
    if not hits:
        raise ValueError("Tick at least one to add.")
    if st.get("method") == "count by label":
        marks = autocount.count_marks(hits, group=name, doc=doc)
    else:
        marks = autocount.review_marks(hits, group=name, doc=doc)
    n = _apply(doc, marks)
    _S.pop("count", None)
    return _save(doc, out, added=n, name=name)


# ---- rooms, walls, doors, wall paint ---------------------------------------------

def auto_rooms(path, page, types=None, wall_height=None, paint_sides=2):
    """This page's rooms (floor areas), walls (LF by type), doors (count
    by width) and wall paint, each with how sure the engine is. Nothing
    is added until auto_rooms_add."""
    from . import autotakeoff_review as atr
    doc = _job(path, [page])
    pg = _page(doc, page)
    sc = _need_scale(doc, page)
    kinds = [t for t in (types or ["rooms", "walls", "doors"])
             if t in atr.TYPES]
    if not kinds:
        raise ValueError("Tick what to take off: rooms, walls, doors or "
                         "wall paint.")
    height = None
    if "paint" in kinds:
        try:
            height = float(wall_height)
        except (TypeError, ValueError):
            height = None
        if not height or not 1 <= height <= 100:
            raise ValueError("Type the wall height in feet for wall paint.")
    sides = 1 if str(paint_sides) == "1" else 2
    t0 = time.time()
    cands = atr.collect(doc, page, sc, types=tuple(kinds),
                        wall_height=height, paint_sides=sides)
    _S["rooms"] = {"page": page, "cands": cands}
    rows = []
    for c in atr.review_order(cands):
        rows.append({"id": c["id"], "type": c["type"], "group": c["group"],
                     "value": c["value"], "unit": c["unit"],
                     "conf": c["conf"], "missing": bool(c.get("missing")),
                     "rect": _rect_web(pg, c.get("rect"))})
    return {"rows": rows, "note": atr.low_confidence_note(cands),
            "scale": {"ppu": sc["ppu"], "unit": sc.get("unit", "ft")},
            "seconds": round(time.time() - t0, 1)}


def auto_rooms_add(path, out, picks):
    """picks: [{"id", "group"?}] - the ticked finds, renamed where the
    person typed another item name."""
    from . import autotakeoff_review as atr
    st = _S.get("rooms")
    if not st:
        raise ValueError("Nothing was found yet.")
    doc = _job(path)
    names = {}
    for p in picks or []:
        if isinstance(p, dict) and isinstance(p.get("id"), int):
            names[p["id"]] = _name(p.get("group"))
    cands = []
    for c in st["cands"]:
        if c["id"] not in names or c.get("missing") or not c["kind"]:
            continue
        cands.append(dict(c, state="accepted",
                          group=names[c["id"]] or c["group"]))
    if not cands:
        raise ValueError("Tick at least one to add.")
    n = _apply(doc, atr.marks(cands))
    _S.pop("rooms", None)
    return _save(doc, out, added=n)


def auto_room_at(path, out, page, pt, name=""):
    """Auto Area: the room tapped at `pt` (the browser's coordinates),
    traced to its wall faces and added as an area."""
    from . import annotate, autotakeoff
    from .dmoney import c2 as _c2
    doc = _job(path, [page])
    pg = _page(doc, page)
    op = _from_web(pg, pt[0], pt[1])
    sc = _scale(doc, page, [(op.x, op.y)])
    if not sc:
        raise ValueError(NEED_SCALE)
    try:
        room = autotakeoff.room_at(pg, sc, annotate.from_page(pg, op))
    except autotakeoff.AutoTakeoffError as e:
        raise ValueError(str(e)) from None
    # as the desktop's viewer writes an Auto Area (viewer._room_payload)
    group = _name(name) or room["name"] or ""
    value, unit = room["value"], room["unit"]
    label = f"{_c2(value):,.2f} {unit}"
    if room.get("per_tag"):
        label += f" (per tag; traced {room['traced_value']:,.0f})"
    if room.get("detail_scale"):
        label += f" (at detail scale {room['detail_scale']})"
    if room["name"] and room["name"] != group:
        label = f"{room['name']}: {label}"
    if group:
        label = f"{group}: {label}"
    from . import webmarks
    color = webmarks.color_for("area", group)
    ppts = [annotate.to_page(pg, q) for q in room["pts"]]
    payload = {"pts": [[q.x, q.y] for q in ppts], "color": color,
               "fill": color, "label": label,
               "measure": {"type": "area", "value": round(value, 4),
                           "unit": unit, "group": group,
                           "method": "auto area (tag area)" if
                           room.get("per_tag") else "auto area"}}
    n = _apply(doc, [(page, "add_polygon", payload)])
    return _save(doc, out, added=n, name=group, value=_c2(value),
                 unit=unit, tag_sf=room.get("tag_sf"))


# ---- Trade Takeoff ----------------------------------------------------------------

TRADE = {"pipes": "Pipe, conduit and other runs",
         "ducts": "Ductwork", "steel": "Steel framing",
         "legend": "Fixtures and devices from the legend"}


def _num(v, d=1):
    try:
        return f"{float(v):,.{d}f}"
    except (TypeError, ValueError):
        return ""


def auto_trade(path, page, kind):
    """One Trade Takeoff find on this page (the legend count reads every
    sheet). Rows: {i, name, on (ticked to start), cols: [text]}."""
    from . import tradetakeoff as tt
    if kind not in TRADE:
        raise ValueError("No such trade takeoff.")
    doc = _job(path, None if kind == "legend" else [page])
    pg = _page(doc, page)
    t0 = time.time()
    note = ""
    if kind == "legend":
        rep = {}
        stopped = []

        def progress(k, n, name):
            go = tick(f"Counting {name or 'symbols'} ({k + 1} of {n})")
            if not go:
                stopped.append(1)
            return go
        data = tt.legend_counts(doc, progress=progress, report=rep)
        rows = [{"i": i, "name": f["name"], "on": True,
                 "cols": [str(len(f["hits"])),
                          str(len({h["page"] for h in f["hits"]}))]}
                for i, f in enumerate(data)]
        heads = ["Device / fixture (from the legend)", "Count", "Sheets"]
        if not data:
            note = ("No legend with symbols found (a heading LEGEND or "
                    "SYMBOLS with a picture left of each description).")
        else:
            note = (f"{len(data)} symbol(s), "
                    f"{sum(len(f['hits']) for f in data)} found in all.")
            if stopped:
                note += " Stopped - the rest weren't counted."
            left = rep.get("not_counted") or []
            if left:
                note += (f" Not counted: {len(left)} "
                         f"({'; '.join(str(x[0]) for x in left[:6])}"
                         f"{'...' if len(left) > 6 else ''}).")
        unit = "ea"
    else:
        sc = _need_scale(doc, page)
        unit = sc.get("unit", "ft")
        if kind == "pipes":
            data = tt.mep_runs(pg, sc["ppu"], unit)
            rows = [{"i": i, "name": g["name"], "on": bool(g["suggested"]),
                     "cols": [g["style_name"] +
                              (" - check: too long for the drawing"
                               if g.get("flag") else ""),
                              f"{_num(g['length'])} {unit}",
                              str(len(g["runs"]))]}
                    for i, g in enumerate(data)]
            heads = ["System (type to rename)", "Line style", "Length",
                     "Runs"]
            flagged = sum(1 for g in data if g.get("flag"))
            note = (f"{len(data)} system(s) found; "
                    f"{sum(1 for g in data if g['suggested'])} tagged.")
            if flagged:
                note += (f" {flagged} tagged system(s) not ticked: longer "
                         "than the drawing can hold - check them.")
        elif kind == "ducts":
            data = tt.ducts(pg, sc["ppu"], unit)
            rows = [{"i": i, "name": g["name"], "on": bool(g["tagged"]),
                     "cols": [f"{_num(g['length'])} {unit}",
                              f"{_num(g['sf'], 0)} SF",
                              f"{_num(g['lb'], 0)} lb", f"{g['gauge']} ga"]}
                    for i, g in enumerate(data)]
            heads = ["Duct size", "Length", "Sheet metal", "Weight",
                     "Gauge"]
            tot = sum(g["lb"] for g in data if g["tagged"])
            note = (f"{len(data)} size(s); tagged ductwork "
                    f"{_num(tot, 0)} lb.")
        else:
            data = tt.steel_members(pg, sc["ppu"], unit)
            rows = [{"i": i, "name": g["name"], "on": True,
                     "cols": [str(g["count"]),
                              f"{_num(g['length'])} {unit}",
                              f"{g['lb_ft']:g}", f"{_num(g['lb'], 0)} lb"]}
                    for i, g in enumerate(data)]
            heads = ["Shape", "Members", "Length", "lb/ft", "Weight"]
            lb = sum(g["lb"] for g in data)
            note = (f"{sum(g['count'] for g in data)} member(s), "
                    f"{_num(lb, 0)} lb ({_num(lb / 2000, 2)} tons)."
                    if data else "No shape tags (W12X26 ...) found.")
    _S["trade"] = {"kind": kind, "page": page, "data": data, "unit": unit}
    return {"kind": kind, "heads": heads, "rows": rows, "note": note,
            "seconds": round(time.time() - t0, 1)}


def auto_trade_add(path, out, kind, picks):
    """picks: [{"i", "name"?}] - the ticked rows, renamed where typed."""
    from . import autocount, tradetakeoff as tt
    st = _S.get("trade")
    if not st or st["kind"] != kind:
        raise ValueError("Nothing was found yet.")
    doc = _job(path)
    chosen = []
    for p in picks or []:
        if isinstance(p, dict) and isinstance(p.get("i"), int) and \
                0 <= p["i"] < len(st["data"]):
            g = st["data"][p["i"]]
            chosen.append(dict(g, name=_name(p.get("name")) or g["name"]))
    if not chosen:
        raise ValueError("Tick at least one to add.")
    page, unit = st["page"], st["unit"]
    if kind == "legend":
        marks = []
        for f in chosen:
            marks += autocount.count_marks(f["hits"], f["name"], doc)
    elif kind == "ducts":
        marks = tt.duct_marks(page, chosen, unit)
    elif kind == "steel":
        marks = tt.run_marks(page, chosen, unit, method="auto steel")
    else:
        marks = tt.run_marks(page, chosen, unit)
    n = _apply(doc, marks)
    _S.pop("trade", None)
    return _save(doc, out, added=n, rows=len(chosen))


# ---- AI Takeoff (the whole set) ---------------------------------------------------

def _ai_row(r):
    from . import aitakeoff as ait
    sc = r.get("scale")
    return {"page": r["page"], "number": r.get("number") or "",
            "title": r.get("title") or "",
            "discipline": r.get("discipline") or "",
            "kind": r.get("kind") or "",
            "scale": sc[0] if sc else "",
            "scale_from": r.get("scale_from") or "",
            "engines": list(r.get("engines") or []),
            "what": ", ".join(ait.ENGINE_NAMES.get(e, e)
                              for e in r.get("engines") or []),
            "note": r.get("note") or ""}


def auto_ai_read(path):
    """AI Takeoff, step 1: every sheet's number, title, discipline, scale
    and what would be taken off on it."""
    from . import aitakeoff as ait
    doc = _job(path)

    def progress(i, n):
        if i % 5 == 0:
            return tick(f"Reading sheet {i + 1} of {n}")
        return True
    rows = ait.plan_set(doc, progress)
    _S["ai_rows"] = rows
    _S["ai_pages"] = doc.page_count
    return {"rows": [_ai_row(r) for r in rows],
            "scans": len(ait.ocr_needed(doc))}


def auto_ai_run(path, out, pages=None, sheet_seconds=None, standard=None,
                job=None, limit=None):
    """AI Takeoff, step 2: the ticked sheets taken off and written into
    the job the way the desktop does it - AI measurements dashed with the
    AI badge until accepted, the taken-off quantities in the job for the
    estimate, assemblies set, and nothing already on the drawing added a
    second time."""
    import fitz
    from . import ai_quantities, aitakeoff as ait, assemblies
    doc = _job(path)
    if standard:                    # the job's standard (gap 31)
        from .webapi_auto_ask import _use_standard
        _use_standard(doc, standard)
    rows = _S.get("ai_rows")
    if not rows or _S.get("ai_pages") != doc.page_count:
        rows = ait.plan_set(doc)
        _S["ai_rows"] = rows
        _S["ai_pages"] = doc.page_count
    want = set(_pages(doc, pages))
    rows = [dict(r, engines=r["engines"] if r["page"] in want else [])
            for r in rows]
    engines, ticket = None, None
    if job:                         # one job of the queue (gaps 41, 37)
        from . import ai_queue
        if job not in ai_queue.ids() or job == ai_queue.REVIEW:
            raise ValueError(f"Unknown AI job: {job}")
        cfg = ai_queue.default_cfg()
        if limit is not None:
            cfg[job]["limit"] = float(limit)
        ticket = ai_queue.ticket(job, rows, cfg)
        rows = ai_queue.job_rows(job, rows)
        engines = ticket["engines"]
    if not any(r["engines"] for r in rows):
        raise ValueError("Tick at least one sheet to take off.")
    work = fitz.open("pdf", doc.tobytes())
    ait.strip_ai_marks(work)        # read the drawing, not our marks
    t0 = time.time()

    def step(k, n, text):
        return tick(f"{text} (step {min(k, n)} of {n})")
    try:
        res = ait.run(work, rows, step, sheet_time_limit=sheet_seconds,
                      engines=engines)
    finally:
        work.close()
    try:                            # the rule on every line (Dec 29)
        from . import measure_rules
        measure_rules.stamp(res, doc)
    except Exception:                                     # noqa: BLE001
        log.debug("measuring rules not stamped", exc_info=True)
    marks = [(p, "set_scale", {"ppu": ppu, "unit": unit, "name": label})
             for p, label, ppu, unit in res["scales"]]
    renamed = {}
    try:                            # names used before, applied again
        from . import name_memory
        renamed = name_memory.rename_marks(res["marks"])
        name_memory.rename_result(res, renamed)
    except Exception:                                     # noqa: BLE001
        log.debug("name memory not applied", exc_info=True)
    res["renamed"] = renamed
    zdrop = []
    try:                            # zones drawn on the desktop are kept
        from . import zones
        res["marks"], zdrop = zones.filter_marks(doc, res["marks"])
        zones.filter_result(doc, res, zdrop)
    except Exception:                                     # noqa: BLE001
        log.debug("zones not applied", exc_info=True)
    res["zoned_out"] = len(zdrop)
    drawn = ait.pencil(res["marks"])
    repeats = 0
    try:                            # a second run adds only what is new
        from . import rerun
        sp = rerun.split(doc, drawn)
        repeats = len(sp["previous"])
        drawn = sp["new"] + sp["other"]
    except Exception:                                     # noqa: BLE001
        log.debug("rerun split not applied", exc_info=True)
    new, dup = ait.skip_repeats(doc, drawn)
    repeats += dup
    held = []
    try:                            # never over the person's own takeoff
        from . import takeoff_ask
        new, held = takeoff_ask.guard_own(doc, new)
    except Exception:                                     # noqa: BLE001
        log.debug("own-takeoff guard not applied", exc_info=True)
    kept = 0
    try:                            # decisions made on the last run stay
        from . import rerun
        kept = len(rerun.carry_decisions(_S.get("ai_res"), res)["locked"])
    except Exception:                                     # noqa: BLE001
        log.debug("earlier decisions not carried", exc_info=True)
    _apply(doc, marks)
    n = _apply(doc, new)
    for a in res["assemblies"].values():
        assemblies.set_job_assembly(doc, a)
    took = [r["page"] for r in rows if r.get("engines")]
    stored = 0
    try:
        stored = ai_quantities.store(doc, res, took)
    except Exception:                                     # noqa: BLE001
        log.warning("AI quantities not stored", exc_info=True)
    _S["ai_res"] = res
    _S["ai_took"] = took
    unit = next((r["scale"][2] for r in rows if r["scale"]), "ft")
    stopped = "Stopped before the end." in res.get("problems", [])
    from . import review_queue
    try:
        waiting = len(review_queue.build(doc, res))
    except Exception:                                     # noqa: BLE001
        waiting = 0
    return _save(doc, out, added=n, scales=len(marks), repeats=repeats,
                 stored=stored, stopped=stopped, waiting=waiting,
                 decisions_kept=kept,
                 zoned_out=len(zdrop), renamed=len(renamed),
                 held=len(held),
                 stops=_job_stops(ticket, res),
                 summary=ait.summary_text(rows, res, unit),
                 unfinished=[{"sheet": u.get("sheet"),
                              "engine": u.get("engine"),
                              "why": u.get("why")}
                             for u in res.get("unfinished") or []],
                 seconds=round(time.time() - t0, 1))


def _job_stops(ticket, res):
    """A queue job's stop rules after it ran (ai_queue.after)."""
    if not ticket:
        return []
    from . import ai_queue
    return ai_queue.after(ticket, res)


def _queue(doc):
    from . import annotate, review_queue
    q = review_queue.build(doc, _S.get("ai_res"))
    rows = []
    for i, e in enumerate(q):
        pno = e.get("page")
        rect = None
        m = e.get("mark")
        try:
            if isinstance(pno, int) and 0 <= pno < doc.page_count:
                pg = doc[pno]       # kept: an annotation needs its page
                r = e.get("rect")
                if not r and m is not None:
                    hit = annotate.find_annots(pg, m["ref"])
                    r = list(hit[0].rect) if hit else None
                    del hit
                rect = _rect_web(pg, r) if r else None
        except Exception:                                 # noqa: BLE001
            rect = None
        qty = e.get("qty")
        rows.append({"i": i, "kind": e["kind"], "name": e["name"],
                     "qty": qty if isinstance(qty, (int, float)) else None,
                     "unit": e.get("unit") or "", "page": pno,
                     "sheet": e.get("sheet") or "", "score": e.get("score"),
                     "why": str(e.get("why") or ""),
                     "pending": bool(e.get("pending")),
                     "repeat": bool(e.get("repeat")),
                     "key": _key(e), "rect": rect})
    return q, rows


def _key(e):
    qty = e.get("qty")
    return "|".join([str(e.get("kind")), str(e.get("name")),
                     str(e.get("page")),
                     f"{qty:.3f}" if isinstance(qty, (int, float)) else ""])


def auto_ai_queue(path):
    """What AI Takeoff found that isn't accepted yet, least sure first.
    Items in review are in no total until accepted."""
    doc = _job(path)
    _q, rows = _queue(doc)
    return {"rows": rows, "run_here": _S.get("ai_res") is not None}


def auto_ai_decide(path, out, decisions):
    """decisions: [{"i", "key", "accept": bool, "qty"?}] from
    auto_ai_queue's rows. Accept: the measurement turns solid and joins
    the totals; a CHECK item becomes a taken-off quantity (`qty`: the
    quantity typed for one that has none, or to correct it). Deny: it is
    taken off. One that needs a quantity and has none is skipped."""
    from . import ai_quantities, review_queue
    doc = _job(path)
    q, _rows = _queue(doc)
    res = _S.get("ai_res")
    ses = review_queue.Session(doc, res, who="web", log_path=None)
    done = {"accepted": 0, "denied": 0, "skipped": 0}
    todo = []
    for d in decisions or []:
        if not isinstance(d, dict) or not isinstance(d.get("i"), int) or \
                not 0 <= d["i"] < len(q):
            done["skipped"] += 1
            continue
        e = q[d["i"]]
        if _key(e) != d.get("key"):           # the list moved: not guessed
            done["skipped"] += 1
            continue
        qty = d.get("qty")
        if isinstance(qty, bool) or not isinstance(qty, (int, float)) or \
                not 0 < qty < 1e9:
            qty = None
        todo.append((e, bool(d.get("accept")), qty))
    for e, ok, qty in todo:
        try:
            got = ses.accept(e, qty=qty) if ok else ses.deny(e)
        except Exception:                                 # noqa: BLE001
            log.exception("review decision failed")
            got = None
        if got is None or got is False:
            done["skipped"] += 1
        else:
            done["accepted" if ok else "denied"] += 1
    if res is not None:
        try:
            ai_quantities.store(doc, res, _S.get("ai_took"))
        except Exception:                                 # noqa: BLE001
            log.warning("AI quantities not stored", exc_info=True)
    _q2, rows = _queue(doc)
    return _save(doc, out, left=len(rows), **done)


# ---- the wall choices and Find Similar (Dec 29) ------------------------------

WALL_KEYS = {"height": "ai_wall_height", "existing": "existing_walls",
             "paint_faces": "ai_paint_faces",
             "windows": "ai_untagged_windows", "net": "ai_wall_net",
             "uno": "ai_wall_uno", "rcp": "ai_rcp_ceilings",
             "symbols": "ai_symbols_no_legend"}


def auto_wall_options(path=None, options=None):
    """AI Takeoff's wall choices, as on the desktop (aitakeoff.wall_options):
    the ones given are kept on this device, and all of them returned."""
    from . import aitakeoff as ait, settings, wall_extras
    for k, v in (options or {}).items():
        key = WALL_KEYS.get(k)
        if not key:
            continue
        if k == "height":
            try:
                h = float(v or 0)
            except (TypeError, ValueError):
                raise ValueError("Type the wall height in feet.")
            if h and not 3 <= h <= 40:
                raise ValueError("A wall height is 3 to 40 ft.")
            settings.set(key, h)
        elif k == "existing":
            if v not in wall_extras.MODES:
                raise ValueError("Existing walls: separate, exclude or "
                                 "include.")
            settings.set(key, v)
        else:
            settings.set(key, bool(v))
    got = ait.wall_options()
    got["height"] = got["height"] or 0
    return got


def auto_similar_items(path, page):
    """The rooms (areas) and walls (lengths) measured on this sheet, to
    pick the one to find more like."""
    from . import annotate, similar
    doc = _job(path, [page])
    pg = _page(doc, page)
    rows = []
    for k, it in enumerate(annotate.takeoff_items(doc)):
        if it["page"] != page or it["type"] not in ("area", "length"):
            continue
        if it["type"] == "area":
            pts, _c = similar._vertices(pg, it["ref"])
            if len(pts or []) < 3:
                continue    # wall paint: an area worked out from a line
        rows.append({"i": k, "group": it["group"] or "(no name)",
                     "type": it["type"], "value": it["value"],
                     "unit": it["unit"],
                     "rect": _rect_web(pg, it.get("rect"))})
    return {"rows": rows}


def auto_similar(path, page, i):
    """Find Similar: rooms or walls on this sheet like measurement `i`
    (auto_similar_items), listed for review under its name."""
    from . import annotate, similar
    doc = _job(path, [page])
    pg = _page(doc, page)
    sc = _need_scale(doc, page)
    items = annotate.takeoff_items(doc)
    if not isinstance(i, int) or isinstance(i, bool) or \
            not 0 <= i < len(items) or items[i]["page"] != page:
        raise ValueError("Pick one of this sheet's measurements.")
    t0 = time.time()
    try:
        cands = similar.review_candidates(doc, page, sc, items[i])
    except similar.NothingSimilar as e:
        _S.pop("similar", None)
        return {"rows": [], "none": str(e),
                "seconds": round(time.time() - t0, 1)}
    _S["similar"] = {"page": page, "cands": cands}
    rows = [{"id": c["id"], "type": "similar", "group": c["group"],
             "value": c["value"], "unit": c["unit"], "conf": c["conf"],
             "why": c.get("why", ""), "missing": False,
             "rect": _rect_web(pg, c.get("rect"))}
            for c in sorted(cands, key=lambda c: -c["conf"])]
    return {"rows": rows, "none": "",
            "seconds": round(time.time() - t0, 1)}


def auto_similar_add(path, out, picks):
    """picks: [{"id"}] - the ticked ones, added under the item's name."""
    from . import autotakeoff_review as atr
    st = _S.get("similar")
    if not st:
        raise ValueError("Nothing was found yet.")
    doc = _job(path)
    ids = {p.get("id") for p in picks or [] if isinstance(p, dict)}
    cands = [dict(c, state="accepted") for c in st["cands"]
             if c["id"] in ids]
    if not cands:
        raise ValueError("Tick at least one to add.")
    n = _apply(doc, atr.marks(cands))
    _S.pop("similar", None)
    return _save(doc, out, added=n)


# ---- symbols with no legend (gap 40) ----------------------------------------------

def auto_symbols(path, page):
    """The symbols drawn the same way again and again on this sheet, found
    with no legend or sample (symbolfind.py), named from their shape
    where they are common ones. Nothing is counted until
    auto_symbols_add."""
    from . import annotate, symbolfind
    doc = _job(path, [page])
    pg = _page(doc, page)
    sc = _scale(doc, page)
    per_ft = None
    if sc:
        per_ft = sc["ppu"] / {"ft": 1.0, "in": 1 / 12.0, "m": 3.28084,
                              "yd": 3.0}.get(sc.get("unit", "ft"), 1.0)
    t0 = time.time()
    groups = symbolfind.find(pg, per_ft)
    counted = {i["group"] for i in annotate.takeoff_items(doc)
               if i["page"] == page and i["type"] == "count"}
    groups = [g for g in groups if g["name"] not in counted]
    _S["symbols"] = {"page": page, "groups": groups}
    return {"rows": [{"id": i, "name": g["name"], "n": g["n"],
                      "known": g["known"], "conf": g["conf"],
                      "why": g["why"], "rect": _rect_web(pg, g["sample"])}
                     for i, g in enumerate(groups)],
            "seconds": round(time.time() - t0, 1)}


def auto_symbols_add(path, out, picks):
    """picks: [{"id", "name"?}] - the ticked groups, counted under their
    (renamed) names."""
    from . import autocount
    st = _S.get("symbols")
    if not st:
        raise ValueError("Nothing was found yet.")
    doc = _job(path)
    marks = []
    for p in picks or []:
        if not isinstance(p, dict) or not isinstance(p.get("id"), int) or \
                not 0 <= p["id"] < len(st["groups"]):
            continue
        g = st["groups"][p["id"]]
        hits = [{"page": st["page"], "rect": list(r),
                 "method": "symbols with no legend"} for r in g["rects"]]
        marks += autocount.count_marks(hits, _name(p.get("name"), g["name"]),
                                       doc)
    if not marks:
        raise ValueError("Tick at least one to count.")
    n = _apply(doc, marks)
    _S.pop("symbols", None)
    return _save(doc, out, added=n)


CALLS = {
    "auto_info": auto_info, "auto_scale": auto_scale,
    "auto_count_begin": auto_count_begin, "auto_count_page": auto_count_page,
    "auto_count_label": auto_count_label, "auto_count_add": auto_count_add,
    "auto_rooms": auto_rooms, "auto_rooms_add": auto_rooms_add,
    "auto_room_at": auto_room_at,
    "auto_trade": auto_trade, "auto_trade_add": auto_trade_add,
    "auto_ai_read": auto_ai_read, "auto_ai_run": auto_ai_run,
    "auto_ai_queue": auto_ai_queue, "auto_ai_decide": auto_ai_decide,
    "auto_wall_options": auto_wall_options,
    "auto_similar_items": auto_similar_items, "auto_similar": auto_similar,
    "auto_similar_add": auto_similar_add,
    "auto_symbols": auto_symbols, "auto_symbols_add": auto_symbols_add,
}
# the plan before drawing, questions, undo by step, the second pass and
# the measuring rules (Dec 29; app/webapi_auto_ask.py)
from . import webapi_auto_ask as _ask  # noqa: E402
CALLS.update(_ask.CALLS)
