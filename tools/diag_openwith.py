"""Read-only: where Windows gets the name it shows for QuantiSheet in
"Open with" (Dec 3, Jon saw "QuantiSheet Beta"). Prints each place a
QuantiSheet name is stored; changes nothing."""
import sys
import winreg

HIVES = {"HKCU": winreg.HKEY_CURRENT_USER, "HKLM": winreg.HKEY_LOCAL_MACHINE}


def values(hive, path):
    try:
        k = winreg.OpenKey(HIVES[hive], path)
    except OSError:
        return []
    out, i = [], 0
    while True:
        try:
            out.append(winreg.EnumValue(k, i))
        except OSError:
            return out
        i += 1


def subkeys(hive, path):
    try:
        k = winreg.OpenKey(HIVES[hive], path)
    except OSError:
        return []
    out, i = [], 0
    while True:
        try:
            out.append(winreg.EnumKey(k, i))
        except OSError:
            return out
        i += 1


def show(hive, path, only=None):
    for name, val, _t in values(hive, path):
        txt = f"{name} = {val}"
        if only is None or only.lower() in txt.lower():
            print(f"  {hive}\\{path}: {txt}")


print("== MuiCache (name Windows cached from the program file) ==")
show("HKCU", r"Software\Classes\Local Settings\Software\Microsoft\Windows\Shell\MuiCache", "quanti")
print("== .pdf Open with list ==")
for hive in HIVES:
    show(hive, r"Software\Classes\.pdf\OpenWithProgids")
show("HKCU", r"Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts\.pdf\OpenWithProgids")
show("HKCU", r"Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts\.pdf\OpenWithList")
print("== QuantiSheet program ids ==")
for hive in HIVES:
    for sk in subkeys(hive, r"Software\Classes"):
        if "quanti" in sk.lower():
            for sub in ("", r"\shell\open", r"\Application"):
                show(hive, rf"Software\Classes\{sk}{sub}")
    show(hive, r"Software\Classes\Applications\QuantiSheet.exe")
    show(hive, r"Software\Classes\Applications\QuantiSheet.exe\shell\open")
print("== installed programs ==")
for hive in HIVES:
    for base in (r"Software\Microsoft\Windows\CurrentVersion\Uninstall",
                 r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"):
        for sk in subkeys(hive, base):
            vals = dict((n, v) for n, v, _ in values(hive, rf"{base}\{sk}"))
            if "quanti" in str(vals.get("DisplayName", "")).lower():
                print(f"  {hive} {sk}: {vals.get('DisplayName')} "
                      f"{vals.get('DisplayVersion')} at {vals.get('InstallLocation')}")
print("== Store/MSIX packages named QuantiSheet ==")
for sk in subkeys("HKCU", r"Software\Classes\Local Settings\Software\Microsoft\Windows\CurrentVersion\AppModel\Repository\Packages"):
    if "quanti" in sk.lower():
        print("  ", sk)
sys.exit(0)
