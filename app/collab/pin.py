"""Relay certificate pinning (PR 16 wired, Nov 4).

A company relay usually has its own (self-signed) certificate, made with
tools/relay_cert.py, which prints relay_cert_sha256=AA:BB:... . Put that
in the setting relay_cert_sha256 (or IT policy RelayCertSHA256) and every
wss:// connection to the relay checks that exact certificate - nothing
else is accepted, not even a certificate a public authority signed.
With no pin set, wss:// uses Windows' normal certificate checks.

Dec 4: a pin can also be kept per relay address (settings relay_pins,
"host:port" -> fingerprint). Start Relay pins its own certificate for
this PC's own addresses, and Live Collaboration keeps the "relay
certificate code" a joiner types for that relay. The one IT-wide pin
above still wins for every address.
"""
import hashlib
import hmac
import ssl


class PinMismatch(ConnectionError):
    pass


def normalize(raw):
    """64 upper-case hex from a fingerprint typed any way, or ""."""
    want = "".join(str(raw or "").split()).replace(":", "").upper()
    if len(want) != 64 or any(c not in "0123456789ABCDEF" for c in want):
        return ""
    return want


def address(url):
    """"host:port" of a ws(s):// address (port 443 when none is given)."""
    from urllib.parse import urlparse
    u = urlparse(str(url or "").strip())
    host = (u.hostname or "").lower()
    if not host:
        return ""
    try:
        port = u.port or (443 if u.scheme == "wss" else 80)
    except ValueError:
        return ""
    return f"{host}:{port}"


def pinned(url=None):
    """The pinned SHA-256 (64 hex, upper case) for `url`, or ""."""
    from .. import policy, settings
    raw = ""
    try:
        raw = policy.get("RelayCertSHA256") or ""
    except Exception:                                     # noqa: BLE001
        raw = ""
    want = normalize(raw or settings.get("relay_cert_sha256") or "")
    if want or url is None:
        return want
    pins = settings.get("relay_pins") or {}
    return normalize(pins.get(address(url), "")) if isinstance(pins, dict) \
        else ""


def remember(url, fingerprint):
    """Keep `fingerprint` as the pin for `url`'s address. An empty or
    malformed fingerprint removes it. Returns the stored value."""
    from .. import settings
    addr = address(url)
    if not addr:
        return ""
    pins = dict(settings.get("relay_pins") or {})
    want = normalize(fingerprint)
    if want:
        pins[addr] = want
    else:
        pins.pop(addr, None)
    settings.set("relay_pins", pins)
    return want


def probe(url, timeout=8):
    """Fetch the certificate the relay at `url` presents, sending nothing
    but the TLS handshake (no relay token, no password, no HTTP request).
    Returns the certificate in DER form."""
    import socket
    from urllib.parse import urlparse
    u = urlparse(str(url or "").strip())
    host = u.hostname or ""
    port = u.port or 443
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    with socket.create_connection((host, port), timeout=timeout) as raw:
        with ctx.wrap_socket(raw, server_hostname=host or None) as tls:
            return tls.getpeercert(binary_form=True) or b""


def context(url):
    """An SSL context for `url`, or None (not wss://, or no pin: the
    library's default checks apply).

    Dec 4 (Chief's PR 19 review): the pin is checked BEFORE the
    WebSocket handshake, because that handshake already carries the
    relay token. probe() reads the relay's certificate with a bare TLS
    handshake and compares it with the pin (PinMismatch, nothing sent);
    the context returned then trusts exactly that certificate and
    nothing else, so the real connection fails inside the TLS handshake,
    before any header goes out, if a different certificate is shown."""
    if not str(url or "").lower().startswith("wss://"):
        return None
    want = pinned(url)
    if not want:
        return None
    der = probe(url)
    check_der(der, want=want)
    ctx = ssl.create_default_context(cadata=ssl.DER_cert_to_PEM_cert(der))
    # the pinned certificate is the only trust anchor; the address may be
    # an IP or a name the certificate doesn't list, so no name check -
    # the exact certificate is what is trusted
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_REQUIRED
    ctx.verify_flags |= getattr(ssl, "VERIFY_X509_PARTIAL_CHAIN", 0)
    return ctx


def check_der(der, want=None, url=None, sent_nothing=True):
    """Raise PinMismatch unless the peer certificate `der` is the pinned
    one. `sent_nothing` says whether the caller has sent nothing yet
    (true for probe(), the check that guards the token)."""
    want = want or pinned(url)
    if not want:
        return True
    got = hashlib.sha256(der or b"").hexdigest().upper()
    if not der or not hmac.compare_digest(got, want):
        done = ("Nothing was sent to it." if sent_nothing else
                "The connection was closed.")
        raise PinMismatch(
            "The relay's certificate isn't the one this PC was told to "
            f"trust. {done} Check the relay certificate code "
            "with whoever runs the relay (it changes if the relay makes a "
            "new certificate), or ask IT whether it was changed.")
    return True


def check_socket(sock, url=None):
    """Check a connected socket / SSL object (sync client)."""
    get = getattr(sock, "getpeercert", None)
    if get is None:
        raise PinMismatch("The relay connection isn't encrypted; the pinned "
                          "certificate can't be checked.")
    # a second check after the handshake; context() already refused any
    # other certificate before the token went out
    return check_der(get(binary_form=True), url=url, sent_nothing=False)
