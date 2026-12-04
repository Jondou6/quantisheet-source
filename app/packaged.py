"""Running as the Microsoft Store (MSIX) package (0.13.12, the Store
route)?

    is_packaged()      True inside an MSIX package
    old_install()      the uninstaller of a setup.exe / MSI copy also on
                       this PC (two copies side by side), or None
                       (never removed from here - Dec 4)
    open_startup_settings()
                       Settings > Apps > Startup (the Store version's
                       print helper is a startup task the person turns on
                       there - a packaged app's Run-key entry is
                       virtualized and never runs at sign-in)

Nothing here changes anything unless the program runs packaged."""
import os
import sys

APPMODEL_ERROR_NO_PACKAGE = 15700
_CACHE = []


def is_packaged():
    if _CACHE:
        return _CACHE[0]
    out = False
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes
            n = wintypes.UINT(0)
            rc = ctypes.windll.kernel32.GetCurrentPackageFullName(
                ctypes.byref(n), None)
            out = rc != APPMODEL_ERROR_NO_PACKAGE
        except (AttributeError, OSError):
            out = False
    _CACHE.append(out)
    return out


def old_install():
    """The uninstaller of a standalone (setup / MSI) install, if there is
    one besides this packaged copy."""
    from . import branding
    exe = branding.installed_exe()
    folder = os.path.dirname(exe)
    if not os.path.isfile(exe):
        return None
    for name in ("unins000.exe", "unins001.exe"):
        p = os.path.join(folder, name)
        if os.path.isfile(p):
            return p
    return None


# Dec 4 (Jon): the Store copy no longer offers to remove the setup copy.
# It asked "Remove it now?" and Yes ran that copy's uninstaller, which
# then asked about deleting QuantiSheet's data - the data this Store copy
# uses. Two quick Yes clicks emptied a data folder. An old copy is left
# alone; a person removes it in Windows Settings if they want to.


def open_startup_settings():
    try:
        os.startfile("ms-settings:startupapps")        # noqa: S606
        return True
    except (AttributeError, OSError):
        return False
