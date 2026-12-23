"""The public build stops when the program's own data holds an e-mail
address outside tools/build_installer.py EMAIL_OK (Dec 23: the Spanish and
French word lists carried sample addresses such as pm@yourcompany.com, and
the Windows 1.1.71 public setup and Store package were not made). Check
app/data here, so it shows up before a build."""
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import build_installer as bi                              # noqa: E402


def _tracked():
    """app/data files in git: a git-ignored local file such as the build
    PC's company_sender.json never ships (the public copy removes it)."""
    try:
        out = subprocess.run(["git", "ls-files", "app/data"], cwd=ROOT,
                             check=True, capture_output=True,
                             text=True).stdout
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("not a git checkout")
    return [f for f in out.split("\n") if f]


def test_app_data_has_only_allowed_example_addresses():
    found = []
    for rel in _tracked():
        if rel.lower().endswith(bi._TEXT):
            p = os.path.join(ROOT, rel)
            with open(p, "rb") as fh:
                found += bi._scan_bytes(rel, fh.read(), True)
    assert found == []
