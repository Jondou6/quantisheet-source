"""PDF to Word (.docx) that keeps the page's layout (Dec 11, the gaps
in office editing: "higher layout fidelity when converting complex
multi-column PDFs to Word").

Before this, the Word copy was the text block by block, one column under
another, with no pictures. Now each page is read as bands from the top:
a heading or a paragraph that runs across the page is a band of one
column; text set in two, three or four columns is a band of that many
real Word columns (a continuous section with <w:cols>, a column break
between columns), so it reads in the right order and looks like the page.
Also kept:

* the page size and margins (each PDF page starts a new Word page);
* each line's font, size, bold, italic and colour;
* the pictures, in place in the reading order, at their size on the page;
* ruled tables, as Word tables in their place (their text is not
  repeated as paragraphs).

What is not: text over pictures and other free placement (Word flows
text; it doesn't place it at fixed spots), line art, and form fields.

export(doc, path, tables=callable) -> path, where tables(page) gives
[(bbox, table XML)]. Pure: fitz and zipfile.
"""
import zipfile
from xml.sax.saxutils import escape

import fitz

EMU = 12700                    # English metric units per point
TWIP = 20                      # twentieths of a point
MAX_COLS = 4


def _hex(color):
    try:
        c = int(color)
    except (TypeError, ValueError):
        return None
    return None if c == 0 else f"{c:06X}"


def _run(text, size=None, bold=False, italic=False, font=None, color=None):
    props = []
    if font:
        f = escape(font, {'"': "&quot;"})
        props.append(f'<w:rFonts w:ascii="{f}" w:hAnsi="{f}" w:cs="{f}"/>')
    if bold:
        props.append("<w:b/>")
    if italic:
        props.append("<w:i/>")
    if color:
        props.append(f'<w:color w:val="{color}"/>')
    if size:
        props.append(f'<w:sz w:val="{max(2, int(round(size * 2)))}"/>')
    rpr = "<w:rPr>" + "".join(props) + "</w:rPr>" if props else ""
    clean = "".join(ch for ch in text if ch in "\t\n" or ord(ch) >= 32)
    return f'<w:r>{rpr}<w:t xml:space="preserve">{escape(clean)}</w:t></w:r>'


def _font_name(span):
    n = (span.get("font") or "").split("+")[-1]
    for cut in ("-", ","):
        n = n.split(cut)[0]
    for end in ("PSMT", "MT", "PS"):
        if n.endswith(end) and len(n) > len(end) + 2:
            n = n[:-len(end)]
    return n or None


def _paragraph(block):
    """A text block as one Word paragraph: its lines joined, each span
    with its own look."""
    runs = []
    for line in block.get("lines", []):
        for s in line.get("spans", []):
            t = s.get("text", "")
            if not t:
                continue
            flags = s.get("flags", 0)
            runs.append(_run(t, s.get("size"),
                             bool(flags & 16) or "Bold" in s.get("font", ""),
                             bool(flags & 2) or "Italic" in s.get("font", ""),
                             _font_name(s), _hex(s.get("color"))))
        runs.append(_run(" "))
    if not runs:
        return ""
    sizes = [s.get("size", 10) for ln in block.get("lines", [])
             for s in ln.get("spans", [])]
    after = int(max(sizes or [10]) * 0.4 * TWIP)
    return (f'<w:p><w:pPr><w:spacing w:before="0" w:after="{after}"/>'
            "</w:pPr>" + "".join(runs) + "</w:p>")


class _Media:
    """The pictures put in word/media, each with its relationship id."""

    def __init__(self):
        self.files, self.rels, self.n = {}, [], 0

    def add(self, data, ext):
        self.n += 1
        name = f"image{self.n}.{ext}"
        rid = f"rIdImg{self.n}"
        self.files["word/media/" + name] = data
        self.rels.append((rid, "media/" + name))
        return rid, self.n


def _picture(doc, block, media, width_limit):
    """A picture block as a paragraph with the picture in it, at its size
    on the page (never wider than its column)."""
    data = block.get("image")
    ext = (block.get("ext") or "png").lower()
    if not data:
        return ""
    if ext not in ("png", "jpeg", "jpg", "gif", "bmp"):
        try:
            pix = fitz.Pixmap(data)
            if pix.alpha or pix.n > 3:
                pix = fitz.Pixmap(fitz.csRGB, pix)
            data, ext = pix.tobytes("png"), "png"
        except Exception:                                 # noqa: BLE001
            return ""
    if ext == "jpg":
        ext = "jpeg"
    r = fitz.Rect(block["bbox"])
    w, h = r.width, r.height
    if w <= 1 or h <= 1:
        return ""
    if w > width_limit:
        h, w = h * width_limit / w, width_limit
    rid, n = media.add(data, ext)
    cx, cy = int(w * EMU), int(h * EMU)
    return (
        '<w:p><w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" '
        f'distR="0"><wp:extent cx="{cx}" cy="{cy}"/>'
        f'<wp:docPr id="{n}" name="Picture {n}"/>'
        '<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/'
        '2006/main"><a:graphicData uri="http://schemas.openxmlformats.org/'
        'drawingml/2006/picture"><pic:pic xmlns:pic="http://schemas.'
        'openxmlformats.org/drawingml/2006/picture"><pic:nvPicPr>'
        f'<pic:cNvPr id="{n}" name="image{n}.{ext}"/><pic:cNvPicPr/>'
        f'</pic:nvPicPr><pic:blipFill><a:blip r:embed="{rid}"/>'
        '<a:stretch><a:fillRect/></a:stretch></pic:blipFill><pic:spPr>'
        f'<a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
        '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr>'
        '</pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing>'
        '</w:r></w:p>')


def _area(blocks, page):
    """The text area: where the page's blocks are (its margins)."""
    if not blocks:
        return fitz.Rect(page.rect) + (72, 72, -72, -72)
    r = fitz.Rect(blocks[0]["bbox"])
    for b in blocks[1:]:
        r |= fitz.Rect(b["bbox"])
    return r & page.rect


def _clusters(blocks):
    """Blocks grouped by where they sit across the page: [(x0, x1,
    [blocks])], left to right; blocks that overlap across share one."""
    out = []
    for b in sorted(blocks, key=lambda b: b["bbox"][0]):
        x0, x1 = b["bbox"][0], b["bbox"][2]
        if out and x0 < out[-1][1] - 2:
            out[-1][1] = max(out[-1][1], x1)
            out[-1][2].append(b)
        else:
            out.append([x0, x1, [b]])
    return out


def _lines(blocks):
    return sum(len(b.get("lines", [])) or 2 for b in blocks)


def bands(page, blocks):
    """The page from the top as [(columns, [[blocks] per column])].

    Blocks that sit side by side (their heights overlap) make one band;
    a band whose blocks stand in 2 to 4 separate columns, each with a
    few lines, is a band of that many columns. Anything else, such as a
    heading across the page or a picture, is a band of one column."""
    rows = []
    for b in sorted(blocks, key=lambda b: (b["bbox"][1], b["bbox"][0])):
        if rows and b["bbox"][1] < rows[-1][0] - 2:
            rows[-1][0] = max(rows[-1][0], b["bbox"][3])
            rows[-1][1].append(b)
        else:
            rows.append([b["bbox"][3], [b]])
    out = []
    for _bottom, run in rows:
        cl = _clusters(run)
        if 2 <= len(cl) <= MAX_COLS and all(_lines(c[2]) >= 2 for c in cl):
            out.append((len(cl), [sorted(c[2], key=lambda b: b["bbox"][1])
                                  for c in cl]))
        else:
            out.append((1, [sorted(run, key=lambda b: (round(
                b["bbox"][1] / 3), b["bbox"][0]))]))
    # neighbouring one-column bands are one band
    merged = []
    for cols, groups in out:
        if cols == 1 and merged and merged[-1][0] == 1:
            merged[-1][1][0].extend(groups[0])
        else:
            merged.append((cols, groups))
    return merged


def _sect(page, area, cols, first):
    w, h = page.rect.width, page.rect.height
    left = max(18.0, area.x0)
    right = max(18.0, w - area.x1)
    top = max(18.0, min(area.y0, 72.0))
    bottom = max(18.0, min(h - area.y1, 72.0))
    kind = "nextPage" if first else "continuous"
    orient = ' w:orient="landscape"' if w > h else ""
    return (f'<w:sectPr><w:type w:val="{kind}"/><w:pgSz w:w="{int(w * TWIP)}" '
            f'w:h="{int(h * TWIP)}"{orient}/><w:pgMar w:top="{int(top * TWIP)}" '
            f'w:right="{int(right * TWIP)}" w:bottom="{int(bottom * TWIP)}" '
            f'w:left="{int(left * TWIP)}" w:header="360" w:footer="360" '
            f'w:gutter="0"/><w:cols w:num="{cols}" w:space="360"/>'
            "</w:sectPr>")


def page_body(doc, page, media, tables=None):
    """The page's WordprocessingML and its sections: [(xml, sectPr)]."""
    try:
        info = page.get_text("dict")
    except Exception:                                     # noqa: BLE001
        info = {}
    blocks = [b for b in info.get("blocks", []) if b.get("type") == 0 and
              any(s.get("text", "").strip() for ln in b.get("lines", [])
                  for s in ln.get("spans", []))]
    pics = [b for b in info.get("blocks", []) if b.get("type") == 1]
    pics = [p for p in pics if fitz.Rect(p["bbox"]).get_area() >
            page.rect.get_area() * 0.002 and fitz.Rect(p["bbox"]).get_area()
            < page.rect.get_area() * 0.95]   # not a scan's whole page

    def behind_text(pic):
        r = fitz.Rect(pic["bbox"])
        for b in blocks:
            t = fitz.Rect(b["bbox"])
            if (r & t).get_area() > t.get_area() * 0.3:
                return True     # text set on top of it
        return False
    # a watermark or a background behind the text: Word flows text, so
    # it would push the text down the page; leave it out
    pics = [p for p in pics if not behind_text(p)]
    tbls = []
    if tables is not None:
        try:
            tbls = [{"type": "table", "bbox": tuple(bb), "xml": xml}
                    for bb, xml in tables(page)]
        except Exception:                                 # noqa: BLE001
            tbls = []
    if tbls:
        # a table's text comes in the table, not again as paragraphs
        def in_table(b):
            c = fitz.Rect(b["bbox"])
            c = fitz.Point((c.x0 + c.x1) / 2, (c.y0 + c.y1) / 2)
            return any(c in fitz.Rect(t["bbox"]) for t in tbls)
        blocks = [b for b in blocks if not in_table(b)]
        pics = [p for p in pics if not in_table(p)]
    allb = blocks + pics + tbls
    area = _area(allb, page)
    out = []
    for i, (cols, groups) in enumerate(bands(page, allb)):
        parts = []
        col_w = (area.width - (cols - 1) * 18) / cols
        for k, group in enumerate(groups):
            start = len(parts)
            for b in group:
                if b.get("type") == "table":
                    # a paragraph after it keeps tables apart in Word
                    parts.append(b["xml"] + "<w:p/>")
                elif b.get("type") == 1:
                    parts.append(_picture(doc, b, media, col_w))
                else:
                    parts.append(_paragraph(b))
            if k:
                # the column break opens the column's first paragraph
                # (at the end of the one before, Word would carry that
                # paragraph's mark over and start the column a line low)
                brk = '<w:r><w:br w:type="column"/></w:r>'
                first = next((i for i in range(start, len(parts))
                              if parts[i]), None)
                if first is None or not parts[first].startswith("<w:p>"):
                    parts.insert(len(parts) if first is None else first,
                                 "<w:p>" + brk + "</w:p>")
                else:
                    x = parts[first]
                    cut = x.index("</w:pPr>") + 8 if "</w:pPr>" in x else 5
                    parts[first] = x[:cut] + brk + x[cut:]
        out.append(("".join(parts), _sect(page, area, cols, i == 0)))
    if not out:
        out.append(("<w:p/>", _sect(page, area, 1, True)))
    return out


DOC_NS = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/'
          'main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/'
          '2006/relationships" xmlns:wp="http://schemas.openxmlformats.org/'
          'drawingml/2006/wordprocessingDrawing" xmlns:a="http://schemas.'
          'openxmlformats.org/drawingml/2006/main" xmlns:pic="http://schemas.'
          'openxmlformats.org/drawingml/2006/picture"')


def export(doc, path, tables=None):
    """Write `doc` to `path` as .docx; `tables(page)` -> [table XML]."""
    media = _Media()
    sections = []
    for page in doc:
        sections += page_body(doc, page, media, tables)
    body = []
    for n, (xml, sect) in enumerate(sections):
        body.append(xml)
        if n < len(sections) - 1:
            # a section ends with a paragraph that carries its settings
            body.append(f"<w:p><w:pPr>{sect}</w:pPr></w:p>")
        else:
            body.append(sect)
    document = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                f"<w:document {DOC_NS}><w:body>" + "".join(body) +
                "</w:body></w:document>")
    exts = sorted({k.rsplit(".", 1)[1] for k in media.files})
    ctypes = "".join(f'<Default Extension="{e}" ContentType="image/'
                     f'{"jpeg" if e == "jpeg" else e}"/>' for e in exts)
    rels = "".join(f'<Relationship Id="{rid}" Type="http://schemas.'
                   'openxmlformats.org/officeDocument/2006/relationships/'
                   f'image" Target="{t}"/>' for rid, t in media.rels)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http:'
                   '//schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.'
                   'openxmlformats-package.relationships+xml"/><Default '
                   'Extension="xml" ContentType="application/xml"/>' + ctypes +
                   '<Override PartName="/word/document.xml" ContentType="'
                   'application/vnd.openxmlformats-officedocument.'
                   'wordprocessingml.document.main+xml"/></Types>')
        z.writestr("_rels/.rels",
                   '<?xml version="1.0" encoding="UTF-8"?><Relationships '
                   'xmlns="http://schemas.openxmlformats.org/package/2006/'
                   'relationships"><Relationship Id="rId1" Type="http://'
                   'schemas.openxmlformats.org/officeDocument/2006/'
                   'relationships/officeDocument" Target="word/document.xml"/>'
                   '</Relationships>')
        z.writestr("word/_rels/document.xml.rels",
                   '<?xml version="1.0" encoding="UTF-8"?><Relationships '
                   'xmlns="http://schemas.openxmlformats.org/package/2006/'
                   'relationships">' + rels + "</Relationships>")
        z.writestr("word/document.xml", document)
        for name, data in media.files.items():
            z.writestr(name, data)
    return path
