"""Where each estimate price came from and when (gap release phase 2).

Every priced line of the estimate says its price source and price date:
  * an added line: what it was added from (a cost book, a supplier price
    list, a quote...) or "Typed on the line", and the day its price was
    last set (estimate_lines "priced_on");
  * a takeoff group's unit cost: "Typed in the Estimate panel" (or where a
    tool says it came from) and the day it was last changed;
  * an assembly: the job's cost book and region, dated the job's pricing
    date or the book's effective date, or the assemblies' own prices.
A date is "" when the price was set before QuantiSheet kept one.
"""
import datetime as _dt

TYPED_LINE = "Typed on the line"
TYPED_PANEL = "Typed in the Estimate panel"
OWN_ASSEMBLY = "Assembly prices"
SOURCE_MAX = 120


def today():
    return _dt.date.today().isoformat()


def clean_date(v):
    """YYYY-MM-DD, or "" for anything that isn't one."""
    try:
        return _dt.date.fromisoformat(str(v or "")[:10]).isoformat()
    except ValueError:
        return ""


def clean_source(v):
    return " ".join(str(v).split())[:SOURCE_MAX] if isinstance(v, str) \
        else ""


def for_line(p):
    """(source, date) of an added estimate line."""
    return (clean_source(p.get("source")) or TYPED_LINE,
            clean_date(p.get("priced_on")))


def for_takeoff(g):
    """(source, date) of a takeoff group's unit cost (estimate.lines)."""
    return (clean_source(g.get("price_source")) or TYPED_PANEL,
            clean_date(g.get("priced_on")))


def for_assemblies(doc):
    """(source, date) for the assemblies of this job."""
    try:
        from . import assemblies
        book, region, as_of = assemblies.job_costbook(
            assemblies.read_job(doc))
    except Exception:                                     # noqa: BLE001
        book = region = as_of = None
    if book is None:
        return OWN_ASSEMBLY, ""
    name = book.name + (f" ({region or book.region})"
                        if (region or book.region) else "")
    return (clean_source(f"Cost book {name}"),
            clean_date(as_of) or clean_date(getattr(book, "effective", "")))


def label(source, date):
    """'Cost book House 2026 (national), 2026-01-01' for a tooltip."""
    return f"{source}, {date}" if date else source
