"""What Edit Text edits: one paragraph, or one line of a form.

The PDF reader hands back "blocks" that are often far bigger than what a
person means by a piece of text: on a form (a lien waiver's signature
block, a title block) one block can hold twenty labels scattered across
the page. Editing that as a paragraph piled every label on top of the
others, and saving it would have re-flowed the whole form (Dec 4,
Contracting: "You can't see what you are editing").

units(page_dict, page_rect) splits each block into the pieces a person
would point at:
  * lines stacked under each other that read as wrapped text (same size,
    even spacing, each line running to the right edge) are a paragraph;
  * everything else - a label, a value, a heading, a line that ends early
    - is its own one-line unit, which grows to the right as you type (it
    never wraps by itself; Enter starts a second line).
info(unit) is what the editor and the replace_block op need. Pure: no Qt,
no page object."""

INDENT = 4.0        # x the font size: a first-line indent still joins
SHORT_WORDS = 3     # a stack of lines this short is labels, not a paragraph
SHORT_WIDTH = 15.0  # ... when no wider than this many font sizes
EDGE = 6.0          # a growing line stops this far from the page edge


def _text(ln):
    return "".join(s["text"] for s in ln["spans"])


def _size(ln):
    return max((s["size"] for s in ln["spans"] if s["text"].strip()),
               default=10.0)


def _level(ln):
    d = ln.get("dir") or (1, 0)
    return abs(d[0] - 1) < 0.01 and abs(d[1]) < 0.01


def _continues(prev, ln, pitch):
    """ln is the next line of the paragraph that ends with prev."""
    if not (_level(prev) and _level(ln)):
        return False
    s1, s2 = _size(prev), _size(ln)
    s = max(s1, s2)
    if abs(s1 - s2) > 0.15 * s:
        return False
    a, b = prev["bbox"], ln["bbox"]
    step = b[1] - a[1]
    if not 0.6 * s <= step <= 2.0 * s:
        return False
    if pitch and abs(step - pitch) > 0.25 * pitch:
        return False
    over = min(a[2], b[2]) - max(a[0], b[0])
    if over <= 0.5 * min(a[2] - a[0], b[2] - b[0]):
        return False
    return (abs(a[0] - b[0]) <= INDENT * s
            or abs((a[0] + a[2]) - (b[0] + b[2])) <= 4
            or abs(a[2] - b[2]) <= 2)


GAP = 1.5           # x the font size: a wider gap in a line is two pieces


def _pieces(ln):
    """A line cut at wide gaps between its spans: a form often sets a row
    of labels as one line ("Sworn to ... this      day of")."""
    spans = [s for s in ln["spans"] if s.get("bbox")]
    if len(spans) != len(ln["spans"]) or len(spans) < 2 or not _level(ln):
        return [ln]
    spans = sorted(spans, key=lambda s: s["bbox"][0])
    out, cur = [], [spans[0]]
    for s in spans[1:]:
        gap = s["bbox"][0] - cur[-1]["bbox"][2]
        if gap > GAP * max(s["size"], cur[-1]["size"]) and \
                s["text"].strip() and any(c["text"].strip() for c in cur):
            out.append(cur)
            cur = []
        cur.append(s)
    out.append(cur)
    if len(out) == 1:
        return [ln]
    return [dict(ln, spans=g, bbox=[min(s["bbox"][0] for s in g),
                                    min(s["bbox"][1] for s in g),
                                    max(s["bbox"][2] for s in g),
                                    max(s["bbox"][3] for s in g)])
            for g in out]


def _stacks(lines):
    """Lines grouped into stacks that could be paragraphs."""
    out = []
    for ln in sorted(lines, key=lambda l: (l["bbox"][1], l["bbox"][0])):
        for st in out:
            pitch = st[-1]["bbox"][1] - st[-2]["bbox"][1] \
                if len(st) > 1 else None
            if _continues(st[-1], ln, pitch):
                st.append(ln)
                break
        else:
            out.append([ln])
    return out


def _wrapped(stack):
    """A stack cut after every line that ended early (a hard return): the
    next word would have fitted, so the two lines aren't one paragraph."""
    right = max(l["bbox"][2] for l in stack)
    out, cur = [], [stack[0]]
    for prev, ln in zip(stack, stack[1:]):
        s = _size(ln)
        first = (_text(ln).split() or [""])[0]
        need = (len(first) + 1) * s * 0.5
        if right - prev["bbox"][2] > need + s:
            out.append(cur)
            cur = []
        cur.append(ln)
    out.append(cur)
    return out


def _labels(stack):
    if len(stack) < 2:
        return False
    s = max(_size(l) for l in stack)
    wide = max(l["bbox"][2] - l["bbox"][0] for l in stack)
    return wide < SHORT_WIDTH * s and all(
        len(_text(l).split()) <= SHORT_WORDS for l in stack)


def units(page_dict, page_rect=None):
    """[{"bbox": [x0, y0, x1, y1], "lines": [...], "room": x}] in reading
    order. room: how far right a one-line unit may grow (the page edge)."""
    out = []
    for b in page_dict.get("blocks", []):
        if b.get("type", 0) != 0:
            continue
        lines = [q for l in b.get("lines", []) if _text(l).strip()
                 for q in _pieces(l) if _text(q).strip()]
        if not lines:
            continue
        if not all(_level(l) for l in lines):
            groups = [lines]             # turned text: the block as it is
        else:
            groups = []
            for st in _stacks(lines):
                for g in _wrapped(st):
                    groups += [[l] for l in g] if _labels(g) else [g]
        for g in groups:
            out.append({"bbox": [min(l["bbox"][0] for l in g),
                                 min(l["bbox"][1] for l in g),
                                 max(l["bbox"][2] for l in g),
                                 max(l["bbox"][3] for l in g)],
                        "lines": g})
    edge = (page_rect[2] if page_rect is not None else
            max((u["bbox"][2] for u in out), default=0) + EDGE) - EDGE
    for u in out:
        # a one-line piece never wraps by itself: it runs on to the page
        # edge (press Enter for a second line), over whatever is beside it
        # if that much is typed - which shows as it's typed
        u["room"] = max(u["bbox"][2], edge)
    out.sort(key=lambda u: (round(u["bbox"][1], 1), u["bbox"][0]))
    return out


def in_field(u, fields, share=0.6):
    """The unit is what a fillable field shows (most of its box is inside
    one of `fields`, [x0, y0, x1, y1] each): it is changed by filling the
    field, not by editing the page's text."""
    x0, y0, x1, y1 = u["bbox"]
    area = max(1e-6, (x1 - x0) * (y1 - y0))
    for f in fields:
        w = min(x1, f[2]) - max(x0, f[0])
        h = min(y1, f[3]) - max(y0, f[1])
        if w > 0 and h > 0 and w * h >= share * area:
            return True
    return False


def at(us, x, y):
    """The unit under a point: the smallest one whose box holds it."""
    hit = [u for u in us if u["bbox"][0] <= x <= u["bbox"][2]
           and u["bbox"][1] <= y <= u["bbox"][3]]
    return min(hit, key=lambda u: (u["bbox"][2] - u["bbox"][0]) *
               (u["bbox"][3] - u["bbox"][1])) if hit else None


def info(u):
    """{rect, clear, grow, text, rich_text, size, color, font, bold, italic,
    lines, align, line_height} for the editor and the replace_block op.
    rect is where the new text is laid out (a one-line unit's reaches to
    its room); clear is what is taken away: only this unit's own lines."""
    lines = sorted(u["lines"], key=lambda l: l["bbox"][1])
    x0, y0, x1, y1 = u["bbox"]
    parts, rich = [], ""
    for k, ln in enumerate(lines):
        t = _text(ln).strip()
        if parts and parts[-1].endswith("-"):
            parts[-1] = parts[-1][:-1] + t
        else:
            parts.append(t)
        if k + 1 < len(lines):
            nxt = _text(lines[k + 1])
            first = (nxt.strip().split() or [""])[0]
            sz = _size(lines[k + 1])
            room = x1 - ln["bbox"][2]
            need = (len(first) + 1) * sz * 0.5
            if t.endswith("-") and room < need:
                rich += t[:-1]
            else:
                rich += t + ("\n" if room > need + sz else " ")
        else:
            rich += t
    spans = [s for ln in lines for s in ln["spans"] if s["text"].strip()]
    main = max(spans, key=lambda s: len(s["text"]))
    c = main.get("color", 0)
    flags = main.get("flags", 0)
    size = main["size"]
    ys = [ln["bbox"][1] for ln in lines]
    lh = None
    if len(ys) > 1:
        steps = sorted(b - a for a, b in zip(ys, ys[1:]))
        lh = max(steps[len(steps) // 2], 0.9 * size)
    x0s = [ln["bbox"][0] for ln in lines]
    x1s = [ln["bbox"][2] for ln in lines]
    bw = x1 - x0
    centered = len(lines) > 1 and all(
        abs((a + z) / 2 - (x0 + x1) / 2) < 2 for a, z in zip(x0s, x1s)) \
        and min(z - a for a, z in zip(x0s, x1s)) < bw * 0.9
    justified = len(lines) > 2 and all(abs(z - x1) < 1.5 for z in x1s[:-1])
    grow = len(lines) == 1
    clear = []
    for ln in lines:
        a = ln["bbox"]
        h = a[3] - a[1]
        clear.append([a[0] - 0.5, a[1] + 0.25 * h, a[2] + 0.5,
                      a[3] - 0.25 * h])
    return {"rect": [x0, y0, max(x1, u.get("room", x1)) if grow else x1, y1],
            "own": [x0, y0, x1, y1], "clear": clear, "grow": grow,
            "text": " ".join(parts), "rich_text": rich, "size": size,
            "color": [((c >> 16) & 255) / 255, ((c >> 8) & 255) / 255,
                      (c & 255) / 255],
            "font": main.get("font", ""), "bold": bool(flags & 16),
            "italic": bool(flags & 2), "lines": len(lines),
            "align": "center" if centered else
            "justify" if justified else "left",
            "line_height": lh}
