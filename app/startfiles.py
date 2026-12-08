"""Which command-line arguments are files for the window to open (Nov
28, from the Chief of Staff's testing of 1.1.48: `QuantiSheet.exe a.pdf
b.pdf`, or one .zip, .eml, .msg or folder, went to the command-line
tools, which stopped with exit code 2 and nothing opened).

Kept free of heavy imports: the launcher asks this before anything else
is loaded.
"""
import os

ENDINGS = (".pdf", ".qstools", ".btx", ".zip", ".eml", ".msg")


def openable(arg):
    """An existing PDF, tool set, zipped set, saved email - or a folder."""
    try:
        a = str(arg)
        if not a or not os.path.exists(a):
            return False
        return os.path.isdir(a) or a.lower().endswith(ENDINGS)
    except (OSError, ValueError):
        return False


def all_openable(args):
    """True when there is at least one argument and every one is a file
    or folder for the window (so a command's own words never match)."""
    args = list(args)
    return bool(args) and all(openable(a) for a in args)


def pick(args):
    """The openable ones, in order, each once."""
    out = []
    for a in args:
        if openable(a) and a not in out:
            out.append(a)
    return out
