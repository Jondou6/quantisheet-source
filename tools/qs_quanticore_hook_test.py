r"""QuantiSheet QuantiCore hook test, version 2 (Dec 29, 2026).

Self-contained. Run it in the folder that holds quanticore.dll and
golden_g1.json:

    py -3 qs_quanticore_hook_test.py

It loads the real quanticore.dll through QuantiSheet's own hook code
(app/quanticore_link.py as fixed on Dec 29 for QuantiCore's own field
names, copied in below unchanged except for a settings stub), runs the G1 reference case and compares the answer with
golden_g1.json. It also runs G1 through the vendor's quanticore.py, when
that has a way to, and compares the two.

It reads files in this folder and writes one file:
qs_quanticore_hook_test_output.txt. It changes nothing else: no installs, no
settings and no other folders. Everything it prints also goes into that file.
"""
import importlib.util, json, os, struct, sys, traceback

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "qs_quanticore_hook_test_output.txt")
_log = []


def say(*a):
    s = " ".join(str(x) for x in a)
    print(s)
    _log.append(s)


def section(t):
    say("")
    say("=" * 8, t, "=" * 8)


# ---- QuantiSheet's hook (app/quanticore_link.py, Dec 29) -------------------
HOOK_SRC = '"""QuantiCore link: QuantiSheet\'s C++20 framing and cut-list engine, when\nit is on this computer.\n\nQuantiCore ships as a separate library (quanticore.dll on Windows). It\ntakes one wall as JSON, lengths in inches, and returns its parts, cut\nschedule, stock list, lines and totals:\n\n    qc_generate(\'{"wall": {...}, "openings": [...]}\')\n    -> {"ok": true, "parts": [...], "schedule": [...], "stock": [...],\n        "lines": [...], "totals": {...}, "flags": [...]}\n    -> {"ok": false, "error": "..."}\n\nWhere it is looked for, first found wins:\n  1. the QUANTICORE_DLL environment variable,\n  2. the "quanticore_dll" setting (a path you pick),\n  3. quanticore.dll beside QuantiSheet or in its bin folder.\n\nNothing is downloaded and nothing leaves the computer. When the engine\nisn\'t there (Mac, Linux, the web build, or a Windows computer without\nit) the framing assemblies are priced from their own formulas, as\nbefore, and available() says why.\n"""\nimport json\nimport logging\nimport os\nimport sys\n\nclass settings:  # stub: QuantiSheet\'s settings aren\'t used in this test\n    @staticmethod\n    def get(k, d=None):\n        return d\n\nlog = logging.getLogger(__name__)\n\nNAMES = {"win32": "quanticore.dll", "darwin": "libquanticore.dylib"}\n_LIB = {}\n\n\ndef _candidates():\n    env = os.environ.get("QUANTICORE_DLL")\n    if env:\n        yield env\n    s = settings.get("quanticore_dll")\n    if isinstance(s, str) and s:\n        yield s\n    name = NAMES.get(sys.platform, "libquanticore.so")\n    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))\n    for d in (here, os.path.join(here, "bin"),\n              os.path.dirname(os.path.abspath(sys.executable))):\n        yield os.path.join(d, name)\n\n\ndef _load():\n    """(library, path) or (None, reason)."""\n    if sys.platform == "emscripten":\n        return None, "the web build can\'t load QuantiCore"\n    import ctypes\n    for path in _candidates():\n        if path in _LIB:\n            return _LIB[path], path\n        if not os.path.isfile(path):\n            continue\n        try:\n            lib = ctypes.CDLL(path)\n            lib.qc_version.restype = ctypes.c_void_p\n            lib.qc_generate.restype = ctypes.c_void_p\n            lib.qc_generate.argtypes = [ctypes.c_char_p]\n            lib.qc_free.argtypes = [ctypes.c_void_p]\n            lib.qc_free.restype = None\n        except (OSError, AttributeError) as e:\n            log.warning("QuantiCore at %s can\'t be loaded: %s", path, e)\n            continue\n        _LIB[path] = lib\n        return lib, path\n    return None, "QuantiCore isn\'t installed on this computer"\n\n\ndef _text(lib, ptr, free=True):\n    import ctypes\n    if not ptr:\n        return ""\n    try:\n        return ctypes.string_at(ptr).decode("utf-8", "replace")\n    finally:\n        if free:\n            try:\n                lib.qc_free(ptr)\n            except Exception:                             # noqa: BLE001\n                pass\n\n\ndef available():\n    """(True, "QuantiCore 0.1.0") or (False, why not)."""\n    lib, info = _load()\n    if lib is None:\n        return False, info\n    try:\n        v = _text(lib, lib.qc_version(), free=False)\n    except Exception as e:                                # noqa: BLE001\n        return False, f"QuantiCore didn\'t answer ({e})"\n    return True, f"QuantiCore {v}".strip()\n\n\n# QuantiCore\'s own field names (its golden_g1.json, checked against the\n# real quanticore.dll 0.1.0 on Jon\'s PC, Dec 28): anything else it reads\n# as zero ("height and stud spacing must be positive").\nSTOCK_FT = [8, 10, 12, 14, 16]\n# the material systems QuantiCore 0.1.0 accepts, exactly as its\n# src/framing.cpp spells them (chief, Dec 29; case matters); a stud it\n# has no system for stays on the assembly\'s formulas, without asking it\nSYSTEMS = {"2x4": "wood_2x4", "2x6": "wood_2x6", "2x8": "wood_2x8",\n           "250S": "metal_250S162", "362S": "metal_362S162",\n           "600S": "metal_600S162"}\n# header kinds: auto, 2x, lvl, steel ("auto" lets QuantiCore size it);\n# corner styles: three_stud, california\nHEADER_KIND = "auto"\n\n\ndef system_for(stud):\n    """QuantiCore\'s material_system for a stud, or "" when it has none."""\n    return SYSTEMS.get(stud, "")\n\n\ndef wall_request(length_ft, height_ft=9, spacing_in=16, stud="2x4",\n                 material="wood", openings=(), wall_class="interior",\n                 bearing=False):\n    """The JSON request for one straight wall, in QuantiCore\'s names\n    (it works in inches)."""\n    system = system_for(stud) or f"{material}_{str(stud).lower()}"\n    metal = system.startswith(("metal", "steel"))\n    wall = {"length_in": float(length_ft) * 12,\n            "height_in": float(height_ft) * 12,\n            "oc_spacing_in": float(spacing_in),\n            "material_system": system,\n            "wall_class": wall_class,\n            "structural": bool(bearing), "bearing": bool(bearing),\n            "bottom_plates": 1, "top_plates": 1 if metal else 2,\n            "corner_count": 0, "intersection_count": 0,\n            "blocking_rows": 0, "waste_factor": 0.10,\n            "stock_lengths_ft": list(STOCK_FT), "plate_stock_ft": 16,\n            "kerf_in": 0.125}\n    return {"wall": wall, "openings": list(openings)}\n\n\ndef opening(id_, offset_in, width_in, height_in, sill_in=0, kind="door",\n            mark="", plies=2):\n    """One opening, in QuantiCore\'s names (inches from the wall\'s start);\n    golden\'s rough clearance (2 in) and header kind ("auto"). A door\n    sends no sill height, as golden\'s doesn\'t."""\n    o = {"id": str(id_), "type": kind, "mark": mark or str(id_),\n         "offset_in": float(offset_in), "unit_width_in": float(width_in),\n         "unit_height_in": float(height_in),\n         "rough_clearance_in": {"w": 2.0, "h": 2.0},\n         "header": {"kind": HEADER_KIND, "plies": int(plies)}}\n    if sill_in:\n        o["sill_height_in"] = float(sill_in)\n    return o\n\n\ndef generate(request):\n    """QuantiCore\'s answer for a request dict, or {"ok": False, "error"}\n    when it isn\'t here or can\'t do it."""\n    lib, info = _load()\n    if lib is None:\n        return {"ok": False, "error": info}\n    try:\n        raw = _text(lib, lib.qc_generate(json.dumps(request).encode()))\n        out = json.loads(raw or "{}")\n    except Exception as e:                                # noqa: BLE001\n        return {"ok": False, "error": f"QuantiCore failed: {e}"}\n    if not isinstance(out, dict):\n        return {"ok": False, "error": "QuantiCore gave no answer"}\n    out.setdefault("ok", False)\n    return out\n\n\nFRAMING = ("Interior Wall - 2x4 @ 16\\" O.C.",\n           "Interior Wall - 3-5/8\\" Metal Stud")\n\n\n# the totals worth a line in the preview, in this order, and their words\nTOTALS = (("member_count_ex_plates", "studs and members"),\n          ("plate_lf", "LF plate"), ("header_lf", "LF header"),\n          ("board_feet", "board feet"), ("sheathing_sheets", "sheets"),\n          ("net_sf", "SF net"))\n\n\ndef _num(v):\n    return f"{v:,.0f}" if abs(v - round(v)) < 0.05 else f"{v:,.1f}"\n\n\ndef summary(res):\n    """One line from QuantiCore\'s answer: its main totals, and how many\n    things it flags to check."""\n    t = res.get("totals") or {}\n    bits = [f"{_num(t[k])} {w}" for k, w in TOTALS\n            if isinstance(t.get(k), (int, float)) and not\n            isinstance(t.get(k), bool) and t[k]][:4]\n    if not bits:\n        bits = [f"{k.replace(\'_\', \' \')} {_num(v)}" for k, v in t.items()\n                if isinstance(v, (int, float)) and not\n                isinstance(v, bool)][:4]\n    flags = res.get("flags") or []\n    tail = f" - {len(flags)} to check" if flags else ""\n    return (", ".join(bits) or "done") + tail\n\n\ndef framing_note(assembly, length_ft):\n    """One line for the one-click preview of a framing assembly: what\n    QuantiCore\'s cut list says, or that the formulas price it (also when\n    QuantiCore answers with an error)."""\n    if assembly.get("name") not in FRAMING:\n        return ""\n    ok, info = available()\n    if not ok:\n        return (f"Framing priced from the assembly\'s formulas ({info}).")\n    props = assembly.get("props") or {}\n    metal = "Metal" in assembly["name"]\n    if not system_for("362S" if metal else "2x4"):\n        return ("Framing priced from the assembly\'s formulas (QuantiCore "\n                "has no system for these studs).")\n    try:\n        res = generate(wall_request(length_ft, props.get("Height", 9),\n                                    props.get("Spacing", 16),\n                                    "362S" if metal else "2x4",\n                                    "metal" if metal else "wood"))\n    except Exception as e:                                # noqa: BLE001\n        res = {"ok": False, "error": str(e)}\n    if not res.get("ok"):\n        return f"{info}: {res.get(\'error\') or \'no cut list\'}; formulas used."\n    return f"{info} cut list: " + summary(res)\n'
hook = type(sys)("quanticore_link")
hook.__file__ = os.path.join(HERE, "quanticore_link.py")
exec(compile(HOOK_SRC, "quanticore_link.py", "exec"), hook.__dict__)

# ---- comparing answers -----------------------------------------------------
TOL = 1e-6


def diff(a, b, path="", out=None, limit=60):
    out = [] if out is None else out
    if len(out) >= limit:
        return out
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b), key=str):
            if k not in a:
                out.append(f"{path}/{k}: missing from ours (golden {json.dumps(b[k])[:120]})")
            elif k not in b:
                out.append(f"{path}/{k}: extra in ours ({json.dumps(a[k])[:120]})")
            else:
                diff(a[k], b[k], f"{path}/{k}", out, limit)
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            out.append(f"{path}: {len(a)} items in ours, {len(b)} in golden")
        for i, (x, y) in enumerate(zip(a, b)):
            diff(x, y, f"{path}[{i}]", out, limit)
    elif isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) and not isinstance(b, bool):
        if abs(a - b) > TOL * max(1.0, abs(b)):
            out.append(f"{path}: ours {a} vs golden {b}")
    elif a != b:
        out.append(f"{path}: ours {json.dumps(a)[:120]} vs golden {json.dumps(b)[:120]}")
    return out


IN_KEYS = ("input", "request", "in", "case", "args", "query")
OUT_KEYS = ("expected", "output", "golden", "result", "out", "answer", "response")


def pick(d, keys):
    for k in keys:
        if isinstance(d, dict) and k in d:
            return k, d[k]
    return None, None


def main():
    section("environment")
    say("python", sys.version.replace("\n", " "), f"{struct.calcsize('P') * 8}-bit")
    say("folder", HERE)
    for n in sorted(os.listdir(HERE)):
        p = os.path.join(HERE, n)
        if os.path.isfile(p):
            say(f"  {n}  {os.path.getsize(p)} bytes")

    section("c_api.h (the C interface, as shipped)")
    try:
        say(open(os.path.join(HERE, "c_api.h"), encoding="utf-8", errors="replace").read())
    except OSError as e:
        say("can't read c_api.h:", e)

    dll = os.path.join(HERE, "quanticore.dll")
    os.environ["QUANTICORE_DLL"] = dll        # this process only

    section("the DLL's exports")
    try:
        import ctypes
        lib = ctypes.CDLL(dll)
        for n in ("qc_version", "qc_generate", "qc_free", "qc_last_error", "qc_api_version"):
            say(f"  {n}: {'yes' if hasattr(lib, n) else 'no'}")
    except OSError as e:
        say("ctypes can't load the DLL:", e)

    section("QuantiSheet hook: available()")
    try:
        say(hook.available())
    except Exception:
        say(traceback.format_exc())

    section("golden_g1.json")
    gold = None
    try:
        gold = json.load(open(os.path.join(HERE, "golden_g1.json"), encoding="utf-8"))
        txt = json.dumps(gold, indent=1)
        say("top-level keys:", list(gold) if isinstance(gold, dict) else type(gold).__name__)
        say(txt[:6000] + ("\n... (cut; " + str(len(txt)) + " chars in all)" if len(txt) > 6000 else ""))
    except Exception:
        say(traceback.format_exc())

    cases = []
    if isinstance(gold, dict):
        ik, inp = pick(gold, IN_KEYS)
        ok_, exp = pick(gold, OUT_KEYS)
        if inp is not None:
            cases.append(("G1", inp, exp))
        elif "wall" in gold:
            cases.append(("G1 (whole file as the request)", gold, None))
        for k in ("cases", "tests"):
            for i, c in enumerate(gold.get(k) or []):
                _, ci = pick(c, IN_KEYS)
                _, ce = pick(c, OUT_KEYS)
                if ci is not None:
                    cases.append((c.get("name") or f"{k}[{i}]", ci, ce))
    elif isinstance(gold, list):
        for i, c in enumerate(gold):
            _, ci = pick(c, IN_KEYS)
            _, ce = pick(c, OUT_KEYS)
            if ci is not None:
                cases.append((c.get("name") or f"[{i}]", ci, ce))
    if not cases:
        say("NOTE: couldn't find the request in golden_g1.json (looked for", IN_KEYS, ")")

    vendor = None
    try:
        spec = importlib.util.spec_from_file_location("quanticore_vendor", os.path.join(HERE, "quanticore.py"))
        vendor = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(vendor)
        say("")
        say("quanticore.py loaded; its names:", [n for n in dir(vendor) if not n.startswith("_")])
    except Exception:
        say("quanticore.py didn't load:", traceback.format_exc().splitlines()[-1])
        vendor = None

    results = []
    for name, inp, exp in cases:
        section(f"case {name}: through QuantiSheet's hook")
        req = json.loads(inp) if isinstance(inp, str) else inp
        say("request:", json.dumps(req)[:1500])
        try:
            got = hook.generate(req)
        except Exception:
            got = {"ok": False, "error": traceback.format_exc()}
        say("hook answer:", json.dumps(got, indent=1)[:5000])
        if exp is not None:
            e = json.loads(exp) if isinstance(exp, str) else exp
            d = diff(got, e)
            say("compared with golden:", "MATCH" if not d else f"{len(d)} difference(s)")
            for x in d:
                say("  ", x)
            results.append((name, "hook vs golden", not d))
        if vendor is not None:
            fn = next((getattr(vendor, n) for n in ("generate", "qc_generate", "run", "solve") if callable(getattr(vendor, n, None))), None)
            if fn is not None:
                try:
                    v = fn(req)
                except TypeError:
                    v = fn(json.dumps(req))
                except Exception:
                    v = {"error": traceback.format_exc().splitlines()[-1]}
                v = json.loads(v) if isinstance(v, (str, bytes)) else v
                d = diff(got, v)
                say(f"vendor quanticore.py {fn.__name__}():", "SAME as the hook" if not d else f"{len(d)} difference(s) from the hook")
                for x in d[:30]:
                    say("  ", x)
                results.append((name, "hook vs quanticore.py", not d))

    def shape(d):
        """{key: type name} of a dict, one level (and one level of dicts in it)."""
        out = {}
        for k, v in (d or {}).items():
            out[k] = type(v).__name__ + (" " + json.dumps(v)[:60] if not isinstance(v, (dict, list)) else "")
            if isinstance(v, dict):
                for k2, v2 in v.items():
                    out[f"{k}.{k2}"] = type(v2).__name__ + " " + json.dumps(v2)[:60]
        return out

    gold_req = None
    for name, inp, exp in cases:
        gold_req = json.loads(inp) if isinstance(inp, str) else inp
        break

    section("QuantiSheet's request next to golden's (the wall's fields)")
    ours = hook.wall_request(20, 9, 16)
    if isinstance(gold_req, dict) and isinstance(gold_req.get("wall"), dict):
        g, o = shape(gold_req["wall"]), shape(ours["wall"])
        for k in sorted(set(g) | set(o)):
            mark = "same type" if k in g and k in o and g[k].split()[0] == o[k].split()[0] else ("ONLY GOLDEN" if k not in o else ("ONLY OURS" if k not in g else "TYPE DIFFERS"))
            say(f"  {k:28} golden: {g.get(k, '-'):40} ours: {o.get(k, '-'):40} {mark}")
        ops = gold_req.get("openings") or []
        if ops and isinstance(ops[0], dict):
            g, o = shape(ops[0]), shape(hook.opening("D1", 48, 36, 80))
            say("  first opening:")
            for k in sorted(set(g) | set(o)):
                say(f"    {k:26} golden: {g.get(k, '-'):40} ours: {o.get(k, '-')}")
    else:
        say("  golden's request has no wall to compare with")

    tries = [
        ("20 ft 2x4 wall at 16 in, 9 ft high (the one-click request)", hook.wall_request(20, 9, 16)),
        ("20 ft 3-5/8 in metal stud wall at 16 in, 9 ft high", hook.wall_request(20, 9, 16, "362S", "metal")),
        ("20 ft 2x4 wall with a 3 ft door 4 ft in", hook.wall_request(20, 9, 16, openings=[hook.opening("D1", 48, 36, 80)])),
    ]
    if isinstance(gold_req, dict) and isinstance(gold_req.get("wall"), dict):
        g = json.loads(json.dumps(gold_req))
        g["wall"].update({"length_in": 240.0, "height_in": 108.0, "oc_spacing_in": 16.0})
        g["openings"] = []
        tries.append(("golden's own wall, made 20 ft x 9 ft with no openings", g))
    for title, req in tries:
        section(title)
        say("request:", json.dumps(req))
        try:
            res = hook.generate(req)
        except Exception:
            res = {"ok": False, "error": traceback.format_exc()}
        say("ok:", res.get("ok"), " error:", res.get("error"))
        say("totals:", json.dumps(res.get("totals")))
        say("flags:", json.dumps(res.get("flags"))[:800])
        if res.get("ok"):
            say("one-line summary:", hook.summary(res))
        results.append((title, "QuantiCore answered ok", bool(res.get("ok"))))

    section("the one-click notes, as QuantiSheet shows them")
    for name in ('Interior Wall - 2x4 @ 16" O.C.', 'Interior Wall - 3-5/8" Metal Stud'):
        try:
            say(f"  {name}:", hook.framing_note({"name": name, "props": {}}, 20))
        except Exception:
            say(traceback.format_exc())

    section("summary")
    for r in results:
        say(f"  {r[0]}: {r[1]}: {'PASS' if r[2] else 'DIFFERENT'}")
    if not results:
        say("  nothing compared (see above)")


try:
    main()
except Exception:
    say(traceback.format_exc())
finally:
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(_log) + "\n")
    print("\nWrote", OUT)
