"""Custom field forms (Dec 12): make your
own form - a pour log, a toolbox talk, an equipment check, a hot work
permit - fill it in on a PC or a phone, with numbers that work
themselves out, and print it as a PDF.

A form is written one field to a line, so it can be made and changed on
a phone as easily as on a PC:

    Pour location | text | required
    Trucks | number
    Yards per truck | number
    Total yards | calc | Trucks * Yards per truck
    Slump OK | yesno
    Weather | choice | Sunny, Cloudy, Rain, Snow
    ## Sign-off
    Superintendent | signature

Field types: text, long (several lines), number, calc (a formula of the
form's numbers: + - * / and brackets, field names as written), yesno
(Yes / No / N/A), choice (the options after the second |), check (a tick
box), date, signature (typed name, stamped with the date and time it was
signed). "required" after a field means it must be filled before the form
is submitted. A line starting with ## starts a section.

Templates and filled forms are kept in the data folder (in the browser,
its own storage). Nothing here makes a network call.
"""
import csv
import datetime as dt
import json
import os
import re
import uuid
from decimal import Decimal, InvalidOperation

from .estimating import _io

FILE = "field_forms.json"
KIND = "quantisheet-field-forms"
TYPES = ("text", "long", "number", "calc", "yesno", "choice", "check",
         "date", "signature")
YESNO = ("", "Yes", "No", "N/A")
MAX_FIELDS = 120

BUILT_IN = {
    "Concrete Pour Log": """Pour location | text | required
Pour date | date | required
Supplier | text
Mix design | text
## Trucks
Trucks | number | required
Yards per truck | number
Total yards | calc | Trucks * Yards per truck
Yards ordered | number
Over or under | calc | Total yards - Yards ordered
## Checks
Slump in range | yesno
Air temperature (F) | number
Cylinders taken | yesno
Weather | choice | Sunny, Cloudy, Rain, Snow, Wind
Notes | long
## Sign-off
Superintendent | signature | required""",
    "Toolbox Talk": """Topic | text | required
Date | date | required
Presented by | text | required
Crew | text
Attendees | number
Key points | long
Questions raised | long
Foreman | signature | required""",
    "Equipment Inspection": """Equipment | text | required
Unit number | text
Hour meter | number
Fluids checked | yesno
Tires or tracks OK | yesno
Lights and alarms work | yesno
Fire extinguisher | yesno
Defects found | long
Safe to operate | yesno | required
Operator | signature | required""",
    "Hot Work Permit": """Location | text | required
Work to be done | long | required
Start | date | required
Fire watch assigned | yesno | required
Extinguisher within 25 ft | yesno | required
Combustibles moved 35 ft or covered | yesno | required
Fire watch hours after work | number
Permit issued by | signature | required""",
}


class FormError(ValueError):
    pass


def default_path():
    return _io.data_file(FILE)


def blank():
    return {"kind": KIND, "version": 1, "next": 1, "templates": [],
            "forms": []}


def load(path=None):
    p = path or default_path()
    if not os.path.isfile(p):
        return blank()
    try:
        data = _io.read_json(p)
    except (OSError, ValueError):
        return blank()
    if not isinstance(data, dict) or data.get("kind") != KIND:
        return blank()
    base = blank()
    base.update({k: data[k] for k in base if k in data})
    return base


def save(store, path=None):
    return _io.write_json(path or default_path(), store)


# ---- the template text ---------------------------------------------------------

def _key(label, seen):
    k = re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")[:40] or "field"
    base, n = k, 2
    while k in seen:
        k = f"{base}_{n}"
        n += 1
    seen.add(k)
    return k


def parse(text):
    """The fields of a template written one to a line: [{key, label, type,
    options, required, formula, section}]. FormError says which line is
    wrong."""
    fields, seen_keys, labels = [], set(), {}
    section = ""
    for n, raw in enumerate(str(text or "").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#") and not line.startswith("##"):
            continue
        if line.startswith("##"):
            section = line.lstrip("#").strip()[:80]
            continue
        parts = [p.strip() for p in line.split("|")]
        label = parts[0][:80]
        if not label:
            raise FormError(f"Line {n}: name the field before the first |.")
        if label.lower() in labels:
            raise FormError(f"Line {n}: there is already a field called "
                            f"{label!r}.")
        kind = (parts[1].lower() if len(parts) > 1 and parts[1] else "text")
        if kind not in TYPES:
            raise FormError(f"Line {n}: {parts[1]!r} isn't a field type. Use "
                            + ", ".join(TYPES) + ".")
        rest = [p for p in parts[2:] if p]
        required = any(p.lower() == "required" for p in rest)
        rest = [p for p in rest if p.lower() != "required"]
        f = {"key": _key(label, seen_keys), "label": label, "type": kind,
             "options": [], "required": required, "formula": "",
             "section": section}
        if kind == "choice":
            if not rest:
                raise FormError(f"Line {n}: list the choices after the "
                                "second |, separated by commas.")
            f["options"] = [o.strip()[:60] for o in rest[0].split(",")
                            if o.strip()][:40]
        elif kind == "calc":
            if not rest:
                raise FormError(f"Line {n}: write the calculation after the "
                                "second |, e.g. Trucks * Yards per truck.")
            f["formula"] = rest[0][:400]
        labels[label.lower()] = f
        fields.append(f)
        if len(fields) > MAX_FIELDS:
            raise FormError(f"A form holds at most {MAX_FIELDS} fields.")
    if not fields:
        raise FormError("Write at least one field: a name, | and a type.")
    numbers = [f["label"] for f in fields if f["type"] in ("number", "calc")]
    for f in fields:
        if f["type"] == "calc":
            from . import formcalc
            others = [x for x in numbers if x != f["label"]]
            try:
                formcalc.sfn_tokens(f["formula"], others)
            except ValueError as e:
                raise FormError(f"{f['label']}: {e}")
    _order(fields)
    return fields


def _order(fields):
    """Calculations that use each other: worked out in order; a loop is
    refused."""
    from . import formcalc
    calcs = {f["label"]: f for f in fields if f["type"] == "calc"}
    names = [f["label"] for f in fields if f["type"] in ("number", "calc")]
    deps = {k: {v for t, v in formcalc.sfn_tokens(f["formula"], names)
                if t == "field" and v in calcs}
            for k, f in calcs.items()}
    done, order = set(), []

    def visit(k, path):
        if k in done:
            return
        if k in path:
            raise FormError(f"{k} works itself out from itself (through "
                            + " > ".join(path) + ").")
        for d in deps[k]:
            visit(d, path + [k])
        done.add(k)
        order.append(k)
    for k in calcs:
        visit(k, [])
    return order


def text_of(fields):
    """The template text back from its fields."""
    out, section = [], ""
    for f in fields:
        if f["section"] != section:
            section = f["section"]
            if section:
                out.append("## " + section)
        bits = [f["label"], f["type"]]
        if f["type"] == "choice":
            bits.append(", ".join(f["options"]))
        if f["type"] == "calc":
            bits.append(f["formula"])
        if f["required"]:
            bits.append("required")
        out.append(" | ".join(bits))
    return "\n".join(out)


# ---- templates -------------------------------------------------------------------

def add_template(store, name, text):
    name = " ".join(str(name or "").split())[:80]
    if not name:
        raise FormError("Name the form.")
    if any(t["name"].lower() == name.lower() for t in store["templates"]):
        raise FormError(f"There is already a form called {name!r}.")
    t = {"id": uuid.uuid4().hex[:10], "name": name, "fields": parse(text),
         "made": dt.date.today().isoformat()}
    store["templates"].append(t)
    return t


def update_template(store, tid, text, name=None):
    t = template(store, tid)
    t["fields"] = parse(text)
    if name:
        t["name"] = " ".join(str(name).split())[:80]
    return t


def template(store, tid):
    t = next((t for t in store["templates"] if t["id"] == tid), None)
    if t is None:
        raise FormError("That form template isn't on file.")
    return t


def add_built_ins(store):
    """The ready-made forms not added yet; returns how many."""
    have = {t["name"].lower() for t in store["templates"]}
    n = 0
    for name, text in BUILT_IN.items():
        if name.lower() not in have:
            add_template(store, name, text)
            n += 1
    return n


# ---- values and calculations -----------------------------------------------------

def _num(v):
    try:
        d = Decimal(str(v).replace(",", "").replace("$", "").strip())
    except (InvalidOperation, ValueError):
        return None
    return d if d.is_finite() else None


def _eval(tokens, val):
    """+ - * / and brackets over Decimals (shunting-yard). None when a
    value is missing or there's a division by zero."""
    out, ops = [], []
    prec = {"+": 1, "-": 1, "*": 2, "/": 2, "neg": 3}
    prev = None
    for kind, v in tokens:
        if kind in ("num", "field"):
            x = Decimal(v) if kind == "num" else val(v)
            if x is None:
                return None
            out.append(x)
        elif v == "(":
            ops.append(v)
        elif v == ")":
            while ops and ops[-1] != "(":
                out.append(ops.pop())
            ops.pop()
        else:
            op = "neg" if v == "-" and (prev is None or prev[0] == "op" and
                                        prev[1] != ")") else v
            while ops and ops[-1] != "(" and prec[ops[-1]] >= prec[op] and \
                    op != "neg":
                out.append(ops.pop())
            ops.append(op)
        prev = (kind, v)
    while ops:
        out.append(ops.pop())
    st = []
    for x in out:
        if isinstance(x, Decimal):
            st.append(x)
        elif x == "neg":
            st.append(-st.pop())
        else:
            b, a = st.pop(), st.pop()
            if x == "/" and b == 0:
                return None
            st.append({"+": a + b, "-": a - b, "*": a * b,
                       "/": a / b if x == "/" else 0}[x])
    return st[0] if st else None


def calculate(fields, values):
    """values with every calc field worked out (as text, or "" when a
    number it needs is blank)."""
    from . import formcalc
    vals = dict(values)
    by_label = {f["label"]: f for f in fields}
    names = [f["label"] for f in fields if f["type"] in ("number", "calc")]

    def val(label):
        return _num(vals.get(by_label[label]["key"], ""))
    for label in _order(fields):
        f = by_label[label]
        got = _eval(formcalc.sfn_tokens(f["formula"], names), val)
        vals[f["key"]] = "" if got is None else _fmt(got)
    return vals


def _fmt(d):
    q = d.quantize(Decimal("0.01"))
    s = format(q, "f")
    return s.rstrip("0").rstrip(".") if "." in s else s


def check(fields, values):
    """What is missing or wrong, as [text]."""
    out = []
    for f in fields:
        v = str(values.get(f["key"], "") or "").strip()
        if f["type"] == "number" and v and _num(v) is None:
            out.append(f"{f['label']}: {v!r} isn't a number.")
        if f["type"] == "date" and v:
            try:
                dt.date.fromisoformat(v)
            except ValueError:
                out.append(f"{f['label']}: type the date as YYYY-MM-DD.")
        if f["required"] and f["type"] != "calc" and (
                not v or (f["type"] == "check" and v != "Yes")):
            out.append(f"{f['label']} is required.")
    return out


# ---- filled forms ----------------------------------------------------------------

def new_form(store, tid, values, by="", submit=False, now=None):
    t = template(store, tid)
    vals = _clean_values(t["fields"], values)
    vals = calculate(t["fields"], vals)
    if submit:
        bad = check(t["fields"], vals)
        if bad:
            raise FormError("Not submitted: " + " ".join(bad))
    n = int(store.get("next") or 1)
    store["next"] = n + 1
    now = now or dt.datetime.now()
    _stamp_signatures(t["fields"], vals, {}, now)
    f = {"id": uuid.uuid4().hex[:10], "number": f"CF-{n:04d}",
         "template_id": tid, "template": t["name"], "values": vals,
         "by": " ".join(str(by or "").split())[:80],
         "made": now.isoformat(timespec="minutes"),
         "status": "Submitted" if submit else "Draft",
         "signed": vals.pop("_signed", {})}
    store["forms"].append(f)
    return f


def update_form(store, fid, values, submit=False, now=None):
    f = form(store, fid)
    if f["status"] == "Submitted":
        raise FormError(f"{f['number']} was submitted and can't be changed.")
    t = template(store, f["template_id"])
    vals = calculate(t["fields"], _clean_values(t["fields"], values))
    if submit:
        bad = check(t["fields"], vals)
        if bad:
            raise FormError("Not submitted: " + " ".join(bad))
        f["status"] = "Submitted"
    _stamp_signatures(t["fields"], vals, f.get("values", {}),
                      now or dt.datetime.now())
    f["signed"] = dict(f.get("signed") or {}, **vals.pop("_signed", {}))
    f["values"] = vals
    return f


def _stamp_signatures(fields, vals, old, now):
    signed = {}
    for fl in fields:
        if fl["type"] == "signature" and vals.get(fl["key"]) and \
                vals.get(fl["key"]) != old.get(fl["key"]):
            signed[fl["key"]] = now.isoformat(timespec="minutes")
    vals["_signed"] = signed


def _clean_values(fields, values):
    out = {}
    for f in fields:
        v = values.get(f["key"], values.get(f["label"], ""))
        if f["type"] == "check":
            v = "Yes" if v in (True, "Yes", "yes", "1", 1, "on") else ""
        elif f["type"] == "yesno":
            v = v if v in YESNO else ""
        elif f["type"] == "choice":
            v = v if v in f["options"] else ""
        else:
            v = str(v if v is not None else "")[:4000 if f["type"] == "long"
                                               else 300]
        out[f["key"]] = v
    return out


def form(store, fid):
    f = next((f for f in store["forms"] if f["id"] == fid), None)
    if f is None:
        raise FormError("That form isn't on file.")
    return f


def forms_of(store, tid=None):
    return [f for f in reversed(store["forms"])
            if tid is None or f["template_id"] == tid]


def export_csv(store, tid, path):
    """Every filled copy of one form as a spreadsheet row."""
    t = template(store, tid)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["Number", "Status", "Made", "By"] +
                   [f["label"] for f in t["fields"]])
        for f in forms_of(store, tid):
            row = [f["number"], f["status"], f["made"], f["by"]] + \
                [f["values"].get(x["key"], "") for x in t["fields"]]
            w.writerow(["'" + c if str(c)[:1] in "=+-@" else c for c in row])
    return path


def pdf(store, fid, path, comp=None):
    """The filled form as a PDF: each section, each field and its answer,
    signatures with the time they were signed."""
    from .service.pdfdoc import LEFT, RIGHT, Sheet
    f = form(store, fid)
    t = template(store, f["template_id"])
    sheet = Sheet(t["name"], comp, subtitle=f"{f['number']}  {f['status']}")
    sheet.text(LEFT, sheet.y + 10, f"Made {f['made'].replace('T', ' ')}"
               + (f" by {f['by']}" if f["by"] else ""), 8)
    sheet.y += 18
    section, n = None, 0
    for fl in t["fields"]:
        if fl["section"] != section:
            section = fl["section"]
            n += 1
            sheet.section(f"{n:02d}", section or "Form")
            sheet.y += 6
        v = str(f["values"].get(fl["key"], "") or "")
        if fl["type"] == "check":
            v = "Yes" if v else "No"
        if fl["type"] == "signature" and v:
            at = (f.get("signed") or {}).get(fl["key"], "")
            v = f"{v}  (signed {at.replace('T', ' ')})" if at else v
        lines = _wrap(v or "-", 70 if fl["type"] == "long" else 60)
        sheet.need(14 * len(lines) + 6)
        sheet.label(LEFT, sheet.y + 8, fl["label"] +
                    (" *" if fl["required"] else ""), 8)
        for i, ln in enumerate(lines):
            sheet.text(LEFT + 200, sheet.y + 8 + i * 12, ln, 9,
                       bold=fl["type"] == "calc")
        sheet.y += 12 * len(lines) + 6
        sheet.page.draw_line((LEFT, sheet.y), (RIGHT, sheet.y),
                             color=(0.88, 0.88, 0.86), width=0.4)
        sheet.y += 4
    return sheet.save(path)


def _wrap(text, width):
    out = []
    for para in str(text).splitlines() or [""]:
        words, line = para.split(), ""
        for w in words:
            if len(line) + len(w) + 1 > width and line:
                out.append(line)
                line = w
            else:
                line = (line + " " + w).strip()
        out.append(line)
    return out or [""]


def to_json(store):
    return json.dumps(store, indent=1)
