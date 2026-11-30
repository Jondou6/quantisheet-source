"""A real mouse drag of a page thumbnail in Organize Pages (Nov 30: the
drag reordered nothing). Opens a window on screen with a made-up 5-page
PDF, drags page 4 onto page 1 with the mouse, and says whether the order
changed. Moves the mouse for about two seconds, so it only runs when the
PC is unlocked and nobody has touched it for two minutes ("now" skips
the wait). Puts the pointer back and closes its window.

    python tools/diag_pagedrag_real.py [now]
"""
import ctypes
import os
import sys
import tempfile
import time
from ctypes import wintypes

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
user = ctypes.windll.user32
kernel = ctypes.windll.kernel32


class LASTINPUT(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


def idle():
    li = LASTINPUT(ctypes.sizeof(LASTINPUT), 0)
    user.GetLastInputInfo(ctypes.byref(li))
    return (kernel.GetTickCount() - li.dwTime) / 1000.0


def unlocked():
    d = user.OpenInputDesktop(0, False, 0x0001)
    buf = ctypes.create_unicode_buffer(64)
    user.GetUserObjectInformationW(d, 2, buf, 128, None)
    return buf.value == "Default", buf.value


def main(argv):
    ok, name = unlocked()
    if not ok:
        print("the screen is locked or showing a screen saver (" +
              (name or "none") + "); nothing done")
        return 2
    if "now" not in argv[1:] and idle() < 120:
        print("someone used the PC", int(idle()), "s ago; nothing done")
        return 2
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:                                     # noqa: BLE001
        pass
    os.environ["QT_QPA_PLATFORM"] = "windows"
    import fitz
    from PySide6.QtCore import QTimer, Qt
    from PySide6.QtWidgets import QApplication
    from app.organize import OrganizeDialog
    app = QApplication([])
    path = os.path.join(tempfile.mkdtemp(prefix="qs-pagedrag-"), "p.pdf")
    d = fitz.open()
    for i in range(5):
        d.new_page().insert_text((72, 72), f"PAGE {i + 1}", fontsize=40)
    d.save(path)
    doc = fitz.open(path)
    dlg = OrganizeDialog(doc)
    dlg.setWindowFlag(Qt.WindowStaysOnTopHint, True)
    dlg.resize(1100, 600)
    dlg.show()
    dlg.raise_()
    pos = wintypes.POINT()
    user.GetCursorPos(ctypes.byref(pos))
    # a separate little process lets go of the button after 30 s whatever
    # happens here - even if this window freezes and `finally` never runs
    # (Nov 30, Chief of Staff). A stray "button up" is harmless.
    import subprocess
    watchdog = subprocess.Popen(
        [sys.executable, "-c",
         "import time, ctypes; time.sleep(30); "
         "ctypes.windll.user32.mouse_event(4, 0, 0, 0, 0)"],
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    result = {}

    def screen_pt(row, frac):
        r = dlg.list.visualItemRect(dlg.list.item(row))
        p = dlg.list.viewport().mapToGlobal(
            r.topLeft() + type(r.topLeft())(int(r.width() * frac),
                                            r.height() // 2))
        ratio = dlg.list.devicePixelRatioF()
        return int(p.x() * ratio), int(p.y() * ratio)

    def go():
        a, b = screen_pt(3, 0.5), screen_pt(0, 0.15)
        dlg.list.clearSelection()
        user.SetCursorPos(*a)
        time.sleep(0.3)
        app.processEvents()

        def step(k=[0]):
            k[0] += 1
            n = k[0]
            if n == 1:
                user.mouse_event(0x0002, 0, 0, 0, 0)          # down
            elif n <= 31:
                t = (n - 1) / 30
                user.SetCursorPos(int(a[0] + (b[0] - a[0]) * t),
                                  int(a[1] + (b[1] - a[1]) * t))
                user.mouse_event(0x0001, 0, 0, 0, 0)
            elif n == 36:
                user.mouse_event(0x0004, 0, 0, 0, 0)          # up
            elif n == 50:
                result["plan"] = [s for s, _r in dlg.plan()]
                app.quit()
                return
            QTimer.singleShot(30, step)
        step()
    QTimer.singleShot(1200, go)
    QTimer.singleShot(20000, app.quit)
    try:
        app.exec()
    finally:
        # never leave the button held (Nov 30: a run froze half-way and
        # left the left button down until Chief let it go)
        user.mouse_event(0x0004, 0, 0, 0, 0)
        user.SetCursorPos(pos.x, pos.y)
        dlg.close()
        try:
            watchdog.kill()             # finished normally: not needed
        except OSError:
            pass
    plan = result.get("plan")
    print("page order after the drag:", plan)
    good = plan == [3, 0, 1, 2, 4]
    print("RESULT:", "dragging page 4 onto page 1 moved it first" if good
          else "NOT WORKING")
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
