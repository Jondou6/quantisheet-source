"""The real thing, with nobody's email (Nov 28): a browser drags a
made-up PDF out of a web page the way a browser-built mail program
drags an attachment - a promise to download it once dropped - onto the
INSTALLED QuantiSheet, and the log is read for what happened.

It uses a throw-away Brave profile, a page served from this PC only, and
moves the mouse itself for about three seconds. So it only runs when
nobody has touched the PC for five minutes and no QuantiSheet is open,
and it puts the pointer back and closes everything it started.

    python tools/diag_latedrop_real.py [now]     ("now": skip the wait
                                                 for five idle minutes)
"""
import ctypes
import http.server
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from ctypes import wintypes

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
EXE = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs",
                   "QuantiSheet", "QuantiSheet.exe")
NAME = "Made-up late drop.pdf"
PDF = (b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
       b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
       b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]>>endobj\n"
       b"trailer<</Root 1 0 R>>\n%%EOF\n")
PAGE = """<!doctype html><meta charset=utf-8><title>QS drag test</title>
<style>html,body{margin:0;height:100%%}#d{width:100vw;height:100vh;
background:#0e6a60;color:#fff;font:600 28px sans-serif;display:flex;
align-items:center;justify-content:center}</style>
<div id=d draggable=true>QuantiSheet drag test</div><script>
d.addEventListener('dragstart',e=>{e.dataTransfer.effectAllowed='copy';
e.dataTransfer.setData('DownloadURL',
'application/pdf:%s:'+location.origin+'/f.pdf');document.title='dragging'});
</script>"""

user = ctypes.windll.user32
kernel = ctypes.windll.kernel32
user.GetWindowTextLengthW.argtypes = [wintypes.HWND]
user.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user.IsWindowVisible.argtypes = [wintypes.HWND]
user.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user.GetWindowThreadProcessId.argtypes = [wintypes.HWND,
                                          ctypes.POINTER(wintypes.DWORD)]
user.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int,
                              ctypes.c_int, ctypes.c_int, ctypes.c_int,
                              wintypes.UINT]


class LASTINPUT(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


def idle_seconds():
    li = LASTINPUT(ctypes.sizeof(LASTINPUT), 0)
    user.GetLastInputInfo(ctypes.byref(li))
    return (kernel.GetTickCount() - li.dwTime) / 1000.0


def windows(title_has):
    out = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(h, _l):
        if user.IsWindowVisible(h):
            n = user.GetWindowTextLengthW(h)
            buf = ctypes.create_unicode_buffer(n + 1)
            user.GetWindowTextW(h, buf, n + 1)
            if title_has in buf.value:
                pid = wintypes.DWORD()
                user.GetWindowThreadProcessId(h, ctypes.byref(pid))
                r = wintypes.RECT()
                user.GetWindowRect(h, ctypes.byref(r))
                out.append((h, pid.value, (r.left, r.top, r.right,
                                           r.bottom)))
        return True
    user.EnumWindows(each, 0)
    return out


def qs_running():
    r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq QuantiSheet.exe",
                        "/FO", "CSV", "/NH"], capture_output=True, text=True)
    return "QuantiSheet.exe" in (r.stdout or "")


def drag(a, b):
    """Press at a, move to b in steps, let go."""
    def move(p):
        user.SetCursorPos(int(p[0]), int(p[1]))
        user.mouse_event(0x0001, 0, 0, 0, 0)            # a nudge: "moved"
    move(a)
    time.sleep(0.4)
    user.mouse_event(0x0002, 0, 0, 0, 0)                # left down
    time.sleep(0.3)
    for i in range(1, 9):                               # start the drag
        move((a[0] + i * 4, a[1] + i * 2))
        time.sleep(0.05)
    for i in range(1, 21):
        move((a[0] + (b[0] - a[0]) * i / 20, a[1] + (b[1] - a[1]) * i / 20))
        time.sleep(0.05)
    for _ in range(6):                                  # settle on target
        move((b[0] + 3, b[1] + 3))
        time.sleep(0.08)
        move(b)
        time.sleep(0.08)
    user.mouse_event(0x0004, 0, 0, 0, 0)                # left up


def main(argv):
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:                                     # noqa: BLE001
        pass
    if "now" not in argv[1:] and idle_seconds() < 300:
        print("someone used the PC", int(idle_seconds()),
              "s ago - not taking the mouse; nothing done")
        return 2
    desk0 = user.OpenInputDesktop(0, False, 0x0001)
    name0 = ctypes.create_unicode_buffer(64)
    user.GetUserObjectInformationW(desk0, 2, name0, 128, None)
    if name0.value != "Default":
        print("the screen is locked or showing a screen saver ("
              + (name0.value or "none") + ") - a drag can't be made now; "
              "nothing done")
        return 2
    if qs_running():
        print("a QuantiSheet is open - not touching it; nothing done")
        return 2
    brave = os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"),
                         "BraveSoftware", "Brave-Browser", "Application",
                         "brave.exe")
    if not os.path.isfile(brave) or not os.path.isfile(EXE):
        print("Brave or the installed QuantiSheet is missing")
        return 1
    from app import main as app_main, settings, browserhost
    log_path = os.path.join(app_main.log_folder(), settings.LOG_NAME)
    log_at = os.path.getsize(log_path) if os.path.isfile(log_path) else 0
    tmp = tempfile.mkdtemp(prefix="qs-latedrop-")
    asked = []

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):                                 # noqa: N802
            asked.append(self.path)
            if self.path.startswith("/f.pdf"):
                body, kind = PDF, "application/pdf"
            else:
                body, kind = (PAGE % NAME).encode(), "text/html"
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    env = dict(os.environ)
    env.pop("QT_QPA_PLATFORM", None)
    env["QUANTISHEET_NO_AUTO_PRINTER"] = "1"   # a check: no printer prompt
    pos = wintypes.POINT()
    user.GetCursorPos(ctypes.byref(pos))
    qs = bp = None
    result = 1
    try:
        qs = subprocess.Popen([EXE], env=env)
        win = None
        for _ in range(60):
            time.sleep(0.5)
            win = [w for w in windows("QuantiSheet") if w[1] == qs.pid]
            if win:
                break
        if not win:
            print("the installed QuantiSheet showed no window")
            return 1
        h = win[0][0]
        bp = subprocess.Popen([
            brave, f"--user-data-dir={os.path.join(tmp, 'profile')}",
            "--no-first-run", "--no-default-browser-check",
            "--window-position=40,80", "--window-size=720,640",
            "--new-window", url])
        time.sleep(10)                  # both up; QuantiSheet's layer in
        big = sorted((w for w in windows("QuantiSheet") if w[1] == qs.pid),
                     key=lambda w: (w[2][2] - w[2][0]) * (w[2][3] - w[2][1]))
        h = big[-1][0] if big else h
        user.ShowWindow(h, 9)           # un-maximize (not saved: the
        time.sleep(0.7)                 # copy is ended, not closed)
        user.SetWindowPos(h, wintypes.HWND(0), 1250, 120, 1300, 900, 0x0040)
        time.sleep(1.0)
        bw = [w for w in windows("QS drag test")]
        qw = [w for w in windows("QuantiSheet") if w[0] == h]
        if not bw or not qw:
            print("windows not found: browser", len(bw), "QuantiSheet",
                  len(qw), "| page asked for:", asked)
            return 1
        br, qr = bw[0][2], qw[0][2]
        a = ((br[0] + br[2]) // 2, br[1] + (br[3] - br[1]) * 2 // 3)
        b = ((qr[0] + qr[2]) // 2, (qr[1] + qr[3]) // 2)
        print("browser window", br, "| QuantiSheet window", qr)
        if "now" not in argv[1:] and idle_seconds() < 8:
            print("someone is at the PC now - stopping; nothing dragged")
            return 2
        def under(p):
            user.WindowFromPoint.restype = wintypes.HWND
            user.WindowFromPoint.argtypes = [wintypes.POINT]
            user.GetAncestor.restype = wintypes.HWND
            user.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
            hw = user.GetAncestor(user.WindowFromPoint(
                wintypes.POINT(int(p[0]), int(p[1]))), 2)
            n = user.GetWindowTextLengthW(hw)
            buf = ctypes.create_unicode_buffer(n + 1)
            user.GetWindowTextW(hw, buf, n + 1)
            return buf.value[:24]
        desk = user.OpenInputDesktop(0, False, 0x0001)
        name = ctypes.create_unicode_buffer(64)
        user.GetUserObjectInformationW(desk, 2, name, 128, None)
        print("screen in use:", name.value or "(none - locked?)",
              "| under the start point:", repr(under(a)),
              "| under the drop point:", repr(under(b)))
        drag(a, b)
        got = wintypes.POINT()
        user.GetCursorPos(ctypes.byref(got))
        print("pointer ended at", (got.x, got.y), "wanted", b)
        new = ""
        for _ in range(40):
            time.sleep(0.5)
            with open(log_path, encoding="utf-8", errors="replace") as f:
                f.seek(log_at)
                new = f.read()
            if "late drop:" in new or "didn't come across" in new:
                break
        time.sleep(1.5)
        with open(log_path, encoding="utf-8", errors="replace") as f:
            f.seek(log_at)
            new = f.read()
        lines = [ln[:260] for ln in new.splitlines()
                 if "late drop" in ln or "mail dra" in ln
                 or "latedrop" in ln]
        print("the page was asked for:", asked)
        print("the page saw the drag start:",
              bool(windows("dragging")) or "/f.pdf" in " ".join(asked))
        print("log:")
        for ln in lines:
            print("   ", ln)
        folder = browserhost.folder()
        mine = sorted(n for n in os.listdir(folder)
                      if n.startswith("Made-up late drop")) \
            if os.path.isdir(folder) else []
        print("saved in Downloads\\QuantiSheet:", mine)
        ok = any("1 kept" in ln for ln in lines) and bool(mine)
        if ok:
            newest = os.path.join(folder, mine[-1])
            ok = open(newest, "rb").read() == PDF
        print("RESULT:", "the promised PDF arrived and opened" if ok
              else "NOT WORKING")
        result = 0 if ok else 1
    finally:
        user.SetCursorPos(pos.x, pos.y)
        for p in (bp, qs):
            if p is not None:
                subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"],
                               capture_output=True)
        time.sleep(1.5)
        srv.shutdown()
        shutil.rmtree(tmp, ignore_errors=True)
        print("closed the browser and the QuantiSheet this test started")
    return result


if __name__ == "__main__":
    sys.exit(main(sys.argv))
