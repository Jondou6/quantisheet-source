"""Tags, reading order and alternate text (Dec 7: the
accessibility tools of a full PDF editor, made plain).

The accessibility check (accessibility.py) and automatic tagging
(autotag.py) already exist; this is the part a person does by hand:

    elements(doc)            the tags in reading order: role, page, the
                             words or picture in each, alternate text
    set_alt(doc, xref, t)    describe a figure for screen readers
    set_role(doc, xref, r)   "this is a heading", "this is a paragraph"
    move(doc, xref, delta)   change the reading order
    info(doc) / set_info()   the title shown instead of the file name,
                             and the document's language
    figure_png(doc, el)      a picture of a figure, to describe it

All of it edits the PDF's own structure tree (real tags other readers and
screen readers use). No Qt here; the web version shares it.
"""
import re

import fitz

ROLES = [("H1", "Heading 1"), ("H2", "Heading 2"), ("H3", "Heading 3"),
         ("P", "Paragraph"), ("Figure", "Figure (picture)"),
         ("Table", "Table"), ("L", "List"), ("LI", "List item"),
         ("Caption", "Caption"), ("Note", "Note"), ("Span", "Text"),
         ("Link", "Link"), ("Form", "Form field")]
ROLE_NAME = dict(ROLES)
ROLE_NAME.update({"Document": "Document", "Part": "Part", "Sect": "Section",
                  "Div": "Group", "TR": "Table row", "TH": "Table header",
                  "TD": "Table cell", "Lbl": "List label",
                  "LBody": "List text", "H": "Heading", "H4": "Heading 4",
                  "H5": "Heading 5", "H6": "Heading 6"})
LANGUAGES = [("en-US", "English (US)"), ("en-GB", "English (UK)"),
             ("es-US", "Spanish (US)"), ("es-ES", "Spanish (Spain)"),
             ("fr-CA", "French (Canada)"), ("fr-FR", "French (France)"),
             ("de-DE", "German"), ("pt-BR", "Portuguese (Brazil)"),
             ("zh-CN", "Chinese (Simplified)"), ("vi-VN", "Vietnamese")]
_REF = re.compile(r"(\d+) 0 R")


class TagError(ValueError):
    """Said plainly to the person."""


def _key(doc, xref, key):
    t, v = doc.xref_get_key(xref, key)
    return None if t == "null" else (t, v)


def _root(doc):
    r = _key(doc, doc.pdf_catalog(), "StructTreeRoot")
    if not r or r[0] != "xref":
        return None
    return int(r[1].split()[0])


def is_tagged(doc):
    return _root(doc) is not None


def _kids(doc, xref):
    """Struct-element xrefs directly under `xref`, in order."""
    k = _key(doc, xref, "K")
    if not k:
        return []
    t, v = k
    if t == "xref":
        x = int(v.split()[0])
        obj = doc.xref_object(x, compressed=True)
        if "/Type/StructElem" in obj.replace(" ", "") or "/S/" in \
                obj.replace(" ", ""):
            return [x]
        v = obj
    if t in ("array", "xref"):
        out = []
        for x in map(int, _REF.findall(v)):
            sub = _key(doc, x, "Type")
            if sub and sub[1] in ("/OBJR", "/MCR"):
                continue
            if _key(doc, x, "S"):
                out.append(x)
        return out
    return []


def _text(v):
    return v if isinstance(v, str) else ""


def _page_index(doc):
    return {doc.page_xref(i): i for i in range(doc.page_count)}


def _page_struct(doc, pno):
    """[(role, bbox, words)] of tagged elements on the page in order, from
    MuPDF's own reading of the marked content."""
    out = []
    try:
        d = doc[pno].get_text("dict", flags=fitz.TEXT_COLLECT_STRUCTURE |
                              fitz.TEXT_PRESERVE_IMAGES)
    except Exception:                                    # noqa: BLE001
        return out

    def words(b):
        t = []
        for sub in b.get("blocks", []):
            if sub.get("type") == 0:
                t.append(" ".join(s["text"] for ln in sub.get("lines", [])
                                  for s in ln.get("spans", [])))
            elif sub.get("type") == 2:
                t.append(words(sub))
        return re.sub(r"\s+", " ", " ".join(t)).strip()

    def walk(bs):
        for b in bs:
            if b.get("type") == 2:
                out.append((b.get("raw") or b.get("std") or "",
                            fitz.Rect(b["bbox"]), words(b)))
                walk(b.get("blocks", []))
    walk(d.get("blocks", []))
    return out


def elements(doc, with_text=True):
    """Every tag in reading order:
    [{xref, role, name, depth, page, alt, text, bbox, parent, kids}]
    page is 0-based (None for a group spanning pages)."""
    root = _root(doc)
    if root is None:
        return []
    pages = _page_index(doc)
    found = {}                       # (page, role) -> [(bbox, words)]
    if with_text:
        for pno in range(doc.page_count):
            for role, bbox, words in _page_struct(doc, pno):
                found.setdefault((pno, role), []).append((bbox, words))
    out, seen = [], set()

    def walk(x, depth, parent):
        if x in seen or len(out) > 50000:
            return
        seen.add(x)
        s = _key(doc, x, "S")
        role = s[1].lstrip("/") if s else ""
        pg = _key(doc, x, "Pg")
        page = pages.get(int(pg[1].split()[0])) if pg and \
            pg[0] == "xref" else None
        alt = _key(doc, x, "Alt")
        kids = _kids(doc, x)
        el = {"xref": x, "role": role,
              "name": ROLE_NAME.get(role, role), "depth": depth,
              "page": page, "alt": _text(alt[1]) if alt else "",
              "text": "", "bbox": None, "parent": parent,
              "kids": len(kids)}
        if page is not None and (page, role) in found and found[(page, role)]:
            bbox, words = found[(page, role)].pop(0)
            el["bbox"] = [round(v, 1) for v in bbox]
            el["text"] = words[:200]
        if role:
            out.append(el)
        for k in kids:
            walk(k, depth + (1 if role else 0), x)

    for k in _kids(doc, root):
        walk(k, 0, root)
    # the one "Document" wrapper adds nothing for a person: lift its kids
    if len(out) > 1 and out[0]["role"] == "Document" and \
            all(e["depth"] >= 1 for e in out[1:]):
        for e in out[1:]:
            e["depth"] -= 1
        out = out[1:]
    return out


def figures(doc):
    return [e for e in elements(doc) if e["role"] == "Figure"]


def _check(doc, xref):
    if not isinstance(xref, int) or not 0 < xref < doc.xref_length():
        raise TagError("That tag isn't in the document any more.")
    if not _key(doc, xref, "S"):
        raise TagError("That isn't a tag.")


def set_alt(doc, xref, text):
    """Alternate text: what a screen reader says for a figure. Empty
    takes it out."""
    _check(doc, xref)
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(t) > 1000:
        raise TagError("Keep the description under 1,000 letters.")
    if t:
        doc.xref_set_key(xref, "Alt", fitz.get_pdf_str(t))
    else:
        doc.xref_set_key(xref, "Alt", "null")


def set_role(doc, xref, role):
    _check(doc, xref)
    if role not in ROLE_NAME:
        raise TagError("Pick one of the listed kinds.")
    doc.xref_set_key(xref, "S", "/" + role)


def move(doc, xref, delta):
    """Earlier (-1) or later (+1) in the reading order, among the tags
    beside it. Returns True when it moved."""
    _check(doc, xref)
    p = _key(doc, xref, "P")
    if not p or p[0] != "xref":
        return False
    parent = int(p[1].split()[0])
    k = _key(doc, parent, "K")
    if not k:
        return False
    t, v = k
    if t != "array":
        return False
    items = re.findall(r"\d+ 0 R|\d+|<<.*?>>|null", v.strip()[1:-1])
    refs = [i for i, it in enumerate(items) if it == f"{xref} 0 R"]
    if not refs:
        return False
    i = refs[0]
    # the next/previous struct element (skip marked-content numbers)
    j = i + delta
    while 0 <= j < len(items):
        m = re.fullmatch(r"(\d+) 0 R", items[j])
        if m and _key(doc, int(m.group(1)), "S"):
            break
        j += delta
    if not 0 <= j < len(items):
        return False
    items[i], items[j] = items[j], items[i]
    doc.xref_set_key(parent, "K", "[" + " ".join(items) + "]")
    return True


# what the tag list can be narrowed to (a big drawing set has hundreds)
SHOW = [("all", "Everything"), ("headings", "Headings"), ("text", "Text"),
        ("figures", "Pictures"),
        ("figures_todo", "Pictures without a description"),
        ("links", "Links"), ("tables", "Tables"), ("other", "Other")]
_KIND = {"H": "headings", "H1": "headings", "H2": "headings",
         "H3": "headings", "H4": "headings", "H5": "headings",
         "H6": "headings", "P": "text", "Span": "text", "Caption": "text",
         "Note": "text", "L": "text", "LI": "text", "Lbl": "text",
         "LBody": "text", "Figure": "figures", "Link": "links",
         "Table": "tables", "TR": "tables", "TH": "tables", "TD": "tables"}
_NO_ALT = ("", "image", "drawing", "figure", "picture")


def kind(e):
    return _KIND.get(e.get("role"), "other")


def needs_description(e):
    return e.get("role") == "Figure" and \
        (e.get("alt") or "").strip().lower() in _NO_ALT


def pick(rows, show="all", page=None):
    """The rows a person asked to see: one kind (SHOW) and/or one page
    (0-based; None for every page)."""
    out = []
    for e in rows:
        if page is not None and e.get("page") != page:
            continue
        if show == "figures_todo":
            if not needs_description(e):
                continue
        elif show not in (None, "", "all") and kind(e) != show:
            continue
        out.append(e)
    return out


def summary(rows):
    """'832 tags: 344 pictures (300 without a description), 420 text,
    ...' - what's in a long list at a glance."""
    n = {}
    for e in rows:
        n[kind(e)] = n.get(kind(e), 0) + 1
    todo = sum(1 for e in rows if needs_description(e))
    parts = []
    for k, label in (("figures", "pictures"), ("text", "text"),
                     ("headings", "headings"), ("links", "links"),
                     ("tables", "table parts"), ("other", "other")):
        if n.get(k):
            extra = (f" ({todo} without a description)"
                     if k == "figures" and todo else "")
            parts.append(f"{n[k]} {label}{extra}")
    return f"{len(rows)} tags" + (": " + ", ".join(parts) if parts else "")


def info(doc):
    cat = doc.pdf_catalog()
    lang = _key(doc, cat, "Lang")
    shows = _key(doc, cat, "ViewerPreferences/DisplayDocTitle")
    return {"title": (doc.metadata or {}).get("title") or "",
            "language": _text(lang[1]) if lang else "",
            "shows_title": bool(shows and shows[1] == "true"),
            "tagged": is_tagged(doc),
            "figures_without_text": sum(
                1 for e in figures(doc)
                if e["alt"].strip().lower() in ("", "image", "drawing",
                                                "figure", "picture"))}


def set_info(doc, title=None, language=None):
    """The title (shown in the window instead of the file name) and the
    language screen readers speak in."""
    cat = doc.pdf_catalog()
    if title is not None:
        t = re.sub(r"\s+", " ", str(title)).strip()[:300]
        md = dict(doc.metadata or {})
        md["title"] = t
        doc.set_metadata({k: v for k, v in md.items()
                          if k in ("title", "author", "subject", "keywords",
                                   "creator", "producer", "creationDate",
                                   "modDate", "trapped")})
        if t:
            doc.xref_set_key(cat, "ViewerPreferences/DisplayDocTitle", "true")
    if language is not None:
        lang = str(language).strip()
        if lang and not re.fullmatch(r"[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*",
                                     lang):
            raise TagError("Use a language code like en-US.")
        doc.xref_set_key(cat, "Lang",
                         fitz.get_pdf_str(lang) if lang else "null")


def figure_png(doc, el, height=160):
    """A picture of what a tag covers (for describing a figure)."""
    if el.get("page") is None:
        return None
    page = doc[el["page"]]
    clip = fitz.Rect(el["bbox"]) if el.get("bbox") else page.rect
    clip = (clip + (-6, -6, 6, 6)) & page.rect
    if clip.is_empty:
        return None
    zoom = max(0.2, min(4.0, height / max(clip.height, 1)))
    return page.get_pixmap(clip=clip, matrix=fitz.Matrix(zoom, zoom),
                           alpha=False).tobytes("png")
