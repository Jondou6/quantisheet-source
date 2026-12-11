"""AutoCAD DWG in (Dec 10: Bluebeam, PlanSwift and STACK open DWG).

DWG is Autodesk's own format and nothing in QuantiSheet reads it
directly. A free converter on the computer does: QuantiSheet asks it for
a DXF copy in a scratch folder and imports that the way it imports any
DXF (dxf.py), so the drawing comes in with its layers and its true scale.
The DWG itself is only read.

Converters looked for, in this order:

- ODA File Converter, free from the Open Design Alliance
  (opendesign.com/guestfiles/oda_file_converter). Its licence does not
  let it be shipped inside another program, so it is installed
  separately, once.
- LibreDWG's dwg2dxf (GPL), when it is on the PATH.

    converter()            -> ("oda" | "libredwg", program path) or None
    to_dxf(path, folder)   -> the DXF copy's path; DwgError says why not
    is_dwg(path)           -> True for a file that starts as a DWG does
"""
import logging
import os
import shutil
import subprocess

log = logging.getLogger(__name__)

TIMEOUT = 300            # seconds for one drawing
HOW = ("QuantiSheet opens a DWG through a free converter installed on this "
       "computer. Install the ODA File Converter (free, from the Open "
       "Design Alliance: opendesign.com/guestfiles/oda_file_converter), "
       "start QuantiSheet again, and import the DWG. Or save the drawing "
       "as DXF in any CAD program and use Import AutoCAD DXF.")


class DwgError(ValueError):
    pass


def is_dwg(path):
    """A DWG starts with its version: AC1012 ... AC1032."""
    try:
        with open(path, "rb") as f:
            head = f.read(6)
    except OSError:
        return False
    return head[:4] == b"AC10" and head[4:6].isdigit()


def _oda():
    try:
        from ezdxf.addons import odafc
    except Exception:                                     # noqa: BLE001
        return None
    try:
        if not odafc.is_installed():
            return None
        if odafc.platform.system() == "Windows":
            return odafc.get_win_exec_path()
        return odafc.get_unix_exec_path()
    except Exception:                                     # noqa: BLE001
        log.debug("looking for the ODA File Converter", exc_info=True)
        return None


def converter():
    """The converter that will be used, or None when there is none."""
    try:
        from . import macstore
        if macstore.is_store_build():    # App Sandbox: no outside tools
            return None
    except Exception:                                     # noqa: BLE001
        pass
    exe = _oda()
    if exe:
        return "oda", str(exe)
    exe = shutil.which("dwg2dxf")
    if exe:
        return "libredwg", exe
    return None


def _hidden():
    """No console window flashing up on Windows."""
    if os.name != "nt":
        return {}
    si = subprocess.STARTUPINFO()
    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    return {"startupinfo": si,
            "creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}


def to_dxf(path, folder):
    """A DXF copy of the DWG at `path`, written into `folder` (which the
    caller owns and cleans up). Raises DwgError with a plain reason."""
    if not os.path.isfile(path):
        raise DwgError(f"Can't find {path}.")
    if not is_dwg(path):
        raise DwgError("This file isn't an AutoCAD DWG drawing.")
    found = converter()
    if not found:
        try:
            from . import macstore
            store = macstore.is_store_build()
        except Exception:                                 # noqa: BLE001
            store = False
        if store:
            raise DwgError(
                "Opening a DWG isn't part of the Mac App Store version (it "
                "can't use a converter program). Save the drawing as DXF "
                "in any CAD program and use Import AutoCAD DXF.")
        raise DwgError(HOW)
    kind, exe = found
    os.makedirs(folder, exist_ok=True)
    out = os.path.join(folder, os.path.splitext(
        os.path.basename(path))[0] + ".dxf")
    try:
        if kind == "oda":
            from ezdxf.addons import odafc
            odafc.convert(path, out, version="R2018", audit=True,
                          replace=True)
        else:
            r = subprocess.run([exe, "-y", "-o", out, path],
                               capture_output=True, text=True,
                               timeout=TIMEOUT, **_hidden())
            if r.returncode != 0 and not os.path.isfile(out):
                raise DwgError("The converter could not read this DWG: " +
                               ((r.stderr or r.stdout or "").strip()
                                .splitlines() or ["no reason given"])[-1])
    except DwgError:
        raise
    except subprocess.TimeoutExpired:
        raise DwgError("Converting this DWG took too long and was "
                       "stopped. Save it as DXF in a CAD program "
                       "instead.") from None
    except Exception as e:                                # noqa: BLE001
        log.exception("converting %s", path)
        raise DwgError(f"The converter could not read this DWG: {e}") \
            from None
    if not os.path.isfile(out) or os.path.getsize(out) == 0:
        raise DwgError("The converter gave nothing back for this DWG. "
                       "Save it as DXF in a CAD program instead.")
    return out
