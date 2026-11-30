"""A file a browser-built program promises to download once it is
dropped (Jon, Nov 28: "pdf wont drag in quantisheet from outlook").

His Outlook is built on a browser. Dragging an attachment out of it does
not hand over a file, or even a name: it offers a list of files that it
only fills in after the drop, and only for a program that takes the drop
in Windows' "asynchronous" steps, the way Explorer does. Qt never asks
that way, so the window saw an empty drag and refused it.

This puts a thin layer in front of Qt's own handling of drops on the
main window:

  * a drag that is such a promise (a file list that can't be had yet,
    from a sender that works in those steps) is taken here: after the
    drop the sender is asked for the files, the PDFs and .zip files
    among them are copied into Downloads\\QuantiSheet, and the window
    opens them;
  * every other drag goes to Qt exactly as before.

Only PDFs and .zip files are copied (a PDF must start with %PDF). The
sender's own temporary file is left alone. Windows only; without
pywin32, or if anything here fails to set up, drops work as they did.
"""
import logging
import os
import shutil

log = logging.getLogger(__name__)

COPY = 1
PROP = "OleDropTargetInterface"       # where Windows keeps a window's
MAX_FILES = 20
EML_TEMP = "qs-email-"                # our own temporary folders' prefix


def _taken(path):
    return str(path).lower().endswith((".pdf", ".zip", ".eml", ".msg"))


def keep(paths, folder, copy=shutil.copyfile):
    """Copy the PDFs and .zip files among `paths` into `folder` under
    free names; the copies' paths. What isn't one, or isn't what its
    name says, is left out."""
    from . import outlookdrop
    out = []
    for p in list(paths)[:200]:
        if not _taken(p) or len(out) >= MAX_FILES:
            continue
        try:
            if not os.path.isfile(p) or \
                    os.path.getsize(p) > outlookdrop.MAX_BYTES:
                continue
            if str(p).lower().endswith((".eml", ".msg")):
                # a whole email: a private copy for the window to read
                # the PDFs out of (app/emldrop.py); the window removes
                # the copy straight after - the email is not kept
                import tempfile
                mine = os.path.join(tempfile.mkdtemp(prefix=EML_TEMP),
                                    "email" + str(p).lower()[-4:])
                copy(p, mine)
                out.append(mine)
                continue
            os.makedirs(folder, exist_ok=True)
            dest = outlookdrop._free_path(
                folder, outlookdrop._file_name(os.path.basename(p)))
            copy(p, dest)
            if outlookdrop._saved_pdf(dest):
                out.append(dest)
        except OSError:
            log.info("a dropped file was not copied", exc_info=True)
    return out


class Target:
    """The drop handling registered for the window. `inner` is Qt's own;
    `api` supplies the Windows calls (so tests can stand in for them);
    `later(fn)` runs fn once the sender's drag is over; `opened(paths)`
    and `said(text)` are the window's."""
    _com_interfaces_ = None            # set in install(): needs pywin32
    _public_methods_ = ["DragEnter", "DragOver", "DragLeave", "Drop"]

    def __init__(self, inner, api, later, opened, said, folder):
        self.inner, self.api = inner, api
        self.later, self.opened, self.said = later, opened, said
        self.folder = folder
        self.mine = False

    def _is_promise(self, data):
        try:
            return bool(self.api.is_promise(data))
        except Exception:                                 # noqa: BLE001
            return False

    def DragEnter(self, data, keys, pt, effect):          # noqa: N802
        self.mine = self._is_promise(data)
        if self.mine:
            return COPY
        return self.inner.DragEnter(data, keys, pt, effect)

    def DragOver(self, keys, pt, effect):                 # noqa: N802
        if self.mine:
            return COPY
        return self.inner.DragOver(keys, pt, effect)

    def DragLeave(self):                                  # noqa: N802
        if self.mine:
            self.mine = False
            return None
        return self.inner.DragLeave()

    def Drop(self, data, keys, pt, effect):               # noqa: N802
        if not self.mine:
            return self.inner.Drop(data, keys, pt, effect)
        self.mine = False
        try:
            op = self.api.start(data)
        except Exception:                                 # noqa: BLE001
            log.info("late drop: the sender would not start", exc_info=True)
            self.said("That didn't come across. Save the attachment from "
                      "the email, then open it here.")
            return 0
        self.said("Getting the file from the email...")
        self.later(lambda: self._fetch(data, op))
        return COPY

    def _fetch(self, data, op):
        got, ok = [], False
        try:
            paths = self.api.files(data)
            ok = True
            got = keep(paths, self.folder())
            log.info("late drop: %d file(s) offered, %d kept", len(paths),
                     len(got))
        except Exception:                                 # noqa: BLE001
            log.info("late drop: the files did not come", exc_info=True)
        try:
            self.api.end(op, ok)
        except Exception:                                 # noqa: BLE001
            log.debug("late drop: end", exc_info=True)
        if got:
            self.opened(got)
        else:
            self.said("No PDF came across from that drag. Save the "
                      "attachment from the email, then open it here.")


class WinApi:
    """The Windows side, through pywin32."""

    def __init__(self):
        import pythoncom
        import win32con
        from win32com.shell import shell
        self.com, self.shell = pythoncom, shell
        self.hdrop = (win32con.CF_HDROP, None, pythoncom.DVASPECT_CONTENT,
                      -1, pythoncom.TYMED_HGLOBAL)

    def is_promise(self, data):
        """A file list is offered but can't be had yet."""
        try:
            data.QueryGetData(self.hdrop)
        except self.com.com_error:
            return False
        try:
            data.GetData(self.hdrop)
        except self.com.com_error:
            return True                 # promised, not there yet
        return False                    # really there: Qt opens it

    def start(self, data):
        """Tell the sender the drop is being taken in steps; None when
        it doesn't work that way (then it is simply asked afterwards)."""
        try:
            op = data.QueryInterface(self.shell.IID_IAsyncOperation)
        except self.com.com_error:
            return None
        try:
            if not op.GetAsyncMode():
                return None
        except self.com.com_error:
            pass
        op.StartOperation(None)
        return op

    def files(self, data):
        stg = data.GetData(self.hdrop)
        n = self.shell.DragQueryFile(stg.data_handle, -1)
        return [self.shell.DragQueryFile(stg.data_handle, i)
                for i in range(min(n, 200))]

    def end(self, op, ok):
        if op is not None:
            op.EndOperation(0 if ok else -2147467259, None, COPY)


_installed = {}                        # hwnd -> (our COM object, Target)


def install(window, opened, said):
    """Put the layer in front of Qt's drop handling for `window`. True
    when it is in place. Safe to call again (after the window is shown
    again); does nothing where it can't work."""
    import sys
    if not sys.platform.startswith("win"):
        return False
    try:
        import ctypes
        import pythoncom
        from PySide6.QtCore import QTimer
        from . import browserhost
        hwnd = int(window.winId())
        user = ctypes.windll.user32
        user.GetPropW.restype = ctypes.c_void_p
        user.GetPropW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
        ptr = user.GetPropW(hwnd, PROP)
        if not ptr:
            return False                # Qt takes no drops here (yet)
        had = _installed.get(hwnd)
        if had and had[2] == ptr:
            return True                 # ours is still the one in place
        inner = pythoncom.ObjectFromAddress(ptr, pythoncom.IID_IDropTarget)
        Target._com_interfaces_ = [pythoncom.IID_IDropTarget]
        target = Target(inner, WinApi(),
                        lambda fn: QTimer.singleShot(150, fn),
                        opened, said, browserhost.folder)
        from win32com.server.util import wrap
        obj = wrap(target, pythoncom.IID_IDropTarget)
        pythoncom.RevokeDragDrop(hwnd)
        try:
            pythoncom.RegisterDragDrop(hwnd, obj)
        except pythoncom.com_error:
            pythoncom.RegisterDragDrop(hwnd, inner)       # as it was
            raise
        _installed[hwnd] = (obj, target, user.GetPropW(hwnd, PROP))
        log.info("late drops: ready")
        return True
    except Exception:                                     # noqa: BLE001
        log.info("late drops not set up; drops work as before",
                 exc_info=True)
        return False
