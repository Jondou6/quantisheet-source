"""Second drop test (Nov 28). Jon's Outlook hands an attachment over
the way a browser does: no file yet, only a promise to download one
once the drop has happened ("delayed" file list, asked for through
Windows' asynchronous drop steps). Qt never asks that way, so the drag
did nothing. This window asks the way Windows Explorer does and prints
what comes back - kinds and sizes, never a name or content. The file is
copied to a temporary folder and removed again.

    python tools/diag_dropprobe2.py [seconds, default 600] [check]
"""
import os
import shutil
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def main(argv):
    wait = int(argv[1]) if len(argv) > 1 and argv[1].isdigit() else 600
    check = "check" in argv
    os.environ["QT_QPA_PLATFORM"] = "windows"
    import pythoncom
    import win32con
    from win32com.shell import shell
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtWidgets import QApplication, QLabel
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    seen = {"enter": 0, "done": False}
    tmp = tempfile.mkdtemp(prefix="qs-dropprobe-")
    HDROP = (win32con.CF_HDROP, None, pythoncom.DVASPECT_CONTENT, -1,
             pythoncom.TYMED_HGLOBAL)

    w = QLabel("QuantiSheet test window 2\n\nDrag the PDF attachment from "
               "Outlook and drop it HERE.\n\n(Nothing opens. It closes by "
               "itself.)")
    w.setWindowTitle("QuantiSheet drop test 2")
    w.setAlignment(Qt.AlignCenter)
    w.setStyleSheet("QLabel { background: #0e6a60; color: white; "
                    "font: 600 15pt 'Segoe UI'; padding: 24px; }")
    w.setWindowFlag(Qt.WindowStaysOnTopHint, True)
    w.resize(560, 320)

    def finish():
        seen["done"] = True
        w.setText("Got it. Thank you - closing.")
        QTimer.singleShot(1200, app.quit)

    def fetch(data, op):
        t = time.time()
        try:
            stg = data.GetData(HDROP)
            files = shell.DragQueryFile(stg.data_handle, -1)
            print("file list came after", round(time.time() - t, 1),
                  "s:", files, "file(s)")
            for i in range(files):
                p = shell.DragQueryFile(stg.data_handle, i)
                ext = os.path.splitext(p)[1].lower()
                there = os.path.isfile(p)
                head = b""
                if there:
                    with open(p, "rb") as f:
                        head = f.read(5)
                    shutil.copy(p, os.path.join(tmp, f"got{i}{ext}"))
                print("   ending:", ext, "| there:", there, "| size:",
                      os.path.getsize(p) if there else "-", "| starts:",
                      head, "| in Temp:", "\\temp\\" in p.lower())
            ok = 0
        except Exception as e:                            # noqa: BLE001
            print("asking for the file list failed after",
                  round(time.time() - t, 1), "s:", type(e).__name__, e)
            ok = -2147467259                              # E_FAIL
        if op is not None:
            try:
                op.EndOperation(ok, None, 1)
                print("told the sender it is finished")
            except Exception as e:                        # noqa: BLE001
                print("EndOperation failed:", type(e).__name__, e)
        sys.stdout.flush()
        finish()

    class Target:
        _com_interfaces_ = [pythoncom.IID_IDropTarget]
        _public_methods_ = ["DragEnter", "DragOver", "DragLeave", "Drop"]

        def DragEnter(self, data, keys, pt, effect):
            if not seen["enter"]:
                kinds = []
                try:
                    for fe in data.EnumFormatEtc(pythoncom.DATADIR_GET):
                        kinds.append((fe[0], fe[4]))
                except Exception as e:                    # noqa: BLE001
                    kinds.append(("enum failed", type(e).__name__))
                print("drag entered; kinds (number, how):", kinds,
                      "| file list offered:",
                      any(k[0] == win32con.CF_HDROP for k in kinds))
                sys.stdout.flush()
            seen["enter"] += 1
            return 1                                      # copy

        def DragOver(self, keys, pt, effect):
            return 1

        def DragLeave(self):
            return None

        def Drop(self, data, keys, pt, effect):
            print("dropped.")
            op = None
            try:
                op = data.QueryInterface(shell.IID_IAsyncOperation)
                print("sender works in steps (asynchronous):",
                      bool(op.GetAsyncMode()))
                op.StartOperation(None)
                print("step started")
            except Exception as e:                        # noqa: BLE001
                print("no asynchronous steps:", type(e).__name__, e)
                op = None
            sys.stdout.flush()
            # ask once the sender's own drag has finished
            QTimer.singleShot(150, lambda: fetch(data, op))
            return 1

    w.show()
    hwnd = int(w.winId())
    pythoncom.OleInitialize()
    from win32com.server.util import wrap
    target = wrap(Target(), pythoncom.IID_IDropTarget)
    try:
        pythoncom.RevokeDragDrop(hwnd)
    except pythoncom.com_error:
        pass
    pythoncom.RegisterDragDrop(hwnd, target)
    print("test window ready; taking drops the way Explorer does")
    sys.stdout.flush()
    w.raise_()

    def timeup():
        seen["timeup"] = True
        app.quit()
    QTimer.singleShot((3 if check else wait) * 1000, timeup)
    app.exec()
    try:
        pythoncom.RevokeDragDrop(hwnd)
    except pythoncom.com_error:
        pass
    if not seen["enter"]:
        print("nothing was dragged over the window")
    saved = [os.path.getsize(os.path.join(tmp, x)) for x in os.listdir(tmp)]
    print("copies made (sizes):", saved)
    shutil.rmtree(tmp, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
