"""Import AutoCAD DWG (Dec 10) through a converter on the computer. No
real DWG and no real converter here: a stand-in "dwg2dxf" program writes
a DXF made for the test, and the DWG is a made-up file that starts the
way a DWG does. A real DWG with the real ODA File Converter has not been
tried."""
import os
import stat
import sys

import pytest

fitz = pytest.importorskip("fitz")
ezdxf = pytest.importorskip("ezdxf")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import dwg  # noqa: E402
from test_gui import ANSWERS, win, qapp  # noqa: E402,F401


def _made_up_dwg(tmp_path, name="Plan.dwg"):
    p = tmp_path / name
    p.write_bytes(b"AC1032" + b"\x00" * 64)
    return str(p)


def _dxf(path):
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 2                     # feet
    doc.layers.add("A-WALL", color=1)
    doc.layers.add("A-DOOR", color=5)
    msp = doc.modelspace()
    msp.add_lwpolyline([(0, 0), (40, 0), (40, 30), (0, 30)], close=True,
                       dxfattribs={"layer": "A-WALL"})
    msp.add_line((0, 0), (40, 30), dxfattribs={"layer": "A-DOOR"})
    doc.saveas(path)


@pytest.fixture
def stand_in(tmp_path, monkeypatch):
    """A dwg2dxf that writes the test's DXF (or fails when the DWG's name
    has 'bad' in it), first on the PATH; no ODA converter."""
    if os.name == "nt":
        pytest.skip("the stand-in converter is a shell script")
    src = tmp_path / "made.dxf"
    _dxf(str(src))
    bindir = tmp_path / "bin"
    bindir.mkdir()
    exe = bindir / "dwg2dxf"
    exe.write_text(
        "#!/bin/sh\n# dwg2dxf -y -o OUT IN\n"
        'case "$4" in *bad*) echo "ERROR: cannot decode" >&2; exit 1;; esac\n'
        f'cp "{src}" "$3"\n')
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", str(bindir) + os.pathsep +
                       os.environ.get("PATH", ""))
    monkeypatch.setattr(dwg, "_oda", lambda: None)
    return str(exe)


def test_is_dwg(tmp_path):
    assert dwg.is_dwg(_made_up_dwg(tmp_path))
    other = tmp_path / "x.dwg"
    other.write_bytes(b"%PDF-1.7")
    assert not dwg.is_dwg(str(other))
    assert not dwg.is_dwg(str(tmp_path / "none.dwg"))


def test_no_converter_says_how(tmp_path, monkeypatch):
    monkeypatch.setattr(dwg, "_oda", lambda: None)
    monkeypatch.setenv("PATH", str(tmp_path))
    assert dwg.converter() is None
    with pytest.raises(dwg.DwgError) as e:
        dwg.to_dxf(_made_up_dwg(tmp_path), str(tmp_path / "w"))
    assert "ODA File Converter" in str(e.value) and "DXF" in str(e.value)


def test_not_a_dwg_and_missing(tmp_path, stand_in):
    p = tmp_path / "notes.dwg"
    p.write_text("hello")
    with pytest.raises(dwg.DwgError, match="isn't an AutoCAD DWG"):
        dwg.to_dxf(str(p), str(tmp_path / "w"))
    with pytest.raises(dwg.DwgError, match="Can't find"):
        dwg.to_dxf(str(tmp_path / "gone.dwg"), str(tmp_path / "w"))


def test_converts_and_the_dxf_imports(tmp_path, stand_in):
    from app import dxf
    assert dwg.converter() == ("libredwg", stand_in)
    src = _made_up_dwg(tmp_path)
    before = open(src, "rb").read()
    copy = dwg.to_dxf(src, str(tmp_path / "work"))
    assert copy.endswith("Plan.dxf") and os.path.isfile(copy)
    out = str(tmp_path / "Plan.pdf")
    info = dxf.to_pdf(copy, out, what="model")
    assert info["layers"] >= 2
    d = fitz.open(out)
    assert d.page_count == 1
    assert open(src, "rb").read() == before         # the DWG is only read


def test_a_drawing_the_converter_cannot_read(tmp_path, stand_in):
    with pytest.raises(dwg.DwgError, match="cannot decode"):
        dwg.to_dxf(_made_up_dwg(tmp_path, "bad one.dwg"),
                   str(tmp_path / "w"))


def test_the_menu_command(win, tmp_path, stand_in, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    texts = [a.text() for m in win.menuBar().findChildren(type(
        win.menuBar().addMenu("x"))) for a in m.actions()]
    assert "Import AutoCAD DWG…" in texts
    out = str(tmp_path / "From DWG.pdf")
    info = win.import_dwg(_made_up_dwg(tmp_path), out, "model")
    assert info and os.path.isfile(out)
    assert win._view.doc.page_count == 1
    from app import annotate
    assert annotate.read_scales(win._view.doc).get(0)   # true scale set
    # no scratch copy is left behind
    import glob
    import tempfile
    assert not glob.glob(os.path.join(tempfile.gettempdir(), "qs-dwg-*"))
    # with no converter the window says how to get one
    told = []
    monkeypatch.setattr(QMessageBox, "information",
                        staticmethod(lambda *a, **k: told.append(a[2])))
    monkeypatch.setattr(dwg, "converter", lambda: None)
    assert win.import_dwg(_made_up_dwg(tmp_path), out, "model") is None
    assert "ODA File Converter" in told[-1]
