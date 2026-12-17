"""Bring takeoff templates and parts into QuantiSheet's assembly library.

the template program keeps its templates in a folder tree (Data\\Storages\\Local\\
Templates under the template program install). Every item is a folder holding a
Data.xml:

    <Item Class="Linear" Name="Interior Wall" GUID="...">
      <Properties>
        <Property Name="Height">9</Property>
        <Property Name="Spacing">16</Property> ...

and an item's parts are the folders inside it (Class="Part", sometimes
grouped in a Class="Assembly"). A part's Qty is a formula in the template program's
own syntax: [..] is the parent takeoff's quantity, [..\\Height] a
property of the parent, [Coverage] one of the part's own; Ceil, Floor,
Round, Sqr, Sqrt, Pi, ^ and If ... then ... else.

This reads that tree - a folder, a .zip of it (what the web and phones
use, as they can't pick a folder), or a single Data.xml - and turns:

* each takeoff item (Area, Linear, Segment, Count, Volume) with its parts
  into an assembly measured the same way, its numeric properties becoming
  the assembly's properties;
* each Assembly item not under a takeoff item into an assembly (how it's
  measured is guessed from what its formulas read; the import says so);
* each part not under any of those into the Parts Library.

Formulas are translated into QuantiSheet's (Length, Area, Perimeter,
Count, the properties, ceil/floor/round, "a if c else b"); one that can't
be is kept as written next to the part (ps_formula), its quantity set to
0, and listed so it can be fixed in the Assembly Editor. Nothing is
counted until the assembly is used for a takeoff, as with any assembly.

The format isn't published by the template program; this follows what the template program
writes (folders of Data.xml, as other tools that read the template program jobs
describe them) and is lenient about property spelling.
"""
import io
import logging
import os
import re
import xml.etree.ElementTree as ET
import zipfile

from . import extnames

log = logging.getLogger(__name__)

MAX_FILES = 20000
MAX_XML = 8 * 1024 * 1024
MAX_TOTAL = 256 * 1024 * 1024

TAKEOFF = {"area": "area", "linear": "length", "segment": "length",
           "count": "count", "volume": "volume", "pitched area": "area",
           "wall": "length", "linear wall": "length"}
DRIVER = {"area": "Area", "length": "Length", "count": "Count",
          "volume": "Volume"}

# property names that describe the item, not numbers a formula uses
_SKIP = {
    "name", "description", "type", "color", "pageguid", "digitizerdata",
    "guid", "orderindex", "qty", "quantity", "units", "unit", "qty units",
    "area", "linear total", "perimeter", "length", "count", "segment count",
    "section count", "volume", "price each", "price total", "cost each",
    "cost total", "labor total", "labor each", "labor", "labor hours",
    "image", "created", "modified", "visible", "locked", "opacity",
    "line width", "pattern", "takeoff units", "scalex", "scaley",
    "scale units", "autoscaled", "measurement type", "notes", "note",
    "cost code", "waste %", "waste", "multiplier", "total", "id",
    "part number", "sku", "item #", "vendor", "supplier", "category",
    "tag", "tags", "font", "fill color", "line color", "hatch",
    "show in estimate", "estimate", "report", "remember", "wall area",
    "linear area", "material each", "unit price", "price", "unit cost",
    "labor price", "labor cost", "labor hrs", "hours each", "hours",
    "labor rate", "crew"}

_COST = ("price each", "cost each", "material each", "unit price",
         "unit cost", "material price", "price")
_LABOR_HRS = ("labor hours", "labor hrs", "hours each", "hours",
              "labor hours each", "man hours")
_LABOR_COST = ("labor each", "labor price", "labor cost", "labor")
_UNIT = ("units", "qty units", "unit", "uom")
_WASTE = ("waste %", "waste", "waste percent", "waste pct")


class ImportError_(ValueError):
    """The source can't be read as takeoff templates."""


# ---- reading the tree ---------------------------------------------------------

def _decode(raw):
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw[3:].decode("utf-8", "replace")
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16", "replace")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp1252", "replace")


_DECL = re.compile(r"^\s*<\?xml[^>]*\?>")


def _parse_xml(raw):
    """[(class, name, {prop: value})] for every <Item> in the bytes."""
    if len(raw) > MAX_XML:
        raise ImportError_("an XML file is larger than 8 MB")
    text = _decode(raw)
    if re.search(r"<!DOCTYPE|<!ENTITY", text, re.I):
        raise ImportError_("XML with a DOCTYPE isn't the template program's")
    text = _DECL.sub("", text, count=1)
    try:
        root = ET.fromstring(text)
    except ET.ParseError as e:
        raise ImportError_(f"not readable XML ({e})") from e
    items = [root] if root.tag.lower() == "item" else []
    items += [e for e in root.iter() if e is not root and
              e.tag.lower() == "item"]
    out = []
    for it in items:
        props = {}
        for p in it.iter():
            if p.tag.lower() != "property":
                continue
            # only this item's own properties (not a nested Item's)
            name = p.get("Name") or p.get("name")
            if not name or name in props:
                continue
            val = p.get("Formula") or p.get("formula")
            if val is None:
                val = (p.text or "").strip()
                if not val:
                    val = p.get("Value") or p.get("value") or ""
            props[name] = str(val).strip()
        cls = it.get("Class") or it.get("class") or props.get("Type", "")
        name = props.get("Name") or it.get("Name") or it.get("name") or ""
        out.append((cls.strip(), name.strip(), props))
    return out


class _Node:
    def __init__(self, key, cls, name, props):
        self.key, self.cls, self.name, self.props = key, cls, name, props
        self.children = []
        self.parent = None

    @property
    def kind(self):
        c = self.cls.lower()
        if c.endswith("section"):
            return "section"
        if c in TAKEOFF:
            return "takeoff"
        if "assembly" in c:
            return "assembly"
        if c in ("folder", "job", "templates", "storage", "") \
                and "qty" not in {k.lower() for k in self.props}:
            return "folder"
        if c in ("page", "overlay", "dimension", "annotation", "link"):
            return "other"
        return "part"


def _tree(files):
    """files: {relative dir: Data.xml bytes} -> top-level nodes."""
    if len(files) > MAX_FILES:
        raise ImportError_(f"more than {MAX_FILES} items")
    nodes = {}
    problems = []
    for d, raw in sorted(files.items()):
        try:
            got = _parse_xml(raw)
        except ImportError_ as e:
            problems.append(f"{d or 'Data.xml'}: {e}")
            continue
        if not got:
            continue
        cls, name, props = got[0]
        nodes[d] = _Node(d, cls, name or os.path.basename(d) or "Item",
                         props)
        # a file holding several items (an export): later ones are children
        for i, (c2, n2, p2) in enumerate(got[1:]):
            k = f"{d}/#{i}"
            nodes[k] = _Node(k, c2, n2 or f"Item {i + 1}", p2)
    roots = []
    for k in sorted(nodes, key=lambda k: (k.count("/"), k)):
        n = nodes[k]
        parent = None
        p = k
        while "/" in p:
            p = p.rsplit("/", 1)[0]
            if p in nodes:
                parent = nodes[p]
                break
        if parent is None and k and "" in nodes and k != "":
            parent = nodes[""]
        if parent is None:
            roots.append(n)
        else:
            n.parent = parent
            parent.children.append(n)

    def order(n):
        v = _num(n.props.get("OrderIndex"))
        return (0 if v is not None else 1, v or 0)
    for n in nodes.values():
        n.children.sort(key=order)          # stable: folder order after
    roots.sort(key=order)
    return roots, problems


def _files_from_dir(path):
    out, total = {}, 0
    for dirpath, dirnames, filenames in os.walk(path):
        dirnames.sort()
        for f in filenames:
            if f.lower() != "data.xml":
                continue
            full = os.path.join(dirpath, f)
            size = os.path.getsize(full)
            total += size
            if total > MAX_TOTAL:
                raise ImportError_("the folder is larger than 256 MB of "
                                   "item data")
            rel = os.path.relpath(dirpath, path).replace(os.sep, "/")
            with open(full, "rb") as fh:
                out["" if rel == "." else rel] = fh.read()
            if len(out) > MAX_FILES:
                raise ImportError_(f"more than {MAX_FILES} items")
    return out


def _files_from_zip(data):
    out, total = {}, 0
    try:
        z = zipfile.ZipFile(io.BytesIO(data) if isinstance(data, bytes)
                            else data)
    except zipfile.BadZipFile as e:
        raise ImportError_("not a readable .zip") from e
    with z:
        for info in z.infolist():
            name = info.filename.replace("\\", "/")
            if info.is_dir() or name.rsplit("/", 1)[-1].lower() != "data.xml":
                continue
            if ".." in name.split("/") or name.startswith("/"):
                continue
            total += info.file_size
            if info.file_size > MAX_XML or total > MAX_TOTAL:
                raise ImportError_("the .zip is too large")
            rel = name.rsplit("/", 1)[0] if "/" in name else ""
            out[rel] = z.read(info)
            if len(out) > MAX_FILES:
                raise ImportError_(f"more than {MAX_FILES} items")
    return out


def read_files(path):
    """{relative dir: Data.xml bytes} from a folder, a .zip, or one XML
    file (a Data.xml picked inside the Templates folder brings the whole
    folder it's in)."""
    if os.path.isdir(path):
        return _files_from_dir(path)
    with open(path, "rb") as f:
        head = f.read(4)
    if head.startswith(b"PK"):
        with open(path, "rb") as f:
            return _files_from_zip(f.read())
    if os.path.basename(path).lower() == "data.xml":
        return _files_from_dir(os.path.dirname(path) or ".")
    if os.path.getsize(path) > MAX_XML:
        raise ImportError_("the file is larger than 8 MB")
    with open(path, "rb") as f:
        return {"": f.read()}


def default_folders():
    """Takeoff Templates folders on this computer (Windows), newest
    version first."""
    out = []
    for env in ("ProgramFiles(x86)", "ProgramFiles", "ProgramData"):
        base = os.environ.get(env)
        if not base:
            continue
        try:
            names = sorted((n for n in os.listdir(base)
                            if n.lower().startswith(
                                extnames.TEMPLATE_PROGRAM_FOLDER)),
                           reverse=True)
        except OSError:
            continue
        for n in names:
            root = os.path.join(base, n)
            try:
                subs = sorted((s for s in os.listdir(root)
                               if s.lower().startswith(
                                   extnames.TEMPLATE_PROGRAM_FOLDER)),
                              reverse=True) or [""]
            except OSError:
                continue
            for s in subs:
                t = os.path.join(root, s, "Data", "Storages", "Local",
                                 "Templates")
                if os.path.isdir(t) and t not in out:
                    out.append(t)
    return out


# ---- formulas -----------------------------------------------------------------

def _num(text):
    m = re.match(r"\s*\$?\s*(-?\d+(?:,\d{3})*(?:\.\d+)?|-?\.\d+)",
                 str(text or ""))
    return float(m.group(1).replace(",", "")) if m else None


def _get(props, names):
    low = {k.lower(): v for k, v in props.items()}
    for n in names:
        if n in low and str(low[n]).strip() != "":
            return low[n]
    return None


_FUNCS = {"ceil": "ceil", "ceiling": "ceil", "floor": "floor",
          "round": "round", "trunc": "trunc", "int": "trunc",
          "min": "min", "max": "max", "abs": "abs", "sqrt": "sqrt",
          "sqr": "sqr", "hypot": "hypot"}


class _Ctx:
    """What a formula of one part can see."""

    def __init__(self, measure, ancestors, own, before, out_props, inputs):
        self.measure = measure           # length/area/count/volume
        self.ancestors = ancestors       # [props of parent, grandparent...]
        self.own = own                   # the part's own properties
        self.before = before             # {lower name: var} parts above
        self.out_props = out_props       # the assembly's props (filled in)
        self.inputs = inputs             # props with no number to use

    def prop(self, name, value):
        from .assemblies import var_name
        for k in self.out_props:
            if var_name(k) == var_name(name):
                return _shown(k)
        n = _num(value)
        if n is None:
            self.out_props[name] = 0.0
            self.inputs[name] = "from the template program - enter a value"
        else:
            self.out_props[name] = n
        return _shown(name)


def _shown(name):
    """A property or part name as a formula writes it, keeping its
    capitals ("Wall Height" -> Wall_Height; names aren't case-sensitive)."""
    out = re.sub(r"[^0-9A-Za-z]+", "_", str(name).strip()).strip("_")
    return out or "x"


def _measure_ref(name, measure, ctx):
    """A parent's measurement, as a QuantiSheet expression, or None."""
    n = name.strip().lower()
    if n in ("", "qty", "quantity", "takeoff", "total", "takeoff qty"):
        return DRIVER.get(measure, "Count")
    if n in ("area", "area total", "net area"):
        if measure == "length":
            return f"Length*{ctx.prop('Height', _height(ctx))}"
        return "Area"
    if n in ("gross area",):
        return "Gross_Area"
    if n in ("wall area", "linear area", "surface area"):
        if measure == "length":
            return f"Length*{ctx.prop('Height', _height(ctx))}"
        return "Area"
    if n in ("linear total", "length", "linear", "length total"):
        return "Perimeter" if measure == "area" else "Length"
    if n in ("perimeter", "perimeter total"):
        return "Perimeter" if measure == "area" else "Length"
    if n in ("count", "count total", "points"):
        return "Count"
    if n in ("segment count", "segments", "section count"):
        return "Segments"
    if n in ("volume", "volume total"):
        return "Volume"
    if n in ("cutout count", "subtract count"):
        return "Cutouts"
    return None


def _height(ctx):
    for props in ctx.ancestors:
        v = _get(props, ("height", "wall height"))
        if v is not None and _num(v) is not None:
            return v
    return None


def _ref(inner, prop_name, ctx):
    """A [...] reference -> QuantiSheet expression. Raises ValueError."""
    s = inner.strip()
    if s.startswith("!") or "!" in s.split("\\")[-1][:1]:
        raise ValueError(f"[{inner}] is a template program function with no "
                         "equivalent")
    level = 0
    rest = s
    while True:
        if rest.startswith("..\\") or rest.startswith("../"):
            level += 1
            rest = rest[3:]
        elif rest == "..":
            level += 1
            rest = ""
            break
        elif rest.startswith(".."):
            level += 1
            rest = rest[2:]
        else:
            break
    if "\\" in rest or "/" in rest:
        raise ValueError(f"[{inner}] reads another item by path")
    name = rest.strip() or prop_name
    if level == 0:
        low = name.lower()
        if low in ctx.before:
            return ctx.before[low]
        own = {k.lower(): (k, v) for k, v in ctx.own.items()}
        if low in own and low not in ("qty", "quantity"):
            k, v = own[low]
            return ctx.prop(k, v)
        m = _measure_ref(name, ctx.measure, ctx)
        if m and low not in ("qty", "quantity"):
            return m
        if low in ("qty", "quantity"):
            raise ValueError(f"[{inner}] refers to the part's own quantity")
        return ctx.prop(name, None)
    m = _measure_ref(name, ctx.measure, ctx)
    if m:
        return m
    props = ctx.ancestors[min(level, len(ctx.ancestors)) - 1] \
        if ctx.ancestors else {}
    value = _get(props, (name.lower(),))
    if value is None:
        for p in ctx.ancestors:
            value = _get(p, (name.lower(),))
            if value is not None:
                break
    return ctx.prop(name, value)


_IF = re.compile(
    r"^\s*if\s*(?P<cond>.+?)\s*then\s*(?:result\s*:=\s*)?(?P<a>.+?)\s*"
    r"else\s*(?:result\s*:=\s*)?(?P<b>.+?)\s*;?\s*$", re.I | re.S)


def _ops(expr):
    e = _rounds(expr)
    e = re.sub(r"'\s*([^']*?)\s*'", r"\1", e)            # '8' -> 8
    e = e.replace("<>", "!=").replace("^", "**")
    e = re.sub(r"(?<![<>!=])=(?!=)", "==", e)
    e = re.sub(r"\bdiv\b", "//", e, flags=re.I)
    e = re.sub(r"\bmod\b", "%", e, flags=re.I)
    e = re.sub(r"\b(and|or|not)\b", lambda m: m.group(1).lower(), e,
               flags=re.I)
    e = re.sub(r"\bpi\b(?!\s*\()", "3.141592653589793", e, flags=re.I)
    e = re.sub(r"\bpi\s*\(\s*\)", "3.141592653589793", e, flags=re.I)
    e = re.sub(r"\b([A-Za-z]+)\s*\(",
               lambda m: (_FUNCS.get(m.group(1).lower(), m.group(1)) + "("),
               e)
    e = re.sub(r"\bresult\s*:=\s*", "", e, flags=re.I)
    return e.strip().rstrip(";").strip()


def _split_args(text, start):
    """Arguments of the call whose "(" is at text[start]; returns (args,
    end index after ")")."""
    depth, args, cur = 0, [], ""
    for i in range(start, len(text)):
        ch = text[i]
        if ch == "(":
            depth += 1
            if depth == 1:
                continue
        elif ch == ")":
            depth -= 1
            if depth == 0:
                args.append(cur)
                return args, i + 1
        elif ch == "," and depth == 1:
            args.append(cur)
            cur = ""
            continue
        cur += ch
    raise ValueError("a bracket isn't closed")


def _rounds(expr):
    """RoundUp(x, digits) / RoundDown(x, digits), as in Excel ->
    roundup(x, step) / floor."""
    out, i = "", 0
    pat = re.compile(r"\b(roundup|rounddown)\s*\(", re.I)
    while True:
        m = pat.search(expr, i)
        if not m:
            return out + expr[i:]
        out += expr[i:m.start()]
        args, end = _split_args(expr, m.end() - 1)
        x = _rounds(args[0].strip())
        digits = _num(args[1]) if len(args) > 1 else 0
        step = 10 ** -int(digits or 0)
        if m.group(1).lower() == "roundup":
            out += f"roundup({x}, {step:g})"
        else:
            out += f"(floor(({x})/{step:g})*{step:g})"
        i = end


def _whole(expr):
    """True when expr needs no brackets around it: a name, a number, or
    one call or bracket that spans all of it."""
    e = expr.strip()
    if re.fullmatch(r"[\w.]+", e):
        return True
    m = re.match(r"\w*\(", e)
    if not m:
        return False
    try:
        _args, end = _split_args(e, m.end() - 1)
    except ValueError:
        return False
    return end == len(e)


def _wrap(expr):
    return expr if _whole(expr) else f"({expr})"


def _tidy(expr):
    """Brackets the translation added that aren't needed."""
    e = expr
    while True:
        n = re.sub(r"(?<![\w)])\(([\w.]+)\)", r"\1", e)
        n = re.sub(r"\(\(([^()]*)\)\)", r"(\1)", n)
        if n == e:
            return e
        e = n


def translate(formula, ctx, prop_name="Qty"):
    """the template program formula -> QuantiSheet formula. Raises ValueError with
    the reason when it can't."""
    text = str(formula or "").strip()
    if text.startswith("="):
        text = text[1:].strip()
    if not text:
        return "0"
    if _num(text) is not None and re.fullmatch(r"[\s\d.,$-]+", text):
        return f"{_num(text):g}"
    # references first (they hold spaces and backslashes)
    def sub(m):
        return _wrap(_ref(m.group(1), prop_name, ctx))
    body = re.sub(r"\[([^\[\]]*)\]", sub, text)
    if _IF.match(body):
        return _tidy(translate_tail(body))
    if re.search(r"\b(if|then|begin|end)\b", body, re.I):
        raise ValueError("a script (If/Begin/End) that isn't a simple "
                         "If ... then ... else")
    return _tidy(_ops(body))


def translate_tail(text):
    """An If ... then ... else, chained Ifs in its Else included (already
    free of [...] references)."""
    m = _IF.match(text)
    if not m:
        return _wrap(_ops(text))
    return (f"{_wrap(_ops(m.group('a')))} if {_wrap(_ops(m.group('cond')))} "
            f"else {translate_tail(m.group('b'))}")


def _check(expr, names):
    from . import assemblies
    assemblies.evaluate(expr, names)


# ---- building assemblies ------------------------------------------------------

def _measure_of(node):
    return TAKEOFF.get(node.cls.lower())


def _part_nodes(node):
    """Parts under an item, through Assembly and folder-like groups (not
    into nested takeoff items, which are assemblies of their own)."""
    out = []
    for c in node.children:
        k = c.kind
        if k == "part":
            out.append(c)
            out.extend(p for p in _part_nodes(c))
        elif k in ("assembly", "folder"):
            out.extend(_part_nodes(c))
    return out


def _guess_measure(node):
    text = " ".join(" ".join(p.props.values()) for p in _part_nodes(node))
    low = text.lower()
    if re.search(r"\[\.\.\\?(area|wall area)\]", low):
        return "area" if "wall area" not in low else "length"
    if re.search(r"\[\.\.\\?(linear total|length|perimeter)\]", low):
        return "length"
    if re.search(r"\[\.\.\\?(volume)\]", low):
        return "volume"
    return "count"


_TOP = set()        # ids of the folder picked (not a trade)


def _trade(node, fallback):
    """The outermost folder the item is in, below the one picked."""
    n, top = node.parent, None
    while n is not None:
        if n.kind == "folder" and n.name and id(n) not in _TOP:
            top = n.name
        n = n.parent
    return top or fallback


def _assembly(node, measure, trade, rate, problems, guessed=False):
    from . import assemblies, csi
    from .assemblies import var_name
    a_props, inputs = {}, {}
    chain, n = [], node
    while n is not None:
        chain.append(n.props)
        n = n.parent
    for k, v in node.props.items():
        if k.lower() in _SKIP:
            continue
        num = _num(v)
        if num is not None and re.fullmatch(r"[\s\d.,$%-]+|[\s\d.,-]+\s*"
                                            r"(in|ft|%|\")?\s*", str(v)):
            a_props[k] = num
    parts, before = [], {}
    names = {k: 1.0 for k in ("length", "area", "perimeter", "count",
                              "volume", "segments", "cutouts",
                              "gross_area")}
    used = set()
    for pn in _part_nodes(node):
        pname = pn.name or "Part"
        base, i = pname, 2
        while pname.lower() in used:
            pname = f"{base} ({i})"
            i += 1
        used.add(pname.lower())
        anc, x = [], pn.parent
        while x is not None:
            anc.append(x.props)
            x = x.parent
        ctx = _Ctx(measure, anc, pn.props, dict(before), a_props, inputs)
        raw_qty = _get(pn.props, ("qty", "quantity")) or "[..]"
        part = {"name": pname, "fv": 2,
                "unit": str(_get(pn.props, _UNIT) or "ea")[:12]}
        try:
            q = translate(raw_qty, ctx)
            waste = _num(_get(pn.props, _WASTE))
            mult = _num(_get(pn.props, ("multiplier", "factor")))
            if mult not in (None, 1.0):
                q = f"{_wrap(q)}*{mult:g}"
            if waste:
                q = f"{_wrap(q)}*(1+{waste:g}/100)"
            chk = dict(names)
            chk.update({var_name(k): float(v) or 1.0
                        for k, v in a_props.items()})
            chk.update({v: 1.0 for v in before.values()})
            _check(q, chk)
            part["qty"] = q
        except (ValueError, assemblies.FormulaError) as e:
            part["qty"] = "0"
            part["ps_formula"] = str(raw_qty)
            problems.append(f"{node.name} > {pname}: {e}. Its Qty "
                            f"{raw_qty} is kept beside the part, and the "
                            "quantity is 0 until you fix it in Edit "
                            "Assembly.")
        cost = _num(_get(pn.props, _COST))
        part["cost"] = round(cost, 4) if cost is not None else 0.0
        hrs = _num(_get(pn.props, _LABOR_HRS))
        if hrs is None:
            lab = _num(_get(pn.props, _LABOR_COST))
            hrs = (lab / rate) if lab and rate else 0.0
            if lab:
                part["labor_from"] = f"${lab:g} per unit at ${rate:g}/hr"
        part["labor"] = round(hrs, 5)
        code = _get(pn.props, ("cost code", "csi", "csi code"))
        if code:
            part["code"] = csi.parse_code(code) or str(code)[:24]
        parts.append(part)
        before[pname.lower()] = _shown(pname)
    a = {"name": node.name, "measure": measure, "trade": trade,
         "props": a_props, "parts": parts, "source": "tmpl"}
    desc = _get(node.props, ("description",))
    notes = []
    if desc:
        notes.append(str(desc)[:200])
    if guessed:
        notes.append(f"Imported from a template program assembly: measured by "
                     f"{measure} (guessed from its formulas - change it in "
                     "Edit Assembly if that's wrong).")
    bad = [p["name"] for p in parts if "ps_formula" in p]
    if bad:
        notes.append("the template program formulas to fix: " + ", ".join(bad))
    if notes:
        a["notes"] = " ".join(notes)
    if inputs:
        a["inputs"] = inputs
    color = _color(_get(node.props, ("color",)))
    if color:
        a["color"] = color
    code = csi.classify(node.name + " " + trade)
    if code:
        a["csi"] = code
    return a


def _color(v):
    """Delphi TColor (0x00BBGGRR) -> [r, g, b] 0..1."""
    n = _num(v)
    if n is None or n < 0 or n >= 0x1000000:
        return None
    n = int(n)
    return [round((n & 0xFF) / 255, 3), round(((n >> 8) & 0xFF) / 255, 3),
            round(((n >> 16) & 0xFF) / 255, 3)]


def convert(files, labor_rate=None):
    """{dir: Data.xml bytes} -> {"assemblies": [...], "parts": [...],
    "problems": [...]}."""
    from . import assemblies
    rate = labor_rate or assemblies.DEFAULT_LABOR_RATE
    roots, problems = _tree(files)
    out_a, out_p = [], []
    names = set()

    def unique(name):
        base, i = name, 2
        while name.lower() in names:
            name = f"{base} ({i})"
            i += 1
        names.add(name.lower())
        return name

    def walk(node, under_item):
        k = node.kind
        if k == "takeoff":
            a = _assembly(node, _measure_of(node), _trade(node, "the template program"),
                          rate, problems)
            a["name"] = unique(a["name"])
            out_a.append(a)
            for c in node.children:          # nested takeoff items
                if c.kind == "takeoff":
                    walk(c, True)
            return
        if k == "assembly" and not under_item:
            m = _guess_measure(node)
            a = _assembly(node, m, _trade(node, "the template program"), rate,
                          problems, guessed=True)
            a["name"] = unique(a["name"])
            out_a.append(a)
            return
        if k == "part" and not under_item:
            trade = _trade(node, "the template program")
            tmp = _assembly(_Wrap(node), "count", trade, rate, problems)
            for p in tmp["parts"]:
                lp = dict(p)
                lp["needs"] = dict(tmp["props"])
                lp["measure"] = ""
                lp["trade"] = trade
                lp["from"] = "the template program"
                out_p.append(lp)
            return
        for c in node.children:
            walk(c, under_item)

    _TOP.clear()
    if len(roots) == 1 and roots[0].kind == "folder":
        _TOP.add(id(roots[0]))
    for r in roots:
        walk(r, False)
    _TOP.clear()
    if not out_a and not out_p and not problems:
        problems.append("No template takeoff items, assemblies or parts "
                        "were found. Pick the Templates folder (or a .zip "
                        "of it).")
    out_p = [p for p in out_p if p.get("name")]
    return {"assemblies": out_a, "parts": out_p, "problems": problems}


class _Wrap:
    """A lone part shown to _assembly as an item holding just that part."""

    def __init__(self, part):
        self.name = part.name
        self.props = {}
        self.parent = part.parent
        self.children = [part]
        self.cls = "Assembly"
        self.kind = "assembly"


def read(path, labor_rate=None):
    """Read takeoff templates from a folder, .zip or XML file."""
    return convert(read_files(path), labor_rate)


def import_to_library(path, labor_rate=None):
    """Read and save: assemblies to your library, loose parts to the Parts
    Library. Returns the convert() result."""
    from . import assemblies, parts_library
    got = read(path, labor_rate)
    if got["assemblies"]:
        assemblies.save_many_to_library(got["assemblies"])
    for p in got["parts"]:
        parts_library.save(p)
    return got
