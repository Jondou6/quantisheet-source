"""Client selections (Dec 12): for each job,
the finishes the client still has to pick - cabinets, tile, faucets,
light fixtures - each against its allowance, with the options offered,
a picture of each, the one picked, and the client's approval.

    Item     a room and a thing to pick (Kitchen - Faucet), its allowance,
             how many (qty, unit), the date it must be picked by
    Options  what's offered: name, maker, model, price each, a link, a
             picture (shrunk and kept with the item, so it travels to a
             phone), notes
    Chosen   the option picked; cost = price x qty; over or under the
             allowance = cost - allowance
    Status   Open -> Chosen -> Approved (client's name and the time) ->
             Ordered -> Installed

What it gives you: the over/under for the whole job, what's late (past
its pick-by date and not approved), a client sheet PDF to review and
sign, a CSV, and the overages (and credits) as estimate lines for the
change order.

Kept in the data folder (in the browser, its own storage). Nothing here
makes a network call.
"""
import base64
import csv
import datetime as dt
import json
import os
import uuid
from decimal import Decimal, InvalidOperation

from .estimating import _io
from .dmoney import c2 as _c2

FILE = "selections.json"
KIND = "quantisheet-selections"
STATUSES = ("Open", "Chosen", "Approved", "Ordered", "Installed")
MAX_ITEMS = 2000
MAX_OPTIONS = 12
THUMB_PX = 360

STARTERS = {
    "Kitchen": ["Cabinets", "Cabinet hardware", "Countertops", "Sink",
                "Faucet", "Backsplash tile", "Appliances", "Pendant lights",
                "Flooring"],
    "Bathroom": ["Vanity", "Vanity top", "Faucets", "Toilet",
                 "Shower or tub", "Shower valve and trim", "Floor tile",
                 "Wall tile", "Mirror", "Light fixture", "Accessories"],
    "Whole house": ["Flooring", "Interior paint colors", "Interior doors",
                    "Door hardware", "Trim profile", "Light fixtures",
                    "Plumbing fixtures", "Exterior paint colors",
                    "Roofing", "Windows"],
}


class SelectionError(ValueError):
    pass


def default_path():
    return _io.data_file(FILE)


def blank():
    return {"kind": KIND, "version": 1, "next": 1, "jobs": [], "items": []}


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


# ---- numbers ---------------------------------------------------------------

def money(v, what="Amount"):
    t = str(v if v is not None else "").replace(",", "").replace(
        "$", "").strip()
    if not t:
        return Decimal(0)
    neg = t.startswith("(") and t.endswith(")")
    try:
        d = Decimal(t.strip("()"))
    except InvalidOperation:
        raise SelectionError(f"{what}: can't read {str(v).strip()!r} as "
                             "an amount")
    if not d.is_finite() or abs(d) > Decimal("1e9"):
        raise SelectionError(f"{what}: {str(v).strip()!r} is out of range")
    d = -d if neg else d
    if d < 0:
        raise SelectionError(f"{what} can't be negative")
    return d.quantize(Decimal("0.01"))


def qty_of(v):
    t = str(v if v is not None else "").replace(",", "").strip()
    if not t:
        return Decimal(1)
    try:
        d = Decimal(t)
    except InvalidOperation:
        raise SelectionError(f"Quantity: can't read {t!r} as a number")
    if not d.is_finite() or d <= 0 or d > Decimal("1e7"):
        raise SelectionError("Quantity must be more than 0")
    return d.normalize() if d == d.to_integral() else d


def fmt(d, sign=False):
    if d is None:
        return ""
    d = Decimal(d)
    s = f"${_c2(abs(d)):,.2f}"
    if d < 0:
        return "-" + s
    return ("+" + s) if sign and d > 0 else s


def _date(v):
    t = str(v or "").strip()
    if not t:
        return ""
    try:
        return dt.date.fromisoformat(t[:10]).isoformat()
    except ValueError:
        raise SelectionError(f"Pick-by date: can't read {t!r} "
                             "(use 2026-03-15)")


def _text(v, n=120):
    return " ".join(str(v or "").split())[:n]


# ---- jobs and items ----------------------------------------------------------

def add_job(store, name):
    name = _text(name, 80)
    if not name:
        raise SelectionError("Name the job.")
    if name.lower() in (j.lower() for j in store["jobs"]):
        raise SelectionError(f"{name} is already a job.")
    store["jobs"].append(name)
    return name


def items_of(store, job):
    return [i for i in store["items"] if i["job"] == job]


def item(store, sid):
    for i in store["items"]:
        if i["id"] == sid:
            return i
    raise SelectionError("That selection is gone.")


def add_item(store, job, room, category, allowance=0, qty=1, unit="ea",
             due="", notes=""):
    if job not in store["jobs"]:
        add_job(store, job)
    room, category = _text(room, 60), _text(category, 80)
    if not category:
        raise SelectionError("Say what is to be picked (e.g. Faucet).")
    if len(store["items"]) >= MAX_ITEMS:
        raise SelectionError(f"At most {MAX_ITEMS} selections.")
    it = {"id": uuid.uuid4().hex[:12],
          "number": f"SEL-{int(store.get('next') or 1):03d}",
          "job": job, "room": room, "category": category,
          "allowance": str(money(allowance, "Allowance")),
          "qty": str(qty_of(qty)), "unit": _text(unit, 10) or "ea",
          "due": _date(due), "notes": str(notes or "")[:2000],
          "status": "Open", "options": [], "chosen": "",
          "approved_by": "", "approved_at": ""}
    store["next"] = int(store.get("next") or 1) + 1
    store["items"].append(it)
    return it


def update_item(store, sid, **kw):
    it = item(store, sid)
    new = dict(it)
    if "room" in kw:
        new["room"] = _text(kw["room"], 60)
    if "category" in kw:
        new["category"] = _text(kw["category"], 80)
        if not new["category"]:
            raise SelectionError("Say what is to be picked.")
    if "allowance" in kw:
        new["allowance"] = str(money(kw["allowance"], "Allowance"))
    if "qty" in kw:
        new["qty"] = str(qty_of(kw["qty"]))
    if "unit" in kw:
        new["unit"] = _text(kw["unit"], 10) or "ea"
    if "due" in kw:
        new["due"] = _date(kw["due"])
    if "notes" in kw:
        new["notes"] = str(kw["notes"] or "")[:2000]
    changed_cost = new["qty"] != it["qty"]
    it.update(new)
    if changed_cost and it["status"] in ("Approved",):
        _unapprove(it)
    return it


def remove_item(store, sid):
    it = item(store, sid)
    store["items"].remove(it)
    return it


def add_starter(store, job, which, room=None):
    """The usual list for a kitchen, a bathroom or a whole house; items
    already on the job (same room and thing) are skipped."""
    if which not in STARTERS:
        raise SelectionError(f"No starter list called {which}.")
    room = _text(room if room is not None else which, 60)
    have = {(i["room"].lower(), i["category"].lower())
            for i in items_of(store, job)}
    out = []
    for cat in STARTERS[which]:
        if (room.lower(), cat.lower()) not in have:
            out.append(add_item(store, job, room, cat))
    return out


# ---- options ------------------------------------------------------------------

def option(it, oid):
    for o in it["options"]:
        if o["id"] == oid:
            return o
    raise SelectionError("That option is gone.")


def _clean_option(name, price, maker, model, link, notes):
    name = _text(name, 100)
    if not name:
        raise SelectionError("Name the option.")
    link = str(link or "").strip()[:500]
    if link and not link.lower().startswith(("http://", "https://")):
        link = "https://" + link
    return {"name": name, "price": str(money(price, "Price")),
            "maker": _text(maker, 60), "model": _text(model, 60),
            "link": link, "notes": str(notes or "")[:1000]}


def add_option(store, sid, name, price=0, maker="", model="", link="",
               notes="", picture=""):
    it = item(store, sid)
    if len(it["options"]) >= MAX_OPTIONS:
        raise SelectionError(f"At most {MAX_OPTIONS} options for one "
                             "selection.")
    o = _clean_option(name, price, maker, model, link, notes)
    o["id"] = uuid.uuid4().hex[:8]
    o["picture"] = picture or ""
    it["options"].append(o)
    return o


def update_option(store, sid, oid, name, price=0, maker="", model="",
                  link="", notes="", picture=None):
    it = item(store, sid)
    o = option(it, oid)
    new = _clean_option(name, price, maker, model, link, notes)
    if it["chosen"] == oid and new["price"] != o["price"] and \
            it["status"] != "Chosen" and it["status"] != "Open":
        _unapprove(it)
    o.update(new)
    if picture is not None:
        o["picture"] = picture
    return o


def remove_option(store, sid, oid):
    it = item(store, sid)
    o = option(it, oid)
    it["options"].remove(o)
    if it["chosen"] == oid:
        it["chosen"] = ""
        _unapprove(it)
        it["status"] = "Open"
    return o


def picture(path):
    """A picture file as a small JPEG (base64), short side about 360 px,
    so it can be kept with the selection and shown on any device."""
    import pymupdf
    try:
        pix = pymupdf.Pixmap(path)
    except Exception as e:                                # noqa: BLE001
        raise SelectionError(f"Can't read that picture: {e}")
    if pix.alpha or pix.n > 3:
        pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
        if pix.alpha:
            pix = pymupdf.Pixmap(pix, 0)
    while max(pix.width, pix.height) > THUMB_PX * 2:
        pix.shrink(1)
    return base64.b64encode(pix.tobytes("jpeg", jpg_quality=80)).decode()


def picture_bytes(o):
    try:
        return base64.b64decode(o.get("picture") or "") or None
    except (ValueError, TypeError):
        return None


# ---- picking and approving -------------------------------------------------------

def _unapprove(it):
    it["approved_by"] = it["approved_at"] = ""
    if it["status"] in ("Approved", "Ordered", "Installed"):
        it["status"] = "Chosen" if it["chosen"] else "Open"


def choose(store, sid, oid):
    it = item(store, sid)
    if oid:
        option(it, oid)
    if it["chosen"] != oid:
        it["chosen"] = oid or ""
        _unapprove(it)
    it["status"] = "Chosen" if it["chosen"] else "Open"
    return it


def approve(store, sid, by, now=None):
    it = item(store, sid)
    if not it["chosen"]:
        raise SelectionError(f"{it['number']}: pick an option first.")
    by = _text(by, 80)
    if not by:
        raise SelectionError("Type the name of the client who approved it.")
    now = now or dt.datetime.now()
    it["approved_by"] = by
    it["approved_at"] = now.replace(microsecond=0).isoformat()
    it["status"] = "Approved"
    return it


def set_status(store, sid, status):
    it = item(store, sid)
    if status not in STATUSES:
        raise SelectionError(f"No status called {status}.")
    if status in ("Ordered", "Installed") and not it["approved_by"]:
        raise SelectionError(f"{it['number']}: the client hasn't "
                             "approved it yet.")
    if status == "Approved":
        raise SelectionError("Use Client Approved to approve.")
    if status in ("Open", "Chosen"):
        return choose(store, sid, it["chosen"] if status == "Chosen"
                      else "")
    it["status"] = status
    return it


# ---- money -------------------------------------------------------------------

def chosen(it):
    if not it["chosen"]:
        return None
    try:
        return option(it, it["chosen"])
    except SelectionError:
        return None


def cost(it):
    o = chosen(it)
    if o is None:
        return None
    return (Decimal(o["price"]) * Decimal(it["qty"])).quantize(
        Decimal("0.01"))


def difference(it):
    c = cost(it)
    return None if c is None else c - Decimal(it["allowance"])


def late(it, today=None):
    today = today or dt.date.today()
    return bool(it["due"]) and it["status"] in ("Open", "Chosen") and \
        dt.date.fromisoformat(it["due"]) < today


def summary(store, job, today=None):
    rows = items_of(store, job)
    allow = sum((Decimal(i["allowance"]) for i in rows), Decimal(0))
    picked = [i for i in rows if cost(i) is not None]
    over = sum((difference(i) for i in picked if difference(i) > 0),
               Decimal(0))
    under = sum((-difference(i) for i in picked if difference(i) < 0),
                Decimal(0))
    count = {s: sum(1 for i in rows if i["status"] == s) for s in STATUSES}
    return {"items": len(rows), "allowance": allow,
            "chosen": sum((cost(i) for i in picked), Decimal(0)),
            "allowance_picked": sum((Decimal(i["allowance"])
                                     for i in picked), Decimal(0)),
            "over": over, "under": under, "net": over - under,
            "count": count,
            "late": [i for i in rows if late(i, today)],
            "to_approve": [i for i in rows if i["status"] == "Chosen"]}


def summary_text(store, job, today=None):
    s = summary(store, job, today)
    if not s["items"]:
        return "No selections yet: Add Item or Starter List."
    c = s["count"]
    bits = [f"{s['items']} selections: {c['Open']} open, {c['Chosen']} "
            f"waiting for approval, {c['Approved'] + c['Ordered'] + c['Installed']}"
            " approved."]
    bits.append(f"Allowances {fmt(s['allowance'])}; picked so far "
                f"{fmt(s['chosen'])} against {fmt(s['allowance_picked'])}"
                f" - net {fmt(s['net'], True)} "
                f"({fmt(s['over'])} over, {fmt(s['under'])} under).")
    if s["late"]:
        bits.append("Late: " + ", ".join(
            f"{i['room']} {i['category']} (due {i['due']})".strip()
            for i in s["late"][:6]) + ("…" if len(s["late"]) > 6 else "") +
            ".")
    return " ".join(bits)


def estimate_lines(store, job, approved_only=True):
    """Each picked selection that is over or under its allowance, as an
    estimate line (an overage is a cost, a credit is negative) - the
    change order for the client's choices."""
    from .estimate_lines import new_line
    out = []
    for it in items_of(store, job):
        d = difference(it)
        if d is None or d == 0:
            continue
        if approved_only and not it["approved_by"]:
            continue
        o = chosen(it)
        what = " - ".join(x for x in (it["room"], it["category"]) if x)
        out.append(new_line(
            f"Selection {it['number']} {what}: {o['name']} "
            f"({'over' if d > 0 else 'under'} the {fmt(it['allowance'])} "
            "allowance)", 1, "ls", "", "", mat=str(d),
            source="Selections",
            note=(f"{fmt(o['price'])} x {it['qty']} {it['unit']}"
                  + (f"; approved by {it['approved_by']}"
                     if it["approved_by"] else ""))))
    return out


# ---- outputs -------------------------------------------------------------------

HEAD = ["Number", "Room", "Item", "Allowance", "Qty", "Unit", "Chosen",
        "Maker", "Model", "Price each", "Cost", "Over/under", "Pick by",
        "Status", "Approved by", "Approved at", "Options offered", "Link"]


def _safe_cell(c):
    c = str(c)
    return "'" + c if c[:1] in "=+-@\t\r" else c


def export_csv(store, job, path):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(HEAD)
        for it in items_of(store, job):
            o = chosen(it) or {}
            d = difference(it)
            w.writerow([_safe_cell(c) for c in (
                it["number"], it["room"], it["category"], it["allowance"],
                it["qty"], it["unit"], o.get("name", ""),
                o.get("maker", ""), o.get("model", ""), o.get("price", ""),
                "" if cost(it) is None else str(cost(it)),
                "" if d is None else str(d), it["due"], it["status"],
                it["approved_by"], it["approved_at"].replace("T", " "),
                "; ".join(f"{x['name']} {fmt(x['price'])}"
                          for x in it["options"]), o.get("link", ""))])
    return path


def client_pdf(store, job, path, comp=None, today=None):
    """The client's selections sheet: every room's picks, the options,
    pictures, each against its allowance, the totals, and lines to sign."""
    from .service.pdfdoc import INK, LEFT, RIGHT, Sheet
    import pymupdf
    rows = items_of(store, job)
    s = summary(store, job, today)
    sheet = Sheet("Selections", comp, subtitle=job)
    sheet.y += 8
    sheet.text(LEFT, sheet.y + 8, f"Allowances {fmt(s['allowance'])}    "
               f"Picked {fmt(s['chosen'])} against "
               f"{fmt(s['allowance_picked'])}    Net "
               f"{fmt(s['net'], True)}", 10, bold=True)
    sheet.y += 22
    room, n = None, 0
    for it in sorted(rows, key=lambda i: (i["room"].lower(),
                                          i["number"])):
        if it["room"] != room:
            room = it["room"]
            n += 1
            sheet.section(f"{n:02d}", room or "General")
            sheet.y += 6
        o = chosen(it)
        pic = picture_bytes(o) if o else None
        h = 74 if pic else 46
        sheet.need(h + 10)
        top = sheet.y
        x = LEFT
        if pic:
            try:
                sheet.page.insert_image(pymupdf.Rect(LEFT, top + 2,
                                                     LEFT + 66, top + 68),
                                        stream=pic, keep_proportion=True)
                x = LEFT + 76
            except Exception:                              # noqa: BLE001
                pass
        sheet.text(x, top + 10, f"{it['number']}  {it['category']}", 10,
                   bold=True)
        sheet.text(RIGHT - 150, top + 10, f"Allowance {fmt(it['allowance'])}",
                   9)
        if o:
            d = difference(it)
            mm = " ".join(v for v in (o["maker"], o["model"]) if v)
            sheet.text(x, top + 24, f"Picked: {o['name']}"
                       + (f"  ({mm})" if mm else ""), 9)
            sheet.text(x, top + 37, f"{fmt(o['price'])} x {it['qty']} "
                       f"{it['unit']} = {fmt(cost(it))}   "
                       f"{'Over' if d > 0 else 'Under' if d < 0 else 'On'}"
                       f" allowance {fmt(abs(d)) if d else ''}", 9,
                       bold=bool(d and d > 0))
        else:
            others = ", ".join(f"{x2['name']} {fmt(x2['price'])}"
                               for x2 in it["options"][:4]) or \
                "no options yet"
            sheet.text(x, top + 24, "Still to pick" +
                       (f" by {it['due']}" if it["due"] else "") +
                       f" - offered: {others}"[:110], 9)
        st = it["status"]
        if it["approved_by"]:
            st += f" by {it['approved_by']} {it['approved_at'][:10]}"
        sheet.text(x, top + (51 if o else 37), st, 8, color=INK)
        sheet.y = top + h
        sheet.page.draw_line((LEFT, sheet.y), (RIGHT, sheet.y),
                             color=(0.88, 0.88, 0.86), width=0.4)
        sheet.y += 4
    sheet.need(90)
    sheet.y += 30
    for label, x in (("Client", LEFT), ("Date", LEFT + 260)):
        sheet.page.draw_line((x, sheet.y), (x + 220, sheet.y),
                             color=(0.3, 0.3, 0.3), width=0.6)
        sheet.label(x, sheet.y + 10, label)
    sheet.y += 30
    for label, x in (("Contractor", LEFT), ("Date", LEFT + 260)):
        sheet.page.draw_line((x, sheet.y), (x + 220, sheet.y),
                             color=(0.3, 0.3, 0.3), width=0.6)
        sheet.label(x, sheet.y + 10, label)
    return sheet.save(path)


def to_json(store):
    return json.dumps(store, indent=1)
