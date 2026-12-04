"""Every script in tools/ at least compiles (Dec 3: a broken line in
tools/sign_team_update.py was only found at release time)."""
import glob
import os
import py_compile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.mark.parametrize("path", sorted(glob.glob(
    os.path.join(ROOT, "tools", "*.py"))), ids=os.path.basename)
def test_tool_compiles(path, tmp_path):
    py_compile.compile(path, cfile=str(tmp_path / "x.pyc"), doraise=True)
