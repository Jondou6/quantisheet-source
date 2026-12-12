"""Form calculations and number formats, like other PDF readers (Nov 17,
Jon: forms should fill in their own totals).

A fillable form often works out its own totals - a line total from its
labor, material and equipment, a subtotal, overhead, profit, the new
contract sum - with small scripts in the form, and shows amounts as
$1,234.00. Those run in MuPDF's own form-script engine, which can only
read and set the form's fields and format their values: it has no files,
no network, no way to start a program. It is switched on for a document
only when a person fills a field (never on open), so nothing in a file
runs until someone types in it. Open actions, launch actions and links
are never run (activecontent.py).

    fill(page, name, value) -> True / False / None
        True filled; False the field turned the value down (a number
        field given letters); None no such field on the page
"""
import logging

log = logging.getLogger(__name__)


def _mu():
    import pymupdf
    return pymupdf, pymupdf.mupdf


def enable(doc):
    """Switch form scripts on for `doc` (once). True when they run."""
    if getattr(doc, "_qs_form_js", None) is not None:
        return doc._qs_form_js
    ok = False
    try:
        pymupdf, mu = _mu()
        pdoc = pymupdf._as_pdf_document(doc)
        mu.pdf_enable_js(pdoc)
        ok = bool(mu.pdf_js_supported(pdoc))
    except Exception:                                     # noqa: BLE001
        log.info("form scripts not available", exc_info=True)
    try:
        doc._qs_form_js = ok
    except Exception:                                     # noqa: BLE001
        pass
    return ok


def has_scripts(doc):
    """True when the form has calculation or format scripts."""
    try:
        for page in doc:
            for w in page.widgets() or []:
                if w.script_calc or w.script_format:
                    return True
    except Exception:                                     # noqa: BLE001
        pass
    return False


def _refresh(doc, also=None):
    """Redraw every field whose value a calculation changed (and every
    formatted one, and the one just filled), read afresh, so the page
    shows what the form worked out."""
    for page in doc:
        for w in page.widgets() or []:
            if w.script_calc or w.script_format or w.field_name == also:
                try:
                    # MuPDF's own drawing runs the field's format script
                    # ($1,234.00); PyMuPDF's would show the bare number
                    _, mu = _mu()
                    mu.pdf_dirty_annot(w._annot)
                    mu.pdf_update_annot(w._annot)
                except Exception:                         # noqa: BLE001
                    log.debug("field redraw", exc_info=True)
                    try:
                        w.update()
                    except Exception:                     # noqa: BLE001
                        pass


def fill(page, name, value):
    import fitz
    doc = page.parent
    for w in page.widgets() or []:
        if w.field_name != name:
            continue
        js = enable(doc) if has_scripts(doc) else False
        ft = w.field_type
        if ft == fitz.PDF_WIDGET_TYPE_TEXT and js:
            pymupdf, mu = _mu()
            text = "" if value is None else str(value)
            try:
                ok = mu.pdf_set_text_field_value(w._annot, text)
            except Exception:                             # noqa: BLE001
                log.info("scripted fill failed; plain fill", exc_info=True)
                ok = None
            if ok == 0:
                return False                    # the keystroke check said no
            if ok is None:
                _plain(page, w, value)
        else:
            _plain(page, w, value)
        if js:
            # work the totals out now, before any field is redrawn (a
            # redraw with the old value would write it back)
            try:
                pymupdf, mu = _mu()
                mu.pdf_calculate_form(pymupdf._as_pdf_document(doc))
            except Exception:                             # noqa: BLE001
                log.info("form calculation", exc_info=True)
        if js:
            _refresh(doc, also=name)
            # the fields now carry their own (formatted) drawing: readers,
            # this one included, show it as it is instead of drawing the
            # bare numbers again when the file is opened
            try:
                cat = doc.pdf_catalog()
                if doc.xref_get_key(cat, "AcroForm/NeedAppearances")[1] \
                        == "true":
                    doc.xref_set_key(cat, "AcroForm/NeedAppearances",
                                     "false")
            except Exception:                             # noqa: BLE001
                pass
        else:
            try:
                w.update()
            except Exception:                             # noqa: BLE001
                pass
        return True
    return None


def _plain(page, w, v):
    import fitz
    if w.field_type in (fitz.PDF_WIDGET_TYPE_CHECKBOX,
                        fitz.PDF_WIDGET_TYPE_RADIOBUTTON):
        w.field_value = w.on_state() if v else "Off"
    else:
        w.field_value = "" if v is None else str(v)
        if w.field_value == "":
            # PyMuPDF skips empty values, so clear /V ourselves
            page.parent.xref_set_key(w.xref, "V", "()")
    w.update()


# ---- making a calculated field (Dec 11, the Acrobat gaps) -------------------
#
# Acrobat's field properties have a Format tab (Number, Currency, Percent)
# and a Calculate tab ("Value is the sum / product / average / minimum /
# maximum of these fields", or a "simplified field notation" such as
# Labor + Material * 1.1). The scripts Acrobat writes for those are the
# ones written here, so the form calculates the same way in Acrobat, in
# other PDF readers, in QuantiSheet on the desktop (MuPDF's engine) and on
# the web (web_app/web-formcalc.js, which works these same scripts out
# without running any script).
#
# Nothing here takes a script from anyone: setup() gets an operation, a
# list of field names that must exist, an expression made only of those
# names, numbers, + - * / and brackets, or a format kind, and writes the
# script itself. So a live collaboration peer's op can't put its own
# JavaScript into the PDF.

import json as _json
import re as _re

OPS = {"SUM": "Sum (+)", "PRD": "Product (x)", "AVG": "Average",
       "MIN": "Minimum", "MAX": "Maximum"}
FORMATS = {"none": "None", "number": "Number", "currency": "Currency",
           "percent": "Percent"}
_SIMPLE = _re.compile(
    r'AFSimple_Calculate\(\s*["\'](SUM|PRD|AVG|MIN|MAX)["\']\s*,\s*'
    r'(?:new\s+Array\s*\((.*?)\)|\[(.*?)\])\s*\)', _re.S)
_SFN = _re.compile(r"/\*\*\s*BVCALC\s+(.*?)\s+EVCALC\s*\*\*/", _re.S)
_NUMFMT = _re.compile(
    r'AFNumber_Format\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,'
    r'\s*["\'](.*?)["\']\s*,\s*(true|false)\s*\)', _re.S)
_PCTFMT = _re.compile(r'AFPercent_Format\(\s*(\d+)\s*,\s*(\d+)', _re.S)


def _strings(text):
    """The quoted strings in a script's argument list, in order."""
    out = []
    for dq, sq in _re.findall(r'"((?:[^"\\]|\\.)*)"|\'((?:[^\'\\]|\\.)*)\'',
                              text or ""):
        raw = dq if dq or not sq else sq
        out.append(_re.sub(r"\\(.)", r"\1", raw))
    return out


def text_fields(doc):
    """The form's text fields' names, in page order, each once."""
    import fitz
    out = []
    for page in doc:
        for w in page.widgets() or []:
            if w.field_type == fitz.PDF_WIDGET_TYPE_TEXT and \
                    w.field_name and w.field_name not in out:
                out.append(w.field_name)
    return out


def parse_calc(js):
    """What a field's calculate script does: {"op": "SUM".., "fields"},
    {"op": "SFN", "expr"}, {"op": "CUSTOM"} (a script of its own), or
    None (no calculation)."""
    js = (js or "").strip()
    if not js:
        return None
    m = _SFN.search(js)
    if m:
        return {"op": "SFN", "expr": m.group(1).strip()}
    m = _SIMPLE.search(js)
    if m:
        return {"op": m.group(1), "fields": _strings(m.group(2) or
                                                     m.group(3))}
    return {"op": "CUSTOM"}


def parse_format(js):
    """{"kind": "currency"/"number"/"percent"/"custom"/"none",
    "decimals", "symbol"} from a field's format script."""
    js = (js or "").strip()
    if not js:
        return {"kind": "none", "decimals": 2, "symbol": ""}
    m = _NUMFMT.search(js)
    if m:
        sym = m.group(5)
        return {"kind": "currency" if sym.strip() else "number",
                "decimals": int(m.group(1)), "symbol": sym}
    m = _PCTFMT.search(js)
    if m:
        return {"kind": "percent", "decimals": int(m.group(1)),
                "symbol": ""}
    return {"kind": "custom", "decimals": 2, "symbol": ""}


def describe(doc, name):
    """{"calc": parse_calc, "format": parse_format} for field `name`, or
    None when there is no such text field."""
    for page in doc:
        for w in page.widgets() or []:
            if w.field_name == name:
                return {"calc": parse_calc(w.script_calc),
                        "format": parse_format(w.script_format)}
    return None


def sfn_tokens(expr, names):
    """The pieces of a simplified field notation: ("field", name),
    ("num", "1.1") and ("op", "+") ... Field names are matched longest
    first, so "Labor Total" wins over "Labor"; a name with spaces may
    also be written with backslashes before them (Labor\\ Total), as in
    Acrobat. ValueError says what is wrong."""
    expr = (expr or "").strip()
    if not expr:
        raise ValueError("Type a calculation, such as Labor + Material.")
    if len(expr) > 2000:
        raise ValueError("That calculation is too long.")
    by_len = sorted(names, key=len, reverse=True)
    out, i = [], 0
    while i < len(expr):
        ch = expr[i]
        if ch.isspace():
            i += 1
            continue
        if ch in "+-*/()":
            out.append(("op", ch))
            i += 1
            continue
        m = _re.match(r"\d+(?:\.\d*)?|\.\d+", expr[i:])
        if m and not any(expr.startswith(n, i) for n in by_len
                         if n[:1].isdigit()):
            out.append(("num", m.group(0)))
            i += len(m.group(0))
            continue
        rest = expr[i:].replace("\\ ", " ")
        hit = next((n for n in by_len if rest.startswith(n) and (
            len(rest) == len(n) or not (rest[len(n)].isalnum() or
                                        rest[len(n)] in "_."))), None)
        if hit is None:
            word = _re.match(r"[^\s+\-*/()]+", expr[i:])
            raise ValueError(f'"{word.group(0) if word else ch}" is not a '
                             "field on this form.")
        out.append(("field", hit))
        # step over the name as typed (with any backslashes)
        typed, k = 0, i
        while typed < len(hit):
            if expr[k] == "\\" and k + 1 < len(expr) and expr[k + 1] == " ":
                k += 1
            k += 1
            typed += 1
        i = k
    # the shape: operand (op operand)*, brackets balanced
    depth, want = 0, "operand"
    for kind, v in out:
        if want == "operand":
            if kind == "op" and v == "(":
                depth += 1
            elif kind == "op" and v == "-":
                pass                                  # a minus sign
            elif kind in ("field", "num"):
                want = "op"
            else:
                raise ValueError(f'"{v}" is in the wrong place.')
        else:
            if kind == "op" and v == ")":
                depth -= 1
                if depth < 0:
                    raise ValueError("There is a ) without its (.")
            elif kind == "op" and v in "+-*/":
                want = "operand"
            else:
                raise ValueError(f'Put + - * or / before "{v}".')
    if want == "operand":
        raise ValueError("The calculation ends with an operator.")
    if depth:
        raise ValueError("A ( is not closed.")
    return out


def sfn_script(expr, names):
    """Acrobat's script for a simplified field notation."""
    parts = []
    for kind, v in sfn_tokens(expr, names):
        if kind == "field":
            parts.append("AFMakeNumber(this.getField(" + _json.dumps(v) +
                         ").value)")
        else:
            parts.append(v)
    shown = expr.strip().replace("*/", "* /")
    return f"/** BVCALC {shown} EVCALC **/ event.value = {''.join(parts)};"


def calc_script(op, fields):
    return ("AFSimple_Calculate(" + _json.dumps(op) + ", new Array(" +
            ", ".join(_json.dumps(f) for f in fields) + "));")


def format_scripts(kind, decimals=2, symbol="$"):
    """(format, keystroke) scripts, or ("", "") for none."""
    d = max(0, min(10, int(decimals)))
    if kind in ("number", "currency"):
        sym = _json.dumps((symbol or "$")[:4] if kind == "currency" else "")
        args = f"{d}, 0, 0, 0, {sym}, true"
        return f"AFNumber_Format({args});", f"AFNumber_Keystroke({args});"
    if kind == "percent":
        return f"AFPercent_Format({d}, 0);", f"AFPercent_Keystroke({d}, 0);"
    return "", ""


def setup(doc, name, calc=None, fmt=None):
    """Give text field `name` a calculation and / or a number format.

    calc: None (leave), {"op": "NONE"}, {"op": "SUM".., "fields": [...]}
          or {"op": "SFN", "expr": "Labor + Material * 1.1"}
    fmt:  None (leave) or {"kind": "none"/"number"/"currency"/"percent",
          "decimals": 2, "symbol": "$"}
    Returns True when the field was changed; ValueError says what's wrong
    (no such field, a field that isn't on the form, a bad expression, a
    field that adds itself up)."""
    import fitz
    names = text_fields(doc)
    if name not in names:
        raise ValueError(f'There is no text field named "{name}".')
    calc_js = None
    if calc is not None:
        op = str(calc.get("op") or "NONE").upper()
        if op == "NONE":
            calc_js = ""
        elif op in OPS:
            fields = [str(f) for f in calc.get("fields") or []]
            if not fields:
                raise ValueError("Pick the fields to work it out from.")
            bad = [f for f in fields if f not in names]
            if bad:
                raise ValueError(f'"{bad[0]}" is not a field on this form.')
            if name in fields:
                raise ValueError("A field can't use its own value.")
            calc_js = calc_script(op, fields)
        elif op == "SFN":
            toks = sfn_tokens(calc.get("expr"), names)
            if any(k == "field" and v == name for k, v in toks):
                raise ValueError("A field can't use its own value.")
            calc_js = sfn_script(calc.get("expr"), names)
        else:
            raise ValueError("Unknown calculation.")
    fmt_js = stroke_js = None
    if fmt is not None:
        kind = str(fmt.get("kind") or "none").lower()
        if kind not in FORMATS:
            raise ValueError("Unknown number format.")
        fmt_js, stroke_js = format_scripts(kind, fmt.get("decimals", 2),
                                           fmt.get("symbol", "$"))
    changed = False
    for page in doc:
        for w in page.widgets() or []:
            if w.field_name != name or \
                    w.field_type != fitz.PDF_WIDGET_TYPE_TEXT:
                continue
            if calc_js is not None:
                w.script_calc = calc_js or None
                if calc_js:
                    w.field_flags |= fitz.PDF_FIELD_IS_READ_ONLY
                else:
                    w.field_flags &= ~fitz.PDF_FIELD_IS_READ_ONLY
            if fmt_js is not None:
                w.script_format = fmt_js or None
                w.script_stroke = stroke_js or None
            w.update()
            changed = True
    if changed:
        _order(doc)
        recalculate(doc)
    return changed


def _calc_fields(doc):
    """{name: xref} of every field with a calculation."""
    out = {}
    for page in doc:
        for w in page.widgets() or []:
            if w.script_calc and w.field_name not in out:
                out[w.field_name] = w.xref
    return out


def _order(doc):
    """The form's calculation order (/CO): a field after the fields it
    uses, so a subtotal is worked out before the total that adds it."""
    calcs = _calc_fields(doc)
    uses = {}
    for page in doc:
        for w in page.widgets() or []:
            if w.field_name in calcs and w.field_name not in uses:
                c = parse_calc(w.script_calc) or {}
                if c.get("op") == "SFN":
                    try:
                        names = text_fields(doc)
                        uses[w.field_name] = [v for k, v in sfn_tokens(
                            c["expr"], names) if k == "field"]
                    except ValueError:
                        uses[w.field_name] = []
                else:
                    uses[w.field_name] = c.get("fields") or []
    done, seen = [], set()

    def visit(n, path=()):
        if n in seen or n in path:
            return
        for u in uses.get(n, []):
            if u in calcs:
                visit(u, path + (n,))
        seen.add(n)
        done.append(n)
    for n in calcs:
        visit(n)
    cat = doc.pdf_catalog()
    form = doc.xref_get_key(cat, "AcroForm")
    refs = " ".join(f"{calcs[n]} 0 R" for n in done)
    if form[0] == "xref":
        fx = int(form[1].split()[0])
        doc.xref_set_key(fx, "CO", f"[{refs}]" if refs else "null")
    elif form[0] == "dict":
        doc.xref_set_key(cat, "AcroForm/CO", f"[{refs}]" if refs else "null")


def recalculate(doc):
    """Work every calculated field out now and redraw it."""
    if not has_scripts(doc) or not enable(doc):
        return False
    try:
        pymupdf, mu = _mu()
        mu.pdf_calculate_form(pymupdf._as_pdf_document(doc))
    except Exception:                                     # noqa: BLE001
        log.info("form calculation", exc_info=True)
        return False
    _refresh(doc)
    return True
