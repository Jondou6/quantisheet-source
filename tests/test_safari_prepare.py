"""ci_safari_prepare patches the built Safari appex (Dec 4).

The converter references browser_extension/ and xcodebuild copies those
files at build time, so walking the Xcode project finds no core.js
(run 47425290093, shims: 0).
"""
import importlib.util
import os
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PREP = ROOT / "packaging" / "macos" / "ci_safari_prepare.py"


def _load():
    spec = importlib.util.spec_from_file_location("ci_safari_prepare", PREP)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def appex(tmp_path):
    res = tmp_path / "QuantiSheetSafari Extension.appex" / "Contents" / "Resources"
    res.mkdir(parents=True)
    src = ROOT / "browser_extension"
    for name in ("core.js", "direct.js", "sw.js", "popup.html", "open.html"):
        shutil.copyfile(src / name, res / name)
    return tmp_path / "QuantiSheetSafari Extension.appex"


def test_patch_appex_adds_safari_native_and_rewrites_scripts(appex):
    prep = _load()
    assert prep.patch_appex(str(appex)) == 0
    res = appex / "Contents" / "Resources"
    assert (res / "safari-native.js").is_file()
    core = (res / "core.js").read_text(encoding="utf-8")
    assert "SafariLine" in core
    assert "connectNative" in core
    sw = (res / "sw.js").read_text(encoding="utf-8")
    assert "safari-native.js" in sw
    popup = (res / "popup.html").read_text(encoding="utf-8")
    assert "safari-native.js" in popup


def test_patch_appex_without_core_js_fails(tmp_path):
    empty = tmp_path / "Empty.appex" / "Contents" / "Resources"
    empty.mkdir(parents=True)
    prep = _load()
    assert prep.patch_appex(str(tmp_path / "Empty.appex")) == 1
