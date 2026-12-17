"""Online booking - opt-in (Dec 12).

Make booking page writes one self-contained web page (booking.html) with
the company's name, the services it books and a short form: name, phone,
email, address, the service, two preferred days and a time of day, and a
note. Put it on the company website (or any free web host) and link to it.

When a customer presses Send, the page opens the customer's own email
with the request filled in, addressed to the office, so no server is
needed and nothing is collected anywhere but the office's inbox. The
email carries a "QS-BOOKING" block; paste the email (or the whole block)
into Online Booking and it becomes an unassigned work order, ready for
the Dispatch Calendar.

A form that posts to a server, a deposit at booking, and the customer
picking a time slot from the live calendar need a hosted service and are
not built.
"""
import datetime as dt
import html
import json
import re

from . import files

MARK = "QS-BOOKING"
FIELDS = ("Name", "Phone", "Email", "Address", "Service", "First choice",
          "Second choice", "Time of day", "Notes")
TIMES = ("Morning", "Afternoon", "Any time")
DEFAULT_SERVICES = ("Repair - not working", "Maintenance / tune-up",
                    "Estimate for new equipment", "Other")


class BookingError(ValueError):
    pass


def services():
    from .. import settings
    got = settings.get("service_booking_services") or []
    got = [files.txt(s, 80) for s in got if files.txt(s, 80)]
    return got or list(DEFAULT_SERVICES)


def set_services(lines):
    from .. import settings
    got = [files.txt(s, 80) for s in str(lines or "").splitlines()]
    got = [s for s in got if s][:30]
    settings.set("service_booking_services", got)
    return services()


def office_email():
    from .. import settings
    return str(settings.get("service_booking_email") or "").strip()


def set_office_email(addr):
    from .. import settings
    from .messages import email_ok
    addr = str(addr or "").strip()
    if addr and not email_ok(addr):
        raise BookingError(f"{addr!r} isn't an email address.")
    settings.set("service_booking_email", addr)
    return addr


def page_html(comp=None, email=None, svc=None):
    """The booking page: one file, no outside scripts or fonts."""
    comp = comp or {}
    email = email if email is not None else office_email()
    if not email:
        raise BookingError("Type the email address booking requests go to.")
    svc = svc or services()
    name = comp.get("name") or "Book a service call"
    phone = comp.get("phone") or ""
    e = html.escape
    opts = "".join(f"<option>{e(s)}</option>" for s in svc)
    times = "".join(f"<option>{e(t)}</option>" for t in TIMES)
    cfg = json.dumps({"to": email, "mark": MARK, "company": name})
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(name)} - Book a visit</title>
<style>
body{{font:16px/1.45 system-ui,-apple-system,Segoe UI,sans-serif;margin:0;background:#f4f6f8;color:#1b1f24}}
main{{max-width:560px;margin:0 auto;padding:20px}}
h1{{font-size:24px;margin:8px 0 4px}} p{{margin:4px 0 14px;color:#4a5560}}
form{{background:#fff;border-radius:10px;padding:18px;box-shadow:0 1px 3px #0002}}
label{{display:block;font-weight:600;margin:12px 0 4px}}
input,select,textarea{{width:100%;box-sizing:border-box;font:inherit;padding:10px;border:1px solid #b8c2cc;border-radius:6px}}
.two{{display:flex;gap:10px}} .two>div{{flex:1}}
button{{margin-top:18px;width:100%;padding:13px;font:600 17px system-ui,sans-serif;background:#0e6a60;color:#fff;border:0;border-radius:8px}}
.note{{font-size:13px;color:#5b6670;margin-top:12px}}
</style></head><body><main>
<h1>{e(name)}</h1>
<p>Ask for a visit. We'll confirm the day and time with you.{(" Or call " + e(phone) + ".") if phone else ""}</p>
<form id="f">
<label for="n">Your name</label><input id="n" name="Name" required autocomplete="name">
<div class="two"><div><label for="ph">Phone</label><input id="ph" name="Phone" type="tel" required autocomplete="tel"></div>
<div><label for="em">Email</label><input id="em" name="Email" type="email" autocomplete="email"></div></div>
<label for="ad">Address of the visit</label><input id="ad" name="Address" required autocomplete="street-address">
<label for="sv">What do you need?</label><select id="sv" name="Service">{opts}</select>
<div class="two"><div><label for="d1">First choice of day</label><input id="d1" name="First choice" type="date" required></div>
<div><label for="d2">Second choice</label><input id="d2" name="Second choice" type="date"></div></div>
<label for="tm">Time of day</label><select id="tm" name="Time of day">{times}</select>
<label for="nt">Anything we should know?</label><textarea id="nt" name="Notes" rows="3"></textarea>
<label style="font-weight:400"><input type="checkbox" name="Texts OK" checked style="width:auto"> Text me reminders about this visit</label>
<button type="submit">Send request</button>
<div class="note">Send opens your email with the request filled in; press Send there. Nothing is stored on this page.</div>
</form></main>
<script>
(function(){{var c={cfg};var f=document.getElementById("f");
var t=new Date();t.setDate(t.getDate()+1);var m=t.toISOString().slice(0,10);
f.querySelectorAll("input[type=date]").forEach(function(i){{i.min=m;}});
f.addEventListener("submit",function(ev){{ev.preventDefault();var L=[c.mark+" v1"];
Array.prototype.forEach.call(f.elements,function(el){{if(!el.name)return;
var v=el.type==="checkbox"?(el.checked?"yes":"no"):String(el.value||"").replace(/\\s+/g," ").trim();
L.push(el.name+": "+v);}});L.push("END "+c.mark);
var s="Service request: "+(f.elements["Name"].value||"")+" - "+(f.elements["Service"].value||"");
location.href="mailto:"+encodeURIComponent(c.to).replace("%40","@")+"?subject="+encodeURIComponent(s)+"&body="+encodeURIComponent(L.join("\\n"));}});}})();
</script></body></html>
"""


def parse(text):
    """The fields of a pasted booking email (the QS-BOOKING block)."""
    s = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
    m = re.search(MARK + r"[^\n]*\n(.*?)(?:\nEND " + MARK + r"|\Z)", s,
                  re.S)
    if not m:
        raise BookingError("That isn't a booking request: paste the whole "
                           "email (it has a QS-BOOKING block).")
    out = {}
    for line in m.group(1).split("\n"):
        line = line.strip().lstrip(">").strip()
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        k = k.strip()
        if k in FIELDS or k == "Texts OK":
            out[k] = files.txt(v, 1000 if k == "Notes" else 300)
    if not out.get("Name") or not (out.get("Phone") or out.get("Email")):
        raise BookingError("The request has no name, or no phone or email.")
    if not out.get("Address"):
        raise BookingError("The request has no address.")
    return out


def _day(v):
    try:
        return dt.date.fromisoformat(str(v or "").strip()).isoformat()
    except ValueError:
        return ""


def make_work_order(store, req, when=None):
    """An unassigned work order from a parsed request (Dispatch Calendar
    puts it on a day). A request already brought in is not made twice."""
    from . import messages, workorder
    key = "|".join(req.get(k, "") for k in ("Name", "Phone", "Email",
                                             "Address", "First choice",
                                             "Service"))
    for wo in store["orders"]:
        if wo.get("booking_key") == key:
            raise BookingError(f"That request is already {wo['number']}.")
    first, second = _day(req.get("First choice")), _day(req.get("Second choice"))
    want = ", ".join(x for x in (first, second) if x)
    complaint = req.get("Service") or "Service request"
    if req.get("Notes"):
        complaint += " - " + req["Notes"]
    if want:
        complaint += f" (asked for {want}, {req.get('Time of day') or 'any time'})"
    wo_id = workorder.add(store, customer=req["Name"], site=req["Address"],
                          address=req["Address"], complaint=complaint,
                          when=when)
    wo = workorder.get(store, wo_id)
    wo["booking_key"] = key
    wo["booked_online"] = True
    wo["wanted_days"] = [d for d in (first, second) if d]
    wo["wanted_time"] = req.get("Time of day") or ""
    try:
        messages.set_contact(store, wo_id, phone=req.get("Phone") or "",
                             email=req.get("Email") or "",
                             texts_ok=req.get("Texts OK", "yes") != "no")
    except messages.MessageError:
        wo["contact_note"] = f"Phone as typed: {req.get('Phone', '')}"
    return wo_id
