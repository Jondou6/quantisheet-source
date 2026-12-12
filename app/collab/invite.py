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
"""
import base64
import secrets
from urllib.parse import parse_qsl, quote, urlparse

from . import pin

PHONE_PORT = 8766       # the separate page port of an unencrypted relay


def new_room():
    """(room, key) for one sharing session: random, never typed."""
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


def friendly(error):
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
    if "password" in low or "token" in low or "not allowed" in low:
        return ("This invite has ended. Ask the person sharing for a new "
                "link.")
    return ("Can't reach the shared document right now. Check that you are "
            "on the same network as the person sharing. Retrying…")


def people_text(count):
    """How many others are in the room, in words (count includes you)."""
    others = max(0, int(count or 0) - 1)
    if others == 0:
        return "Waiting for people to join…"
    return "1 other person is here." if others == 1 else \
        f"{others} other people are here."
