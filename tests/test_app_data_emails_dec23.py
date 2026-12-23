"""The public build stops when the program's own data holds an e-mail
address outside tools/build_installer.py EMAIL_OK (Dec 23: the Spanish and
French word lists carried sample addresses such as pm@yourcompany.com, and
the Windows 1.1.71 public setup and Store package were not made). Check
app/data here, so it shows up before a build."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import build_installer as bi                              # noqa: E402


def test_app_data_has_only_allowed_example_addresses():
    found = []
    for root, _, files in os.walk(os.path.join(ROOT, "app", "data")):
        for f in files:
            if not f.lower().endswith(bi._TEXT):
                continue
            p = os.path.join(root, f)
            with open(p, "rb") as fh:
                found += bi._scan_bytes(os.path.relpath(p, ROOT), fh.read(),
                                        True)
    assert found == []
