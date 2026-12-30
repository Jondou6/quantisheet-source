"""Check Pipe Crossings for QuantiSheet on the web (Dec 29, gap 16):
app/crossings.py, the desktop's own, through Pyodide, so iPhone, iPad,
Android and the website read the same levels and clearances off a
plan-and-profile sheet. Nothing here talks to a server."""
from . import webapi


def _rows(results):
    out = []
    for r in results:
        if r["status"] == "note":
            continue
        out.append({"page": r["page"] + 1, "sheet": r["sheet"],
                    "station": r["station_text"], "utility": r["utility"],
                    "level": " or ".join(r.get("readings") or []),
                    "clearance": r.get("clearance"), "status": r["status"],
                    "note": r["note"]})
    return out


def pipe_crossings(path, min_clear_ft=1.5, pages=None):
    """-> {"summary", "rows": [{page, sheet, station, utility, level,
    clearance, status, note}], "notes": [blurred inverts settled by the
    slope]}"""
    from . import crossings
    doc = webapi._raw(path)
    try:
        res = crossings.check(doc, pages, float(min_clear_ft))
        return {"summary": crossings.summary(res), "rows": _rows(res),
                "notes": [r["note"] for r in res if r["status"] == "note"]}
    finally:
        doc.close()


def pipe_crossings_mark(path, out, min_clear_ft=1.5, pages=None):
    """Clouds on the clashes, the close calls and the blurred levels,
    written into the job (`out`), as Mark on Drawing does on a PC."""
    from . import annotate, crossings
    doc = webapi._raw(path)
    try:
        res = crossings.check(doc, pages, float(min_clear_ft))
        n = 0
        for pno, kind, payload in crossings.marks(res):
            if annotate.apply_op(doc, annotate.new_op(kind, pno, **payload)):
                n += 1
        got = webapi._save(doc, out)
        got["marked"] = n
        return got
    finally:
        doc.close()


CALLS = {"pipe_crossings": pipe_crossings,
         "pipe_crossings_mark": pipe_crossings_mark}
