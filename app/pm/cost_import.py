"""Actual costs from accounting into the job's Direct Costs.

Reads a job cost transaction list exported from Sage 300 CRE, Sage 100
Contractor, Sage Intacct, QuickBooks or anything else that can write a
CSV or Excel file with one cost per row. Headings are matched by name
(Date / Accounting Date, Vendor, Cost Code / Phase, Category / Cost Type,
Amount / Debit, Description, Invoice...), so no one layout is required.
A row brought in before (same date, vendor, code, amount, invoice and
description) is skipped, so the same export can be imported again after
more costs post. Rows with no amount or no cost code are listed, not
imported. Costs come in as Approved (accounting already posted them).
"""
import datetime as _dt
import hashlib
import re
from decimal import Decimal, InvalidOperation

from ..dmoney import c2 as _c2

MAP = {
    "date": ["accounting date", "transaction date", "trans date",
             "posting date", "date", "invoice date"],
    "vendor": ["vendor name", "vendor", "payee", "name", "employee",
               "source name"],
    "cost_code": ["cost code", "phase", "phase code", "costcode", "code",
                  "task", "wbs"],
    "category": ["category", "cost type", "cost category", "type",
                 "cost class"],
    "amount": ["amount", "cost", "debit", "actual cost", "total",
               "extended cost", "jtd cost"],
    "credit": ["credit"],
    "description": ["description", "transaction description", "memo",
                    "comment", "desc"],
    "invoice": ["invoice", "invoice number", "invoice no", "reference",
                "ref", "document", "document number"],
    "quantity": ["units", "quantity", "qty", "hours"],
    "unit": ["unit of measure", "um", "uom", "unit"],
    "job": ["job", "job number", "project", "project id"],
    # a transaction's own id from a live accounting link (acctlink.py):
    # the cost is then known by it, so a later change there updates it
    "link_key": ["link key"],
}
CATS = {"l": "Labor", "labor": "Labor", "labour": "Labor",
        "m": "Material", "material": "Material", "materials": "Material",
        "s": "Subcontractor", "sub": "Subcontractor",
        "subcontract": "Subcontractor", "subcontractor": "Subcontractor",
        "e": "Equipment", "equipment": "Equipment", "eq": "Equipment",
        "o": "Other", "other": "Other", "oh": "Overhead",
        "overhead": "Overhead", "g": "Overhead"}
_DATES = ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%m-%d-%Y", "%d-%b-%Y",
          "%Y/%m/%d", "%b %d, %Y")


def _norm(h):
    return re.sub(r"[^a-z0-9]+", " ", str(h or "").lower()).strip()


def _money(v):
    t = str(v or "").strip().replace("$", "").replace(",", "")
    if not t:
        return None
    neg = t.startswith("(") and t.endswith(")") or t.endswith("-")
    t = t.strip("()-").strip() if neg else t
    try:
        d = Decimal(t)
    except InvalidOperation:
        return None
    return -d if neg else d


def _date(v):
    t = str(v or "").strip().split("T")[0].split(" ")[0] \
        if not re.match(r"[A-Za-z]", str(v or "").strip()) \
        else str(v).strip()
    for f in _DATES:
        try:
            return _dt.datetime.strptime(t, f).date().isoformat()
        except ValueError:
            continue
    return ""


def columns(head):
    """{field: column index} from the headings."""
    low = [_norm(h) for h in head]
    out, used = {}, set()
    for field, names in MAP.items():
        for nm in names:
            hit = next((i for i, h in enumerate(low)
                        if h == nm and i not in used), None)
            if hit is not None:
                out[field] = hit
                used.add(hit)
                break
    return out


def key_of(rec):
    blob = "|".join(str(rec.get(k) or "") for k in
                    ("date", "vendor", "cost_code", "amount", "invoice",
                     "description", "category"))
    return hashlib.sha1(blob.encode("utf-8")).hexdigest()[:16]


def read(path, job=None):
    """(records, problems) from the file. `job`: keep only rows of this
    job number when the file has a Job column."""
    from .. import costbook
    head, rows = costbook.read_sheet(path)
    return records(head, rows, job=job)


def records(head, rows, job=None, source="accounting import"):
    """(records, problems) from a table: the headings and the rows of a
    file, or what a live accounting link read (acctlink.py)."""
    from .. import csi
    cols = columns(head)
    if "amount" not in cols or "cost_code" not in cols:
        raise ValueError(
            "This file needs a Cost Code (or Phase) column and an Amount "
            "column, with the headings in the first row. Export the job "
            "cost transactions from your accounting program as CSV or "
            "Excel and pick that file.")
    recs, problems, other_jobs = [], [], 0
    if job and "job" in cols:
        j = cols["job"]
        names = {_norm(r[j]) for r in rows if j < len(r) and r[j]
                 and not re.fullmatch(r"(grand |job |report )?totals?",
                                      _norm(r[j]))}
        if _norm(job) not in names:
            if len(names) > 1:
                problems.append(
                    f"The file has {len(names)} jobs and none is numbered "
                    f"{job}; every row was read. Check the costs belong "
                    "to this job.")
            job = None                    # numbered differently there
    for n, row in enumerate(rows, 2):
        def cell(f):
            i = cols.get(f)
            return str(row[i]).strip() if i is not None and i < len(row) \
                and row[i] is not None else ""
        if any(re.fullmatch(r"(grand |job |report )?totals?", _norm(cell(f)))
               for f in ("job", "cost_code", "description")):
            continue                                  # a totals row
        if job and "job" in cols and cell("job") and \
                _norm(cell("job")) != _norm(job):
            other_jobs += 1
            continue
        amt = _money(cell("amount"))
        cr = _money(cell("credit"))
        if amt is None and cr is not None:
            amt = -cr
        elif amt is not None and cr:
            amt -= cr
        label = cell("description") or cell("vendor") or f"row {n}"
        if amt is None or amt == 0:
            problems.append(f"{label}: no amount; skipped.")
            continue
        raw = cell("cost_code")
        if not raw:
            problems.append(f"{label}: no cost code; skipped.")
            continue
        packed = re.sub(r"[-\s]", "", raw)
        code = csi.parse_code(raw) or (
            csi.parse_code(packed) if re.fullmatch(r"\d{6}", packed)
            else "") or raw
        rec = {"date": _date(cell("date")) or _dt.date.today().isoformat(),
               "vendor": cell("vendor") or "(from accounting)",
               "cost_code": code, "amount": float(_c2(amt)),
               "description": cell("description"),
               "category": CATS.get(cell("category").lower(), "Material")
               if cell("category") else "Material",
               "status": "Approved", "source": source}
        if cell("invoice"):
            rec["invoice"] = cell("invoice")
        q = _money(cell("quantity"))
        if q:
            rec["quantity"] = float(q)
            if cell("unit"):
                rec["unit"] = cell("unit")
        rec["import_key"] = key_of(rec)
        if cell("link_key"):
            rec["import_key"] = rec["link_key"] = cell("link_key")
        recs.append(rec)
    if other_jobs:
        problems.append(f"{other_jobs} row(s) belong to other jobs; "
                        "skipped.")
    return recs, problems


def run(store, recs):
    """Add the costs not already brought in. Returns (added, skipped,
    total added $)."""
    have = {r.get("import_key") for r in store.list("cost")
            if r.get("import_key")}
    added, skipped, total = 0, 0, Decimal(0)
    for rec in recs:
        if rec["import_key"] in have:
            skipped += 1
            continue
        store.save_record("cost", dict(rec))
        have.add(rec["import_key"])
        added += 1
        total += Decimal(str(rec["amount"]))
    return added, skipped, float(_c2(total))


SYNCED = ("date", "vendor", "cost_code", "amount", "description",
          "category", "invoice", "quantity", "unit")


def sync(store, recs):
    """For a live accounting link: add the costs not here yet, and bring a
    cost that changed in accounting up to date (known by its link key).
    Returns {"added", "updated", "same", "locked", "total"}; total is the
    change in dollars."""
    have = {r.get("import_key"): r for r in store.list("cost")
            if r.get("import_key")}
    out = {"added": 0, "updated": 0, "same": 0, "locked": 0}
    total = Decimal(0)
    for rec in recs:
        old = have.get(rec["import_key"])
        if old is None:
            store.save_record("cost", dict(rec))
            have[rec["import_key"]] = rec
            out["added"] += 1
            total += Decimal(str(rec["amount"]))
            continue
        if not rec.get("link_key") or all(
                (old.get(k) or "") == (rec.get(k) or "") for k in SYNCED):
            out["same"] += 1
            continue
        new = dict(old)
        for k in SYNCED:
            if rec.get(k) in (None, ""):
                new.pop(k, None)
            else:
                new[k] = rec[k]
        try:
            store.save_record("cost", new)
        except Exception:                                 # noqa: BLE001
            out["locked"] += 1            # e.g. already on a pay period
            continue
        out["updated"] += 1
        total += Decimal(str(rec["amount"])) - \
            Decimal(str(old.get("amount") or 0))
    out["total"] = float(_c2(total))
    return out


def run_dialog(center, path=None):
    """Project Center > Import Actual Costs from Accounting."""
    import os
    from PySide6.QtWidgets import QFileDialog, QMessageBox
    title = "Import Actual Costs"
    if not path:
        path, _ = QFileDialog.getOpenFileName(
            center, "Job cost transactions from accounting", "",
            "CSV or Excel (*.csv *.xlsx *.xlsm);;All files (*)")
        if not path:
            return None
    try:
        job = (getattr(center.store, "data", None) or {}).get("number")
        recs, problems = read(path, job=job)
        added, skipped, total = run(center.store, recs)
    except (OSError, ValueError) as e:
        QMessageBox.warning(center, title, str(e))
        return None
    msg = (f"{added} cost(s) added, ${_c2(total):,.2f}, from "
           f"{os.path.basename(path)}.")
    if skipped:
        msg += f" {skipped} were already here and were skipped."
    if problems:
        msg += "\n\n" + "\n".join(problems[:12])
    QMessageBox.information(center, title, msg)
    try:
        center.home_dirty = True
        center.show_tool("cost")
    except Exception:                                     # noqa: BLE001
        pass
    return added, skipped, total
