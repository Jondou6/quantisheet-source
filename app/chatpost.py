"""Team Chat (Dec 12, Jon: "yes" to posting job updates into a job's Chat A,
Chat B or Chat C channel; "need more workflow built in").

Nothing is sent until someone pastes a channel's incoming-webhook address
in Project > Team Chat. Then QuantiSheet posts, from this computer, the
updates that channel asked for:

    New RFI, RFI answered, RFI overdue          (Project Center)
    Submittal sent for review / returned        (Project Center)
    Punch item assigned / ready for review / closed
    Daily log submitted, change event opened / approved or rejected
    Bid won or lost, bid due tomorrow           (Bid Board)
    Addendum or new sheets in the plan folder   (Watch Plan Folder)
    Morning summary: what is overdue, what is due this week

Each post is a card with the item's facts, a mention of whoever has the
ball (when the Who's Who list says who they are in that chat), and
buttons that open the item in QuantiSheet: Answer RFI, Record Response,
Open on Drawing. The buttons go to quantisheet.com/app/open.html with the
item in the part of the link after "#", which a browser never sends to a
server; that page opens QuantiSheet (quantisheet://item?...) on a
computer, or says which job, item and sheet it is on a phone.

Workflow steps that run here when an update happens (each one ticked on
or off in Team Chat > Workflow):

    rfi_to_change   an RFI answered or closed with a cost impact starts a
                    change event, linked to the RFI
    addenda_gate    an addendum arriving in the watched plan folder is
                    logged in the Addenda Gate at once, so the bid can't
                    go out until it is priced
    remind          an overdue RFI, submittal or punch item is named in
                    the morning summary every day until it is closed

Channels and the Who's Who list are kept in this computer's settings; the
webhook addresses are secrets (secretstore: Windows DPAPI, the macOS
Keychain, the Linux Secret Service). Updates that can't be sent (no
internet) wait in an outbox beside the settings and go when the
connection is back, for up to two days.

Pure Python, no Qt (the web version builds its cards with this module).
"""
import datetime as _dt
import json
import logging
import os
import threading
import uuid
from urllib.parse import quote, urlencode, urlsplit

from . import extnames
from .dmoney import c2 as _c2

log = logging.getLogger(__name__)

CONFIG = "team_chat"            # settings key
OUTBOX = "team_chat_outbox.json"
KEEP_SENT = 800                 # remembered "already posted" keys
GIVE_UP_H = 48                  # an outbox post older than this is dropped
LINK_BASE = "https://quantisheet.com/app/open.html"
KINDS = {"chat_a": "Chat A", "chat_b": "Chat B",
         "chat_c": "Chat C"}

# event key -> (label, group)
EVENTS = {
    "rfi_new": ("New RFI", "RFIs"),
    "rfi_answered": ("RFI answered or closed", "RFIs"),
    "submittal_sent": ("Submittal sent for review", "Submittals"),
    "submittal_returned": ("Submittal returned (approved, revise, "
                           "rejected)", "Submittals"),
    "punch_new": ("Punch item assigned", "Punch list"),
    "punch_ready": ("Punch item ready for review", "Punch list"),
    "punch_closed": ("Punch item closed", "Punch list"),
    "daily": ("Daily log submitted", "Field"),
    "change_new": ("Change event opened", "Cost"),
    "change_decided": ("Change event approved or rejected", "Cost"),
    "bid_result": ("Bid won or lost", "Bidding"),
    "bid_due": ("Bid due tomorrow", "Bidding"),
    "addendum": ("Addendum or new sheets arrived", "Bidding"),
    "digest": ("Morning summary (overdue and due this week)", "Summary"),
}
# a sensible start for a job's channel
DEFAULT_EVENTS = ["rfi_new", "rfi_answered", "submittal_returned",
                  "punch_ready", "daily", "change_decided", "addendum",
                  "digest"]
FLOWS = {
    "rfi_to_change": "When an RFI is answered or closed with a cost impact, "
                     "start a change event from it",
    "addenda_gate": "When an addendum arrives in the watched plan folder, "
                    "log it in the Addenda Gate (the bid waits until it is "
                    "priced)",
    "remind": "Name each overdue RFI, submittal and punch item in the "
              "morning summary every day until it is closed",
}
DEFAULT_FLOWS = {"rfi_to_change": True, "addenda_gate": False,
                 "remind": True}

# Project Center tool -> what the button opens
TOOL_WORDS = {"rfi": "RFI", "submittal": "Submittal", "punch": "Punch Item",
              "daily": "Daily Log", "event": "Change Event"}
_LOCK = threading.RLock()


class ChatError(Exception):
    pass


# ---- the webhook addresses ------------------------------------------------

def kind_of(url):
    """'chat_a', 'chat_b' or 'chat_c' for an incoming-webhook address, or ''.
    Only those three services' own hosts are taken: job updates go
    nowhere else."""
    try:
        u = urlsplit((url or "").strip())
    except ValueError:
        return ""
    if u.scheme != "https" or not u.hostname or u.username or u.password:
        return ""
    h = u.hostname.lower()
    p = u.path or ""
    if h == extnames.CHAT_A_HOST and p.startswith(extnames.CHAT_A_PATH):
        return "chat_a"
    if h == extnames.CHAT_C_HOST and p.startswith(extnames.CHAT_C_PATH) and \
            p.endswith("/messages"):
        return "chat_c"
    if h.endswith(extnames.CHAT_B_HOST_ENDS) and \
            ("/workflows/" in p or "/webhookb2/" in p or
             "/automations/" in p):
        return "chat_b"
    return ""


def why_not(url):
    """A sentence on why this address can't be a channel, or ''."""
    url = (url or "").strip()
    if not url:
        return "Paste the channel's incoming webhook address."
    if kind_of(url):
        return ""
    if extnames.CHAT_A_WORKFLOW in url:
        return ("That is a Chat A workflow link. Use an incoming webhook "
                "(Chat A: Apps > Incoming WebHooks > Add to Chat A, pick the "
                "channel, copy the Webhook URL).")
    if not url.lower().startswith("https://"):
        return "A webhook address starts with https://."
    return ("That isn't a team chat incoming "
            "webhook address (a Chat A incoming webhook, a Chat B "
            "Workflows link, or a Chat C space webhook).")


def _secret_key(cid):
    return f"team_chat_url_{cid}"


def channel_url(ch):
    if ch.get("url"):                       # tests and the web hand it in
        return ch["url"]
    try:
        from . import secretstore
        return secretstore.get_secret(_secret_key(ch["id"]))
    except Exception:                                     # noqa: BLE001
        log.warning("team chat: could not read a webhook", exc_info=True)
        return ""


# ---- settings -------------------------------------------------------------

def config():
    from . import settings
    c = settings.get(CONFIG)
    c = dict(c) if isinstance(c, dict) else {}
    c.setdefault("channels", [])
    c.setdefault("people", {})
    c.setdefault("flows", dict(DEFAULT_FLOWS))
    for k, v in DEFAULT_FLOWS.items():
        c["flows"].setdefault(k, v)
    c.setdefault("paused", False)
    c.setdefault("digest_time", "07:00")
    c.setdefault("link_base", LINK_BASE)
    c.setdefault("sent", {})
    c.setdefault("log", [])
    return c


def save_config(c):
    from . import settings
    c = dict(c)
    c["channels"] = [{k: v for k, v in ch.items() if k != "url"}
                     for ch in c.get("channels", [])]
    sent = c.get("sent") or {}
    if len(sent) > KEEP_SENT:
        keep = sorted(sent.items(), key=lambda kv: kv[1])[-KEEP_SENT:]
        c["sent"] = dict(keep)
    c["log"] = (c.get("log") or [])[-60:]
    settings.set(CONFIG, c)


def active():
    """Cheap: is anything set up to post? (Every Project Center save asks.)"""
    try:
        from . import settings
        c = settings.get(CONFIG)
        if not isinstance(c, dict) or c.get("paused") or \
                not c.get("channels"):
            return False
        from . import policy
        return policy.allowed("teamchat")
    except Exception:                                     # noqa: BLE001
        return False


def add_channel(name, url, events=None, jobs=(), mention="", ball=True):
    """A new channel; the address is checked and kept as a secret."""
    why = why_not(url)
    if why:
        raise ChatError(why)
    name = (name or "").strip() or KINDS[kind_of(url)]
    ch = {"id": uuid.uuid4().hex[:10], "name": name, "kind": kind_of(url),
          "events": list(events if events is not None else DEFAULT_EVENTS),
          "jobs": [j.strip() for j in jobs if j and j.strip()],
          "mention": mention or "", "ball": bool(ball)}
    from . import secretstore
    secretstore.set_secret(_secret_key(ch["id"]), url.strip())
    with _LOCK:
        c = config()
        c["channels"].append(ch)
        save_config(c)
    return ch


def update_channel(cid, url=None, **changes):
    with _LOCK:
        c = config()
        ch = next((x for x in c["channels"] if x["id"] == cid), None)
        if ch is None:
            raise ChatError("That channel isn't set up any more.")
        if url is not None and url.strip():
            why = why_not(url)
            if why:
                raise ChatError(why)
            from . import secretstore
            secretstore.set_secret(_secret_key(cid), url.strip())
            ch["kind"] = kind_of(url)
        for k in ("name", "events", "jobs", "mention", "ball"):
            if k in changes:
                ch[k] = changes[k]
        save_config(c)
        return dict(ch)


def remove_channel(cid):
    with _LOCK:
        c = config()
        c["channels"] = [x for x in c["channels"] if x["id"] != cid]
        save_config(c)
    try:
        from . import secretstore
        secretstore.set_secret(_secret_key(cid), "")
    except Exception:                                     # noqa: BLE001
        log.debug("ignored", exc_info=True)


def for_job(ch, job):
    jobs = [j.lower() for j in ch.get("jobs") or []]
    return not jobs or (job or "").strip().lower() in jobs


def channels_for(event, job, c=None):
    c = c or config()
    if c.get("paused"):
        return []
    return [ch for ch in c["channels"]
            if event in (ch.get("events") or []) and for_job(ch, job)]


# ---- mentions ---------------------------------------------------------------

def handle(people, who, kind):
    """Who's Who: a person's handle in that chat, or ''. A Chat B handle is
    their sign-in email; an email typed as the person counts too."""
    who = (who or "").strip()
    if not who:
        return ""
    for name, h in (people or {}).items():
        if name.strip().lower() == who.lower() and isinstance(h, dict):
            v = (h.get(kind) or "").strip()
            if v:
                return v
    if kind == "chat_b" and "@" in who and " " not in who:
        return who
    return ""


def mention_text(kind, h, name=""):
    """The text that makes the chat notify that person (or everyone)."""
    if not h:
        return ""
    low = h.lower().lstrip("@!")
    if low in ("here", "channel", "everyone", "all"):
        if kind == "chat_a":
            return "<!here>" if low == "here" else "<!channel>"
        if kind == "chat_c":
            return "<users/all>"
        return ""                       # Chat B: a card can't @ everyone
    if kind == "chat_a":
        if h.startswith(("<@", "<!")):
            return h
        if h.upper().startswith(("U", "W")) and h.isalnum():
            return f"<@{h.upper()}>"
        if h.upper().startswith("S") and h.isalnum():
            return f"<!subteam^{h.upper()}>"
        return ""
    if kind == "chat_c":
        if h.startswith("<users/"):
            return h
        if h.startswith("users/"):
            return f"<{h}>"
        if h.isdigit():
            return f"<users/{h}>"
        return ""
    if kind == "chat_b":
        return f"<at>{name or h}</at>" if "@" in h else ""
    return ""


# ---- the card ---------------------------------------------------------------

def link(c, **item):
    """The https link a chat button opens: quantisheet.com/app/open.html
    with the item after '#'. Empty values are left out."""
    q = {k: str(v) for k, v in item.items() if v not in (None, "")}
    base = (c or {}).get("link_base") or LINK_BASE
    return base + "#" + urlencode(q, quote_via=quote)


def card(title, job="", summary="", facts=(), buttons=(), event="",
         who=(), icon=""):
    """One update, the same for every chat: title, a line or two, label /
    value facts, buttons (label, url) and the people to mention."""
    return {"title": title, "job": job, "summary": summary or "",
            "facts": [(str(a), str(b)) for a, b in facts
                      if b not in (None, "")],
            "buttons": [(a, b) for a, b in buttons if b],
            "event": event, "who": [w for w in who if w], "icon": icon}


def _markup_esc(t):
    return str(t).replace("&", "&amp;").replace("<", "&lt;") \
        .replace(">", "&gt;")


def payload(kind, m, people=None, mention=""):
    """The JSON a channel of that kind takes for card m."""
    mentions = []
    for w in m.get("who") or []:
        h = handle(people, w, kind)
        t = mention_text(kind, h, w)
        if t:
            mentions.append((w, h, t))
    extra = mention_text(kind, mention) if mention else ""
    title = (m.get("icon") + " " if m.get("icon") else "") + m["title"]
    ctx = " · ".join(x for x in (m.get("job"), "QuantiSheet") if x)
    plain = title + (f" ({m['job']})" if m.get("job") and
                     m["job"] not in title else "")
    if kind == "chat_a":
        lead = " ".join([t for _, _, t in mentions] +
                        ([extra] if extra else []))
        text = f"*{_markup_esc(title)}*"
        if m.get("summary"):
            text += "\n" + _markup_esc(m["summary"])[:2800]
        if lead:
            text = lead + "\n" + text
        blocks = [{"type": "section",
                   "text": {"type": "mrkdwn", "text": text[:3000]}}]
        if m.get("facts"):
            blocks.append({"type": "section", "fields": [
                {"type": "mrkdwn",
                 "text": f"*{_markup_esc(a)}*\n{_markup_esc(b)}"[:2000]}
                for a, b in m["facts"][:10]]})
        blocks.append({"type": "context", "elements": [
            {"type": "mrkdwn", "text": _markup_esc(ctx)}]})
        if m.get("buttons"):
            els = []
            for i, (lab, url) in enumerate(m["buttons"][:5]):
                b = {"type": "button", "text": {"type": "plain_text",
                                                "text": lab[:75]},
                     "url": url[:3000], "action_id": f"qs{i}"}
                if i == 0:
                    b["style"] = "primary"
                els.append(b)
            blocks.append({"type": "actions", "elements": els})
        return {"text": (lead + " " if lead else "") + plain,
                "blocks": blocks}
    if kind == "chat_c":
        lead = " ".join([t for _, _, t in mentions] +
                        ([extra] if extra else []))
        widgets = []
        if m.get("summary"):
            widgets.append({"textParagraph": {"text": _markup_esc(
                m["summary"])[:3000].replace("\n", "<br>")}})
        for a, b in m.get("facts") or []:
            widgets.append({"decoratedText": {"topLabel": a,
                                              "text": _markup_esc(b),
                                              "wrapText": True}})
        if m.get("buttons"):
            widgets.append({"buttonList": {"buttons": [
                {"text": lab, "onClick": {"openLink": {"url": url}}}
                for lab, url in m["buttons"][:5]]}})
        return {"text": (lead + " " if lead else "") + plain,
                "cardsV2": [{"cardId": "quantisheet", "card": {
                    "header": {"title": title[:200], "subtitle": ctx},
                    "sections": [{"widgets": widgets or [
                        {"textParagraph": {"text": "&nbsp;"}}]}]}}]}
    if kind == "chat_b":
        body = []
        if mentions:
            body.append({"type": "TextBlock", "wrap": True, "text": " ".join(
                t for _, _, t in mentions)})
        body.append({"type": "TextBlock", "text": title, "weight": "Bolder",
                     "size": "Medium", "wrap": True})
        if m.get("summary"):
            body.append({"type": "TextBlock", "text": m["summary"][:3000],
                         "wrap": True})
        if m.get("facts"):
            body.append({"type": "FactSet", "facts": [
                {"title": a, "value": b} for a, b in m["facts"]]})
        body.append({"type": "TextBlock", "text": ctx, "isSubtle": True,
                     "size": "Small", "wrap": True})
        content = {"$schema": "http://adaptivecards.io/schemas/"
                              "adaptive-card.json",
                   "type": "AdaptiveCard", "version": "1.4", "body": body,
                   "actions": [{"type": "Action.OpenUrl", "title": lab,
                                "url": url}
                               for lab, url in m.get("buttons") or []][:5]}
        if mentions:
            content["msteams"] = {"entities": [
                {"type": "mention", "text": t,
                 "mentioned": {"id": h, "name": w}}
                for w, h, t in mentions]}
        return {"type": "message", "summary": plain, "attachments": [
            {"contentType": "application/vnd.microsoft.card.adaptive",
             "contentUrl": None, "content": content}]}
    raise ChatError(f"Not a chat kind: {kind!r}")


# ---- sending ----------------------------------------------------------------

def _outbox_path():
    from . import settings
    return os.path.join(settings.DIR, OUTBOX)


def _read_outbox():
    try:
        with open(_outbox_path(), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, list) else []
    except (OSError, ValueError):
        return []


def _write_outbox(items):
    p = _outbox_path()
    try:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(items, f)
        os.replace(tmp, p)
    except OSError:
        log.warning("team chat: outbox not saved", exc_info=True)


def _urlopen(req, timeout):
    import urllib.request
    return urllib.request.urlopen(req, timeout=timeout)


def send_now(url, body, timeout=12):
    """POST one card. Raises ChatError with what the chat answered."""
    import urllib.error
    import urllib.request
    from . import policy
    policy.check("teamchat", url)
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST", headers={
        "Content-Type": "application/json; charset=UTF-8",
        "User-Agent": "QuantiSheet"})
    try:
        with _urlopen(req, timeout) as r:
            code = getattr(r, "status", 200)
            text = r.read(2000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        try:
            text = e.read(500).decode("utf-8", "replace")
        except Exception:                                 # noqa: BLE001
            text = ""
        if e.code in (403, 404, 410):
            raise ChatError(
                f"The chat refused it ({e.code}): the webhook was removed "
                "or its address is wrong. Paste the channel's current "
                "address in Team Chat.", ) from e
        raise ChatError(f"The chat answered {e.code}: {text[:200]}") from e
    except OSError as e:
        raise ConnectionError(f"Couldn't reach the chat: {e}") from e
    if code >= 300 or (url.startswith("https://" + extnames.CHAT_A_HOST) and
                       text.strip() not in ("ok", "")):
        raise ChatError(f"The chat answered {code}: {text[:200]}")
    return True


def post(ch, m, c=None, key=None, wait=False):
    """Post card m to channel ch (queued; sent on a thread unless wait).
    key: posted once only (an RFI's "answered" is said once). Returns
    False when it was already posted."""
    c = c or config()
    if key:
        with _LOCK:
            cc = config()
            sk = f"{ch['id']}:{key}"
            if sk in cc["sent"]:
                return False
            cc["sent"][sk] = _dt.datetime.now().isoformat(timespec="seconds")
            save_config(cc)
    body = payload(ch["kind"], m, c.get("people"), ch.get("mention", ""))
    item = {"id": uuid.uuid4().hex[:12], "channel": ch["id"],
            "name": ch.get("name", ""), "title": m["title"],
            "job": m.get("job", ""), "body": body,
            "at": _dt.datetime.now().isoformat(timespec="seconds"),
            "tries": 0}
    if ch.get("url"):
        item["url"] = ch["url"]
    with _LOCK:
        box = _read_outbox()
        box.append(item)
        _write_outbox(box)
    if wait:
        return flush()
    _background(flush)
    return True


def _background(fn):
    threading.Thread(target=fn, daemon=True, name="team-chat-send").start()


def flush(now=None):
    """Send what's waiting. Returns {"sent": n, "waiting": n, "failed":
    [message]}. A post the chat refused is dropped and logged; one that
    couldn't connect waits (up to GIVE_UP_H)."""
    now = now or _dt.datetime.now()
    out = {"sent": 0, "waiting": 0, "failed": []}
    with _LOCK:
        box = _read_outbox()
        if not box:
            return out
        c = config()
        chans = {ch["id"]: ch for ch in c["channels"]}
        keep = []
        for it in box:
            ch = chans.get(it.get("channel"))
            url = it.get("url") or (channel_url(ch) if ch else "")
            if not url:
                continue                        # channel removed
            try:
                send_now(url, it["body"])
                out["sent"] += 1
                _log(c, it, "sent")
            except ConnectionError as e:
                it["tries"] = it.get("tries", 0) + 1
                it["error"] = str(e)
                try:
                    age = now - _dt.datetime.fromisoformat(it["at"])
                except (KeyError, ValueError):
                    age = _dt.timedelta(0)
                if age > _dt.timedelta(hours=GIVE_UP_H):
                    out["failed"].append(f"{it['title']}: {e}")
                    _log(c, it, f"dropped after {GIVE_UP_H} h: {e}")
                else:
                    keep.append(it)
                    out["waiting"] += 1
            except Exception as e:                        # noqa: BLE001
                out["failed"].append(f"{it.get('title')}: {e}")
                _log(c, it, f"not sent: {e}")
        _write_outbox(keep)
        save_config(dict(config(), log=c["log"]))
    return out


def _log(c, it, what):
    c.setdefault("log", []).append({
        "at": _dt.datetime.now().isoformat(timespec="seconds"),
        "channel": it.get("name", ""), "title": it.get("title", ""),
        "job": it.get("job", ""), "result": what})


def waiting():
    return len(_read_outbox())


def test_card(ch):
    return card("QuantiSheet is connected to this channel",
                summary="Job updates you picked in Project > Team Chat will "
                        "show up here.",
                facts=[("Posts", ", ".join(
                    EVENTS[e][0] for e in ch.get("events") or []
                    if e in EVENTS) or "none picked yet"),
                       ("Jobs", ", ".join(ch.get("jobs") or [])
                        or "every job")],
                event="test", icon="✅")


def deliver(event, job, m, key=None, c=None):
    """Post m to every channel that wants this event for this job.
    Returns how many channels it went to."""
    c = c or config()
    n = 0
    for ch in channels_for(event, job, c):
        mm = m if ch.get("ball", True) else dict(m, who=[])
        if post(ch, mm, c, key=key):
            n += 1
    return n


# ---- Project Center records -------------------------------------------------

def _st(r):
    return (r or {}).get("status") or ""


def record_events(coll, old, new):
    """The updates a save of a Project Center record makes (old: None for
    a new record). A draft says nothing."""
    s0, s1 = _st(old), _st(new)
    if s1 == "Draft" or new.get("_deleted"):
        return []
    moved = old is None or s0 != s1
    ev = []
    if coll == "rfi":
        if s1 == "Open" and (old is None or s0 == "Draft"):
            ev.append("rfi_new")
        answered_now = bool(new.get("answer")) and \
            not (old or {}).get("answer")
        if (s1 == "Closed" and moved) or (answered_now and old is not None):
            ev.append("rfi_answered")
    elif coll == "submittal":
        if moved and s1 in ("Submitted", "In Review") and \
                s0 not in ("Submitted", "In Review"):
            ev.append("submittal_sent")
        if moved and s1 in ("Approved", "Approved as Noted",
                            "Revise and Resubmit", "Rejected"):
            ev.append("submittal_returned")
    elif coll == "punch":
        if moved and s1 in ("Initiated", "Work Required") and \
                new.get("assignee") and s0 in ("", "Draft"):
            ev.append("punch_new")
        elif old is not None and s1 in ("Work Required", "Initiated") and \
                new.get("assignee") and \
                new.get("assignee") != old.get("assignee"):
            ev.append("punch_new")
        if moved and s1 == "Ready for Review":
            ev.append("punch_ready")
        if moved and s1 == "Closed":
            ev.append("punch_closed")
    elif coll == "daily":
        if moved and s1 == "Submitted":
            ev.append("daily")
    elif coll == "event":
        if old is None or s0 in ("", "Draft"):
            if s1 in ("Open", "Pending"):
                ev.append("change_new")
        if moved and s1 in ("Approved", "Rejected"):
            ev.append("change_decided")
    return ev


def _money(v):
    try:
        return f"${_c2(float(v)):,.2f}"
    except (TypeError, ValueError):
        return ""


def _days(v):
    try:
        return (_dt.date.fromisoformat(str(v)[:10]) - _dt.date.today()).days
    except ValueError:
        return None


def _due(v):
    d = _days(v)
    if d is None:
        return v or ""
    if d < 0:
        return f"{v} ({-d} day{'s' if d != -1 else ''} late)"
    if d == 0:
        return f"{v} (today)"
    return f"{v} (in {d} day{'s' if d != 1 else ''})"


def _short(t, n=300):
    t = " ".join(str(t or "").split())
    return t if len(t) <= n else t[:n - 1].rstrip() + "…"


def _workers(rec):
    n = 0
    for row in rec.get("manpower") or []:
        try:
            n += int(float(row.get("workers") or 0))
        except (TypeError, ValueError, AttributeError):
            pass
    return n


def _price(rec):
    t = 0.0
    for row in rec.get("lines") or []:
        try:
            t += float(row.get("price") or 0)
        except (TypeError, ValueError, AttributeError):
            pass
    return t


def record_card(event, job, coll, rec, c=None):
    """The card for a Project Center record update."""
    c = c or config()
    no = rec.get("_no") or ""
    rid = rec.get("_id") or ""
    words = TOOL_WORDS.get(coll, coll)

    def ln(do="", **more):
        return link(c, job=job, tool=coll, id=rid, no=no, do=do, **more)
    drawing = rec.get("pdf_rfi") if isinstance(rec.get("pdf_rfi"),
                                               dict) else {}
    on_drawing = []
    if drawing.get("file"):
        on_drawing = [("Open on Drawing",
                       link(c, job=job, tool="pdf", file=drawing["file"],
                            page=(drawing.get("page") + 1
                                  if isinstance(drawing.get("page"), int)
                                  else ""), no=no))]
    if coll == "rfi":
        title = f"{no} {rec.get('subject') or 'RFI'}".strip()
        facts = [("Assigned to", rec.get("to")), ("Due", _due(rec.get("due"))),
                 ("Drawing", rec.get("drawing")), ("Spec", rec.get("spec")),
                 ("Location", rec.get("location"))]
        if event == "rfi_new":
            return card("New RFI: " + title, job, _short(rec.get("question")),
                        facts, [("Answer RFI", ln("answer"))] + on_drawing,
                        event, [rec.get("to")], "❓")
        facts = [("Answered by", rec.get("answered_by") or rec.get("to")),
                 ("Cost impact", rec.get("cost_impact")),
                 ("Amount", _money(rec.get("cost_amount"))
                  if rec.get("cost_amount") else ""),
                 ("Schedule impact", rec.get("schedule_impact")),
                 ("Drawing", rec.get("drawing"))]
        return card("RFI answered: " + title, job,
                    _short(rec.get("answer") or "Closed.", 600), facts,
                    [("Open RFI", ln())] + on_drawing, event,
                    [rec.get("from")], "✅")
    if coll == "submittal":
        title = f"{no} {rec.get('title') or 'Submittal'}".strip()
        facts = [("Spec", rec.get("spec")), ("Type", rec.get("type")),
                 ("Revision", rec.get("revision")),
                 ("Needed on site", rec.get("required_on_site"))]
        if event == "submittal_sent":
            rev = next((r.get("reviewer") for r in rec.get("workflow") or []
                        if isinstance(r, dict) and not r.get("returned")),
                       "")
            return card("Submittal for review: " + title, job,
                        _short(rec.get("description")),
                        [("Reviewer", rev)] + facts,
                        [("Record Response", ln("respond"))], event, [rev],
                        "\U0001F4E8")
        icon = {"Approved": "✅", "Approved as Noted": "✅",
                "Revise and Resubmit": "\U0001F501",
                "Rejected": "❌"}.get(_st(rec), "")
        return card(f"Submittal {_st(rec).lower()}: {title}", job, "",
                    facts, [("Open Submittal", ln())], event,
                    [rec.get("responsible")], icon)
    if coll == "punch":
        title = f"{no} {rec.get('title') or 'Punch item'}".strip()
        facts = [("Location", rec.get("location")),
                 ("Assignee", rec.get("assignee")),
                 ("Due", _due(rec.get("due"))),
                 ("Priority", rec.get("priority")),
                 ("Sheet", rec.get("sheet"))]
        if event == "punch_new":
            return card("Punch item assigned: " + title, job, "", facts,
                        [("Open Punch Item", ln())], event,
                        [rec.get("assignee")], "\U0001F6E0")
        if event == "punch_ready":
            return card("Ready for review: " + title, job,
                        "The assignee says the work is done.", facts,
                        [("Review Punch Item", ln("review"))], event,
                        [rec.get("manager")], "\U0001F440")
        return card("Punch item closed: " + title, job, "", facts,
                    [("Open Punch Item", ln())], event, [], "✅")
    if coll == "daily":
        w = _workers(rec)
        delays = [d for d in rec.get("delays") or [] if isinstance(d, dict)]
        weather = rec.get("weather")
        if isinstance(weather, dict):
            weather = weather.get("summary") or weather.get("text") or ""
        facts = [("Workers", str(w) if w else ""),
                 ("Weather", weather if isinstance(weather, str) else ""),
                 ("Delays", "; ".join(
                     f"{d.get('cause', '')} {d.get('hours', '')} h".strip()
                     for d in delays)),
                 ("Safety", _short(rec.get("safety"), 160)),
                 ("By", rec.get("author"))]
        return card(f"Daily log {rec.get('date') or ''}".strip(), job,
                    _short(rec.get("work"), 700), facts,
                    [("Open Daily Log", ln())], event, [], "\U0001F4CB")
    if coll == "event":
        title = f"{no} {rec.get('title') or 'Change event'}".strip()
        p = _price(rec)
        facts = [("Reason", rec.get("reason")), ("Scope", rec.get("scope")),
                 ("Price to owner", _money(p) if p else ""),
                 ("Schedule days", rec.get("days")),
                 ("Change order", rec.get("co_no"))]
        if event == "change_new":
            return card("Change event opened: " + title, job,
                        _short(rec.get("description")), facts,
                        [("Open Change Event", ln())], event, [],
                        "\U0001F4B2")
        return card(f"Change event {_st(rec).lower()}: {title}", job, "",
                    facts, [("Open Change Event", ln())], event, [],
                    "✅" if _st(rec) == "Approved" else "❌")
    return card(f"{words} {no}".strip(), job, "", [], [("Open", ln())],
                event)


def on_record(store, coll, old, rec):
    """Project Center saved a record (pm/store.py). Posts what the
    channels asked for and runs the workflow steps. Never raises."""
    try:
        if not active():
            return 0
        evs = record_events(coll, old, rec)
        if not evs:
            return 0
        c = config()
        n = 0
        job = store.name
        for ev in evs:
            if ev == "rfi_new" and (rec.get("pdf_rfi") or {}).get("chat"):
                continue                # posted from the web when pinned
            m = record_card(ev, job, coll, rec, c)
            n += deliver(ev, job, m, key=f"{ev}:{job}:{rec.get('_id')}", c=c)
        if coll == "rfi" and "rfi_answered" in evs and \
                c["flows"].get("rfi_to_change"):
            rfi_to_change(store, rec)
        return n
    except Exception:                                     # noqa: BLE001
        log.warning("team chat: not posted", exc_info=True)
        return 0


def rfi_to_change(store, rfi):
    """Workflow: an RFI answered with a cost impact starts a change event
    (Open), linked both ways. Not twice."""
    if (rfi.get("cost_impact") or "") != "Yes" or rfi.get("change_event"):
        return None
    if any(e.get("rfi") == rfi.get("_id") for e in store.list("event")):
        return None
    amt = rfi.get("cost_amount")
    lines = []
    try:
        if amt not in (None, ""):
            lines = [{"cost_code": "", "description": "From the RFI answer",
                      "vendor": "", "cost": float(amt), "markup": 0,
                      "price": float(amt)}]
    except (TypeError, ValueError):
        lines = []
    ev = store.save_record("event", {
        "title": f"{rfi.get('_no', '')} {rfi.get('subject', '')}".strip(),
        "reason": "Design Change", "scope": "To Be Determined",
        "status": "Open", "rfi": rfi.get("_id"),
        "days": rfi.get("schedule_days") or "",
        "description": "Started by Team Chat's workflow from the RFI's "
                       "answer:\n" + (rfi.get("answer") or ""),
        "lines": lines})
    try:
        store.save_record("rfi", dict(store.get("rfi", rfi["_id"]),
                                      change_event=ev["_id"]))
    except Exception:                                     # noqa: BLE001
        log.debug("rfi not linked back", exc_info=True)
    return ev


# ---- Bid Board, plan folder -------------------------------------------------

def on_bid(old, new):
    """Bid Board saved an invitation (bidboard.save). Won or lost posts."""
    try:
        if not active():
            return 0
        s0, s1 = _st(old), _st(new)
        if s1 not in ("Won", "Lost") or s0 == s1:
            return 0
        job = new.get("project") or ""
        amt = new.get("amount")
        m = card(f"Bid {s1.lower()}: {job}", job, "",
                 [("GC", new.get("gc")), ("Our bid", _money(amt)
                                          if amt not in (None, "") else ""),
                  ("Trade", new.get("trade")),
                  ("Estimator", new.get("estimator")),
                  ("Bidders", new.get("bidders"))],
                 [], "bid_result", [new.get("estimator")],
                 "\U0001F3C6" if s1 == "Won" else "\U0001F4C9")
        return deliver("bid_result", job, m,
                       key=f"bid_result:{new.get('id')}:{s1}")
    except Exception:                                     # noqa: BLE001
        log.warning("team chat: bid not posted", exc_info=True)
        return 0


def on_plan_files(job, items, logged=0, pdf=""):
    """New sheets or addenda in the watched plan folder (planwatch)."""
    try:
        if not active() or not items:
            return 0
        c = config()
        adds = [it for it in items if it.get("kind") == "Addenda"]
        title = (f"{len(adds)} addendum file(s) arrived" if adds else
                 f"{len(items)} new plan file(s) arrived")
        lines = [f"- {it.get('rel')} ({it.get('kind')})" for it in items[:12]]
        if len(items) > 12:
            lines.append(f"- and {len(items) - 12} more")
        nxt = ("Logged in the Addenda Gate: price each one (even at $0) "
               "before the bid goes out." if logged else
               "Next: log it in the Addenda Gate, Compare Revisions, then "
               "Slip Sheet.")
        btn = [("Open the Job", link(c, job=job, tool="pdf",
                                     file=os.path.basename(pdf)))] \
            if pdf else []
        m = card(title + (f": {job}" if job else ""), job,
                 "\n".join(lines) + "\n" + nxt, [], btn, "addendum", [],
                 "\U0001F4C4")
        key = "addendum:" + job + ":" + "|".join(sorted(
            f"{it.get('rel')}@{it.get('mtime', '')}" for it in items))
        return deliver("addendum", job, m, key=key)
    except Exception:                                     # noqa: BLE001
        log.warning("team chat: plan files not posted", exc_info=True)
        return 0


# ---- the morning summary ----------------------------------------------------

def _open_overdue(store, coll, today):
    from .pm import schema
    t = schema.TOOLS.get(coll, {})
    closed = set(t.get("closed") or [])
    out = []
    for r in store.list(coll):
        if _st(r) in closed or _st(r) == "Draft":
            continue
        due = r.get("due") or r.get("submit_by") or ""
        try:
            d = _dt.date.fromisoformat(str(due)[:10])
        except ValueError:
            continue
        out.append((d, r))
    return out


def summary_rows(store, today=None, week=7):
    """(overdue, due_soon): lists of "RFI-004 Footing depth (3 days late,
    Jane)" for a project's open RFIs, submittals and punch items."""
    today = today or _dt.date.today()
    late, soon = [], []
    who = {"rfi": "to", "submittal": "responsible", "punch": "assignee"}
    for coll, word in (("rfi", "RFI"), ("submittal", "Submittal"),
                       ("punch", "Punch")):
        for d, r in _open_overdue(store, coll, today):
            name = r.get("subject") or r.get("title") or ""
            p = r.get(who[coll]) or ""
            n = (d - today).days
            if n < 0:
                late.append((n, f"{r.get('_no', word)} {name} "
                                f"({-n} day{'s' if n != -1 else ''} late"
                                f"{', ' + p if p else ''})", p))
            elif n <= week:
                soon.append((n, f"{r.get('_no', word)} {name} (due "
                                f"{d.isoformat()}{', ' + p if p else ''})",
                             p))
    late.sort(key=lambda x: x[0])
    soon.sort(key=lambda x: x[0])
    return late, soon


def digest_card(job, late, soon, bids=(), c=None):
    c = c or config()
    parts = []
    if late:
        parts.append("*Overdue*\n" + "\n".join(f"- {t}" for _, t, _ in
                                               late[:15]))
    if soon:
        parts.append("*Due this week*\n" + "\n".join(
            f"- {t}" for _, t, _ in soon[:15]))
    if bids:
        parts.append("*Bids due*\n" + "\n".join(f"- {b}" for b in bids))
    if not parts:
        return None
    who = sorted({p for _, _, p in late if p})
    return card(f"Morning summary: {job}" if job else "Morning summary",
                job, "\n\n".join(parts).replace("*", ""),
                [("Overdue", str(len(late))), ("Due this week",
                                                str(len(soon)))],
                [("Open Project Center", link(c, job=job, tool="home"))]
                if job else [], "digest", who, "☀️")


def digest_due(c=None, now=None):
    """Is it time for today's morning summary (and not sent yet)?"""
    c = c or config()
    now = now or _dt.datetime.now()
    if c.get("paused") or c.get("digest_last") == now.date().isoformat():
        return False
    try:
        hh, mm = (int(x) for x in str(c.get("digest_time") or
                                      "07:00").split(":")[:2])
    except ValueError:
        hh, mm = 7, 0
    if now.weekday() >= 5:              # Monday to Friday
        return False
    return (now.hour, now.minute) >= (hh, mm) and \
        any("digest" in (ch.get("events") or []) or
            "bid_due" in (ch.get("events") or [])
            for ch in c["channels"])


def run_digest(folders, now=None, open_store=None):
    """The morning summary for each project folder (Project Center's
    recent projects), and tomorrow's bids from the Bid Board. Returns how
    many posts went out."""
    now = now or _dt.datetime.now()
    c = config()
    with _LOCK:
        cc = config()
        cc["digest_last"] = now.date().isoformat()
        save_config(cc)
    n = 0
    if open_store is None:
        from .pm.store import ProjectStore as open_store
    for f in folders:
        try:
            st = open_store(f)
        except Exception:                                 # noqa: BLE001
            continue
        late, soon = summary_rows(st, now.date())
        if not c["flows"].get("remind", True):
            late = []
        m = digest_card(st.name, late, soon, c=c)
        if m:
            n += deliver("digest", st.name, m,
                         key=f"digest:{st.name}:{now.date().isoformat()}",
                         c=c)
    try:
        from . import bidboard
        tomorrow = (now.date() + _dt.timedelta(days=1)).isoformat()
        for o in bidboard.load():
            if o.get("due") == tomorrow and o.get("status") in (
                    "Undecided", "Accepted"):
                job = o.get("project") or ""
                m = card(f"Bid due tomorrow: {job}", job, "",
                         [("GC", o.get("gc")),
                          ("Due", f"{o.get('due')} {o.get('due_time') or ''}"
                           .strip()),
                          ("Estimator", o.get("estimator")),
                          ("Trade", o.get("trade"))], [], "bid_due",
                         [o.get("estimator")], "⏰")
                n += deliver("bid_due", job, m,
                             key=f"bid_due:{o.get('id')}:{tomorrow}", c=c)
    except Exception:                                     # noqa: BLE001
        log.debug("bid board not read for the summary", exc_info=True)
    return n


# ---- a quick update typed by hand (desktop and web) -------------------------

def update_card(kind, job, text, sheet="", page=None, file="", who=(),
                c=None):
    """Post an Update: a note, a question or a field report typed by hand,
    with a link back to the sheet it is about."""
    c = c or config()
    titles = {"note": "Update", "question": "Question",
              "daily": "Field report", "issue": "Problem on site"}
    icons = {"note": "\U0001F4AC", "question": "❓",
             "daily": "\U0001F4CB", "issue": "⚠️"}
    t = titles.get(kind, "Update")
    btn = []
    if file or sheet:
        btn = [("Open on Drawing", link(c, job=job, tool="pdf", file=file,
                                        page=page, sheet=sheet))]
    facts = [("Sheet", sheet or (f"Page {page}" if page else ""))]
    return card(t + (f": {job}" if job else ""), job, _short(text, 2500),
                facts, btn, "update", list(who), icons.get(kind, ""))
