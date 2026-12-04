"""macOS Keychain: a key that encrypts QuantiSheet's secrets (Dec 4, Mac
port).

Windows encrypts secrets for the signed-in user with DPAPI
(app/secretstore.py, app/sigstore.py). macOS has no DPAPI; its equivalent
is the login Keychain. This keeps ONE random 256-bit key in the login
Keychain (a generic password, service "QuantiSheet", account
"secret-key") and encrypts the values with AES-256-GCM under it. The
encrypted values stay in the same files as on Windows; only the key is in
the Keychain, so a copy of the settings folder (a backup, a synced
folder, another Mac) doesn't give the secrets away.

The Keychain is reached through /usr/bin/security (part of macOS), so no
extra Python package is needed. A new key is written through security's
interactive mode (security -i) on standard input, never on the command
line where other programs could see it.

Off macOS nothing here is used.
"""
import base64
import logging
import os
import secrets
import subprocess
import threading

log = logging.getLogger(__name__)

SECURITY = "/usr/bin/security"
SERVICE = "QuantiSheet"
ACCOUNT = "secret-key"
_MAGIC = b"QSKC1"                 # format marker + 12-byte nonce + ciphertext
_NONCE = 12
_TIMEOUT = 30

_key_cache = None
_lock = threading.Lock()


class KeychainError(OSError):
    """The Keychain couldn't be read or written."""


def _run(args, stdin=None):
    return subprocess.run([SECURITY] + list(args), input=stdin,
                          capture_output=True, text=True, timeout=_TIMEOUT)


def _read_key():
    """The stored key (bytes), or None when there isn't one yet."""
    r = _run(["find-generic-password", "-s", SERVICE, "-a", ACCOUNT, "-w"])
    if r.returncode != 0:
        return None                          # 44 = item not found
    text = (r.stdout or "").strip()
    try:
        # -w prints hex when the value isn't plain text; accept base64 too
        if len(text) == 64 and all(c in "0123456789abcdefABCDEF"
                                   for c in text):
            key = bytes.fromhex(text)
        else:
            key = base64.b64decode(text, validate=True)
    except Exception:                                     # noqa: BLE001
        raise KeychainError("the QuantiSheet key in the Keychain is damaged")
    if len(key) != 32:
        raise KeychainError("the QuantiSheet key in the Keychain is damaged")
    return key


def _write_key(key):
    # The key goes to security's interactive mode on standard input, never
    # on the command line where other programs could see it. Hex, so the
    # value has no characters the interactive parser treats specially.
    hexkey = key.hex()
    cmd = (f"add-generic-password -U -s {SERVICE} -a {ACCOUNT} "
           f"-l \"QuantiSheet secret key\" -X {hexkey}\n")
    r = _run(["-i"], stdin=cmd)
    if r.returncode != 0:
        raise KeychainError("couldn't save the QuantiSheet key in the "
                            f"Keychain: {(r.stderr or '').strip()[:200]}")


def key(create=True):
    """The 32-byte key from the login Keychain, made on first use."""
    global _key_cache
    with _lock:
        if _key_cache is not None:
            return _key_cache
        k = _read_key()
        if k is None:
            if not create:
                raise KeychainError("no QuantiSheet key in the Keychain")
            k = secrets.token_bytes(32)
            _write_key(k)
            again = _read_key()          # read back: it must be stored
            if again != k:
                raise KeychainError("the QuantiSheet key wasn't stored in "
                                    "the Keychain")
        _key_cache = k
        return k


def _aesgcm(k):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    return AESGCM(k)


def protect(data, aad=None):
    """bytes -> QSKC1 + nonce + AES-GCM ciphertext."""
    nonce = os.urandom(_NONCE)
    ct = _aesgcm(key(create=True)).encrypt(nonce, bytes(data), aad)
    return _MAGIC + nonce + ct


def unprotect(blob, aad=None):
    blob = bytes(blob)
    if not blob.startswith(_MAGIC) or len(blob) < len(_MAGIC) + _NONCE + 16:
        raise KeychainError("not a QuantiSheet Keychain-encrypted value")
    nonce = blob[len(_MAGIC):len(_MAGIC) + _NONCE]
    ct = blob[len(_MAGIC) + _NONCE:]
    return _aesgcm(key(create=False)).decrypt(nonce, ct, aad)
