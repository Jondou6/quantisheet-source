"""Customer campaigns (Dec 12): email or postcards to past customers, picked from the
work orders.

  * audience(): every past customer, with the last time you were there,
    what the last job was, how many jobs and what they spent, their email
    and their mailing address. Filter by how long since the last visit
    (a "we miss you" to people not seen in 12 months) and by words in the
    job (everyone who had a water heater, a furnace or a backflow test).
  * A campaign is a subject and a message with the customer's words
    filled in: {first_name} {customer} {site} {address} {last_date}
    {last_job} {months} {company} {company_phone} {company_email}
    {website}. Ready-made ones: tune-up season, we miss you, thank you,
    and a special offer.
  * How it goes out, the free way: each email through Outlook or the
    mail program on a PC (app/mail.py, with "review before sending"
    honoured), or one at a time in the phone's own mail app (a mailto:
    link). Postcards: a PDF of four 4.25 x 5.5 in cards to a letter
    sheet, the message on top and the address below, for
    printing on card stock. A CSV of the list for a mailing service.
  * Each campaign remembers who it went to, so nobody gets it twice, and
    anyone who asks to stop is never picked again (unsubscribe).

Nothing here makes a network call; mail.send() is the only way out.
"""
import csv
import datetime as dt
import re
from decimal import Decimal

from .. import dmoney
from . import files

KIND = "quantisheet-service-campaigns"
FILE = "service_campaigns.json"

TEMPLATES = {
    "tune_up": ("Tune-up season",
                "Time for your tune-up - {company}",
                "Hi {first_name},\n\nIt has been {months} months since "
                "{company} last looked after {site}. A tune-up now keeps "
                "it running safely and catches small problems before they "
                "turn into a breakdown.\n\nReply to this email or call "
                "{company_phone} and we'll find a time that suits you."
                "\n\nThank you,\n{company}"),
    "miss_you": ("We miss you",
                 "It's been a while - {company}",
                 "Hi {first_name},\n\nWe haven't seen you since "
                 "{last_date} and wanted to check that everything at "
                 "{site} is still working well. If anything needs a look, "
                 "reply here or call {company_phone}.\n\n{company}"),
    "thank_you": ("Thank you",
                  "Thank you from {company}",
                  "Hi {first_name},\n\nThank you for choosing {company} "
                  "for your {last_job}. If you know someone who needs the "
                  "same, we'd be glad to help them too: {company_phone}."
                  "\n\n{company}"),
    "offer": ("Special offer",
              "A special offer for you - {company}",
              "Hi {first_name},\n\nAs a past customer of {company}, "
              "you can have [the offer] until [the date]. Reply or call "
              "{company_phone} to book.\n\n{company}"),
}
FIELDS = ("first_name", "customer", "site", "address", "last_date",
          "last_job", "months", "jobs", "spent", "company",
          "company_phone", "company_email", "website")
STOP_LINE = ("\n\nTo stop getting these emails, reply STOP and we'll take "
             "you off the list.")
_EMAIL = re.compile(r"^[^@\s;,<>\"']{1,64}@[A-Za-z0-9.-]{1,190}\.[A-Za-z]{2,24}$")


class CampaignError(ValueError):
    pass


def blank():
    return {"kind": KIND, "version": 1, "campaigns": [], "contacts": {},
            "unsubscribed": []}


def default_path():
    return files.path_for(FILE)


def load(path=None):
    return files.read(path or default_path(), KIND, blank)


def save(store, path=None):
    return files.write(path or default_path(), store)


def _norm(s):
    return " ".join(str(s or "").lower().split())


def valid_email(v):
    return bool(_EMAIL.match(str(v or "").strip()))


def first_name(customer):
    """'Dana Smith' -> 'Dana'; a business keeps its whole name, and
    'Smith, Dana' -> 'Dana'."""
    s = " ".join(str(customer or "").split())
    if not s:
        return "there"
    biz = re.search(r"\b(inc|llc|ltd|co|corp|company|church|school|"
                    r"district|hoa|association|properties|management|"
                    r"apartments|group|the)\b\.?", s, re.I)
    if biz:
        return s
    if "," in s:
        rest = s.split(",", 1)[1].strip()
        return rest.split()[0] if rest else s
    return s.split()[0]


# ---- contacts ----------------------------------------------------------------

def set_contact(store, customer, email=None, address=None):
    """Keep a customer's email (and mailing address) for campaigns. A blank
    email takes it off."""
    key = _norm(customer)
    if not key:
        raise CampaignError("Pick a customer.")
    c = store["contacts"].setdefault(key, {"customer": files.txt(customer)})
    if email is not None:
        e = str(email).strip()
        if e and not valid_email(e):
            raise CampaignError(f"{e!r} isn't an email address.")
        c["email"] = e
    if address is not None:
        c["address"] = files.txt(address, 300)
    return c


def unsubscribe(store, email, on=True):
    e = str(email or "").strip().lower()
    if not e:
        raise CampaignError("Type the email address to take off the list.")
    lst = store["unsubscribed"]
    if on and e not in lst:
        lst.append(e)
    elif not on and e in lst:
        lst.remove(e)
    return list(lst)


# ---- who to send to ---------------------------------------------------------

def _when(wo):
    return wo.get("closed") or wo.get("scheduled") or wo.get("opened") or ""


def _months(a, b):
    return max(0, (b.year - a.year) * 12 + b.month - a.month -
               (1 if b.day < a.day else 0))


def audience(orders, store=None, today=None, min_months=0, max_months=None,
             job_text="", need="any"):
    """Past customers from the work orders, newest visit first.

    min_months / max_months: only people last seen that many months ago.
    job_text: only people whose jobs (complaint, task, unit, notes) have
    these words. need: "email", "mail" (a postal address) or "any".
    Customers who unsubscribed are left out of "email"."""
    store = store or blank()
    today = today or dt.date.today()
    want = [w for w in _norm(job_text).split() if w]
    people = {}
    for wo in orders.get("orders", []):
        name = (wo.get("customer") or "").strip()
        when = _when(wo)
        if not name or not when:
            continue
        p = people.setdefault(_norm(name), {
            "key": _norm(name), "customer": name, "email": "", "phone": "",
            "site": "", "address": "", "last_date": "", "last_job": "",
            "jobs": 0, "spent": Decimal(0), "words": ""})
        p["jobs"] += 1
        p["words"] += " " + _norm(" ".join(str(wo.get(k) or "") for k in (
            "complaint", "task_name", "unit", "notes", "site")))
        if when >= p["last_date"]:
            p["last_date"] = when
            p["site"] = wo.get("site") or p["site"]
            p["address"] = wo.get("address") or p["address"]
            p["last_job"] = (wo.get("task_name") or wo.get("complaint")
                             or "").strip()
            for k in ("email", "phone"):
                if wo.get(k):
                    p[k] = str(wo[k]).strip()
    for inv in orders.get("invoices", []):
        p = people.get(_norm(inv.get("customer")))
        if p is not None and not dmoney.bad(inv.get("total"), blank_ok=False):
            p["spent"] += dmoney.D(inv["total"])
    stop = set(store.get("unsubscribed") or [])
    out = []
    for p in people.values():
        c = (store.get("contacts") or {}).get(p["key"]) or {}
        if "email" in c:
            p["email"] = c["email"] or ""
        if c.get("address"):
            p["address"] = c["address"]
        last = files.as_date(p["last_date"][:10])
        p["months"] = _months(last, today)
        if p["months"] < (min_months or 0):
            continue
        if max_months not in (None, "") and p["months"] > int(max_months):
            continue
        if want and not all(w in p["words"] for w in want):
            continue
        p["unsubscribed"] = p["email"].lower() in stop if p["email"] else False
        if need == "email" and (not valid_email(p["email"])
                                or p["unsubscribed"]):
            continue
        if need == "mail" and not p["address"]:
            continue
        p["first_name"] = first_name(p["customer"])
        p["spent"] = dmoney.text(p["spent"])
        del p["words"]
        out.append(p)
    out.sort(key=lambda p: (p["last_date"], p["customer"].lower()),
             reverse=True)
    return out


# ---- the campaign -------------------------------------------------------------

def new(store, name, subject, body, kind="custom"):
    name, subject = files.txt(name), files.txt(subject, 200)
    body = str(body or "").strip()[:5000]
    if not name:
        raise CampaignError("Name the campaign.")
    if not subject or not body:
        raise CampaignError("Write the subject and the message.")
    bad = [f for f in re.findall(r"\{(\w+)\}", subject + body)
           if f not in FIELDS]
    if bad:
        raise CampaignError("{" + bad[0] + "} isn't a word that can be "
                            "filled in. Use: " +
                            " ".join("{" + f + "}" for f in FIELDS))
    c = {"id": files.new_id(), "name": name, "kind": kind,
         "subject": subject, "body": body,
         "created": dt.date.today().isoformat(), "sent": {}, "mailed": {}}
    store["campaigns"].append(c)
    return c


def from_template(store, kind, name=None):
    if kind not in TEMPLATES:
        raise CampaignError("Pick one of the ready-made campaigns.")
    label, subject, body = TEMPLATES[kind]
    return new(store, name or f"{label} {dt.date.today():%b %Y}", subject,
               body, kind)


def get(store, cid):
    c = next((c for c in store["campaigns"] if c["id"] == cid), None)
    if c is None:
        raise CampaignError("That campaign isn't on file.")
    return c


def update(store, cid, subject=None, body=None, name=None):
    c = get(store, cid)
    probe = new(blank(), name or c["name"], subject or c["subject"],
                body or c["body"])
    for k in ("name", "subject", "body"):
        c[k] = probe[k]
    return c


def fill(text, person, comp=None):
    from .pdfdoc import company
    comp = company(comp)
    when = files.as_date((person.get("last_date") or "")[:10])
    words = {
        "first_name": person.get("first_name") or
        first_name(person.get("customer")),
        "customer": person.get("customer", ""),
        "site": person.get("site") or "your home",
        "address": person.get("address", ""),
        "last_date": f"{when:%B %Y}" if when else "your last visit",
        "last_job": (person.get("last_job") or "service").rstrip("."),
        "months": str(person.get("months", "")),
        "jobs": str(person.get("jobs", "")),
        "spent": dmoney.fmt(person.get("spent") or 0),
        "company": comp.get("name") or "us",
        "company_phone": comp.get("phone") or "us",
        "company_email": comp.get("email", ""),
        "website": comp.get("website", ""),
    }
    return re.sub(r"\{(\w+)\}", lambda m: words.get(m.group(1), m.group(0)),
                  str(text or ""))


def message(campaign, person, comp=None):
    """(subject, body) for one person, with the stop line on the end."""
    return (fill(campaign["subject"], person, comp),
            fill(campaign["body"], person, comp) + STOP_LINE)


def to_send(campaign, people):
    """The people this campaign hasn't been emailed to yet."""
    done = campaign.get("sent") or {}
    return [p for p in people if valid_email(p.get("email"))
            and not p.get("unsubscribed")
            and p["email"].lower() not in done]


def mark_sent(campaign, person, when=None):
    campaign.setdefault("sent", {})[person["email"].lower()] = (
        when or dt.date.today()).isoformat()


def mailto(campaign, person, comp=None):
    """One email in the phone's or computer's own mail app."""
    subject, body = message(campaign, person, comp)
    return ("mailto:" + _q(person["email"], "@.+") + "?subject=" +
            _q(subject) + "&body=" + _q(body.replace("\n", "\r\n")))


def _q(text, safe=""):
    """Percent-encoding for a mailto: link (the service package makes no
    network calls, so not urllib)."""
    ok = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
             "0123456789-_.~" + safe)
    return "".join(c if c in ok else "".join("%%%02X" % b for b in
                                               c.encode("utf-8"))
                   for c in str(text))


def send_all(campaign, people, comp=None, sender=None, limit=None):
    """Email everyone not emailed yet, one message each (never a long To
    or CC line). sender(to, subject, body) defaults to mail.send. Returns
    how many went."""
    if sender is None:
        from .. import mail

        def sender(to, subject, body):
            return mail.send([to], subject, body)
    n = 0
    for p in to_send(campaign, people)[:limit]:
        subject, body = message(campaign, p, comp)
        sender(p["email"], subject, body)
        mark_sent(campaign, p)
        n += 1
    return n


def export_csv(people, path, campaign=None, comp=None):
    """The list for a mailing service: name, email, address, last visit,
    and (with a campaign) the filled-in subject and message."""
    cols = ["Customer", "First name", "Email", "Phone", "Site",
            "Mailing address", "Last visit", "Last job", "Months since",
            "Jobs", "Spent"]
    if campaign:
        cols += ["Subject", "Message"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for p in people:
            row = [p["customer"], p["first_name"], p["email"], p["phone"],
                   p["site"], p["address"], p["last_date"], p["last_job"],
                   p["months"], p["jobs"], p["spent"]]
            if campaign:
                s, b = message(campaign, p, comp)
                row += [s, b]
            w.writerow([_safe_cell(v) for v in row])
    return path


def _safe_cell(v):
    """A cell a spreadsheet won't run as a formula."""
    s = str(v if v is not None else "")
    return "'" + s if s[:1] in ("=", "+", "-", "@") else s


# ---- postcards ---------------------------------------------------------------

def postcards_pdf(campaign, people, path, comp=None):
    """Four 4.25 x 5.5 in postcards to a letter page: the message on top,
    a line, then the return address, a stamp box and the customer's
    address, with cut lines. People with no mailing address are skipped. Returns how many."""
    import fitz
    from .pdfdoc import clean, company
    comp_d = company(comp)
    people = [p for p in people if p.get("address")]
    if not people:
        raise CampaignError("Nobody on the list has a mailing address.")
    doc = fitz.open()
    for i, p in enumerate(people):
        if i % 4 == 0:
            page = doc.new_page(width=612, height=792)
            for x in (306,):
                page.draw_line((x, 0), (x, 792), color=(0.75, 0.75, 0.75),
                               width=0.4, dashes="[3 3] 0")
            page.draw_line((0, 396), (612, 396), color=(0.75, 0.75, 0.75),
                           width=0.4, dashes="[3 3] 0")
        col, row = (i % 4) % 2, (i % 4) // 2
        # each quarter of the sheet holds one card, turned to fit
        x0, y0 = col * 306, row * 396
        card = fitz.Rect(x0 + 9, y0 + 9, x0 + 297, y0 + 387)
        subject, body = message(campaign, p, comp)
        body = body.replace(STOP_LINE, "")
        half = card.y0 + card.height * 0.58
        page.insert_textbox(fitz.Rect(card.x0 + 6, card.y0 + 6, card.x1 - 6,
                                      card.y0 + 26), clean(subject),
                            fontsize=10, fontname="hebo")
        page.insert_textbox(fitz.Rect(card.x0 + 6, card.y0 + 28, card.x1 - 6,
                                      half - 6), clean(body), fontsize=7.6,
                            fontname="helv", lineheight=1.15)
        page.draw_line((card.x0 + 6, half), (card.x1 - 6, half),
                       color=(0.6, 0.6, 0.6), width=0.5)
        ret = "\n".join(v for v in (comp_d.get("name"), comp_d.get("address"),
                                    comp_d.get("phone")) if v)
        page.insert_textbox(fitz.Rect(card.x0 + 6, half + 6, card.x1 - 80,
                                      half + 50), clean(ret), fontsize=7,
                            fontname="helv")
        page.draw_rect(fitz.Rect(card.x1 - 60, half + 6, card.x1 - 6,
                                 half + 60), color=(0.6, 0.6, 0.6), width=0.5)
        page.insert_textbox(fitz.Rect(card.x1 - 58, half + 26, card.x1 - 8,
                                      half + 40), "STAMP", fontsize=6,
                            fontname="helv", color=(0.6, 0.6, 0.6), align=1)
        addr = "\n".join([p["customer"]] + [s.strip() for s in
                                             re.split(r",\s*(?=\S)|\n",
                                                      p["address"], maxsplit=1)
                                             if s.strip()])
        page.insert_textbox(fitz.Rect(card.x0 + 70, half + 66, card.x1 - 6,
                                      card.y1 - 6), clean(addr), fontsize=10,
                            fontname="helv")
        campaign.setdefault("mailed", {})[p["key"]] = dt.date.today().isoformat()
    doc.save(path, garbage=3, deflate=True)
    doc.close()
    return len(people)
