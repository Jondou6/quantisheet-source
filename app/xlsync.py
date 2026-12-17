"""Excel Live Sync (Dec 12, Jon: close STACK's "STACK for Excel" gap): a
job's estimate and the estimator's own bid workbook kept in step, both
ways, while either one changes.

QuantiSheet keeps one sheet in the workbook, named "QuantiSheet":

    row 1   what the sheet is and when it was last synced
    row 2   Estimate total                                     <total>
    row 3   Key | Item | Type | Unit | Quantity | Waste % | Multiplier |
            Unit cost | CSI code | Cost type | Adjusted qty | Total | Pages
    row 4+  one row per estimate line

Rows never move: a new line goes at the bottom and a line taken out of the
takeoff stays, with quantity 0, marked "not in the takeoff now" - so the
estimator's own sheets can point at QuantiSheet!H7 or look an item up by
name, and the reference keeps working.

* QuantiSheet -> Excel: quantities, adjusted quantities and totals, and
  any price changed in QuantiSheet.
* Excel -> QuantiSheet: the yellow columns (Waste %, Multiplier, Unit
  cost, CSI code, Cost type). A yellow cell can hold a formula that pulls
  from the estimator's own pricing sheet (=Pricing!F12): QuantiSheet reads
  the value Excel saved and never writes over the formula.

Conflicts are handled safely: the last synced value of every yellow cell
is kept with the job (quantisheet_xlsync.json), so each side's change is
known. A change on one side only is copied to the other. The same cell
changed on both sides is a conflict: neither is overwritten, both values
are listed, and the estimator picks one (Use Excel's / Use QuantiSheet's).

The workbook itself is edited in place, one sheet only: every other sheet,
chart, picture, macro and style in the file is copied byte for byte (the
file is a zip; only the QuantiSheet sheet's part, the workbook's sheet
list and "recalculate on open" are touched). A copy of the workbook is
kept before every write (the last 10, in the data folder), and nothing is
written while Excel has the file open (its ~$ lock file is there) - the
change waits and is written once Excel lets go.

Pure Python, no Qt: the same code runs in the browser (web build).
"""
import datetime as _dt
import hashlib
import json
import logging
import os
import re
import shutil
import zipfile
from xml.sax.saxutils import escape

from .dmoney import c2

log = logging.getLogger(__name__)

SHEET = "QuantiSheet"
EMBED = "quantisheet_xlsync.json"
HEAD_ROW, FIRST_ROW = 3, 4
COLS = ("key", "name", "type", "unit", "quantity", "waste", "multiplier",
        "unit_cost", "code", "cost_type", "adjusted", "total", "pages")
TITLES = ("Key", "Item", "Type", "Unit", "Quantity", "Waste %",
          "Multiplier", "Unit cost", "CSI code", "Cost type",
          "Adjusted qty", "Total", "Pages")
EDITABLE = ("waste", "multiplier", "unit_cost", "code", "cost_type")
NUMERIC = ("waste", "multiplier", "unit_cost")
LETTER = {k: chr(ord("A") + i) for i, k in enumerate(COLS)}
GONE = "not in the takeoff now"
YELLOW = "FFFFF2CC"
KEEP_BACKUPS = 10
NS_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
NS_R = ("http://schemas.openxmlformats.org/officeDocument/2006/"
        "relationships")
WS_TYPE = ("http://schemas.openxmlformats.org/officeDocument/2006/"
           "relationships/worksheet")
WS_CT = ("application/vnd.openxmlformats-officedocument.spreadsheetml."
         "worksheet+xml")


class SyncError(ValueError):
    pass


class Locked(SyncError):
    """Excel has the workbook open; the write waits."""


# ---- the link, kept in the job ------------------------------------------------

def read_link(doc):
    from . import embfiles
    try:
        raw = embfiles.get(doc, EMBED)
        data = json.loads(raw.decode("utf-8")) if raw else None
    except Exception:                                     # noqa: BLE001
        data = None
    return data if isinstance(data, dict) and data.get("sheet") else None


def write_link(doc, link):
    from . import embfiles
    embfiles.put(doc, EMBED, json.dumps(link).encode("utf-8"),
                 desc="QuantiSheet Excel Live Sync")


def unlink(doc):
    from . import embfiles
    try:
        embfiles.delete(doc, EMBED)
    except Exception:                                     # noqa: BLE001
        pass


def new_link(path):
    return {"sheet": os.path.basename(path), "path": os.path.abspath(path),
            "base": {}, "order": [], "synced": "", "sig": "",
            "conflicts": []}


def signature(path):
    """size and sha256 of the file (changes when anyone saves it)."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return f"{os.path.getsize(path)}:{h.hexdigest()[:24]}"


def excel_has_it_open(path):
    """Excel's owner file (~$Book.xlsx) sits beside a workbook it has
    open, on Windows and Mac; LibreOffice's (.~lock.Book.xlsx#) on Linux."""
    d, n = os.path.split(os.path.abspath(path))
    for cand in ("~$" + n, "~$" + n[2:], ".~lock." + n + "#"):
        if os.path.exists(os.path.join(d, cand)):
            return True
    return False


# ---- values -------------------------------------------------------------------

def _norm(field, v):
    if field in NUMERIC:
        if v is None or (isinstance(v, str) and not v.strip()):
            return 1.0 if field == "multiplier" else 0.0
        try:
            f = float(str(v).replace("$", "").replace(",", "").replace(
                "%", ""))
        except ValueError:
            return None                       # unreadable: not a change
        return round(f, 6)
    return " ".join(str(v or "").split())


def _same(field, a, b):
    if field in NUMERIC:
        if a is None or b is None:
            return a is b
        return abs(float(a) - float(b)) < 1e-6
    return (a or "") == (b or "")


def qs_lines(doc):
    """{key: line} from the job's estimate, in its own order."""
    from . import estimate as est
    out = {}
    for g in est.lines(doc):
        k = est.key_of(g["name"], g["type"], g["unit"])
        out[k] = {"key": k, "name": g["name"], "type": g["type"],
                  "unit": g["unit"], "quantity": g["quantity"],
                  "adjusted": g["adjusted"], "total": g["total"],
                  "pages": g["pages"]}
        for f in EDITABLE:
            out[k][f] = _norm(f, g.get(f))
    return out


# ---- reading the workbook --------------------------------------------------------

def read_sheet(path):
    """The QuantiSheet sheet as {"rows": {key: {field: value}}, "order":
    [keys], "formulas": {key: {field}}, "extra": [[values]]} ({} rows
    when the workbook has no such sheet yet)."""
    import openpyxl
    out = {"rows": {}, "order": [], "formulas": {}, "extra": []}
    try:
        wb_v = openpyxl.load_workbook(path, data_only=True, read_only=True)
        wb_f = openpyxl.load_workbook(path, data_only=False, read_only=True)
    except Exception as e:                                # noqa: BLE001
        raise SyncError(f"The workbook couldn't be read: {e}") from e
    try:
        if SHEET not in wb_v.sheetnames:
            return out
        vals = list(wb_v[SHEET].iter_rows(min_row=FIRST_ROW,
                                          values_only=True))
        forms = list(wb_f[SHEET].iter_rows(min_row=FIRST_ROW,
                                           values_only=True))
    finally:
        wb_v.close()
        wb_f.close()
    for i, row in enumerate(vals):
        row = list(row) + [None] * (len(COLS) - len(row))
        frow = list(forms[i]) + [None] * len(COLS) if i < len(forms) \
            else [None] * len(COLS)
        key = row[0]
        if not key or not str(key).strip():
            if any(v not in (None, "") for v in row):
                out["extra"].append(row[:len(COLS)])
            continue
        key = str(key)
        fs = {f for c, f in enumerate(COLS) if f in EDITABLE and
              isinstance(frow[c], str) and frow[c].startswith("=")}
        rec = {}
        for c, f in enumerate(COLS):
            rec[f] = _norm(f, row[c]) if f in EDITABLE else row[c]
            if f in fs and row[c] is None:
                rec[f] = None     # a formula never calculated: no value yet
        out["rows"][key] = rec
        out["order"].append(key)
        if fs:
            out["formulas"][key] = sorted(fs)
    return out


# ---- the sync ------------------------------------------------------------------

def plan(qs, xl, base):
    """What to do, field by field (nothing changed yet):
    {"to_qs": {key: {field: value}}, "to_xl": {key: {field: value}},
     "conflicts": [{key, name, field, excel, quantisheet}],
     "base": the new last-synced values, "formula_blocked": [...]}."""
    to_qs, to_xl, conflicts, blocked = {}, {}, [], []
    new_base = {}
    rows, forms = xl.get("rows", {}), xl.get("formulas", {})
    for k, q in qs.items():
        x = rows.get(k)
        b = base.get(k) or {}
        nb = {}
        for f in EDITABLE:
            qv = q.get(f)
            if x is None:                       # new line: QuantiSheet's
                to_xl.setdefault(k, {})[f] = qv
                nb[f] = qv
                continue
            xv = x.get(f)
            if xv is None:                      # unreadable cell: keep QS
                nb[f] = b.get(f, qv)
                continue
            if _same(f, qv, xv):
                nb[f] = qv
            elif f in b and _same(f, qv, b[f]):
                to_qs.setdefault(k, {})[f] = xv     # Excel changed it
                nb[f] = xv
            elif f in b and _same(f, xv, b[f]):
                if f in forms.get(k, ()):          # never over a formula
                    blocked.append({"key": k, "name": q["name"],
                                    "field": f, "quantisheet": qv,
                                    "excel": xv})
                    conflicts.append(dict(blocked[-1], formula=True))
                    if f in b:
                        nb[f] = b[f]
                    continue
                to_xl.setdefault(k, {})[f] = qv     # QuantiSheet changed
                nb[f] = qv
            elif not b:
                # first sync and they differ: the workbook's own value
                # (the estimator typed it there) unless it's blank
                if f in NUMERIC and not xv and qv:
                    to_xl.setdefault(k, {})[f] = qv
                    nb[f] = qv
                elif f not in NUMERIC and not xv and qv:
                    to_xl.setdefault(k, {})[f] = qv
                    nb[f] = qv
                else:
                    to_qs.setdefault(k, {})[f] = xv
                    nb[f] = xv
            else:
                conflicts.append({"key": k, "name": q["name"], "field": f,
                                  "excel": xv, "quantisheet": qv})
                if f in b:
                    nb[f] = b[f]            # stays a conflict next time
        new_base[k] = nb
    return {"to_qs": to_qs, "to_xl": to_xl, "conflicts": conflicts,
            "base": new_base, "formula_blocked": blocked}


LABEL = dict(zip(COLS, TITLES))


def describe_conflict(c):
    return (f"{c['name']} - {LABEL[c['field']]}: Excel has "
            f"{c['excel']!r}, QuantiSheet has {c['quantisheet']!r}" +
            (" (Excel's is a formula; change it in Excel)"
             if c.get("formula") else ""))


def sync(doc, path, write_doc=None, now=None):
    """One round both ways. `doc` is the job (its estimate read); prices
    from Excel are written into `write_doc` (default `doc`).

    Returns {"to_qs": n, "to_xl": n, "conflicts": [...], "written": bool,
    "waiting": "" or why the workbook wasn't written, "total": $,
    "lines": n}. SyncError when the workbook can't be read."""
    from . import estimate as est
    write_doc = write_doc if write_doc is not None else doc
    if not os.path.isfile(path):
        raise SyncError(f"The workbook isn't there any more: {path}")
    link = read_link(write_doc) or new_link(path)
    if os.path.basename(path) != link.get("sheet"):
        link = dict(new_link(path), base={})     # a different workbook
    link["path"] = os.path.abspath(path)
    sig0 = signature(path)
    xl = read_sheet(path)
    qs = qs_lines(doc)
    base = link.get("base") or {}
    p = plan(qs, xl, base)
    # Excel -> QuantiSheet (into the job; the estimate is read again so
    # the totals Excel gets back match)
    for k, fields in p["to_qs"].items():
        name, mtype, unit = qs[k]["name"], qs[k]["type"], qs[k]["unit"]
        est.set_price(write_doc, name, mtype, unit, **fields)
        if write_doc is not doc:
            est.set_price(doc, name, mtype, unit, **fields)
    if p["to_qs"]:
        qs = qs_lines(doc)
    # the sheet: every line, in a stable order
    order = [k for k in (xl["order"] or link.get("order") or []) if k]
    order += [k for k in qs if k not in order]
    rows = []
    for k in order:
        if k in qs:
            r = dict(qs[k])
            x = xl["rows"].get(k)
            for f in EDITABLE:
                # Excel's own value stays unless QuantiSheet's goes over it
                if x is not None and f not in p["to_xl"].get(k, {}) and \
                        x.get(f) is not None:
                    r[f] = x[f]
            rows.append(r)
        else:
            x = dict(xl["rows"].get(k) or {"key": k, "name": k})
            x.update(quantity=0, adjusted=0, total=0, pages=GONE)
            rows.append(x)
    total = c2(sum(float(r.get("total") or 0) for r in rows))
    stamp = (now or _dt.datetime.now()).strftime("%Y-%m-%d %H:%M")
    waiting = ""
    written = False
    want_write = bool(p["to_xl"]) or _sheet_differs(xl, rows) or \
        not xl["order"]
    if want_write:
        if excel_has_it_open(path):
            waiting = ("Excel has the workbook open: QuantiSheet's "
                       "changes go in when it is saved and closed.")
        elif signature(path) != sig0:
            waiting = "The workbook changed while syncing; trying again."
        else:
            try:
                write_sheet(path, rows, total, stamp, xl["formulas"])
                written = True
            except PermissionError:
                waiting = ("The workbook is in use (open in Excel?): "
                           "QuantiSheet's changes go in when it is closed.")
    if written or not want_write:
        link["base"] = p["base"]
        link["order"] = order
        link["sig"] = signature(path)
    else:
        # Excel -> QS done; QS -> Excel still owed: keep the old base for
        # those fields so the next round still sees them as changed
        nb = dict(p["base"])
        for k, fields in p["to_xl"].items():
            for f in fields:
                if f in (base.get(k) or {}):
                    nb.setdefault(k, {})[f] = base[k][f]
                else:
                    nb.setdefault(k, {}).pop(f, None)
        link["base"] = nb
        link["order"] = order
    link["synced"] = stamp
    link["conflicts"] = p["conflicts"]
    link["total"] = total
    write_link(write_doc, link)
    return {"to_qs": sum(len(v) for v in p["to_qs"].values()),
            "to_xl": sum(len(v) for v in p["to_xl"].values()) if written
            else 0, "conflicts": p["conflicts"], "written": written,
            "waiting": waiting, "total": total, "lines": len(qs),
            "synced": stamp, "changed_qs": bool(p["to_qs"])}


def resolve(doc, path, choices, write_doc=None):
    """Settle conflicts: choices {(key, field): "excel"|"quantisheet"}
    (JSON: [[key, field, side]]), then sync."""
    if isinstance(choices, list):
        choices = {(k, f): s for k, f, s in choices}
    write_doc = write_doc if write_doc is not None else doc
    link = read_link(write_doc) or new_link(path)
    xl = read_sheet(path)
    qs = qs_lines(doc)
    base = link.get("base") or {}
    for (k, f), side in choices.items():
        if k not in qs or f not in EDITABLE:
            continue
        x = (xl["rows"].get(k) or {}).get(f)
        # make the chosen side the only change since the last sync
        base.setdefault(k, {})[f] = qs[k][f] if side == "excel" else x
    link["base"] = base
    write_link(write_doc, link)
    return sync(doc, path, write_doc=write_doc)


def _sheet_differs(xl, rows):
    """True when the sheet's quantities/totals aren't what they should be
    (a takeoff change QuantiSheet must show in Excel)."""
    have = xl.get("rows", {})
    if [r["key"] for r in rows] != xl.get("order"):
        return True
    for r in rows:
        x = have.get(r["key"]) or {}
        for f in ("name", "quantity", "adjusted", "total", "pages"):
            a, b = r.get(f), x.get(f)
            if isinstance(a, (int, float)) or isinstance(b, (int, float)):
                try:
                    if abs(float(a or 0) - float(b or 0)) > 1e-6:
                        return True
                except (TypeError, ValueError):
                    return True
            elif str(a or "") != str(b or ""):
                return True
    return False


# ---- writing one sheet into an existing workbook ----------------------------------

def _cell_xml(ref, v, style=None):
    s = f' s="{style}"' if style is not None else ""
    if v is None or v == "":
        return f'<c r="{ref}"{s}/>' if style is not None else ""
    if isinstance(v, bool):
        v = str(v)
    if isinstance(v, (int, float)):
        return f'<c r="{ref}"{s}><v>{repr(float(v)) if isinstance(v, float) else v}</v></c>'
    t = escape(str(v))
    return (f'<c r="{ref}"{s} t="inlineStr"><is><t xml:space="preserve">'
            f'{t}</t></is></c>')


def _old_cells(xml):
    """{ref: raw <c> xml} of an existing sheet part."""
    out = {}
    for m in re.finditer(r'<c\b[^>]*\br="([A-Z]+\d+)"[^>]*?(?:/>|>.*?</c>)',
                         xml, re.S):
        out[m.group(1)] = m.group(0)
    return out


def sheet_xml(rows, total, stamp, formulas, old_xml="", styles=None):
    styles = styles or {}
    yellow, bold = styles.get("yellow"), styles.get("bold")
    old = _old_cells(old_xml) if old_xml else {}
    out = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
           f'<worksheet xmlns="{NS_MAIN}" xmlns:r="{NS_R}">',
           '<sheetPr><tabColor rgb="FF0E6A60"/></sheetPr>',
           '<sheetViews><sheetView workbookViewId="0"><pane ySplit="3" '
           'topLeftCell="A4" activePane="bottomLeft" state="frozen"/>'
           '</sheetView></sheetViews>',
           '<cols><col min="1" max="1" width="14" customWidth="1" '
           'hidden="1"/><col min="2" max="2" width="38" customWidth="1"/>'
           '<col min="3" max="13" width="13" customWidth="1"/></cols>',
           '<sheetData>']
    title = (f"QuantiSheet estimate, synced {stamp}. The yellow columns "
             "go back into QuantiSheet (a formula there is fine); the "
             "rest comes from the takeoff. Point your own sheets here; "
             "rows never move.")
    out.append(f'<row r="1">{_cell_xml("A1", title, bold)}</row>')
    out.append(f'<row r="2">{_cell_xml("B2", "Estimate total", bold)}'
               f'{_cell_xml("L2", total, bold)}</row>')
    out.append('<row r="3">' + "".join(
        _cell_xml(f"{LETTER[c]}3", t, bold) for c, t in zip(COLS, TITLES))
        + '</row>')
    for i, r in enumerate(rows):
        n = FIRST_ROW + i
        cells = []
        for c in COLS:
            ref = f"{LETTER[c]}{n}"
            if c in EDITABLE and c in (formulas.get(r["key"]) or ()) and \
                    ref in old:
                cells.append(old[ref])          # the estimator's formula
                continue
            v = r.get(c)
            if c in ("quantity", "adjusted", "total") and v in (None, ""):
                v = 0
            cells.append(_cell_xml(ref, v, yellow if c in EDITABLE else
                                   None))
        out.append(f'<row r="{n}">' + "".join(cells) + "</row>")
    out.append("</sheetData></worksheet>")
    return "".join(out)


def _rels_target(rels_xml, rid):
    m = re.search(r'<Relationship\b[^>]*\bId="%s"[^>]*/>' % re.escape(rid),
                  rels_xml)
    if not m:
        return None
    t = re.search(r'\bTarget="([^"]+)"', m.group(0)).group(1)
    t = t.lstrip("/")
    return t if t.startswith("xl/") else "xl/" + t


def _count(element, n):
    """An element's opening tag with its count="" set to n."""
    head = element.split(">", 1)[0] + ">"
    if 'count="' in head:
        return re.sub(r'count="\d+"', f'count="{n}"', head, count=1)
    return head


def _styles(styles_xml):
    """(new styles.xml, {"yellow": xf index, "bold": xf index}) - our two
    cell styles added once (found again on later syncs)."""
    try:
        fills = re.search(r"<fills\b[^>]*>(.*?)</fills>", styles_xml, re.S)
        xfs = re.search(r"<cellXfs\b[^>]*>(.*?)</cellXfs>", styles_xml, re.S)
        fonts = re.search(r"<fonts\b[^>]*>(.*?)</fonts>", styles_xml, re.S)
        if not (fills and xfs and fonts):
            return styles_xml, {}
        fill_list = re.findall(r"<fill\b.*?</fill>|<fill\b[^>]*/>",
                               fills.group(1), re.S)
        font_list = re.findall(r"<font\b.*?</font>|<font\b[^>]*/>",
                               fonts.group(1), re.S)
        xf_list = re.findall(r"<xf\b.*?</xf>|<xf\b[^>]*/>", xfs.group(1),
                             re.S)
        new = styles_xml
        fid = next((i for i, f in enumerate(fill_list) if YELLOW in f), None)
        if fid is None:
            fid = len(fill_list)
            fill = (f'<fill><patternFill patternType="solid"><fgColor rgb='
                    f'"{YELLOW}"/><bgColor indexed="64"/></patternFill>'
                    '</fill>')
            body = fills.group(1) + fill
            new = new.replace(fills.group(0), _count(fills.group(0), fid + 1) + body + "</fills>", 1)
        bid = next((i for i, f in enumerate(font_list)
                    if 'qs-bold' in f), None)
        if bid is None:
            bid = len(font_list)
            font = '<font><b/><sz val="11"/><name val="Calibri"/>' \
                   '<family val="2"/><scheme val="minor"/></font>'
            # (a marker can't go in a font; find it by its exact shape)
            same = next((i for i, f in enumerate(font_list) if f == font),
                        None)
            if same is not None:
                bid = same
            else:
                fonts2 = re.search(r"<fonts\b[^>]*>(.*?)</fonts>", new, re.S)
                new = new.replace(fonts2.group(0), _count(fonts2.group(0), bid + 1) +
                    fonts2.group(1) + font + "</fonts>", 1)
        want_y = (f'<xf numFmtId="0" fontId="0" fillId="{fid}" '
                  'borderId="0" xfId="0" applyFill="1"/>')
        want_b = (f'<xf numFmtId="0" fontId="{bid}" fillId="0" '
                  'borderId="0" xfId="0" applyFont="1"/>')
        xfs2 = re.search(r"<cellXfs\b[^>]*>(.*?)</cellXfs>", new, re.S)
        cur = re.findall(r"<xf\b.*?</xf>|<xf\b[^>]*/>", xfs2.group(1), re.S)
        add = [x for x in (want_y, want_b) if x not in cur]
        allx = cur + add
        if add:
            new = new.replace(xfs2.group(0), _count(xfs2.group(0), len(allx)) + xfs2.group(1) +
                "".join(add) + "</cellXfs>", 1)
        del xf_list
        return new, {"yellow": allx.index(want_y), "bold": allx.index(want_b)}
    except Exception:                                     # noqa: BLE001
        log.debug("styles left as they are", exc_info=True)
        return styles_xml, {}


def write_sheet(path, rows, total, stamp, formulas=None):
    """Put the QuantiSheet sheet into the workbook at `path` (made if it
    isn't there), every other part of the file copied as it is. A copy of
    the workbook is kept first."""
    formulas = formulas or {}
    backup(path)
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        parts = {n: z.read(n) for n in names}
        infos = {i.filename: i for i in z.infolist()}
    wb = parts["xl/workbook.xml"].decode("utf-8")
    rels_name = "xl/_rels/workbook.xml.rels"
    rels = parts[rels_name].decode("utf-8")
    ct = parts["[Content_Types].xml"].decode("utf-8")
    m = re.search(r'<sheet\b[^>]*\bname="%s"[^>]*/>' % re.escape(SHEET), wb)
    old_xml = ""
    if m:
        rid = re.search(r'\s(?:\w+:)?id="([^"]+)"', m.group(0))
        target = _rels_target(rels, rid.group(1))
        old_xml = parts.get(target, b"").decode("utf-8", "replace")
    else:
        ids = [int(x) for x in re.findall(r'\bsheetId="(\d+)"', wb)] or [0]
        rids = re.findall(r'\bId="rId(\d+)"', rels)
        rid = f"rId{max([int(x) for x in rids] or [0]) + 1}"
        n = 1
        while f"xl/worksheets/sheet{n}.xml" in parts:
            n += 1
        target = f"xl/worksheets/sheet{n}.xml"
        rels = rels.replace(
            "</Relationships>",
            f'<Relationship Id="{rid}" Type="{WS_TYPE}" '
            f'Target="worksheets/sheet{n}.xml"/></Relationships>')
        # the r: prefix declared on the element itself (openpyxl's files
        # declare it per sheet, Excel's on the workbook)
        wb = re.sub(r"</sheets>", f'<sheet xmlns:r="{NS_R}" name="{SHEET}" '
                    f'sheetId="{max(ids) + 1}" r:id="{rid}"/></sheets>', wb,
                    count=1)
        ct = ct.replace("</Types>", f'<Override PartName="/{target}" '
                        f'ContentType="{WS_CT}"/></Types>')
    # recalculate on open, so the estimator's formulas see the new numbers
    if re.search(r"<calcPr\b", wb):
        cp = re.search(r"<calcPr\b[^>]*?/?>", wb).group(0)
        if "fullCalcOnLoad" not in cp:
            wb = wb.replace(cp, cp.replace("<calcPr", '<calcPr '
                                           'fullCalcOnLoad="1"', 1), 1)
    else:
        wb = re.sub(r"(</sheets>(?:\s*<definedNames>.*?</definedNames>)?)",
                    r'\1<calcPr fullCalcOnLoad="1"/>', wb, count=1,
                    flags=re.S)
    # a calc chain naming old cells makes Excel "repair" the file: it is
    # only a cache, so it goes (Excel makes it again)
    if "xl/calcChain.xml" in parts:
        parts.pop("xl/calcChain.xml")
        rels = re.sub(r'<Relationship\b[^>]*calcChain[^>]*/>', "", rels)
        ct = re.sub(r'<Override\b[^>]*calcChain[^>]*/>', "", ct)
    st_name = "xl/styles.xml"
    styles = {}
    if st_name in parts:
        new_st, styles = _styles(parts[st_name].decode("utf-8"))
        parts[st_name] = new_st.encode("utf-8")
    parts[target] = sheet_xml(rows, total, stamp, formulas, old_xml,
                              styles).encode("utf-8")
    parts["xl/workbook.xml"] = wb.encode("utf-8")
    parts[rels_name] = rels.encode("utf-8")
    parts["[Content_Types].xml"] = ct.encode("utf-8")
    tmp = path + ".qs-tmp"
    order = [n for n in names if n in parts] + [n for n in parts
                                                if n not in names]
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for n in order:
            info = infos.get(n)
            if info is not None:
                zi = zipfile.ZipInfo(n, date_time=info.date_time)
                zi.compress_type = info.compress_type
                zi.external_attr = info.external_attr
            else:
                zi = zipfile.ZipInfo(n, date_time=_dt.datetime.now(
                ).timetuple()[:6])
                zi.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(zi, parts[n])
    try:
        os.replace(tmp, path)
    except PermissionError:
        os.remove(tmp)
        raise
    return path


def backup_dir():
    from . import settings
    return os.path.join(settings.DIR, "excel_sync_backups")


def backup(path):
    """A copy of the workbook as it was, the last KEEP_BACKUPS kept."""
    d = backup_dir()
    os.makedirs(d, exist_ok=True)
    stem, ext = os.path.splitext(os.path.basename(path))
    stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    dest = os.path.join(d, f"{stem} {stamp}{ext}")
    shutil.copy2(path, dest)
    mine = sorted(n for n in os.listdir(d) if n.startswith(stem + " ")
                  and n.endswith(ext))
    for n in mine[:-KEEP_BACKUPS]:
        try:
            os.remove(os.path.join(d, n))
        except OSError:
            pass
    return dest


def new_workbook(path):
    """A fresh workbook for a job that has none yet: the QuantiSheet sheet
    and an empty "My Pricing" sheet to build on."""
    import openpyxl
    wb = openpyxl.Workbook()
    wb.active.title = "My Pricing"
    wb.active["A1"] = ("Your own pricing, formulas and bid summary go "
                       "here. Point at the QuantiSheet sheet, e.g. "
                       "=QuantiSheet!L2 for the estimate total.")
    wb.save(path)
    return path
