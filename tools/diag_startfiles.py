"""Start the INSTALLED QuantiSheet with two made-up PDFs on the command
line (Nov 28: that used to stop with exit code 2) and say what happened.
Only when no QuantiSheet is open; the copy it starts is ended again.

    python tools/diag_startfiles.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
EXE = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs",
                   "QuantiSheet", "QuantiSheet.exe")


def main():
    r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq QuantiSheet.exe",
                        "/FO", "CSV", "/NH"], capture_output=True, text=True)
    if "QuantiSheet.exe" in (r.stdout or ""):
        print("a QuantiSheet is open - not touching it; nothing done")
        return 2
    import fitz
    from app import main as app_main, settings
    log_path = os.path.join(app_main.log_folder(), settings.LOG_NAME)
    at = os.path.getsize(log_path) if os.path.isfile(log_path) else 0
    tmp = tempfile.mkdtemp(prefix="qs-startfiles-")
    paths = []
    for n in ("Made-up start A.pdf", "Made-up start B.pdf"):
        d = fitz.open()
        d.new_page().insert_text((72, 72), n)
        p = os.path.join(tmp, n)
        d.save(p)
        d.close()
        paths.append(p)
    env = dict(os.environ)
    env.pop("QT_QPA_PLATFORM", None)
    env["QUANTISHEET_NO_AUTO_PRINTER"] = "1"   # a check: no printer prompt
    p = subprocess.Popen([EXE] + paths, env=env)
    time.sleep(14)
    code = p.poll()
    with open(log_path, encoding="utf-8", errors="replace") as f:
        f.seek(at)
        new = f.read()
    print("exit code after 14 s:", code, "(None = still running, good; "
          "2 = stopped in the command-line tools)")
    print("log says it started:", "starting (installed" in new,
          "| lines:", len(new.splitlines()))
    title = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         f"(Get-Process -Id {p.pid}).MainWindowTitle"],
        capture_output=True, text=True).stdout.strip() if code is None \
        else ""
    print("window title names a test PDF:", "Made-up start" in title)
    if code is None:
        subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"],
                       capture_output=True)
        print("ended the copy this check started")
    time.sleep(1)
    shutil.rmtree(tmp, ignore_errors=True)
    ok = code is None and "starting (installed" in new
    print("RESULT:", "several files on the command line open the window"
          if ok else "NOT WORKING")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
