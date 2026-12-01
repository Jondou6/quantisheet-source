"""Is the Reason Network relay running on this PC? Read-only: runs
`reason whoami`, `reason network doctor` and `reason --version` and
prints what they say (account names shortened).   python tools/diag_reason.py"""
import re
import shutil
import subprocess
import sys


def main():
    exe = shutil.which("reason") or shutil.which("reason.exe") or \
        shutil.which("reason.cmd")
    print("reason command found:", bool(exe))
    if not exe:
        r = subprocess.run(["powershell", "-NoProfile", "-Command",
                            "Get-Process | Where-Object { $_.ProcessName "
                            "-match 'reason' } | Select-Object -Expand "
                            "ProcessName"], capture_output=True, text=True)
        print("processes named reason:", r.stdout.split() or "none")
        return 1
    for args in (["--version"], ["whoami"], ["network", "doctor"]):
        try:
            r = subprocess.run([exe] + args, capture_output=True, text=True,
                               timeout=60)
            out = (r.stdout + r.stderr).strip()
        except (OSError, subprocess.TimeoutExpired) as e:
            out = f"failed: {type(e).__name__}"
        out = re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", "<email>", out)
        out = re.sub(r"(token|key|secret)\S*\s*[:=]\s*\S+", r"\1=<hidden>",
                     out, flags=re.I)
        print(f"--- reason {' '.join(args)} (exit {r.returncode if 'r' in dir() else '?'})")
        print(out[:3000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
