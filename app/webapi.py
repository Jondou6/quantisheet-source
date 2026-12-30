"""The desktop's estimating, for QuantiSheet on the web (web stage W3,
Dec 1, Jon: the web version matches the desktop feature for feature,
except the AI connections, and its numbers match exactly; the automatic
takeoff engines, which ask no AI service, are in app/webapi_auto.py).

The web page runs this module in the browser with Pyodide (Python built
for WebAssembly) and PyMuPDF's WebAssembly build: the same estimate,
assemblies, cost book, bid build-up and export code the desktop runs,
on the same job PDF. Nothing here talks to a server or imports Qt.

The page calls one function, with JSON in and JSON out:

    call(name, args_json) -> json text  {"ok": true, ...} | {"ok": false,
                                         "error": "..."}

    estimate      {path}                 every priced item, totals by kind
    groups        {path}                 the takeoff groups (quantities)
    proposal      {path}                 the proposal's lines and bid
                                         build-up (overhead, profit...)
    assemblies_xlsx {path, out}          the assembly estimate workbook
    estimate_xlsx {path, out}            the estimate (every item) workbook
    proposal_pdf  {path, out}            the proposal PDF
    level_award_info {path, package}, level_award {path, out, package,
    bidder?, price_gaps?}                Generate Client Proposal from
                                         Leveled Award (Dec 23)
    bidform_pages {path, sheet?}         where the bid form is in the PDF
    bidform_fill  {path, out, sheet, pages?, only_form?}
                                         the spreadsheet's prices on the bid
                                         form, with the math check
    bidform_extract {path, out, pages}   the bid form pages as their own PDF
    bidform_link_get {path}              the spreadsheet and pages a filled
                                         bid form was filled from
    ocr_begin, ocr_tiles, ocr_add, ocr_finish, ocr_cancel
                                         Make Searchable (OCR) (app/
                                         webapi_ocr.py)
    security_info, protect, unprotect, split_parts, extract_part, extract_picked
                                         passwords and splitting (app/
                                         webapi_protect.py)
    ask_project   {path, question, name?} Ask the Project: the answer read
                                         from the open PDF, and where
    bidprep_read  {path}                 Bid Prep: bid forms, insurance,
                                         LDs, builder's risk, allowances,
                                         alternates, unit prices, contents
    bidprep_toc / bidprep_untoc {path, out}  contents made clickable / not
    bidprep_packet {path, out, project?, watch_store?} the Bid Prep packet
                                         PDF
    bidprep_read takes watch_store? too: the browser's watch list (the
                                         company's and each book's own;
                                         watchlist.py), the starter list
                                         when none is kept yet
    bidprep_mark {path, out, page, rects, note?}  Mark It in the Book: the
                                         cited sentence highlighted in the
                                         PDF itself
    chat_check {url}                     Team Chat: which chat a webhook is
    chat_card {kind, card, people?, mention?}  {body}: the card's JSON for Chat A,
                                         Chat B or Chat C (chatpost.py)
    ifc_read, ifc_add, ifc_compare, ifc_csv, clash_load, clash_run,
    clash_csv, clash_bcf                 3D Model Quantities and Check
                                         Model Clashes (app/webapi_ifc.py)
    site_photo_page, site_page, site_find, site_quantities, site_add,
    site_export                          Aerial Site Takeoff (app/
                                         webapi_site.py)
    board_list, board_save, board_remove, board_status, board_hit,
    whyus_get, whyus_set, whyus_photo
                                         Bid Board, hit rate, why we lost,
                                         Why Us (app/webapi_bidboard.py)
    leads_* / lead_* / packet_* / packets_list / company_get / _set
                                         Leads and Homeowner Packets
                                         (app/webapi_homeowner.py)

Money comes back as text ("1234.50") so no cent is lost on the way to
JavaScript.
"""
import json
import logging
import os
import traceback
from decimal import Decimal

from .dmoney import c2 as _c2

log = logging.getLogger(__name__)


def _plain(v):
    """JSON-safe: Decimal as text, tuples as lists, the rest as is."""
    if isinstance(v, Decimal):
        return str(v)
    if isinstance(v, dict):
        return {str(k): _plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple, set)):
        return [_plain(x) for x in v]
    if isinstance(v, float):
        return v if v == v and v not in (float("inf"), float("-inf")) else None
    if v is None or isinstance(v, (str, int, bool)):
        return v
    return str(v)


def _old_names():
    """Jobs saved under the old file names (app/oldnames.py) convert on
    open, as on the desktop."""
    try:
        from . import oldnames
        oldnames.install()
    except Exception:                                     # noqa: BLE001
        log.debug("old names not converted", exc_info=True)


def _open(path):
    """The job, with the takeoff made in the browser (carried inside the
    PDF as quantisheet_webmarks.json) turned into measurements exactly as
    the desktop does when it opens the job - so the estimate counts it."""
    import fitz
    if not path or not os.path.isfile(path):
        raise ValueError("No job PDF to read.")
    _old_names()
    doc = fitz.open(path)
    take_web(doc)
    return doc


def take_web(doc):
    """Apply the browser's takeoff inside `doc` (in memory). Returns
    (measurements added, left out)."""
    from . import annotate, webmarks
    data = webmarks.read_embedded(doc)
    if not data:
        return 0, 0
    marks, skipped = webmarks.build(doc, data)
    added = 0
    for pno, kind, payload in marks:
        revised = payload.pop("_revised", False)
        op = annotate.new_op(kind, pno, **payload)
        if annotate.apply_op(doc, op, fresh=True) and kind != "set_scale":
            added += 1
            if revised:          # Slip Sheet's flag, kept on the web (Dec 22)
                for a in annotate.iter_annots(doc[pno]) or []:
                    if annotate.tag_of(a) == op.get("id"):
                        annotate.apply_op(doc, annotate.new_op(
                            "set_annot", pno, target=op["id"],
                            status=annotate.REVISED), fresh=True)
                        break
    webmarks.page_mults(doc, data)
    more, left = webmarks.cutouts(doc, data)
    for pno, kind, payload in more:
        if annotate.apply_op(doc, annotate.new_op(kind, pno, **payload),
                             fresh=True):
            added += 1
    try:
        from . import embfiles
        embfiles.delete(doc, webmarks.EMBEDDED)
    except Exception:                                     # noqa: BLE001
        log.debug("web marks attachment left", exc_info=True)
    return added, skipped + left


# ---- reading -----------------------------------------------------------------

def estimate(path):
    from .estimating import items
    doc = _open(path)
    try:
        est = items.collect(doc)
        keep = ("id", "kind", "code", "desc", "unit", "qty", "unit_cost",
                "total", "parts", "hours", "source", "problem", "net_qty",
                "waste_pct", "group", "price_source", "price_date")
        # the takeoff groups too, priced or not: the web's Estimate shows an
        # unpriced one with an empty unit cost to type in (the desktop's
        # Estimate panel lists every group the same way)
        from . import estimate as E
        groups = [{"name": g["name"], "type": g.get("type", ""),
                   "unit": g.get("unit", ""),
                   "quantity": g.get("adjusted", g.get("quantity", 0)),
                   "unit_cost": g.get("unit_cost") or 0,
                   "code": g.get("code", "")} for g in E.lines(doc)]
        # a group an assembly prices is marked priced_by: the page shows
        # that assembly's row, not a second, $0 takeoff row too (one-click
        # assemblies, Dec 28)
        try:
            from . import estimate_export
            asm = {str(it.get("desc") or "") for it in est["items"]
                   if it.get("kind") == "assembly" and
                   float(it.get("total") or 0)}
            via = estimate_export.priced_by_assembly(
                doc, [g["name"] for g in groups], asm)
            for g in groups:
                if g["name"] in via and not g["unit_cost"]:
                    g["priced_by"] = via[g["name"]]
        except Exception:                                 # noqa: BLE001
            log.debug("assembly-priced groups kept", exc_info=True)
        # Buy Quantities (Dec 22): what to order beside each item
        from . import buyqty
        buy = {}
        try:
            got = buyqty.summary(doc, {(g["name"], g["type"], g["unit"]):
                                       g["quantity"] for g in groups})
            buy = {k: f"{n:,} {u}" for k, (n, u) in got.items()}
        except Exception:                                 # noqa: BLE001
            log.debug("buy quantities left out", exc_info=True)
        # Dec 30: what the total leaves out, and why (Line Sources)
        notinc = []
        try:
            from .estimating import linesource
            notinc = [{"item": x["item"], "why": x["why"], "kind": x["kind"],
                       "amount": float(x["amount"]) if x["amount"] else None}
                      for x in linesource.not_included(doc)]
        except Exception:                                 # noqa: BLE001
            log.debug("not-included list left out", exc_info=True)
        return {"items": [{k: it.get(k) for k in keep} for it in est["items"]],
                "groups": groups, "buy": buy,
                "total": est["total"], "by_kind": est.get("by_kind") or {},
                "not_included": notinc}
    finally:
        doc.close()


def groups(path):
    from . import estimate as est
    doc = _open(path)
    try:
        return {"groups": [{"name": g["name"], "type": g.get("type", ""),
                            "unit": g.get("unit", ""),
                            "quantity": g.get("quantity", 0),
                            "count": g.get("count", 0),
                            "code": g.get("code", "")}
                           for g in est.lines(doc)]}
    finally:
        doc.close()


def proposal(path):
    from . import proposal as P
    doc = _open(path)
    try:
        data = P.read(doc)
        priced = P.price(doc, data)
        return {"settings": {k: data.get(k) for k in
                             ("overhead", "profit", "detail", "client",
                              "project")},
                "lines": priced.get("lines") or [],
                "total": priced.get("total"),
                "steps": priced.get("steps") or [],
                "errors": priced.get("errors") or []}
    finally:
        doc.close()


# ---- files -------------------------------------------------------------------

def assemblies_xlsx(path, out):
    from . import assemblies
    doc = _open(path)
    try:
        assemblies.export_xlsx(doc, out)
        return {"out": out, "bytes": os.path.getsize(out)}
    finally:
        doc.close()


def estimate_xlsx(path, out):
    """Every priced item of the estimate in one sheet, with formulas for
    the line totals and the grand total (money as numbers to the cent)."""
    import openpyxl
    from openpyxl.styles import Font
    est = estimate(path)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Estimate"
    head = ["Code", "Item", "Kind", "Qty", "Unit", "Unit cost", "Total",
            "Source", "Price source", "Price date"]
    ws.append(head)
    for c in ws[1]:
        c.font = Font(bold=True)

    def safe(v):
        # text as text: openpyxl writes it as a string, so +, - and @ are
        # never read as formulas; only "=" needs marking (below). A "'"
        # put in front showed in Excel as a stray ' (chief, Dec 16)
        return str(v or "")

    from . import dmoney, rounding
    for i, it in enumerate(est["items"], start=2):
        # the quantity as the estimate prices it (rounding.money_qty, as
        # estimate.lines does), so Excel's sum is the app's total to the
        # cent (Chief, Dec 2: =Qty*UnitCost on the unrounded quantity
        # summed $0.16 high); an item priced some other way (an assembly's
        # parts) keeps its total as a number
        qty = rounding.money_qty(dmoney.D(it["qty"] or 0))
        uc = dmoney.D(it["unit_cost"] or 0)
        total = dmoney.cents(dmoney.D(it["total"] or 0))
        same = dmoney.cents(qty * uc) == total
        ws.append([safe(it["code"]), safe(it["desc"]), it["kind"],
                   float(qty), safe(it["unit"]), float(uc),
                   f"=ROUND(D{i}*F{i},2)" if same else float(total),
                   safe(it.get("source")), safe(it.get("price_source")),
                   it.get("price_date") or ""])
    n = len(est["items"]) + 1
    # text starting with "=" stays text (a quote prefix, which Excel
    # doesn't show), not a formula
    for row in ws.iter_rows(min_row=2, max_row=n):
        for c in row:
            if c.column != 7 and isinstance(c.value, str) and c.value[:1] == "=":
                c.data_type = "s"
                c.quotePrefix = True
    ws.append(["", "Total", "", "", "", "", f"=SUM(G2:G{n})", "", "", ""])
    ws.cell(row=n + 1, column=2).font = Font(bold=True)
    # the bid on top: overhead, profit, tax... and the bid total, as the
    # proposal prices it (chief's buyer test, Dec 16)
    doc = _open(path)
    try:
        from . import proposal
        bid = proposal.bid_buildup(doc)
    except Exception:                                     # noqa: BLE001
        bid = []
    finally:
        doc.close()
    if bid:
        ws.append([])
        for label, amt in bid:
            ws.append(["", label, "", "", "", "", float(amt), "", "", ""])
        ws.cell(row=ws.max_row, column=2).font = Font(bold=True)
        ws.cell(row=ws.max_row, column=7).font = Font(bold=True)
    for row in ws.iter_rows(min_row=2):
        row[5].number_format = "$#,##0.00"
        row[6].number_format = "$#,##0.00"
    for col, w in zip("ABCDEFGHIJ", (12, 40, 10, 12, 8, 12, 14, 30, 30, 12)):
        ws.column_dimensions[col].width = w
    wb.save(out)
    return {"out": out, "bytes": os.path.getsize(out), "items": n - 1}


def proposal_pdf(path, out):
    """The proposal PDF with the company's details. With no company name
    saved yet it says so (need_company): the page opens Create Proposal,
    where the name, logo, address and signer are typed once, instead of
    handing over a one-line "Your Company" proposal (chief's buyer test,
    Dec 16)."""
    from . import proposal as P
    blank = not P.company().get("name", "").strip()
    doc = _open(path)
    try:
        pdf = P.make_pdf(doc, P.read(doc))
        pdf.save(out)
        pdf.close()
        return {"out": out, "bytes": os.path.getsize(out),
                "need_company": blank}
    finally:
        doc.close()


def set_price(path, out, name, mtype, unit, **values):
    """A takeoff group's price, as the desktop's Estimate panel sets it
    (unit_cost, waste, multiplier, code, cost_type), written into the job
    and saved to `out`. The browser's takeoff inside the job is left as it
    is (it isn't turned into measurements here)."""
    import fitz
    from . import estimate as est
    if not path or not os.path.isfile(path):
        raise ValueError("No job PDF to read.")
    allowed = {k: v for k, v in values.items()
               if k in ("unit_cost", "waste", "multiplier", "code",
                        "cost_type")}
    _old_names()
    doc = fitz.open(path)
    try:
        est.set_price(doc, name, mtype, unit, **allowed)
        doc.save(out, garbage=1, deflate=True)
    finally:
        doc.close()
    return {"out": out, "bytes": os.path.getsize(out)}


# ---- Estimating Link link (Dec 12) --------------------------------

def estlink(path, by_sheet=True):
    """The takeoff items with their Job Cost phase / item (the job's mapping),
    the rows Job Cost gets, what isn't mapped yet and the rows as paste text."""
    from . import estlink as SE
    doc = _open(path)
    try:
        items = []
        for g in SE.groups(doc, by_sheet=False):
            m = SE.suggest(g["group"], g["csi"], doc)
            items.append({"group": g["group"], "unit": g["unit"],
                          "quantity": round(g["quantity"], 4),
                          "phase": m["phase"], "item": m["item"],
                          "desc": m["desc"]})
        rows, missing = SE.rows(doc, "", by_sheet=bool(by_sheet))
        for r in rows:
            r.pop("Open in QuantiSheet", None)   # no desktop link on the web
        return {"items": items, "rows": rows, "missing": missing,
                "paste": SE.paste_text(rows)}
    finally:
        doc.close()


def estlink_map(path, out, maps):
    """Save the phase / item of each takeoff item ([{group, phase, item,
    desc}]) into the job."""
    from . import estlink as SE
    if not isinstance(maps, list):
        raise ValueError("Nothing to save.")
    doc = _raw(path)
    try:
        for m in maps[:2000]:
            if isinstance(m, dict) and m.get("group"):
                SE.set_mapping(m["group"], m.get("phase"), m.get("item"),
                               m.get("desc") or "", doc=doc, company=False)
        return _save(doc, out)
    finally:
        doc.close()


def estlink_file(path, out, by_sheet=True):
    """The Estimating Link workbook (or CSV when `out` ends .csv)."""
    from . import estlink as SE
    doc = _open(path)
    try:
        n, missing = SE.write(out, doc, "", by_sheet=bool(by_sheet))
    finally:
        doc.close()
    return {"out": out, "bytes": os.path.getsize(out), "rows": n,
            "missing": missing}


def estlink_find(path, ref):
    """Find Estimate Line: the sheet and markup outlines (page
    coordinates, unrotated) of the item a QS ref names."""
    import fitz
    from . import annotate
    from . import estlink as SE
    doc = _open(path)
    try:
        g = SE.find(doc, ref)
        if g is None:
            return {"found": False, "ref": SE.parse_ref(ref)}
        pages = sorted({p for p, _r in g["refs"] if isinstance(p, int)})
        page = g["page"] if g["page"] in pages else (pages[0] if pages
                                                     else 0)
        rects = []
        pg = doc[page]          # kept: its annotations die with it
        for p, r in g["refs"]:
            if p != page:
                continue
            for a in annotate.find_annots(pg, r):
                rr = fitz.Rect(a.rect)
                rects.append([_c2(rr.x0), _c2(rr.y0),
                              _c2(rr.x1), _c2(rr.y1)])
        return {"found": True, "ref": SE.parse_ref(ref), "group": g["group"],
                "page": page, "pages": pages, "rects": rects,
                "label": SE.sheet_label(doc, page),
                "quantity": round(g["quantity"], 4), "unit": g["unit"]}
    finally:
        doc.close()


# ---- bid tools (web stage W4) ---------------------------------------------------

def _save(doc, out):
    doc.save(out, garbage=1, deflate=True)
    return {"out": out, "bytes": os.path.getsize(out)}


def _raw(path):
    """The job as it is (the browser's takeoff left inside it): for
    writing a decision or a board back into the job."""
    import fitz
    if not path or not os.path.isfile(path):
        raise ValueError("No job PDF to read.")
    _old_names()
    return fitz.open(path)


def spec_checklist(path, spec, front_end=False):
    """Bid-Day Spec Checklist: what the spec book requires that the job's
    takeoff never counted, with the decisions kept in the job."""
    import fitz
    from . import specgap
    if not spec or not os.path.isfile(spec):
        raise ValueError("Open the spec book first.")
    doc = _open(path)
    sp = fitz.open(spec)
    try:
        rep = specgap.checklist(doc, sp, front_end=bool(front_end))
        rows = [{k: r.get(k) for k in ("section", "title", "division",
                                        "text", "kind", "page", "counted",
                                        "maybe", "by", "decision", "note")}
                for r in rep["rows"]]
        return {"rows": rows, "summary": specgap.summary(rep),
                "empty": [{k: s.get(k) for k in ("number", "title",
                                                  "division", "start")}
                          for s in rep["empty"]],
                "open": rep["open"], "decided": rep["decided"],
                "counted": rep["counted"], "total": rep["total"]}
    finally:
        sp.close()
        doc.close()


def spec_decide(path, out, section, text, decision="", note=""):
    from . import specgap
    doc = _raw(path)
    try:
        specgap.decide(doc, {"section": section, "text": text}, decision,
                       note)
        return _save(doc, out)
    finally:
        doc.close()


def prebid_check(path):
    """Pre-bid Checklist: sheets reviewed, markups and revision clouds
    accounted for."""
    from . import prebid
    doc = _open(path)
    try:
        rep = prebid.check(doc)
        return {"ok_to_lock": rep.ok, "counts": rep.counts(),
                "unreviewed": [{"page": s["page"], "sheet": s["sheet"]}
                               for s in rep.unreviewed_sheets],
                "open_markups": [{k: m.get(k) for k in ("page", "label")}
                                 for m in rep.open_markups][:500],
                "clouds": [{k: c.get(k) for k in ("page", "label")}
                           for c in rep.unaccounted_clouds][:500]}
    finally:
        doc.close()


def coverage_status(path, second=None, over=None):
    """Coverage Map and Second Check (Dec 22): every sheet's status (green
    reviewed, amber in progress, red nothing taken off), how much of its
    drawing is under takeoff and the taken-off boxes (as fractions of the
    page, for the page's own thumbnail), who reviewed and who checked."""
    import fitz
    from . import annotate, coverage, settings
    if second is not None:
        settings.set("second_check_required", bool(second))
    if over is not None:
        settings.set("second_check_over", float(over or 0))
    doc = _open(path)
    try:
        rows = coverage.status(doc)
        boxes = {}
        for it in annotate.takeoff_items(doc):
            r = fitz.Rect(it["rect"])
            pr = doc[it["page"]].rect
            if pr.width and pr.height:
                boxes.setdefault(it["page"], []).append(
                    [round((r.x0 - pr.x0) / pr.width, 4), round((r.y0 - pr.y0) / pr.height, 4),
                     round(r.width / pr.width, 4), round(r.height / pr.height, 4)])
        for r in rows:
            r["coverage"] = round(r["coverage"], 4)
            r["boxes"] = boxes.get(r["page"], [])[:400]
        return {"rows": rows, "title_block": coverage.TITLE_BLOCK,
                "second": coverage.second_check_required(),
                "second_on": bool(settings.get("second_check_required", False)),
                "over": float(settings.get("second_check_over", 0) or 0)}
    finally:
        doc.close()


def coverage_mark(path, out, pages, action, by=""):
    """Mark sheets reviewed (or not), or give them their second check (or
    take it off). A second check by the sheet's own reviewer is refused,
    as on the desktop; the refusals come back."""
    from . import coverage, prebid
    doc = _open(path)
    try:
        done, refused = 0, []
        for p in pages or []:
            p = int(p)
            if not 0 <= p < doc.page_count:
                continue
            try:
                if action == "reviewed":
                    prebid.set_reviewed(doc, p, True, by=by or None)
                elif action == "unreviewed":
                    prebid.set_reviewed(doc, p, False)
                elif action == "checked":
                    coverage.set_checked(doc, p, True, by=by or None)
                elif action == "unchecked":
                    coverage.set_checked(doc, p, False)
                else:
                    raise ValueError("Unknown action.")
                done += 1
            except coverage.CheckError as e:
                refused.append(str(e))
        return dict(_save(doc, out), done=done, refused=refused)
    finally:
        doc.close()


def revisions(path, other, newer_is_open=False):
    """Revision Quantity Tracker: the other set lined up against this job,
    each changed sheet's quantity and bid price change. Sheets are
    measured from their own takeoff (AI Takeoff isn't in the web version:
    a sheet without takeoff on both versions is reported as not measured,
    and the total says it's incomplete)."""
    import fitz
    from . import revqty
    if not other or not os.path.isfile(other):
        raise ValueError("Open the other set first.")
    job = _open(path)
    oth = fitz.open(other)
    take_web(oth)
    try:
        rate = revqty.rates(job)
        old, new = (oth, job) if newer_is_open else (job, oth)
        # AI Takeoff is left out of the web version (Jon, Dec 1: everything
        # except AI): a sheet without its own takeoff on both sets is
        # reported as not measured, and the total says it's incomplete
        def ai(d, p):
            return {}, "no takeoff on both versions (AI Takeoff is desktop only)"
        rep = revqty.track(old, new, rate=rate, measure_ai=ai)
        sheets = []
        for s in rep["sheets"]:
            sheets.append({"sheet": s["sheet"], "status": s["status"],
                           "source": s["source"], "why": s["why"],
                           "line": revqty.line(s), "dollars": s["dollars"],
                           "rows": s["rows"], "old": s["old"],
                           "new": s["new"]})
        return {"summary": revqty.summary(rep), "sheets": sheets,
                "dollars": rep["dollars"], "unmeasured": rep["unmeasured"],
                "changed": rep["changed"], "same": rep["same"]}
    finally:
        oth.close()
        job.close()


def level_packages(path):
    from .estimating import bidday, levelboard as LB
    doc = _open(path)
    try:
        trades = LB.trades(doc)
        from . import csi
        return {"packages": bidday.packages(doc),
                "trades": [{"division": d, "title": csi.DIVISIONS.get(
                    d, "Uncoded items") if d else "Uncoded items",
                    "groups": len(g)} for d, g in sorted(trades.items())]}
    finally:
        doc.close()


def level_new(path, out, division, spec=None):
    """A Leveling Board package for one trade from the takeoff (and the
    spec book's items for that trade, when given)."""
    import fitz
    from .estimating import levelboard as LB
    # the scope from the takeoff as the desktop counts it (the browser's
    # takeoff included); the board written into the job as it is, so the
    # browser's takeoff stays the browser's
    seen = _open(path)
    doc = _raw(path)
    sp = fitz.open(spec) if spec and os.path.isfile(spec) else None
    try:
        sheet = LB.scope_sheet(seen, division, sp)
        pkg = LB.start_board(doc, sheet)
        got = _save(doc, out)
        got["package"] = pkg
        return got
    finally:
        if sp is not None:
            sp.close()
        seen.close()
        doc.close()


def level_quote(path, out, package, quote):
    """A sub's quote PDF read onto the board."""
    from .estimating import levelboard as LB
    if not quote or not os.path.isfile(quote):
        raise ValueError("No quote file.")
    doc = _raw(path)
    try:
        res = LB.import_quote(doc, package, quote)
        got = _save(doc, out)
        got["imported"] = res
        return got
    finally:
        doc.close()


def level_folder(root, out=None, path=None):
    """Whole Bid Folder (Dec 21): every trade's quotes under `root` (the
    page wrote the picked folder there, a subfolder per trade) leveled,
    one Excel file per trade in `out`. The job PDF isn't needed. Returns
    the report with each trade's "xlsx" path for the page to download."""
    from . import level_folder as LF
    return LF.level(root, out or root.rstrip("/") + "-leveled")


def level_board(path, package):
    """The board (rows x bidders, colours, plugs, leveled low) and the
    quotes read against the whole takeoff (Gaps vs my takeoff)."""
    from .estimating import levelboard as LB, subgaps
    doc = _open(path)
    try:
        b = LB.board(doc, package)
        found = subgaps.gaps(doc, package)
        return {"board": b, "gaps": [dict(f, text=subgaps.text(f))
                                     for f in found],
                "gap_summary": subgaps.summary(found)}
    finally:
        doc.close()


def level_cell(path, out, package, bidder, row_id, status, amount=None):
    from .estimating import levelboard as LB
    doc = _raw(path)
    try:
        LB.set_status(doc, package, bidder, row_id, status, amount)
        return _save(doc, out)
    finally:
        doc.close()


def level_award_info(path, package):
    """Generate Client Proposal from Leveled Award on the web (Dec 23): the
    bidders and who would be awarded (the one in the estimate, else the
    leveled low)."""
    from .estimating import levelboard as LB
    doc = _open(path)
    try:
        b = LB.board(doc, package)
        return {"awarded": LB.awarded(doc, package), "low": b["low"],
                "bidders": [{"name": x["name"],
                             "total": f"{_c2(x['total']):.2f}",
                             "gaps": x["gaps"],
                             "unpluggable": x["unpluggable"]}
                            for x in b["bidders"]]}
    finally:
        doc.close()


def level_award(path, out, package, bidder=None, price_gaps=False):
    """The award into the estimate and the proposal's details filled from
    the board (levelboard.award_to_proposal), written into the job; the
    page then opens Create Proposal. With price_gaps the plugs are worked
    out on the takeoff as the desktop counts it (the browser's included);
    the job is written as it is, so the browser's takeoff stays the
    browser's."""
    from .estimating import bidday, levelboard as LB
    seen = _open(path)
    doc = _raw(path)
    try:
        if price_gaps:
            plugs = {r["id"]: r["plug"] for r in LB.board(seen, package)["rows"]
                     if r["plug"] is not None}
            sheet = bidday.load(doc, package)
            if sheet is not None:
                for row in sheet["scope"]:
                    if row["id"] in plugs and not row.get("plug"):
                        row["plug"] = f"{_c2(plugs[row['id']]):.2f}"
                bidday.save(doc, bidday.new_sheet(package, sheet["scope"],
                                                  sheet["bidders"]))
        got = LB.award_to_proposal(doc, package, bidder or None,
                                   bool(price_gaps))
        res = _save(doc, out)
        res.update(bidder=got["bidder"], total=f"{_c2(got['total']):.2f}",
                   notes=got["notes"], alternates=len(got["alternates"]))
        return res
    finally:
        seen.close()
        doc.close()


# ---- estimate settings (web stage W5) --------------------------------------

PROPOSAL_FIELDS = ("client", "attention", "client_address", "project",
                   "project_address", "number", "date", "valid_days",
                   "detail", "tax", "overhead", "profit", "scope",
                   "inclusions", "exclusions", "qualifications", "terms",
                   # Dec 11: the Why Us section (whyus.py)
                   "show_whyus", "why_us")


def proposal_get(path):
    from . import proposal as P
    doc = _raw(path)
    try:
        data = P.read(doc)
        return {"fields": {k: data.get(k) for k in PROPOSAL_FIELDS}}
    finally:
        doc.close()


def proposal_set(path, out, fields):
    """The proposal's details and markups (overhead, profit, tax...),
    written into the job as the desktop's Create Proposal does."""
    from . import proposal as P
    if not isinstance(fields, dict):
        raise ValueError("fields must be an object")
    doc = _raw(path)
    try:
        data = P.read(doc)
        for k, v in fields.items():
            if k not in PROPOSAL_FIELDS:
                continue
            if k in ("tax", "overhead", "profit"):
                v = float(P._num(v, 0.0))
                if not 0 <= v <= 1000:
                    raise ValueError(f"{k} must be between 0 and 1000 %")
            elif k == "valid_days":
                v = int(float(v or 0))
            elif k == "show_whyus":
                v = v not in (False, 0, "0", "false", "no", "")
            else:
                v = str(v or "")[:5000]
            data[k] = v
        P.write(doc, data)
        return _save(doc, out)
    finally:
        doc.close()


def line_add(path, out, desc, qty=1, unit="ls", code="", cost_type="",
             mat=0, lab=0, eqp=0, sub=0):
    """An added estimate line (not from the takeoff), as the desktop's
    Estimate panel adds one."""
    from . import estimate_lines as EL
    doc = _raw(path)
    try:
        ids = EL.add(doc, [EL.new_line(desc=str(desc)[:200], qty=qty,
                                       unit=unit, code=code,
                                       cost_type=cost_type, mat=mat,
                                       lab=lab, eqp=eqp, sub=sub,
                                       source="web")])
        got = _save(doc, out)
        got["id"] = ids[0]
        return got
    finally:
        doc.close()


def line_delete(path, out, ids):
    from . import estimate_lines as EL
    doc = _raw(path)
    try:
        EL.delete(doc, list(ids or []))
        return _save(doc, out)
    finally:
        doc.close()


# ---- Bid Prep (bidprep.py, Dec 8, Roger) ------------------------------------

def _watch(doc, watch_store):
    """The watch list this book is read with (Dec 15): the company's and
    this book's own, from the browser's store; the starter list when the
    browser keeps none yet."""
    from . import cite, watchlist
    fp = cite.fingerprint(doc)
    store = watch_store if isinstance(watch_store, dict) else \
        watchlist.default_store()
    return fp, watchlist.for_book(store, fp)


def bidprep_read(path, watch_store=None):
    """Bid Prep: the open spec book's bid forms, insurance, liquidated
    damages, builder's risk, allowances, alternates and unit prices,
    each with its pages, and its contents pages; each line cited (its
    section, the sentence and its boxes on the page); the watch list's
    entries read on every page."""
    from . import bidprep, watchlist
    doc = _raw(path)
    try:
        fp, watch = _watch(doc, watch_store)
        out = bidprep.plain(bidprep.read(doc, watch=watch))
        out["book"] = fp
        out["watch_list"] = watch
        out["watch_starter"] = watchlist.STARTER
        out["watch_needs"] = watchlist.NEEDS
        return out
    finally:
        doc.close()


def bidprep_mark(path, out, page, rects, note=""):
    """Mark It in the Book: the cited sentence highlighted in the PDF
    (titled Bid Prep, the citation as its note)."""
    from . import cite
    doc = _raw(path)
    try:
        an = cite.mark(doc, int(page), [[float(x) for x in r]
                                        for r in rects or []], note)
        if an is None:
            raise ValueError("That line has no place on the page to mark.")
        return _save(doc, out)
    finally:
        doc.close()


def bidprep_toc(path, out):
    """Make the contents rows open their sections (real PDF links)."""
    from . import bidprep
    doc = _raw(path)
    try:
        got = bidprep.toc_links(doc)
        return dict(got, **_save(doc, out))
    finally:
        doc.close()


def bidprep_untoc(path, out):
    from . import bidprep
    doc = _raw(path)
    try:
        n = bidprep.remove_toc_links(doc)
        return dict({"removed": n}, **_save(doc, out))
    finally:
        doc.close()


def bidprep_packet(path, out, project="", watch_store=None):
    """The Bid Prep packet PDF: the cover, then the pages found (the
    cited sentences highlighted on them)."""
    from . import bidprep
    doc = _raw(path)
    try:
        _fp, watch = _watch(doc, watch_store)
        rep = bidprep.read(doc, watch=watch)
        bidprep.packet_pdf(doc, rep, out, project)
        return {"out": out, "bytes": os.path.getsize(out),
                "text": bidprep.text(rep, project)}
    finally:
        doc.close()


def rfi_pin(path, out, page, x, y, fields=None):
    """New RFI Here on the web: a pin at PDF.js's point (x, y) - PDF space,
    origin at the bottom left - on page `page` (0-based), and its RFI,
    linked, in the job's RFI log (the desktop's own, app/rfilog.py)."""
    import fitz
    from . import rfilog
    doc = _raw(path)
    try:
        pno = int(page)
        if not 0 <= pno < doc.page_count:
            raise ValueError("No such page.")
        pt = fitz.Point(float(x), float(y)) * \
            doc[pno].transformation_matrix
        f = {k: v for k, v in (fields or {}).items()
             if k in ("title", "question", "assigned", "due", "spec",
                      "ball_in_court", "cost_impact", "schedule_impact",
                      "notes", "chat")}
        if not str(f.get("title") or "").strip():
            f["title"] = (str(f.get("question") or "").strip()
                          .splitlines() or ["Question"])[0][:120]
        it = rfilog.add_pin(doc, pno, (pt.x, pt.y), source="web", **f)
        return dict({"number": it["number"], "page": pno,
                     "sheet": it.get("sheet", ""), "id": it["id"]},
                    **_save(doc, out))
    finally:
        doc.close()


def rfi_list(path):
    """The job's RFI and submittal log, for the web's RFI list: each
    item's number, title, sheet, page, status, due, and whether it has a
    pin to go to."""
    from . import annotate, rfilog
    doc = _raw(path)
    try:
        rows = []
        for it in rfilog.items(doc):
            pno = it.get("page")
            pin = False
            if isinstance(pno, int) and 0 <= pno < doc.page_count and \
                    isinstance(it.get("markup"), dict):
                pin = bool(annotate.find_annots(doc[pno], it["markup"]))
            rows.append({k: it.get(k, "") for k in (
                "id", "number", "kind", "title", "sheet", "status", "due",
                "assigned")} | {"page": pno, "pin": pin,
                               "overdue": rfilog.is_overdue(it)})
        return {"items": rows}
    finally:
        doc.close()


# ---- Team Chat (chatpost.py, Dec 12): the desktop's cards, built here and
# sent by the page (web-chat.js) straight to the channel's webhook

def chat_check(url):
    """Which chat a webhook address is for, or why it can't be used."""
    from . import chatpost
    return {"kind": chatpost.kind_of(url), "why": chatpost.why_not(url)}


def chat_card(kind, card, people=None, mention="", link_base=""):
    """The JSON for a channel of that kind. card: {type: "rfi_new" |
    "update" | "test", job, ...}: the same card the desktop posts."""
    from . import chatpost
    c = {"link_base": link_base or chatpost.LINK_BASE}
    t = card.get("type")
    job = card.get("job") or ""
    if t == "rfi_new":
        rec = {"_no": card.get("number", ""), "_id": card.get("id", ""),
               "subject": card.get("title", ""),
               "question": card.get("question", ""),
               "to": card.get("assigned", ""), "due": card.get("due", ""),
               "drawing": card.get("sheet", ""), "status": "Open",
               "pdf_rfi": {"file": card.get("file", ""),
                           "page": card.get("page")}}
        m = chatpost.record_card("rfi_new", job, "rfi", rec, c)
        # no Project Center on the web: the drawing is the place to answer
        m["buttons"] = [b for b in m["buttons"] if b[0] == "Open on Drawing"]
    elif t == "test":
        m = chatpost.test_card({"events": card.get("events") or [],
                                "jobs": card.get("jobs") or []})
    else:
        pg = card.get("page")
        m = chatpost.update_card(card.get("kind") or "note", job,
                                 card.get("text", ""), card.get("sheet", ""),
                                 pg, card.get("file", ""),
                                 card.get("who") or (), c)
    # wrapped: the call's own "ok" must not go into the chat's JSON
    # (Chat C refuses a field it doesn't know)
    return {"body": chatpost.payload(kind, m, people or {}, mention)}
# ---- Ask the Project (askproject.py; on the web Dec 11) ---------------------

_ASK = {"key": None, "chunks": None, "pages": 0, "facts": None}


def ask_project(path, question, name=""):
    """Ask the Project on the open PDF: the answer read out of its pages
    (the figure, its sentence and its page; "left blank for the bidder";
    or "not stated"), the best other passages, and what was searched.
    No AI here: the answer is found by reading the text, on this device.
    The pages' text is kept between questions about the same file."""
    import hashlib
    from . import askproject as ap
    with open(path, "rb") as f:
        key = (hashlib.sha1(f.read()).hexdigest(), name)
    if _ASK["key"] != key:
        doc = _raw(path)
        try:
            if doc.needs_pass:
                doc.authenticate("")
            _ASK.update(key=key, pages=doc.page_count, facts=None,
                        chunks=ap.sources(doc, None, name or "this PDF"))
        finally:
            doc.close()
    from . import bidfacts
    if _ASK["facts"] is None and bidfacts.for_questions(question):
        # a bid-day question: the same facts Bid Prep shows, read once
        from . import bidprep
        doc = _raw(path)
        try:
            _ASK["facts"] = (bidprep.read(doc).get("facts")
                             or {}).get("facts") or {}
        except Exception:                                 # noqa: BLE001
            _ASK["facts"] = {}
        finally:
            doc.close()
    res = ap.answer(str(question or ""), _ASK["chunks"], use_ai=False,
                    facts=_ASK["facts"])
    return ap.plain(res, ap.searched(_ASK["chunks"], _ASK["pages"],
                                     name or "this PDF", folders=False))


# ---- AI on phones with the customer's own Cloud AI key (Dec 22) --------------
# The page sends each prompt from the device to the Cloud AI (web-ai.js); these
# make the prompts and check what came back (app/fieldai.py).

def ai_models():
    from . import fieldai
    return {"models": [{"id": m, "what": w} for m, w in fieldai.MODELS],
            "host": fieldai.HOST}


def ask_ai_prompt(path, question, name=""):
    """Ask the Project's AI Summary: the prompt for the passages found on
    the device (ask_project first)."""
    from . import askproject as ap
    ask_project(path, question, name)
    res = ap.answer(str(question or ""), _ASK["chunks"], use_ai=False,
                    facts=_ASK["facts"])
    if not res["hits"]:
        raise ValueError("Nothing in this PDF answers that, so there is "
                         "nothing for the AI to sum up.")
    from . import fieldai
    return fieldai.request(ap.prompt(str(question or ""), res["hits"]),
                           max_tokens=800)


def ask_ai_finish(path, question, text, name=""):
    from . import askproject as ap
    ask_project(path, question, name)
    res = ap.answer(str(question or ""), _ASK["chunks"], use_ai=False,
                    facts=_ASK["facts"])
    fact = (ap.from_facts(str(question or ""), _ASK["facts"], _ASK["chunks"])
            if _ASK["facts"] else None)
    got = ap.finish(res, text, res["hits"], fact)
    return {"answer": got.get("answer") or "", "error": got.get("error") or ""}


# ---- Use With an AI App (Dec 29, gap 7): app/ai_package.py ----------------
# A phone or tablet can't start a program for an AI app, so the person
# copies the request and the page to their AI app and pastes its answer
# back; QuantiSheet checks each change and makes the ticked ones.

def _ai_by(name):
    from . import aichange
    return aichange.by_line(name or "AI app")


def aiapp_package(path, request, page=None):
    from . import ai_package
    doc = _raw(path)
    try:
        p = None if page is None else int(page)
        return {"text": ai_package.package(doc, request, p)}
    finally:
        doc.close()


def aiapp_check(path, text, name=""):
    from . import ai_package
    doc = _raw(path)
    try:
        return ai_package.check(doc, text, _ai_by(name))
    finally:
        doc.close()


def aiapp_apply(path, out, text, picks=None, request="", name=""):
    from . import ai_package
    doc = _raw(path)
    try:
        step = ai_package.apply(doc, text, picks, request, _ai_by(name))
        saved = _save(doc, out)
    finally:
        doc.close()
    return {"step": step, "did": step["changes"],
            "failed": step.get("failed", []), **saved}


def aiapp_undo(path, out, step):
    from . import ai_package
    doc = _raw(path)
    try:
        res = ai_package.undo(doc, step)
        saved = _save(doc, out) if (res["undone"] or res["partly"]) else {}
    finally:
        doc.close()
    return {**res, **saved}


# ---- Project Analysis on the web: the AI summary and Send to Bid Board ----
# (Dec 22) The window is the desktop's own (DIALOGS "projanalysis"); these
# two are the page's buttons beside it: the summary goes through the
# person's own Cloud AI key (web-ai.js), the Bid Board is the page's own.

def _pa_dialog():
    from .bidterms_ui import ProjectAnalysisDialog
    dlg = _DLG.get("dlg")
    if not isinstance(dlg, ProjectAnalysisDialog):
        raise ValueError("Open Project Analysis first.")
    return dlg


def pa_ai_prompt():
    from . import fieldai, projanalysis as pa
    dlg = _pa_dialog()
    # thinking counts toward the limit: 400 now and then cut a small
    # model's summary off (Dec 22 live test)
    return fieldai.request(pa.ai_prompt(pa.ai_source(dlg.doc, dlg.rows)),
                           max_tokens=1200)


def pa_ai_finish(text):
    """The summary added as a row (no number the specs don't have), kept
    in the job, and the window drawn again."""
    import re
    from . import fieldai, projanalysis as pa
    dlg = _pa_dialog()
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    if not text:
        raise ValueError("The AI gave no summary.")
    fieldai._guard(pa.ai_source(dlg.doc, dlg.rows), {"summary": text})
    dlg.rows = pa.with_ai_summary(dlg.rows, text, "Cloud AI",
                                  "the Cloud AI")
    pa.save(dlg.doc, dlg.rows)
    dlg.intro.setText("Summary added (Cloud AI) - check it against the "
                      "specs.")
    dlg.fill()
    return _dlg_state()


def pa_board():
    """A new Bid Board entry filled from the answers, for the person to
    check and save on the page's Bid Board."""
    import os
    from . import projanalysis as pa
    dlg = _pa_dialog()
    # (the page's own copy is job.pdf: the page adds the file's real name)
    source = os.path.basename(getattr(dlg.doc, "name", "") or "")
    if source == "job.pdf":
        source = ""
    opp, found = pa.fill_empty({"status": "Undecided"},
                               pa.bidboard_fields(dlg.rows, source))
    return {"item": opp, "found": [k for k in found
                                   if k not in ("source", "notes")]}


def ai_daily_prompt(fields, path=None):
    from . import fieldai
    return fieldai.daily_prompt(fields)


def ai_daily_check(fields, text, path=None):
    from . import fieldai
    return {"fields": fieldai.daily_check(fields, text)}


def ai_punch_prompt(fields, path=None):
    from . import fieldai
    return fieldai.punch_prompt(fields)


def ai_punch_check(fields, text, path=None):
    from . import fieldai
    return {"fields": fieldai.punch_check(fields, text)}


CALLS = {"estimate": estimate, "groups": groups, "proposal": proposal,
         "ask_project": ask_project, "ai_models": ai_models,
         "ask_ai_prompt": ask_ai_prompt, "ask_ai_finish": ask_ai_finish,
         "ai_daily_prompt": ai_daily_prompt, "ai_daily_check": ai_daily_check,
         "pa_ai_prompt": pa_ai_prompt, "pa_ai_finish": pa_ai_finish,
         "pa_board": pa_board,
         "ai_punch_prompt": ai_punch_prompt, "ai_punch_check": ai_punch_check,
         "aiapp_package": aiapp_package, "aiapp_check": aiapp_check,
         "aiapp_apply": aiapp_apply, "aiapp_undo": aiapp_undo,
         "set_price": set_price,
         "proposal_get": proposal_get, "proposal_set": proposal_set,
         "line_add": line_add, "line_delete": line_delete,
         "spec_checklist": spec_checklist, "spec_decide": spec_decide,
         "prebid_check": prebid_check, "revisions": revisions,
         "coverage_status": coverage_status, "coverage_mark": coverage_mark,
         "level_packages": level_packages, "level_new": level_new,
         "level_quote": level_quote, "level_board": level_board,
         "level_cell": level_cell, "level_folder": level_folder,
         "level_award_info": level_award_info, "level_award": level_award,
         "assemblies_xlsx": assemblies_xlsx, "estimate_xlsx": estimate_xlsx,
         "proposal_pdf": proposal_pdf,
         "bidprep_read": bidprep_read, "bidprep_toc": bidprep_toc,
         "bidprep_untoc": bidprep_untoc, "bidprep_packet": bidprep_packet,
         "bidprep_mark": bidprep_mark,
         "rfi_pin": rfi_pin, "rfi_list": rfi_list,
         "chat_card": chat_card, "chat_check": chat_check}


# ---- calculators (web stage W5): the desktop's own dialog, headless --------
# The calls themselves live in the shared quanticalc package (webcalc.py,
# Dec 19) so QuantiCalc on the web runs the same code; Add to Estimate
# (the job's PDF) stays here.

def _calc():
    from . import calc_host  # noqa: F401  (QuantiSheet as the host)
    from quanticalc.ui import webcalc
    return webcalc


def _calc_state():
    return _calc().state()


def calc_open(tab=None, path=None, units=None):
    """The desktop's Calculators (Estimate tab), every tab, run as on a PC.
    With the job's path, a takeoff group fills the sizes (From takeoff).
    With no tab (Dec 18) it opens on the card home; `units` is the page's
    remembered Imperial / Metric."""
    from . import webqt
    webqt.install()
    return _calc().open(tab, units, _open(path) if path else None)


def calc_tab(tab):
    return _calc().tab(tab)


def calc_home():
    """Back to the cards (the desktop's All calculators)."""
    return _calc().home()


def calc_units(units):
    """Imperial or Metric, for every calculator (Dec 18)."""
    return _calc().units(units)


def calc_set(id, value=None):  # noqa: A002 - the page's word
    return _calc().set(id, value)


# Dec 19: the Calculator card (regular and scientific) - the page draws
# the keys, the shared engine's Keypad works out every press

def calc_keypad_open():
    return _calc().keypad_open()


def calc_keypad_press(key):
    return _calc().keypad_press(key)


def calc_keypad_set(expr):
    return _calc().keypad_set(expr)


# Dec 23: the Feet-Inch keypad (quanticalc 0.4.0, engine/ftin.py)

def calc_ftin_open():
    return _calc().ftin_open()


def calc_ftin_press(key):
    return _calc().ftin_press(key)


def calc_ftin_set(expr):
    return _calc().ftin_set(expr)


# Dec 28: the calculators' disclaimer (quanticalc 0.6, engine/disclaimer.py):
# the short one under every answer and on copied results, the full one
# behind its Disclaimer link, as on the desktop

def calc_disclaimer():
    from quanticalc.engine import disclaimer
    return {"short": disclaimer.SHORT, "title": disclaimer.TITLE,
            "full": list(disclaimer.full("QuantiSheet")),
            "stamp": disclaimer.STAMP, "version": disclaimer.VERSION}


def calc_add(path, out):
    """The tab's quantities onto the job's estimate as lines (the
    desktop's Add to Estimate), written into the job."""
    dlg = _calc().dialog()
    if dlg is None:
        raise ValueError("Open the calculators first.")
    doc = _raw(path)
    keep = dlg.doc
    try:
        dlg.doc = doc
        ids = dlg.add_to_estimate()
        if not ids:
            raise ValueError("Nothing to add from this tab.")
        got = _save(doc, out)
        got["ids"] = ids
        got.update(_calc_state())
        return got
    finally:
        dlg.doc = keep
        doc.close()


CALLS.update({"calc_open": calc_open, "calc_tab": calc_tab,
              "calc_set": calc_set, "calc_add": calc_add,
              "calc_home": calc_home, "calc_units": calc_units,
              "calc_keypad_open": calc_keypad_open,
              "calc_keypad_press": calc_keypad_press,
              "calc_keypad_set": calc_keypad_set,
              "calc_ftin_open": calc_ftin_open,
              "calc_ftin_press": calc_ftin_press,
              "calc_ftin_set": calc_ftin_set,
              "calc_disclaimer": calc_disclaimer})


# ---- the desktop's other form dialogs, headless (web stage W5) -------------

def _bidbuild(doc):
    from . import proposal
    return (doc, None, proposal.read(doc)), _bidbuild_done


def _bidbuild_done(dlg, doc):
    from . import proposal
    proposal.write(doc, dlg.data)


class _WebWin:
    """The few things a dialog asks of the main window (its open job), for
    the dialogs that are handed the window rather than the job."""

    class _View:
        pass

    web_only = True           # a dialog can leave out what needs the window

    def __init__(self, doc, path):
        self._view = self._View()
        self._view.doc = doc
        self._view.page_index = 0
        self._view.selected = None
        self._path = path

    def _doc_edited(self, *a):
        pass

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return lambda *a, **k: None


def _proposal(doc):
    from .estimating import bidgate_ui
    from . import prebid
    warning = None
    if not prebid.lock_state(doc):
        warning = prebid.UNLOCKED_BID_WARNING
    gate = bidgate_ui.gate_text(doc)
    if gate:
        warning = (warning + "\n\n" if warning else "") + gate
    return (doc, None, None, warning, True), _proposal_done


def _proposal_done(dlg, doc):
    """Create Proposal's OK: the proposal PDF to download, the details kept
    with the job (as on a PC)."""
    from . import proposal
    data, comp = dlg.result_data, dlg.company_values()
    proposal.save_company(comp)
    out, spots = proposal.make_packet(doc, data, comp)
    from .reportname import report_file_name
    name = report_file_name("Proposal", data.get("project") or "",
                            data.get("number") or None, data.get("date"))
    if getattr(dlg, "packet", False):
        # Dec 23: Create Signature Packet - the Sign Here and date boxes on
        # the acceptance, downloaded; sending it for e-signature is done
        # from QuantiSheet on a computer (or sign it with Fill & Sign)
        from . import annotate, esign
        for pno, kind, payload in esign.acceptance_marks(spots):
            annotate.apply_op(out, annotate.new_op(kind, pno, **payload))
        base = name[:-4] if name.lower().endswith(".pdf") else name
        name = base + " - for signature.pdf"
    proposal.write(doc, data)
    from . import revisions          # the bid as it went out (Dec 29)
    revisions.pin_proposal(doc, data)
    path = os.path.join(os.path.dirname(os.path.abspath(_DLG["path"])),
                        "out-proposal-dialog.pdf")
    out.save(path)
    _DLG["downloads"].append({"path": path, "name": os.path.basename(
        name if name.lower().endswith(".pdf") else name + ".pdf"),
        "type": "application/pdf"})


# name: (module, class, needs a job, how it's made) - only dialogs that keep
# what they change in the job's own data files (or nothing at all)
DIALOGS = {
    "datecalc": ("app.datecalc_ui", "DateCalcDialog", False,
                 lambda doc: ((None, (), 0), None)),
    "sheathing": ("app.sheathing_ui", "SheathingDialog", True,
                  lambda doc: ((doc,), None)),
    "grades": ("app.gradework_ui", "GradeworkDialog", True,
               lambda doc: ((doc,), None)),
    "fieldforms": ("app.fieldforms_ui", "FormsWindow", False,
                   lambda doc: ((None,), None)),
    "selections": ("app.selections_ui", "SelectionsWindow", False,
                   lambda doc: ((None, None, None, doc), None)),
    "bidbuild": ("app.bidbuild_ui", "BidBuildDialog", True, _bidbuild),
    "placeholders": ("app.estimating.bidgate_ui", "PlaceholdersDialog", True,
                     lambda doc: ((doc,), None)),
    "escalation": ("app.estimating.bidgate_ui", "EscalationDialog", True,
                   lambda doc: ((doc,), None)),
    # Dec 29 (gaps 11, 12, 17, 19, 20, 21): line sources and the
    # assumptions list, low / expected / high, the scope sweep, who
    # supplies it, bill review and the job-walk memo (no job needed)
    "linesources": ("app.estimating.sources_ui", "LineSourcesDialog", True,
                    lambda doc: ((doc,), None)),
    # Dec 30: labor hours (Show on Sheet goes to the page's markups)
    "laborhours": ("app.estimating.sources_ui", "LaborHoursDialog", True,
                   lambda doc: ((doc, None, _show_on_sheet), None)),
    "ranges": ("app.estimating.sources_ui", "RangesDialog", True,
               lambda doc: ((doc,), None)),
    "scopesweep": ("app.estimating.sources_ui", "ScopeSweepDialog", True,
                   lambda doc: ((doc,), None)),
    "supplyby": ("app.estimating.sources_ui", "SupplyByDialog", True,
                 lambda doc: ((doc,), None)),
    "billreview": ("app.estimating.sources_ui", "BillReviewDialog", True,
                   lambda doc: ((doc,), None)),
    "jobwalk": ("app.estimating.sources_ui", "JobWalkDialog", False,
                lambda doc: ((doc,), None)),
    # Dec 29 (gap 33): swap a product on a priced line (value engineering)
    "swap": ("app.estimating.swap_ui", "SwapDialog", True,
             lambda doc: ((doc,), None)),
    # Dec 29 (gap 27): supplier quote packages, files only (nothing sent)
    "rfq": ("app.estimating.rfq_ui", "SupplierQuotesDialog", True,
            lambda doc: ((doc,), None)),
    "model": ("app.estimate_ui", "ModelEstimateDialog", True,
              lambda doc: ((doc,), None)),
    "quicksf": ("app.estimate_ui", "QuickSFDialog", True,
                lambda doc: ((doc,), None)),
    # Dec 22: Export My Estimate with your saved layouts (by CSI division,
    # cost type, bid item, tag...), saved to PDF, Excel or CSV
    # Dec 22: a cost book's items by division, ticked and added as estimate
    # lines (optionally following a takeoff group's quantity)
    "costpick": ("app.estimate_ui", "CostBookPicker", True,
                 lambda doc: ((doc,), None)),
    "export": ("app.estimate_ui", "ExportEstimateDialog", True,
               lambda doc: ((doc,), None)),
    "submittal": ("app.bidsubmittal_ui", "SubmittalDialog", True,
                  lambda doc: ((doc,), None)),
    "bidtabs": ("app.pricedb_ui", "BidTabDialog", True,
                lambda doc: ((doc,), None)),
    "location": ("app.location_ui", "LocationFactorsDialog", True,
                 lambda doc: ((None, doc), None)),
    # Dec 12: every state and 365 metro areas; Use for This Job with a job
    "regional": ("app.regionaldb_ui", "RegionalCostDialog", False,
                 lambda doc: ((None, doc), None)),
    "labor": ("app.estimating_ui", "LaborDialog", True,
              lambda doc: ((doc,), None)),
    "costbooks": ("app.estimating_ui", "CostBookDialog", True,
                  lambda doc: ((doc,), None)),
    # Dec 16: your own price list or labor unit file, with saved mappings
    "priceimport": ("app.priceimport_ui", "ImportPriceListDialog", False,
                    lambda doc: ((None,), None)),
    "billing": ("app.billing_ui", "BillingDialog", True,
                lambda doc: ((doc,), None)),
    "proposal": ("app.proposal_ui", "ProposalDialog", True, _proposal),
    "heavy": ("app.heavy_ui", "HeavyDialog", True,
              lambda doc: ((_WebWin(doc, _DLG.get("path")), 0), None)),
    "audit": ("app.audit_ui", "AuditDialog", True,
              lambda doc: ((_WebWin(doc, _DLG.get("path")), 0), None)),
    "specmfrs": ("app.specmfrs_ui", "SpecMfrsDialog", True,
                 lambda doc: ((_WebWin(doc, _DLG.get("path")),), None)),
    "bidterms": ("app.bidterms_ui", "BidTermsDialog", True,
                 lambda doc: ((_WebWin(doc, _DLG.get("path")),), None)),
    # Dec 22: Project Analysis - bid date, bonds, insurance, LDs, wage,
    # alternates, unit prices, addenda... each with its spec page
    "projanalysis": ("app.bidterms_ui", "ProjectAnalysisDialog", True,
                     lambda doc: ((_WebWin(doc, _DLG.get("path")),), None)),
    # Dec 22: Review > Revision Log - what each drawing revision did to
    # the bid (Slip Sheet records them)
    "revlog": ("app.revisions_ui", "RevisionLogDialog", True,
               lambda doc: ((_WebWin(doc, _DLG.get("path")),), None)),
    # Dec 22: Takeoff > Buy Quantities - sheets, boxes, rolls to order
    "buyqty": ("app.buyqty_ui", "BuyQuantitiesDialog", True,
               lambda doc: ((doc,), None)),
    # Dec 29 (gaps 23, 24, 25, 34): Estimate Error Check, with the price
    # unit, wire, quote quantity, tax, burden, region and assembly checks
    "errorcheck": ("app.estimating.ui", "ErrorCheckDialog", True,
                   lambda doc: ((doc,), None)),
    "assemblies": ("app.assemblies_webui", "AssembliesWindow", True,
                   lambda doc: ((doc, _take_off), None)),
}


def _service_dialogs():
    """The service desk's windows (app/service/menu.py ENTRIES): no job,
    their records kept in the per-user folder (in the browser, its own
    storage)."""
    try:
        from .service import menu
    except Exception:                                     # noqa: BLE001
        return {}
    out = {}
    for e in menu.ENTRIES:
        mod, fn = e["call"].rsplit(".", 1)
        out["svc_" + mod.rsplit(".", 1)[1].replace("_ui", "")] = (
            mod, fn, False, lambda doc: ((None,), None))
    return out


DIALOGS.update(_service_dialogs())


def svc_list():
    """The service tools, as the desktop's Service menu lists them."""
    from .service import menu
    return {"tools": [{"name": "svc_" + e["call"].rsplit(".", 1)[0]
                       .rsplit(".", 1)[1].replace("_ui", ""),
                       "label": e["label"].replace("…", "").strip()}
                      for e in menu.ENTRIES]}


# ---- email an invoice to the office (web; Dec 2, Jon: options 1 and 2) -------
#
# The page shares the invoice PDF (the phone's share menu: Mail, Outlook,
# Gmail) or, with no share menu, downloads it and opens an email to the
# office. Nothing goes through a server; the email is the tech's own.

OFFICE_KEY = "web_office_email"


def _office_ok(addr):
    import re
    return bool(re.fullmatch(r"[^@\s<>,;\"']{1,64}@[A-Za-z0-9.-]{1,190}\.[A-Za-z]{2,24}",
                             addr or ""))


def svc_invoices():
    """The invoices the work orders made, newest first."""
    from . import settings
    from .service import workorder
    store = workorder.load()
    out = []
    for inv in reversed(store.get("invoices") or []):
        out.append({"id": inv["id"], "number": inv.get("number", ""),
                    "customer": inv.get("customer", ""),
                    "site": inv.get("site", ""),
                    "date": inv.get("date", ""),
                    "total": str(inv.get("total", "")),
                    "emailed": (inv.get("office_emailed") or {}).get("at")})
    return {"invoices": out, "office": settings.get(OFFICE_KEY, "") or ""}


def svc_office(email):
    """The office's email address (kept in the per-user folder)."""
    from . import settings
    email = str(email or "").strip()
    if not _office_ok(email):
        raise ValueError("That doesn't look like an email address.")
    settings.set(OFFICE_KEY, email)
    return {"office": email}


def svc_invoice_pdf(id, out_dir="/job"):  # noqa: A002 - the page's word
    """The invoice as a PDF, with the email's subject and text."""
    from . import dmoney, settings
    from .service import workorder
    store = workorder.load()
    inv = next((i for i in store.get("invoices") or [] if i["id"] == id), None)
    if inv is None:
        raise ValueError("That invoice isn't there any more.")
    num = "".join(c for c in str(inv.get("number", "")) if c.isalnum() or
                  c in "-_") or "invoice"
    path = os.path.join(out_dir, f"Invoice {num}.pdf")
    workorder.invoice_pdf(store, id, path)
    total = dmoney.fmt(inv.get("total", 0))
    subject = f"Invoice {inv.get('number', '')} - {inv.get('customer', '')}"
    lines = [f"Invoice {inv.get('number', '')} for the office's records.",
             f"Customer: {inv.get('customer', '')}"]
    if inv.get("site"):
        lines.append(f"Site: {inv['site']}")
    if inv.get("date"):
        lines.append(f"Date: {inv['date']}")
    lines += [f"Total: {total}", "", "The invoice PDF is attached."]
    body = "\n".join(lines)
    return {"path": path, "name": os.path.basename(path), "subject": subject,
            "body": body, "office": settings.get(OFFICE_KEY, "") or "",
            "number": inv.get("number", ""), "total": total}


def svc_invoice_emailed(id):  # noqa: A002
    """Mark an invoice as emailed to the office (shown in the list; the
    desktop's own Send invoices routes are separate)."""
    import datetime as dt
    from .service import workorder
    store = workorder.load()
    inv = next((i for i in store.get("invoices") or [] if i["id"] == id), None)
    if inv is None:
        raise ValueError("That invoice isn't there any more.")
    inv["office_emailed"] = {"at": dt.datetime.now().strftime("%Y-%m-%d %H:%M")}
    workorder.save(store)
    return {"emailed": inv["office_emailed"]["at"]}


def _show_on_sheet(tgt):
    """Labor Hours' Show on Sheet: the page goes to the markups (as the
    Job Cost link's Find does)."""
    import fitz
    from . import annotate
    from . import estlink as SE
    doc = _DLG["doc"]
    pages = sorted({p for p, _r in tgt["refs"] if isinstance(p, int)})
    if doc is None or not pages:
        return
    page, rects = pages[0], []
    pg = doc[page]
    for p, r in tgt["refs"]:
        if p != page:
            continue
        for a in annotate.find_annots(pg, r):
            rr = fitz.Rect(a.rect)
            rects.append([_c2(rr.x0), _c2(rr.y0), _c2(rr.x1), _c2(rr.y1)])
    _DLG["show"] = {"group": tgt["group"], "page": page, "pages": pages,
                    "rects": rects, "label": SE.sheet_label(doc, page)}


def _take_off(a):
    """The panel's Take Off: the page starts measuring with this name."""
    _DLG["take_off"] = {"name": a.get("name", ""),
                        "measure": a.get("measure", "length")}

_DLG = {"dlg": None, "doc": None, "reg": {}, "base": {}, "done": None,
        "after": None, "name": "", "path": None, "downloads": []}


def _mime(path):
    return {".pdf": "application/pdf", ".csv": "text/csv",
            ".xlsx": "application/vnd.openxmlformats-officedocument."
                     "spreadsheetml.sheet", ".json": "application/json",
            ".txt": "text/plain", ".html": "text/html",
            ".docx": "application/vnd.openxmlformats-officedocument."
                     "wordprocessingml.document"}.get(
        os.path.splitext(path)[1].lower(), "application/octet-stream")


def _dlg_top():
    stack = _DLG.get("stack") or []
    return stack[-1]["dlg"] if stack else _DLG["dlg"]


def _dlg_state():
    from . import embfiles, webqt
    root = _DLG["dlg"]
    if root is None:
        raise ValueError("No dialog is open.")
    done = getattr(root, "_done", None)
    if done == "accepted" and _DLG["after"] and _DLG["done"] is None:
        _DLG["after"](root, _DLG["doc"])
    _DLG["done"] = done
    dlg = _dlg_top()             # a dialog it opened is shown in its place
    rows, reg = webqt.form(dlg)
    # files a "Save as..." wrote (app/webqt.py QFileDialog): downloaded
    for p in list(webqt.SAVES):
        if os.path.isfile(p):
            _DLG["downloads"].append({"path": p, "name": os.path.basename(p),
                                      "type": _mime(p)})
    webqt.SAVES.clear()
    _DLG["reg"] = reg
    changed = []
    if _DLG["doc"] is not None:
        now = embfiles.snapshot(_DLG["doc"])
        base = _DLG["base"]
        changed = sorted(n for n in set(now) | set(base)
                         if now.get(n) != base.get(n))
    try:
        text = dlg.text() if hasattr(dlg, "text") else ""
    except Exception:                                     # noqa: BLE001
        text = ""
    downloads, _DLG["downloads"] = _DLG["downloads"], []
    notes = list(webqt.NOTES)
    webqt.NOTES.clear()
    links = list(webqt.LINKS)
    webqt.LINKS.clear()
    take, _DLG["take_off"] = _DLG.get("take_off"), None
    show, _DLG["show"] = _DLG.get("show"), None
    return {"name": _DLG["name"], "title": dlg.windowTitle(), "rows": rows,
            "closed": done, "changed": changed, "text": text,
            "downloads": downloads, "notes": notes, "links": links,
            "depth": len(_DLG.get("stack") or []), "take_off": take,
            "show": show}


def dlg_open(name, path=None, tab=None):
    """One of the desktop's dialogs (DIALOGS), run as on a PC. With the
    job's path it reads the job (the browser's takeoff counted)."""
    import importlib
    from . import webqt, embfiles
    if name not in DIALOGS:
        raise ValueError(f"No such dialog: {name}")
    mod, cls, needs_job, make = DIALOGS[name]
    webqt.install()
    if _DLG["doc"] is not None:
        try:
            _DLG["doc"].close()
        except Exception:                                 # noqa: BLE001
            pass
        _DLG["doc"] = None
    doc = _open(path) if path else None
    if needs_job and doc is None:
        raise ValueError("Open a PDF first.")
    _DLG.update(path=path, downloads=[], stack=[], pending=None,
                take_off=None, show=None)
    args, after = make(doc)
    klass = getattr(importlib.import_module(mod), cls)
    dlg = klass(*args)
    if tab is not None:
        tabs = next((w for w in _tab_widgets(dlg)), None)
        if tabs is not None:
            tabs.setCurrentIndex(int(tab))
    _DLG.update(dlg=dlg, doc=doc, after=after, done=None, name=name,
                base=embfiles.snapshot(doc) if doc is not None else {})
    return _dlg_state()


def _tab_widgets(dlg):
    from . import webqt
    for v in vars(dlg).values():
        if isinstance(v, webqt.QTabWidget):
            yield v


def _act(w, value, answers):
    """Run one change; a question or a dialog it opens stops it (it runs
    again, from the start, once answered)."""
    from . import webqt
    webqt.ANSWERS[:] = list(answers)
    try:
        webqt.set_value(w, value)
        return None
    except webqt.NeedAnswer as q:
        _DLG["pending"] = (w, value, list(answers))
        return {"ask": q.ask}
    except webqt.NeedDialog as d:
        _DLG.setdefault("stack", []).append(
            {"dlg": d.child, "action": (w, value, list(answers))})
        return None
    finally:
        webqt.ANSWERS.clear()


def _settle():
    """Dialogs the person closed hand their answer back: the change that
    opened each runs again and takes it."""
    from . import webqt
    stack = _DLG.get("stack") or []
    while stack and getattr(stack[-1]["dlg"], "_done", None):
        frame = stack.pop()
        _DLG["tokens"] = _DLG.get("tokens", 0) + 1
        tok = _DLG["tokens"]
        webqt.DIALOG_RESULTS[tok] = (
            frame["dlg"], 1 if frame["dlg"]._done == "accepted" else 0)
        w, value, answers = frame["action"]
        got = _act(w, value, answers + [{"dialog": tok}])
        if got:
            return got
    return None


def dlg_set(id, value=None):  # noqa: A002 - the page's word
    """Change one field or press one button in the dialog shown. When it
    asks something (a name, yes or no) the answer comes back as {"ask"}
    and the page sends it with dlg_answer; a dialog it opens is shown in
    its place until the person closes it."""
    w = _DLG["reg"].get(int(id))
    if w is None:
        raise ValueError("That field isn't on the form any more.")
    _DLG["pending"] = None
    got = _act(w, value, []) or _settle()
    st = _dlg_state()
    st.update(got or {})
    return st


def dlg_answer(value=None):
    """The person's answer to the dialog's question (None: Cancel)."""
    pending = _DLG.get("pending")
    if not pending:
        raise ValueError("No question is waiting.")
    _DLG["pending"] = None
    w, v, answers = pending
    got = _act(w, v, answers + [value]) or _settle()
    st = _dlg_state()
    st.update(got or {})
    return st


def dlg_save(path, out):
    """What the dialog changed in the job's data files, written into the
    job as it is (the browser's takeoff left as it was)."""
    from . import embfiles
    doc = _DLG["doc"]
    if doc is None:
        raise ValueError("No job in this dialog.")
    now = embfiles.snapshot(doc)
    base = _DLG["base"]
    raw = _raw(path)
    try:
        names = set(embfiles.names(raw))
        for n in sorted(set(now) | set(base)):
            if now.get(n) == base.get(n):
                continue
            if n in now:
                embfiles.put(raw, n, now[n])
            elif n in names:
                embfiles.delete(raw, n)
        got = _save(raw, out)
    finally:
        raw.close()
    _DLG["base"] = now
    got.update(_dlg_state())
    return got


CALLS.update({"dlg_open": dlg_open, "dlg_set": dlg_set,
              "dlg_answer": dlg_answer, "svc_list": svc_list,
              "svc_invoices": svc_invoices, "svc_office": svc_office,
              "svc_invoice_pdf": svc_invoice_pdf,
              "svc_invoice_emailed": svc_invoice_emailed,
              "dlg_save": dlg_save})


# ---- Bid form from Excel (bidform_fill.py, Dec 7, Roger) -------------------

def _form_pages_arg(path, pages):
    import fitz
    from . import bidform_fill as BF
    if not str(pages or "").strip():
        return None
    with fitz.open(path) as d:
        return BF.parse_pages(pages, d.page_count)


def bidform_pages(path, sheet=None):
    """Where the bid form is in this PDF (a spec book or the form itself):
    {"pages": [1-based], "how"}."""
    import fitz
    from . import bidform_fill as BF
    n = len(BF.read_sheet(sheet)["items"]) if sheet else None
    with fitz.open(path) as d:
        pages, how = BF.form_pages(d, n)
    return {"pages": [p + 1 for p in pages], "how": how}


def bidform_fill(path, out, sheet, pages="", only_form=False,
                 remember=False, sheet_name=""):
    """The spreadsheet's prices on the bid form, the PDF's own math, and
    the check read back from the saved PDF. remember: write which
    spreadsheet and pages into the filled PDF, for Fill from Linked Excel
    next time (bidform_link.py)."""
    from . import bidform_fill as BF
    res = BF.run(path, sheet, out, pages=_form_pages_arg(path, pages),
                 only_form=bool(only_form))
    if remember:
        from . import bidform_link
        bidform_link.embed(out, {"sheet": sheet_name or sheet,
                                 "pages": res["form"]["pages"],
                                 "only_form": bool(only_form), "pdf": ""})
    c = res["check"]
    return {"summary": BF.summary(res), "math_ok": c["ok"],
            "problems": c["problems"], "notes": c.get("notes", []),
            "after": c.get("after", []),
            "lines": c["lines"],
            "total_pdf": c["total_pdf"], "total_sum": c["total_sum"],
            "total_sheet": c["total_sheet"],
            "final_total": BF.final_total(c), "final_words": BF.final_words(c),
            "pages": [p + 1 for p in res["form"]["pages"]]}


def bidform_extract(path, out, pages):
    """The bid form pages as a PDF of their own."""
    from . import bidform_fill as BF
    pg = _form_pages_arg(path, pages)
    BF.extract(path, pg or [], out)
    return {"out": out, "pages": [p + 1 for p in pg or []]}


def bidform_link_get(path):
    """The spreadsheet and pages this filled bid form was filled from
    (written by bidform_fill with remember), or link: None."""
    import fitz
    from . import bidform_link
    with fitz.open(path) as d:
        link = bidform_link.embedded(d)
    if link and link.get("pages") is not None:
        link["pages"] = [int(p) + 1 for p in link["pages"]]
    return {"link": link}


CALLS.update({"bidform_pages": bidform_pages, "bidform_fill": bidform_fill,
              "bidform_extract": bidform_extract,
              "bidform_link_get": bidform_link_get})


# Make Searchable (OCR) (web-ocr.js; app/webapi_ocr.py), loaded the first
# time it is used
def _ocr_call(name):
    def run(**kw):
        from . import webapi_ocr
        return webapi_ocr.CALLS[name](**kw)
    return run


CALLS.update({n: _ocr_call(n) for n in (
    "ocr_begin", "ocr_tiles", "ocr_add", "ocr_finish", "ocr_cancel")})


# Password Protect, Remove Security, Split and Extract (web-protect.js;
# app/webapi_protect.py), loaded the first time one is used
def _protect_call(name):
    def run(**kw):
        from . import webapi_protect
        return webapi_protect.CALLS[name](**kw)
    return run


CALLS.update({n: _protect_call(n) for n in (
    "security_info", "protect", "unprotect", "unlock_marked_copy",
    "split_parts", "extract_part", "extract_picked")})


# Batch Compliance & Redaction (web-compliance.js; app/webapi_compliance.py,
# the desktop's app/compliance_batch.py), loaded the first time it is used
def _compliance_call(name):
    def run(**kw):
        from . import webapi_compliance
        return webapi_compliance.CALLS[name](**kw)
    return run


CALLS.update({n: _compliance_call(n) for n in (
    "compliance_prepare", "compliance_run")})


# Translate Document (web-translate.js; app/webapi_translate.py), loaded
# the first time it is used
def _translate_call(name):
    def run(**kw):
        from . import webapi_translate
        return webapi_translate.CALLS[name](**kw)
    return run


CALLS.update({n: _translate_call(n) for n in (
    "translate_texts", "translate_apply")})


# Bid Board, hit rate and Why Us (web-bidboard.js; app/webapi_bidboard.py,
# Dec 11), loaded the first time one is used
def _board_call(name):
    def run(**kw):
        from . import webapi_bidboard
        return webapi_bidboard.CALLS[name](**kw)
    return run


CALLS.update({n: _board_call(n) for n in (
    "board_list", "board_save", "board_remove", "board_status", "board_hit",
    "whyus_get", "whyus_set", "whyus_photo")})


# Leads and Homeowner Packets (web-homeowner.js; app/webapi_homeowner.py,
# Dec 12), loaded the first time one is used
def _homeowner_call(name):
    def run(**kw):
        from . import webapi_homeowner
        return webapi_homeowner.CALLS[name](**kw)
    return run


CALLS.update({n: _homeowner_call(n) for n in (
    "leads_list", "lead_save", "lead_remove", "lead_stage", "lead_note",
    "lead_done", "lead_email", "leads_csv", "leads_import", "packets_list",
    "packet_get", "packet_new", "packet_save", "packet_remove",
    "packet_photo", "packet_make", "packet_reply", "packet_pdf",
    "company_get", "company_set")})
# Sync Folder and Excel Live Sync (web-sync.js; app/webapi_sync.py, Dec 12)
def _sync_call(name):
    def run(**kw):
        from . import webapi_sync
        return webapi_sync.CALLS[name](**kw)
    return run


CALLS.update({n: _sync_call(n) for n in (
    "sync_ready", "sync_status", "sync_name", "sync_run", "sync_take", "sync_make",
    "sync_conflicts", "sync_put_back", "sync_dismiss", "xl_link", "xl_sync",
    "xl_resolve", "xl_new", "xl_unlink")})


# 3D Model Quantities and Check Model Clashes (web-ifc.js; app/
# webapi_ifc.py, Dec 12), loaded the first time one is used
def _ifc_call(name):
    def run(**kw):
        from . import webapi_ifc
        return webapi_ifc.CALLS[name](**kw)
    return run


CALLS.update({n: _ifc_call(n) for n in (
    "ifc_read", "ifc_add", "ifc_compare", "ifc_csv", "clash_load",
    "clash_run", "clash_csv", "clash_bcf")})


# Count Symbol (web-count.js; app/webapi_count.py, Dec 12)
def _count_call(name):
    def run(**kw):
        from . import webapi_count
        return webapi_count.CALLS[name](**kw)
    return run


CALLS.update({n: _count_call(n) for n in ("count_find", "count_add")})


# One-click assemblies (web-assembly.js; app/webapi_assembly.py, Dec 28)
def _assembly_call(name):
    def run(**kw):
        from . import webapi_assembly
        return webapi_assembly.CALLS[name](**kw)
    return run


CALLS.update({n: _assembly_call(n) for n in ("assembly_preview",
                                              "assembly_keep")})


# Aerial Site Takeoff (web-site.js; app/webapi_site.py), loaded the first
# time it is used
def _site_call(name):
    def run(**kw):
        from . import webapi_site
        return webapi_site.CALLS[name](**kw)
    return run


CALLS.update({n: _site_call(n) for n in (
    "site_photo_page", "site_page", "site_find", "site_quantities",
    "site_add", "site_export")})


# Automatic takeoff (web-auto.js; app/webapi_auto.py): Auto Scale, Count
# Symbol, rooms / walls / doors, Trade Takeoff and AI Takeoff - loaded the
# first time one is used
def _auto_call(name):
    def run(**kw):
        from . import webapi_auto
        return webapi_auto.CALLS[name](**kw)
    return run


CALLS.update({n: _auto_call(n) for n in (
    "auto_info", "auto_scale", "auto_count_begin", "auto_count_page",
    "auto_count_label", "auto_count_add", "auto_rooms", "auto_rooms_add",
    "auto_room_at", "auto_trade", "auto_trade_add", "auto_ai_read",
    "auto_ai_run", "auto_ai_queue", "auto_ai_decide", "auto_ai_plan",
    "auto_ai_draw", "auto_ai_undo_step", "auto_ai_second", "auto_ai_rules",
    "auto_ai_rule_set", "auto_ai_jobs", "auto_wall_options",
    "auto_similar_items", "auto_similar", "auto_similar_add",
    "auto_symbols", "auto_symbols_add")})


# ---- Redaction that keeps the page as text (webredact.py, Dec 8) ----------

def redact_find(path, kind="Words or phrases", text="", whole_word=False,
                case=False):
    from . import webredact
    return webredact.find(path, kind, text, whole_word, case)


def redact_apply(path, out, boxes):
    from . import webredact
    return webredact.apply(path, out, boxes)


def text_strip(path, out, boxes):
    from . import webredact
    return webredact.strip_text(path, out, boxes)


def redact_kinds():
    from . import webredact
    return webredact.patterns()


CALLS.update({"redact_find": redact_find, "redact_apply": redact_apply,
              "redact_kinds": redact_kinds, "text_strip": text_strip})


# Field pins (punch items with photos and voice notes on the plan), the
# sub's punch packet, Site Walk 360 photos and daily logs (web-field.js;
# app/webapi_field.py, Dec 12), loaded when first used
def _field_call(name):
    def run(**kw):
        from . import webapi_field
        return webapi_field.CALLS[name](**kw)
    return run


CALLS.update({n: _field_call(n) for n in (
    "punch_pin", "punch_list", "punch_media", "punch_add_media",
    "punch_status", "punch_edit", "punch_remove_media", "punch_packet",
    "punch_reply", "punch_export", "walk_add", "walk_list", "walk_update", "walk_remove",
    "walk_report", "daily_list", "daily_save", "daily_status",
    "daily_remove", "daily_remove_media", "daily_draft", "daily_last_crew",
    "daily_export", "field_merge",
    "insp_list", "insp_new", "insp_save", "insp_next", "insp_pdf")})
def view3d_scene(data, page=0, wall=9.0, walls=True):
    """3D Check View: the page's takeoff as faces to draw (view3d.py)."""
    from . import view3d
    return view3d.from_web(data, int(page), float(wall), bool(walls))


CALLS.update({"view3d": view3d_scene})


_SHIPPED = []


def _shipped_books():
    """The shipped cost book (QuantiSheet Starter) in the price database,
    as the desktop puts it there when it starts (main.py) - once a
    session (Dec 22: the web version's Cost Books, Add From Cost Book and
    Price These had no book at all)."""
    if _SHIPPED:
        return
    _SHIPPED.append(True)
    try:
        from . import costbook
        costbook.install_shipped()
    except Exception:                                     # noqa: BLE001
        log.warning("shipped cost book not installed", exc_info=True)


def call(name, args_json="{}"):
    """The one entry the web page uses: JSON in, JSON out."""
    try:
        # the per-user folder the desktop code expects (the price database
        # reports "catalogs unavailable" without it - Chief, Dec 2)
        from . import settings
        os.makedirs(settings.DIR, exist_ok=True)
        _shipped_books()
        fn = CALLS.get(name)
        if fn is None:
            raise ValueError(f"No such call: {name}")
        args = json.loads(args_json or "{}")
        if not isinstance(args, dict):
            raise ValueError("Arguments must be an object.")
        got = fn(**args)
        return json.dumps(dict(ok=True, **_plain(got)))
    except ModuleNotFoundError as e:
        # the web version ships only the modules it needs (tools/
        # web_modules.txt): a part that needs another says so plainly
        if not (e.name or "").startswith("app"):
            return json.dumps({"ok": False, "error": str(e),
                               "trace": traceback.format_exc()[-1500:]})
        log.debug("web call %s needs %s", name, e.name)
        return json.dumps({"ok": False, "error": "That part of QuantiSheet "
                           "isn't in the web version yet - use the desktop "
                           "app for it.", "missing": e.name})
    except Exception as e:                                # noqa: BLE001
        log.debug("web call %s failed", name, exc_info=True)
        return json.dumps({"ok": False, "error": str(e) or type(e).__name__,
                           "trace": traceback.format_exc()[-1500:]})


# PDF Tools on the web (links, stamps, bookmarks, pages, tags): registers
# its calls into CALLS (app/webapi_pdf.py)
from . import webapi_pdf  # noqa: E402,F401


# Check Pipe Crossings (web-site.js; app/webapi_civil.py, Dec 29), loaded
# the first time it is used
def _civil_call(name):
    def run(*a, **kw):
        from . import webapi_civil
        return webapi_civil.CALLS[name](*a, **kw)
    return run


CALLS.update({n: _civil_call(n) for n in ("pipe_crossings",
                                           "pipe_crossings_mark")})


# Copy Snippet, Paste Snippet at True Scale and Door Symbol (web-pdf.js;
# app/webapi_draw.py, Dec 29), loaded the first time one is used
def _draw_call(name):
    def run(*a, **kw):
        from . import webapi_draw
        return webapi_draw.CALLS[name](*a, **kw)
    return run


CALLS.update({n: _draw_call(n) for n in ("snippet_copy", "snippet_paste",
                                          "door_place")})


# Base Bid & Alternates, Symbol Letters and the Bar Bending Schedule
# (web-parts.js, Auto Takeoff's last tabs; app/webapi_parts.py, Dec 29,
# gaps 28 to 30): in the iPhone, iPad and Android apps only, loaded the
# first time one is used
def _parts_call(name):
    def run(*a, **kw):
        from . import webapi_parts
        return webapi_parts.CALLS[name](*a, **kw)
    return run


CALLS.update({n: _parts_call(n) for n in (
    "parts_read", "parts_read_alternates", "parts_save", "parts_find",
    "parts_apply", "parts_send", "parts_export", "letters_plan",
    "letters_apply", "bbs_read", "bbs_from_drawings", "bbs_from_takeoff",
    "bbs_run", "lines_read", "lines_save")})
