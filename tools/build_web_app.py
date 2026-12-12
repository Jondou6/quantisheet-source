"""Build QuantiSheet on the web (Dec 1, Jon: a web version for phones and
tablets, to live on quantisheet.com) as a folder of plain files any web
host can serve, and a .zip of it.

    python tools/build_web_app.py [OUT_DIR]

OUT_DIR (default web_app/dist) gets:
    index.html           opens the viewer
    pdfjs/build, web     Mozilla's PDF.js 4.10.38 (Apache-2.0), the same
                         copy the browser add-on carries
    takeoff.js           the add-on's takeoff column (shared file)
    web-qs.js            this web version's own page script
    web-edit.js          full PDF editing (text, white-out, redact, shapes,
                         pages, Undo and Redo), with pdf-lib.min.js (pdf-lib
                         1.17.1, MIT)
    web-redact.js        redaction that keeps the page as text (the
                         desktop's, run by the PDF engine) and Search & Redact
    web-sign.js          Fill & Sign: signature, initials, text, check
                         marks and the date, placed with a finger
    web-phone.js         the phone layout (under 700 px): the same tools in
                         touch-sized bars along the top and bottom
    web-tablet.js        the iPad layout: the desktop's, sized for fingers
    web-pdf.js           PDF Tools: links, stamps, bookmarks, page clean-up
                         and accessibility, with the desktop's own code
    web-ocr.js           Make Searchable (OCR): scanned pages read on the
                         device (ocr/: tesseract.js 7, Apache-2.0, with its
                         English data), written by the desktop's OCR code
    web-protect.js       Password & Split: password protect, remove
                         security, split and extract (the desktop's code)
    help/                the Features and How-To Guide (PDF) the first
                         screen's guide button opens
    web-review.js        Review with others: start a live review of the
                         PDF and invite guests by a link (the one tool that
                         sends the PDF off the device, through the review
                         server, and only when asked), or join one
    web-tools.js         Tool Chest: saved takeoff tools (a name and a kind
                         of measurement), tool set files from a computer
    web-3d.js            3D Check View: the page's takeoff stood up in 3D
                         (the shapes come from app/view3d.py)
    web-read.js          Read Aloud: the page said by the device's own
                         voice (speechSynthesis)
    web-translate.js     Translate Document: a translated copy of the PDF,
                         the words replaced in place by the desktop's
                         code; translated on the device (translate/:
                         the Bergamot engine and Mozilla's Firefox
                         translation models, MPL-2.0)
    web-bidprep.js       Bid Prep: the spec book's bid forms, insurance,
                         LDs, builder's risk, allowances, alternates and
                         unit prices with their pages; clickable contents
    web-ask.js           Ask the Project: a question in plain words
                         answered from the open PDF - the figure, its
                         sentence and its page (app/askproject.py)
and release/web/quantisheet-web-<version>.zip beside it.

Nothing in it talks to a server: the PDF is opened from the device and
stays there - except a review someone starts with Review with others,
which sends the PDF to the people invited (web-review.js).
"""
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXT = os.path.join(ROOT, "browser_extension")
OLD_LINES = ('  <script src="../../core.js"></script>\n'
             '  <script src="../../viewer-qs.js"></script>\n'
             '  <script src="../../takeoff.js"></script>\n')
SCRIPTS = ("pdf-lib.min.js", "web-qs.js", "takeoff.js", "web-edit.js",
           "web-redact.js", "web-jobs.js", "web-py.js", "web-estimate.js", "web-bid.js",
           "web-calc.js", "web-pdf.js", "web-bidprep.js", "web-ask.js",
           "web-sign.js", "web-phone.js", "web-tablet.js",
           "web-ocr.js", "web-protect.js", "web-review.js",
           "web-translate.js", "web-tools.js", "web-read.js",
           "web-3d.js")

# Web stage W3: the desktop's own estimating code, run in the browser by
# Pyodide 0.29.5 (Python 3.13, WebAssembly) with PyMuPDF 1.26.3. The
# Pyodide files are not kept in git: they come from QS_PYODIDE (default
# _incoming/pyodide/, fetched by Chief with their sha256 in README.txt).
PYODIDE_CORE = "pyodide-core-0.29.5.tar.bz2"
PYODIDE_SHA = {
    "pyodide-core-0.29.5.tar.bz2":
        "ab08aafc11a3c9a0fe73825eb2cec78bda9464348dd17414e7ec0132ef3451e8",
    "pymupdf-1.26.3-cp313-none-pyemscripten_2025_0_wasm32.whl":
        "60eb2b1d1f7ed467e6a5a464cb6932059717be4841f788cc8e10b57e23d0265d",
    "micropip-0.11.1-py3-none-any.whl":
        "a5569ea4002b9cdd6cf50eda0c14fb3fcb0da9d8c702feadcfd04459b4c3040a",
    "packaging-26.2-py3-none-any.whl":
        "7a0e80a4de677fefa2782ea4d34063708a3ac3d54469298f22cedcc4c7bebb4b",
    "openpyxl-3.1.5-py2.py3-none-any.whl":
        "5282c12b107bffeef825f4617dc029afaf41d0ea60823bbb665ef3079dc79de2",
    "et_xmlfile-2.0.0-py3-none-any.whl":
        "7a91720bc756843502c3b7504c77b8fe44217c85c537d85037f0f536151b2caa",
    "sqlite3-1.0.0-cp313-cp313-pyemscripten_2025_0_wasm32.whl":
        "3d64fee45743c2d9662110709086b342a226389253b0ea7f531a92845b008fea",
}
# wheels Chief adds later are taken when present (their sha256 in README)
# loaded only when a tool needs them (the revision tracker's sheet
# alignment): numpy and OpenCV, from the same release (sha256 below)
# segno (pure Python, BSD-3-Clause) draws QR codes for PDF Tools > Add a
# QR Code; from PyPI, installed from this folder the first time it's used
PYODIDE_OPTIONAL = ("numpy-2.2.5-cp313-cp313-pyemscripten_2025_0_wasm32.whl",
                    "opencv_python-4.11.0.86-cp313-cp313-pyemscripten_2025_0_wasm32.whl",
                    "segno-1.6.6-py3-none-any.whl")
PYODIDE_SHA_OPTIONAL = {
    "numpy-2.2.5-cp313-cp313-pyemscripten_2025_0_wasm32.whl":
        "800c98edc0c864dfa49f07005680c699b4b42b84eae1f8cb19d35b3634e7f05c",
    "opencv_python-4.11.0.86-cp313-cp313-pyemscripten_2025_0_wasm32.whl":
        "eb9feb15145b633f2bdc7e9a4758d73dab5be2904d34433391c86e8734c033d9",
    "segno-1.6.6-py3-none-any.whl":
        "28c7d081ed0cf935e0411293a465efd4d500704072cdb039778a2ab8736190c7",
}
CORE_FILES = ("pyodide.js", "pyodide.mjs", "pyodide.asm.js", "pyodide.asm.wasm",
              "python_stdlib.zip", "pyodide-lock.json")
# the app's data the estimate needs (not help, fonts or the ADA files)
APP_DATA = ("costbooks", "assembly_catalog.csv", "heavy_starter.json",
            "assembly_codes_TEMPLATE.csv", "whats_new.json")


def new_lines(ver):
    """The web version's scripts, each with ?v=<version> so a browser
    holding an older copy fetches the new one (Chief's fix, Dec 1)."""
    return "".join(f'  <script src="../../{n}?v={ver}"></script>\n'
                   for n in SCRIPTS)
INDEX = """<!doctype html>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>QuantiSheet on the web</title>
<meta http-equiv="refresh" content="0; url=pdfjs/web/viewer.html">
<p style="font:16px system-ui,sans-serif;padding:24px">
<a href="pdfjs/web/viewer.html">Open QuantiSheet on the web</a></p>
"""


# The web stage (Jon's order, Dec 1: W1 editing, W2 jobs, W3 estimate, W4
# bid tools, W5 the rest; W6 the phone and iPad layouts, web-phone.js and
# web-tablet.js). Part of the
# web version's own number, so each stage is a new number even when the
# desktop's hasn't moved.
WEB_STAGE = "w6zc"  # w6zb + PDF Tools > Pages > Export to Excel (a report in its rows and columns); w6zb was: w6za + Ask the Project (the answer read from the open PDF, with its sentence and page); w6za was: w6z + Read Aloud picks the device's British voice; w6z was: w6y (Translate Document) + edits to a PDF its owner locked are saved in an unlocked marked-up copy, after it asks


def build_id():
    """The commit the build is made from (git short sha, "-changes" when
    the folder has uncommitted changes); "" outside git."""
    import subprocess
    try:
        sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
                             capture_output=True, text=True, check=True
                             ).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain",
                                "--untracked-files=no"], cwd=ROOT,
                               capture_output=True, text=True, check=True
                               ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""
    return sha + ("-changes" if dirty else "")


def web_version():
    """1.1.60-w6l-<commit>: the stage (QS_WEB_STAGE or --stage overrides
    WEB_STAGE, for a test build) and the commit it was built from."""
    stage = os.environ.get("QS_WEB_STAGE") or WEB_STAGE
    bid = build_id()
    return f"{version()}-{stage}" + (f"-{bid}" if bid else "")


def version():
    ns = {}
    with open(os.path.join(ROOT, "app", "__init__.py"), encoding="utf-8") as f:
        exec(f.read(), ns)                                # noqa: S102
    return ns["__version__"]


def viewer_page(text):
    """Mozilla's viewer page with the web version's scripts in place of
    the add-on's, and QuantiSheet's name on the tab."""
    if OLD_LINES not in text:
        raise SystemExit("viewer.html: the add-on's script lines moved; "
                         "update build_web_app.py")
    text = text.replace(OLD_LINES, new_lines(web_version()))
    text = text.replace(
        "<!-- Open in QuantiSheet: the only change to Mozilla's viewer page -->",
        "<!-- QuantiSheet on the web: the only change to Mozilla's viewer "
        "page -->")
    # the page reaches under an iPhone's home bar and notch; the toolbar
    # and the bottom bars pad themselves by the safe area (env(...))
    vp = 'content="width=device-width, initial-scale=1, maximum-scale=1"'
    if vp not in text:
        raise SystemExit("viewer.html: the viewport line moved; update build_web_app.py")
    text = text.replace(vp, vp[:-1] + ', viewport-fit=cover"')
    if "<title>" in text:
        start = text.index("<title>")
        end = text.index("</title>", start)
        text = text[:start] + "<title>QuantiSheet</title>" + text[end + 8:]
    return text


GUIDE_NAME = "QuantiSheet-Features-and-How-To.pdf"
# the Android app opens this one (web-qs.js GUIDE_ANDROID)
GUIDE_ANDROID_NAME = "QuantiSheet-Features-and-How-To-Android.pdf"


def build(out):
    if os.path.isdir(out):
        shutil.rmtree(out)
    os.makedirs(out)
    for need in ("pdf.mjs", "pdf.worker.mjs"):
        if not os.path.isfile(os.path.join(EXT, "pdfjs", "build", need)):
            raise SystemExit(f"browser_extension/pdfjs/build/{need} is "
                             "missing: the viewer can't open a PDF without "
                             "it (PDF.js 4.10.38)")
    shutil.copytree(os.path.join(EXT, "pdfjs"), os.path.join(out, "pdfjs"),
                    ignore=shutil.ignore_patterns("*.map"))
    viewer = os.path.join(out, "pdfjs", "web", "viewer.html")
    with open(viewer, encoding="utf-8") as f:
        text = viewer_page(f.read())
    with open(viewer, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    shutil.copy2(os.path.join(EXT, "takeoff.js"), out)
    for name in ("web-qs.js", "web-edit.js", "web-redact.js", "web-jobs.js",
                 "web-py.js",
                 "web-estimate.js", "web-bid.js", "web-calc.js", "web-pdf.js",
                 "web-bidprep.js", "web-ask.js",
                 "web-sign.js",
                 "web-phone.js", "web-tablet.js", "web-ocr.js",
                 "web-protect.js", "web-review.js", "web-translate.js",
                 "web-tools.js", "web-read.js", "web-3d.js",
                 "pdf-lib.min.js",
                 "pdf-lib.LICENSE.md"):
        shutil.copy2(os.path.join(ROOT, "web_app", name), out)
    # the Features and How-To Guide for iPad, iPhone, Android and the
    # website (tools/build_guides.py keeps web_app/help/ up to date); the
    # first screen's guide button opens it
    os.makedirs(os.path.join(out, "help"))
    for name in (GUIDE_NAME, GUIDE_ANDROID_NAME):
        guide = os.path.join(ROOT, "web_app", "help", name)
        if not os.path.isfile(guide):
            raise SystemExit("web_app/help/" + name + " is missing: run "
                             "python tools/build_guides.py")
        shutil.copy2(guide, os.path.join(out, "help", name))
    has_py = py_files(out)
    has_ocr = has_py and ocr_files(out)
    pairs = translate_files(out) if has_py else []
    with open(os.path.join(out, "index.html"), "w", encoding="utf-8") as f:
        f.write(INDEX)
    with open(os.path.join(out, "version.json"), "w", encoding="utf-8") as f:
        info = {"version": web_version(), "desktop": version()}
        if has_py:
            # what the estimating engine loads (web-py.js)
            info["estimate"] = True
            info["packages"] = ["sqlite3"]
            # loaded when a tool asks (web-py.js ensure)
            have = [n for n in PYODIDE_OPTIONAL
                    if os.path.isfile(os.path.join(out, "pyodide", n))]
            info["later"] = [{"numpy": "numpy", "opencv_python":
                              "opencv-python", "segno": "segno"}[
                                  n.split("-")[0]] for n in have]
            # pure-Python wheels that aren't Pyodide packages: installed
            # from the file (web-py.js ensure)
            info["wheels"] = {n.split("-")[0]: n for n in have
                              if n.endswith("-py3-none-any.whl")}
        if has_ocr:
            info["ocr"] = True             # web-ocr.js: Make Searchable
        if pairs:
            info["translate"] = pairs      # web-translate.js: the pairs
        json.dump(info, f)
    check_public(out)
    return out


# Our own files in the build are public: no person's name, no account
# (comments included), and no update address.
PRIVATE = re.compile(r"\b(Chief|Jon|jdougherty\w*)\b|r2\.dev|pub-[0-9a-f]{8}")


def check_public(out):
    mine = list(SCRIPTS) + ["index.html", "version.json",
                            os.path.join("pdfjs", "web", "viewer.html")]
    bad = []
    for rel in mine:
        p = os.path.join(out, rel)
        if rel == "pdf-lib.min.js" or not os.path.isfile(p):
            continue
        with open(p, encoding="utf-8", errors="replace") as f:
            for n, line in enumerate(f, 1):
                if PRIVATE.search(line):
                    bad.append(f"{rel}:{n}")
    if bad:
        raise SystemExit("private words in the public web files: "
                         + ", ".join(bad[:10]))


def _sha(path):
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def pyodide_dir():
    return os.environ.get("QS_PYODIDE") or os.path.join(ROOT, "_incoming",
                                                        "pyodide")


# a module the web needs a name from, with nothing private in it: the
# update checker's addresses stay out of the web version
STUBS = {
    "app.updatecheck": 'UPDATE_BASE = ""\nUPDATE_HOST = ""\n',
    # Back Office is a separate desktop program: on the web each of its
    # steps says so (the service windows show it), never a Python error
    "app.backoffice_hook": (
        'MESSAGE = ("Back Office is a desktop program - use the QuantiSheet '
        'desktop app for this.")\n'
        'def _desktop_only(*a, **k):\n'
        '    try:\n'
        '        from app import webqt\n'
        '        webqt.NOTES.append({"kind": "info", "title": "Back Office", '
        '"text": MESSAGE})\n'
        '    except Exception:\n'
        '        pass\n'
        '    raise RuntimeError(MESSAGE)\n'
        'launch_snapshot = launch = write_snapshot = write_given_snapshot = '
        'open_from_window = snapshot = _desktop_only\n'),
}

# never in the web version, whatever the list says
NEVER = ("app.main_window", "app.mw_", "app.viewer", "app.docks", "app.ai.",
         "app.aitakeoff", "app.proposal_ai", "app.secretstore",
         "app.betalicense", "app.packaged", "app.collab", "app.mail",
         "app.sign",
         # the automatic takeoff engines: not in the public web files
         # (Jon, Dec 10 2026: "no code public"), so automatic takeoff is
         # on the desktop only
         "app.autoscale", "app.autocount", "app.autotakeoff",
         "app.autowalls", "app.tradetakeoff", "app.review_queue",
         "app.rerun", "app.civiltakeoff", "app.structural",
         "app.sitework", "app.envelope",
         # the fittings counters are takeoff engines too
         "app.fittings", "app.runfittings",
         "app.label_search", "app.typed_count", "app.floorlayout")


def web_modules():
    """tools/web_modules.txt: the app modules the web version ships."""
    with open(os.path.join(ROOT, "tools", "web_modules.txt"),
              encoding="utf-8") as f:
        mods = [ln.strip() for ln in f if ln.strip() and
                not ln.startswith("#")]
    bad = [m for m in mods if m == "app.ai" or m.startswith(NEVER)]
    if bad:
        raise SystemExit(f"never in the web version: {bad}")
    return mods


def _module_file(mod):
    p = os.path.join(ROOT, *mod.split("."))
    if os.path.isfile(p + ".py"):
        return p + ".py", "/".join(mod.split(".")) + ".pyc"
    if os.path.isfile(os.path.join(p, "__init__.py")):
        return (os.path.join(p, "__init__.py"),
                "/".join(mod.split(".")) + "/__init__.pyc")
    raise SystemExit(f"{mod}: no such module")


COMPILE = r"""
import importlib.util, json, marshal, sys
out = {}
for arc, src, text in json.load(sys.stdin):
    if text is None:
        with open(src, "rb") as f:
            text = f.read().decode("utf-8")
    code = compile(text, arc[:-1], "exec", optimize=2, dont_inherit=True)
    data = (importlib.util.MAGIC_NUMBER + (0).to_bytes(4, "little") +
            (0).to_bytes(8, "little") + marshal.dumps(code))
    out[arc] = data.hex()
json.dump(out, sys.stdout)
"""


def _python313():
    """A Python 3.13 (Pyodide's), to compile with: this one, QS_PY313, or
    python3.13 / py -3.13 on the PATH."""
    if sys.version_info[:2] == (3, 13):
        return [sys.executable]
    if os.environ.get("QS_PY313"):
        return [os.environ["QS_PY313"]]
    for cand in (["python3.13"], ["py", "-3.13"]):
        if shutil.which(cand[0]):
            try:
                v = subprocess.run(cand + ["-c", "import sys; print(sys.version_info[:2])"],
                                   capture_output=True, text=True, timeout=60)
                if v.stdout.strip() == "(3, 13)":
                    return cand
            except (OSError, subprocess.SubprocessError):
                pass
    raise SystemExit("The web version's Python is compiled for Python 3.13 "
                     "(Pyodide's) - none found: install Python 3.13 or set "
                     "QS_PY313. Not built (no source is ever shipped).")


def compiled_modules():
    """{path in app.zip: .pyc bytes}: the listed modules compiled for
    Python 3.13 with docstrings and asserts left out (-OO); no .py file
    and no build path goes in. An unchecked .pyc (no source to compare)."""
    jobs = []
    for mod in web_modules():
        src, arc = _module_file(mod)
        jobs.append([arc, src, STUBS.get(mod)])
    r = subprocess.run(_python313() + ["-I", "-c", COMPILE],
                       input=json.dumps(jobs), capture_output=True, text=True,
                       timeout=600)
    if r.returncode:
        raise SystemExit("couldn't compile the web modules:\n" + r.stderr[-2000:])
    return {k: bytes.fromhex(v) for k, v in json.loads(r.stdout).items()}


def py_files(out):
    """pyodide/ (the checked Pyodide files) and py/app.zip (the modules in
    tools/web_modules.txt, compiled - never the desktop's source) beside
    the page. Without the
    Pyodide files the page still works; Estimate then says it isn't in
    this build."""
    import tarfile
    src = pyodide_dir()
    core = os.path.join(src, PYODIDE_CORE)
    if not os.path.isfile(core):
        print(f"note: {PYODIDE_CORE} isn't in {src} - Estimate and Fill Bid "
              "Form are left out of this build. Put the Pyodide files "
              "there (or set QS_PYODIDE to their folder): "
              f"https://github.com/pyodide/pyodide/releases/download/0.29.5/"
              f"{PYODIDE_CORE} and the wheels listed in PYODIDE_SHA.")
        return False
    dest = os.path.join(out, "pyodide")
    os.makedirs(dest)
    for name, want in PYODIDE_SHA.items():
        p = os.path.join(src, name)
        if _sha(p) != want:
            raise SystemExit(f"{name}: sha256 doesn't match - not built")
    with tarfile.open(core, "r:bz2") as t:
        for m in t.getmembers():
            base = os.path.basename(m.name)
            if m.isfile() and base in CORE_FILES:
                with t.extractfile(m) as f, open(os.path.join(dest, base),
                                                 "wb") as g:
                    shutil.copyfileobj(f, g)
    for name in PYODIDE_OPTIONAL:
        p = os.path.join(src, name)
        if os.path.isfile(p) and _sha(p) != PYODIDE_SHA_OPTIONAL[name]:
            raise SystemExit(f"{name}: sha256 doesn't match - not built")
    for name in list(PYODIDE_SHA) + list(PYODIDE_OPTIONAL):
        if name.endswith(".whl") and os.path.isfile(os.path.join(src, name)):
            shutil.copy2(os.path.join(src, name), dest)
    os.makedirs(os.path.join(out, "py"))
    app = os.path.join(ROOT, "app")
    with zipfile.ZipFile(os.path.join(out, "py", "app.zip"), "w",
                         zipfile.ZIP_DEFLATED) as z:
        for arc, data in compiled_modules().items():
            z.writestr(arc, data)
        for name in APP_DATA:
            full = os.path.join(app, "data", name)
            if os.path.isdir(full):
                for b2, _d2, f2 in os.walk(full):
                    for n2 in sorted(f2):
                        p2 = os.path.join(b2, n2)
                        z.write(p2, os.path.join("app", os.path.relpath(p2,
                                                                        app)))
            elif os.path.isfile(full):
                z.write(full, os.path.join("app", "data", name))
    return True


# Make Searchable (OCR, Dec 8): Tesseract in the browser, from npm's own
# packages (npm pack tesseract.js@7.0.0 tesseract.js-core@7.0.0
# @tesseract.js-data/eng@1.0.0), kept out of git like Pyodide: they come
# from QS_OCR (default _incoming/ocr/), checked against these sha256 (the
# same files as npm's sha512 integrity). Licenses: tesseract.js and
# tesseract.js-core Apache-2.0; the English data is Google's tessdata_best
# (Apache-2.0), integerised by the tesseract.js project (its package says
# MIT). Every file the page loads is here: the page never asks a CDN.
OCR_SHA = {
    "tesseract.js-7.0.0.tgz":
        "9a93bf51c3387f945d10a24bf8b3a4bf2e45c7c7161b8242aafbaf9d3c4b606a",
    "tesseract.js-core-7.0.0.tgz":
        "ba584355515eaff877552022853c0e71f2cb70466e759d1d6940484929718ee0",
    "tesseract.js-data-eng-1.0.0.tgz":
        "c9bddf2e2f0a214ac7918f3f4a3caf45e09ce8674fe26662ae7787ac8927f7bb",
}
# (package, file in it, where it goes under ocr/)
OCR_FILES = (
    ("tesseract.js-7.0.0.tgz", "package/dist/tesseract.min.js",
     "tesseract.min.js"),
    ("tesseract.js-7.0.0.tgz", "package/dist/worker.min.js", "worker.min.js"),
    ("tesseract.js-7.0.0.tgz", "package/LICENSE.md",
     "LICENSE-tesseract.js.txt"),
    # the LSTM-only cores (the English data has no legacy model): with
    # SIMD (current Safari, Chrome, Edge, Firefox) and without
    ("tesseract.js-core-7.0.0.tgz", "package/tesseract-core-simd-lstm.wasm.js",
     "core/tesseract-core-simd-lstm.wasm.js"),
    ("tesseract.js-core-7.0.0.tgz", "package/tesseract-core-lstm.wasm.js",
     "core/tesseract-core-lstm.wasm.js"),
    ("tesseract.js-core-7.0.0.tgz", "package/LICENSE",
     "LICENSE-tesseract.js-core.txt"),
    ("tesseract.js-data-eng-1.0.0.tgz",
     "package/4.0.0_best_int/eng.traineddata.gz", "lang/eng.traineddata.gz"),
)
OCR_NOTICE = """Make Searchable (OCR) in QuantiSheet on the web reads scanned pages
on the device with these, unchanged from npm:

tesseract.js 7.0.0        Apache-2.0   LICENSE-tesseract.js.txt
tesseract.js-core 7.0.0   Apache-2.0   LICENSE-tesseract.js-core.txt
  (Tesseract OCR 5, Apache-2.0, built for WebAssembly)
lang/eng.traineddata.gz   from @tesseract.js-data/eng 1.0.0: Google's
  tessdata_best English model (Apache-2.0,
  https://github.com/tesseract-ocr/tessdata_best), integerised by the
  tesseract.js project
"""


def ocr_dir():
    return os.environ.get("QS_OCR") or os.path.join(ROOT, "_incoming", "ocr")


def ocr_files(out):
    """ocr/ (the checked Tesseract files) beside the page. Without them
    the page still works; Make Searchable then says it isn't in this
    build."""
    import tarfile
    src = ocr_dir()
    if not all(os.path.isfile(os.path.join(src, n)) for n in OCR_SHA):
        print("note: no OCR files in", src, "- Make Searchable left out")
        return False
    for name, want in OCR_SHA.items():
        if _sha(os.path.join(src, name)) != want:
            raise SystemExit(f"{name}: sha256 doesn't match - not built")
    dest = os.path.join(out, "ocr")
    for pkg, member, rel in OCR_FILES:
        with tarfile.open(os.path.join(src, pkg), "r:gz") as t:
            m = t.getmember(member)
            if not m.isfile():
                raise SystemExit(f"{pkg}: {member} isn't a file")
            path = os.path.join(dest, *rel.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with t.extractfile(m) as f, open(path, "wb") as g:
                shutil.copyfileobj(f, g)
    with open(os.path.join(dest, "NOTICE.txt"), "w", encoding="utf-8") as f:
        f.write(OCR_NOTICE)
    return True


# Translate Document (web-translate.js): the Bergamot translator built
# for WebAssembly (npm @browsermt/bergamot-translator 0.4.9, MPL-2.0) and
# Mozilla's Firefox translation models (MPL-2.0), kept out of git like
# Pyodide: they come from QS_TRANSLATE (default _incoming/translate/,
# filled by tools/fetch_translate_models.py) and are checked against the
# sha256 in tools/translate_models.json. The build ships the language
# pairs it finds there (English <-> Spanish by default; about 25 MB for
# each direction of a language). Every file the page loads is here: the
# page never asks another site, and the PDF's words never leave it.
TRANSLATE_FILES = (
    ("package/worker/translator-worker.js", "translator-worker.js"),
    ("package/worker/bergamot-translator-worker.js",
     "bergamot-translator-worker.js"),
    ("package/worker/bergamot-translator-worker.wasm",
     "bergamot-translator-worker.wasm"),
)
TRANSLATE_NOTICE = """Translate Document in QuantiSheet on the web translates on the device
with these, unchanged:

translator-worker.js, bergamot-translator-worker.js and .wasm
  from npm @browsermt/bergamot-translator 0.4.9, Mozilla Public License
  2.0. Source: https://github.com/browsermt/bergamot-translator
models/
  Mozilla's Firefox translation models, Mozilla Public License 2.0.
  Source: https://github.com/mozilla/translations (the files are the
  released models listed in tools/translate_models.json of QuantiSheet's
  source)

The Mozilla Public License 2.0: https://www.mozilla.org/MPL/2.0/
"""


def translate_dir():
    return os.environ.get("QS_TRANSLATE") or os.path.join(
        ROOT, "_incoming", "translate")


def translate_manifest():
    with open(os.path.join(ROOT, "tools", "translate_models.json"),
              encoding="utf-8") as f:
        return json.load(f)


def translate_files(out):
    """translate/ (the checked engine and the language pairs found)
    beside the page; returns the pairs, such as ["en-es", "es-en"].
    Without them the page still works; Translate Document then says it
    isn't in this build."""
    import tarfile
    src, man = translate_dir(), translate_manifest()
    eng = os.path.join(src, man["engine"]["name"])
    if not os.path.isfile(eng):
        print("note: no translation files in", src,
              "- Translate Document left out")
        return []
    if _sha(eng) != man["engine"]["sha256"]:
        raise SystemExit(f"{man['engine']['name']}: sha256 doesn't match "
                         "- not built")
    pairs, listing = [], {}
    for pair, info in man["pairs"].items():
        files = [os.path.join(src, "models", pair, f["name"])
                 for f in info["files"]]
        if not all(os.path.isfile(p) for p in files):
            continue
        for p, f in zip(files, info["files"]):
            if _sha(p) != f["sha256"]:
                raise SystemExit(f"{pair}/{f['name']}: sha256 doesn't "
                                 "match - not built")
        pairs.append(pair)
        listing[pair] = [{"kind": f["kind"], "name": f["name"],
                          "bytes": f["bytes"]} for f in info["files"]]
    if not pairs:
        print("note: no language models in", src,
              "- Translate Document left out")
        return []
    dest = os.path.join(out, "translate")
    os.makedirs(dest, exist_ok=True)
    with tarfile.open(eng, "r:gz") as t:
        for member, rel in TRANSLATE_FILES:
            m = t.getmember(member)
            if not m.isfile():
                raise SystemExit(f"{member} isn't a file")
            with t.extractfile(m) as f, open(os.path.join(dest, rel),
                                             "wb") as g:
                shutil.copyfileobj(f, g)
    for pair in pairs:
        os.makedirs(os.path.join(dest, "models", pair))
        for f in man["pairs"][pair]["files"]:
            shutil.copy2(os.path.join(src, "models", pair, f["name"]),
                         os.path.join(dest, "models", pair, f["name"]))
    with open(os.path.join(dest, "models.json"), "w", encoding="utf-8") as f:
        json.dump({"languages": man["languages"], "pairs": listing}, f)
    with open(os.path.join(dest, "NOTICE.txt"), "w", encoding="utf-8") as f:
        f.write(TRANSLATE_NOTICE)
    return pairs


def zip_it(out):
    rel = os.path.join(ROOT, "release", "web")
    os.makedirs(rel, exist_ok=True)
    path = os.path.join(rel, f"quantisheet-web-{web_version()}.zip")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for base, _dirs, files in os.walk(out):
            for name in sorted(files):
                full = os.path.join(base, name)
                z.write(full, os.path.relpath(full, out))
    return path


def main(argv):
    if "--no-estimate" in argv:          # a build without the engine
        argv = [a for a in argv if a != "--no-estimate"]
        os.environ["QS_PYODIDE"] = os.path.join(ROOT, "_no_pyodide_")
    if "--stage" in argv:                # a test build: --stage w6s
        k = argv.index("--stage")
        os.environ["QS_WEB_STAGE"] = argv[k + 1]
        argv = argv[:k] + argv[k + 2:]
    out = argv[0] if argv else os.path.join(ROOT, "web_app", "dist")
    build(out)
    size = sum(os.path.getsize(os.path.join(b, f))
               for b, _d, fs in os.walk(out) for f in fs)
    print("built", out, f"({size / 1e6:.1f} MB)")
    print("zip:", zip_it(out))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
