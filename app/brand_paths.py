"""QuantiSheet's own folders outside the settings folder (settings.DIR):
%LOCALAPPDATA%\\QuantiSheet (the print helper's log, the Code Library) and
Documents\\QuantiSheet\\Printed (printed PDFs)."""
import os
import sys

NEW = "QuantiSheet"
PRINTED = "Printed"
CODE_LIBRARY = "Code Library"


def printed_folder(documents):
    """<Documents>\\QuantiSheet\\Printed."""
    return os.path.join(documents, NEW, PRINTED)


def mac_app_support():
    """~/Library/Application Support/QuantiSheet (macOS)."""
    return os.path.join(os.path.expanduser("~"), "Library",
                        "Application Support", NEW)


def local_dir():
    """%LOCALAPPDATA%\\QuantiSheet (macOS: ~/Library/Application
    Support/QuantiSheet; other non-Windows: ~/QuantiSheet)."""
    if sys.platform == "darwin" and not os.environ.get("LOCALAPPDATA"):
        return mac_app_support()
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(base, NEW)
