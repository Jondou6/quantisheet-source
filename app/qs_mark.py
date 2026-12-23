"""The QuantiSheet mark on exported estimating and takeoff PDFs (Dec 21).

Every proposal, quote, estimate summary and takeoff-sheet PDF that
QuantiSheet writes gets, on each page:

  * a light diagonal "QuantiSheet" watermark, tiled across the page and
    drawn into the page's own content stream (not an annotation, form
    field or optional layer, so "delete annotations" / "hide layers" /
    "remove watermark" commands that look for those don't find it);
  * a small footer: "Measured with QuantiSheet - Free PDF Takeoff
    (quantisheet.com)" with a link, and under it the notice
    NOTICE below (Free Edition, template copyright, no removal).

RIGHTS below goes in the file's standard usage-rights properties (XMP
dc:rights, xmpRights:Marked / UsageTerms / WebStatement), where PDF
readers show copyright.

No watermark can be made impossible to remove; this one is as hard as is
practical without turning pages into pictures (which would cost
searchable text and file size). Nothing is hidden: every word is visible
on the page or in the document properties.

Filled-in official bid forms (bidform_*.py) are NOT marked: a mark on an
owner's form could get a bid rejected.

THE SWITCH - one place for a paid version to turn all of it off:

    from app import qs_mark
    qs_mark.set_enabled(False)      # at startup, once a paid licence is seen

or build with MARK_ON = False below. There is deliberately no setting in
the app for users; the option comes when QuantiSheet is sold.
"""
import logging

log = logging.getLogger(__name__)

# --- the switch -----------------------------------------------------------
MARK_ON = True

# --- the words (the only place they are written) ------------------------------------------------------------
FOOTER = "Measured with QuantiSheet \u2014 Free PDF Takeoff (quantisheet.com)"
NOTICE = ("Generated with QuantiSheet Free Edition. Report template "
          "\u00a9 Allstate Services LLC. Removing or altering this mark, "
          "manually or with AI, is prohibited without permission.")
RIGHTS = ("QuantiSheet Free Edition report template \u00a9 Allstate "
          "Services LLC. Removing or altering watermarks or attribution "
          "notices, manually or with automated or AI tools, is prohibited "
          "without permission.")
WATERMARK = "QuantiSheet"
URL = "https://quantisheet.com"

GREY = (0.45, 0.45, 0.45)
WM_COLOR = (0.35, 0.42, 0.50)
WM_OPACITY = 0.07           # light enough that numbers under it stay clear


def enabled():
    """True while exports carry the QuantiSheet mark."""
    return bool(MARK_ON)


def set_enabled(on):
    """Turn the mark on or off for this run (the paid-version hook)."""
    global MARK_ON
    MARK_ON = bool(on)


def _font():
    import pymupdf
    return pymupdf.Font("helv")


def _visible(page):
    """(width, height) of the page as it is seen (rotation applied)."""
    r = page.rect               # already the rotated, visible size
    return r.width, r.height


def _to_page(page, pt):
    """A point in visible coordinates as an unrotated page point."""
    import pymupdf
    return pymupdf.Point(pt) * page.derotation_matrix


def _put(page, font, text, size, centre, angle=0, color=GREY,
         opacity=None):
    """`text` centred on `centre` (a point as the page is seen), turned
    `angle` degrees up from level as seen, whatever the page rotation."""
    import pymupdf
    c = _to_page(page, centre)
    length = font.text_length(text, fontsize=size)
    tw = pymupdf.TextWriter(page.rect, color=color)
    tw.append((c.x - length / 2, c.y + size / 3), text, font=font,
              fontsize=size)
    turn = (angle + page.rotation) % 360
    tw.write_text(page, opacity=opacity,
                  morph=(c, pymupdf.Matrix(turn)) if turn else None)
    return length


def _watermark(page, font, lift=0):
    import math
    w, h = _visible(page)
    size = max(16.0, min(w, h) / 13.0)
    length = font.text_length(WATERMARK, fontsize=size)
    a = math.radians(35)
    # half the size of one turned mark, so every mark stays on the page
    dx = length / 2 * math.cos(a) + size / 2 * math.sin(a)
    dy = length / 2 * math.sin(a) + size / 2 * math.cos(a)
    bottom = h - 44 - lift              # clear of the footer
    if w < 2 * dx or bottom < 2 * dy:
        return
    # A staggered grid of marks, each turned 35 degrees up-right, so
    # cropping or covering one part of the page leaves the rest.
    step_x, step_y = length * 1.15, size * 4.2
    cols = int((w - 2 * dx) // step_x) + 1
    rows = int((bottom - 2 * dy) // step_y) + 1
    x0 = (w - (cols - 1) * step_x) / 2
    y0 = (bottom - (rows - 1) * step_y) / 2
    for r in range(rows):
        shift = step_x / 2 if r % 2 else 0
        for c in range(cols + (1 if r % 2 else 0)):
            cx = x0 + c * step_x - shift
            if cx < dx or cx > w - dx:
                continue
            _put(page, font, WATERMARK, size, (cx, y0 + r * step_y), 35,
                 WM_COLOR, WM_OPACITY)


def _footer(page, font, lift=0):
    import pymupdf
    w, h = _visible(page)
    s1 = max(7.0, min(w, h) / 110.0)
    s2 = s1 * 6 / 7
    room = w - 40
    l2 = font.text_length(NOTICE, fontsize=s2)
    if l2 > room:                       # a narrow page: shrink the notice
        s2 *= room / l2
    # Everything stays 20 pt or more above the bottom edge (printers'
    # unprintable margin); `lift` makes room for a page's own footer line.
    k = s1 / 7.0
    y2 = h - (23 + lift) * k
    y1 = y2 - s1 * 1.3
    l1 = _put(page, font, FOOTER, s1, (w / 2, y1))
    _put(page, font, NOTICE, s2, (w / 2, y2))
    try:
        box = pymupdf.Rect((w - l1) / 2, y1 - s1 * 0.8, (w + l1) / 2,
                           y1 + s1 * 0.4) * page.derotation_matrix
        page.insert_link({"kind": pymupdf.LINK_URI, "from": box,
                          "uri": URL})
    except Exception:                                     # noqa: BLE001
        log.info("footer link left off", exc_info=True)


def _xmp():
    from xml.sax.saxutils import escape
    n, u = escape(RIGHTS), escape(URL)
    return (
        '<?xpacket begin="\ufeff" id="W5M0MpCehiHzreSzNTczkc9d"?>'
        '<x:xmpmeta xmlns:x="adobe:ns:meta/">'
        '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
        '<rdf:Description rdf:about=""'
        ' xmlns:dc="http://purl.org/dc/elements/1.1/"'
        ' xmlns:xmpRights="http://ns.adobe.com/xap/1.0/rights/"'
        ' xmlns:xmp="http://ns.adobe.com/xap/1.0/">'
        '<xmp:CreatorTool>QuantiSheet</xmp:CreatorTool>'
        f'<dc:rights><rdf:Alt><rdf:li xml:lang="x-default">{n}</rdf:li>'
        '</rdf:Alt></dc:rights>'
        '<xmpRights:Marked>True</xmpRights:Marked>'
        f'<xmpRights:UsageTerms><rdf:Alt><rdf:li xml:lang="x-default">{n}'
        '</rdf:li></rdf:Alt></xmpRights:UsageTerms>'
        f'<xmpRights:WebStatement>{u}</xmpRights:WebStatement>'
        '</rdf:Description></rdf:RDF></x:xmpmeta>'
        '<?xpacket end="w"?>')


def apply(doc, footer=True, watermark=True, lift=0):
    """Mark every page of `doc` (a PyMuPDF document being exported) and
    set its usage-rights properties. Does nothing when the mark is off.
    `lift` (points) raises the footer above a page footer the export
    already draws near the bottom edge. Returns `doc`."""
    if not enabled() or doc is None:
        return doc
    font = _font()
    for page in doc:
        try:
            if watermark:
                _watermark(page, font, lift)
            if footer:
                _footer(page, font, lift)
            # One content stream: the mark is in with the page's own
            # drawing, not a separate stream that could be dropped.
            page.clean_contents(sanitize=False)
        except Exception:                                 # noqa: BLE001
            log.warning("QuantiSheet mark left off page %s", page.number,
                        exc_info=True)
    try:
        md = {k: v for k, v in (doc.metadata or {}).items()
              if k in ("title", "author", "subject", "keywords", "creator",
                       "producer", "creationDate", "modDate") and v}
        kw = md.get("keywords", "").strip()
        if RIGHTS not in kw:
            md["keywords"] = (kw + "; " if kw else "") + RIGHTS
        doc.set_metadata(md)
        doc.set_xml_metadata(_xmp())
    except Exception:                                     # noqa: BLE001
        log.info("usage-rights properties left off", exc_info=True)
    return doc
