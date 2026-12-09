"""Open a file in the program the system uses for it (a workbook in the
spreadsheet program, a draft email in the mail program).

    open_file(path) -> True when the system took it

Windows has os.startfile; a Mac has `open`; Linux has `xdg-open`. Nothing
here raises: a computer with no program for the file just returns False."""
import os
import shutil
import subprocess
import sys


def command(path, platform=None, which=shutil.which):
    """The command that opens `path` on a Mac or Linux, or None."""
    platform = platform or sys.platform
    if platform == "darwin":
        return ["open", path]
    for tool in ("xdg-open", "gio"):
        exe = which(tool)
        if exe:
            return [exe, path] if tool == "xdg-open" else [exe, "open", path]
    return None


def open_file(path, platform=None, start=None, run=None):
    platform = platform or sys.platform
    if platform == "win32":
        try:
            (start or os.startfile)(path)                 # noqa: S606
            return True
        except (AttributeError, OSError):
            return False
    if platform == "darwin" and run is None:
        # the Mac App Store copy (App Sandbox) asks Finder through Qt
        # instead of starting the `open` tool itself
        try:
            from . import macstore
            if macstore.in_sandbox():
                from PySide6.QtCore import QUrl
                from PySide6.QtGui import QDesktopServices
                return bool(QDesktopServices.openUrl(
                    QUrl.fromLocalFile(os.path.abspath(path))))
        except Exception:                                 # noqa: BLE001
            pass
    cmd = command(path, platform)
    if not cmd:
        return False
    try:
        (run or subprocess.Popen)(
            cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, start_new_session=True)
        return True
    except OSError:
        return False
