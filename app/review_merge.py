"""Merge another company's marked-up copy, without a server.

Sharing between companies with no hosting: you email the set (or put it
on whatever file sharing both sides already have), they mark it up in
QuantiSheet or any PDF program, and send their copy back. Import Markups
would copy every markup of that copy, yours included, a second time.
This brings in only what is new: a markup that is already on the same
page of your set (same kind, same place, same text) is left out, so the
same copy, or a later one, can be merged again and again. What comes in
goes on a layer named for the other company, so their marks can be shown,
hidden or deleted as a group.

Nothing leaves this computer: both PDFs are files you picked.
"""
import os

import fitz

from . import annotate

SKIP = (fitz.PDF_ANNOT_LINK, fitz.PDF_ANNOT_WIDGET, fitz.PDF_ANNOT_POPUP)


def _round(v, step=0.5):
    try:
        return round(float(v) / step) * step
    except (TypeError, ValueError):
        return 0.0


def _flat(v):
    out = []
    for x in v or []:
        if isinstance(x, (list, tuple)):
            out += _flat(x)
        else:
            out.append(_round(x))
    return out


def fingerprint(d):
    """What makes a serialized markup "the same markup": kind, place
    (to half a point), outline and text. Colour and line weight are left
    out, so a restyled copy still matches."""
    info = d.get("info") or {}
    return (d.get("type"), tuple(_round(x) for x in d.get("rect") or ()),
            tuple(_flat(d.get("vertices"))),
            " ".join(str(info.get("content") or "").split()))


def _page_prints(doc, pno):
    page = doc[pno]
    return {fingerprint(annotate.serialize_annot(doc, a))
            for a in annotate.iter_annots(page)
            if a.type[0] not in SKIP}


def compare(doc, src):
    """{"pages": [{"page", "new", "same"}], "new", "same", "extra_pages"}
    of `src` (their copy) against `doc` (yours)."""
    pages, new, same = [], 0, 0
    for pno in range(min(doc.page_count, src.page_count)):
        have = _page_prints(doc, pno)
        spage = src[pno]
        n = s = 0
        for a in annotate.iter_annots(spage):
            if a.type[0] in SKIP:
                continue
            if fingerprint(annotate.serialize_annot(src, a)) in have:
                s += 1
            else:
                n += 1
        if n or s:
            pages.append({"page": pno, "new": n, "same": s})
        new += n
        same += s
    return {"pages": pages, "new": new, "same": same,
            "extra_pages": max(0, src.page_count - doc.page_count)}


def new_marks(doc, src, layer=None):
    """Marks (for the viewer's apply_marks) that add the markups of `src`
    that `doc` doesn't have yet. Markups that belonged together in `src`
    (a measurement and its label) stay together, and come in together
    when any one of them is new."""
    marks = []
    for pno in range(min(doc.page_count, src.page_count)):
        have = _page_prints(doc, pno)
        spage = src[pno]
        groups, fresh = {}, set()
        for a in annotate.iter_annots(spage):
            if a.type[0] in SKIP:
                continue
            d = annotate.serialize_annot(src, a)
            key = annotate.tag_of(a) or f"x{a.xref}"
            groups.setdefault(key, []).append(d)
            if fingerprint(d) not in have:
                fresh.add(key)
        for key, items in groups.items():
            if key not in fresh:
                continue
            payload = {"annots": items}
            if layer:
                payload["layer"] = layer
            marks.append((pno, "import_annots", payload))
    return marks


def layer_name(company):
    c = " ".join(str(company or "").split())
    return f"Review: {c}" if c else "Review: other company"


def summary(cmp_):
    lines = [f"{cmp_['new']} new markup(s) on "
             f"{sum(1 for p in cmp_['pages'] if p['new'])} sheet(s)."]
    if cmp_["same"]:
        lines.append(f"{cmp_['same']} are already on your set and will be "
                     "left out.")
    if cmp_["extra_pages"]:
        lines.append(f"Their copy has {cmp_['extra_pages']} more page(s) "
                     "than yours; markups on those are not brought in.")
    return " ".join(lines)


def merge(win, path=None, company=None, ask=True):
    """File > Import > Merge Another Company's Markups."""
    from PySide6.QtWidgets import QFileDialog, QInputDialog, QMessageBox
    title = "Merge Another Company's Markups"
    v = getattr(win, "_view", None)
    if not v:
        return 0
    if path is None:
        path, _ = QFileDialog.getOpenFileName(
            win, "Their marked-up copy of this set", "", "PDF (*.pdf)")
        if not path:
            return 0
    try:
        src = fitz.open(path)
    except Exception as e:                                # noqa: BLE001
        QMessageBox.warning(win, title, f"That file couldn't be opened: {e}")
        return 0
    try:
        if getattr(src, "needs_pass", False):
            QMessageBox.warning(win, title, "That copy has a password. "
                                "Open it, save a copy without the "
                                "password, and merge that.")
            return 0
        c = compare(v.doc, src)
        if not c["new"]:
            QMessageBox.information(
                win, title, "Nothing new: every markup in that copy is "
                "already on your set." if c["same"] else
                "That copy has no markups.")
            return 0
        if company is None and ask:
            company, ok = QInputDialog.getText(
                win, title, summary(c) + "\n\nWhose markups are these? "
                "They go on a layer with this name:")
            if not ok:
                return 0
        marks = new_marks(v.doc, src, layer_name(company))
    finally:
        src.close()
    n = v.apply_marks(marks)
    try:
        win._flash(f"Merged {c['new']} markup(s) from "
                   f"{os.path.basename(path)} onto layer "
                   f"\"{layer_name(company)}\"")
    except Exception:                                     # noqa: BLE001
        pass
    return n
