"""The relay's own certificate, made on first Start Relay (Dec 4).

Before this, Start Relay had no certificate unless IT set one
(settings relay_cert / relay_key), so it offered to run unencrypted.
Now the first Start Relay makes a self-signed certificate in the
per-user data folder (<settings.DIR>/relay/) and the relay serves
wss:// with it. Other desktops trust it by its fingerprint ("relay
certificate code"), which the host reads out with the relay token;
the host's own PC trusts it for localhost by itself (pin.remember).

A certificate IT configured always wins. Plain ws:// is used only when
the in-house network switch (collab_allow_plain_lan) is on and IT set
no certificate. Phones join over the same encrypted port, but a phone
browser can't check the relay certificate code: it is protected from
someone listening on the network, not from someone who intercepts the
connection (the phone's certificate warning is the only check).

Chief's PR 19 review (Dec 4): an in-house switch saved by the old
"start anyway unencrypted?" question is cleared once
(forget_old_plain_optin), and an old saved ws:// address of this PC's
own relay is upgraded to the encrypted one (own_relay_url).
"""
import datetime
import hashlib
import os
import socket

# Dec 5 (Chief, PR 19 phone test): iPhones refuse a TLS server
# certificate valid for more than 825 days, counted from NotBefore, and
# Safari kept looping on "Not Private" with the old 825 days + the 5
# minutes it is backdated. 397 days is the lifetime browsers accept for
# any server certificate; MAX_DAYS is Apple's hard limit.
DAYS = 397
MAX_DAYS = 825
CN = "quantisheet-relay"


def folder():
    from .. import settings
    return os.path.join(settings.DIR, "relay")


def paths():
    d = folder()
    return os.path.join(d, "relay.crt"), os.path.join(d, "relay.key")


def fingerprint(cert_path):
    """SHA-256 of the certificate's DER form, AA:BB:... (as pinned)."""
    from cryptography import x509
    from cryptography.hazmat.primitives import serialization
    with open(cert_path, "rb") as f:
        data = f.read()
    if b"BEGIN CERTIFICATE" in data:
        cert = x509.load_pem_x509_certificate(data)
    else:
        cert = x509.load_der_x509_certificate(data)
    der = cert.public_bytes(serialization.Encoding.DER)
    h = hashlib.sha256(der).hexdigest().upper()
    return ":".join(h[i:i + 2] for i in range(0, len(h), 2))


def _names():
    from .relay import lan_ip
    out = ["localhost", "127.0.0.1"]
    for n in (lan_ip(), socket.gethostname()):
        if n and n not in out:
            out.append(n)
    return out


def lifetime(cert_path):
    """NotAfter - NotBefore of the certificate (a timedelta)."""
    from cryptography import x509
    with open(cert_path, "rb") as f:
        cert = x509.load_pem_x509_certificate(f.read())
    return cert.not_valid_after_utc - cert.not_valid_before_utc


def _too_long(cert_path):
    """True for a certificate made before Dec 5 that lasts longer than
    DAYS: iPhones refuse it (see DAYS), so it is replaced."""
    try:
        return lifetime(cert_path) > datetime.timedelta(days=DAYS)
    except Exception:                                   # noqa: BLE001
        return True


# why ensure() last made a new certificate ("", "made", "expiring",
# "too_long"); summary() tells the host when the code changed
last_made = ""


def _expired(cert_path, days_left=30):
    from cryptography import x509
    try:
        with open(cert_path, "rb") as f:
            cert = x509.load_pem_x509_certificate(f.read())
        end = cert.not_valid_after_utc
    except Exception:                                   # noqa: BLE001
        return True
    return end - datetime.datetime.now(datetime.timezone.utc) < \
        datetime.timedelta(days=days_left)


def _make(cert_path, key_path):
    import ipaddress
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

    sans = []
    for n in _names():
        try:
            sans.append(x509.IPAddress(ipaddress.ip_address(n)))
        except ValueError:
            sans.append(x509.DNSName(n))
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = x509.Name([
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, "QuantiSheet"),
        x509.NameAttribute(NameOID.COMMON_NAME, CN)])
    start = datetime.datetime.now(datetime.timezone.utc) - \
        datetime.timedelta(minutes=5)
    cert = (x509.CertificateBuilder()
            .subject_name(subject).issuer_name(subject)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(start)
            .not_valid_after(start + datetime.timedelta(days=DAYS))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None),
                           critical=True)
            .add_extension(x509.ExtendedKeyUsage(
                [ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .add_extension(x509.SubjectAlternativeName(sans), critical=False)
            .sign(key, hashes.SHA256()))
    os.makedirs(os.path.dirname(key_path), exist_ok=True)
    key_pem = key.private_bytes(serialization.Encoding.PEM,
                                serialization.PrivateFormat.PKCS8,
                                serialization.NoEncryption())
    # the key first, owner-only, written whole before it is renamed in.
    # Windows ignores the 0o600 mode; there the key is protected by the
    # permissions of the user's own profile folder, which holds the data
    # folder (%USERPROFILE%\.quantisheet\relay): other accounts can't read it
    tmp = key_path + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(key_pem)
    os.replace(tmp, key_path)
    tmp = cert_path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(cert.public_bytes(serialization.Encoding.PEM))
    os.replace(tmp, cert_path)


def ensure():
    """(cert_path, key_path, fingerprint) of this PC's own relay
    certificate, made now if it is missing, unreadable, within 30 days
    of running out, or lasts longer than iPhones accept (Dec 5). A new certificate has a new fingerprint, so people
    who joined before need the new code."""
    global last_made
    cert_path, key_path = paths()
    last_made = ""
    if not (os.path.isfile(cert_path) and os.path.isfile(key_path)):
        last_made = "made"
    elif _expired(cert_path):
        last_made = "expiring"
    elif _too_long(cert_path):
        last_made = "too_long"
    if last_made:
        _make(cert_path, key_path)
    return cert_path, key_path, fingerprint(cert_path)


def it_configured():
    """True when IT (or the person) set a certificate of their own."""
    from .. import settings
    cert, key = settings.get("relay_cert"), settings.get("relay_key")
    return bool(cert and key and os.path.isfile(cert)
                and os.path.isfile(key))


RESET_MARK = "collab_plain_reset_dec4"


def forget_old_plain_optin():
    """Clear, once, an in-house unencrypted switch saved before Dec 4.

    The old Start Relay question saved it for good after one Yes, often
    without the person meaning to turn encryption off everywhere. It is
    cleared once; ticking the box in Live Collaboration again sets it
    for good (that box marks the choice as made on purpose). Returns
    True when it cleared something."""
    from .. import settings
    if settings.get(RESET_MARK):
        return False
    settings.set(RESET_MARK, True)
    if settings.get("collab_allow_plain_lan"):
        settings.set("collab_allow_plain_lan", False)
        return True
    return False


def _own_hosts():
    hosts = {"127.0.0.1", "localhost", "::1"}
    try:
        from .relay import lan_ip
        hosts.add(lan_ip())
    except Exception:                                     # noqa: BLE001
        pass
    try:
        hosts.add(socket.gethostname().lower())
    except OSError:
        pass
    return hosts


def own_relay_url(url):
    """`url`, or its wss:// form when it is an old plain ws:// address of
    this PC's own relay and that relay now runs encrypted. Keeps an
    address saved before Dec 4 from sending hub and sharing calls to the
    relay unencrypted (they would fail)."""
    from urllib.parse import urlparse
    from .. import settings
    local = str(settings.get("relay_local_url") or "")
    text = str(url or "").strip()
    if not local.lower().startswith("wss://") or \
            not text.lower().startswith("ws://"):
        return text
    try:
        u, lu = urlparse(text), urlparse(local)
        same_port = (u.port or 80) == lu.port
    except ValueError:
        return text
    if same_port and (u.hostname or "").lower() in _own_hosts():
        new = "wss://" + text[len("ws://"):]
        from . import pin
        if not pin.pinned(new) and pin.pinned(local):   # same relay
            pin.remember(new, pin.pinned(local))
        return new
    return text


def pin_local(port, fp=None):
    """Pin the running relay's certificate for this PC's own addresses
    (127.0.0.1, localhost, the LAN address) so local sharing and joining
    as host work over wss://. With IT's certificate (fp None) its own
    fingerprint is used: a company certificate usually doesn't name
    127.0.0.1, and the pin replaces the name check (Chief's review)."""
    from .. import settings
    from . import pin
    from .relay import lan_ip
    if not fp and it_configured():
        try:
            fp = fingerprint(settings.get("relay_cert"))
        except Exception:                                 # noqa: BLE001
            fp = None
    if not fp:
        return ""
    for h in ("127.0.0.1", "localhost", lan_ip()):
        pin.remember(f"wss://{h}:{port}", fp)
    return fp


def plan():
    """How Start Relay should run: ("it", None, None), ("auto", ctx,
    fingerprint) or ("plain", None, None)."""
    from .. import settings
    from .relay import tls_context
    forget_old_plain_optin()
    if it_configured():
        return "it", tls_context(), None
    if settings.get("collab_allow_plain_lan"):
        return "plain", None, None
    cert, key, fp = ensure()
    return "auto", tls_context(cert, key), fp


def summary(handle, fp, started):
    """What Start Relay tells the host about the running relay."""
    ws_url, web_url = handle.urls()
    head = "Relay running." if started else "The relay is already running."
    if handle.tls and fp:
        new = ""
        if last_made in ("expiring", "too_long"):
            why = ("the old one was about to run out" if last_made ==
                   "expiring" else "iPhones didn't accept the old one")
            new = ("This relay made a new certificate because "
                   f"{why}, so its certificate code changed. Give the new "
                   "code below to everyone who joined before, and have "
                   "phones open the link again.\n\n")
        return (
            f"{head} Connections are encrypted.\n\n{new}"
            f"Desktop peers connect to: {ws_url}\n"
            f"Relay token: {handle.token}\n"
            f"Relay certificate code: {fp}\n\n"
            "Give the token and the certificate code only to people you "
            "invite. They enter both in Tools > Live Collaboration. The "
            "code lets their PC check it is really talking to this "
            "relay.\n\n"
            f"Phones/tablets open: {web_url}\n"
            "The first time, the phone warns that the connection isn't "
            "private, because this relay made its own certificate. "
            "Continue only on your own office network: tap Advanced "
            "(Android) or Show Details (iPhone) and continue. Phones "
            "can't check the relay certificate code, so the connection "
            "is protected from anyone listening on the network but not "
            "from a device that intercepts it. The phone link contains "
            "the token: share it like a password.\n\n"
            "Now use Tools > Live Collaboration to join as host. Your "
            "firewall may ask to allow QuantiSheet on the network.")
    if handle.tls:
        return (
            f"{head} Connections are encrypted with your company's "
            f"certificate.\n\nDesktop peers connect to: {ws_url}\n"
            f"Relay token: {handle.token}\n"
            f"Phones/tablets open: {web_url}\n\n"
            "Give the token only to people you invite. The phone link "
            "contains it: share it like a password.\n\n"
            "Now use Tools > Live Collaboration to join as host.")
    return (
        f"{head} It is NOT encrypted (in-house network setting is "
        f"on).\n\nDesktop peers connect to: {ws_url}\n"
        f"Relay token: {handle.token}\n"
        f"Phones/tablets open: {web_url}\n\n"
        "Give the token only to people you invite - without it nobody "
        "else on the network can use the relay. The phone link "
        "contains the token, so it lets anyone who has it join and "
        "edit: share it like a password.\n\n"
        "Now use Tools > Live Collaboration to join as host. Your "
        "firewall may ask to allow QuantiSheet on the network.")
