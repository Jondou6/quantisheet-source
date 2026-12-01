"""End the QuantiSheet copies a test on this PC started (Nov 28: a test
left one running with no window on screen, and QuantiSheet then would
not open for Jon - every start was handed to the copy he couldn't see).

A copy counts as a test's only when it was started after the test began
AND was started to open a file in Downloads\\QuantiSheet. A copy Jon
opened himself is never ended.
"""
import datetime
import subprocess
import time


def now():
    return datetime.datetime.now()


def started_since(since):
    """[(pid, command line)] of QuantiSheet copies started at or after
    `since` to open a file in Downloads\\QuantiSheet."""
    stamp = (since - datetime.timedelta(seconds=2)).strftime(
        "%Y-%m-%dT%H:%M:%S")
    cmd = ("Get-CimInstance Win32_Process -Filter \"name='QuantiSheet.exe'\""
           f" | Where-Object {{ $_.CreationDate -ge [datetime]'{stamp}' }}"
           " | ForEach-Object { '{0}|{1}' -f $_.ProcessId, $_.CommandLine }")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", cmd],
                           capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return []
    return pick((r.stdout or "").splitlines())


def pick(lines):
    out = []
    for ln in lines:
        pid, _sep, line = ln.partition("|")
        if pid.strip().isdigit() and \
                "\\downloads\\quantisheet\\" in line.lower() and \
                "--multiprocessing-fork" not in line:
            out.append((int(pid), line))
    return out


def end(since, wait=6, say=print):
    """End them (with the helpers each started). Returns how many."""
    time.sleep(wait)                    # let the copy finish starting
    found = started_since(since)
    for pid, _line in found:
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],
                       capture_output=True, text=True)
    say(f"ended {len(found)} QuantiSheet cop{'y' if len(found) == 1 else 'ies'}"
        " this test started")
    return len(found)
