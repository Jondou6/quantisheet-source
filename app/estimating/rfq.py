"""Supplier Quote Requests (gap 27, Dec 29): the job's materials grouped
into packages by what each kind of supplier sells (electrical, plumbing,
lumber, drywall, steel...), each package matched to the suppliers that sell
it, with a warning when a package has fewer than three, and a quote request
for each package - a PDF to read, an Excel price sheet to fill in, and an
email draft per supplier - made as files for you to send.

Nothing is ever sent from here. The email drafts are .eml files marked
unsent (X-Unsent: 1), so Outlook, Apple Mail or Thunderbird opens each as a
draft with the request attached, for you to check and send yourself. You
then mark each request Sent, and Quoted with the supplier's price, so the
window shows who has answered and the low quote of each package.

The items:
  * the material of the estimate (materials.collect: added lines'
    material, takeoff groups priced as Material, assembly parts, civil
    materials), with what Buy Quantities says to order ("31 sheets",
    "12 x 20 ft sticks") beside each, and
  * named takeoff not priced yet (no unit cost, cost type Material or
    none) - asking suppliers is how it gets a price.

Each item goes to a package by its CSI code (division 26 Electrical...),
else by words in its name ("EMT", "PEX", "GWB", "2x4"); you can move any
item to another package or to "Not in a request". Kept in the PDF
(quantisheet_rfq.json): the suppliers, the moves, the request details and
each request's status. The suppliers are also remembered on this computer
for the next job. No Qt here.
"""
import datetime
import io
import json
import logging
import re
import uuid
import zipfile
from decimal import Decimal, InvalidOperation

from .. import embfiles
from . import _io
from ..dmoney import c2 as _c2

log = logging.getLogger(__name__)

FILE = "quantisheet_rfq.json"
SETTING = "rfq_suppliers"
MIN_SUPPLIERS = 3
LEAVE_OUT = "Not in a request"
OTHER = "Other materials"
STATUSES = ("Prepared", "Sent", "Quoted", "No bid")

# (package, CSI divisions / sections, words) - the first match wins, the
# section prefixes before the divisions
PACKAGES = (
    ("Concrete and rebar", ("03",),
     r"\b(concrete|ready-?mix|rebar|reinforcing|#\d+ bar|wire mesh|"
     r"welded wire|wwf|wwr|form ?work|forms|chair|anchor bolt|"
     r"slab|footing|vapor barrier)\b"),
    ("Electrical", ("26", "27", "28"),
     r"\b(emt|imc|rmc|conduit|wire|thhn|thwn|xhhw|mc cable|romex|nm-b|"
     r"receptacle|switch(?:es)?|breaker|panelboard|panel|luminaire|"
     r"fixture type|light fixture|j-?box|junction box|disconnect|"
     r"transformer|lighting|led|ground rod|cable tray|strut|unistrut|"
     r"device|outlet)\b"),
    ("Plumbing", ("22",),
     r"\b(pex|cpvc|pvc dwv|dwv|abs|copper pipe|copper tube|type l|type k|"
     r"cast iron|no-hub|water heater|lavatory|water closet|urinal|"
     r"faucet|cleanout|floor drain|p-trap|plumbing|sanitary|vent pipe|"
     r"domestic water|backflow|hose bibb?)\b"),
    ("HVAC", ("23",),
     r"\b(duct|ductwork|diffuser|register|grille|damper|vav|rtu|"
     r"air handler|ahu|condenser|furnace|mini-?split|refrigerant|"
     r"line set|flex duct|exhaust fan|hvac)\b"),
    ("Fire protection", ("21",),
     r"\b(sprinkler|fire sprinkler|standpipe|fire pump)\b"),
    ("Masonry", ("04",),
     r"\b(cmu|block|brick|mortar|masonry|stone veneer|lintel)\b"),
    ("Drywall and ceilings", ("0921", "0922", "0929", "0951", "0953"),
     r"\b(gwb|gyp|gypsum|drywall|sheetrock|metal stud|track|"
     r"furring|hat channel|joint compound|mud|tape|corner bead|"
     r"act|acoustical|ceiling tile|ceiling grid|suspended ceiling|"
     r"fire ?rated board|type x|cement board)\b"),
    ("Flooring and tile", ("0930", "0960", "0962", "0964", "0965", "0966",
                           "0968"),
     r"\b(tile|carpet|lvt|lvp|vct|vinyl plank|vinyl tile|sheet vinyl|"
     r"laminate floor|hardwood|flooring|"
     r"grout|thinset|rubber base|cove base|epoxy floor)\b"),
    ("Lumber and framing", ("06",),
     r"\b([1-6]x(?:[2-9]|1[0-2])|stud|lumber|plywood|osb|sheathing|joist|rafter|truss|"
     r"lvl|glulam|blocking|header|sill plate|top plate|framing|"
     r"subfloor|trim|casing|baseboard|millwork|cabinet)\b"),
    ("Structural steel", ("05",),
     r"\b(steel|angle|channel|w\d+x\d+|hss|tube steel|beam|plate|"
     r"joist girder|metal deck|embed|handrail|railing)\b"),
    ("Roofing and insulation", ("07",),
     r"\b(shingle|roofing|tpo|epdm|membrane|underlayment|felt|flashing|"
     r"gutter|downspout|insulation|batt|rigid insulation|xps|eps|"
     r"polyiso|spray foam|house wrap|weather barrier|sealant|caulk|"
     r"siding|soffit|fascia)\b"),
    ("Doors, windows and hardware", ("08",),
     r"\b(door|frame|window|storefront|glazing|glass|hinge|lockset|"
     r"closer|hardware|overhead door)\b"),
    ("Paint and coatings", ("0990", "0991", "0996", "0997"),
     r"\b(paint|primer|stain|coating|wall covering|epoxy paint)\b"),
    ("Specialties and equipment", ("10", "11", "12"),
     r"\b(toilet partition|toilet accessor|grab bar|signage|locker|"
     r"fire extinguisher|appliance|blinds|window treatment)\b"),
    ("Sitework", ("31", "32", "33"),
     r"\b(aggregate|gravel|stone|base course|asphalt|paving|curb|"
     r"storm pipe|culvert|catch basin|manhole|silt fence|erosion|"
     r"topsoil|seed|sod|fence|fill|riprap|geotextile)\b"),
)
NAMES = [p[0] for p in PACKAGES] + [OTHER]


class RfqError(ValueError):
    pass


# ---- what goes in which package ---------------------------------------------

def _digits(code):
    return re.sub(r"\D", "", str(code or ""))


def classify(desc, code=""):
    """The package an item belongs in: its CSI section or division, else
    words in its name, else Other materials."""
    d = _digits(code)
    if d:
        for name, codes, _w in PACKAGES:          # sections first (09 21)
            if any(len(c) == 4 and d.startswith(c) for c in codes):
                return name
        for name, codes, _w in PACKAGES:
            if any(len(c) == 2 and d[:2] == c for c in codes):
                return name
    text = str(desc or "").lower()
    for name, _c, words in PACKAGES:
        if re.search(words, text):
            return name
    return OTHER


# ---- the job's file ----------------------------------------------------------

def _blank():
    return {"version": 1, "suppliers": [], "moves": {}, "requests": {},
            "details": {"due": "", "deliver_to": "", "needed_by": "",
                        "note": ""}}


def read(doc):
    data = _blank()
    try:
        if doc is not None and FILE in embfiles.names(doc):
            got = json.loads(embfiles.get(doc, FILE).decode("utf-8"))
            if isinstance(got, dict):
                for k in ("suppliers", "moves", "requests", "details"):
                    if isinstance(got.get(k), type(data[k])):
                        data[k] = got[k]
    except Exception:                                     # noqa: BLE001
        log.warning("could not read the quote requests", exc_info=True)
    data["suppliers"] = [clean_supplier(s) for s in data["suppliers"]
                         if isinstance(s, dict)]
    if not data["suppliers"]:
        data["suppliers"] = remembered()
    return data


def write(doc, data):
    out = _blank()
    out["suppliers"] = [clean_supplier(s) for s in data.get("suppliers")
                        or []]
    out["moves"] = {str(k): str(v) for k, v in
                    dict(data.get("moves") or {}).items()}
    out["requests"] = {str(k): dict(v) for k, v in
                       dict(data.get("requests") or {}).items()
                       if isinstance(v, dict)}
    det = dict(data.get("details") or {})
    out["details"] = {k: " ".join(str(det.get(k) or "").split())[:300]
                      if k != "note" else str(det.get(k) or "")[:2000]
                      for k in out["details"]}
    embfiles.put(doc, FILE, json.dumps(out, separators=(",", ":")).encode("utf-8"),
                 "QuantiSheet supplier quote requests")
    remember(out["suppliers"])
    return out


def _text(v, most=120):
    return " ".join(str(v or "").split())[:most]


def sells_of(v):
    """'Electrical, lumber' -> ['Electrical', 'Lumber and framing']: each
    word matched to a package name (start of a word is enough)."""
    parts = v if isinstance(v, (list, tuple)) else \
        re.split(r"[,;/\n]+", str(v or ""))
    out = []
    for p in parts:
        p = _text(p, 60)
        if not p:
            continue
        if p.lower() in ("all", "everything", "*"):
            name = "All"
        else:
            name = next((n for n in NAMES if n.lower() == p.lower()), None) \
                or next((n for n in NAMES if n.lower().startswith(p.lower())
                         or any(w.startswith(p.lower()) for w in
                                re.findall(r"[a-z]+", n.lower()))), p)
        if name not in out:
            out.append(name)
    return out


def clean_supplier(s):
    s = dict(s or {})
    return {"id": _text(s.get("id"), 20) or uuid.uuid4().hex[:10],
            "company": _text(s.get("company")),
            "contact": _text(s.get("contact")),
            "email": _text(s.get("email"), 160),
            "phone": _text(s.get("phone"), 40),
            "sells": sells_of(s.get("sells"))}


def remembered():
    try:
        from .. import settings
        got = settings.get(SETTING) or []
        return [clean_supplier(s) for s in got if isinstance(s, dict)]
    except Exception:                                     # noqa: BLE001
        return []


def remember(suppliers):
    """Keep the suppliers on this computer too, for the next job."""
    try:
        from .. import settings
        have = {(_io.norm(s["company"]), _io.norm(s["email"])): s
                for s in remembered()}
        for s in suppliers:
            if s.get("company"):
                have[(_io.norm(s["company"]), _io.norm(s["email"]))] = s
        settings.set(SETTING, list(have.values())[:500])
    except Exception:                                     # noqa: BLE001
        log.debug("suppliers not remembered", exc_info=True)


def from_directory(contacts):
    """Company Directory contacts (subdir.py) that are suppliers or vendors,
    as suppliers here (sells: their trade, else their CSI division)."""
    out = []
    for c in contacts or []:
        kind = str(c.get("type") or "").lower()
        if kind and not any(w in kind for w in ("supplier", "vendor",
                                                "distributor", "supply")):
            continue
        sells = []
        div = _digits(c.get("division"))[:2]
        if div:
            sells.append(classify("", div))
        if c.get("trade"):
            sells += [classify(c["trade"])] if classify(c["trade"]) != OTHER \
                else [c["trade"]]
        out.append(clean_supplier({
            "company": c.get("company"), "contact": c.get("contact"),
            "email": c.get("email"), "phone": c.get("phone"),
            "sells": [s for s in dict.fromkeys(sells) if s != OTHER]}))
    return [s for s in out if s["company"]]


# ---- the items ---------------------------------------------------------------

def _buy_text(doc, desc, unit, qty):
    from .. import buyqty
    rs = buyqty.rules(doc)
    r = rs.get(desc)
    if not r:
        return ""
    try:
        if r.get("mode") == "stock":
            got = buyqty.summary(doc, {(desc, "length", unit): float(qty)})
        else:
            got = buyqty.summary(doc, {(desc, "", unit): float(qty)})
        if desc in got:
            n, u = got[desc]
            return f"{n:,} {u}"
    except Exception:                                     # noqa: BLE001
        log.debug("buy quantity left out", exc_info=True)
    return ""


def items(doc, data=None):
    """[{key, desc, unit, code, qty (Decimal), buy, priced, auto, package}]"""
    from .. import estimate
    from . import materials
    data = read(doc) if data is None else data
    moves = data.get("moves") or {}
    out, seen = [], set()
    try:
        got = materials.collect(doc)
    except Exception:                                     # noqa: BLE001
        log.warning("materials not read", exc_info=True)
        got = []
    for r in got:
        k = _io.norm(r["desc"]) + "|" + _io.norm(r["unit"])
        seen.add(_io.norm(r["desc"]))
        out.append({"key": k, "desc": r["desc"], "unit": r["unit"],
                    "code": r.get("code") or "", "qty": Decimal(r["qty"]),
                    "priced": True})
    try:
        groups = estimate.lines(doc)
    except Exception:                                     # noqa: BLE001
        log.warning("takeoff groups not read", exc_info=True)
        groups = []
    for g in groups:
        if g.get("unit_cost") or g.get("cost_type") not in ("", "Material"):
            continue
        if g["type"] in ("cutout",) or _io.norm(g["name"]) in seen:
            continue
        if not str(g["name"]).strip() or g["name"].lower() == \
                str(g["type"]).lower():
            continue                       # unnamed takeoff: not an item
        q = Decimal(str(g.get("adjusted") or g.get("quantity") or 0))
        if not q:
            continue
        k = _io.norm(g["name"]) + "|" + _io.norm(g["unit"])
        seen.add(_io.norm(g["name"]))
        out.append({"key": k, "desc": g["name"], "unit": g["unit"],
                    "code": g.get("code") or "", "qty": q, "priced": False})
    for it in out:
        it["auto"] = classify(it["desc"], it["code"])
        it["package"] = moves.get(it["key"]) or it["auto"]
        it["buy"] = _buy_text(doc, it["desc"], it["unit"], it["qty"])
    out.sort(key=lambda i: (NAMES.index(i["package"])
                            if i["package"] in NAMES else len(NAMES),
                            i["desc"].lower()))
    return out


def move(data, key, package):
    """Put an item in another package (its own one clears the move)."""
    data.setdefault("moves", {})
    if not package:
        data["moves"].pop(key, None)
    else:
        data["moves"][key] = package
    return data


def sells(supplier, package):
    s = supplier.get("sells") or []
    return "All" in s or package in s


def packages(doc, data=None, rows=None):
    """[{name, items, suppliers, short (how many more suppliers it needs),
    quotes: [(supplier, amount)], low}] - packages with items only."""
    data = read(doc) if data is None else data
    rows = items(doc, data) if rows is None else rows
    out = []
    by = {}
    for it in rows:
        if it["package"] == LEAVE_OUT:
            continue
        by.setdefault(it["package"], []).append(it)
    order = [n for n in NAMES if n in by] + sorted(n for n in by
                                                    if n not in NAMES)
    for name in order:
        sups = [s for s in data["suppliers"] if s["company"] and
                sells(s, name)]
        quotes = []
        for s in sups:
            r = (data.get("requests") or {}).get(req_key(name, s)) or {}
            amt = _money(r.get("amount"))
            if r.get("status") == "Quoted" and amt:
                quotes.append((s["company"], amt))
        quotes.sort(key=lambda q: q[1])
        out.append({"name": name, "items": by[name], "suppliers": sups,
                    "short": max(0, MIN_SUPPLIERS - len(sups)),
                    "quotes": quotes, "low": quotes[0] if quotes else None})
    return out


def req_key(package, supplier):
    return f"{package}|{supplier['id']}"


def _money(v):
    try:
        d = Decimal(str(v).replace(",", "").replace("$", "").strip())
    except (InvalidOperation, ValueError):
        return None
    return d.quantize(Decimal("0.01")) if d.is_finite() and d > 0 else None


def set_request(data, package, supplier, status=None, amount=None):
    k = req_key(package, supplier)
    r = dict((data.get("requests") or {}).get(k) or {})
    if status is not None:
        st = next((x for x in STATUSES if x.lower() ==
                   str(status).strip().lower()), None)
        if st is None and str(status).strip():
            raise RfqError(f"Status is one of: {', '.join(STATUSES)}")
        if st:
            r["status"] = st
            r["date"] = datetime.date.today().isoformat()
        else:
            r.pop("status", None)
    if amount is not None:
        if str(amount).strip():
            m = _money(amount)
            if m is None:
                raise RfqError("Type the quote as an amount, such as 4,250")
            r["amount"] = str(m)
            r["status"] = "Quoted"
            r["date"] = datetime.date.today().isoformat()
        else:
            r.pop("amount", None)
    data.setdefault("requests", {})[k] = r
    return r


def summary(pkgs):
    """Lines of text: each package, its suppliers and what it still needs."""
    out = []
    for p in pkgs:
        line = (f"{p['name']}: {len(p['items'])} item"
                f"{'s' if len(p['items']) != 1 else ''}, "
                f"{len(p['suppliers'])} supplier"
                f"{'s' if len(p['suppliers']) != 1 else ''}")
        if p["short"]:
            line += (f" - add {p['short']} more (ask at least "
                     f"{MIN_SUPPLIERS})")
        if p["low"]:
            line += f"; low quote {p['low'][0]} ${_c2(p['low'][1]):,.2f}"
        out.append(line)
    return out


# ---- the request files -------------------------------------------------------

def _qty(q):
    t = f"{Decimal(q):,.4f}".rstrip("0").rstrip(".")
    return t or "0"


def _safe(name):
    return re.sub(r'[\\/:*?"<>|]+', "-", str(name)).strip(" .")[:80] or "file"


def request_pdf(pkg, project, company, details, when=None):
    """The quote request for a package as PDF bytes."""
    import fitz
    when = when or datetime.date.today()
    doc = fitz.open()
    W, H, M = 612, 792, 48
    page, y = None, 0

    def new_page():
        nonlocal page, y
        page = doc.new_page(width=W, height=H)
        y = M

    def text(s, size=10, bold=False, x=M, width=None):
        nonlocal y
        font = "hebo" if bold else "helv"
        width = width or (W - M - x)
        rect = fitz.Rect(x, y, x + width, H - M)
        lines = max(1, len(str(s)) * size * 0.5 // max(width, 1) + 1 +
                    str(s).count("\n"))
        page.insert_textbox(rect, str(s), fontsize=size, fontname=font)
        y += size * 1.35 * lines

    new_page()
    text(company.get("name") or "Request for Quotation", 14, True)
    for k in ("address", "phone", "email"):
        if company.get(k):
            text(company[k], 9)
    y += 8
    text(f"Request for Quotation - {pkg['name']}", 13, True)
    text(f"Project: {project}", 10)
    text(f"Date: {when.isoformat()}", 10)
    for label, k in (("Quote due", "due"), ("Deliver to", "deliver_to"),
                     ("Needed on site", "needed_by")):
        if details.get(k):
            text(f"{label}: {details[k]}", 10)
    y += 6
    text("Please quote the materials below. Include your unit price, "
         "lead time, delivery, sales tax, and how long the price holds. "
         "Note any substitutions or items you don't carry.", 9)
    if details.get("note"):
        text(details["note"], 9)
    y += 8
    cols = ((M, 26, "#"), (M + 26, 250, "Description"),
            (M + 276, 60, "Quantity"), (M + 336, 40, "Unit"),
            (M + 376, 70, "Buy"), (M + 446, 70, "Unit price"))

    def fit(v, w):
        """The words of v in lines no wider than w points."""
        lines, cur = [], ""
        for word in str(v).split():
            t = f"{cur} {word}".strip()
            if cur and fitz.get_text_length(t, "helv", 9) > w:
                lines.append(cur)
                cur = word
            else:
                cur = t
        return lines + [cur] if cur else lines or [""]

    def head():
        nonlocal y
        for x, w, t in cols:
            page.insert_text((x, y + 10), t, fontsize=9, fontname="hebo")
        y += 14
        page.draw_line((M, y - 2), (W - M, y - 2), width=0.5)

    head()
    for i, it in enumerate(pkg["items"], 1):
        vals = (str(i), it["desc"], _qty(it["qty"]), it["unit"],
                it.get("buy") or "", "")
        cells = [fit(v, w - 6) for (_x, w, _t), v in zip(cols, vals)]
        tall = 12 * max(len(c) for c in cells) + 3
        if y + tall > H - M - 20:
            new_page()
            head()
        for (x, _w, _t), lines in zip(cols, cells):
            for k, ln in enumerate(lines):
                page.insert_text((x, y + 10 + 12 * k), ln, fontsize=9,
                                 fontname="helv")
        y += tall
        page.draw_line((M + 446, y - 2), (W - M, y - 2), width=0.3)
    y += 12
    if y > H - M - 40:
        new_page()
    text("Quantities are from the drawings; please check them against "
         "your own count. This is a request for a price, not an order.", 8)
    data = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return data


def price_sheet(pkg, project):
    """The package's Excel price sheet for the supplier to fill in."""
    import openpyxl
    from .. import safecell
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = _safe(pkg["name"])[:30]
    safecell.append_row(ws, [f"Request for Quotation - {pkg['name']}"])
    safecell.append_row(ws, [f"Project: {project}"])
    safecell.append_row(ws, [])
    safecell.append_row(ws, ["#", "Description", "Quantity", "Unit", "Buy",
                             "Code", "Unit price", "Extended", "Lead time",
                             "Notes"])
    start = ws.max_row + 1
    for i, it in enumerate(pkg["items"], 1):
        r = ws.max_row + 1
        safecell.append_row(ws, [i, it["desc"], float(it["qty"]),
                                 it["unit"], it.get("buy") or "",
                                 it["code"], None, None, "", ""])
        ws.cell(r, 8).value = f"=IF(G{r}=\"\",\"\",C{r}*G{r})"
    end = ws.max_row
    safecell.append_row(ws, [])
    r = ws.max_row + 1
    ws.cell(r, 7).value = "Total"
    ws.cell(r, 8).value = f"=SUM(H{start}:H{end})"
    for col, w in zip("ABCDEFGHIJ", (5, 44, 11, 8, 16, 12, 12, 13, 12, 24)):
        ws.column_dimensions[col].width = w
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def email_draft(pkg, supplier, project, company, details, files):
    """An unsent email (.eml bytes) to one supplier with the request
    attached: opens as a draft in Outlook, Apple Mail or Thunderbird."""
    from email.message import EmailMessage
    m = EmailMessage()
    m["X-Unsent"] = "1"
    m["To"] = supplier.get("email") or ""
    if company.get("email"):
        m["From"] = company["email"]
    m["Subject"] = f"Quote request: {project} - {pkg['name']}"
    hello = supplier.get("contact") or supplier.get("company") or "there"
    due = f" by {details['due']}" if details.get("due") else ""
    body = [f"Hello {hello},", "",
            f"Please quote the attached {pkg['name'].lower()} materials for "
            f"{project}{due}. The price sheet has the items and quantities; "
            "include lead time, delivery, sales tax and how long the price "
            "holds, and note any substitutions.", ""]
    if details.get("deliver_to"):
        body.append(f"Deliver to: {details['deliver_to']}")
    if details.get("needed_by"):
        body.append(f"Needed on site: {details['needed_by']}")
    if details.get("note"):
        body += ["", details["note"]]
    body += ["", "Thank you,", company.get("signer") or company.get("name")
             or ""]
    m.set_content("\n".join(body))
    for name, data, (maintype, subtype) in files:
        m.add_attachment(data, maintype=maintype, subtype=subtype,
                         filename=name)
    return bytes(m)


def project_of(doc):
    from .. import proposal
    try:
        return _text((proposal.read(doc) or {}).get("project")) or "Project"
    except Exception:                                     # noqa: BLE001
        return "Project"


def make_zip(doc, data=None, when=None, packages_only=None):
    """(zip bytes, [(package, supplier)] prepared): per package the PDF,
    the Excel price sheet and an unsent email draft to each supplier who
    sells it. Marks each of those requests Prepared (unless it is already
    further along); the caller saves `data`."""
    from .. import proposal
    data = read(doc) if data is None else data
    pkgs = [p for p in packages(doc, data)
            if not packages_only or p["name"] in packages_only]
    if not pkgs:
        raise RfqError("There are no materials to ask about: price or "
                       "name some takeoff first.")
    project = project_of(doc)
    company = proposal.company()
    det = data.get("details") or {}
    prepared = []
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        readme = ["Supplier quote requests for " + project, "",
                  "Nothing has been sent. Open each .eml file to get an "
                  "email draft with the request attached, check it, and "
                  "send it yourself. Then mark the request Sent in "
                  "Estimate > Supplier Quote Requests.", ""]
        for p in pkgs:
            base = _safe(p["name"])
            pdf = request_pdf(p, project, company, det, when)
            xl = price_sheet(p, project)
            files = [(f"{base} - Quote Request.pdf", pdf,
                      ("application", "pdf")),
                     (f"{base} - Price Sheet.xlsx", xl,
                      ("application", "vnd.openxmlformats-officedocument."
                                      "spreadsheetml.sheet"))]
            for name, b, _t in files:
                z.writestr(f"{base}/{name}", b)
            readme.append(f"{p['name']}: {len(p['items'])} items")
            for s in p["suppliers"]:
                eml = email_draft(p, s, project, company, det, files)
                z.writestr(f"{base}/Email to {_safe(s['company'])}.eml", eml)
                readme.append(f"  - {s['company']}"
                              f"{' <' + s['email'] + '>' if s['email'] else ' (no email: phone ' + (s['phone'] or 'none') + ')'}")
                r = (data.get("requests") or {}).get(req_key(p["name"], s))
                if not r or not r.get("status"):
                    set_request(data, p["name"], s, status="Prepared")
                prepared.append((p["name"], s["company"]))
            if p["short"]:
                readme.append(f"  ! {p['short']} more supplier"
                              f"{'s' if p['short'] != 1 else ''} needed "
                              f"for {MIN_SUPPLIERS} quotes")
        z.writestr("README.txt", "\n".join(readme) + "\n")
    return buf.getvalue(), prepared
