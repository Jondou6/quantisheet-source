"""What Windows UI Automation sees inside QuantiSheet's dialogs.

Chief, Dec 18: screen readers and UIA tools saw only the title bar of
Count's "What are you counting?" box and the first-run card. This opens
those boxes under each of the app's application-wide hooks in turn and
has a separate PowerShell process (the .NET UIAutomationClient, as a
screen reader would) list what it finds inside each one.

    python tools/uia_dialog_probe.py            # every variant
    python tools/uia_dialog_probe.py fit        # one variant

Windows only. Prints one block per variant: the controls UIA found.
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

PS = r"""
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
$A = [System.Windows.Automation.AutomationElement]
$T = [System.Windows.Automation.TreeScope]
$C = [System.Windows.Automation.Condition]
$P = [System.Windows.Automation.AutomationElement]::ProcessIdProperty
$cond = New-Object System.Windows.Automation.PropertyCondition($P, [int]$env:QS_PID)
$wins = $A::RootElement.FindAll($T::Children, $cond)
foreach ($w in $wins) {
  "TOP|{0}|{1}" -f $w.Current.ControlType.ProgrammaticName, $w.Current.Name
  if ($w.Current.Name -ne $env:QS_TITLE) {
    # the dialog may sit under the main window (owned window)
    $sub = $w.FindAll($T::Children, $C::TrueCondition)
    $hit = $null
    foreach ($s in $sub) {
      if ($s.Current.Name -eq $env:QS_TITLE -and
          $s.Current.ControlType.ProgrammaticName -eq 'ControlType.Window') { $hit = $s }
    }
    if ($hit -eq $null) { continue }
    $w = $hit
  }
  $all = $w.FindAll($T::Descendants, $C::TrueCondition)
  foreach ($e in $all) {
    "{0}|{1}" -f $e.Current.ControlType.ProgrammaticName.Replace('ControlType.', ''), $e.Current.Name
  }
  exit 0
}
"NOWINDOW"
"""

IMPORTANT = ("Edit", "Button")

# Press a button through UIA's Invoke, the way chief's tool (and some
# switch-access / voice tools) press it. Runs in its own process because
# Invoke only returns once the button's click handler does.
PS_INVOKE = r"""
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
$A = [System.Windows.Automation.AutomationElement]
$T = [System.Windows.Automation.TreeScope]
$P = [System.Windows.Automation.AutomationElement]::ProcessIdProperty
$N = [System.Windows.Automation.AutomationElement]::NameProperty
$c1 = New-Object System.Windows.Automation.PropertyCondition($P, [int]$env:QS_PID)
$c2 = New-Object System.Windows.Automation.PropertyCondition($N, $env:QS_BUTTON)
$win = $A::RootElement.FindFirst($T::Children, $c1)
$b = $win.FindFirst($T::Descendants, $c2)
$ip = $b.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern)
$ip.Invoke()
"INVOKED"
"""


def _inspect(title):
    env = dict(os.environ, QS_PID=str(os.getpid()), QS_TITLE=title)
    r = subprocess.run(["powershell", "-NoProfile", "-Command", PS],
                       env=env, capture_output=True, text=True, timeout=60)
    return [ln.strip() for ln in r.stdout.splitlines() if ln.strip()]


def invoke_probe(deferred, how="exec", press=True, fixed=False):
    """The real path: Count's question opened by a button that UIA pressed.
    deferred=False opens it inside the click (as set_tool did);
    deferred=True opens it a moment after the click returns."""
    from PySide6.QtCore import QTimer, QThread, Signal, Qt
    from PySide6.QtWidgets import (QApplication, QInputDialog, QMainWindow,
                                   QToolButton)
    app = QApplication.instance() or QApplication(sys.argv)
    win = QMainWindow()
    win.setWindowTitle("Probe main")
    win.setAttribute(Qt.WA_ShowWithoutActivating)
    # a tool button, like the ribbon's: Qt presses those synchronously
    # for UIA (a push button's press is an animated click, which waits)
    b = QToolButton()
    b.setText("Start counting")
    win.setCentralWidget(b)
    win.resize(400, 200)
    win.show()

    def ask():
        if how == "exec":                       # as set_tool does
            QInputDialog.getText(win, "Count",
                                 "What are you counting? (e.g. Outlets, "
                                 "Doors)")
            return
        dlg = QInputDialog(win)
        dlg.setWindowTitle("Count")
        dlg.setLabelText("What are you counting? (e.g. Outlets, Doors)")
        if how == "open":
            dlg.open()
        elif how == "exec-window":
            dlg.setWindowModality(Qt.WindowModal)
            dlg.exec()
        elif how == "show":
            dlg.show()

    if fixed:                     # the app's way (a11y.run_command)
        from app import a11y

        def press_():
            put_off = a11y.run_command(ask)
            print("    run_command put it off:", put_off)
        b.clicked.connect(press_)
    elif deferred:
        b.clicked.connect(lambda: QTimer.singleShot(0, ask))
    else:
        b.clicked.connect(ask)

    def close_dialog():
        for w in QApplication.topLevelWidgets():
            if isinstance(w, QInputDialog) and w.isVisible():
                w.reject()
        QTimer.singleShot(1500, app.quit)

    class Worker(QThread):
        done = Signal(list)

        def run(self):
            env = dict(os.environ, QS_PID=str(os.getpid()),
                       QS_BUTTON="Start counting")
            inv = None
            if press:
                inv = subprocess.Popen(["powershell", "-NoProfile",
                                        "-Command", PS_INVOKE], env=env)
            self.msleep(4000)
            lines = _inspect("Count")
            self.done.emit(lines)
            if inv is not None:
                inv.wait(timeout=60)

    name = ("invoke-fixed" if fixed else "invoke-deferred" if deferred
            else "invoke") if press else "timer"
    name += f" ({how})"
    if not press:
        QTimer.singleShot(1500, ask)

    def got(lines):
        print(f"--- {name} ---")
        for ln in lines:
            print("   ", ln)
        ok = any(ln.startswith("Edit|") for ln in lines) and \
            any(ln.startswith("Button|OK") for ln in lines)
        print("    =>", "OK: text box and buttons seen" if ok
              else "BROKEN: only the frame")
        sys.stdout.flush()
        close_dialog()

    w = Worker()
    w.done.connect(got)
    QTimer.singleShot(500, w.start)
    QTimer.singleShot(60000, app.quit)
    app.exec()


def main(only=None):
    from PySide6.QtCore import QTimer, QThread, Signal, Qt
    from PySide6.QtWidgets import QApplication, QInputDialog, QMainWindow

    app = QApplication.instance() or QApplication(sys.argv)
    win = QMainWindow()
    win.setWindowTitle("Probe main")
    win.resize(500, 300)
    # never take focus from whatever the person is doing
    win.setAttribute(Qt.WA_ShowWithoutActivating)
    win.show()

    variants = []

    def plain():
        pass

    def fit():
        from app import dialog_fit
        dialog_fit.install(app)

    def a11y():
        from app import a11y as a
        a.install(app)

    def theme():
        from app import theme as t
        t.apply(app)
        t.follow_system(app)

    variants = [("plain", plain), ("a11y", a11y), ("theme", theme),
                ("fit", fit)]
    if only:
        variants = [v for v in variants if v[0] in only]

    results = {}

    class Worker(QThread):
        done = Signal(str, list)

        def __init__(self, name, title):
            super().__init__()
            self.name, self.title = name, title

        def run(self):
            self.msleep(1500)
            self.done.emit(self.name, _inspect(self.title))

    state = {"i": 0, "dlg": None, "w": None}

    def next_variant():
        if state["i"] >= len(variants):
            app.quit()
            return
        name, setup = variants[state["i"]]
        state["i"] += 1
        setup()                      # hooks stay on, like in the app
        dlg = QInputDialog(win)
        dlg.setWindowTitle("Count")
        dlg.setLabelText("What are you counting? (e.g. Outlets, Doors)")
        dlg.setAttribute(Qt.WA_ShowWithoutActivating)
        dlg.open()
        state["dlg"] = dlg
        w = Worker(name, "Count")

        def got(n, lines):
            results[n] = lines
            print(f"--- {n} ---")
            for ln in lines:
                print("   ", ln)
            ok = any(ln.startswith("Edit|") for ln in lines) and \
                any(ln.startswith("Button|") for ln in lines)
            print("    =>", "OK: text box and buttons seen" if ok
                  else "BROKEN: only the frame")
            sys.stdout.flush()
            dlg.reject()
            dlg.deleteLater()
            QTimer.singleShot(300, next_variant)

        w.done.connect(got)
        state["w"] = w
        w.start()

    QTimer.singleShot(500, next_variant)
    app.exec()
    return results


if __name__ == "__main__":
    args = set(sys.argv[1:])
    how = next((a.split("=", 1)[1] for a in args if a.startswith("how=")),
               "exec")
    if "invoke" in args:
        invoke_probe(False, how)
    elif "invoke-deferred" in args:
        invoke_probe(True, how)
    elif "invoke-fixed" in args:
        invoke_probe(False, how, fixed=True)
    elif "timer" in args:
        invoke_probe(False, how, press=False)
    else:
        main(args or None)
