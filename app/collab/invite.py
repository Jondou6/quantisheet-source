"""Invite links for live collaboration (Dec 5).

One link carries everything a person needs to join a shared document, so
nobody types an address, token, certificate code, room or password:

    https://192.168.1.20:8765/#t=<relay token>&r=<room>&k=<room key>&c=<cert>

* Phones open it (or scan its QR code). Everything after "#" stays on the
  phone: browsers never send it to a server or write it to its logs, and the
  page removes it from the address bar right away.
* Another PC pastes it into Live Collaboration > Join. The certificate
  fingerprint (c, SHA-256, base64url) is pinned for that address before
  anything is sent, so the PC checks it is really talking to the host's
  relay exactly as when the certificate code was typed by hand (pin.py).

The room and its key are new each time the host clicks Share, so a link
stops working once the host stops sharing. The link itself is the secret:
anyone who has it can join and edit until then.

Dec 10: a review with people OUTSIDE the office (another company, a job
site) goes through QuantiSheet's review server instead of this PC's own
relay, which only people on the same network can reach:

    https://review.quantisheet.com/#r=<room>&k=<room key>

The server (cloudflare/review-relay-worker.js) has a certificate from a
public authority, so the link needs no certificate code, and it only
passes the document and markups between the people in the room; it keeps
nothing. A guest opens the link in any browser: nothing to install, no
account.
"""
import base64
import secrets
from urllib.parse import parse_qsl, quote, urlparse

from . import pin

PHONE_PORT = 8766       # the separate page port of an unencrypted relay
REVIEW_SERVER = "https://review.quantisheet.com"


def review_server():
    """https address of the review server for guests outside the office
    (settings "review_server" names another one, e.g. a company's own)."""
    from .. import settings
    base = str(settings.get("review_server") or REVIEW_SERVER).strip()
    if base.startswith("wss://"):
        base = "https://" + base[6:]
    return base.rstrip("/")


def review_ws(base=None):
    """The wss:// address clients connect to for that server."""
    base = (base or review_server()).rstrip("/")
    return "wss://" + base.split("://", 1)[-1]


def review_reachable(base=None, timeout=6):
    """"" when the review server answers, else why not, in plain words.
    Sends nothing about the document: only asks the server if it is up."""
    from .. import policy
    if not policy.allowed("review"):
        return ("Sharing outside the office is turned off by your IT "
                "department (policy OfflineMode).")
    import urllib.error
    import urllib.request
    base = (base or review_server()).rstrip("/")
    try:
        with urllib.request.urlopen(base + "/healthz", timeout=timeout) as r:
            if r.status == 200 and r.read(16).strip() == b"ok":
                return ""
    except (urllib.error.URLError, OSError, ValueError) as e:
        why = str(getattr(e, "reason", e))
    else:
        why = "it answered, but not as a QuantiSheet review server"
    return ("QuantiSheet's review server can't be reached right now, so "
            "people outside your network can't join yet. Check this "
            "computer's internet connection and try again. People on your "
            "own network can still join with “Share with people here”."
            f"\n\n({why})")


def make_hosted(room, key, base=None):
    """The invite link for a review on the review server."""
    base = (base or review_server()).rstrip("/")
    return (f"{base}/#r={quote(room, safe='-_.~')}"
            f"&k={quote(key, safe='-_.~')}")


def is_hosted(url, base=None):
    """Is this ws(s) address the review server's?"""
    host = urlparse(str(url or "")).hostname or ""
    return bool(host) and host == (urlparse(base or review_server()).hostname
                                   or "")


def display_name(who):
    """"Dana Reyes (Acme Plumbing)" from a "who" announcement."""
    if not isinstance(who, dict):
        return ""
    name = " ".join(str(who.get("name") or "").split())[:60]
    company = " ".join(str(who.get("company") or "").split())[:60]
    if name and company:
        return f"{name} ({company})"
    return name or company


def new_room(hosted=False):
    """(room, key) for one sharing session: random, never typed. A room on
    the review server gets a longer name and key: it is on the internet,
    where anyone can try names."""
    if hosted:
        return "s-" + secrets.token_hex(8), secrets.token_urlsafe(18)
    return "s-" + secrets.token_hex(4), secrets.token_urlsafe(12)


def _fp_to_link(fp):
    hexfp = pin.normalize(fp)
    if not hexfp:
        return ""
    return base64.urlsafe_b64encode(bytes.fromhex(hexfp)).decode().rstrip("=")


def _fp_from_link(text):
    text = str(text or "").strip()
    if not text:
        return ""
    try:
        raw = base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    except (ValueError, TypeError):
        return ""
    return raw.hex().upper() if len(raw) == 32 else ""


def make(handle, room, key, fp=None):
    """The invite link for a relay `handle` (relay.RelayHandle)."""
    _ws, web = handle.urls()
    base = web.split("#", 1)[0]
    parts = []
    if handle.token:
        parts.append(("t", handle.token))
    parts += [("r", room), ("k", key)]
    c = _fp_to_link(fp) if handle.tls else ""
    if c:
        parts.append(("c", c))
    if not handle.tls:              # pages and WebSocket on different ports
        parts.append(("w", str(handle.ws_port)))
    return base + "#" + "&".join(f"{n}={quote(v, safe='-_.~')}"
                                 for n, v in parts)


def parse(text):
    """The parts of an invite link, or None if `text` isn't one:
    {"url": ws(s) address, "token", "room", "password", "fp" (64 hex or "")}.
    Whitespace and line breaks (from email or chat) are ignored."""
    text = "".join(str(text or "").split())
    if "#" not in text:
        return None
    try:
        u = urlparse(text)
        port = u.port
    except ValueError:
        return None
    if u.scheme not in ("http", "https") or not u.hostname:
        return None
    q = dict(parse_qsl(u.fragment, keep_blank_values=True))
    room, key = q.get("r", ""), q.get("k", "")
    if not room or not key:
        return None
    host = u.hostname
    if ":" in host:                 # IPv6 literal
        host = f"[{host}]"
    if u.scheme == "https":
        ws = f"wss://{host}:{port or 443}"
    else:
        w = q.get("w", "")
        ws_port = int(w) if w.isdigit() else 8765
        ws = f"ws://{host}:{ws_port}"
    return {"url": ws, "token": q.get("t") or None, "room": room,
            "password": key, "fp": _fp_from_link(q.get("c"))}


def accept(info):
    """Before joining from a link: pin its certificate for its address, so
    the connection checks it before the token or room key is sent."""
    if info.get("fp") and info["url"].lower().startswith("wss://"):
        pin.remember(info["url"], info["fp"])


def qr_matrix(text, border=4):
    """The QR code for `text` as rows of True (dark) / False, quiet zone
    included, or None when the segno package isn't installed."""
    try:
        import segno
    except ImportError:
        return None
    code = segno.make_qr(text, error="m")
    return [[bool(v) for v in row]
            for row in code.matrix_iter(scale=1, border=border)]


def friendly(error, hosted=False):
    """Plain words for a connection problem shown to someone who joined or
    shared from a link. Certificate problems keep their own message: they
    say something important (someone else may be answering)."""
    e = str(error or "")
    low = e.lower()
    if not e:
        return ""
    if "certificate" in low or "nothing was sent" in low:
        return e
    if "too many" in low:
        return e
    if "no session called" in low and hosted:
        return ("This review isn't running. It may have ended, or the "
                "person sharing hasn't started it yet. Ask them for a new "
                "link.")
    if "password" in low or "token" in low or "not allowed" in low:
        return ("This invite has ended. Ask the person sharing for a new "
                "link.")
    if "review is full" in low:
        return e
    if hosted:
        return ("Can't reach the shared document right now. Check this "
                "computer's internet connection. Retrying…")
    return ("Can't reach the shared document right now. Check that you are "
            "on the same network as the person sharing. Retrying…")


def people_text(count, names=()):
    """How many others are in the room, in words (count includes you),
    with the names of those who gave one."""
    others = max(0, int(count or 0) - 1)
    if others == 0:
        return "Waiting for people to join…"
    text = "1 other person is here" if others == 1 else \
        f"{others} other people are here"
    names = [n for n in names if n][:others]
    if not names:
        return text + "."
    shown = ", ".join(names[:8])
    extra = others - min(len(names), 8)
    if extra > 0:
        shown += f" and {extra} more"
    return f"{text}: {shown}."
