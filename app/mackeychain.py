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

The Keychain is reached through the Security framework (ctypes), not the
`security` CLI: `security -i` waits for a prompt and timed out on the
GitHub macOS runner (run 47369062759).

Tests set QUANTISHEET_FAKE_KEYCHAIN=1 so this module keeps the key in
memory and never calls Security.framework. A real Keychain prompt cannot
be interrupted by pytest-timeout; run 47376962356 attempt 2 hung in
Tests until the 90-minute job was cancelled, and no DMG was built.

Off macOS nothing here is used.
"""
import logging
import os
import secrets
import threading

log = logging.getLogger(__name__)

SERVICE = "QuantiSheet"
ACCOUNT = "secret-key"
_MAGIC = b"QSKC1"                 # format marker + 12-byte nonce + ciphertext
_NONCE = 12

# Security.framework (macOS)
_errSecSuccess = 0
_errSecItemNotFound = -25300
_errSecDuplicateItem = -25299

_key_cache = None
_mem_key = None                # used only when QUANTISHEET_FAKE_KEYCHAIN=1
_lock = threading.Lock()
_FAKE_ENV = "QUANTISHEET_FAKE_KEYCHAIN"


def _use_memory():
    """True when tests asked for an in-memory key, not the login Keychain."""
    return os.environ.get(_FAKE_ENV, "") == "1"


class KeychainError(OSError):
    """The Keychain couldn't be read or written."""


def _security():
    import ctypes
    import ctypes.util
    name = ctypes.util.find_library("Security")
    if not name:
        raise KeychainError("the macOS Security framework isn't available")
    lib = ctypes.CDLL(name)
    lib.SecKeychainFindGenericPassword.restype = ctypes.c_int32
    lib.SecKeychainAddGenericPassword.restype = ctypes.c_int32
    lib.SecKeychainItemDelete.restype = ctypes.c_int32
    lib.SecKeychainItemFreeContent.restype = ctypes.c_int32
    return lib, ctypes


def _kc_find():
    """(item_ref or None, password_bytes or None)."""
    lib, ctypes = _security()
    length = ctypes.c_uint32(0)
    data = ctypes.c_void_p()
    item = ctypes.c_void_p()
    svc, acc = SERVICE.encode("utf-8"), ACCOUNT.encode("utf-8")
    status = lib.SecKeychainFindGenericPassword(
        None, len(svc), svc, len(acc), acc,
        ctypes.byref(length), ctypes.byref(data), ctypes.byref(item))
    if status == _errSecItemNotFound:
        return None, None
    if status != _errSecSuccess:
        raise KeychainError(f"couldn't read the QuantiSheet key "
                            f"from the Keychain ({status})")
    try:
        pw = ctypes.string_at(data.value, length.value) if data.value else b""
    finally:
        if data.value:
            lib.SecKeychainItemFreeContent(None, data)
    return item, pw


def _kc_delete(item):
    if item:
        lib, _ctypes = _security()
        lib.SecKeychainItemDelete(item)


def _read_key():
    """The stored key (bytes), or None when there isn't one yet."""
    if _use_memory():
        return _mem_key
    _item, raw = _kc_find()
    if raw is None:
        return None
    if len(raw) != 32:
        raise KeychainError("the QuantiSheet key in the Keychain is damaged")
    return raw


def _write_key(key):
    key = bytes(key)
    if len(key) != 32:
        raise KeychainError("refusing to store a damaged QuantiSheet key")
    if _use_memory():
        global _mem_key
        _mem_key = key
        return
    lib, ctypes = _security()
    item, _existing = _kc_find()
    if item is not None:
        _kc_delete(item)
    svc, acc = SERVICE.encode("utf-8"), ACCOUNT.encode("utf-8")
    status = lib.SecKeychainAddGenericPassword(
        None, len(svc), svc, len(acc), acc, len(key), key, None)
    if status != _errSecSuccess:
        raise KeychainError("couldn't save the QuantiSheet key in the "
                            f"Keychain ({status})")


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
