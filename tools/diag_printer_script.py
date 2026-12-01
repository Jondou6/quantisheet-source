"""Check the printer's administrator script without running it (Dec 1):
PowerShell parses it and reports any syntax error; also says whether the
"QuantiSheet" printer and this person's print helper are there now.
Changes nothing.   python tools/diag_printer_script.py"""
import base64
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def main():
    from app import printer_setup as ps, printhelper as ph
    script = ps.admin_script()
    enc = base64.b64encode(script.encode("utf-16-le")).decode()
    check = ("$s = [Text.Encoding]::Unicode.GetString([Convert]::"
             f"FromBase64String('{enc}')); $e = $null; $t = $null; "
             "[void][System.Management.Automation.Language.Parser]::"
             "ParseInput($s, [ref]$t, [ref]$e); "
             "if ($e.Count) { $e | ForEach-Object { 'ERROR: ' + $_.Message } }"
             " else { 'parsed: no errors, ' + $t.Count + ' tokens' }")
    r = subprocess.run([ps._ps_exe(), "-NoProfile", "-NonInteractive",
                        "-Command", check], capture_output=True, text=True,
                       timeout=60)
    print((r.stdout + r.stderr).strip())
    exe, args = ps.elevated_args()
    print("elevated program:", exe)
    print("command line length:", len(args), "(limit 32767)")
    print("printer there now:", ps.printer_exists())
    print("print helper on for this person:", ph.user_enabled())
    return 0


if __name__ == "__main__":
    sys.exit(main())
