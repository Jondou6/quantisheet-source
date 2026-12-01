"""Where do this PC's test tools run: on the screen Jon is looking at,
or somewhere he can't see? Opens a small window for 3 seconds and says
whether Windows shows it.   python tools/diag_session.py"""
import ctypes
import os
import sys
from ctypes import wintypes


def main():
    k, u = ctypes.windll.kernel32, ctypes.windll.user32
    sid = wintypes.DWORD()
    k.ProcessIdToSessionId(os.getpid(), ctypes.byref(sid))
    print("this tool's session:", sid.value, "| the screen's session:",
          k.WTSGetActiveConsoleSessionId())
    buf = ctypes.create_unicode_buffer(256)
    need = wintypes.DWORD()
    for label, h in (("desktop", u.GetThreadDesktop(k.GetCurrentThreadId())),
                     ("window station", u.GetProcessWindowStation())):
        u.GetUserObjectInformationW(h, 2, buf, 512, ctypes.byref(need))
        print(label + ":", buf.value)
    si = ctypes.create_string_buffer(104)

    class SI(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("r", wintypes.LPWSTR),
                    ("d", wintypes.LPWSTR), ("t", wintypes.LPWSTR),
                    ("x", wintypes.DWORD), ("y", wintypes.DWORD),
                    ("xs", wintypes.DWORD), ("ys", wintypes.DWORD),
                    ("xc", wintypes.DWORD), ("yc", wintypes.DWORD),
                    ("fa", wintypes.DWORD), ("flags", wintypes.DWORD),
                    ("show", wintypes.WORD), ("r2", wintypes.WORD),
                    ("r3", ctypes.c_void_p), ("i", wintypes.HANDLE),
                    ("o", wintypes.HANDLE), ("e", wintypes.HANDLE)]
    s = SI()
    k.GetStartupInfoW(ctypes.byref(s))
    print("started with: flags", hex(s.flags), "show", s.show,
          "(flag 0x1 with show 0 means: start hidden)")
    del si
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QLabel
    app = QApplication([])
    w = QLabel("QuantiSheet test (closes in 3 s)")
    w.resize(300, 80)
    w.show()
    h = int(w.winId())

    def look(tag):
        r = wintypes.RECT()
        u.GetWindowRect(h, ctypes.byref(r))
        print(tag, "visible:", bool(u.IsWindowVisible(h)), "at",
              (r.left, r.top, r.right, r.bottom))
    QTimer.singleShot(500, lambda: look("after show():"))
    QTimer.singleShot(700, lambda: u.ShowWindow(h, 1))
    QTimer.singleShot(1200, lambda: look("after ShowWindow(normal):"))
    QTimer.singleShot(3000, app.quit)
    app.exec()
    return 0


if __name__ == "__main__":
    sys.exit(main())
