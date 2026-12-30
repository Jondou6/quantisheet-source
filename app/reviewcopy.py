"""Review Copy (no unit prices): the takeoff and estimate for a GC, an owner
or a sub to check, with every unit price taken out of the file, not just
hidden (Dec 29, gap 32 of the auto takeoff comparison: a review
PDF that hides internal unit prices so it can go to the GC or owner).

The copy is a PDF:

  * the drawings, with the takeoff markups on them (leave them out for
    the list alone), page numbers as in the job;
  * a quantity list after them: every takeoff line, assembly and added
    estimate line, by CSI division, with its quantity, unit and sheets.
    No unit price, no line total, no subtotal: a line total divided by
    its quantity IS the unit price, so totals are left out too.

What makes it safe to send outside the company:

  * QuantiSheet's job data (estimate, prices, margins, proposal, audit
    trail, assemblies) and hidden information are removed, as External
    Issue does (pdfcore2.external_issue);
  * each markup's private fields are removed too: the values a Tool Chest
    tool put on it (its unit cost: PSFields), its pre-bid scope and cost
    line (PSScope) and who drew it when (PSAudit);
  * a markup whose note or label shows one of the job's unit prices
    ("Slab @ $7.35/SF") is left out of the copy and named;
  * then the saved copy is opened again and searched: the job data, the
    markup fields, the text of every page and markup, and every object in
    the file, for each unit price of this job written as money. If any is
    still there, the copy is deleted and nothing is handed over.

    make(doc, path, ...) -> {"out", "lines", "left_out", "dropped",
                             "rows": [[PASS|FAIL, check, detail]], "bad"}
    rows(doc) -> [{division, label, code, desc, qty, unit, pages}]
    unit_prices(doc) -> sorted unit prices (Decimal) the job holds

Desktop: File > Export > Review Copy (no unit prices) (mw_exchange.py).
Web, iPhone, iPad, Android: Pages > Review Copy (no unit prices)
(webapi_pdf.review_copy, web-pdf.js).
"""
import datetime as _dt
import logging
import os
import re
from decimal import Decimal, InvalidOperation

from .dmoney import c2 as _c2

log = logging.getLogger(__name__)

SUFFIX = " - review copy.pdf"
NOTE = ("Quantities for review. Unit prices and costs are not included in "
        "this copy.")


# ---- what goes in the list ------------------------------------------------------

def _d(v):
    try:
        return Decimal(str(v))
    except (InvalidOperation, ValueError, TypeError):
        return Decimal(0)


def rows(doc):
    """Every line of the takeoff and estimate, quantity only:
    [{division, label, code, desc, qty, unit, pages}], in CSI order with
    Uncoded last. Priced and unpriced takeoff lines alike; a takeoff line
    an assembly prices is listed once, as the assembly's own lines are."""
    from . import estimate, estimate_export as ee, estimate_lines
    seen = set()
    out = []

    def add(code, desc, qty, unit, pages=""):
        q = _d(qty)
        if not q:
            return
        k = (str(desc), str(unit))
        if k in seen:
            return
        seen.add(k)
        div, title = ee.division_of(code)
        from . import csi
        out.append({"division": div, "title": title,
                    "label": (f"Division {div} - {title}" if div
                              else ee.UNCODED),
                    "code": csi.parse_code(code or "") or str(code or ""),
                    "desc": str(desc), "qty": q, "unit": str(unit or ""),
                    "pages": str(pages or "")})

    try:
        tl = estimate.lines(doc)
    except Exception:                                     # noqa: BLE001
        log.warning("takeoff lines left out", exc_info=True)
        tl = []
    pages = {(g["name"], g["unit"]): g.get("pages", "") for g in tl}
    for ln in ee.collect(doc):
        add(ln["code"], ln["desc"], ln["qty"], ln["unit"],
            pages.get((ln["desc"], ln["unit"]), ""))
    for u in ee.unpriced(doc):
        add(u["code"], u["desc"], u["qty"], u["unit"],
            pages.get((u["desc"], u["unit"]), ""))
    # added lines with a quantity but no price yet
    try:
        for p in estimate_lines.priced(doc):
            add(p["code"], p["desc"], p["quantity"], p["unit_label"])
    except Exception:                                     # noqa: BLE001
        log.warning("added lines left out", exc_info=True)
    out.sort(key=lambda r: (r["division"] == "", r["division"],
                            r["code"], r["desc"].lower()))
    return out


def unit_prices(doc):
    """Every unit price this job holds, as Decimal: takeoff lines, added
    lines (each part), assemblies, and the values a Tool Chest tool put on
    a markup under a cost or price heading. What the copy is searched for."""
    from . import annotate, estimate, estimate_export as ee, estimate_lines
    got = set()

    def keep(v):
        d = _d(v)
        if d > 0:
            got.add(d.quantize(Decimal("0.01")))

    try:
        for g in estimate.lines(doc):
            keep(g.get("unit_cost"))
    except Exception:                                     # noqa: BLE001
        log.debug("takeoff prices", exc_info=True)
    try:
        for ln in ee.collect(doc):
            keep(ln["unit_cost"])
    except Exception:                                     # noqa: BLE001
        log.debug("estimate prices", exc_info=True)
    try:
        for p in estimate_lines.priced(doc):
            keep(p.get("unit_cost"))
            for v in (p.get("unit_price") or {}).values():
                keep(v)
    except Exception:                                     # noqa: BLE001
        log.debug("added line prices", exc_info=True)
    try:
        for _pno, page in annotate.pages_of(doc):
            for a in page.annots() or []:
                for k, v in annotate.fields_of(doc, a).items():
                    if re.search(r"cost|price|rate|\$", k, re.I):
                        keep(str(v).replace("$", "").replace(",", ""))
    except Exception:                                     # noqa: BLE001
        log.debug("markup field prices", exc_info=True)
    return sorted(got)


def _forms(price):
    """The ways a unit price is written as money: $1,250.00 $1250.00
    $1,250 $ 7.35 @ 7.35"""
    q = price.quantize(Decimal("0.01"))
    nums = {f"{_c2(q):,.2f}", f"{_c2(q):.2f}"}
    if q == q.to_integral_value():
        nums |= {f"{int(q):,}", f"{int(q)}"}
    pats = []
    for n in sorted(nums, key=len, reverse=True):
        e = re.escape(n)
        pats.append(r"\$\s?" + e + r"(?![\d,]*\d)")
        pats.append(r"@\s?" + e + r"(?![\d,]*\d)")
        pats.append(r"(?<![\d.,])" + e + r"\s?/\s?(?:SF|LF|SY|CY|EA|SQ|"
                    r"sq|ft|m|each|unit)\b")
    return re.compile("|".join(pats))


def _matcher(prices):
    pats = [_forms(p) for p in prices]
    if not pats:
        return lambda text: None

    def find(text):
        for p in pats:
            m = p.search(text or "")
            if m:
                return m.group(0)
        return None
    return find


# ---- the list pages --------------------------------------------------------------

def list_pdf(doc, lines=None, project=None, comp=None):
    """The quantity list as a new PDF (letter): no money anywhere on it."""
    import fitz
    from . import estimate_export as ee, proposal as P
    lines = rows(doc) if lines is None else lines
    project = ee._project(doc) if project is None else project
    comp = comp if comp is not None else P.company()
    out = fitz.open()
    w = P._Writer(out)
    w.y = P.TOP + 14
    w.text(P.LEFT, w.y, comp.get("name") or "", 11, "hebo")
    w.text(0, w.y + 8, "TAKEOFF FOR REVIEW", 20, "hebo", P.NAVY,
           align="right")
    w.y += 26
    when = f"{_dt.date.today():%B %d, %Y}"
    w.text(0, w.y, f"{project}  |  {when}" if project else when, 9,
           color=P.GREY, align="right")
    w.y += 8
    w.rule(P.INK, 0.8)
    w.y += 6
    w.para(NOTE + " Quantities are as measured, with waste and "
           "multipliers applied where the estimate has them.", 9.5,
           color=P.GREY)
    qx, ux, sx = P.RIGHT - 150, P.RIGHT - 142, P.RIGHT - 70
    name_w = qx - 60 - P.LEFT
    if not lines:
        w.heading("No quantities yet")
        w.para("This job has no takeoff or estimate lines with a quantity.",
               10, color=P.GREY)
    label = None
    for ln in lines:
        if ln["label"] != label:
            label = ln["label"]
            w.heading(label)
            w.need(16)
            w.y += 11
            w.text(0, w.y, "Quantity", 8, "hebo", P.GREY, align="right",
                   right=qx)
            w.text(ux, w.y, "Unit", 8, "hebo", P.GREY)
            w.text(sx, w.y, "Pages", 8, "hebo", P.GREY)
            w.y += 4
            w.rule()
        text = f"{ln['code']}  {ln['desc']}" if ln["code"] else ln["desc"]
        parts = P._wrap(text, name_w - 12, 9.5)
        w.need(13 * len(parts) + 6)
        y = w.y + 12
        w.text(0, y, f"{_c2(float(ln['qty'])):,.2f}", 9.5, align="right",
               right=qx)
        w.text(ux, y, ln["unit"][:10], 9.5, color=P.GREY)
        w.text(sx, y, ln["pages"][:18], 9.5, color=P.GREY)
        for i, part in enumerate(parts):
            w.text(P.LEFT + 12, y + 12 * i, part, 9.5)
        w.y = y + 12 * (len(parts) - 1) + 5
    n = out.page_count
    for i, pg in enumerate(out):
        pg.insert_text((P.LEFT, P.PAPER.height - 30),
                       P._clean(f"{comp.get('name') or ''}  |  Takeoff for "
                                f"review (no unit prices)  |  Page {i + 1} "
                                f"of {n}"),
                       fontsize=7.5, color=P.GREY)
    from . import qs_mark
    return qs_mark.apply(out, lift=22)


# ---- the copy --------------------------------------------------------------------

def _drop_priced_markups(copy, find):
    """Markups whose note, label or drawn text shows a unit price: deleted
    from the copy. [(page number, what it said)]."""
    gone = []
    for page in copy:
        bad = []
        for a in page.annots() or []:
            info = a.info or {}
            text = " ".join(str(info.get(k) or "") for k in
                            ("content", "subject", "title"))
            try:
                text += " " + (a.get_text() or "")
            except Exception:                             # noqa: BLE001
                pass
            hit = find(text)
            if hit:
                bad.append((a, (info.get("content") or hit)[:80]))
        for a, said in bad:
            page.delete_annot(a)
            gone.append((page.number + 1, said))
    return gone


def make(doc, path, password=None, allow_unprotected=False, drawings=True,
         project=None, comp=None):
    """Save the review copy of `doc` to `path`, then open it again and check
    it. The open document is not changed. A failed check deletes the copy
    ("bad": True). safeio.UnprotectedCopyError as External Issue."""
    import fitz
    from . import jobdata, pdfcore2, safeio
    lines = rows(doc)
    prices = unit_prices(doc)
    find = _matcher(prices)
    left_out = [label for _n, label in jobdata.describe(doc)]
    lst = list_pdf(doc, lines, project, comp)
    dropped = []
    try:
        if drawings:
            if allow_unprotected:
                copy = fitz.open("pdf", doc.tobytes(garbage=1))
            else:
                copy = safeio.protected_copy(doc, password, garbage=1)
            try:
                pdfcore2.sanitize(copy, keep_job=False)
                jobdata.strip(copy)
                pdfcore2.strip_markup_private(copy)
                dropped = _drop_priced_markups(copy, find)
                copy.insert_pdf(lst)     # last: drawing page numbers stay
                safeio.save_keeping_encryption(
                    copy, path, garbage=safeio.gc_level(copy), deflate=True)
            finally:
                copy.close()
        else:
            lst.set_metadata({})
            lst.del_xml_metadata()
            lst.save(path, garbage=3, deflate=True)
    finally:
        lst.close()
    checks = verify(path, prices, password,
                    pages=doc.page_count if drawings else 0)
    bad = any(r[0] != "PASS" for r in checks)
    if bad:
        try:
            os.remove(path)
        except OSError:
            log.warning("could not remove a failed review copy",
                        exc_info=True)
    return {"out": path, "lines": len(lines), "prices": len(prices),
            "left_out": left_out, "dropped": dropped, "rows": checks,
            "bad": bad}


def _all_text(copy):
    """Every page's text and every markup's text, page by page."""
    for page in copy:
        yield page.number, page.get_text() or ""
        for a in page.annots() or []:
            info = a.info or {}
            t = " ".join(str(info.get(k) or "") for k in
                         ("content", "subject", "title"))
            try:
                t += " " + (a.get_text() or "")
            except Exception:                             # noqa: BLE001
                pass
            yield page.number, t


def _objects(copy):
    """Every object in the file as text, with the streams that aren't
    pictures, decoded."""
    for x in range(1, copy.xref_length()):
        try:
            obj = copy.xref_object(x, compressed=False) or ""
        except Exception:                                 # noqa: BLE001
            continue
        yield obj
        if "/Subtype /Image" in obj or "/Subtype/Image" in obj:
            continue
        try:
            if copy.xref_is_stream(x):
                yield (copy.xref_stream(x) or b"").decode("latin-1")
        except Exception:                                 # noqa: BLE001
            continue


PRIVATE_HINTS = ("unit_cost", "unitcost", "quantisheet_estimate",
                 "quantisheet_money", "quantisheet_proposal")


def verify(path, prices, password=None, pages=None):
    """[[PASS|FAIL, check, detail]] for the saved copy."""
    import fitz
    from . import jobdata, pdfcore2
    find = _matcher(prices)
    copy = fitz.open(path)
    try:
        if copy.needs_pass and password:
            copy.authenticate(password)
        left = jobdata.names(copy)
        files = max(copy.embfile_count(), pdfcore2._file_streams(copy))
        keys = []
        for page in copy:
            for a in page.annots() or []:
                for k in pdfcore2.MARKUP_PRIVATE_KEYS:
                    if copy.xref_get_key(a.xref, k)[0] != "null":
                        keys.append(f"{k} on page {page.number + 1}")
        shown = []
        for pno, text in _all_text(copy):
            hit = find(text)
            if hit:
                shown.append(f"{hit} on page {pno + 1}")
        raw = []
        for t in _objects(copy):
            hit = find(t)
            if not hit:
                low = t.lower()
                hit = next((h for h in PRIVATE_HINTS if h in low), None)
            if hit and hit not in raw:
                raw.append(hit)
        meta = {k: v for k, v in (copy.metadata or {}).items()
                if k in pdfcore2.PROPERTY_KEYS and v}
        have = copy.page_count
    finally:
        copy.close()
    rows_ = [
        ["PASS" if not left else "FAIL",
         "Job data (estimate, prices, margins, audit trail)",
         ", ".join(left)],
        ["PASS" if not keys else "FAIL",
         "Price and cost fields on markups", ", ".join(keys[:5])],
        ["PASS" if not shown else "FAIL",
         f"No unit price shown on any page or markup ({len(prices)} "
         "searched for)", ", ".join(shown[:5])],
        ["PASS" if not raw else "FAIL",
         "No unit price anywhere inside the file", ", ".join(raw[:5])],
        ["PASS" if not files else "FAIL", "Attached files",
         f"{files} found" if files else ""],
        ["PASS" if not meta else "FAIL",
         "Document properties (author, title, software...)",
         ", ".join(sorted(meta))],
    ]
    if pages is not None:
        rows_.append(["PASS" if have > pages else "FAIL",
                      "Quantity list and every drawing are there",
                      f"{have} pages"])
    return rows_


def message(r, name):
    """One plain summary of a make() result."""
    if r["bad"]:
        return ("The review copy didn't pass its check, so it wasn't "
                "saved: " + "; ".join(f"{x[1]} ({x[2]})" for x in r["rows"]
                                      if x[0] != "PASS"))
    s = (f"Saved {name}: {r['lines']} line(s) with quantities, no unit "
         "prices. Opened again and checked: no job data, no price fields "
         f"on markups, and none of the job's {r['prices']} unit price(s) "
         "anywhere in the file.")
    if r["dropped"]:
        s += (f" Left out {len(r['dropped'])} markup(s) that showed a unit "
              "price: " + "; ".join(f"page {p}: {t}"
                                    for p, t in r["dropped"][:5]) + ".")
    return s
