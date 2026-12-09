"""Links in a PDF (Dec 7: every link tool a full PDF editor has,
made easy for estimators). No Qt here, so the desktop and the web version
(app/webapi_pdf.py) share it.

Every change is a real PDF link (a /Link annotation), not a drawing on
top: other PDF readers follow it too.

    links(doc)                       every link: page, box, kind, target
    add(doc, pno, rect, url=, page=, file=)
    change(doc, pno, index, ...)     point a link somewhere else
    delete(doc, pno, index)
    link_text(doc, text, url=, page=)  link every place the words appear
    autolink(doc)                    typed web addresses and emails
    remove_web_links(doc)            take out every web and email link
    from_codes(doc)                  QR codes / barcodes holding a web
                                     address become links
    add_qr(doc, pno, rect, url)      a QR code drawn into the page, linked
    check(doc)                       links that go nowhere
    to_csv(doc, path)                the list, for Excel

Kinds: "web" (http/https), "email" (mailto), "page" (a page of this
PDF), "file" (another PDF), "other" (anything else - shown, never opened).
"""
import csv
import io
import os
import re

import fitz

WEB_SCHEMES = ("http", "https", "mailto")
# a typed web address or email in the page text. Words are joined first,
# so a link broken over two words is not found (rare on drawings).
_URL = re.compile(
    r"(?i)\b((?:https?://|www\.)[^\s<>\"'()\[\]{}]+[^\s<>\"'()\[\]{}.,;:!?])")
_EMAIL = re.compile(r"(?i)\b([A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,})\b")
# a bare domain (acme.com, plans.acme.co/sheet) only with a usual ending,
# so "A5.01" or "1.5.2" never turns into a link
_DOMAIN = re.compile(
    r"(?i)\b((?:[a-z0-9\-]+\.)+(?:com|net|org|gov|edu|us|io|co|info|biz)"
    r"(?:/[^\s<>\"'()\[\]{}]*[^\s<>\"'()\[\]{}.,;:!?])?)\b")


class LinkError(ValueError):
    """A link that can't be made, said plainly."""


# ---- reading -----------------------------------------------------------------

def kind_of(ln):
    k = ln.get("kind")
    if k == fitz.LINK_GOTO:
        return "page"
    if k in (fitz.LINK_GOTOR, fitz.LINK_LAUNCH):
        return "file"
    if k == fitz.LINK_URI:
        u = (ln.get("uri") or "").strip().lower()
        if u.startswith("mailto:"):
            return "email"
        if u.startswith(("http://", "https://")):
            return "web"
        return "other"
    if k == fitz.LINK_NAMED:
        return "page"
    return "other"


def target_of(ln):
    """Plain words for where a link goes."""
    kind = kind_of(ln)
    if kind == "page":
        p = ln.get("page", -1)
        return f"Page {p + 1}" if isinstance(p, int) and p >= 0 else \
            str(ln.get("name") or ln.get("nameddest") or "a page")
    if kind == "file":
        return str(ln.get("file") or "")
    if kind == "email":
        return (ln.get("uri") or "")[7:]
    return str(ln.get("uri") or "")


def _words_in(page, rect):
    r = fitz.Rect(rect)
    words = [w[4] for w in page.get_text("words")
             if fitz.Rect(w[:4]).intersects(r) and
             (fitz.Rect(w[:4]) & r).get_area() >= 0.5 * fitz.Rect(w[:4]).get_area()]
    return " ".join(words)[:120]


_REF = re.compile(r"(\d+) 0 R")


def _key(doc, xref, key):
    t, v = doc.xref_get_key(xref, key)
    return None if t == "null" else (t, v)


def _pdf_str(v):
    """A PDF string's text, as xref_get_key gives it."""
    return v if v is not None else ""


def _annot_xrefs(doc, pno):
    page_x = doc.page_xref(pno)
    got = _key(doc, page_x, "Annots")
    if not got:
        return []
    t, v = got
    if t == "xref":                      # /Annots 12 0 R -> the array
        v = doc.xref_object(int(v.split()[0]), compressed=True)
    return [int(x) for x in _REF.findall(v)]


def _page_links(doc, pno):
    """The page's links read straight from the PDF objects, each as
    get_links() would give it plus "rect" in the same page coordinates as
    text and markups (rotation taken off) and "xref". Read from the
    objects because PyMuPDF keeps a loaded page's link list: a page held
    by the viewer while links change would show the old list."""
    pg = doc[pno]
    tm = pg.transformation_matrix
    pages = None
    out = []
    for x in _annot_xrefs(doc, pno):
        st = _key(doc, x, "Subtype")
        if not st or st[1] != "/Link":
            continue
        rk = _key(doc, x, "Rect")
        try:
            nums = [float(n) for n in rk[1].strip("[]").split()]
            r = fitz.Rect(nums).normalize() * tm
        except (TypeError, ValueError, IndexError):
            continue
        ln = {"xref": x, "rect": r.normalize(), "kind": fitz.LINK_NONE}
        s = _key(doc, x, "A/S")
        dest = _key(doc, x, "A/D") if s else _key(doc, x, "Dest")
        act = s[1] if s else ("/GoTo" if dest else "")
        if act == "/URI":
            u = _key(doc, x, "A/URI")
            ln.update(kind=fitz.LINK_URI, uri=_pdf_str(u and u[1]))
        elif act == "/GoTo":
            ln["kind"] = fitz.LINK_GOTO
            ln["page"] = -1
            if dest and dest[0] == "array":
                m = _REF.search(dest[1])
                if m:
                    if pages is None:
                        pages = {doc.page_xref(i): i
                                 for i in range(doc.page_count)}
                    ln["page"] = pages.get(int(m.group(1)), -1)
            elif dest:
                ln["kind"] = fitz.LINK_NAMED
                ln["name"] = dest[1]
        elif act in ("/GoToR", "/Launch"):
            ln["kind"] = fitz.LINK_GOTOR if act == "/GoToR" else \
                fitz.LINK_LAUNCH
            f = _key(doc, x, "A/F/UF") or _key(doc, x, "A/F/F") or \
                _key(doc, x, "A/F")
            ln["file"] = _pdf_str(f and f[1])
        elif act == "/Named":
            ln["kind"] = fitz.LINK_NAMED
            n = _key(doc, x, "A/N")
            ln["name"] = n[1] if n else ""
        out.append(ln)
    return out


def _insert(doc, pno, d):
    doc[pno].insert_link(d)


def _remove(doc, pno, ln):
    """Take one link out of the page's /Annots (the object itself goes
    on the next save's clean-up)."""
    page_x = doc.page_xref(pno)
    keep = [x for x in _annot_xrefs(doc, pno) if x != ln["xref"]]
    doc.xref_set_key(page_x, "Annots",
                     "[" + " ".join(f"{x} 0 R" for x in keep) + "]")


def links(doc, pages=None):
    """[{page, index, rect, kind, target, words}] in page order."""
    out = []
    for pno in (pages if pages is not None else range(doc.page_count)):
        page = doc[pno]
        for i, ln in enumerate(_page_links(doc, pno)):
            r = fitz.Rect(ln["rect"])
            out.append({"page": pno, "index": i,
                        "rect": [round(v, 1) for v in r],
                        "kind": kind_of(ln), "target": target_of(ln),
                        "words": _words_in(page, r)})
    return out


# ---- making ------------------------------------------------------------------

def clean_url(url):
    """A web address or email as a link target: www.x.com -> https://...,
    name@x.com -> mailto:. Anything else (javascript:, file:, a network
    path) is refused."""
    u = str(url or "").strip()
    if not u:
        raise LinkError("Type a web address.")
    if any(ord(c) < 32 or ord(c) == 127 for c in u) or len(u) > 2000:
        raise LinkError("That web address has characters a link can't hold.")
    m = re.match(r"^([A-Za-z][A-Za-z0-9+.\-]*):", u)
    if m and m.group(1).lower() not in WEB_SCHEMES:
        if not re.match(r"^[^:/]+:\d+", u):           # host:port is fine
            raise LinkError("Only web (http, https) and email links can be "
                            "made here.")
    if not m:
        if _EMAIL.fullmatch(u):
            return "mailto:" + u
        u = "https://" + u.lstrip("/")
    if u.lower().startswith(("http://", "https://")) and \
            not re.match(r"^[A-Za-z]+://[^/\\?#@\s]", u):
        raise LinkError("That doesn't look like a web address.")
    return u


def clean_file(path):
    """Another PDF on this computer or beside this one; never a network
    location (opening one can send the Windows sign-in to that server)."""
    t = str(path or "").strip()
    norm = t.replace("/", "\\")
    if not t:
        raise LinkError("Pick a PDF to link to.")
    if norm.startswith("\\\\") or "://" in t:
        raise LinkError("Links to network locations are blocked.")
    if not t.lower().endswith(".pdf"):
        raise LinkError("Only links to other PDF files can be made.")
    return t


def _dest(doc, url=None, page=None, file=None, file_page=0, doc_path=None):
    if url:
        return {"kind": fitz.LINK_URI, "uri": clean_url(url)}
    if file:
        f = clean_file(file)
        if doc_path and os.path.isabs(f):
            try:                           # relative, so the pair can move
                rel = os.path.relpath(f, os.path.dirname(doc_path))
                if not rel.startswith(".."):
                    f = rel
            except ValueError:             # another drive
                pass
        return {"kind": fitz.LINK_GOTOR, "file": f,
                "page": max(0, int(file_page or 0)), "to": fitz.Point(0, 0)}
    if page is not None:
        p = int(page)
        if not 0 <= p < doc.page_count:
            raise LinkError(f"This PDF has no page {p + 1}.")
        return {"kind": fitz.LINK_GOTO, "page": p, "to": fitz.Point(0, 0),
                "zoom": 0}
    raise LinkError("Choose where the link goes.")


def add(doc, pno, rect, url=None, page=None, file=None, file_page=0,
        doc_path=None):
    """A link over `rect` (page coordinates, as drawn). Returns its index."""
    r = fitz.Rect(rect).normalize()
    if r.width < 2 or r.height < 2:
        raise LinkError("Drag a box over what should be clickable.")
    d = _dest(doc, url, page, file, file_page, doc_path)
    d["from"] = r
    _insert(doc, pno, d)
    return len(_page_links(doc, pno)) - 1


def change(doc, pno, index, url=None, page=None, file=None, file_page=0,
           doc_path=None):
    lst = _page_links(doc, pno)
    if not 0 <= index < len(lst):
        raise LinkError("That link isn't there any more.")
    d = _dest(doc, url, page, file, file_page, doc_path)
    d["from"] = lst[index]["rect"]
    _remove(doc, pno, lst[index])
    _insert(doc, pno, d)


def delete(doc, pno, index):
    lst = _page_links(doc, pno)
    if not 0 <= index < len(lst):
        raise LinkError("That link isn't there any more.")
    _remove(doc, pno, lst[index])


def _covered(rects, r):
    """`r` is mostly under one of `rects` (links already there)."""
    r = fitz.Rect(r)
    for q in rects:
        q = fitz.Rect(q)
        if q.intersects(r) and (q & r).get_area() > 0.4 * r.get_area():
            return True
    return False


def _rects(doc, pno):
    return [ln["rect"] for ln in _page_links(doc, pno)]


def link_text(doc, text, url=None, page=None, file=None, pages=None,
              doc_path=None):
    """Link every place `text` appears (Batch Link for any words: "SPEC
    SECTION 09 21 16" -> the spec on the web, "SEE A-501" -> page 12).
    Places already linked are skipped. Returns how many were added."""
    words = str(text or "").strip()
    if len(words) < 2:
        raise LinkError("Type at least two letters to look for.")
    d = _dest(doc, url, page, file, 0, doc_path)
    n = 0
    for pno in (pages if pages is not None else range(doc.page_count)):
        if d.get("kind") == fitz.LINK_GOTO and d["page"] == pno:
            continue                       # not a link to its own page
        have = _rects(doc, pno)
        for r in doc[pno].search_for(words):
            if _covered(have, r):
                continue
            _insert(doc, pno, dict(d, **{"from": r}))
            have.append(r)
            n += 1
    return n


def _found_on(page):
    """(rect, url) for each typed web address / email on the page."""
    found = []
    words = page.get_text("words")
    for w in words:
        t = w[4].strip()
        if len(t) < 5:
            continue
        r = fitz.Rect(w[:4])
        m = _URL.search(t) or None
        url = None
        if m:
            url = m.group(1)
        else:
            m = _EMAIL.search(t)
            if m:
                url = "mailto:" + m.group(1)
            else:
                m = _DOMAIN.fullmatch(t.strip(".,;:()[]"))
                if m and not re.match(r"^\d", t):
                    url = m.group(1)
        if url:
            try:
                found.append((r, clean_url(url)))
            except LinkError:
                pass
    return found


def autolink(doc, pages=None):
    """Turn every typed web address and email into a link. Already-linked
    places are left alone, so running it twice adds nothing. Returns
    [{page, rect, target}] of the links made."""
    made = []
    for pno in (pages if pages is not None else range(doc.page_count)):
        have = _rects(doc, pno)
        for r, url in _found_on(doc[pno]):
            if _covered(have, r):
                continue
            _insert(doc, pno, {"kind": fitz.LINK_URI, "uri": url, "from": r})
            have.append(r)
            made.append({"page": pno, "rect": list(r), "target": url})
    return made


def remove_web_links(doc, pages=None, emails=True):
    """Take out every web link (and email link): links to pages and
    sheets stay. Returns how many were removed."""
    n = 0
    for pno in (pages if pages is not None else range(doc.page_count)):
        for ln in _page_links(doc, pno):
            k = kind_of(ln)
            if k == "web" or (emails and k == "email") or \
                    (k == "other" and ln.get("kind") == fitz.LINK_URI):
                _remove(doc, pno, ln)
                n += 1
    return n


def check(doc, doc_path=None):
    """Links that go nowhere: a page past the end, an empty address, a
    PDF that isn't there. [{page, index, problem}]."""
    bad = []
    for pno in range(doc.page_count):
        for i, ln in enumerate(_page_links(doc, pno)):
            k = ln.get("kind")
            why = ""
            if k == fitz.LINK_GOTO and not 0 <= ln.get("page", -1) < \
                    doc.page_count:
                why = "Goes to a page this PDF doesn't have."
            elif k == fitz.LINK_URI and not (ln.get("uri") or "").strip():
                why = "Has no web address."
            elif k == fitz.LINK_URI and kind_of(ln) == "other":
                why = "Isn't a web or email link (it won't be opened)."
            elif k in (fitz.LINK_GOTOR, fitz.LINK_LAUNCH):
                f = ln.get("file") or ""
                if doc_path and f and not os.path.isabs(f):
                    f = os.path.join(os.path.dirname(doc_path), f)
                if not f or (doc_path and not os.path.exists(f)):
                    why = "The PDF it opens isn't there."
            if why:
                bad.append({"page": pno, "index": i, "problem": why,
                            "target": target_of(ln)})
    return bad


def to_csv(doc, path=None):
    """The link list as CSV (written to `path`, or returned as text)."""
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Page", "Kind", "Goes to", "Words on the link",
                "Left", "Top", "Right", "Bottom"])
    for ln in links(doc):
        w.writerow([ln["page"] + 1, ln["kind"].title(), ln["target"],
                    ln["words"], *ln["rect"]])
    text = buf.getvalue()
    if path:
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            f.write(text)
    return text


# ---- QR codes and barcodes -----------------------------------------------------

def _decode(png_bytes):
    """[(text, (x0, y0, x1, y1) in image pixels)] for every QR code and
    barcode OpenCV can read. [] when OpenCV isn't there (the web version
    loads it only for this)."""
    try:
        import cv2
        import numpy as np
    except ImportError:
        return []
    img = cv2.imdecode(np.frombuffer(png_bytes, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        return []
    found = []

    def box(pts):
        pts = np.asarray(pts).reshape(-1, 2)
        return (float(pts[:, 0].min()), float(pts[:, 1].min()),
                float(pts[:, 0].max()), float(pts[:, 1].max()))
    # QR codes: read several at once, then white out what was read and
    # look again (side-by-side codes are often missed in one pass)
    qr = cv2.QRCodeDetector()
    work = img.copy()
    for _round in range(8):
        new = []
        try:
            ok, texts, pts, _ = qr.detectAndDecodeMulti(work)
            if ok and pts is not None:
                new = [(t, box(p)) for t, p in zip(texts, pts) if t]
        except Exception:                                # noqa: BLE001
            new = []
        if not new:
            try:
                t, p, _ = qr.detectAndDecode(work)
                if t and p is not None:
                    new = [(t, box(p))]
            except Exception:                            # noqa: BLE001
                new = []
        if not new:
            break
        for t, (x0, y0, x1, y1) in new:
            found.append((t, (x0, y0, x1, y1)))
            pad = 0.15 * max(x1 - x0, y1 - y0)
            cv2.rectangle(work, (int(x0 - pad), int(y0 - pad)),
                          (int(x1 + pad), int(y1 + pad)), (255, 255, 255),
                          -1)
    try:
        bd = cv2.barcode.BarcodeDetector()
        got = bd.detectAndDecodeWithType(img)
        ok = got[0]
        texts, pts = got[1], got[3] if len(got) > 3 else None
        if len(got) == 3:                           # older OpenCV
            ok, texts, pts = got[0], got[1], got[2]
        if ok and pts is not None:
            for t, p in zip(texts, pts):
                if t:
                    found.append((t, box(p)))
    except Exception:                                    # noqa: BLE001
        pass
    return found


def from_codes(doc, pages=None, dpi=200):
    """Each QR code or barcode holding a web address becomes a link over
    the code. Codes holding other text (a part number) are listed, not
    linked. Returns {"linked": [...], "other": [...]}."""
    linked, other = [], []
    zoom = dpi / 72.0
    for pno in (pages if pages is not None else range(doc.page_count)):
        pg = doc[pno]
        have = _rects(doc, pno)
        pix = pg.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
        for text, (x0, y0, x1, y1) in _decode(pix.tobytes("png")):
            r = fitz.Rect(x0, y0, x1, y1) * fitz.Matrix(1 / zoom, 1 / zoom)
            r = r * pg.derotation_matrix if pg.rotation else r
            entry = {"page": pno, "rect": [round(v, 1) for v in r],
                     "text": text}
            try:
                url = clean_url(text) if (
                    _URL.search(text) or _EMAIL.fullmatch(text.strip()) or
                    text.lower().startswith(("http:", "https:", "mailto:"))) \
                    else None
            except LinkError:
                url = None
            if url and not _covered(have, r):
                _insert(doc, pno, {"kind": fitz.LINK_URI, "uri": url,
                                   "from": r})
                have.append(r)
                entry["target"] = url
                linked.append(entry)
            elif not url:
                other.append(entry)
    return {"linked": linked, "other": other}


def qr_png(text, scale=10):
    """A QR code as PNG bytes (segno, pure Python). Always a full QR
    code - never the small Micro QR some phone cameras can't read."""
    import segno
    buf = io.BytesIO()
    segno.make_qr(text, error="m").save(buf, kind="png", scale=scale, border=2)
    return buf.getvalue()


def add_qr(doc, pno, rect, url, caption=""):
    """Draw a QR code for `url` into the page (real page content, so it
    prints and survives flattening) with a link over it, and optional
    small words under it. `rect` is in the page's own (unturned)
    coordinates; on a turned page the code and words still read upright
    and the words sit under the code as the page is seen. Returns the
    square used."""
    target = clean_url(url)
    pg = doc[pno]
    rot = pg.rotation % 360
    seen = (fitz.Rect(rect) * pg.rotation_matrix).normalize()
    side = min(seen.width, seen.height - (16 if caption else 0))
    if side < 24:
        raise LinkError("Make the box bigger: at least a third of an inch.")
    sq_seen = fitz.Rect(seen.x0, seen.y0, seen.x0 + side, seen.y0 + side)
    sq = (sq_seen * pg.derotation_matrix).normalize()
    pg.insert_image(sq, stream=qr_png(target), keep_proportion=True,
                    rotate=rot)
    if caption:
        box = (fitz.Rect(sq_seen.x0 - 20, sq_seen.y1 + 1, sq_seen.x1 + 20,
                         sq_seen.y1 + 16) * pg.derotation_matrix).normalize()
        words = str(caption)[:60]
        if pg.insert_textbox(box, words, fontsize=7, rotate=rot,
                             align=fitz.TEXT_ALIGN_CENTER) < 0:
            pg.insert_textbox(box, words, fontsize=5, rotate=rot,
                              align=fitz.TEXT_ALIGN_CENTER)
    _insert(doc, pno, {"kind": fitz.LINK_URI, "uri": target, "from": sq})
    return list(sq)
