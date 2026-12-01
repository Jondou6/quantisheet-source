"""The "QuantiSheet" printer is added by itself (Dec 1, Jon: it "needs to
be on automatically"). Nothing here adds a real printer: the Windows
calls are stand-ins."""
import base64
import os

import pytest

from app import printer_setup as ps, printhelper as ph


def test_the_administrator_script_holds_only_quantisheets_own_steps():
    s = ps.admin_script()
    for part in ("Get-PrinterDriver", "Add-PrinterPort", "Add-Printer",
                 "Set-Printer", "icacls.exe", ph.DRIVER, ph.PORT,
                 ph.SPOOL_DIR, "'" + ph.PRINTER + "'"):
        assert part in s, part
    # the same rights on the spool folder as install() gives it
    for sid in ("*S-1-5-18:(OI)(CI)F", "*S-1-5-32-544:(OI)(CI)F",
                "*S-1-5-11:(WD,AD,S,RA)", "*S-1-3-0:(OI)(CI)(IO)F"):
        assert "'" + sid + "'" in s
    # nothing in it is read from a folder the user can change
    for bad in ("QuantiSheet.exe", "-File", "Invoke-Expression", "iex ",
                "DownloadString", "http", os.path.expanduser("~")):
        assert bad not in s, bad
    assert s.startswith("$ErrorActionPreference = 'Stop'")


def test_the_elevated_program_is_windows_powershell_with_the_script(
        monkeypatch):
    monkeypatch.setattr(ps, "_ps_exe", lambda: r"C:\Windows\System32"
                        r"\WindowsPowerShell\v1.0\powershell.exe")
    exe, args = ps.elevated_args()
    assert exe.lower().endswith(r"\system32\windowspowershell\v1.0"
                                r"\powershell.exe")
    assert "-EncodedCommand " in args and "-NonInteractive" in args
    enc = args.split("-EncodedCommand ", 1)[1]
    assert base64.b64decode(enc).decode("utf-16-le") == ps.admin_script()
    assert len(args) < 32000                  # fits a Windows command line


class FakeWin:
    def __init__(self):
        self.said, self.added = [], 0

    def _flash(self, text, ms=0):
        self.said.append(text)

    def add_printer(self, confirm=True):
        assert confirm is False
        self.added += 1
        return True


def _run(monkeypatch, tmp_path, exists=False, enabled=False, policy=False,
         packaged=False, tried=False):
    from app import main_window  # noqa: F401  (mw_exchange needs it first)
    from app import mw_exchange, packaged as pk, policy as pol, settings
    monkeypatch.setattr(settings, "DIR", str(tmp_path))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)
    if tried:
        settings.set("printer_auto_tried", True)
    monkeypatch.setattr("sys.platform", "win32")
    monkeypatch.setattr(pk, "is_packaged", lambda: packaged)
    monkeypatch.setattr(pol, "on", lambda n: policy and n == "DontAddPrinter")
    monkeypatch.setattr(ps, "printer_exists", lambda: exists)
    monkeypatch.setattr(ph, "user_enabled", lambda: enabled)
    runs = []
    monkeypatch.setattr(ps, "_set_run", lambda hive, cmd: runs.append(hive))
    monkeypatch.setattr(ph, "ensure_running", lambda: True)
    monkeypatch.setattr(ph, "helper_command", lambda exe=None: "x")
    w = FakeWin()
    got = mw_exchange.ExchangeMixin.auto_add_printer(w, in_tests=True)
    return got, w, runs, settings


def test_added_once_by_itself(monkeypatch, tmp_path):
    got, w, runs, settings = _run(monkeypatch, tmp_path)
    assert got == "added" and w.added == 1
    assert any("Windows will ask for permission once" in t for t in w.said)
    assert settings.get("printer_auto_tried") is True
    # the next start does not ask again, even if it was declined
    got, w, _r, _s = _run(monkeypatch, tmp_path, tried=True)
    assert got == "tried before" and w.added == 0 and w.said == []


def test_already_there_only_switches_the_helper_on(monkeypatch, tmp_path):
    got, w, runs, _s = _run(monkeypatch, tmp_path, exists=True)
    assert got == "helper on" and runs == ["HKEY_CURRENT_USER"]
    assert w.added == 0 and w.said == []
    got, w, runs, _s = _run(monkeypatch, tmp_path, exists=True, enabled=True)
    assert got == "there" and runs == [] and w.added == 0


@pytest.mark.parametrize("kw,why", [({"policy": True}, "policy"),
                                    ({"packaged": True}, "skipped")])
def test_not_added_when_it_should_not_be(monkeypatch, tmp_path, kw, why):
    got, w, runs, settings = _run(monkeypatch, tmp_path, **kw)
    assert got == why and w.added == 0 and w.said == [] and runs == []
    assert not settings.get("printer_auto_tried")


def test_never_runs_by_itself_inside_the_tests(monkeypatch, tmp_path):
    from app import main_window  # noqa: F401
    from app import mw_exchange
    w = FakeWin()
    assert mw_exchange.ExchangeMixin.auto_add_printer(w) == "skipped"
    assert w.added == 0


def test_the_policy_is_known_to_it():
    from app import policy
    assert "DontAddPrinter" in policy.SETTINGS
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    admx = open(os.path.join(here, "installer", "policy", "QuantiSheet.admx"),
                encoding="utf-8").read()
    assert "DontAddPrinter" in admx


def test_the_it_setup_adds_the_printer_by_default():
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    iss = open(os.path.join(here, "installer", "quantisheet_server.iss"),
               encoding="utf-8").read()
    line = [ln for ln in iss.splitlines() if ln.startswith('Name: "printer"')]
    assert line and "unchecked" not in line[0]


@pytest.mark.parametrize("var,val", [("QUANTISHEET_NO_AUTO_PRINTER", "1"),
                                     ("QT_QPA_PLATFORM", "offscreen")])
def test_checks_that_start_quantisheet_never_use_up_the_ask(monkeypatch,
                                                            var, val):
    from app import main_window  # noqa: F401
    from app import mw_exchange
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    monkeypatch.delenv("QUANTISHEET_SMOKE", raising=False)
    monkeypatch.delenv("QT_QPA_PLATFORM", raising=False)
    monkeypatch.setenv(var, val)
    w = FakeWin()
    assert mw_exchange.ExchangeMixin.auto_add_printer(w) == "skipped"
    assert w.added == 0
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for tool in ("diag_startfiles.py", "diag_wontopen.py",
                 "diag_latedrop_real.py"):
        src = open(os.path.join(here, "tools", tool), encoding="utf-8").read()
        assert "QUANTISHEET_NO_AUTO_PRINTER" in src, tool
