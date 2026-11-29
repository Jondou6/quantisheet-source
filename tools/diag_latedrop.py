"""Check app/latedrop.py on this PC with real Windows drops but no
mouse and nobody's email: a small window that takes drops the Qt way,
the layer put in front of it, and two made-up drags played into it -

  A. an ordinary file drag (must still reach Qt, as before);
  B. a "promise" drag like the one Jon's Outlook makes: a file list
     that can't be had until the drop has happened and the sender has
     been asked in asynchronous steps.

    python tools/diag_latedrop.py
"""
import os
import shutil
import struct
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


def main():
    os.environ["QT_QPA_PLATFORM"] = "windows"
    sys.stdout.reconfigure(line_buffering=True)
    from win32com.server.exception import COMException
    import ctypes
    import pythoncom
    import win32con
    from win32com.shell import shell
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QLabel
    from app import latedrop
    app = QApplication([])
    tmp = tempfile.mkdtemp(prefix="qs-latedrop-")
    src = os.path.join(tmp, "Made-up promise.pdf")
    with open(src, "wb") as f:
        f.write(PDF)
    dl = os.path.join(tmp, "dl")
    qt_saw = {"enter": 0, "drop": []}
    opened, said = [], []

    class W(QLabel):
        def dragEnterEvent(self, ev):
            qt_saw["enter"] += 1
            if ev.mimeData().hasUrls():
                ev.acceptProposedAction()

        def dragMoveEvent(self, ev):
            ev.acceptProposedAction()

        def dropEvent(self, ev):
            qt_saw["drop"] += [u.toLocalFile() for u in ev.mimeData().urls()]
            ev.acceptProposedAction()

    w = W("QuantiSheet self-test (closes by itself)")
    w.setAcceptDrops(True)
    w.resize(360, 120)
    w.show()
    app.processEvents()
    from app import browserhost
    browserhost.folder = lambda: dl
    ok = latedrop.install(w, opened.extend, said.append)
    print("layer in place:", ok, "| again:",
          latedrop.install(w, opened.extend, said.append))
    hwnd = int(w.winId())
    user = ctypes.windll.user32
    user.GetPropW.restype = ctypes.c_void_p
    user.GetPropW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
    tgt = pythoncom.ObjectFromAddress(user.GetPropW(hwnd, latedrop.PROP),
                                      pythoncom.IID_IDropTarget)
    g = w.frameGeometry().center()
    pt = (g.x(), g.y())
    HDROP = win32con.CF_HDROP

    def hdrop(path):
        raw = (path + "\0\0").encode("utf-16-le")
        return struct.pack("<IiiII", 20, 0, 0, 0, 1) + raw

    class Data:
        _com_interfaces_ = [pythoncom.IID_IDataObject,
                            shell.IID_IAsyncOperation]
        _public_methods_ = ["GetData", "GetDataHere", "QueryGetData",
                            "GetCanonicalFormatEtc", "SetData",
                            "EnumFormatEtc", "DAdvise", "DUnadvise",
                            "EnumDAdvise", "SetAsyncMode", "GetAsyncMode",
                            "StartOperation", "InOperation",
                            "EndOperation"]

        def __init__(self, promise):
            self.promise = promise
            self.started = False
            self.ended = None
            self.asked = 0

        def QueryGetData(self, fe):                       # noqa: N802
            if fe[0] != HDROP:
                raise COMException(hresult=-2147221404)
            return None

        def GetData(self, fe):                            # noqa: N802
            self.asked += 1
            if fe[0] != HDROP or (self.promise and not self.started):
                raise COMException(hresult=-2147221404)
            stg = pythoncom.STGMEDIUM()
            stg.set(pythoncom.TYMED_HGLOBAL, hdrop(src))
            return stg

        def EnumFormatEtc(self, direction):               # noqa: N802
            from win32com.server.util import NewEnum
            return NewEnum([(HDROP, None, pythoncom.DVASPECT_CONTENT, -1,
                             pythoncom.TYMED_HGLOBAL)],
                           iid=pythoncom.IID_IEnumFORMATETC)

        def GetAsyncMode(self):                           # noqa: N802
            return self.promise

        def SetAsyncMode(self, v):                        # noqa: N802
            return None

        def StartOperation(self, bc):                     # noqa: N802
            self.started = True

        def InOperation(self):                            # noqa: N802
            return self.started

        def EndOperation(self, hr, bc, effects):          # noqa: N802
            self.ended = (hr, effects)

        def _no(self, *a):
            raise COMException(hresult=-2147467263)
        GetDataHere = GetCanonicalFormatEtc = SetData = _no
        DAdvise = DUnadvise = EnumDAdvise = _no

    def wrap(d):
        from win32com.server.util import wrap as com_wrap
        return com_wrap(d, pythoncom.IID_IDataObject)

    def play():
        try:
            # A: a real file drag, as Explorer makes it
            pidl = shell.SHParseDisplayName(src, 0)[0]
            folder = shell.SHGetDesktopFolder().BindToObject(
                pidl[:-1], None, shell.IID_IShellFolder)
            a = folder.GetUIObjectOf(0, [pidl[-1:]],
                                     pythoncom.IID_IDataObject, 0)[1]
            e = tgt.DragEnter(a, 1, pt, 1)
            tgt.DragOver(1, pt, 1)
            d = tgt.Drop(a, 0, pt, 1)
            print("A ordinary drag: enter gave", e, "| drop gave", d,
                  "| Qt saw enter", qt_saw["enter"], "and dropped",
                  [os.path.basename(p) for p in qt_saw["drop"]],
                  "| layer took it:", bool(opened))
            b = Data(True)
            e = tgt.DragEnter(wrap(b), 1, pt, 1)
            o = tgt.DragOver(1, pt, 1)
            before = qt_saw["enter"]
            d = tgt.Drop(wrap(b), 0, pt, 1)
            print("B promise drag: enter gave", e, "over", o, "| drop gave",
                  d, "| Qt was asked:", qt_saw["enter"] != before
                  or qt_saw["enter"] > 1, "| started:", b.started)
            QTimer.singleShot(900, lambda: done(b))
        except Exception as ex:                           # noqa: BLE001
            import traceback
            traceback.print_exc()
            print("FAILED:", type(ex).__name__, ex)
            app.quit()

    def done(b):
        print("B afterwards: sender told finished:", b.ended,
              "| opened:", [os.path.basename(p) for p in opened],
              "| copy is the PDF:",
              bool(opened) and open(opened[0], "rb").read() == PDF,
              "| said:", said)
        a_ok = [os.path.basename(p) for p in qt_saw["drop"]] == \
            ["Made-up promise.pdf"]
        b_ok = bool(opened) and b.ended == (0, 1)
        print("RESULT:", "both work" if a_ok and b_ok else
              f"ordinary {'ok' if a_ok else 'BROKEN'}, "
              f"promise {'ok' if b_ok else 'BROKEN'}")
        app.quit()

    QTimer.singleShot(400, play)
    QTimer.singleShot(15000, app.quit)
    app.exec()
    shutil.rmtree(tmp, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
