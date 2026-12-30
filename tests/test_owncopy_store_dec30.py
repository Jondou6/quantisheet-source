"""The Store copy (Program Files\\WindowsApps) is never the shared copy, so it
opens itself, not a setup copy also on the PC (Dec 30)."""
import os

from app import owncopy


def test_store_copy_is_not_the_shared_copy():
    pf = os.path.join(os.sep, "pf")
    exe = os.path.join(pf, "WindowsApps", "JonDougherty.QuantiSheet_1.1.76.0_x64__0q0jz5xsyfa2r", "QuantiSheet.exe")
    assert owncopy.shared_copy(exe, dirs=[pf]) is False
    assert owncopy.redirect(["x"], exe=exe, dirs=[pf], candidate=__file__,
                            run=lambda *a, **k: None) is False


def test_program_files_copy_is_still_the_shared_copy():
    pf = os.path.join(os.sep, "pf")
    exe = os.path.join(pf, "QuantiSheet", "QuantiSheet.exe")
    assert owncopy.shared_copy(exe, dirs=[pf]) is True
