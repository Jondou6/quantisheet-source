"""QuantiSheet launcher (also the entry point for the PyInstaller build).

    quantisheet                 open the desktop app
    quantisheet file.pdf ...    open the desktop app with those files (PDFs,
                                a .zip of PDFs, a saved email, a folder)
    quantisheet <command> ...   command-line tools (quantisheet --help)

Every PDF it opens that still carries job data saved under the program's
old name is converted as it opens (app/oldnames.py).
"""
import multiprocessing
import sys


def _attach_windows_console():
    """The Windows build is a windowed app with no console, so command-line
    output would vanish. Borrow the console of the terminal that ran us."""
    if not (sys.platform.startswith("win") and getattr(sys, "frozen", False)):
        return
    import ctypes
    if ctypes.windll.kernel32.AttachConsole(-1):      # ATTACH_PARENT_PROCESS
        sys.stdout = open("CONOUT$", "w", buffering=1, encoding="utf-8")
        sys.stderr = open("CONOUT$", "w", buffering=1, encoding="utf-8")
        print()                       # start below the shell prompt


def _convert_old_files():
    """Files saved under the old name convert as they open (app/oldnames).
    Never stops the program."""
    try:
        from app import oldnames
        oldnames.install()
    except Exception:                                     # noqa: BLE001
        pass


def _is_link(args):
    """One quantisheet:// link (the browser add-on): the desktop app
    opens it. Nov 25: it went to the command-line tools, which stopped
    with "unknown command", so nothing opened."""
    return len(args) == 1 and args[0].lower().startswith("quantisheet:")


def _is_browser(args):
    """A browser started us for its add-on (app/browserhost.py)."""
    return any(a.lower().startswith("chrome-extension://") for a in args)


def main():
    multiprocessing.freeze_support()
    if _is_browser(sys.argv[1:]):
        from app import browserhost
        return browserhost.main()
    if sys.argv[1:2] == ["mcp"]:
        # an AI assistant started us as its MCP server: stdin/stdout are
        # its pipes, so no console is borrowed (app/mcp_server.py)
        _convert_old_files()
        from app import mcp_server
        return mcp_server.main(sys.argv[2:])
    _convert_old_files()
    args = [a for a in sys.argv[1:] if a != "--new-window"]   # File > New
    # files and folders for the window: one or several PDFs, a zipped
    # set, a saved email, a folder (Nov 28: only one .pdf used to count;
    # anything else stopped in the command-line tools with exit code 2)
    from app import startfiles
    gui = not args or _is_link(args) or startfiles.all_openable(args)
    if gui:
        from app.main import run
        return run(sys.argv)
    _attach_windows_console()
    from app.cli import main as cli_main
    return cli_main(args)


if __name__ == "__main__":
    sys.exit(main())
