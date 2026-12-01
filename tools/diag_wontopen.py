"""QuantiSheet won't open: what is running, what the log's last lines
say, and what happens when the installed program is started now.

    python tools/diag_wontopen.py          look only
    python tools/diag_wontopen.py start    also start it and watch 25 s
    python tools/diag_wontopen.py end-test end the copies a test started
                                           (the ones holding a "Made-up"
                                           test PDF) - never one Jon opened
"""
import os
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
EXE = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs",
                   "QuantiSheet", "QuantiSheet.exe")


def procs():
    cmd = ("Get-CimInstance Win32_Process -Filter \"name='QuantiSheet.exe'\""
           " | ForEach-Object { '{0} | started {1} | {2} MB | {3}' -f "
           "$_.ProcessId, $_.CreationDate, "
           "[int]($_.WorkingSetSize/1MB), $_.CommandLine }")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", cmd],
                           capture_output=True, text=True, timeout=60)
        return [ln for ln in (r.stdout or "").splitlines() if ln.strip()]
    except (OSError, subprocess.TimeoutExpired):
        r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq QuantiSheet.exe",
                            "/FO", "CSV", "/NH"], capture_output=True,
                           text=True)
        return [ln for ln in r.stdout.splitlines() if "QuantiSheet" in ln]


def _mask(ln):
    ln = re.sub(r"[A-Za-z]:\\[^\"'\n]*\\", r"<folder>\\", ln)
    return ln[:300]


def windows():
    import ctypes
    from ctypes import wintypes
    out = []
    user = ctypes.windll.user32

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(h, _l):
        n = user.GetWindowTextLengthW(h)
        if n:
            buf = ctypes.create_unicode_buffer(n + 1)
            user.GetWindowTextW(h, buf, n + 1)
            if "QuantiSheet" in buf.value:
                pid = wintypes.DWORD()
                user.GetWindowThreadProcessId(h, ctypes.byref(pid))
                out.append((pid.value, bool(user.IsWindowVisible(h)),
                            bool(user.IsIconic(h)),
                            bool(user.IsHungAppWindow(h)),
                            buf.value[:14]))
        return True
    user.EnumWindows(each, 0)
    return out


def _has_visible_window(pid):
    cmd = (f"(Get-Process -Id {pid}).MainWindowHandle")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", cmd],
                           capture_output=True, text=True, timeout=30)
        return (r.stdout or "").strip() not in ("", "0")
    except (OSError, subprocess.TimeoutExpired):
        return True                     # not sure: leave it alone


def tail(path, n):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return [_mask(x) for x in f.read().splitlines()[-n:]]
    except OSError as e:
        return [f"(not read: {e.strerror})"]


def main(argv):
    from app import main as app_main, settings
    print("installed program there:", os.path.isfile(EXE))
    rows = procs()
    print(len(rows), "QuantiSheet process(es):")
    for r in rows:
        print("  ", _mask(r))
    print("windows (pid, visible, minimized, not responding, title):")
    for w in windows():
        print("  ", w)
    folder = app_main.log_folder()
    print("--- last log lines")
    for ln in tail(os.path.join(folder, settings.LOG_NAME), 25):
        print(ln)
    crash = os.path.join(folder, "crash.log")
    if os.path.isfile(crash):
        print("--- crash.log:", time.ctime(os.path.getmtime(crash)),
              os.path.getsize(crash), "bytes")
        for ln in tail(crash, 30):
            print(ln)
    if "end-test" in argv[1:]:
        for r in rows:
            pid = r.split("|")[0].strip()
            if "Made-up" in r and pid.isdigit():
                k = subprocess.run(["taskkill", "/PID", pid, "/T", "/F"],
                                   capture_output=True, text=True)
                print("ended test copy", pid, "-", k.returncode)
        time.sleep(2)
        print("left:", len(procs()), "process(es)")
    if "end-hidden" in argv[1:]:
        # a copy started by a check that draws nowhere: no file on its
        # command line, and Windows shows no window for it
        vis = {w[0] for w in windows() if w[1]}
        for r in rows:
            pid = r.split("|")[0].strip()
            if pid.isdigit() and int(pid) not in vis and \
                    "multiprocessing-fork" not in r and \
                    not _has_visible_window(int(pid)):
                k = subprocess.run(["taskkill", "/PID", pid, "/T", "/F"],
                                   capture_output=True, text=True)
                print("ended hidden copy", pid, "-", k.returncode)
        time.sleep(2)
        print("left:", len(procs()), "process(es)")
    if "start" in argv[1:]:
        env = dict(os.environ)          # the runner draws nowhere;
        env.pop("QT_QPA_PLATFORM", None)  # this copy must be a real one
        env["QUANTISHEET_NO_AUTO_PRINTER"] = "1"  # a check: no prompt
        p = subprocess.Popen([EXE], env=env)
        for t in (3, 8, 15, 25):
            time.sleep(t - (0 if t == 3 else (3, 8, 15)[(8, 15, 25).index(t)]))
            print(f"after {t}s: started copy exit code {p.poll()};",
                  len(procs()), "process(es); windows", windows())
        print("--- log after")
        for ln in tail(os.path.join(folder, settings.LOG_NAME), 12):
            print(ln)
        if "keep" not in argv[1:] and p.poll() is None:
            subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"],
                           capture_output=True)
            print("ended the copy this check started")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
