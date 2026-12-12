"""Read-only: does the Store copy's update check work when it really has
the package's identity? (Dec 4: the Store copy logged "store update
check: no answer (SIG unknown / ERR MethodInvocationException)".)

Finds the installed Store package, then runs the same check the program
runs - with the full error text - inside the package's identity
(Invoke-CommandInDesktopPackage), and prints what came back. Asks the
Store what updates are waiting; downloads and installs nothing."""
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from app import storeupdate                              # noqa: E402

OUT = os.path.join(ROOT, ".run", "store_diag.txt")
PS1 = os.path.join(ROOT, ".run", "store_diag.ps1")
PS = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32",
                  "WindowsPowerShell", "v1.0", "powershell.exe")


def ps(cmd, timeout=120):
    r = subprocess.run([PS, "-NoProfile", "-NonInteractive",
                        "-ExecutionPolicy", "Bypass", "-Command", cmd],
                       capture_output=True, text=True, timeout=timeout)
    return (r.stdout or "").strip(), (r.stderr or "").strip()


info, err = ps(
    "$p = Get-AppxPackage -Name JonDougherty.QuantiSheet; if (-not $p) "
    "{ 'NONE' } else { $m = Get-AppxPackageManifest $p; "
    "\"VER $($p.Version)\"; \"SIG $($p.SignatureKind)\"; "
    "\"FAM $($p.PackageFamilyName)\"; "
    "\"APP $(@($m.Package.Applications.Application)[0].Id)\" }")
print(info or err[:300])
if "FAM " not in info:
    sys.exit(0)
fam = next(l[4:] for l in info.splitlines() if l.startswith("FAM "))
app = next(l[4:] for l in info.splitlines() if l.startswith("APP "))
detail = storeupdate.PS_SCRIPT.replace(
    '} catch { "ERR $($_.Exception.GetType().Name)" }',
    '} catch { "ERR $($_.Exception.GetType().Name)"; '
    '"MSG $($_.Exception.Message)"; '
    'if ($_.Exception.InnerException) { '
    '"INNER $($_.Exception.InnerException.GetType().Name) '
    '$($_.Exception.InnerException.Message) '
    '$(\'0x{0:X8}\' -f $_.Exception.InnerException.HResult)" } }')
with open(PS1, "w", encoding="utf-8") as f:
    f.write("$o = & {\n" + detail + "\n}\n$o | Out-File -Encoding utf8 '"
            + OUT + "'\n")
for label, how in (
        ("no package identity (as a plain program)", None),
        ("inside the package's identity", fam)):
    if os.path.exists(OUT):
        os.remove(OUT)
    if how is None:
        subprocess.run([PS, "-NoProfile", "-NonInteractive",
                        "-ExecutionPolicy", "Bypass", "-File", PS1],
                       capture_output=True, text=True, timeout=120)
    else:
        o, e = ps("Invoke-CommandInDesktopPackage -PackageFamilyName '"
                  + fam + "' -AppId '" + app + "' -Command '" + PS +
                  "' -Args '-NoProfile -NonInteractive -ExecutionPolicy "
                  "Bypass -File \"" + PS1 + "\"'")
        if e:
            print("   launch said:", e[:300])
    for _ in range(90):
        if os.path.exists(OUT):
            break
        time.sleep(1)
    time.sleep(1)
    print(f"== {label}:")
    try:
        with open(OUT, encoding="utf-8-sig") as f:
            print("   " + f.read().strip().replace("\n", "\n   ")[:900])
    except OSError:
        print("   no answer written")
