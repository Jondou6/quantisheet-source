"""Email In: email your plans, get a takeoff back (Dec 29, gap 35 of the
auto takeoff comparison: email your plans, get your takeoff in minutes,
as an Excel takeoff with the sheet and zone of every line and
marked-up evidence).

QuantiSheet does it without a server, a new account or a new mailbox:

  * the plans come in through YOUR OWN mailbox, read by this PC over IMAP
    (Gmail, Outlook.com and Microsoft 365, iCloud, Yahoo, Fastmail, your
    company's mail server; Proton through Proton Mail Bridge), or through
    a folder your mail program saves emails or attachments into;
  * which emails: those sent to your "plus" address, a name you add after
    a "+" (jon+takeoff@yourcompany.com reaches jon@yourcompany.com with
    nothing to set up at the mail provider), or with a word in the subject
    ("takeoff"), from you or from the senders you list;
  * the mailbox is only read (BODY.PEEK, the folder opened read-only):
    nothing in it is marked, moved or deleted. Which emails were taken is
    kept here, in ~/.quantisheet/email_in.json;
  * each email's PDFs (and the PDFs inside an attached .zip) become one
    job, AI Takeoff runs on THIS PC (nothing is uploaded), and the result
    is saved in its own folder: the job PDF with the takeoff on it, an
    Excel takeoff (every line with its sheet, page, zone, how it was found
    and its status, then an evidence tab per sheet: a picture of the sheet
    with the takeoff drawn on it), and a note with the email's own words;
  * nothing goes back by itself. Each takeoff waits in Emailed Plans until
    you've checked it (open it, Check Takeoff, then Mark Reviewed). Only a
    reviewed takeoff can be sent back, and Send Back opens the reply in
    Outlook or your mail program for a last look; the Excel takeoff and a
    Review Copy (no unit prices) of the drawings go with it;
  * a reply to a takeoff that went back is a follow-up question ("how many
    receptacles on E-201?"): a draft answer is written here, from the
    takeoff (quantities by item and sheet) and the plans' own words (Ask
    the Project, the AI on this PC wording it when it runs), and waits in
    Emailed Plans like a takeoff. Nothing goes until you've read it,
    changed what you want and pressed Approve and Send, which opens it for
    a last look too. A reply with new plans attached is taken off as new
    plans.

An email is somebody else's file, so nothing in it is trusted: only
attachments that really are PDFs or .zip files are taken, sizes and counts
are capped (as a dropped email, emldrop.py), nothing in it is run or
followed, and an email from a sender who isn't allowed is skipped and
listed, never taken off.

    config() / save_config(cfg)
    set_password(pw) / password()          kept in the system's key store
    check_now(cfg=None, progress=None, imap=None) -> [new items]
    items() -> [item]                      newest first
    mark_reviewed(item_id) / send_back(item_id, ...)

Desktop (Windows, Mac, Linux): File > Email Plans In (emailin_ui.py).
QuantiSheet on the web and the iPhone, iPad and Android apps can't do it:
a web page can't read a mailbox or keep running in the background. Plans
emailed from a phone are taken off by the PC.
"""
import datetime as _dt
import email
import email.policy
import email.utils
import fnmatch
import hashlib
import imaplib
import json
import logging
import os
import re
import time

from . import settings
from .dmoney import c2 as _c2

log = logging.getLogger(__name__)

KEY = "email_in"                       # settings.json
SECRET = "email_in_password"           # secretstore key
STATE = os.path.join(settings.DIR, "email_in.json")
MAX_MAIL = 150 * 1024 ** 2             # an email larger than this: skipped
MAX_PER_CHECK = 10                     # emails taken off in one look
MAX_PDFS = 40
DAYS = 14                              # how far back the mailbox is read
EVIDENCE_TABS = 40
SETTLE_S = 5.0

DEFAULTS = {"on": False, "how": "imap",            # imap | folder
            "host": "", "port": 993, "user": "", "mailbox": "INBOX",
            "address": "", "keyword": "takeoff", "senders": "",
            "folder": "", "out": "", "minutes": 5}

HOSTS = {"gmail.com": "imap.gmail.com", "googlemail.com": "imap.gmail.com",
         "outlook.com": "outlook.office365.com",
         "hotmail.com": "outlook.office365.com",
         "live.com": "outlook.office365.com",
         "icloud.com": "imap.mail.me.com", "me.com": "imap.mail.me.com",
         "yahoo.com": "imap.mail.yahoo.com", "aol.com": "imap.aol.com",
         "fastmail.com": "imap.fastmail.com",
         "proton.me": "127.0.0.1", "protonmail.com": "127.0.0.1",
         "pm.me": "127.0.0.1"}

CHECK = "Check (AI was unsure)"
SKIPPED_EMPTY = "Skipped (no question in the reply)"
READY, REVIEWED, SENT, FAILED, SKIPPED = (
    "Ready for review", "Reviewed", "Sent back", "Couldn't take off",
    "Skipped (sender not allowed)")


class EmailInError(RuntimeError):
    pass


# ---- settings ------------------------------------------------------------------

def config():
    c = dict(DEFAULTS)
    got = settings.get(KEY) or {}
    if isinstance(got, dict):
        c.update({k: v for k, v in got.items() if k in DEFAULTS})
    if not c["out"]:
        c["out"] = default_out()
    return c


def save_config(cfg):
    clean = {k: cfg.get(k, DEFAULTS[k]) for k in DEFAULTS}
    try:
        clean["port"] = int(clean["port"] or 993)
        clean["minutes"] = max(1, min(240, int(clean["minutes"] or 5)))
    except (TypeError, ValueError):
        raise EmailInError("The port and the minutes must be numbers.")
    settings.set(KEY, clean)
    return clean


def default_out():
    return os.path.join(os.path.expanduser("~"), "Documents", "QuantiSheet",
                        "Emailed Takeoffs")


def guess_host(user):
    """The IMAP server for an address's provider ("" when not known)."""
    dom = str(user or "").rpartition("@")[2].lower()
    return HOSTS.get(dom, "")


def set_password(pw):
    from . import secretstore
    secretstore.set_secret(SECRET, pw or "")


def password():
    from . import secretstore
    return secretstore.get_secret(SECRET)


def plus_address(user, word="takeoff"):
    """jon@x.com -> jon+takeoff@x.com, the address to email plans to."""
    local, at, dom = str(user or "").partition("@")
    if not at or not local:
        return ""
    return f"{local.split('+')[0]}+{word}@{dom}"


# ---- state: emails taken, and the takeoffs waiting ------------------------------

def _load():
    try:
        with open(STATE, encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict):
            d.setdefault("seen", [])
            d.setdefault("items", [])
            return d
    except FileNotFoundError:
        pass
    except (OSError, ValueError):
        log.warning("email in: state unreadable, starting again")
    return {"seen": [], "items": []}


def _store(d):
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    d["seen"] = d["seen"][-5000:]
    tmp = STATE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)
    os.replace(tmp, STATE)


def items():
    return list(reversed(_load()["items"]))


def item(item_id):
    return next((i for i in _load()["items"] if i["id"] == item_id), None)


def _update(item_id, **values):
    d = _load()
    for i in d["items"]:
        if i["id"] == item_id:
            i.update(values)
            _store(d)
            return i
    raise EmailInError("That emailed takeoff is no longer listed.")


def forget(item_id):
    """Take a takeoff off the list (its folder is left where it is)."""
    d = _load()
    d["items"] = [i for i in d["items"] if i["id"] != item_id]
    _store(d)


# ---- which emails ---------------------------------------------------------------

def _addr(v):
    return (email.utils.parseaddr(str(v or ""))[1] or "").strip().lower()


def allowed(sender, cfg):
    """True for mail from the mailbox's own address (plus forms of it) or a
    listed sender: exact addresses, or *@company.com."""
    s = _addr(sender)
    if not s:
        return False
    own = {_addr(cfg.get("user")), _addr(cfg.get("address"))}
    own |= {re.sub(r"\+[^@]*@", "@", o) for o in own if o}
    if re.sub(r"\+[^@]*@", "@", s) in own:
        return True
    for pat in re.split(r"[;,\s]+", str(cfg.get("senders") or "")):
        pat = pat.strip().lower()
        if pat and fnmatch.fnmatchcase(s, pat):
            return True
    return False


def wanted(msg, cfg):
    """True when the email is meant for Email In: sent to the plus
    address, or (with none set) with the keyword in its subject."""
    addr = _addr(cfg.get("address"))
    if addr:
        to = " ".join(str(msg.get(h) or "") for h in
                      ("To", "Cc", "Delivered-To", "X-Original-To")).lower()
        return addr in to
    word = str(cfg.get("keyword") or "").strip().lower()
    return bool(word) and word in str(msg.get("Subject") or "").lower()


def _key(raw, msg):
    mid = str(msg.get("Message-ID") or "").strip()
    return mid or "sha:" + hashlib.sha256(raw).hexdigest()[:32]


# ---- reading the mailbox ------------------------------------------------------

def _imap_date(days):
    d = _dt.date.today() - _dt.timedelta(days=days)
    return d.strftime("%d-%b-%Y")


def fetch_imap(cfg, seen, connect=None, pw=None, also_from=()):
    """[(key, raw bytes)] of the new emails meant for Email In, and of the
    emails from `also_from` (people a takeoff went back to: their replies
    come to your own address, not the plus address). The folder is opened
    read-only and read with BODY.PEEK: nothing is marked read, moved or
    deleted."""
    host = cfg.get("host") or guess_host(cfg.get("user"))
    if not host or not cfg.get("user"):
        raise EmailInError("Set up the mailbox first: File > Email Plans In "
                           "> Set Up.")
    pw = password() if pw is None else pw
    if not pw:
        raise EmailInError("No password is saved for the mailbox. Most "
                           "providers want an app password: see Set Up.")
    port = int(cfg.get("port") or 993)
    if connect is None:
        import ssl
        ctx = ssl.create_default_context()
        if host in ("127.0.0.1", "localhost"):
            # Proton Mail Bridge listens here with its own certificate
            connect = (lambda h, p: imaplib.IMAP4(h, p)) if port == 1143 \
                else (lambda h, p: imaplib.IMAP4_SSL(h, p, ssl_context=ctx))
        else:
            connect = (lambda h, p: imaplib.IMAP4_SSL(h, p, ssl_context=ctx))
    try:
        m = connect(host, port)
    except OSError as e:
        raise EmailInError(f"Couldn't reach {host}:{port} ({e}).")
    out = []
    try:
        try:
            m.login(cfg["user"], pw)
        except imaplib.IMAP4.error as e:
            raise EmailInError("The mailbox refused the sign-in. Check the "
                               "address and use an app password if your "
                               f"provider asks for one ({e}).")
        typ, _ = m.select(_quote(cfg.get("mailbox") or "INBOX"),
                          readonly=True)
        if typ != "OK":
            raise EmailInError(f"There is no folder named "
                               f"{cfg.get('mailbox')!r} in the mailbox.")
        crit = ["SINCE", _imap_date(DAYS)]
        addr = _addr(cfg.get("address"))
        if addr:
            crit += ["TO", _quote(addr)]
        elif cfg.get("keyword"):
            crit += ["SUBJECT", _quote(cfg["keyword"])]
        typ, data = m.uid("SEARCH", None, *crit)
        uids = (data[0] or b"").split() if typ == "OK" and data else []
        for who in list(dict.fromkeys(a for a in also_from if a))[:20]:
            typ, data = m.uid("SEARCH", None, "SINCE", _imap_date(DAYS),
                              "FROM", _quote(who))
            for u in (data[0] or b"").split() if typ == "OK" and data \
                    else []:
                if u not in uids:
                    uids.append(u)
        uids.sort(key=lambda u: int(u) if u.isdigit() else 0)
        for uid in reversed(uids[-200:]):
            if len(out) >= MAX_PER_CHECK:
                break
            typ, data = m.uid("FETCH", uid, "(RFC822.SIZE BODY.PEEK[HEADER."
                              "FIELDS (MESSAGE-ID)])")
            head, size = b"", 0
            for part in data or []:
                if isinstance(part, tuple):
                    mm = re.search(rb"RFC822\.SIZE (\d+)", part[0])
                    size = int(mm.group(1)) if mm else size
                    head = part[1] or b""
            mid = email.message_from_bytes(head).get("Message-ID", "")
            mid = str(mid).strip()
            if mid and mid in seen:
                continue
            if size > MAX_MAIL:
                log.info("email in: an email of %d bytes skipped", size)
                if mid:
                    seen.add(mid)
                continue
            typ, data = m.uid("FETCH", uid, "(BODY.PEEK[])")
            raw = next((p[1] for p in data or [] if isinstance(p, tuple)),
                       None)
            if raw:
                out.append((mid, raw))
    finally:
        try:
            m.logout()
        except Exception:                                 # noqa: BLE001
            pass
    return out


def _quote(s):
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'


def fetch_folder(cfg, seen):
    """[(key, raw bytes or path)] new in the Email In folder: saved emails
    (.eml, .msg) and bare PDFs or .zip files a mail rule saved there.
    Nothing in the folder is moved or changed."""
    folder = cfg.get("folder") or ""
    if not folder or not os.path.isdir(folder):
        raise EmailInError("Pick the folder your mail program saves emails "
                           "or attachments into: File > Email Plans In > "
                           "Set Up.")
    out = []
    now = time.time()
    for name in sorted(os.listdir(folder)):
        p = os.path.join(folder, name)
        low = name.lower()
        if not low.endswith((".eml", ".msg", ".pdf", ".zip")) or \
                not os.path.isfile(p):
            continue
        st = os.stat(p)
        if now - st.st_mtime < SETTLE_S or st.st_size > MAX_MAIL:
            continue
        key = f"file:{name}:{int(st.st_mtime)}:{st.st_size}"
        if key in seen:
            continue
        out.append((key, p))
        if len(out) >= MAX_PER_CHECK:
            break
    return out


# ---- one email --------------------------------------------------------------------

def parse(raw):
    """{"from", "reply_to", "subject", "date", "body", "files": [(name,
    bytes)], "msg"} - only real PDFs and .zip files are kept."""
    from . import emldrop, outlookdrop
    if raw[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        from . import msgfile
        found, msg = msgfile.attachments(raw), email.message.EmailMessage()
    else:
        msg = email.message_from_bytes(raw, policy=email.policy.default)
        found = emldrop._attachments(msg)
    files, left = [], 0
    for name, data in found:
        if not outlookdrop._takes(name):
            continue
        real = outlookdrop._is_zip(data) if name.lower().endswith(".zip") \
            else outlookdrop.is_pdf(data)
        if not real or len(files) >= MAX_PDFS:
            left += 1
            continue
        files.append((name, data))
    body = ""
    try:
        part = msg.get_body(preferencelist=("plain",))
        body = part.get_content() if part is not None else ""
    except Exception:                                     # noqa: BLE001
        body = ""
    return {"from": str(msg.get("From") or ""),
            "reply_to": str(msg.get("Reply-To") or msg.get("From") or ""),
            "subject": str(msg.get("Subject") or ""),
            "date": str(msg.get("Date") or ""),
            "message_id": str(msg.get("Message-ID") or ""),
            "body": str(body)[:20000], "files": files, "left_out": left,
            "msg": msg}


def _safe(name, most=60):
    s = re.sub(r"[^\w .,()&+-]+", " ", str(name or "")).strip(" .")
    s = re.sub(r"\s+", " ", s)
    return (s[:most].rstrip(" .") or "Plans")


def _job_folder(out, subject):
    stamp = _dt.datetime.now().strftime("%Y-%m-%d %H%M")
    base = os.path.join(out, f"{stamp} {_safe(subject, 50)}")
    path, n = base, 2
    while os.path.exists(path):
        path, n = f"{base} ({n})", n + 1
    os.makedirs(path)
    return path


def save_plans(files, folder):
    """The email's PDFs (and the PDFs in its .zip files) saved in `folder`
    and put together into one plan set. -> (plans.pdf path, [names])."""
    import fitz
    from . import outlookdrop, zipdrop
    src = os.path.join(folder, "From the email")
    os.makedirs(src, exist_ok=True)
    pdfs = []
    for name, data in files:
        p = outlookdrop._save(src, name, data)
        if p.lower().endswith(".zip"):
            got = zipdrop.extract(p, base=src)
            pdfs += got.get("paths") or []
        else:
            pdfs.append(p)
    pdfs = pdfs[:MAX_PDFS]
    if not pdfs:
        raise EmailInError("There is no PDF attached to the email.")
    out = fitz.open()
    names = []
    for p in pdfs:
        try:
            with fitz.open(p) as d:
                if d.needs_pass:
                    names.append(os.path.basename(p) + " (password - left "
                                 "out)")
                    continue
                out.insert_pdf(d)
                names.append(os.path.basename(p))
        except Exception:                                 # noqa: BLE001
            names.append(os.path.basename(p) + " (damaged - left out)")
    if not out.page_count:
        raise EmailInError("None of the PDFs could be opened.")
    plans = os.path.join(folder, "Plans.pdf")
    out.save(plans, garbage=1, deflate=True)
    out.close()
    return plans, names


# ---- the takeoff --------------------------------------------------------------

def take_off(plans, out_pdf, progress=None, sheet_seconds=None):
    """AI Takeoff over the whole set, on this PC, written into `out_pdf` the
    way the desktop writes it: AI measurements marked for review until a
    person accepts them. -> {"rows", "res", "added", "summary", "sheets":
    {page: "A1.1 FLOOR PLAN"}}"""
    import fitz
    from . import ai_quantities, aitakeoff as ait, annotate, assemblies
    doc = fitz.open(plans)
    try:
        rows = ait.plan_set(doc)
        sheets = {r["page"]: " ".join(x for x in (r.get("number"),
                                                    r.get("title")) if x)
                  for r in rows}
        if not any(r.get("engines") for r in rows):
            res = {"marks": [], "scales": [], "assemblies": {},
                   "sheets": {}, "problems": ["No sheet AI Takeoff measures "
                                              "was found in the set."]}
            n = 0
        else:
            work = fitz.open("pdf", doc.tobytes())
            try:
                res = ait.run(work, rows, progress,
                              sheet_time_limit=sheet_seconds)
            finally:
                work.close()
            marks = [(p, "set_scale", {"ppu": ppu, "unit": unit,
                                       "name": label})
                     for p, label, ppu, unit in res["scales"]]
            try:
                from . import name_memory
                name_memory.rename_result(
                    res, name_memory.rename_marks(res["marks"]))
            except Exception:                             # noqa: BLE001
                log.debug("name memory not applied", exc_info=True)
            new, _dup = ait.skip_repeats(doc, ait.pencil(res["marks"]))
            n = 0
            for p, kind, payload in marks + new:
                try:
                    if annotate.apply_op(doc, annotate.new_op(kind, p,
                                                              **payload),
                                         fresh=True):
                        n += 1
                except Exception:                         # noqa: BLE001
                    log.exception("email in: %s on page %s not added",
                                  kind, p)
            for a in res["assemblies"].values():
                assemblies.set_job_assembly(doc, a)
            try:
                ai_quantities.store(doc, res, [r["page"] for r in rows
                                               if r.get("engines")])
            except Exception:                             # noqa: BLE001
                log.warning("AI quantities not stored", exc_info=True)
        unit = next((r["scale"][2] for r in rows if r.get("scale")), "ft")
        try:
            summary = ait.summary_text(rows, res, unit)
        except Exception:                                 # noqa: BLE001
            summary = "; ".join(res.get("problems") or [])
        doc.save(out_pdf, garbage=1, deflate=True)
    finally:
        doc.close()
    return {"rows": rows, "res": res, "added": n, "summary": summary,
            "sheets": sheets}


def zone(rect, page_rect, rooms=()):
    """Where on the sheet a mark is: the room it's in, when the takeoff
    found one there, else the part of the sheet (top left ... bottom
    right)."""
    import fitz
    r = fitz.Rect(rect)
    c = fitz.Point((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2)
    best = None
    for name, rr in rooms:
        rr = fitz.Rect(rr)
        if rr.contains(c) and rr != r and (best is None or
                                            rr.get_area() < best[1]):
            best = (name, rr.get_area())
    if best:
        return best[0]
    w, h = page_rect.width or 1, page_rect.height or 1
    col = ("left", "centre", "right")[min(2, int(3 * (c.x - page_rect.x0)
                                                  / w))]
    row = ("top", "middle", "bottom")[min(2, int(3 * (c.y - page_rect.y0)
                                                  / h))]
    return "middle" if (row, col) == ("middle", "centre") else f"{row} {col}"


def lines(doc, sheets=None):
    """Every takeoff measurement with its evidence: [{item, qty, unit,
    sheet, page, zone, found, status}] - AI measurements waiting for
    review included, marked so."""
    from . import ai_quantities, annotate
    sheets = sheets or {}
    items_ = annotate.takeoff_items(doc)
    rooms = {}
    for it in items_:
        if it["type"] == "area" and it.get("label"):
            rooms.setdefault(it["page"], []).append(
                (str(it["label"]).split("\n")[0][:40], it["rect"]))
    out = []
    for it in items_:
        pno = it["page"]
        try:
            prect = doc[pno].rect
        except Exception:                                 # noqa: BLE001
            continue
        out.append({"item": it.get("group") or str(it["type"]).title(),
                    "qty": float(it["value"] or 0) *
                    float(it.get("multiplier") or 1),
                    "unit": it.get("unit") or "",
                    "sheet": sheets.get(pno) or f"Page {pno + 1}",
                    "page": pno + 1,
                    "zone": zone(it["rect"], prect, rooms.get(pno, ())),
                    "found": "AI Takeoff" if it.get("origin") else
                    "measured by hand",
                    "status": CHECK if it.get("pending") else "Taken off"})
    try:
        for q in ai_quantities.rows(doc):
            pno = q.get("page")
            out.append({"item": q["name"], "qty": float(q["qty"] or 0),
                        "unit": q.get("unit") or "",
                        "sheet": sheets.get(pno, "") if pno is not None
                        else "whole set",
                        "page": (pno + 1) if pno is not None else "",
                        "zone": "worked out, not drawn",
                        "found": "AI Takeoff (worked out)",
                        "status": "Taken off"})
    except Exception:                                     # noqa: BLE001
        log.debug("worked-out quantities left out", exc_info=True)
    out.sort(key=lambda r: (str(r["page"]).zfill(5), r["item"].lower()))
    return out


def _tab(name, used):
    t = re.sub(r"[\[\]:*?/\\]", " ", str(name))[:28].strip() or "Sheet"
    base, n = t, 2
    while t.lower() in used:
        t = f"{base[:24]} ({n})"
        n += 1
    used.add(t.lower())
    return t


def write_xlsx(doc, path, rows, sheets=None, title="", note=""):
    """The Excel takeoff: a Summary tab (item, total, unit), a Takeoff tab
    (every line with its sheet, page, zone, how it was found and its
    status) and an evidence tab per sheet with a picture of the sheet and
    the takeoff drawn on it."""
    import io
    from openpyxl import Workbook
    from openpyxl.styles import Font
    from . import safecell
    sheets = sheets or {}
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    ws.append([safecell.safe_cell(title or "Takeoff")])
    ws["A1"].font = Font(bold=True, size=14)
    ws.append([f"Taken off by QuantiSheet AI Takeoff on "
               f"{_dt.date.today():%B %d, %Y}. Lines marked Check are "
               "ones the AI was unsure of."])
    if note:
        ws.append([safecell.safe_cell(note)[:500]])
    ws.append([])
    ws.append(["Item", "Total", "Unit", "Lines", "Still to check"])
    for c in ws[ws.max_row]:
        c.font = Font(bold=True)
    tot = {}
    for r in rows:
        k = (r["item"], r["unit"])
        t = tot.setdefault(k, [0.0, 0, 0])
        t[0] += r["qty"]
        t[1] += 1
        t[2] += r["status"] == CHECK
    for (name, unit), (q, n, chk) in sorted(tot.items()):
        ws.append([safecell.safe_cell(name), _c2(q), unit, n, chk])
    ws.column_dimensions["A"].width = 44
    used = {"summary", "takeoff"}
    tabs = {}
    pages = sorted({r["page"] for r in rows if isinstance(r["page"], int)})
    for pno in pages[:EVIDENCE_TABS]:
        tabs[pno] = _tab(sheets.get(pno - 1) or f"Page {pno}", used)
    tk = wb.create_sheet("Takeoff")
    tk.append(["Item", "Quantity", "Unit", "Sheet", "Page", "Zone",
               "Found by", "Status", "Evidence tab"])
    for c in tk[1]:
        c.font = Font(bold=True)
    for r in rows:
        tk.append([safecell.safe_cell(r["item"]), _c2(r["qty"]), r["unit"],
                   safecell.safe_cell(r["sheet"]), r["page"],
                   safecell.safe_cell(r["zone"]), r["found"], r["status"],
                   tabs.get(r["page"], "")])
    for col, wdt in zip("ABCDEFGHI", (36, 11, 8, 30, 6, 22, 22, 26, 22)):
        tk.column_dimensions[col].width = wdt
    tk.freeze_panes = "A2"
    try:
        from openpyxl.drawing.image import Image
    except Exception:                                     # noqa: BLE001
        Image = None
    for pno, tab in tabs.items():
        ev = wb.create_sheet(tab)
        ev.append([f"{sheets.get(pno - 1) or 'Page'} (page {pno}): the "
                   "takeoff as drawn by AI Takeoff"])
        ev["A1"].font = Font(bold=True)
        n = sum(1 for r in rows if r["page"] == pno)
        ev.append([f"{n} line(s) on this sheet; see the Takeoff tab."])
        if Image is None:
            continue
        try:
            page = doc[pno - 1]
            zoom = min(1400.0 / max(page.rect.width, 1), 2.0)
            import fitz
            pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom),
                                  annots=True)
            img = Image(io.BytesIO(pix.tobytes("png")))
            ev.add_image(img, "A4")
        except Exception:                                 # noqa: BLE001
            log.warning("evidence picture for page %s left out", pno,
                        exc_info=True)
    wb.properties.creator = "QuantiSheet"
    wb.save(path)
    return path


# ---- one email, start to end ------------------------------------------------

def _id(key):
    return hashlib.sha256(str(key).encode()).hexdigest()[:12]


def process(key, raw_or_path, cfg, progress=None):
    """Take one email (or one file from the Email In folder) to a takeoff
    that waits for review. -> the listed item."""
    import fitz
    if isinstance(raw_or_path, str):
        path = raw_or_path
        low = path.lower()
        if low.endswith((".pdf", ".zip")):
            with open(path, "rb") as f:
                data = f.read()
            mail = {"from": cfg.get("user") or "", "reply_to": "",
                    "subject": os.path.splitext(os.path.basename(path))[0],
                    "date": "", "message_id": "", "body": "",
                    "files": [(os.path.basename(path), data)],
                    "left_out": 0, "msg": None, "bare": True}
        else:
            with open(path, "rb") as f:
                mail = parse(f.read())
    else:
        mail = parse(raw_or_path)
    it = {"id": _id(key), "key": key, "from": mail["from"],
          "reply_to": mail["reply_to"], "subject": mail["subject"],
          "message_id": mail.get("message_id") or "",
          "received": mail["date"] or _dt.datetime.now().isoformat(
              timespec="minutes"),
          "taken": _dt.datetime.now().isoformat(timespec="minutes"),
          "folder": "", "job": "", "xlsx": "", "summary": "",
          "status": FAILED, "files": [], "added": 0}
    if not mail.get("bare") and not allowed(mail["from"], cfg):
        it["status"] = SKIPPED
        it["summary"] = (f"{_addr(mail['from']) or 'An unknown sender'} "
                         "isn't on the list of senders, so this email was "
                         "not taken off. Add them in Set Up to take their "
                         "emails.")
        return it
    try:
        folder = _job_folder(cfg.get("out") or default_out(),
                             mail["subject"] or "Emailed plans")
        it["folder"] = folder
        if mail["body"].strip():
            with open(os.path.join(folder, "Email.txt"), "w",
                      encoding="utf-8") as f:
                f.write(f"From: {mail['from']}\nSubject: {mail['subject']}"
                        f"\nDate: {mail['date']}\n\n{mail['body']}")
        plans, names = save_plans(mail["files"], folder)
        it["files"] = names
        base = _safe(mail["subject"] or "Plans", 50)
        job = os.path.join(folder, f"{base} - takeoff.pdf")
        got = take_off(plans, job, progress)
        it["job"], it["added"] = job, got["added"]
        it["summary"] = got["summary"]
        it["sheets"] = {str(k): v for k, v in got["sheets"].items()}
        it["note"] = (("Notes in the email: " +
                       " ".join(mail["body"].split())[:300])
                      if mail["body"].strip() else "")
        it["xlsx"] = os.path.join(folder, f"{base} - takeoff.xlsx")
        it.update(excel(it))
        it["status"] = READY
    except Exception as e:                                # noqa: BLE001
        log.warning("email in: takeoff failed", exc_info=True)
        it["status"] = FAILED
        it["summary"] = f"Couldn't take it off: {e}"
    return it


def excel(it):
    """(Re)write the item's Excel takeoff from its job PDF as it is now, so
    what goes back is the takeoff after your check. -> {"lines", "to_check"}"""
    import fitz
    sheets = {int(k): v for k, v in (it.get("sheets") or {}).items()}
    doc = fitz.open(it["job"])
    try:
        rows = lines(doc, sheets)
        write_xlsx(doc, it["xlsx"], rows, sheets,
                   title=it.get("subject") or "Takeoff",
                   note=it.get("note") or "")
    finally:
        doc.close()
    return {"lines": len(rows),
            "to_check": sum(1 for r in rows if r["status"] == CHECK)}


def check_now(cfg=None, progress=None, imap=None, pw=None):
    """Look for new emails (or files in the Email In folder) and take each
    one off. -> [new items]. `imap`: a connect(host, port) for tests."""
    cfg = cfg or config()
    d = _load()
    seen = set(d["seen"])
    sent = [i for i in d["items"] if i.get("status") == SENT]
    if cfg.get("how") == "folder":
        got = fetch_folder(cfg, seen)
    else:
        got = fetch_imap(cfg, seen, imap, pw,
                         also_from=[i.get("sent_to") for i in sent[-20:]])
    new = []
    for key, raw in got:
        parent = None
        if not isinstance(raw, str):
            msg = email.message_from_bytes(raw, policy=email.policy.default)
            parent = follow_up_of(msg, sent)
            if parent is None and not wanted(msg, cfg):
                if key:
                    seen.add(key)
                continue
            key = key or _key(raw, msg)
        elif raw.lower().endswith((".eml", ".msg")):
            try:
                with open(raw, "rb") as f:
                    head = f.read(MAX_MAIL)
                parent = follow_up_of(email.message_from_bytes(
                    head, policy=email.policy.default), sent)
            except Exception:                             # noqa: BLE001
                parent = None
        if key in seen:
            continue
        if parent is not None:
            it = follow_up(key, raw, parent, cfg)
        else:
            it = process(key, raw, cfg, progress)
        seen.add(key)
        d = _load()
        d["seen"] = list(dict.fromkeys(d["seen"] + [key]))
        d["items"].append(it)
        _store(d)
        new.append(it)
    if got:
        d = _load()
        d["seen"] = list(dict.fromkeys(d["seen"] + sorted(seen)))
        _store(d)
    return new


# ---- after review ----------------------------------------------------------------

def mark_reviewed(item_id, by=None):
    it = item(item_id)
    if it is None:
        raise EmailInError("That emailed takeoff is no longer listed.")
    if it.get("kind") == "question":
        raise EmailInError("Read the draft answer and use Approve and "
                           "Send.")
    if it["status"] not in (READY, REVIEWED, SENT):
        raise EmailInError("There is no takeoff to review for this email.")
    return _update(item_id, status=REVIEWED if it["status"] != SENT
                   else SENT, reviewed=_dt.datetime.now().isoformat(
                       timespec="minutes"),
                   reviewed_by=by or settings.author())


def reply_text(it):
    return ("Hello,\n\nThe takeoff for the plans you sent is attached: the "
            "Excel takeoff (every line with its sheet, page and zone, and "
            "a picture of each sheet with the takeoff drawn on it) and a "
            "review copy of the drawings with the takeoff on them. Unit "
            "prices are not included.\n\n"
            f"{it.get('lines', 0)} line(s) were taken off and checked "
            "before this was sent.\n\nThanks,\n" + (settings.author() or ""))


def send_back(item_id, to=None, review_copy=True, send=None):
    """Reply to the sender with the Excel takeoff and a Review Copy (no unit
    prices) of the job. Only a takeoff marked reviewed goes out, and it is
    opened in Outlook or the mail program for a last look (mail.send; the
    review setting decides). -> how it went out."""
    import fitz
    from . import mail, reviewcopy
    it = item(item_id)
    if it is None:
        raise EmailInError("That emailed takeoff is no longer listed.")
    if it.get("kind") == "question":
        return send_answer(item_id, send=send)
    if it["status"] not in (REVIEWED, SENT):
        raise EmailInError("Check the takeoff first: open it, check the AI "
                           "measurements, then Mark Reviewed. Nothing was "
                           "sent.")
    to = to or _addr(it.get("reply_to")) or _addr(it.get("from"))
    if not to:
        raise EmailInError("There is no address to reply to.")
    if not it.get("job") or not os.path.isfile(it["job"]):
        raise EmailInError(f"The takeoff file isn't there any more: "
                           f"{it.get('job')}. Nothing was sent.")
    it.update(excel(it))            # the takeoff as you left it
    _update(item_id, lines=it["lines"], to_check=it["to_check"])
    att = [it["xlsx"]]
    if review_copy:
        out = os.path.splitext(it["job"])[0] + reviewcopy.SUFFIX
        with fitz.open(it["job"]) as doc:
            r = reviewcopy.make(doc, out, allow_unprotected=True)
        if r["bad"]:
            raise EmailInError(reviewcopy.message(r, os.path.basename(out)))
        att.append(out)
    subj = it.get("subject") or "Plans"
    subj = subj if subj.lower().startswith("re:") else "Re: " + subj
    how = (send or mail.send)(to, subj, reply_text(it), attachments=att,
                              display=True)
    _update(item_id, status=SENT, sent=_dt.datetime.now().isoformat(
        timespec="minutes"), sent_to=to, sent_how=how)
    return how


# ---- follow-up questions (a reply to a takeoff that went back) -------------------

_PREFIX = re.compile(r"^\s*((re|fw|fwd|aw|sv|antw)\s*(\[\d+\])?\s*:\s*)+",
                     re.I)


def norm_subject(s):
    return re.sub(r"\s+", " ", _PREFIX.sub("", str(s or ""))).strip().lower()


def follow_up_of(msg, sent):
    """The sent takeoff this email answers: from the person it went to, on
    the same subject (Re: Re: ... counts once). None when it isn't one."""
    who = _addr(msg.get("From"))
    subj = norm_subject(msg.get("Subject"))
    if not who or not subj:
        return None
    for it in reversed(sent):
        if it.get("kind") == "question":
            continue
        if who in (_addr(it.get("sent_to")), _addr(it.get("reply_to")),
                   _addr(it.get("from"))) and \
                norm_subject(it.get("subject")) == subj:
            return it
    return None


_QUOTE = re.compile(r"^(>|On .{0,200}wrote:?\s*$|-{2,}\s*Original Message|"
                    r"From:\s|Sent from my |_{5,})", re.I)


def question_text(body):
    """The new words of a reply: the quoted email below it left out."""
    out = []
    for ln in str(body or "").splitlines():
        if _QUOTE.match(ln.strip()):
            break
        out.append(ln)
    return "\n".join(out).strip()[:4000]


USE_AI = True               # the AI on this PC words the answer when it runs


def draft_answer(job, question, sheets=None, ask=None, use_ai=None):
    """A draft answer to a follow-up question about an emailed takeoff, from
    the takeoff itself (quantities by item and sheet) and the plans' own
    words (Ask the Project), all on this PC. -> {"text", "found",
    "sources": [where]}. Never sent by itself."""
    import fitz
    from . import askproject
    sheets = {int(k): v for k, v in (sheets or {}).items()}
    use_ai = USE_AI if use_ai is None else use_ai
    with fitz.open(job) as doc:
        rows = lines(doc, sheets)
        chunks = askproject.sources(doc, doc_name="Plans")
    tot = {}
    for r in rows:
        k = (r["item"], r["unit"])
        t = tot.setdefault(k, [0.0, {}])
        t[0] += r["qty"]
        t[1][r["sheet"]] = t[1].get(r["sheet"], 0.0) + r["qty"]
    q = set(askproject._words(question))
    said, sources = [], []
    for (name, unit), (qty, by) in sorted(tot.items()):
        if q & set(askproject._words(name)):
            parts = ", ".join(f"{sh} {_c2(v):,g}" for sh, v in by.items())
            said.append(f"{name}: {_c2(qty):,g} {unit}" +
                        (f" ({parts})" if len(by) > 1 else
                         f" on {next(iter(by))}"))
            sources.append("the takeoff")
    if not said and re.search(r"\b(total|everything|all|summary|"
                              r"quantities)\b", question, re.I):
        said = [f"{n}: {_c2(v[0]):,g} {u}" for (n, u), v in
                sorted(tot.items())][:30]
        sources.append("the takeoff")
    # the takeoff totals are passages too, so a question in other words
    # can still find them
    for (name, unit), (qty, _by) in tot.items():
        chunks.append({"ref": ("takeoff", name),
                       "where": "Takeoff",
                       "text": f"{name}: {_c2(qty):,g} {unit} taken off",
                       "_w": __import__("collections").Counter(
                           askproject._words(f"{name} {unit} quantity "
                                             "count total"))})
    plans = ""
    try:
        res = askproject.answer(question, chunks, ask=ask, use_ai=use_ai)
        plans = res.get("answer") if res.get("ai") else ""
        plans = plans or askproject.direct_text(res.get("direct"))
        if plans and plans != askproject.NOT_FOUND:
            sources += [h["where"] for h in res.get("hits") or []
                        if h["where"] != "Takeoff"][:3]
        else:
            plans = ""
    except Exception:                                     # noqa: BLE001
        log.warning("email in: plans not searched", exc_info=True)
    body = []
    if said:
        body.append("From the takeoff:\n" + "\n".join(f"- {x}"
                                                       for x in said))
    if plans and plans not in "\n".join(said):
        body.append("From the plans: " + plans)
    found = bool(body)
    if not found:
        body.append("I couldn't find that in the plans or the takeoff. "
                    "I'll check and come back to you.")
    text = "Hello,\n\n" + "\n\n".join(body) + "\n\nThanks,\n" + \
        (settings.author() or "")
    return {"text": text, "found": found,
            "sources": list(dict.fromkeys(sources))}


def follow_up(key, raw_or_path, parent, cfg):
    """A reply to a takeoff that went back: a question, answered in a
    draft that waits for your review; a reply with new plans attached is
    taken off as new plans instead."""
    if isinstance(raw_or_path, str):
        with open(raw_or_path, "rb") as f:
            raw_or_path = f.read()
    mail = parse(raw_or_path)
    if mail["files"]:
        cfg = dict(cfg, senders=(cfg.get("senders") or "") + " " +
                   _addr(mail["from"]))
        return process(key, raw_or_path, cfg)
    question = question_text(mail["body"])
    it = {"id": _id(key), "key": key, "kind": "question",
          "parent": parent["id"], "from": mail["from"],
          "reply_to": mail["reply_to"], "subject": mail["subject"],
          "message_id": mail.get("message_id") or "",
          "received": mail["date"], "taken": _dt.datetime.now().isoformat(
              timespec="minutes"),
          "folder": parent.get("folder", ""), "job": parent.get("job", ""),
          "xlsx": parent.get("xlsx", ""), "sheets": parent.get("sheets"),
          "question": question, "status": FAILED, "lines": "",
          "to_check": ""}
    if not question:
        it["summary"] = "The reply had no question in it."
        it["status"] = SKIPPED_EMPTY
        return it
    try:
        d = draft_answer(parent["job"], question, parent.get("sheets"))
        it.update(draft=d["text"], found=d["found"], sources=d["sources"],
                  status=READY,
                  summary=("Question: " + question[:300] + "\n\nA draft "
                           "answer is ready. " + (
                               "It comes from " + ", ".join(d["sources"]) +
                               "." if d["found"] else
                               "Nothing in the plans or the takeoff "
                               "answered it, so the draft says you'll "
                               "check.") + " Read and change it, then "
                           "Approve and Send."))
    except Exception as e:                                # noqa: BLE001
        log.warning("email in: no draft answer", exc_info=True)
        it["summary"] = f"Question: {question[:300]}\n\nNo draft: {e}"
        it.update(draft="", status=READY)
    return it


def approve_answer(item_id, text, by=None):
    """Your reviewed answer, as you left it: only an approved answer can
    be sent."""
    it = item(item_id)
    if it is None or it.get("kind") != "question":
        raise EmailInError("That question is no longer listed.")
    text = str(text or "").strip()
    if not text:
        raise EmailInError("Write the answer first. Nothing was sent.")
    return _update(item_id, answer=text, status=REVIEWED,
                   reviewed=_dt.datetime.now().isoformat(timespec="minutes"),
                   reviewed_by=by or settings.author())


def send_answer(item_id, send=None):
    """Reply to the question with your approved answer, opened in Outlook
    or the mail program for a last look."""
    from . import mail
    it = item(item_id)
    if it is None or it.get("kind") != "question":
        raise EmailInError("That question is no longer listed.")
    if it["status"] not in (REVIEWED, SENT) or not it.get("answer"):
        raise EmailInError("Read the draft answer and approve it first. "
                           "Nothing was sent.")
    to = _addr(it.get("reply_to")) or _addr(it.get("from"))
    subj = it.get("subject") or "Takeoff"
    subj = subj if subj.lower().startswith("re:") else "Re: " + subj
    how = (send or mail.send)(to, subj, it["answer"], display=True)
    _update(item_id, status=SENT, sent=_dt.datetime.now().isoformat(
        timespec="minutes"), sent_to=to, sent_how=how)
    return how
