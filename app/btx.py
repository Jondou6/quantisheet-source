"""Bluebeam Tool Chest sets (.btx) brought into QuantiSheet's Tool Chest
(plan item 18.1: "switch in an afternoon").

A .btx file is XML: a <Title> and one <ToolChestItem> per tool. Each
item's <Type> names Bluebeam's markup class (for example
Bluebeam.PDF.Annotations.AnnotationMeasureArea) and its <Raw> is the
markup's PDF annotation dictionary - usually as hex text of zlib-packed
bytes (it starts "789c"), sometimes plain. The title can be packed the
same way.

What comes across, per tool: the kind of tool (area, length, count,
cloud, ...), its name (the markup's subject), line and fill colour, line
width, opacity, the measurement unit when it is one QuantiSheet keeps,
and the Markups List column values Bluebeam keeps on the tool
(/BSIColumnData). A .btx file doesn't carry the column names - those are
in each Bluebeam profile - so the values are kept as "Column 1",
"Column 2", ... and can be renamed in the Tool Chest. Tool kinds this
program has no match for are counted and left out, never guessed.

The file is treated as hostile: the XML goes through safexml (no
DOCTYPE/ENTITY, size cap) and each packed part is unpacked with a cap.
"""
import os
import re
import zlib

from . import safexml

MAX_FILE = 20 * 1024 * 1024      # tool sets with symbol images can be big
MAX_RAW = 1024 * 1024            # one unpacked markup dictionary
MAX_TOOLS = 500

_HEX = re.compile(r"^[0-9A-Fa-f\s]+$")

# Bluebeam markup class (the last part of <Type>) -> viewer tool id.
TYPES = {
    "annotationmeasurearea": "measure_area",
    "annotationmeasurevolume": "measure_volume",
    "annotationmeasureperimeter": "measure_polylength",
    "annotationmeasurepolylength": "measure_polylength",
    "annotationmeasurelength": "measure_length",
    "annotationmeasuredistance": "measure_length",
    "annotationmeasurecount": "count",
    "annotationmeasureangle": "measure_angle",
    "annotationmeasureradius": "measure_radius",
    "annotationmeasurediameter": "measure_diameter",
    "annotationcloud": "add_cloud",
    "annotationpolygoncloud": "add_cloud",
    "annotationsquare": "add_rect",
    "annotationrectangle": "add_rect",
    "annotationcircle": "add_ellipse",
    "annotationellipse": "add_ellipse",
    "annotationarrow": "arrow",
    "annotationline": "add_line",
    "annotationpolyline": "add_polyline",
    "annotationpolygon": "add_polygon",
    "annotationcallout": "callout",
    "annotationfreetext": "add_textbox",
    "annotationtextbox": "add_textbox",
    "annotationtext": "add_note",
    "annotationnote": "add_note",
    "annotationhighlight": "add_highlight",
    "annotationunderline": "add_underline",
    "annotationstrikeout": "add_strike",
    "annotationink": "add_ink",
    "annotationpen": "add_ink",
    "annotationstamp": "add_stamp",
}

# When <Type> says nothing useful: the dictionary's /IT (intent) first,
# then its /Subtype.
INTENTS = {
    "polygondimension": "measure_area",
    "polygonvolume": "measure_volume",
    "polylinedimension": "measure_polylength",
    "linedimension": "measure_length",
    "polygoncount": "count",
    "count": "count",
    "polygoncloud": "add_cloud",
    "linearrow": "arrow",
    "freetextcallout": "callout",
    "freetexttypewriter": "add_textbox",
}
SUBTYPES = {
    "square": "add_rect", "circle": "add_ellipse", "line": "add_line",
    "polyline": "add_polyline", "polygon": "add_polygon",
    "freetext": "add_textbox", "text": "add_note",
    "highlight": "add_highlight", "underline": "add_underline",
    "strikeout": "add_strike", "ink": "add_ink", "stamp": "add_stamp",
}
# shape classes whose /IT can say more (a polygon that is a cloud)
GENERIC = {"add_polygon", "add_polyline", "add_line", "add_textbox",
           "add_ellipse", "add_rect"}
ARROW_ENDS = ("OpenArrow", "ClosedArrow", "ROpenArrow", "RClosedArrow")
UNITS = {"ft": "ft", "'": "ft", "feet": "ft", "ft'": "ft", "ft' in\"": "ft",
         "ft-in": "ft", "in": "in", "\"": "in", "inch": "in", "yd": "yd",
         "m": "m", "cm": "cm", "mm": "mm"}
# a plain name for the tool when the markup has no subject
PLAIN = {
    "measure_area": "Area", "measure_volume": "Volume",
    "measure_polylength": "Polylength", "measure_length": "Length",
    "count": "Count", "measure_angle": "Angle", "measure_radius": "Radius",
    "measure_diameter": "Diameter", "add_cloud": "Cloud",
    "add_rect": "Rectangle", "add_ellipse": "Ellipse", "arrow": "Arrow",
    "add_line": "Line", "add_polyline": "Polyline",
    "add_polygon": "Polygon", "callout": "Callout",
    "add_textbox": "Text Box", "add_note": "Note",
    "add_highlight": "Highlight", "add_underline": "Underline",
    "add_strike": "Strikeout", "add_ink": "Pen", "add_stamp": "Stamp",
}


class BtxError(ValueError):
    pass


# ---- unpacking ---------------------------------------------------------------

def unpack(text):
    """The text of a .btx field: hex of zlib-packed bytes is unpacked,
    anything else is returned as it is."""
    t = (text or "").strip()
    if len(t) >= 8 and len(t) % 2 == 0 and _HEX.match(t) and \
            t[:2].lower() == "78":
        try:
            raw = bytes.fromhex("".join(t.split()))
            d = zlib.decompressobj()
            out = d.decompress(raw, MAX_RAW)
            if d.unconsumed_tail:
                raise BtxError("A tool in that file is too big to read.")
            return _decode(out)
        except (ValueError, zlib.error) as e:
            if isinstance(e, BtxError):
                raise
            return t
    return t


def _decode(b):
    if b[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return b.decode("utf-16", "replace")
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        return b.decode("latin-1")


# ---- the PDF dictionary --------------------------------------------------------

def _pdf_string(s, i):
    """A literal PDF string starting at s[i] == "(" -> (text, end)."""
    out, depth, i = [], 1, i + 1
    esc = {"n": "\n", "r": "\r", "t": "\t", "b": "\b", "f": "\f",
           "(": "(", ")": ")", "\\": "\\"}
    while i < len(s):
        c = s[i]
        if c == "\\" and i + 1 < len(s):
            n = s[i + 1]
            if n in esc:
                out.append(esc[n])
                i += 2
                continue
            m = re.match(r"[0-7]{1,3}", s[i + 1:i + 4])
            if m:
                out.append(chr(int(m.group(0), 8) & 0xFF))
                i += 1 + len(m.group(0))
                continue
            if n in "\r\n":                 # a line continuation
                i += 2
                continue
            out.append(n)
            i += 2
            continue
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return _text("".join(out)), i + 1
        out.append(c)
        i += 1
    return _text("".join(out)), i


def _hex_string(s, i):
    j = s.find(">", i)
    if j < 0:
        return "", len(s)
    h = re.sub(r"\s", "", s[i + 1:j])
    if len(h) % 2:
        h += "0"
    try:
        return _text(bytes.fromhex(h).decode("latin-1")), j + 1
    except ValueError:
        return "", j + 1


def _text(raw):
    """PDF text: UTF-16 when it starts with the byte-order mark."""
    if raw[:2] == "\xfe\xff":
        try:
            return raw[2:].encode("latin-1").decode("utf-16-be")
        except (UnicodeEncodeError, UnicodeDecodeError):
            return ""
    return raw


def _after(s, key):
    """Where the value of /key starts (top level or nested - Bluebeam's
    keys are unique enough), or -1."""
    m = re.search(r"/" + re.escape(key) + r"(?![A-Za-z0-9])", s)
    if not m:
        return -1
    i = m.end()
    while i < len(s) and s[i] in " \t\r\n":
        i += 1
    return i


def get_string(s, key):
    i = _after(s, key)
    if i < 0 or i >= len(s):
        return None
    if s[i] == "(":
        return _pdf_string(s, i)[0]
    if s[i] == "<" and s[i:i + 2] != "<<":
        return _hex_string(s, i)[0]
    return None


def get_name(s, key):
    i = _after(s, key)
    if i < 0 or s[i:i + 1] != "/":
        return None
    m = re.match(r"/([^\s/\[\]<>()]+)", s[i:])
    return m.group(1) if m else None


def get_number(s, key):
    i = _after(s, key)
    if i < 0:
        return None
    m = re.match(r"[-+]?(?:\d+\.?\d*|\.\d+)", s[i:])
    return float(m.group(0)) if m else None


def get_numbers(s, key):
    i = _after(s, key)
    if i < 0 or s[i:i + 1] != "[":
        return None
    j = s.find("]", i)
    if j < 0:
        return None
    return [float(x) for x in
            re.findall(r"[-+]?(?:\d+\.?\d*|\.\d+)", s[i + 1:j])]


def get_strings(s, key):
    """An array of strings, e.g. /BSIColumnData[(a)()(c)]."""
    i = _after(s, key)
    if i < 0 or s[i:i + 1] != "[":
        return None
    out, i = [], i + 1
    while i < len(s):
        c = s[i]
        if c == "]":
            break
        if c == "(":
            t, i = _pdf_string(s, i)
            out.append(t)
        elif c == "<":
            t, i = _hex_string(s, i)
            out.append(t)
        else:
            i += 1
    return out


def _color(nums):
    if not nums:
        return None
    if len(nums) == 1:                       # grey
        nums = nums * 3
    if len(nums) == 4:                       # CMYK
        c, m, y, k = nums
        nums = [(1 - c) * (1 - k), (1 - m) * (1 - k), (1 - y) * (1 - k)]
    if len(nums) != 3:
        return None
    return [round(min(1.0, max(0.0, x)), 4) for x in nums]


# ---- one tool ------------------------------------------------------------------

def tool_kind(type_name, raw):
    """The viewer tool id for a Bluebeam tool, or None."""
    last = (type_name or "").rsplit(".", 1)[-1].strip().lower()
    intent = (get_name(raw, "IT") or "").lower()
    tool = TYPES.get(last)
    if tool and tool not in GENERIC:
        return tool
    if intent in INTENTS:          # a plain shape that says what it is
        return INTENTS[intent]
    if tool:
        if tool == "add_line" and _arrow(raw):
            return "arrow"
        return tool
    subtype = (get_name(raw, "Subtype") or "").lower()
    if subtype == "line" and _arrow(raw):
        return "arrow"
    if subtype == "freetext" and "callout" in intent:
        return "callout"
    tool = SUBTYPES.get(subtype)
    if tool:
        return tool
    subj = (get_string(raw, "Subj") or "").lower()
    for word, t in (("count", "count"), ("volume", "measure_volume"),
                    ("area", "measure_area"), ("perimeter",
                                                "measure_polylength"),
                    ("length", "measure_length"), ("cloud", "add_cloud")):
        if word in subj:
            return t
    return None


def _arrow(raw):
    i = _after(raw, "LE")
    if i < 0:
        return False
    j = raw.find("]", i)
    return any(e in raw[i:j if j > 0 else i + 80] for e in ARROW_ENDS)


def _unit(raw):
    for key in ("U",):
        u = get_string(raw, key)
        if u is not None:
            u = u.strip().lower()
            return UNITS.get(u) or UNITS.get(u.split()[0] if u else "")
    return None


def tool_from(type_name, raw, label=""):
    """A Tool Chest tool for one Bluebeam item, or None when this program
    has no matching tool."""
    tool = tool_kind(type_name, raw)
    if not tool:
        return None
    name = (get_string(raw, "Subj") or label or "").strip()
    if not name or name.lower() in ("area measurement", "length "
                                    "measurement", "count measurement",
                                    "perimeter measurement",
                                    "volume measurement"):
        # Bluebeam's default subjects say only the kind; a label beats it
        name = (label or name or PLAIN.get(tool, tool)).strip()
    out = {"name": name[:60], "tool": tool, "subject": name[:60]}
    c = _color(get_numbers(raw, "C"))
    if c:
        out["color"] = c
    ic = _color(get_numbers(raw, "IC"))
    if ic:
        out["fill"] = ic
    bs = _after(raw, "BS")
    w = None
    if bs >= 0:
        end = raw.find(">>", bs)
        w = get_number(raw[bs:end + 2 if end > 0 else len(raw)], "W")
    if w is None:
        w = get_number(raw, "LW")
    if w is not None and 0 <= w <= 50:
        out["width"] = w
    ca = get_number(raw, "CA")
    if ca is not None and 0.05 <= ca <= 1:
        out["opacity"] = ca
    elif ic and tool in ("measure_area", "measure_volume"):
        out["opacity"] = 0.35
    if tool.startswith("measure_"):
        u = _unit(raw)
        if u:
            out["unit"] = u
    cols = get_strings(raw, "BSIColumnData")
    if cols:
        fields = {}
        for n, v in enumerate(cols[:30], 1):
            v = (v or "").strip()
            if v:
                fields[f"Column {n}"] = v[:120]
        if fields:
            out["fields"] = fields
    return out


# ---- the file ------------------------------------------------------------------

def read(path, known=None):
    """{"sets": {title: [tool]}, "skipped": n} from a Bluebeam .btx file.
    `known`: the tool ids this program has. Raises BtxError when the file
    isn't a Bluebeam tool set or has nothing this program can use."""
    try:
        root = safexml.parse(path, MAX_FILE).getroot()
    except safexml.HostileFile as e:
        raise BtxError(str(e)) from None
    except (OSError, ValueError, SyntaxError):
        raise BtxError("That file can't be read as a .btx tool set.") \
            from None
    if "toolset" not in root.tag.lower() and \
            root.find(".//ToolChestItem") is None:
        raise BtxError("That file isn't a .btx tool set.")
    title = unpack(root.findtext("Title") or "").strip()
    if not title or len(title) > 60 or "\x00" in title:
        title = os.path.splitext(os.path.basename(path))[0]
    title = title.strip()[:60] or "Imported Tools"
    tools, skipped, seen = [], 0, {}
    for item in root.iter("ToolChestItem"):
        if len(tools) >= MAX_TOOLS:
            skipped += 1
            continue
        raw = unpack(item.findtext("Raw") or "")
        label = unpack(item.findtext("Name") or item.findtext("Label")
                       or "").strip()
        if len(label) > 60 or "<<" in label:
            label = ""
        t = tool_from(item.findtext("Type") or "", raw, label)
        if not t or (known is not None and t["tool"] not in known):
            skipped += 1
            continue
        n = seen.get(t["name"].lower(), 0)    # names stay unique in a set
        seen[t["name"].lower()] = n + 1
        if n:
            t["name"] = f"{t['name'][:55]} ({n + 1})"
        tools.append(t)
    if not tools:
        raise BtxError("That .btx tool set has no tools QuantiSheet can "
                       "use." + (f" ({skipped} left out.)" if skipped
                                 else ""))
    return {"sets": {title: tools}, "skipped": skipped}
