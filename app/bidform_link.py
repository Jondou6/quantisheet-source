"""Linked bid forms (Dec 7, Roger): link a bid form PDF to its Excel file
once; every time the spreadsheet is saved, the filled PDF is made again
from it and the math check runs again (bidform_fill.py does both).

A link: {"id", "pdf" (the bid form as issued - never written), "sheet"
(the spreadsheet), "out" (the filled PDF this keeps up to date), "pages"
(0-based form pages, or None to find them), "only_form", "sig" (the
spreadsheet as last filled from: size, time, sha256), "last" (the last
fill: when, ok, total, problems)}.

Links are kept in this computer's settings ("bidform_links") and the link
is also written into the filled PDF (quantisheet_bidform_link.json), so
the web version (iPhone, iPad) knows which spreadsheet and pages to fill
from with one tap. No AI fills or checks anything; nothing is sent
anywhere.
"""
import datetime
import hashlib
import json
import os
import tempfile
import uuid

from . import bidform_fill as BF

KEY = "bidform_links"
EMBED = "quantisheet_bidform_link.json"
SETTLE = 1.5          # seconds the spreadsheet must stay unchanged after a save


class LinkError(BF.FillError):
    pass


# ---- the list kept on this computer ------------------------------------------------

def _settings():
    from . import settings
    return settings


def links():
    out = _settings().get(KEY) or []
    return [dict(x) for x in out if isinstance(x, dict) and x.get("id")]


def _store(items):
    _settings().set(KEY, [dict(x) for x in items])


def _same(a, b):
    return os.path.normcase(os.path.abspath(a)) == \
        os.path.normcase(os.path.abspath(b))


def add(pdf, sheet, out, pages=None, only_form=False, last=None):
    """Link the bid form `pdf` to `sheet`, kept filled in `out`. The same
    filled PDF linked again replaces the old link. Returns the link."""
    if _same(pdf, out):
        raise LinkError("Save the filled bid form as a new file first: the "
                        "bid form as issued is filled again from it every "
                        "time the spreadsheet is saved.")
    for p, what in ((pdf, "bid form"), (sheet, "spreadsheet")):
        if not os.path.isfile(p):
            raise LinkError(f"The {what} isn't there any more: {p}")
    items = [x for x in links() if not _same(x["out"], out)]
    link = {"id": uuid.uuid4().hex[:12], "pdf": os.path.abspath(pdf),
            "sheet": os.path.abspath(sheet), "out": os.path.abspath(out),
            "pages": list(pages) if pages is not None else None,
            "only_form": bool(only_form), "sig": signature(sheet),
            "last": dict(last or {})}
    link["last"].setdefault("when", datetime.datetime.now().isoformat(
        timespec="seconds"))
    items.append(link)
    _store(items)
    return link


def remove(link_id):
    items = links()
    keep = [x for x in items if x["id"] != link_id]
    _store(keep)
    return len(keep) != len(items)


def update(link):
    _store([link if x["id"] == link["id"] else x for x in links()])


# ---- has the spreadsheet been saved since? ------------------------------------------

def signature(path):
    """[size, modified time, sha256] of the file, or None when it can't be
    read just now (Excel in the middle of saving it)."""
    try:
        st = os.stat(path)
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for block in iter(lambda: f.read(1 << 20), b""):
                h.update(block)
        return [st.st_size, round(st.st_mtime, 3), h.hexdigest()]
    except OSError:
        return None


def changed(link):
    """The spreadsheet's new signature when its content changed since the
    last fill, else None. A save that left the bytes the same (Excel's
    autosave touching the time) doesn't count."""
    sig = signature(link["sheet"])
    if sig is None:
        return None
    old = link.get("sig") or [None, None, None]
    return sig if sig[2] != old[2] else None


class Watch:
    """Which links' spreadsheets were saved and have settled: poll(now)
    -> links to fill again. Watching is by looking (time, size, contents),
    which works on network drives and synced folders too; the window's
    file watcher only makes it look sooner."""

    def __init__(self, settle=SETTLE):
        self.settle = settle
        self.seen = {}                 # link id -> (signature, first seen)

    def poll(self, now, items=None):
        due = []
        for link in items if items is not None else links():
            sig = changed(link)
            if sig is None:
                self.seen.pop(link["id"], None)
                continue
            got = self.seen.get(link["id"])
            if got is None or got[0] != sig:
                self.seen[link["id"]] = (sig, now)     # still being written?
                continue
            if now - got[1] >= self.settle:
                self.seen.pop(link["id"], None)
                due.append(link)
        return due


# ---- filling again ------------------------------------------------------------------

def refill(link, ai=None):
    """Fill the linked bid form from the spreadsheet again and check the
    math; the filled PDF is replaced only once the new one is made.
    Returns bidform_fill.run()'s result plus "message". Raises LinkError
    when the filled PDF can't be written (open in another program)."""
    for p, what in ((link["pdf"], "bid form"), (link["sheet"],
                                                 "spreadsheet")):
        if not os.path.isfile(p):
            raise LinkError(f"The linked {what} isn't there any more: {p}")
    sig = signature(link["sheet"])
    from . import safeio
    # beside the filled PDF, so the swap is one rename; the Mac App Store
    # copy can't make files there (App Sandbox): its own temp folder
    folder = None if safeio._sandboxed() else \
        (os.path.dirname(link["out"]) or ".")
    fd, tmp = tempfile.mkstemp(suffix=".pdf", prefix=".qs-refill-",
                               dir=folder)
    os.close(fd)
    try:
        res = BF.run(link["pdf"], link["sheet"], tmp, pages=link.get("pages"),
                     ai=ai, only_form=link.get("only_form", False))
        embed(tmp, link)
        try:
            safeio._swap(tmp, link["out"])
        except PermissionError:
            raise LinkError(
                f"{os.path.basename(link['out'])} is open in another program, "
                "so it couldn't be updated. Close it there.") from None
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass
    c = res["check"]
    link["sig"] = sig
    if link.get("pages") is None:
        link["pages"] = res["form"]["pages"]
    link["last"] = {"when": datetime.datetime.now().isoformat(
        timespec="seconds"), "ok": c["ok"],
        "total": str(BF.final_total(c)), "total_words": BF.final_words(c),
        "problems": c["problems"][:20]}
    res["message"] = message(link, res)
    return res


def message(link, res):
    """The short note: "updated" with the total, or the mismatches."""
    c = res["check"]
    name = os.path.basename(link["out"])
    total = BF.final_words(c) + " " + BF.money(BF.final_total(c))
    if c["ok"]:
        return (f"{name} updated from {os.path.basename(link['sheet'])}: "
                f"{total}, math checked."
                + "".join(f" {n}" for n in c.get("notes") or []))
    return (f"{name} updated, {total} - check these:\n- "
            + "\n- ".join(c["problems"]))


# ---- the link inside the filled PDF (for the web version) ---------------------------

def embed(path, link):
    """Write which spreadsheet and pages into the filled PDF (saved in
    place, incrementally)."""
    import fitz
    from . import embfiles
    data = json.dumps({"sheet": os.path.basename(link["sheet"]),
                       "pages": link.get("pages"),
                       "only_form": bool(link.get("only_form")),
                       "pdf": os.path.basename(link["pdf"])})
    doc = fitz.open(path)
    try:
        embfiles.put(doc, EMBED, data, "QuantiSheet: the spreadsheet this "
                     "bid form is filled from")
        doc.saveIncr()
    finally:
        doc.close()


def embedded(doc):
    """The link written in a filled PDF, or None."""
    from . import embfiles
    try:
        if EMBED not in embfiles.names(doc):
            return None
        data = json.loads(embfiles.get(doc, EMBED).decode("utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:                                     # noqa: BLE001
        return None
