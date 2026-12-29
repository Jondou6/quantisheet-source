"""QuantiCore link: QuantiSheet's C++20 framing and cut-list engine, when
it is on this computer.

QuantiCore ships as a separate library (quanticore.dll on Windows). It
takes one wall as JSON, lengths in inches, and returns its parts, cut
schedule, stock list, lines and totals:

    qc_generate('{"wall": {...}, "openings": [...]}')
    -> {"ok": true, "parts": [...], "schedule": [...], "stock": [...],
        "lines": [...], "totals": {...}, "flags": [...]}
    -> {"ok": false, "error": "..."}

Where it is looked for, first found wins:
  1. the QUANTICORE_DLL environment variable,
  2. the "quanticore_dll" setting (a path you pick),
  3. quanticore.dll beside QuantiSheet or in its bin folder.

Nothing is downloaded and nothing leaves the computer. When the engine
isn't there (Mac, Linux, the web build, or a Windows computer without
it) the framing assemblies are priced from their own formulas, as
before, and available() says why.
"""
import json
import logging
import os
import sys

from . import settings

log = logging.getLogger(__name__)

NAMES = {"win32": "quanticore.dll", "darwin": "libquanticore.dylib"}
_LIB = {}


def _candidates():
    env = os.environ.get("QUANTICORE_DLL")
    if env:
        yield env
    s = settings.get("quanticore_dll")
    if isinstance(s, str) and s:
        yield s
    name = NAMES.get(sys.platform, "libquanticore.so")
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for d in (here, os.path.join(here, "bin"),
              os.path.dirname(os.path.abspath(sys.executable))):
        yield os.path.join(d, name)


def _load():
    """(library, path) or (None, reason)."""
    if sys.platform == "emscripten":
        return None, "the web build can't load QuantiCore"
    import ctypes
    for path in _candidates():
        if path in _LIB:
            return _LIB[path], path
        if not os.path.isfile(path):
            continue
        try:
            lib = ctypes.CDLL(path)
            lib.qc_version.restype = ctypes.c_void_p
            lib.qc_generate.restype = ctypes.c_void_p
            lib.qc_generate.argtypes = [ctypes.c_char_p]
            lib.qc_free.argtypes = [ctypes.c_void_p]
            lib.qc_free.restype = None
        except (OSError, AttributeError) as e:
            log.warning("QuantiCore at %s can't be loaded: %s", path, e)
            continue
        _LIB[path] = lib
        return lib, path
    return None, "QuantiCore isn't installed on this computer"


def _text(lib, ptr, free=True):
    import ctypes
    if not ptr:
        return ""
    try:
        return ctypes.string_at(ptr).decode("utf-8", "replace")
    finally:
        if free:
            try:
                lib.qc_free(ptr)
            except Exception:                             # noqa: BLE001
                pass


def available():
    """(True, "QuantiCore 0.1.0") or (False, why not)."""
    lib, info = _load()
    if lib is None:
        return False, info
    try:
        v = _text(lib, lib.qc_version(), free=False)
    except Exception as e:                                # noqa: BLE001
        return False, f"QuantiCore didn't answer ({e})"
    return True, f"QuantiCore {v}".strip()


# QuantiCore's own field names (its golden_g1.json, checked against the
# real quanticore.dll 0.1.0 on Jon's PC, Dec 28): anything else it reads
# as zero ("height and stud spacing must be positive").
STOCK_FT = [8, 10, 12, 14, 16]
# the material systems QuantiCore 0.1.0 accepts, exactly as its
# src/framing.cpp spells them (chief, Dec 29; case matters); a stud it
# has no system for stays on the assembly's formulas, without asking it
SYSTEMS = {"2x4": "wood_2x4", "2x6": "wood_2x6", "2x8": "wood_2x8",
           "250S": "metal_250S162", "362S": "metal_362S162",
           "600S": "metal_600S162"}
# header kinds: auto, 2x, lvl, steel ("auto" lets QuantiCore size it);
# corner styles: three_stud, california
HEADER_KIND = "auto"


def system_for(stud):
    """QuantiCore's material_system for a stud, or "" when it has none."""
    return SYSTEMS.get(stud, "")


def wall_request(length_ft, height_ft=9, spacing_in=16, stud="2x4",
                 material="wood", openings=(), wall_class="interior",
                 bearing=False):
    """The JSON request for one straight wall, in QuantiCore's names
    (it works in inches)."""
    system = system_for(stud) or f"{material}_{str(stud).lower()}"
    metal = system.startswith(("metal", "steel"))
    wall = {"length_in": float(length_ft) * 12,
            "height_in": float(height_ft) * 12,
            "oc_spacing_in": float(spacing_in),
            "material_system": system,
            "wall_class": wall_class,
            "structural": bool(bearing), "bearing": bool(bearing),
            "bottom_plates": 1, "top_plates": 1 if metal else 2,
            "corner_count": 0, "intersection_count": 0,
            "blocking_rows": 0, "waste_factor": 0.10,
            "stock_lengths_ft": list(STOCK_FT), "plate_stock_ft": 16,
            "kerf_in": 0.125}
    return {"wall": wall, "openings": list(openings)}


def opening(id_, offset_in, width_in, height_in, sill_in=0, kind="door",
            mark="", plies=2):
    """One opening, in QuantiCore's names (inches from the wall's start);
    golden's rough clearance (2 in) and header kind ("auto"). A door
    sends no sill height, as golden's doesn't."""
    o = {"id": str(id_), "type": kind, "mark": mark or str(id_),
         "offset_in": float(offset_in), "unit_width_in": float(width_in),
         "unit_height_in": float(height_in),
         "rough_clearance_in": {"w": 2.0, "h": 2.0},
         "header": {"kind": HEADER_KIND, "plies": int(plies)}}
    if sill_in:
        o["sill_height_in"] = float(sill_in)
    return o


def generate(request):
    """QuantiCore's answer for a request dict, or {"ok": False, "error"}
    when it isn't here or can't do it."""
    lib, info = _load()
    if lib is None:
        return {"ok": False, "error": info}
    try:
        raw = _text(lib, lib.qc_generate(json.dumps(request).encode()))
        out = json.loads(raw or "{}")
    except Exception as e:                                # noqa: BLE001
        return {"ok": False, "error": f"QuantiCore failed: {e}"}
    if not isinstance(out, dict):
        return {"ok": False, "error": "QuantiCore gave no answer"}
    out.setdefault("ok", False)
    return out


FRAMING = ("Interior Wall - 2x4 @ 16\" O.C.",
           "Interior Wall - 3-5/8\" Metal Stud")


# the totals worth a line in the preview, in this order, and their words
TOTALS = (("member_count_ex_plates", "studs and members"),
          ("plate_lf", "LF plate"), ("header_lf", "LF header"),
          ("board_feet", "board feet"), ("sheathing_sheets", "sheets"),
          ("net_sf", "SF net"))


def _num(v):
    return f"{v:,.0f}" if abs(v - round(v)) < 0.05 else f"{v:,.1f}"


def summary(res):
    """One line from QuantiCore's answer: its main totals, and how many
    things it flags to check."""
    t = res.get("totals") or {}
    bits = [f"{_num(t[k])} {w}" for k, w in TOTALS
            if isinstance(t.get(k), (int, float)) and not
            isinstance(t.get(k), bool) and t[k]][:4]
    if not bits:
        bits = [f"{k.replace('_', ' ')} {_num(v)}" for k, v in t.items()
                if isinstance(v, (int, float)) and not
                isinstance(v, bool)][:4]
    flags = res.get("flags") or []
    tail = f" - {len(flags)} to check" if flags else ""
    return (", ".join(bits) or "done") + tail


def framing_note(assembly, length_ft):
    """One line for the one-click preview of a framing assembly: what
    QuantiCore's cut list says, or that the formulas price it (also when
    QuantiCore answers with an error)."""
    if assembly.get("name") not in FRAMING:
        return ""
    ok, info = available()
    if not ok:
        return (f"Framing priced from the assembly's formulas ({info}).")
    props = assembly.get("props") or {}
    metal = "Metal" in assembly["name"]
    if not system_for("362S" if metal else "2x4"):
        return ("Framing priced from the assembly's formulas (QuantiCore "
                "has no system for these studs).")
    try:
        res = generate(wall_request(length_ft, props.get("Height", 9),
                                    props.get("Spacing", 16),
                                    "362S" if metal else "2x4",
                                    "metal" if metal else "wood"))
    except Exception as e:                                # noqa: BLE001
        res = {"ok": False, "error": str(e)}
    if not res.get("ok"):
        return f"{info}: {res.get('error') or 'no cut list'}; formulas used."
    return f"{info} cut list: " + summary(res)
