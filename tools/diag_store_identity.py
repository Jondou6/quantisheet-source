"""Read-only: does a program started by the Store copy keep the package's
identity? Runs PowerShell inside the package's identity and has it start
a second PowerShell three ways; each says whether it has the identity.
Nothing is changed."""
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, ".run", "store_identity.txt")
PS1 = os.path.join(ROOT, ".run", "store_identity.ps1")
PS = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32",
                  "WindowsPowerShell", "v1.0", "powershell.exe")
WHO = ("try { $null = [Windows.ApplicationModel.Package, "
       "Windows.ApplicationModel, ContentType=WindowsRuntime]; "
       "[Windows.ApplicationModel.Package]::Current.Id.Name } "
       "catch { 'no identity' }")
import base64                                            # noqa: E402
ENC = base64.b64encode(WHO.encode("utf-16-le")).decode("ascii")
script = f"""
$o = @()
$o += "parent: $({WHO})"
$o += "child (direct): $(& '{PS}' -NoProfile -NonInteractive -EncodedCommand {ENC})"
$psi = New-Object System.Diagnostics.ProcessStartInfo
$psi.FileName = '{PS}'
$psi.Arguments = '-NoProfile -NonInteractive -EncodedCommand {ENC}'
$psi.UseShellExecute = $false
$psi.RedirectStandardOutput = $true
$psi.CreateNoWindow = $true
$p = [System.Diagnostics.Process]::Start($psi)
$o += "child (no window, piped - as the program does it): $($p.StandardOutput.ReadToEnd().Trim())"
$p.WaitForExit()
$o | Out-File -Encoding utf8 '{OUT}'
"""
with open(PS1, "w", encoding="utf-8") as f:
    f.write(script)
if os.path.exists(OUT):
    os.remove(OUT)
r = subprocess.run([PS, "-NoProfile", "-NonInteractive", "-ExecutionPolicy",
                    "Bypass", "-Command",
                    "$p = Get-AppxPackage -Name JonDougherty.QuantiSheet; "
                    "Invoke-CommandInDesktopPackage -PackageFamilyName "
                    "$p.PackageFamilyName -AppId 'QuantiSheet' -Command '"
                    + PS + "' -Args '-NoProfile -NonInteractive "
                    "-ExecutionPolicy Bypass -File \"" + PS1 + "\"'"],
                   capture_output=True, text=True, timeout=120)
if r.stderr.strip():
    print("launch said:", r.stderr.strip()[:300])
for _ in range(60):
    if os.path.exists(OUT):
        break
    time.sleep(1)
time.sleep(1)
try:
    print(open(OUT, encoding="utf-8-sig").read().strip())
except OSError:
    print("no answer written")
