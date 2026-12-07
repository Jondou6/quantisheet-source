"""Diagnose test_cancel_ends_a_waiting_https_request on macOS (Dec 7).
Runs the same steps as the test, many times, and dumps every thread's
stack if the reader is still running 10 s after cancel()."""
import faulthandler, sys, threading, time, ssl, os, socket
sys.path.insert(0, os.getcwd())
sys.path.insert(0, os.path.join(os.getcwd(), "tests"))
import tempfile, pathlib
import types, re as _re
_src = open("tests/test_polish_nov9.py").read()
T = types.SimpleNamespace()
_ns = {"threading": threading, "time": time, "pytest": types.SimpleNamespace(importorskip=__import__("importlib").import_module)}
for name in ("_slow_server", "_run_and_cancel", "_test_cert"):
    m = _re.search(r"^def %s\(.*?(?=^def |^# ----)" % name, _src, _re.S | _re.M)
    exec(m.group(0), _ns)
    setattr(T, name, _ns[name])
from app.ai import review

def once(i, variant):
    tmp = pathlib.Path(tempfile.mkdtemp())
    cert, key = T._test_cert(tmp)
    sctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); sctx.load_cert_chain(cert, key)
    review._SSL_CONTEXT = ssl.create_default_context(cafile=cert)
    received = threading.Event()
    srv = T._slow_server(tls=sctx, received=received)
    orig = review.Cancel.cancel
    try:
        t0 = time.monotonic()
        got, tok = T._run_and_cancel(f"https://127.0.0.1:{srv.server_port}", received=received)
        dt = time.monotonic() - t0
        print(f"run {i} [{variant}] got={got} total={dt:.2f}s", flush=True)
        if not got:
            faulthandler.dump_traceback(all_threads=True)
        return bool(got) and got.get("t", 99) < 3
    finally:
        srv.shutdown(); srv.server_close()

def once_http(i):
    srv = T._slow_server()
    got, tok = T._run_and_cancel(f"http://127.0.0.1:{srv.server_port}", after=0.5)
    print(f"http run {i} got={got}", flush=True)
    if not got:
        faulthandler.dump_traceback(all_threads=True)
    srv.shutdown(); srv.server_close()
    return bool(got) and got.get("t", 99) < 3

pre = sys.argv[1:]
for m in pre:
    if m == "qapp":
        from PySide6.QtWidgets import QApplication
        _qa = QApplication.instance() or QApplication([])
    elif m == "conftest":
        import conftest  # noqa
    else:
        __import__(m)
    print("imported", m, flush=True)
print(sys.version, ssl.OPENSSL_VERSION, "pre:", pre, flush=True)
N = int(os.environ.get("QS_DIAG_N", "3"))
ok = sum(once(i, "https") for i in range(N)) + sum(once_http(i) for i in range(N))
print("RESULT close=%s pre=%s ok %d of %d" % (os.environ.get("QS_DIAG_CLOSE", "win"), pre, ok, 2 * N), flush=True)
