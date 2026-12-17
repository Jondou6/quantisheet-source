"""Homeowner Packet (Dec 12, Jon: "build all" - the homeowner side of a
residential job without a portal, an account or a server).

A packet is one job for one homeowner:

    project, client, client_email, address, welcome (a note at the top),
    pay_how (how to pay: check, bank transfer... - typed by the builder;
    QuantiSheet takes no payments), color
    selections     [{id, category, location, allowance, due, note,
                     options [{id, name, price, description, photo}],
                     choice {option, name, price, note, by, at} or None}]
    change_orders  [{id, number, title, description, amount, days,
                     status, signed {name, at, image, agent, seal} or None}]
    schedule       [{id, what, start, finish, status, note}]
    updates        [{id, date, text, photos [name]}]
    payments       [{id, what, amount, due, status}]
    replies        [{at, from, file_seal, applied, skipped}]

Make Packet writes ONE .html file with everything inside it (photos too),
to send the way any file is sent (email, text, a shared drive). The
homeowner opens it in any browser - phone, tablet or computer - with no
account and nothing to install: they pick their selections, see what each
does to the allowance, approve or decline change orders with their typed
name and a drawn signature, read the schedule and photo updates, and
press Send My Answers. That saves a small reply file (and, on a phone,
offers the share sheet) and opens an email to the builder to attach it.

Read Reply takes that file back: each answer is applied only when the
item it answers is still the one that was sent (every selection and
change order carries a fingerprint of its words, amounts and options; a
reply to something changed since is listed, not applied). An approved
change order keeps the name, the drawn signature, the time and the
browser it was signed in. Decisions PDF prints them all.

Honest limits, said in the program and the guide: this is a simple
electronic signature (a typed name and a drawing, like signing on a
tablet), not a certificate signature; the fingerprint shows the reply
answers the packet as sent, it does not prove who pressed the button.
There is no live portal and no online payment: both need a server and
accounts, which QuantiSheet doesn't have.

Kept in the settings folder (homeowner/packets.json, photos in
homeowner/photos). Pure Python and PyMuPDF, no Qt: the same code runs
on Windows, Mac, Linux and in the web build.
"""
import base64
import datetime as _dt
import hashlib
import html
import json
import os
import re
import uuid

from . import settings
from .dmoney import c2

DIR_NAME = "homeowner"
FILE = "packets.json"
PHOTO_DIR = "photos"
MAX_PHOTO = 1200             # longest side kept, pixels
MAX_PACKETS = 500
MAX_ITEMS = 200              # per list in a packet
MAX_OPTIONS = 12
MAX_PHOTOS_PER_UPDATE = 8
PACKET_BYTES = 40_000_000    # the .html file, all photos in
REPLY_BYTES = 6_000_000
SIG_BYTES = 400_000          # one drawn signature (PNG data address)
REPLY_KIND = "quantisheet-homeowner-reply"
CO_STATUS = ("Draft", "Sent", "Approved", "Declined", "Void")
SCHEDULE_STATUS = ("Planned", "Underway", "Done", "Delayed")
PAY_STATUS = ("Upcoming", "Due", "Paid")
DEFAULT_COLOR = "#1f4e79"


class PacketError(ValueError):
    """Said to the user in plain words."""


# ---- where it is kept ----------------------------------------------------

def folder():
    return os.path.join(settings.DIR, DIR_NAME)


def path():
    return os.path.join(folder(), FILE)


def photo_dir():
    return os.path.join(folder(), PHOTO_DIR)


def photo_path(name):
    name = os.path.basename(str(name or ""))
    if not re.fullmatch(r"[a-f0-9]{12}\.jpg", name):
        return ""
    p = os.path.join(photo_dir(), name)
    return p if os.path.isfile(p) else ""


def _read():
    try:
        with open(path(), encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and isinstance(data.get("items"), list):
            return data
    except (OSError, ValueError):
        pass
    return {"version": 1, "items": []}


def _write(data):
    os.makedirs(folder(), exist_ok=True)
    tmp = path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, path())


# ---- cleaning what is typed (and what the web page sends) ---------------

def _t(v, most=300):
    return " ".join(str(v or "").split())[:most]


def _long(v, most=6000):
    return str(v or "").replace("\r\n", "\n").replace("\r", "\n") \
        .strip()[:most]


def _id(v):
    return re.sub(r"[^a-z0-9]", "", str(v or "").lower())[:16] or \
        uuid.uuid4().hex[:10]


def money(v):
    """"$1,250.50", "1250.5", "-300" (a credit), "" -> a number or None.
    PacketError when it isn't an amount."""
    if v is None:
        return None
    if isinstance(v, (int, float)):
        n = float(v)
    else:
        t = str(v).strip().replace(",", "").replace("$", "").strip()
        neg = t.startswith("(") and t.endswith(")")
        t = t.strip("()").strip()
        if not t:
            return None
        try:
            n = float(t)
        except ValueError:
            raise PacketError(f"\"{v}\" isn't an amount.") from None
        if neg:
            n = -n
    if abs(n) > 1e9 or n != n:
        raise PacketError(f"\"{v}\" is too large an amount.")
    return c2(n)


def _m(v):
    try:
        return money(v)
    except PacketError:
        return None


def day(v):
    """A typed date as ISO text ("" when blank). PacketError when it
    can't be read."""
    t = _t(v, 40)
    if not t:
        return ""
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%b %d, %Y",
                "%B %d, %Y"):
        try:
            return _dt.datetime.strptime(t, fmt).date().isoformat()
        except ValueError:
            pass
    raise PacketError(f"\"{t}\" isn't a date. Type it like 2026-12-14 or "
                      "12/14/2026.")


def _d(v):
    try:
        return day(v)
    except PacketError:
        return ""


def color(value):
    v = str(value or "").strip()
    if re.fullmatch(r"#[0-9a-fA-F]{6}", v):
        return v.lower()
    return DEFAULT_COLOR


def _photo(name):
    name = os.path.basename(str(name or ""))
    return name if re.fullmatch(r"[a-f0-9]{12}\.jpg", name) else ""


def _choice(c, sel):
    if not isinstance(c, dict):
        return None
    opt = str(c.get("option") or "")
    o = next((x for x in sel["options"] if x["id"] == opt), None)
    if o is None:
        return None
    return {"option": opt, "name": o["name"], "price": o["price"],
            "note": _long(c.get("note"), 2000), "by": _t(c.get("by"), 200),
            "at": _t(c.get("at"), 40)}


def _signed(s):
    if not isinstance(s, dict) or not _t(s.get("name")):
        return None
    img = str(s.get("image") or "")
    if not (img.startswith("data:image/png;base64,")
            and len(img) <= SIG_BYTES):
        img = ""
    return {"name": _t(s.get("name"), 200), "at": _t(s.get("at"), 40),
            "image": img, "agent": _t(s.get("agent"), 400),
            "seal": re.sub(r"[^a-f0-9]", "", str(s.get("seal") or ""))[:64],
            "decision": "Declined" if s.get("decision") == "Declined"
            else "Approved", "note": _long(s.get("note"), 2000)}


def clean(p):
    """A packet with known fields and fixed types."""
    p = p if isinstance(p, dict) else {}
    out = {"id": _id(p.get("id")),
           "project": _t(p.get("project")), "client": _t(p.get("client")),
           "client_email": _t(p.get("client_email")),
           "address": _t(p.get("address")),
           "welcome": _long(p.get("welcome"), 4000),
           "pay_how": _long(p.get("pay_how"), 2000),
           "color": color(p.get("color")),
           "created": _t(p.get("created"), 40)
           or _dt.date.today().isoformat(),
           "made": _t(p.get("made"), 40),
           "lead": re.sub(r"[^a-z0-9]", "", str(p.get("lead") or ""))[:16],
           "contract": _m(p.get("contract"))}
    sels = []
    for s in (p.get("selections") or [])[:MAX_ITEMS]:
        if not isinstance(s, dict):
            continue
        sel = {"id": _id(s.get("id")), "category": _t(s.get("category")),
               "location": _t(s.get("location")),
               "allowance": _m(s.get("allowance")), "due": _d(s.get("due")),
               "note": _long(s.get("note"), 2000), "options": []}
        for o in (s.get("options") or [])[:MAX_OPTIONS]:
            if isinstance(o, dict) and _t(o.get("name")):
                sel["options"].append({
                    "id": _id(o.get("id")), "name": _t(o.get("name")),
                    "price": _m(o.get("price")),
                    "description": _long(o.get("description"), 1500),
                    "photo": _photo(o.get("photo"))})
        if not (sel["category"] or sel["options"]):
            continue
        sel["choice"] = _choice(s.get("choice"), sel)
        sels.append(sel)
    out["selections"] = sels
    cos = []
    for c in (p.get("change_orders") or [])[:MAX_ITEMS]:
        if not isinstance(c, dict) or not (_t(c.get("title"))
                                           or _t(c.get("description"))):
            continue
        try:
            days = int(float(str(c.get("days") or 0).strip() or 0))
        except ValueError:
            days = 0
        co = {"id": _id(c.get("id")), "number": _t(c.get("number"), 30),
              "title": _t(c.get("title")),
              "description": _long(c.get("description"), 4000),
              "amount": _m(c.get("amount")),
              "days": max(-3650, min(3650, days)),
              "status": c.get("status") if c.get("status") in CO_STATUS
              else "Draft", "signed": _signed(c.get("signed"))}
        cos.append(co)
    out["change_orders"] = cos
    out["schedule"] = [{
        "id": _id(x.get("id")), "what": _t(x.get("what")),
        "start": _d(x.get("start")), "finish": _d(x.get("finish")),
        "status": x.get("status") if x.get("status") in SCHEDULE_STATUS
        else "Planned", "note": _t(x.get("note"), 600)}
        for x in (p.get("schedule") or [])[:MAX_ITEMS]
        if isinstance(x, dict) and _t(x.get("what"))]
    out["updates"] = [{
        "id": _id(x.get("id")), "date": _d(x.get("date")),
        "text": _long(x.get("text"), 4000),
        "photos": [n for n in (_photo(y) for y in (x.get("photos") or [])
                               [:MAX_PHOTOS_PER_UPDATE]) if n]}
        for x in (p.get("updates") or [])[:MAX_ITEMS]
        if isinstance(x, dict) and (_long(x.get("text"))
                                    or x.get("photos"))]
    out["payments"] = [{
        "id": _id(x.get("id")), "what": _t(x.get("what")),
        "amount": _m(x.get("amount")), "due": _d(x.get("due")),
        "status": x.get("status") if x.get("status") in PAY_STATUS
        else "Upcoming"}
        for x in (p.get("payments") or [])[:MAX_ITEMS]
        if isinstance(x, dict) and _t(x.get("what"))]
    out["replies"] = [r for r in (p.get("replies") or [])[-100:]
                      if isinstance(r, dict)]
    return out


def check(p):
    """Words, dates and amounts as typed: PacketError names the first
    one that can't be read."""
    if not _t(p.get("project")):
        raise PacketError("Type the project's name.")
    mail = _t(p.get("client_email"))
    if mail and not re.fullmatch(r"[^\s@<>\"']+@[^\s@<>\"']+\.[^\s@<>\"']+",
                                 mail):
        raise PacketError(f"\"{mail}\" isn't an email address.")
    money(p.get("contract"))
    for s in p.get("selections") or []:
        money(s.get("allowance"))
        day(s.get("due"))
        for o in s.get("options") or []:
            money(o.get("price"))
    for c in p.get("change_orders") or []:
        money(c.get("amount"))
        try:
            int(float(str(c.get("days") or 0).strip() or 0))
        except ValueError:
            raise PacketError(f"\"{c.get('days')}\" isn't a number of "
                              "days.") from None
    for x in p.get("schedule") or []:
        day(x.get("start"))
        day(x.get("finish"))
    for x in p.get("updates") or []:
        day(x.get("date"))
    for x in p.get("payments") or []:
        money(x.get("amount"))
        day(x.get("due"))


# ---- the list of packets ------------------------------------------------

def load():
    return [clean(p) for p in _read()["items"] if isinstance(p, dict)]


def get(pid):
    for p in load():
        if p["id"] == pid:
            return p
    raise PacketError("That packet is no longer on the list.")


def save(packet):
    """Add or change one packet (checked first). Signed change orders
    can't be reworded: a change to one that was approved is refused, so
    the signature always stays with the words that were signed."""
    if not isinstance(packet, dict):
        raise PacketError("A packet must be a set of fields.")
    check(packet)
    data = _read()
    old = next((x for x in data["items"]
                if x.get("id") == packet.get("id")), None)
    p = clean(dict(old or {}, **packet))
    if old is not None:
        before = {c["id"]: c for c in clean(old)["change_orders"]}
        for c in p["change_orders"]:
            b = before.get(c["id"])
            if b and b["signed"] and b["status"] == "Approved":
                if fingerprint("co", c) != fingerprint("co", b):
                    raise PacketError(
                        f"Change order {b['number'] or b['title']} is "
                        "signed, so its words, amount and days can't be "
                        "changed. Add a new change order instead.")
                c["signed"] = b["signed"]
                if c["status"] != "Void":
                    c["status"] = b["status"]
        kept = {c["id"] for c in p["change_orders"]}
        for b in before.values():
            if b["signed"] and b["status"] == "Approved" and \
                    b["id"] not in kept:
                raise PacketError(
                    f"Change order {b['number'] or b['title']} is signed "
                    "and can't be removed. Mark it Void instead.")
        data["items"][data["items"].index(old)] = p
    else:
        if len(data["items"]) >= MAX_PACKETS:
            raise PacketError(f"Up to {MAX_PACKETS} packets are kept. "
                              "Remove old ones first.")
        p["created"] = _dt.date.today().isoformat()
        data["items"].append(p)
    _write(data)
    _tidy_photos(data)
    return p


def remove(pid):
    data = _read()
    data["items"] = [x for x in data["items"] if x.get("id") != pid]
    _write(data)
    _tidy_photos(data)


def new(project="", client="", client_email="", address="", lead=""):
    """A starting packet: the usual selections to make, no amounts."""
    return clean({"project": project, "client": client,
                  "client_email": client_email, "address": address,
                  "lead": lead,
                  "welcome": "Here is everything for your project in one "
                             "place: the selections to make, any change "
                             "orders to approve, the schedule and the latest "
                             "photos. Make your choices, then press Send My "
                             "Answers at the bottom.",
                  "selections": [{"category": c, "options": []}
                                 for c in ("Flooring", "Cabinets",
                                           "Countertops", "Plumbing fixtures",
                                           "Lighting", "Paint colours")]})


def from_lead(lead):
    p = new(project=(lead.get("project_type") or "Project")
            + (" - " + lead["name"] if lead.get("name") else ""),
            client=lead.get("name", ""), client_email=lead.get("email", ""),
            address=lead.get("address", ""), lead=lead.get("id", ""))
    if lead.get("value"):
        p["contract"] = lead["value"]
    return p


# ---- photos ---------------------------------------------------------------

def store_photo(source):
    """Keep a photo (a file path or its bytes), shrunk to MAX_PHOTO on its
    longest side; returns its stored name. PacketError when it isn't a
    picture."""
    import fitz
    try:
        pix = fitz.Pixmap(source) if isinstance(source, str) else \
            fitz.Pixmap(bytes(source))
        if pix.alpha or pix.colorspace is None or pix.colorspace.n != 3:
            if pix.colorspace is not None and not pix.alpha:
                pix = fitz.Pixmap(fitz.csRGB, pix, 0)
            else:
                from .whyus import _flatten
                pix = _flatten(pix)
        while max(pix.width, pix.height) > MAX_PHOTO:
            if max(pix.width, pix.height) >= 2 * MAX_PHOTO:
                pix.shrink(1)
            else:
                k = MAX_PHOTO / max(pix.width, pix.height)
                pix = fitz.Pixmap(pix, max(1, int(pix.width * k)),
                                  max(1, int(pix.height * k)), None)
        data = pix.tobytes("jpeg", jpg_quality=82)
    except Exception as e:                                # noqa: BLE001
        raise PacketError("That file isn't a picture QuantiSheet can read "
                          "(use a JPG or PNG).") from e
    os.makedirs(photo_dir(), exist_ok=True)
    name = uuid.uuid4().hex[:12] + ".jpg"
    with open(os.path.join(photo_dir(), name), "wb") as f:
        f.write(data)
    return name


def _tidy_photos(data=None):
    """Photos no packet uses any more are removed (a day after they were
    added, so a photo picked but not saved yet isn't lost)."""
    data = data or _read()
    used = set()
    for p in data["items"]:
        for s in p.get("selections") or []:
            for o in s.get("options") or []:
                used.add(str(o.get("photo") or ""))
        for u in p.get("updates") or []:
            used.update(str(x) for x in u.get("photos") or [])
    d = photo_dir()
    try:
        names = os.listdir(d)
    except OSError:
        return
    import time
    for n in names:
        fp = os.path.join(d, n)
        try:
            if n not in used and time.time() - os.path.getmtime(fp) > 86400:
                os.remove(fp)
        except OSError:
            pass


def _data_url(name):
    p = photo_path(name)
    if not p:
        return ""
    with open(p, "rb") as f:
        return "data:image/jpeg;base64," + base64.b64encode(f.read()).decode()


# ---- fingerprints: is the answer for the item as it was sent? -----------

def fingerprint(kind, item):
    """16 hex digits from what the homeowner decides on: a selection's
    category, location, allowance and options; a change order's number,
    title, words, amount and days."""
    if kind == "sel":
        core = [item.get("category"), item.get("location"),
                item.get("allowance"),
                [[o.get("id"), o.get("name"), o.get("price"),
                  o.get("description")] for o in item.get("options") or []]]
    else:
        core = [item.get("number"), item.get("title"),
                item.get("description"), item.get("amount"),
                item.get("days")]
    raw = json.dumps(core, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def totals(p):
    """What the selections chosen and the change orders do to the price:
    allowances, chosen, difference (over + / under -), approved change
    orders and their days, the new contract amount."""
    allow = chosen = 0.0
    picked = 0
    for s in p["selections"]:
        if s["choice"] and s["choice"]["price"] is not None:
            picked += 1
            chosen += s["choice"]["price"]
            allow += s["allowance"] or 0
    co = sum(c["amount"] or 0 for c in p["change_orders"]
             if c["status"] == "Approved")
    days = sum(c["days"] or 0 for c in p["change_orders"]
               if c["status"] == "Approved")
    out = {"allowance": c2(allow), "chosen": c2(chosen),
           "difference": c2(chosen - allow), "picked": picked,
           "selections": len(p["selections"]), "approved": c2(co),
           "days": days, "contract": p.get("contract")}
    if p.get("contract") is not None:
        out["new_contract"] = c2(p["contract"] + co + chosen - allow)
    return out


def waiting(p):
    """What the homeowner still has to answer."""
    sel = [s for s in p["selections"] if s["options"] and not s["choice"]]
    cos = [c for c in p["change_orders"] if c["status"] == "Sent"]
    return {"selections": len(sel), "change_orders": len(cos)}


# ---- the packet file -------------------------------------------------------

def _json(data):
    """JSON that is safe inside a <script> block."""
    return (json.dumps(data, ensure_ascii=False, separators=(",", ":"))
            .replace("<", "\\u003c").replace(">", "\\u003e")
            .replace("&", "\\u0026").replace("\u2028", "\\u2028")
            .replace("\u2029", "\\u2029"))


def _e(text):
    return html.escape(str(text or ""), quote=True)


def _logo(path_):
    p = str(path_ or "").strip()
    kinds = {".png": "image/png", ".jpg": "image/jpeg",
             ".jpeg": "image/jpeg"}
    kind = kinds.get(os.path.splitext(p)[1].lower())
    if not p or not kind or not os.path.isfile(p) or \
            os.path.getsize(p) > 1_500_000:
        return ""
    with open(p, "rb") as f:
        return f"data:{kind};base64," + base64.b64encode(f.read()).decode()


def packet_data(p, company=None, today=None):
    """What the page shows, as plain data (photos inside)."""
    c = dict(company or {})
    today = today or _dt.date.today()
    mail = _t(c.get("email"))
    if not re.fullmatch(r"[^\s@<>\"']+@[^\s@<>\"']+", mail):
        mail = ""
    sels = []
    for s in p["selections"]:
        if not s["options"]:
            continue
        sels.append({"id": s["id"], "h": fingerprint("sel", s),
                     "category": s["category"], "location": s["location"],
                     "allowance": s["allowance"], "due": s["due"],
                     "note": s["note"],
                     "choice": s["choice"]["option"] if s["choice"] else "",
                     "options": [{"id": o["id"], "name": o["name"],
                                  "price": o["price"],
                                  "description": o["description"],
                                  "photo": _data_url(o["photo"])}
                                 for o in s["options"]]})
    cos = []
    for co in p["change_orders"]:
        if co["status"] == "Draft":
            continue
        cos.append({"id": co["id"], "h": fingerprint("co", co),
                    "number": co["number"], "title": co["title"],
                    "description": co["description"],
                    "amount": co["amount"], "days": co["days"],
                    "status": co["status"],
                    "signed_by": (co["signed"] or {}).get("name", ""),
                    "signed_at": (co["signed"] or {}).get("at", "")})
    ups = []
    for u in sorted(p["updates"], key=lambda u: u["date"], reverse=True):
        ups.append({"date": u["date"], "text": u["text"],
                    "photos": [x for x in (_data_url(n) for n in u["photos"])
                               if x]})
    return {"kind": "quantisheet-homeowner-packet", "v": 1,
            "packet": p["id"], "made": today.isoformat(),
            "project": p["project"], "client": p["client"],
            "address": p["address"], "welcome": p["welcome"],
            "pay_how": p["pay_how"], "contract": p["contract"],
            "company": {"name": _t(c.get("name")), "email": mail,
                        "phone": _t(c.get("phone")),
                        "address": _t(c.get("address")),
                        "license": _t(c.get("license"))},
            "selections": sels, "change_orders": cos,
            "schedule": [{k: x[k] for k in ("what", "start", "finish",
                                            "status", "note")}
                         for x in sorted(p["schedule"],
                                         key=lambda x: x["start"] or "9")],
            "updates": ups,
            "payments": [{k: x[k] for k in ("what", "amount", "due",
                                            "status")}
                         for x in p["payments"]]}


PAGE_CSS = """
:root{--c:%(color)s}
*{box-sizing:border-box}
body{margin:0;font:16px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,
Helvetica,Arial,sans-serif;color:#1c2430;background:#f4f5f7}
header{background:var(--c);color:#fff;padding:22px 18px}
.in{max-width:860px;margin:0 auto}
header .in{display:flex;gap:16px;align-items:center;flex-wrap:wrap}
header img{max-height:60px;max-width:200px;background:#fff;border-radius:6px;
padding:5px}
header h1{margin:0;font-size:23px;line-height:1.2}
header p{margin:2px 0 0;opacity:.92}
main{padding:16px 14px 30px}
nav{display:flex;gap:8px;flex-wrap:wrap;margin:0 0 14px}
nav a{background:#fff;border:1px solid #d6dbe1;border-radius:999px;
padding:6px 13px;color:var(--c);text-decoration:none;font-weight:600;
font-size:14px}
section{background:#fff;border:1px solid #dfe3e8;border-radius:12px;
padding:16px;margin:0 0 16px}
h2{font-size:19px;margin:0 0 10px;color:var(--c)}
h3{font-size:16px;margin:0 0 4px}
.dim{color:#5b6675;font-size:14px}
.pre{white-space:pre-wrap}
.sel{border-top:1px solid #eceff3;padding:14px 0}
.sel:first-of-type{border-top:0;padding-top:4px}
.opts{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));
gap:10px;margin-top:8px}
.opt{border:2px solid #dfe3e8;border-radius:10px;padding:10px;cursor:pointer;
display:flex;flex-direction:column;gap:4px;background:#fff}
.opt img{width:100%%;height:140px;object-fit:cover;border-radius:6px}
.opt input{margin-right:6px;transform:scale(1.25)}
.opt.on{border-color:var(--c);box-shadow:0 0 0 2px var(--c) inset}
.opt b{font-size:15px}
.diff{font-weight:600}.over{color:#9a3412}.under{color:#166534}
.co{border-top:1px solid #eceff3;padding:14px 0}
.co:first-of-type{border-top:0;padding-top:4px}
.amt{font-size:18px;font-weight:700}
.row{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin:8px 0}
button{font:inherit;font-weight:600;border:1px solid #c3cad3;background:#fff;
color:#1c2430;border-radius:8px;padding:9px 16px;cursor:pointer;min-height:44px}
button.main{background:var(--c);border-color:var(--c);color:#fff}
button.on{border-color:var(--c);color:var(--c);box-shadow:0 0 0 1px var(--c) inset}
input[type=text],textarea{font:inherit;width:100%%;padding:9px 10px;
border:1px solid #b9c1cc;border-radius:8px;background:#fff;color:inherit}
textarea{min-height:70px}
canvas{width:100%%;max-width:520px;height:150px;border:1px dashed #8a95a3;
border-radius:8px;background:#fff;touch-action:none;display:block}
.tag{display:inline-block;border-radius:999px;padding:1px 10px;font-size:13px;
font-weight:600;background:#eef0f2;color:#3a3f47}
.tag.Approved,.tag.Done,.tag.Paid{background:#d7f2dd;color:#14532d}
.tag.Declined,.tag.Delayed{background:#fde2e0;color:#8a1c14}
.tag.Underway,.tag.Due{background:#fff1bd;color:#5c4400}
table{border-collapse:collapse;width:100%%}
td,th{padding:8px 6px;border-top:1px solid #eceff3;text-align:left;
vertical-align:top}
th{font-size:13px;color:#5b6675;border-top:0}
td.n,th.n{text-align:right;white-space:nowrap}
.photos{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));
gap:8px;margin-top:8px}
.photos img{width:100%%;border-radius:8px;cursor:zoom-in}
.upd{border-top:1px solid #eceff3;padding:12px 0}
.upd:first-of-type{border-top:0;padding-top:0}
#sum{position:sticky;bottom:0;background:#fff;border-top:2px solid var(--c);
padding:10px 14px;box-shadow:0 -4px 14px rgba(0,0,0,.08)}
#sum .in{display:flex;gap:12px;flex-wrap:wrap;align-items:center}
#sum .in span{margin-right:auto}
.ok{color:#166534;font-weight:600}.warn{color:#9a3412;font-weight:600}
#big{position:fixed;inset:0;background:rgba(0,0,0,.85);display:none;
align-items:center;justify-content:center;z-index:9}
#big img{max-width:96vw;max-height:94vh}
footer{max-width:860px;margin:0 auto;padding:0 18px 90px;color:#5b6675;
font-size:14px}
@media (prefers-color-scheme:dark){
body{background:#14181d;color:#e6e9ee}
section,.opt,#sum,nav a,button,input[type=text],textarea,canvas{
background:#1c2229;color:#e6e9ee;border-color:#2e3742}
canvas{background:#fff}
h2,nav a{color:#9cc4ee}.dim,footer,th{color:#9aa5b3}
.sel,.co,.upd,td,th{border-color:#2e3742}
button.main{background:var(--c);color:#fff}}
@media print{#sum,nav,button,#send,.noprint{display:none!important}
header{color:#000;background:none;border-bottom:2px solid #000}
section{break-inside:avoid}}
"""

PAGE_JS = r"""
(function(){
var D=JSON.parse(document.getElementById('qs-packet').textContent);
var KEY='qs-homeowner-'+D.packet+'-'+D.made;
var A={sel:{},co:{},from:'',questions:''};
try{var s=JSON.parse(localStorage.getItem(KEY)||'null');if(s)A=s}catch(e){}
A.sel=A.sel||{};A.co=A.co||{};
function keep(){try{localStorage.setItem(KEY,JSON.stringify(A))}catch(e){}}
function $(id){return document.getElementById(id)}
function esc(s){return String(s==null?'':s).replace(/[&<>"']/g,function(c){
return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})}
function money(v){if(v===null||v===undefined||v==='')return'';var n=Number(v);
var t='$'+Math.abs(n).toLocaleString(undefined,{minimumFractionDigits:2,
maximumFractionDigits:2});return n<0?'-'+t:t}
function day(d){if(!d)return'';var p=d.split('-');var dt=new Date(+p[0],+p[1]-1,+p[2]);
return dt.toLocaleDateString(undefined,{month:'short',day:'numeric',year:'numeric'})}
function opt(s,id){for(var i=0;i<s.options.length;i++)if(s.options[i].id===id)return s.options[i];return null}
// ---- selections
function drawSel(){var w=$('sels');if(!w)return;var h='';
D.selections.forEach(function(s){var a=A.sel[s.id]||{};
var pick=a.option||s.choice||'';
h+='<div class="sel"><h3>'+esc(s.category)+(s.location?' <span class="dim">· '+esc(s.location)+'</span>':'')+'</h3>';
var bits=[];if(s.allowance!==null)bits.push('Allowance '+money(s.allowance));
if(s.due)bits.push('Choose by '+day(s.due));
if(s.choice&&!a.option)bits.push('Your builder has your choice on file');
if(bits.length)h+='<div class="dim">'+esc(bits.join(' · '))+'</div>';
if(s.note)h+='<div class="pre">'+esc(s.note)+'</div>';
h+='<div class="opts">';s.options.forEach(function(o){var on=o.id===pick;
var df='';if(s.allowance!==null&&o.price!==null){var d=o.price-s.allowance;
df=d>0.004?'<span class="diff over">'+money(d)+' over the allowance</span>':
d<-0.004?'<span class="diff under">'+money(-d)+' under the allowance</span>':
'<span class="diff">Same as the allowance</span>'}
h+='<label class="opt'+(on?' on':'')+'">'+(o.photo?'<img alt="" src="'+o.photo+'">':'')+
'<span><input type="radio" name="s_'+s.id+'" value="'+o.id+'"'+(on?' checked':'')+'><b>'+esc(o.name)+'</b></span>'+
(o.price!==null?'<span>'+money(o.price)+'</span>':'')+df+
(o.description?'<span class="dim pre">'+esc(o.description)+'</span>':'')+'</label>'});
h+='</div><div class="row"><input type="text" data-note="'+s.id+'" placeholder="A note about this choice (optional)" value="'+esc(a.note||'')+'"></div></div>'});
w.innerHTML=h;
w.querySelectorAll('input[type=radio]').forEach(function(r){r.addEventListener('change',function(){
var id=r.name.slice(2);A.sel[id]=A.sel[id]||{};A.sel[id].option=r.value;keep();drawSel();sum()})});
w.querySelectorAll('[data-note]').forEach(function(t){t.addEventListener('input',function(){
var id=t.getAttribute('data-note');A.sel[id]=A.sel[id]||{};A.sel[id].note=t.value;keep()})});
w.querySelectorAll('.opt img').forEach(big)}
// ---- change orders
var pads={};
function drawCo(){var w=$('cos');if(!w)return;var h='';
D.change_orders.forEach(function(c){var a=A.co[c.id]||{};
h+='<div class="co"><h3>'+(c.number?'Change order '+esc(c.number)+': ':'')+esc(c.title)+'</h3>';
h+='<div class="row"><span class="amt">'+(c.amount===null?'No change in price':(c.amount<0?'Credit ':'')+money(Math.abs(c.amount)))+'</span>'+
(c.days?'<span class="tag">'+(c.days>0?'+':'')+c.days+' day'+(Math.abs(c.days)==1?'':'s')+'</span>':'')+
(c.status!=='Sent'?'<span class="tag '+esc(c.status)+'">'+esc(c.status)+(c.signed_by?' by '+esc(c.signed_by):'')+'</span>':'')+'</div>';
if(c.description)h+='<div class="pre">'+esc(c.description)+'</div>';
if(c.status==='Sent'){
h+='<div class="row"><button type="button" data-dec="Approved" data-co="'+c.id+'" class="'+(a.decision==='Approved'?'on':'')+'">Approve</button>'+
'<button type="button" data-dec="Declined" data-co="'+c.id+'" class="'+(a.decision==='Declined'?'on':'')+'">Decline</button></div>';
if(a.decision==='Approved'){h+='<div class="dim">Type your full name and sign in the box (with a finger, a pen or the mouse). '+
'By signing you approve this change order: '+esc(c.amount===null?'no change in price':money(c.amount))+(c.days?', '+(c.days>0?'+':'')+c.days+(Math.abs(c.days)==1?' day':' days'):'')+'.</div>'+
'<div class="row"><input type="text" data-name="'+c.id+'" placeholder="Your full name" value="'+esc(a.name||'')+'"></div>'+
'<canvas data-pad="'+c.id+'" width="1040" height="300"></canvas><div class="row noprint"><button type="button" data-clear="'+c.id+'">Clear the Signature</button></div>'}
if(a.decision)h+='<div class="row"><input type="text" data-conote="'+c.id+'" placeholder="A note for your builder (optional)" value="'+esc(a.note||'')+'"></div>'}
h+='</div>'});
w.innerHTML=h;
w.querySelectorAll('[data-dec]').forEach(function(b){b.addEventListener('click',function(){
var id=b.getAttribute('data-co');A.co[id]=A.co[id]||{};A.co[id].decision=b.getAttribute('data-dec');keep();drawCo();sum()})});
w.querySelectorAll('[data-name]').forEach(function(t){t.addEventListener('input',function(){
var id=t.getAttribute('data-name');A.co[id].name=t.value;keep();sum()})});
w.querySelectorAll('[data-conote]').forEach(function(t){t.addEventListener('input',function(){
var id=t.getAttribute('data-conote');A.co[id].note=t.value;keep()})});
w.querySelectorAll('[data-clear]').forEach(function(b){b.addEventListener('click',function(){
var id=b.getAttribute('data-clear');A.co[id].image='';keep();var c=w.querySelector('[data-pad="'+id+'"]');
c.getContext('2d').clearRect(0,0,c.width,c.height);sum()})});
w.querySelectorAll('canvas[data-pad]').forEach(pad)}
function pad(c){var id=c.getAttribute('data-pad'),x=c.getContext('2d'),down=false,inked=false;
x.lineWidth=5;x.lineCap='round';x.lineJoin='round';x.strokeStyle='#111';
if(A.co[id]&&A.co[id].image){var im=new Image();im.onload=function(){x.drawImage(im,0,0)};im.src=A.co[id].image}
function at(e){var r=c.getBoundingClientRect();return[(e.clientX-r.left)*c.width/r.width,(e.clientY-r.top)*c.height/r.height]}
c.addEventListener('pointerdown',function(e){down=true;c.setPointerCapture(e.pointerId);var p=at(e);x.beginPath();x.moveTo(p[0],p[1]);e.preventDefault()});
c.addEventListener('pointermove',function(e){if(!down)return;var p=at(e);x.lineTo(p[0],p[1]);x.stroke();inked=true;e.preventDefault()});
function up(){if(!down)return;down=false;if(inked){A.co[id].image=c.toDataURL('image/png');keep();sum()}}
c.addEventListener('pointerup',up);c.addEventListener('pointercancel',up)}
// ---- the rest
function big(img){img.addEventListener('click',function(e){e.preventDefault();var b=$('big');
b.firstChild.src=img.src;b.style.display='flex'})}
function sum(){var el=$('sumtxt');if(!el)return;var picked=0,need=0,allow=0,chosen=0,co=0,bad=[];
D.selections.forEach(function(s){var id=(A.sel[s.id]||{}).option||s.choice;need++;if(id){picked++;var o=opt(s,id);
if(o&&o.price!==null&&s.allowance!==null){allow+=s.allowance;chosen+=o.price}}});
D.change_orders.forEach(function(c){if(c.status!=='Sent')return;var a=A.co[c.id]||{};need++;if(a.decision)picked++;
if(a.decision==='Approved'){if(!(a.name||'').trim()||!a.image)bad.push((c.number||c.title));else co+=c.amount||0}});
var d=chosen-allow,t=picked+' of '+need+' answered';
if(allow||chosen)t+=' · Selections '+(d>0.004?money(d)+' over':d<-0.004?money(-d)+' under':'on')+' the allowances';
if(co)t+=' · Change orders '+money(co);
el.textContent=t;var w=$('sumwarn');w.textContent=bad.length?'Type your name and sign to approve: '+bad.join(', '):'';
$('send').disabled=!!bad.length||!picked}
function reply(){var r={kind:'quantisheet-homeowner-reply',v:1,packet:D.packet,made:D.made,
project:D.project,from:($('from').value||'').trim(),at:new Date().toISOString(),agent:navigator.userAgent,
questions:($('questions').value||'').trim(),selections:[],change_orders:[]};
D.selections.forEach(function(s){var a=A.sel[s.id];if(a&&a.option)r.selections.push({id:s.id,h:s.h,option:a.option,note:a.note||''})});
D.change_orders.forEach(function(c){var a=A.co[c.id];if(c.status==='Sent'&&a&&a.decision)r.change_orders.push({id:c.id,h:c.h,
decision:a.decision,name:a.name||'',image:a.decision==='Approved'?a.image||'':'',note:a.note||''})});return r}
function hex(buf){return Array.prototype.map.call(new Uint8Array(buf),function(b){return('0'+b.toString(16)).slice(-2)}).join('')}
async function send(){var r=reply();if(!r.from){$('sumwarn').textContent='Type your name above Send My Answers.';$('from').focus();return}
var raw=JSON.stringify(r);try{if(window.crypto&&crypto.subtle){r.seal=hex(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(raw)))}}catch(e){}
var text=JSON.stringify(r),name=('Reply - '+D.project).replace(/[\\/:*?"<>|]+/g,' ').slice(0,80)+'.qsreply.json';
var blob=new Blob([text],{type:'application/json'}),file=null;
try{file=new File([blob],name,{type:'application/json'})}catch(e){}
var shared=false;
if(file&&navigator.canShare&&navigator.canShare({files:[file]})){try{await navigator.share({files:[file],title:name});shared=true}catch(e){}}
if(!shared){var a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=name;document.body.appendChild(a);a.click();
setTimeout(function(){URL.revokeObjectURL(a.href);a.remove()},4000)}
A.sent=new Date().toISOString();keep();
var m=$('sent');m.innerHTML='Your answers are saved in <b>'+esc(name)+'</b>'+(shared?'':' (in your Downloads)')+'. '+
(D.company.email?'<a id="mail" href="mailto:'+encodeURIComponent(D.company.email).replace('%40','@')+'?subject='+
encodeURIComponent('My answers: '+D.project)+'&body='+encodeURIComponent('Hi,\n\nMy answers for '+D.project+' are in the attached file ('+name+').\n\n'+r.from)+
'">Email it to '+esc(D.company.name||D.company.email)+'</a> and attach the file.':'Send the file to your builder.')}
function init(){drawSel();drawCo();$('from').value=A.from||D.client||'';$('questions').value=A.questions||'';
$('from').addEventListener('input',function(){A.from=$('from').value;keep()});
$('questions').addEventListener('input',function(){A.questions=$('questions').value;keep()});
$('send').addEventListener('click',send);$('print').addEventListener('click',function(){window.print()});
document.querySelectorAll('.photos img').forEach(big);$('big').addEventListener('click',function(){this.style.display='none'});sum()}
init()})();
"""


def _sched_rows(d):
    rows = []
    for x in d["schedule"]:
        when = " – ".join(v for v in (_nice(x["start"]), _nice(x["finish"]))
                          if v)
        rows.append(f"<tr><td>{_e(x['what'])}"
                    + (f"<div class='dim'>{_e(x['note'])}</div>"
                       if x["note"] else "")
                    + f"</td><td>{_e(when)}</td><td><span class='tag "
                    f"{_e(x['status'])}'>{_e(x['status'])}</span></td></tr>")
    return "".join(rows)


def _nice(iso):
    if not iso:
        return ""
    d = _dt.date.fromisoformat(iso)
    return f"{d.strftime('%b')} {d.day}, {d.year}"


def _days(n):
    return f"{n:+d} day" + ("" if abs(n) == 1 else "s")


def _when(iso):
    """"2026-12-12T17:42:16.841Z" -> "Dec 12, 2026 17:42 UTC"."""
    t = str(iso or "")
    try:
        d = _dt.datetime.fromisoformat(t.replace("Z", "+00:00"))
    except ValueError:
        return t
    z = " UTC" if d.utcoffset() == _dt.timedelta(0) else ""
    return f"{d.strftime('%b')} {d.day}, {d.year} {d.strftime('%H:%M')}{z}"


def _money(v):
    if v is None:
        return ""
    return ("-" if v < 0 else "") + f"${c2(abs(v)):,.2f}"


def page_html(p, company=None, today=None):
    """The whole packet file as text."""
    c = dict(company or {})
    d = packet_data(p, c, today)
    name = d["company"]["name"]
    logo = _logo(c.get("logo"))
    head = (f'<img src="{logo}" alt="{_e(name)} logo">' if logo else "") + \
        f"<div><h1>{_e(d['project'])}</h1><p>" + _e(" · ".join(
            x for x in (d["client"], d["address"], name) if x)) + "</p></div>"
    nav, parts = [], []
    if d["welcome"]:
        parts.append(f"<section><div class='pre'>{_e(d['welcome'])}</div>"
                     "</section>")
    if d["selections"]:
        nav.append(("sel", "Selections"))
        parts.append("<section id='sel'><h2>Selections</h2><div class='dim'>"
                     "Pick one option for each. The difference from the "
                     "allowance is shown under each price.</div>"
                     "<div id='sels'></div></section>")
    if d["change_orders"]:
        nav.append(("co", "Change orders"))
        parts.append("<section id='co'><h2>Change orders</h2>"
                     "<div id='cos'></div></section>")
    if d["schedule"]:
        nav.append(("sch", "Schedule"))
        parts.append("<section id='sch'><h2>Schedule</h2><table><thead><tr>"
                     "<th>What</th><th>When</th><th>Status</th></tr></thead>"
                     f"<tbody>{_sched_rows(d)}</tbody></table></section>")
    if d["updates"]:
        nav.append(("up", "Updates"))
        ups = "".join(
            f"<div class='upd'><h3>{_e(_nice(u['date']) or 'Update')}</h3>"
            + (f"<div class='pre'>{_e(u['text'])}</div>" if u["text"] else "")
            + ("<div class='photos'>" + "".join(
                f"<img alt='Job photo' src='{x}'>" for x in u["photos"])
               + "</div>" if u["photos"] else "") + "</div>"
            for u in d["updates"])
        parts.append(f"<section id='up'><h2>Updates</h2>{ups}</section>")
    if d["payments"] or d["pay_how"]:
        nav.append(("pay", "Payments"))
        rows = "".join(
            f"<tr><td>{_e(x['what'])}</td><td>{_e(_nice(x['due']))}</td>"
            f"<td class='n'>{_e(_money(x['amount']))}</td><td><span "
            f"class='tag {_e(x['status'])}'>{_e(x['status'])}</span></td>"
            "</tr>" for x in d["payments"])
        parts.append(
            "<section id='pay'><h2>Payments</h2>"
            + ("<table><thead><tr><th>For</th><th>Due</th><th class='n'>"
               f"Amount</th><th></th></tr></thead><tbody>{rows}</tbody>"
               "</table>" if rows else "")
            + (f"<h3 style='margin-top:12px'>How to pay</h3><div class='pre'>"
               f"{_e(d['pay_how'])}</div>" if d["pay_how"] else "")
            + "<div class='dim' style='margin-top:8px'>Payments are not "
            "taken on this page.</div></section>")
    asks = bool(d["selections"] or any(x["status"] == "Sent"
                                       for x in d["change_orders"]))
    parts.append(
        "<section id='send-sec'><h2>" + ("Send my answers" if asks else
                                          "Questions") + "</h2>"
        "<label class='dim' for='questions'>Questions or anything else for "
        "your builder (optional)</label><textarea id='questions'></textarea>"
        "<label class='dim' for='from'>Your name</label>"
        "<input type='text' id='from' autocomplete='name'>"
        "<div class='row'><button type='button' class='main' id='send'>Send "
        "My Answers</button><button type='button' id='print'>Print</button>"
        "</div><div id='sent' class='ok'></div><div class='dim'>Your answers "
        "are kept in this browser until you send them, so you can close the "
        "page and come back. Sending saves a small reply file for your "
        "builder; nothing is uploaded anywhere.</div></section>")
    contact = [x for x in (d["company"]["phone"], d["company"]["email"],
                           d["company"]["address"],
                           ("License " + d["company"]["license"])
                           if d["company"]["license"] else "") if x]
    foot = (f"<p>{_e(name)}" + (" · " if name and contact else "")
            + _e(" · ".join(contact)) + "</p>" if name or contact else "")
    foot += ("<p>Made " + _e(_nice(d["made"])) + " with QuantiSheet. This "
             "page works without the internet. Approving a change order here "
             "is a simple electronic signature: your typed name and the "
             "signature you draw, with the time.</p>")
    navh = ("<nav>" + "".join(f"<a href='#{k}'>{_e(t)}</a>" for k, t in nav)
            + "</nav>") if len(nav) > 1 else ""
    title = d["project"] + (f" - {name}" if name else "")
    return (
        "<!DOCTYPE html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">"
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<meta name="referrer" content="no-referrer">'
        "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src "
        "'none'; img-src data: blob:; style-src 'unsafe-inline'; script-src "
        "'unsafe-inline'; connect-src 'none'; form-action 'none'\">"
        f"<title>{_e(title)}</title><style>"
        f"{PAGE_CSS % {'color': color(p['color'])}}</style></head><body>"
        f"<header><div class='in'>{head}</div></header><main><div class='in'>"
        f"{navh}{''.join(parts)}</div></main><footer>{foot}</footer>"
        + ("<div id='sum'><div class='in'><span id='sumtxt'></span>"
           "<span id='sumwarn' class='warn'></span></div></div>" if asks
           else "<div style='display:none'><span id='sumtxt'></span><span "
           "id='sumwarn'></span></div>")
        + "<div id='big'><img alt=''></div>"
        f"<script type='application/json' id='qs-packet'>{_json(d)}</script>"
        f"<script>{PAGE_JS}</script></body></html>\n")


def make(pid, out_path, company=None, today=None):
    """Write the packet file for packet `pid`. Change orders still in Draft
    stay out; those marked Sent are asked. Returns {path, bytes, asks}."""
    p = get(pid)
    text = page_html(p, company, today)
    data = text.encode("utf-8")
    if len(data) > PACKET_BYTES:
        raise PacketError(f"The packet would be {len(data) // 1_000_000} MB "
                          "with its photos; take some photos out (up to "
                          f"{PACKET_BYTES // 1_000_000} MB can be emailed "
                          "reliably).")
    out_path = os.path.abspath(str(out_path))
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    with open(out_path, "wb") as f:
        f.write(data)
    data_ = _read()
    for x in data_["items"]:
        if x.get("id") == pid:
            x["made"] = (today or _dt.date.today()).isoformat()
    _write(data_)
    w = waiting(p)
    return {"path": out_path, "bytes": len(data),
            "asks": w["selections"] + w["change_orders"],
            "drafts": sum(1 for c in p["change_orders"]
                          if c["status"] == "Draft")}


def file_name(p):
    base = re.sub(r'[\x00-\x1f<>:"/\\|?*]+', " ", p["project"] or "Project")
    return " ".join(base.split())[:80] + " - Homeowner Packet.html"


# ---- the reply --------------------------------------------------------------

def read_reply(raw):
    """The reply file's text (or bytes) -> the reply as data. PacketError
    when it isn't a QuantiSheet reply."""
    if isinstance(raw, (bytes, bytearray)):
        if len(raw) > REPLY_BYTES:
            raise PacketError("That file is too large to be a reply.")
        raw = bytes(raw).decode("utf-8", "replace")
    if len(raw) > REPLY_BYTES:
        raise PacketError("That file is too large to be a reply.")
    try:
        r = json.loads(raw)
    except ValueError:
        raise PacketError("That file isn't a homeowner's reply (it should "
                          "end in .qsreply.json).") from None
    if not isinstance(r, dict) or r.get("kind") != REPLY_KIND:
        raise PacketError("That file isn't a homeowner's reply (it should "
                          "end in .qsreply.json).")
    seal = str(r.pop("seal", "") or "")
    # the page sealed the reply's text before adding the seal
    r["_seal_ok"] = None
    if seal:
        body = json.dumps({k: v for k, v in r.items() if k != "_seal_ok"},
                          ensure_ascii=False, separators=(",", ":"))
        r["_seal_ok"] = hashlib.sha256(body.encode("utf-8")).hexdigest() \
            == seal
    r["_seal"] = seal
    return r


def apply_reply(raw, today=None):
    """Bring a reply into its packet. Each answer is applied only when the
    item is still the one sent (its fingerprint matches) and isn't already
    decided; the rest is listed in `skipped` with why. Returns {packet,
    applied, skipped, questions, from, seal_ok}."""
    r = read_reply(raw)
    pid = str(r.get("packet") or "")
    data = _read()
    raw_p = next((x for x in data["items"] if x.get("id") == pid), None)
    if raw_p is None:
        raise PacketError("This reply is for a packet that isn't on this "
                          "computer" + (f" (\"{_t(r.get('project'))}\")"
                                        if r.get("project") else "") + ".")
    p = clean(raw_p)
    who = _t(r.get("from"), 200) or "the homeowner"
    at = _t(r.get("at"), 40)
    agent = _t(r.get("agent"), 400)
    applied, skipped = [], []
    sels = {s["id"]: s for s in p["selections"]}
    for a in (r.get("selections") or [])[:MAX_ITEMS]:
        if not isinstance(a, dict):
            continue
        s = sels.get(str(a.get("id")))
        if s is None:
            skipped.append("A selection that has since been removed")
            continue
        label = s["category"] + (f" ({s['location']})" if s["location"]
                                 else "")
        if fingerprint("sel", s) != str(a.get("h") or ""):
            skipped.append(f"{label}: its options or prices changed after "
                           "the packet was sent; send a new packet")
            continue
        ch = _choice({"option": a.get("option"), "note": a.get("note"),
                      "by": who, "at": at}, s)
        if ch is None:
            skipped.append(f"{label}: the option picked isn't in it")
            continue
        if s["choice"] and s["choice"]["option"] == ch["option"]:
            continue
        s["choice"] = ch
        applied.append(f"{label}: {ch['name']}"
                       + (f" ({_money(ch['price'])})"
                          if ch["price"] is not None else ""))
    cos = {c["id"]: c for c in p["change_orders"]}
    for a in (r.get("change_orders") or [])[:MAX_ITEMS]:
        if not isinstance(a, dict):
            continue
        c = cos.get(str(a.get("id")))
        if c is None:
            skipped.append("A change order that has since been removed")
            continue
        label = "Change order " + (c["number"] or c["title"])
        if fingerprint("co", c) != str(a.get("h") or ""):
            skipped.append(f"{label}: its words, amount or days changed "
                           "after the packet was sent; send it again")
            continue
        if c["status"] in ("Approved", "Declined", "Void"):
            skipped.append(f"{label}: already {c['status'].lower()}")
            continue
        if c["status"] != "Sent":
            skipped.append(f"{label}: not sent for signature")
            continue
        dec = "Declined" if a.get("decision") == "Declined" else "Approved"
        name = _t(a.get("name"), 200)
        img = str(a.get("image") or "")
        if dec == "Approved" and (not name or not img.startswith(
                "data:image/png;base64,") or len(img) > SIG_BYTES):
            skipped.append(f"{label}: approved without a typed name and a "
                           "signature, so it wasn't applied")
            continue
        c["status"] = dec
        c["signed"] = {"name": name or who, "at": at, "image":
                       img if dec == "Approved" else "", "agent": agent,
                       "seal": fingerprint("co", c), "decision": dec,
                       "note": _long(a.get("note"), 2000)}
        applied.append(f"{label}: {dec.lower()} by {name or who}")
    q = _long(r.get("questions"), 6000)
    p["replies"].append({"at": _dt.datetime.now().replace(microsecond=0)
                         .isoformat(sep=" "), "from": who, "sent": at,
                         "seal": r["_seal"][:64],
                         "applied": applied, "skipped": skipped,
                         "questions": q})
    data["items"][data["items"].index(raw_p)] = p
    _write(data)
    return {"packet": p, "applied": applied, "skipped": skipped,
            "questions": q, "from": who, "seal_ok": r["_seal_ok"]}


# ---- the decisions PDF --------------------------------------------------------

def decisions_pdf(pid, out_path, company=None):
    """One PDF of what the homeowner decided: each selection with the
    option chosen and the allowance difference, each change order with
    its decision, the typed name, the drawn signature, when and in what
    browser, and the totals. Returns the path."""
    import fitz
    p = get(pid)
    c = dict(company or {})
    doc = fitz.open()
    W, H, M = 612, 792, 54
    page = [None]
    y = [0]
    font = "helv"
    bold = "hebo"

    def new_page():
        page[0] = doc.new_page(width=W, height=H)
        y[0] = M

    def need(h):
        if page[0] is None or y[0] + h > H - M:
            new_page()

    def line(text, size=10, f=font, color=(0, 0, 0), gap=4, indent=0):
        text = str(text or "")
        width = W - 2 * M - indent
        words, cur, out = text.split(), "", []
        for para in text.split("\n"):
            words, cur = para.split(), ""
            for wd in words:
                t = (cur + " " + wd).strip()
                if fitz.get_text_length(t, fontname=f, fontsize=size) > width \
                        and cur:
                    out.append(cur)
                    cur = wd
                else:
                    cur = t
            out.append(cur)
        for ln in out:
            need(size + gap)
            page[0].insert_text((M + indent, y[0] + size), ln, fontsize=size,
                                fontname=f, color=color)
            y[0] += size + gap

    def rule():
        need(10)
        page[0].draw_line((M, y[0] + 3), (W - M, y[0] + 3),
                          color=(.75, .75, .75), width=.6)
        y[0] += 10

    new_page()
    line(c.get("name") or "", 11, bold, (.25, .25, .25))
    line("Homeowner decisions", 18, bold, gap=6)
    line(" · ".join(x for x in (p["project"], p["client"], p["address"])
                    if x), 11)
    line("Printed " + _nice(_dt.date.today().isoformat()), 9,
         color=(.35, .35, .35), gap=10)
    t = totals(p)
    if p["selections"]:
        line("Selections", 14, bold, gap=6)
        for s in p["selections"]:
            rule()
            line(s["category"] + (f" · {s['location']}" if s["location"]
                                  else ""), 11, bold)
            if s["choice"]:
                ch = s["choice"]
                bits = [f"Chosen: {ch['name']}"]
                if ch["price"] is not None:
                    bits.append(_money(ch["price"]))
                if s["allowance"] is not None and ch["price"] is not None:
                    dif = ch["price"] - s["allowance"]
                    bits.append(f"allowance {_money(s['allowance'])}, "
                                + (f"{_money(dif)} over" if dif > 0.004 else
                                   f"{_money(-dif)} under" if dif < -0.004
                                   else "on the allowance"))
                line(" · ".join(bits), 10)
                line(f"By {ch['by'] or 'the homeowner'}"
                     + (f", {_when(ch['at'])}" if ch["at"] else ""), 9,
                     color=(.35, .35, .35))
                if ch["note"]:
                    line("Note: " + ch["note"], 9)
            else:
                line("Not chosen yet" + (f" (allowance "
                                         f"{_money(s['allowance'])})"
                                         if s["allowance"] is not None
                                         else ""), 10, color=(.6, .2, .1))
        y[0] += 6
    if p["change_orders"]:
        line("Change orders", 14, bold, gap=6)
        for co in p["change_orders"]:
            rule()
            line((f"Change order {co['number']}: " if co["number"] else "")
                 + co["title"], 11, bold)
            bits = ["No change in price" if co["amount"] is None
                    else _money(co["amount"])]
            if co["days"]:
                bits.append(_days(co["days"]))
            bits.append(co["status"])
            line(" · ".join(bits), 10)
            if co["description"]:
                line(co["description"], 9, indent=0)
            s = co["signed"]
            if s:
                line(f"{s['decision']} by {s['name']}" +
                     (f" on {_when(s['at'])}" if s["at"] else ""), 10, bold)
                if s["image"]:
                    try:
                        png = base64.b64decode(s["image"].split(",", 1)[1])
                        need(64)
                        page[0].insert_image(
                            fitz.Rect(M, y[0], M + 200, y[0] + 58),
                            stream=png, keep_proportion=True)
                        page[0].draw_line((M, y[0] + 60),
                                          (M + 220, y[0] + 60),
                                          color=(0, 0, 0), width=.6)
                        y[0] += 66
                    except Exception:                     # noqa: BLE001
                        line("(the drawn signature could not be shown)", 8)
                if s["note"]:
                    line("Note: " + s["note"], 9)
                line(f"Fingerprint of the change order signed: {s['seal']}"
                     + (f" · Browser: {s['agent'][:120]}" if s["agent"]
                        else ""), 7, color=(.35, .35, .35))
        y[0] += 6
    rule()
    line("Totals", 14, bold, gap=6)
    if t["picked"]:
        line(f"Selections chosen: {t['picked']} of {t['selections']} · "
             f"allowances {_money(t['allowance'])}, chosen "
             f"{_money(t['chosen'])}, difference "
             f"{_money(t['difference'])}", 10)
    line(f"Approved change orders: {_money(t['approved'])}"
         + (f", {_days(t['days'])}" if t["days"] else ""), 10)
    if t.get("new_contract") is not None:
        line(f"Contract {_money(t['contract'])} → with these "
             f"{_money(t['new_contract'])}", 10, bold)
    y[0] += 8
    line("Signatures here are simple electronic signatures: the name the "
         "homeowner typed and the signature they drew in the homeowner "
         "packet, with the time and browser it was sent from. The "
         "fingerprint shows which wording was approved.", 8,
         color=(.35, .35, .35))
    out_path = os.path.abspath(str(out_path))
    doc.save(out_path, garbage=3, deflate=True)
    doc.close()
    return out_path
