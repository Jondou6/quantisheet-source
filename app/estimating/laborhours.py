"""Labor Hours (Dec 30, from the video notes: "labor workbook 47.45 h,
each labor line has its hour basis and Show on sheet"): every labor line
of the estimate with how its hours were worked out, and the markups it
came from, so each one opens its place on the sheet.

    rows(doc) -> [{key, item, part, qty, unit, per_unit, hours, cost,
                   crew, basis, group, refs, pages, sheets}]
    total(rws) -> hours
    target(doc, row) -> {"group", "refs", "page"} for estlink_ui.show_item
                        (None when the line has no markup: a typed line)

Hours come from the same place every total does: assemblies.rollup
(assembly parts, times the job's and the assembly's labor factors) and
the added lines' hours per unit. Nothing here changes the estimate.
"""
import logging

from .. import dmoney
from ..dmoney import c2 as _c2

log = logging.getLogger(__name__)


def _norm(name):
    return " ".join(str(name or "").split()).lower()


def _refs_by_assembly(doc):
    """{assembly name: [(page, ref)]} - the measurements each assembly
    prices, as the rollup finds them (the group name finds the assembly)."""
    from .. import assemblies
    out = {}
    try:
        job, lib = assemblies.read_job(doc), assemblies.library()
        found = {}
        for it in assemblies.measurements(doc):
            g = it.get("group") or ""
            if g not in found:
                a = assemblies.find(doc, g, job, lib)
                found[g] = a["name"] if a else None
            if found[g] and isinstance(it.get("ref"), dict):
                out.setdefault(found[g], []).append((it["page"],
                                                     dict(it["ref"])))
    except Exception:                                     # noqa: BLE001
        log.warning("assembly markups not found", exc_info=True)
    return out


def _refs_by_group(doc):
    """{normalized group name: [(page, ref)]} for the takeoff groups."""
    from .. import estlink
    try:
        return {_norm(g["group"]): g["refs"]
                for g in estlink.groups(doc, by_sheet=False)}
    except Exception:                                     # noqa: BLE001
        log.warning("takeoff markups not found", exc_info=True)
        return {}


def _sheets(doc, pages):
    from .. import estlink
    return ", ".join(estlink.sheet_label(doc, p) for p in pages[:6]) + \
        (f" +{len(pages) - 6}" if len(pages) > 6 else "")


def _num(v):
    return f"{_c2(v):,.2f}".rstrip("0").rstrip(".") if v else "0"


def rows(doc):
    from .. import assemblies, estimate_lines as EL
    if doc is None:
        return []
    try:
        rws, _t, _e = assemblies.rollup(doc)
    except Exception:                                     # noqa: BLE001
        log.warning("labor hours not worked out", exc_info=True)
        return []
    by_asm = _refs_by_assembly(doc)
    by_group = None
    lines = {}
    out = []
    for r in rws:
        if r.get("added"):
            if not lines:
                lines = {ln["id"]: ln for ln in EL.read(doc)}
            ln = lines.get(r.get("line_id")) or {}
            link = ln.get("link") or {}
            if by_group is None:
                by_group = _refs_by_group(doc)
            group = link.get("name") or ""
            refs = by_group.get(_norm(group), []) if group else []
            for p in r["parts"]:
                if not p.get("labor_hours"):
                    continue
                per = p["labor_hours"] / p["qty"] if p["qty"] else 0.0
                basis = (f"{_num(p['qty'])} {p['unit']} x {_num(per)} hr/"
                         f"{p['unit']} = {_num(p['labor_hours'])} hr")
                basis += (f"; quantity from takeoff {group}" if group else
                          "; quantity typed in the Estimate")
                out.append(_row(doc, f"added:{r.get('line_id')}", r["name"],
                                "", p, per, basis, group, refs))
            continue
        refs = by_asm.get(r["name"], [])
        adj = float(r.get("adjust") or 1)
        for p in r["parts"]:
            if not p.get("labor_hours"):
                continue
            per = p["labor_hours"] / p["qty"] if p["qty"] else 0.0
            basis = (f"{_num(p['qty'])} {p['unit']} x {_num(per)} hr/"
                     f"{p['unit']} = {_num(p['labor_hours'])} hr")
            if abs(adj - 1) > 1e-9:
                basis += f" (labor factor x{adj:g} included)"
            basis += f"; quantity from {r['items']} markup(s) of {r['name']}"
            out.append(_row(doc, f"assembly:{r['name']}:{p['name']}",
                            r["name"], p["name"], p, per, basis, r["name"],
                            refs))
    return out


def _row(doc, key, item, part, p, per, basis, group, refs):
    pages = sorted({pg for pg, _r in refs if isinstance(pg, int)})
    return {"key": key, "item": item, "part": part,
            "qty": p["qty"], "unit": p["unit"], "per_unit": per,
            "hours": p["labor_hours"],
            "cost": dmoney.cents(p.get("labor_cost") or 0),
            "crew": p.get("crew", ""), "basis": basis, "group": group,
            "refs": refs, "pages": pages,
            "sheets": _sheets(doc, pages) if pages else ""}


def total(rws):
    return _c2(sum(r["hours"] for r in rws))


def target(row):
    """What estlink_ui.show_item takes, or None (no markup)."""
    if not row or not row.get("refs"):
        return None
    return {"group": row["group"] or row["item"], "refs": row["refs"],
            "page": None}
