"""Base Bid & Alternates, Symbol Letters and the Bar Bending Schedule on
the web (Dec 29, gaps 28 to 30; web-parts.js, three tabs of Auto Takeoff).

In the copy inside the iPhone, iPad and Android apps only (build_web_app.py
--store-app, tools/web_modules_store.txt), like the rest of Auto Takeoff:
never in the public web files on quantisheet.com (Jon, Dec 10 2026: no
code public). The same engines as the desktop (bidparts.py,
symbol_mods.py, barbending.py), run on the device.
"""
import logging

from . import webapi
from .dmoney import c2 as _c2

log = logging.getLogger(__name__)


def _doc(path):
    return webapi._raw(path)


def _apply(doc, marks):
    from . import annotate
    n = 0
    for p, kind, payload in marks:
        try:
            if annotate.apply_op(doc, annotate.new_op(kind, p, **payload),
                                 fresh=True):
                n += 1
        except Exception:                                 # noqa: BLE001
            log.exception("%s on page %s not done", kind, p)
    return n


def _sheet(doc, p):
    from . import estlink
    return estlink.sheet_label(doc, p)


# ---- gap 28: base bid and alternates ---------------------------------------------

def _parts_state(doc, data=None):
    from . import bidparts as BP
    data = data or BP.read(doc)
    parts, lines = BP.table(doc, data)
    cs = BP.costs(doc, data, lines)
    from . import annotate
    names = sorted({it.get("group") or it["type"].title()
                    for it in annotate.totals_items(doc, all_parts=True)})
    return {"alternates": data["alternates"], "keep_out": data["keep_out"],
            "sheets": data["sheets"], "items": data["items"],
            "parts": [{"no": no, "name": n} for no, n in parts],
            "lines": lines, "costs": {k: {"cost": v["cost"],
                                          "unpriced": v["unpriced"]}
                                      for k, v in cs.items()},
            "item_names": names,
            "sheet_names": [_sheet(doc, p) for p in range(doc.page_count)]}


def parts_read(path):
    """Everything the Alternates tab shows."""
    return _parts_state(_doc(path))


def parts_read_alternates(path):
    """The alternates the bid form or spec in this PDF lists (not saved)."""
    from . import bidparts as BP
    return {"found": BP.read_alternates(_doc(path))}


def parts_save(path, out, alternates=None, keep_out=None, sheets=None,
               items=None):
    """Save the alternates and the sheet / item tags."""
    from . import bidparts as BP
    doc = _doc(path)
    data = BP.read(doc)
    if alternates is not None:
        data["alternates"] = [BP.clean_alt(a) for a in alternates
                              if isinstance(a, dict) and a.get("no")][:40]
    if keep_out is not None:
        data["keep_out"] = bool(keep_out)
    BP.write(doc, data)
    if sheets is not None or items is not None:
        BP.save_tags(doc, sheets={int(k): v for k, v in
                                  (sheets or {}).items()
                                  if str(k).isdigit() and
                                  int(k) < doc.page_count},
                     items=items or {})
    got = webapi._save(doc, out)
    got.update(_parts_state(doc))
    return got


def parts_find(path):
    """Notes on the drawings that mark alternate work."""
    from . import bidparts as BP
    doc = _doc(path)
    hits = BP.find_on_drawings(doc)
    for h in hits:
        h["sheet"] = _sheet(doc, h["page"])
    return {"hits": hits}


def parts_apply(path, out, hits):
    """Draw the Takeoff Areas and tag the sheets for the ticked notes."""
    from . import bidparts as BP
    doc = _doc(path)
    ok = [h for h in hits or [] if isinstance(h, dict) and
          h.get("kind") in ("area", "sheet") and
          isinstance(h.get("page"), int) and 0 <= h["page"] < doc.page_count
          and isinstance(h.get("box"), list) and len(h["box"]) == 4]
    marks, sheets = BP.suggestion_marks(doc, ok)
    n = _apply(doc, marks)
    if sheets:
        BP.save_tags(doc, sheets=sheets)
    got = webapi._save(doc, out)
    got.update(areas=n, sheets=len(sheets))
    return got


def parts_send(path, out):
    """Each alternate's price onto the proposal; the bid form amounts."""
    from . import bidparts as BP
    doc = _doc(path)
    alts = BP.to_proposal(doc)
    amounts = BP.bid_form_amounts(doc)
    got = webapi._save(doc, out)
    got.update(sent=len([a for a in alts if a.get("bidpart")]),
               amounts={str(k): v for k, v in amounts.items()})
    return got


def parts_export(path):
    from . import bidparts as BP
    return {"rows": BP.rows_for_export(_doc(path))}


# ---- gap 29: symbol letters ----------------------------------------------------------

def letters_plan(path):
    """What each count's letters make it: the moves, summed."""
    from . import symbol_mods as SM
    rows = SM.plan(_doc(path))
    return {"moves": SM.summary(rows), "n": len(rows)}


def letters_apply(path, out, pairs):
    """Move the counts of the ticked [old, new] pairs."""
    from . import symbol_mods as SM
    doc = _doc(path)
    only = {(str(a), str(b)) for a, b in pairs or []
            if isinstance(a, str) and isinstance(b, str)}
    marks = SM.marks(SM.plan(doc), only)
    n = _apply(doc, marks)
    got = webapi._save(doc, out)
    got.update(moved=n)
    return got


# ---- gap 30: bar bending schedule ----------------------------------------------------

def _sched(members, rules=None):
    from . import barbending as BB
    ms = [BB.from_texts(m) for m in members or [] if isinstance(m, dict)]
    return BB.schedule(ms, rules or {})


def bbs_read(path):
    from . import barbending as BB
    return BB.read(_doc(path))


def bbs_from_drawings(path):
    """Members written on the drawings, as rows to type into."""
    from . import barbending as BB
    out = []
    for m in BB.read_doc(_doc(path)):
        out.append({"mark": m["mark"], "kind": m["kind"], "count": 1,
                    "length": _len_text(m["system"], m.get("length")),
                    "width": _len_text(m["system"], m.get("width")),
                    "depth": _len_text(m["system"], m.get("depth")),
                    "bars_text": m.get("bars_text", ""),
                    "links_text": m.get("links_text", ""),
                    "ends": "lap" if m["kind"] == "column" else "straight",
                    "page": m.get("page")})
    return {"members": out}


def _len_text(sysm, v):
    if v in (None, ""):
        return ""
    if sysm == "us":
        ft, inch = divmod(_c2(float(v)), 12)
        return f"{int(ft)}'-{inch:g}\"" if ft else f"{inch:g}\""
    return f"{float(v):g}"


def bbs_from_takeoff(path, members):
    from . import barbending as BB
    doc = _doc(path)
    rows = [m for m in members or [] if isinstance(m, dict)]
    filled = BB.from_takeoff(doc, [BB.from_texts(m) for m in rows])
    out = []
    for m, f in zip(rows, filled):
        m = dict(m)
        if f.get("from_takeoff"):
            m["length"] = _len_text(f["system"], f["length"])
            m["count"] = f["count"]
            m["from_takeoff"] = f["from_takeoff"]
        out.append(m)
    return {"members": out}


def bbs_run(path, out, members, rules=None, add_estimate=False):
    """The schedule, saved with the job (and its weight added to the
    estimate when asked)."""
    from . import barbending as BB
    doc = _doc(path)
    rows = [m for m in members or [] if isinstance(m, dict)][:500]
    s = _sched(rows, rules)
    BB.write(doc, {"members": rows, "rules": rules or {}})
    added = 0
    if add_estimate and s["sizes"]:
        from . import estimate_lines
        added = len(estimate_lines.add(doc, BB.estimate_lines(s)))
    got = webapi._save(doc, out)
    got.update(schedule=s, sheets=BB.sheets(s) if s["bars"] else [],
               added=added)
    return got



# ---- gap 37: where each bid form line comes from ---------------------------------------

def _lines_state(doc, lines):
    from . import bidlines as BL
    from . import annotate
    rs = BL.rows(doc, lines)
    names = sorted({it.get("group") or it["type"].title()
                    for it in annotate.totals_items(doc, all_parts=True)})
    return {"rows": rs, "lines": lines, "summary": BL.summary_text(rs),
            "sources": [[k, BL.NAMES[k]] for k in ("",) + BL.SOURCES],
            "item_names": names}


def lines_read(path, fresh=False):
    """The bid form's lines with their tags (the kept list, or read from
    this PDF when there is none or `fresh`)."""
    from . import bidlines as BL
    doc = _doc(path)
    lines = [] if fresh else BL.read(doc)["lines"]
    return _lines_state(doc, lines or BL.read_lines(doc))


def lines_save(path, out, lines=None, tags=None):
    """Keep the lines and save the tags {key: {source, item, sub, note}}."""
    from . import bidlines as BL
    doc = _doc(path)
    if isinstance(lines, list):
        BL.keep_lines(doc, [x for x in lines if isinstance(x, dict)])
    BL.set_tags(doc, tags if isinstance(tags, dict) else {})
    got = webapi._save(doc, out)
    got.update(_lines_state(doc, BL.read(doc)["lines"]))
    return got

CALLS = {
    "parts_read": parts_read, "parts_read_alternates": parts_read_alternates,
    "parts_save": parts_save, "parts_find": parts_find,
    "parts_apply": parts_apply, "parts_send": parts_send,
    "parts_export": parts_export,
    "letters_plan": letters_plan, "letters_apply": letters_apply,
    "bbs_read": bbs_read, "bbs_from_drawings": bbs_from_drawings,
    "bbs_from_takeoff": bbs_from_takeoff, "bbs_run": bbs_run,
    "lines_read": lines_read, "lines_save": lines_save,
}
