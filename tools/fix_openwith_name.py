"""Clears the "QuantiSheet Beta" name Windows saved (MuiCache) for
QuantiSheet.exe, so "Open with" shows the program's own name again
(Dec 3, Jon said yes). Only FriendlyAppName values for a QuantiSheet.exe
that say "Beta" are removed; prints what it removed."""
import winreg

KEY = r"Software\Classes\Local Settings\Software\Microsoft\Windows\Shell\MuiCache"

k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY, 0,
                   winreg.KEY_READ | winreg.KEY_SET_VALUE)
gone, i = [], 0
while True:
    try:
        name, val, _t = winreg.EnumValue(k, i)
    except OSError:
        break
    i += 1
    if (name.lower().endswith("\\quantisheet.exe.friendlyappname")
            and "beta" in str(val).lower()):
        gone.append(name)
for name in gone:
    winreg.DeleteValue(k, name)
    print("removed:", name)
print(len(gone), "saved name(s) removed")
