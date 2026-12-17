"""Hours from payroll or a time clock into the job's Time Cards.

Reads a time export (CSV or Excel, one row per person per day, or per
person per day per cost code) from a payroll or job cost program, a
time clock app or a
spreadsheet. Headings are matched by name: Date, Employee / Name, Class /
Trade, Hours (or Regular + Overtime), Cost Code / Phase, Job. Each day
becomes one time card: its crew lines are each person's hours that day,
and hours that carry a cost code are also listed under the day's cost
codes. A day brought in before with the same rows is skipped; a day whose
rows changed is listed, not overwritten. Cards come in as Submitted, for
someone to approve.
"""
import hashlib
import re

from .cost_import import _date, _money, _norm

MAP = {
    "date": ["date", "work date", "day", "shift date", "pay date"],
    "name": ["employee name", "employee", "name", "worker", "full name"],
    "class": ["class", "labor class", "trade", "classification", "craft",
              "pay class", "position"],
    "hours": ["hours", "total hours", "hrs", "regular hours", "reg hours",
              "regular", "reg"],
    "ot": ["overtime hours", "overtime", "ot hours", "ot"],
    "dt": ["double time hours", "double time", "doubletime", "dt"],
    "cost_code": ["cost code", "phase", "phase code", "code", "task"],
    "job": ["job", "job number", "project", "project id"],
    "notes": ["notes", "note", "comment", "description"],
}


def columns(head):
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


def _num(v):
    d = _money(v)
    return float(d) if d is not None else 0.0


def read(path, job=None):
    """(cards, problems): one time card record per day."""
    from .. import costbook
    head, rows = costbook.read_sheet(path)
    cols = columns(head)
    if not {"date", "name", "hours"} <= set(cols):
        raise ValueError(
            "This file needs a Date column, an Employee (or Name) column "
            "and an Hours column, with the headings in the first row.")
    if job and "job" in cols:
        j = cols["job"]
        names = {_norm(r[j]) for r in rows if j < len(r) and r[j]}
        if _norm(job) not in names:
            job = None                    # numbered differently there
    days, problems, other = {}, [], 0
    for row in rows:
        def cell(f):
            i = cols.get(f)
            return str(row[i]).strip() if i is not None and i < len(row) \
                and row[i] is not None else ""
        if any(re.fullmatch(r"(grand |job |report )?totals?",
                            _norm(cell(f)))
               for f in ("name", "date", "job")):
            continue
        if job and "job" in cols and cell("job") and \
                _norm(cell("job")) != _norm(job):
            other += 1
            continue
        name = cell("name")
        hours = _num(cell("hours")) + _num(cell("ot")) + _num(cell("dt"))
        d = _date(cell("date"))
        if not name and not cell("date"):
            continue
        if not d:
            problems.append(f"{name or 'A row'}: date \"{cell('date')}\" "
                            "not understood; skipped.")
            continue
        if not name:
            problems.append(f"{d}: a row with no name; skipped.")
            continue
        if hours <= 0:
            problems.append(f"{d} {name}: no hours; skipped.")
            continue
        day = days.setdefault(d, {"crew": {}, "codes": {}, "notes": []})
        k = (name, cell("class"))
        day["crew"][k] = day["crew"].get(k, 0.0) + hours
        if cell("cost_code"):
            day["codes"][cell("cost_code")] = \
                day["codes"].get(cell("cost_code"), 0.0) + hours
        if cell("notes") and cell("notes") not in day["notes"]:
            day["notes"].append(cell("notes"))
    cards = []
    for d in sorted(days):
        day = days[d]
        crew = [{"name": n, "class": c, "hours": round(h, 4)}
                for (n, c), h in sorted(day["crew"].items())]
        prod = [{"cost_code": c, "qty": "", "unit": "",
                 "hours": round(h, 4)}
                for c, h in sorted(day["codes"].items())]
        blob = repr((d, crew, prod))
        cards.append({
            "date": d, "crew": crew, "production": prod,
            "notes": "; ".join(day["notes"]), "status": "Submitted",
            "source": "time import",
            "import_key": hashlib.sha1(blob.encode("utf-8")).hexdigest()[:16],
        })
    if other:
        problems.append(f"{other} row(s) belong to other jobs; skipped.")
    return cards, problems


def total_hours(card):
    return sum(float(ln.get("hours") or 0) for ln in card.get("crew") or [])


def run(store, cards):
    """Add the days not already brought in. Returns (added, skipped,
    changed days, hours added)."""
    have = [r for r in store.list("timecard") if r.get("source") ==
            "time import"]
    keys = {r.get("import_key") for r in have}
    dates = {r.get("date") for r in have}
    added, skipped, changed, hours = 0, 0, [], 0.0
    for c in cards:
        if c["import_key"] in keys:
            skipped += 1
        elif c["date"] in dates:
            changed.append(c["date"])       # never overwritten silently
        else:
            store.save_record("timecard", dict(c))
            added += 1
            hours += total_hours(c)
    return added, skipped, changed, round(hours, 4)


def run_dialog(center, path=None):
    """Project Center > Import Hours (Payroll or Time Clock)."""
    import os
    from PySide6.QtWidgets import QFileDialog, QMessageBox
    title = "Import Hours"
    if not path:
        path, _ = QFileDialog.getOpenFileName(
            center, "Hours exported from payroll or a time clock", "",
            "CSV or Excel (*.csv *.xlsx *.xlsm);;All files (*)")
        if not path:
            return None
    try:
        job = (getattr(center.store, "data", None) or {}).get("number")
        cards, problems = read(path, job=job)
        added, skipped, changed, hours = run(center.store, cards)
    except (OSError, ValueError) as e:
        QMessageBox.warning(center, title, str(e))
        return None
    msg = (f"{added} day(s) added as time cards, {hours:g} hours, from "
           f"{os.path.basename(path)}.")
    if skipped:
        msg += f" {skipped} day(s) were already here and were skipped."
    if changed:
        msg += ("\n\nThese days are here already with different hours and "
                "were left as they are: " + ", ".join(changed[:10])
                + ". Delete the old card first if the new file is right.")
    if problems:
        msg += "\n\n" + "\n".join(problems[:12])
    QMessageBox.information(center, title, msg)
    try:
        center.home_dirty = True
        center.show_tool("timecard")
    except Exception:                                     # noqa: BLE001
        pass
    return added, skipped, changed, hours
