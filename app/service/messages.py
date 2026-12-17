"""Appointment reminders, "on my way" texts and review requests (Dec 12)..

Each message is a template with the ticket's words filled in:

  {customer} {first_name} {date} {day} {window} {tech} {number}
  {company} {company_phone} {review_link} {pay_link} {site}

How it goes out, the free way first:

  * Email: on a PC through Outlook or the mail program (app/mail.py), on a
    phone through the phone's own mail app (a mailto: link).
  * Text: the phone's or computer's own Messages app with the text filled
    in (an sms: link) - free, from the tech's or office's own number.
  * Text, sent by the program itself: only when the office turns on a
    the text service account (opt-in; the account is set up by chief, never typed
    by a tech). the text service charges per text. The account SID and auth token
    are kept with the other secrets (app/secretstore.py).

Each ticket remembers what was sent, so a reminder isn't sent twice.
Nothing here makes a network call except sms_send().
"""
import base64
import datetime as dt
import re
import urllib.parse

from .. import extnames
from . import files, schedule

KINDS = ("reminder", "on_my_way", "review", "invoice")

DEFAULTS = {
    "reminder": ("Hi {first_name}, this is {company}. A reminder that "
                 "{tech} will be at {site} on {day}, {window}. Reply or "
                 "call {company_phone} to change it."),
    "on_my_way": ("Hi {first_name}, {tech} from {company} is on the way "
                  "to {site} now."),
    "review": ("Thank you for choosing {company}, {first_name}. If {tech} "
               "did a good job, a short review helps us a lot: "
               "{review_link}"),
    "invoice": ("Hi {first_name}, your invoice from {company} for {site} "
                "is ready. You can pay by card or bank transfer here: "
                "{pay_link}"),
}
SUBJECTS = {"reminder": "Your appointment with {company} on {day}",
            "on_my_way": "{company} is on the way",
            "review": "How did we do? - {company}",
            "invoice": "Your invoice from {company}"}
NAMES = {"reminder": "Reminder", "on_my_way": "On my way",
         "review": "Review request", "invoice": "Pay link"}
REVIEW_DAYS = 14             # ask for a review within this many days of closing


class MessageError(ValueError):
    pass


# ---- the customer's phone and email -----------------------------------------

def phone_digits(v):
    """'(330) 555-0100' -> '+13305550100'; '' when blank."""
    s = str(v or "").strip()
    if not s:
        return ""
    plus = s.startswith("+")
    d = re.sub(r"\D", "", s)
    if plus and 8 <= len(d) <= 15:
        return "+" + d
    if len(d) == 10:
        return "+1" + d
    if len(d) == 11 and d.startswith("1"):
        return "+" + d
    raise MessageError(f"{v!r} isn't a phone number a text can go to.")


def set_contact(store, wo_id, phone=None, email=None, texts_ok=None):
    from . import workorder
    wo = workorder.get(store, wo_id)
    if phone is not None:
        wo["phone"] = phone_digits(phone)
    if email is not None:
        e = files.txt(email, 200)
        if e and not email_ok(e):
            raise MessageError(f"{email!r} isn't an email address.")
        wo["email"] = e
    if texts_ok is not None:
        wo["texts_ok"] = bool(texts_ok)
    key = _who(wo)
    if key:
        store.setdefault("contacts", {})[key] = {
            "phone": wo.get("phone", ""), "email": wo.get("email", ""),
            "texts_ok": wo.get("texts_ok", True)}
    return wo


_EMAIL = re.compile(r"^[^@\s;,<>]+@[^@\s;,<>]+\.[^@\s;,<>]+$")


def email_ok(addr):
    """The same check as app/mail.py (which the web version leaves out)."""
    return bool(_EMAIL.match(addr or ""))


def _who(wo):
    return " ".join(str(wo.get("customer") or "").lower().split())[:200]


def contact(store, wo):
    """(phone, email) on the ticket, else the customer's last ones."""
    kept = (store.get("contacts") or {}).get(_who(wo)) or {}
    return (wo.get("phone") or kept.get("phone") or "",
            wo.get("email") or kept.get("email") or "")


def texts_ok(store, wo):
    """The customer agreed to texts (asked when the call came in). A
    customer who said no is never texted; email still works."""
    if "texts_ok" in wo:
        return bool(wo["texts_ok"])
    kept = (store.get("contacts") or {}).get(_who(wo)) or {}
    return bool(kept.get("texts_ok", True))


# ---- the words --------------------------------------------------------------

def template(kind):
    from .. import settings
    if kind not in KINDS:
        raise MessageError("No such message.")
    t = settings.get(f"service_msg_{kind}") or ""
    return t if t.strip() else DEFAULTS[kind]


def set_template(kind, text):
    from .. import settings
    if kind not in KINDS:
        raise MessageError("No such message.")
    text = str(text or "").strip()
    bad = set(re.findall(r"\{(\w+)\}", text)) - set(FIELDS)
    if bad:
        raise MessageError("The message names " + ", ".join(
            "{" + b + "}" for b in sorted(bad)) + ", which the program "
            "doesn't know. It knows " + " ".join(
                "{" + f + "}" for f in FIELDS) + ".")
    settings.set(f"service_msg_{kind}", "" if text == DEFAULTS[kind] else text)


FIELDS = ("customer", "first_name", "date", "day", "window", "tech",
          "number", "company", "company_phone", "review_link", "pay_link",
          "site")


def review_link():
    from .. import settings
    return str(settings.get("service_review_link") or "").strip()


def set_review_link(url):
    from .. import settings
    url = str(url or "").strip()
    if url and not re.match(r"https://\S+$", url):
        raise MessageError("The review link starts with https:// (your "
                           "Google Business Profile's \"Ask for reviews\" "
                           "link).")
    settings.set("service_review_link", url)


def _company():
    try:
        from .. import proposal
        c = proposal.company() or {}
    except Exception:                                     # noqa: BLE001
        c = {}
    return c.get("name") or "our office", c.get("phone") or ""


def fields(wo, pay_link=""):
    name, phone = _company()
    cust = wo.get("customer") or ""
    first = cust.split()[0] if cust.split() else "there"
    if re.search(r"\b(llc|inc|co|corp|company|ltd)\b\.?", cust, re.I):
        first = "there"
    day = wo.get("scheduled") or ""
    try:
        pretty = dt.date.fromisoformat(day).strftime("%A, %B %d").replace(
            " 0", " ")
    except ValueError:
        pretty = day
    return {"customer": cust, "first_name": first, "date": day,
            "day": pretty, "window": schedule.window_text(wo) or "during the day",
            "tech": (wo.get("tech") or "our technician").split()[0],
            "number": wo.get("number") or "", "company": name,
            "company_phone": phone or "the office",
            "review_link": review_link(), "pay_link": pay_link,
            "site": wo.get("site") or "your home"}


def render(kind, wo, pay_link="", text=None):
    f = fields(wo, pay_link)
    body = text if text is not None else template(kind)
    body = re.sub(r"\{(\w+)\}", lambda m: str(f.get(m.group(1), m.group(0))),
                  body)
    subject = re.sub(r"\{(\w+)\}",
                     lambda m: str(f.get(m.group(1), m.group(0))),
                     SUBJECTS[kind])
    return subject, " ".join(body.split())


# ---- what's due -------------------------------------------------------------

def sent(wo, kind):
    return [s for s in wo.get("messages") or [] if s.get("kind") == kind]


def mark(wo, kind, how, to="", now=None):
    row = {"kind": kind, "how": how, "to": to,
           "at": (now or dt.datetime.now()).replace(microsecond=0)
           .isoformat(), "for": wo.get("scheduled") or ""}
    wo.setdefault("messages", []).append(row)
    return row


def due_reminders(store, day):
    """Open tickets booked on `day` with no reminder sent for that day."""
    day = files.iso_date(day, "Day", blank_ok=False)
    out = []
    for wo in store.get("orders", []):
        if wo.get("status") != "open" or wo.get("scheduled") != day:
            continue
        if any(s.get("for") == day for s in sent(wo, "reminder")):
            continue
        out.append(wo)
    out.sort(key=lambda w: (w.get("start") or "99:99", w["number"]))
    return out


def due_reviews(store, today=None, days=REVIEW_DAYS):
    """Tickets closed in the last `days` days with no review request yet.
    Planned maintenance visits are asked too; callbacks are not."""
    today = today or dt.date.today()
    out = []
    for wo in store.get("orders", []):
        if wo.get("status") != "closed" or sent(wo, "review") or \
                wo.get("callback_of") or wo.get("no_review"):
            continue
        try:
            closed = dt.date.fromisoformat(str(wo.get("closed"))[:10])
        except ValueError:
            continue
        if 0 <= (today - closed).days <= days:
            out.append(wo)
    out.sort(key=lambda w: w.get("closed") or "")
    return out


# ---- sending ----------------------------------------------------------------

def sms_url(phone, body):
    """The phone's Messages app with the text filled in. '?&body=' works
    on iPhone and Android alike."""
    return f"sms:{phone_digits(phone)}?&body=" + urllib.parse.quote(body)


def mailto_url(email, subject, body):
    return (f"mailto:{urllib.parse.quote(email, safe='@.+')}?" +
            urllib.parse.urlencode({"subject": subject, "body": body},
                                   quote_via=urllib.parse.quote))


def sms_ready():
    import sys
    if sys.platform == "emscripten":          # no secrets in a web page
        return False
    from .. import secretstore, settings
    if not settings.get("service_sms_on"):
        return False
    return bool(settings.get("service_sms_sid") and
                secretstore.get_secret("service_sms_token") and
                settings.get("service_sms_from"))


def set_sms(sid, token, from_number, on=True):
    """The office's the text service account (opt-in; chief sets it up)."""
    from .. import secretstore, settings
    sid = str(sid or "").strip()
    if on and not re.fullmatch(r"AC[0-9a-fA-F]{32}", sid):
        raise MessageError("The Account SID starts AC and has 34 "
                           "characters (the text service console > Account info).")
    settings.set("service_sms_sid", sid)
    if token:
        secretstore.set_secret("service_sms_token", str(token).strip())
    settings.set("service_sms_from",
                 phone_digits(from_number) if from_number else "")
    settings.set("service_sms_on", bool(on))


SMS_API = extnames.SMS_API


def sms_send(to, body, fetch=None):
    """Send one text through the office's the text service account. `fetch(url,
    data, headers) -> bytes` is for tests. Returns the text service's message sid."""
    import json
    if not sms_ready() and fetch is None:
        raise MessageError("Texts from the program are off. Use Text to "
                           "open your Messages app instead.")
    from .. import secretstore, settings
    sid = settings.get("service_sms_sid") or ""
    token = secretstore.get_secret("service_sms_token") or ""
    data = urllib.parse.urlencode({"To": phone_digits(to), "Body": body,
                                   "From": settings.get(
                                       "service_sms_from") or ""}).encode()
    auth = base64.b64encode(f"{sid}:{token}".encode()).decode()
    headers = {"Authorization": "Basic " + auth,
               "Content-Type": "application/x-www-form-urlencoded"}
    url = SMS_API.format(sid=urllib.parse.quote(sid))
    if fetch is None:
        from . import net

        def fetch(u, d, h):
            try:
                return net.fetch(u, d, h, "POST")
            except net.NetError as e:
                raise MessageError(f"the text service didn't send it: {e}") from e
    try:
        got = json.loads(fetch(url, data, headers) or b"{}")
    except MessageError:
        raise
    except Exception as e:                                # noqa: BLE001
        raise MessageError(f"the text service didn't send it: {e}") from e
    return got.get("sid") or ""
