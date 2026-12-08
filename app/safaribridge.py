"""Safari Web Extension relay (Dec 4, Mac port, steps 30-31).

Safari does not start a native-messaging host the way Chrome does. The
Safari extension's JavaScript calls browser.runtime.sendNativeMessage(),
Safari delivers that to SafariWebExtensionHandler inside the .appex, and
the handler forwards the same JSON to this listener over a Unix-domain
socket in the shared App Group container.

Framing is Chrome's native-messaging framing, which app/browserhost.py
already speaks: a 4-byte little-endian length, then UTF-8 JSON.
Messages: hello, begin, data (base64 pieces), end, abort.
Each connection is handed to browserhost.serve(), so saving the PDF into
Downloads/QuantiSheet and opening it are the same code as the Chrome host.

App Group id: U92FU2PF24.com.quantisheet
  macOS-style (Team ID, dot, name). The iOS-style "group." prefix is
  checked against a provisioning profile on macOS 15+, and a Developer ID
  build without that profile can be refused. The macOS-style id is
  granted from the signing team and does not need a profile (Apple TN3125;
  see packaging/macos/safari/SAFARI_PORT.md).

Container: ~/Library/Group Containers/U92FU2PF24.com.quantisheet/
Socket:    <container>/browserhost.sock

Off macOS the listener is not started, unless QUANTISHEET_SAFARI_SOCKET
points at a path (tests).
"""
import logging
import os
import socket
import sys
import threading

log = logging.getLogger("quantisheet")

# Team U92FU2PF24, macOS-style App Group. Keep in sync with the Swift
# handler and both entitlements files.
APP_GROUP = "U92FU2PF24.com.quantisheet"
SOCKET_NAME = "browserhost.sock"

_listener = None
_stop = threading.Event()


def container_dir(home=None):
    if home is None:     # in the App Sandbox ~ is the app's own container
        from . import macstore
        home = macstore.real_home() if macstore.in_sandbox() else \
            os.path.expanduser("~")
    return os.path.join(home, "Library",
                        "Group Containers", APP_GROUP)


def socket_path(home=None):
    override = os.environ.get("QUANTISHEET_SAFARI_SOCKET")
    if override:
        return override
    return os.path.join(container_dir(home), SOCKET_NAME)


def _deliver_default(path):
    from . import browserhost
    browserhost.open_in_app(path)


def _serve_connection(conn, deliver):
    from . import browserhost
    rfile = conn.makefile("rb")
    wfile = conn.makefile("wb")
    try:
        rx = browserhost.Receiver(opener=deliver or _deliver_default)
        browserhost.serve(rfile, wfile, receiver=rx)
    except Exception:                                     # noqa: BLE001
        log.debug("safari bridge connection failed", exc_info=True)
    finally:
        for f in (rfile, wfile):
            try:
                f.close()
            except OSError:
                pass
        try:
            conn.close()
        except OSError:
            pass


def _accept_loop(sock, deliver):
    sock.settimeout(0.5)
    while not _stop.is_set():
        try:
            conn, _addr = sock.accept()
        except socket.timeout:
            continue
        except OSError:
            if _stop.is_set():
                break
            log.debug("safari bridge accept failed", exc_info=True)
            break
        t = threading.Thread(target=_serve_connection, args=(conn, deliver),
                             name="qs-safari-conn", daemon=True)
        t.start()


def start(deliver=None):
    """Listen for the Safari extension. Returns the socket path, or None
    when the bridge isn't used or couldn't start. Never raises."""
    global _listener
    if _listener is not None:
        return _listener.getsockname()
    if sys.platform != "darwin" and not os.environ.get(
            "QUANTISHEET_SAFARI_SOCKET"):
        return None
    path = socket_path()
    parent = os.path.dirname(path)
    try:
        os.makedirs(parent, exist_ok=True)
        if os.path.exists(path):
            os.unlink(path)
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.bind(path)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
        sock.listen(4)
    except OSError as e:
        # A path over ~103 bytes fails on macOS (sun_path is 104 incl. NUL).
        log.info("Safari extension bridge unavailable (%s, path %d bytes)",
                 e.strerror, len(path))
        return None
    _stop.clear()
    _listener = sock
    threading.Thread(target=_accept_loop, args=(sock, deliver),
                     name="qs-safari-bridge", daemon=True).start()
    log.info("Safari extension bridge listening")
    return path


def stop():
    """Close the listener (tests)."""
    global _listener
    _stop.set()
    sock, _listener = _listener, None
    if sock is not None:
        try:
            path = sock.getsockname()
        except OSError:
            path = None
        try:
            sock.close()
        except OSError:
            pass
        if isinstance(path, str) and path and os.path.exists(path):
            try:
                os.unlink(path)
            except OSError:
                pass
