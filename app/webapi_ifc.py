"""3D Model Quantities and Check Model Clashes for QuantiSheet on the web
(Dec 12, Jon: "build it all", every version): the desktop's own
ifcmodel.py and ifcclash.py, run in the browser by web-ifc.js through
web-py.js. The model file is read on the device and never uploaded.

    ifc_read     {model}                     rows, summary, storeys
    ifc_add      {path, out, model, keys}    ticked rows onto the job's
                                             estimate (out: the job)
    ifc_compare  {path, model}               Model vs Drawings
    ifc_csv      {model, out, storey?}       the quantities as CSV
    clash_load   {which: "a"|"b", model}     a model for the clash check
                                             (b omitted or None: A itself)
    clash_run    {cats_a, cats_b, tolerance_in, clearance_in}
    clash_csv / clash_bcf {out}              the last check's clashes

A key is a row's (category, type, storey), so ticks survive a storey
filter on the page.
"""
from . import ifcclash as ic
from . import ifcmodel as im

_CLASH = {"a": None, "b": None, "hits": []}


def _rows(model):
    text = im.load(model)
    rows = im.read(model, text)
    return text, rows


def _key(r):
    return [r["category"], r["type"], r["storey"]]


def ifc_read(model):
    import os
    text, rows = _rows(model)
    info = im.summary(model, text, rows)
    out = [{"key": _key(r), "category": r["category"], "type": r["type"],
            "storey": r["storey"], "count": r["count"],
            "length": r["length"], "area": r["area"], "volume": r["volume"],
            "from": _from(r), "names": r["names"]} for r in rows]
    return {"rows": out, "info": info,
            "storeys": sorted({r["storey"] for r in rows if r["storey"]}),
            "name": info.get("project") or os.path.basename(model)}


def _from(r):
    n, shape, none = r["count"], r.get("shape", 0), r.get("no_qty", 0)
    if none >= n:
        return "count only"
    if not shape:
        return "quantity sets"
    word = "shape (approx)" if r.get("approx") else "shape"
    return word if shape >= n and not r["has_qty"] else "sets + " + word


def _pick(rows, keys):
    want = {tuple(k) for k in keys or []}
    return [r for r in rows if tuple(_key(r)) in want]


def ifc_add(path, out, model, keys):
    from . import webapi
    _text, rows = _rows(model)
    doc = webapi._raw(path)
    try:
        added, updated = im.add_to_estimate(doc, _pick(rows, keys), model)
        got = webapi._save(doc, out)
    finally:
        doc.close()
    return dict(got, added=added, updated=updated)


def ifc_compare(path, model):
    from . import webapi
    from . import estimate
    _text, rows = _rows(model)
    doc = webapi._open(path)
    try:
        got = im.compare(rows, estimate.lines(doc))
    finally:
        doc.close()
    return {"rows": got}


def ifc_csv(model, out, storey=None):
    _text, rows = _rows(model)
    if storey:
        rows = [r for r in rows if r["storey"] == storey]
    im.to_csv(rows, out)
    return {"out": out}


def clash_load(which, model=None, name=None):
    import os
    if which not in ("a", "b"):
        raise ValueError("which is a or b")
    if which == "b" and not model:
        _CLASH["b"] = None
    else:
        _CLASH[which] = ic.load(model, label=name or os.path.basename(model))
    _CLASH["hits"] = []
    a, b = _CLASH["a"], _CLASH["b"] or _CLASH["a"]
    return {"a": _desc(_CLASH["a"]), "b": _desc(_CLASH["b"]),
            "cats_a": a.categories() if a else [],
            "cats_b": b.categories() if b else []}


def _desc(m):
    if m is None:
        return None
    return {"name": m.label, "elements": len(m.elements),
            "skipped": len(m.skipped)}


def clash_run(cats_a=None, cats_b=None, tolerance_in=0.5, clearance_in=0):
    a = _CLASH["a"]
    if a is None:
        raise ValueError("Open model A first.")
    hits = ic.run(a, _CLASH["b"] or a, set(cats_a or []) or None,
                  set(cats_b or []) or None,
                  tolerance_ft=float(tolerance_in or 0) / 12,
                  clearance_ft=float(clearance_in or 0) / 12)
    _CLASH["hits"] = hits
    return {"rows": ic.plain(hits),
            "summary": [list(s) for s in ic.summary(hits)],
            "hard": sum(1 for h in hits if h["kind"] == "hard")}


def clash_csv(out):
    return {"out": ic.to_csv(_CLASH["hits"], out)}


def clash_bcf(out):
    a = _CLASH["a"]
    return {"out": ic.to_bcf(_CLASH["hits"], out, a.label if a else "")}


CALLS = {"ifc_read": ifc_read, "ifc_add": ifc_add,
         "ifc_compare": ifc_compare, "ifc_csv": ifc_csv,
         "clash_load": clash_load, "clash_run": clash_run,
         "clash_csv": clash_csv, "clash_bcf": clash_bcf}
