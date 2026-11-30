"""Which add-ons the INSTALLED QuantiSheet lets use its direct line: the
browser-host.json the setup put in the program folder, and the file each
browser's registry entry points to.   python tools/diag_hostfile.py"""
import json
import os
import sys


def main():
    app = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs",
                       "QuantiSheet", "browser-host.json")
    try:
        m = json.load(open(app, encoding="utf-8"))
        print("installed file allows:")
        for o in m.get("allowed_origins", []):
            print("   ", o)
    except (OSError, ValueError) as e:
        print("installed file not read:", type(e).__name__)
    try:
        import winreg
        for b in ("Google\\Chrome", "BraveSoftware\\Brave-Browser",
                  "Microsoft\\Edge", "Chromium"):
            k = f"Software\\{b}\\NativeMessagingHosts\\com.quantisheet.open"
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, k) as h:
                    v = winreg.QueryValueEx(h, "")[0]
                print(f"{b}: points to the installed file:",
                      os.path.normcase(v) == os.path.normcase(app))
            except OSError:
                print(f"{b}: not registered")
    except ImportError:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
