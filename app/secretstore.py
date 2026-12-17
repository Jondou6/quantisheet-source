"""Secrets kept encrypted for this Windows user (DPAPI).

set_secret()/get_secret() store a value in settings as "dpapi:<base64>",
encrypted with CryptProtectData for the signed-in Windows user, so a copy
of settings.json (backups, a synced folder, another account on the PC)
doesn't give the secret away. A plain value from an older version is
encrypted the first time it is read.

protect()/unprotect() do the same for raw bytes (the signing key's
passphrase). Off Windows there is no DPAPI.

Off Windows (Mac, Linux; Dec 7, chief's test of PR 29: AI keys sat in
settings.json as plain text there), set_secret()/get_secret() keep the
value in the system's own keychain instead - the macOS Keychain or the
Linux Secret Service - through the `keyring` package, and settings only
hold "keyring:<name>". Where neither exists (no keyring package, or a
Linux PC with no keyring running) values stay as they were, a warning is
logged once, and storage() says so, so the program can tell the user
before it saves a key that way.

On macOS (Dec 4, Mac port) the same calls encrypt with AES-256-GCM under a
random key kept in the user's login Keychain (app/mackeychain.py); values
are stored as "keychain:<base64>", and `keyring` is not used there.
"""
import base64
import logging
import sys

from . import settings

log = logging.getLogger(__name__)
PREFIX = "dpapi:"
MAC_PREFIX = "keychain:"
KEYRING_PREFIX = "keyring:"
KEYRING_SERVICE = "QuantiSheet"
_warned = set()
_keyring_cache = []


class _DPAPI:
    """CryptProtectData / CryptUnprotectData, per user."""

    @staticmethod
    def protect(data):
        try:
            import win32crypt
            return win32crypt.CryptProtectData(data, "QuantiSheet", None,
                                               None, None, 0)
        except ImportError:
            return _ctypes_call("CryptProtectData", data)

    @staticmethod
    def unprotect(blob):
        try:
            import win32crypt
            return win32crypt.CryptUnprotectData(blob, None, None, None, 0)[1]
        except ImportError:
            return _ctypes_call("CryptUnprotectData", blob)


def _ctypes_call(name, data):
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD),
                    ("pbData", ctypes.POINTER(ctypes.c_char))]
    buf = ctypes.create_string_buffer(bytes(data), len(data))
    src = BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    out = BLOB()
    fn = getattr(ctypes.windll.crypt32, name)
    if name == "CryptProtectData":
        ok = fn(ctypes.byref(src), "QuantiSheet", None, None, None, 0,
                ctypes.byref(out))
    else:
        ok = fn(ctypes.byref(src), None, None, None, None, 0,
                ctypes.byref(out))
    if not ok:
        raise OSError(f"{name} failed")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(out.pbData)


class _MacKeychain:
    """AES-256-GCM with a key from the login Keychain (macOS only)."""

    @staticmethod
    def protect(data):
        from . import mackeychain
        return mackeychain.protect(data)

    @staticmethod
    def unprotect(blob):
        from . import mackeychain
        return mackeychain.unprotect(blob)


def _backend():
    """The encryption backend, or None where there is none (not Windows
    or macOS)."""
    if sys.platform == "win32":
        return _DPAPI
    if sys.platform == "darwin":
        return _MacKeychain
    return None


def prefix():
    """The marker in front of an encrypted value in settings. Follows
    the backend actually in use (so a test that stubs DPAPI on a Mac
    still stores "dpapi:", and a Mac with the Keychain stores
    "keychain:")."""
    return MAC_PREFIX if _backend() is _MacKeychain else PREFIX


def available():
    """Can raw bytes be encrypted (protect/unprotect)? Windows only."""
    return _backend() is not None


def _keyring():
    """The `keyring` module when the system has a real keychain behind it
    (macOS Keychain, Secret Service), else None. Never on Windows, where
    DPAPI is used as before."""
    if sys.platform == "win32":
        return None
    if not _keyring_cache:
        found = None
        try:
            import keyring
            kr = keyring.get_keyring()
            mod = type(kr).__module__
            if (getattr(kr, "priority", 0) or 0) > 0 and not (
                    mod.startswith("keyring.backends.fail")
                    or mod.startswith("keyring.backends.null")
                    or mod.startswith("keyrings.alt")):     # plain files
                found = keyring
        except Exception:
            log.info("no system keychain for secrets", exc_info=True)
        _keyring_cache.append(found)
    return _keyring_cache[0]


def storage():
    """Where set_secret() keeps values: "windows" (DPAPI), "keychain"
    (macOS Keychain / Secret Service), or None (not encrypted)."""
    if available():
        return "keychain" if _backend() is _MacKeychain else "windows"
    if _keyring() is not None:
        return "keychain"
    return None


def encrypted():
    """True when set_secret() keeps values encrypted on this computer."""
    return storage() is not None


def _warn(what):
    if what not in _warned:
        _warned.add(what)
        log.warning("%s is not encrypted: this system has neither Windows "
                    "DPAPI nor a keychain, so it is stored as before.", what)


def protect(data, what="secret"):
    """bytes -> encrypted bytes, or None without DPAPI."""
    b = _backend()
    if b is None:
        _warn(what)
        return None
    return b.protect(bytes(data))


def unprotect(blob):
    b = _backend()
    if b is None:
        raise OSError("Windows DPAPI isn't available on this system.")
    return b.unprotect(bytes(blob))


def set_secret(key, value):
    value = value or ""
    kr = None if available() else _keyring()
    if kr is not None:
        if value:
            kr.set_password(KEYRING_SERVICE, key, value)
            settings.set(key, KEYRING_PREFIX + key)
        else:
            try:
                kr.delete_password(KEYRING_SERVICE, key)
            except Exception:
                pass                       # nothing was saved
            settings.set(key, "")
        return
    if not value:
        settings.set(key, "")
        return
    try:
        blob = protect(value.encode("utf-8"), key)
    except OSError:
        if sys.platform != "darwin":
            raise
        # macOS: the Keychain couldn't be used (locked, or refused): keep
        # the value as before rather than losing it, and say so once
        _warn(key)
        blob = None
    settings.set(key, value if blob is None else
                 prefix() + base64.b64encode(blob).decode("ascii"))


def get_secret(key):
    raw = settings.get(key) or ""
    if not raw:
        return ""
    for mark in (PREFIX, MAC_PREFIX):
        if raw.startswith(mark):
            try:
                return unprotect(base64.b64decode(raw[len(mark):])) \
                    .decode("utf-8")
            except Exception:
                log.warning("could not decrypt %s (another user or "
                            "computer?)", key, exc_info=True)
                return ""
    if raw.startswith(KEYRING_PREFIX):
        kr = _keyring()
        if kr is None:
            log.warning("%s is in a system keychain that isn't available "
                        "now", key)
            return ""
        try:
            from . import extnames
            old = extnames.legacy_key(key)
            return kr.get_password(KEYRING_SERVICE, key) or (
                old and kr.get_password(KEYRING_SERVICE, old)) or ""
        except Exception:
            log.warning("could not read %s from the keychain", key,
                        exc_info=True)
            return ""
    if encrypted():                     # plain value from an older version
        set_secret(key, raw)
    else:
        _warn(key)
    return raw
