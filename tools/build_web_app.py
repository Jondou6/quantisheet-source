"""Build QuantiSheet on the web (Dec 1, Jon: a web version for phones and
tablets, to live on quantisheet.com) as a folder of plain files any web
host can serve, and a .zip of it.

    python tools/build_web_app.py [OUT_DIR] [--no-estimate] [--no-check]

The deploy check (tools/web_test/deploy_check.js) runs on every build
before the zip is made; a build that fails it is not zipped.

OUT_DIR (default web_app/dist) gets:
    index.html           the viewer itself, for /app/ (indexed; the
                         viewer page under pdfjs/web/ is noindex and
                         names /app/ as canonical)
    pdfjs/build, web     Mozilla's PDF.js 4.10.38 (Apache-2.0), the same
                         copy the browser add-on carries
    takeoff.js           the add-on's takeoff column (shared file)
    web-qs.js            this web version's own page script
    sample/practice-floor-plan.pdf
                         a made-up floor plan at 1/4" = 1'-0" for Try
                         Sample Floor Plan on the first screen
    web-brand.js         the website's brand strip: logo and home link,
                         Get the app (/#platforms), the platforms line
                         (not inside the phone and tablet apps)
    web-edit.js          full PDF editing (text, white-out, redact, shapes,
                         pages), with pdf-lib.min.js (pdf-lib 1.17.1, MIT)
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
    web-formcalc.js      form calculations and number formats worked out
                         without running any script in the PDF
    web-protect.js       Password & Split: password protect, remove
                         security, split and extract (the desktop's code)
    web-bidprep.js       Bid Prep: the spec book's bid forms, insurance,
                         LDs, builder's risk, allowances, alternates and
                         unit prices with their pages; clickable contents
and release/web/quantisheet-web-<version>.zip beside it.

Nothing in it talks to a server: the PDF is opened from the device and
stays there.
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
SCRIPTS = ("pdf-lib.min.js", "web-qs.js", "web-brand.js", "takeoff.js", "web-edit.js",
           "web-redact.js", "web-jobs.js", "web-py.js", "web-estimate.js", "web-bid.js",
           "web-calc.js", "web-pdf.js", "web-bidprep.js",
           "web-sign.js", "web-phone.js", "web-tablet.js",
           "web-ocr.js", "web-protect.js", "web-formcalc.js")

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
# /app/ is the viewer itself (Dec 11: a meta-refresh stub there was a page
# search engines skipped). The same page as pdfjs/web/viewer.html with a
# <base> so its relative addresses (../build/pdf.mjs, viewer.css,
# ../../web-qs.js) still reach pdfjs/web/; the base is relative, so the
# folder works wherever it is served (/app/ on quantisheet.com, / in the
# tests and inside the phone and tablet apps). Its own title and
# description, and the only page of the two that search engines index.
INDEX_TITLE = ("QuantiSheet on the web: plan takeoff and PDF tools in your "
               "browser")
INDEX_DESCRIPTION = (
    "QuantiSheet on the web: open a construction plan PDF in your browser, "
    "set the scale and measure lengths, areas and counts, or edit, sign and "
    "fill in a PDF. Your file stays on your device.")
CANONICAL = "https://quantisheet.com/app/"
NOSCRIPT = ('<noscript><p>QuantiSheet on the web needs JavaScript. '
            '<a href="/">Go to quantisheet.com</a>.</p></noscript>')


# The web stage (Jon's order, Dec 1: W1 editing, W2 jobs, W3 estimate, W4
# bid tools, W5 the rest; W6 the phone and iPad layouts, web-phone.js and
# web-tablet.js). Part of the
# web version's own number, so each stage is a new number even when the
# desktop's hasn't moved.
WEB_STAGE = "w7b"  # w7a + PDF Tools > Pages > Print Check (preflight for print, Fix and Make PDF/X)
# w7a: w6z + the Tool Chest in the takeoff column (Dec 11)
# w6z: w6y + form math (forms work out their totals; PDF Tools > Form Math makes a calculated field) and PDF Tools > Pages > Save as Word
# w6y: w6x + Try Sample Floor Plan on the first screen
# w6x: w6w + the assembly builder (Trade Packs, Parts Library, Import PlanSwift)
# w6w: w6v + /app/ is the viewer itself (indexed), the brand strip (web-brand.js); was w6u (a phone starts on its main tools, not in Edit) + Calculators on the first screen, beside Service tools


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
    # pdfjs/web/viewer.html is the same page as /app/: not indexed itself,
    # and it names /app/ as the one address to show
    text = text.replace(
        "<title>QuantiSheet</title>",
        "<title>QuantiSheet</title>\n"
        '    <meta name="robots" content="noindex, follow">\n'
        f'    <link rel="canonical" href="{CANONICAL}">', 1)
    return text


def index_page(viewer):
    """/app/ itself: the viewer page (viewer_page's result) with a <base>
    to pdfjs/web/, a real title and description, indexed, and a line for
    a browser without JavaScript. Mozilla's licence block stays as it is."""
    text = viewer
    meta = '<meta charset="utf-8">'
    if meta not in text or "<body" not in text:
        raise SystemExit("viewer.html: no charset line or body; update "
                         "build_web_app.py")
    text = text.replace(meta, meta + '\n    <base href="pdfjs/web/">', 1)
    text = text.replace("<title>QuantiSheet</title>",
                        f"<title>{INDEX_TITLE}</title>\n"
                        f'    <meta name="description" content="{INDEX_DESCRIPTION}">', 1)
    text = text.replace('<meta name="robots" content="noindex, follow">',
                        '<meta name="robots" content="index, follow">', 1)
    start = text.index("<body")
    end = text.index(">", start) + 1
    text = text[:end] + "\n    " + NOSCRIPT + text[end:]
    return text


# The practice drawing (Dec 11, approved by Jon: "Try Sample Floor Plan" on
# the first screen). A made-up one-storey floor plan at 1/4" = 1'-0" (18
# points to the foot) on a Letter sheet, written here byte by byte (no
# library needed). The page opens it with that scale set (web-qs.js).
SAMPLE_PPF = 18                  # points per foot at 1/4" = 1'-0"
SAMPLE_ORIGIN = (60, 150)        # the building's bottom-left corner
SAMPLE_SIZE = (36, 22)           # feet: living room 20 x 22, bedroom
                                 # 16 x 12, office 16 x 10


def _pdf_text(x, y, size, text):
    t = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    return f"BT /F1 {size} Tf {x} {y} Td ({t}) Tj ET\n"


def sample_plan_pdf():
    f = SAMPLE_PPF
    x0, y0 = SAMPLE_ORIGIN
    w, h = SAMPLE_SIZE[0] * f, SAMPLE_SIZE[1] * f
    x1, y1 = x0 + w, y0 + h
    xp = x0 + 20 * f                  # the partition 20 ft in
    yp = y0 + 12 * f                  # bedroom / office wall
    c = ""
    c += f"4 w {x0} {y0} m {x1} {y0} l {x1} {y1} l {x0} {y1} l h S\n"
    c += f"2 w {xp} {y0} m {xp} {y1} l S {xp} {yp} m {x1} {yp} l S\n"
    # dimension strings: 36' over the top, 22' up the left side
    c += f"0.5 w {x0} {y1 + 24} m {x1} {y1 + 24} l S "
    c += f"{x0} {y1 + 18} m {x0} {y1 + 30} l S {x1} {y1 + 18} m {x1} {y1 + 30} l S\n"
    c += f"{x0 - 24} {y0} m {x0 - 24} {y1} l S "
    c += f"{x0 - 30} {y0} m {x0 - 18} {y0} l S {x0 - 30} {y1} m {x0 - 18} {y1} l S\n"
    c += _pdf_text((x0 + x1) / 2 - 18, y1 + 28, 10, "36'-0\"")
    c += _pdf_text(x0 - 54, (y0 + y1) / 2, 10, "22'-0\"")
    c += _pdf_text(x0 + 110, y0 + 210, 14, "LIVING ROOM")
    c += _pdf_text(x0 + 116, y0 + 192, 10, "20'-0\" x 22'-0\"")
    c += _pdf_text(xp + 100, y0 + 110, 14, "BEDROOM")
    c += _pdf_text(xp + 92, y0 + 92, 10, "16'-0\" x 12'-0\"")
    c += _pdf_text(xp + 104, yp + 86, 14, "OFFICE")
    c += _pdf_text(xp + 92, yp + 68, 10, "16'-0\" x 10'-0\"")
    # title block
    c += f"1 w 456 24 m 756 24 l 756 110 l 456 110 l h S\n"
    c += _pdf_text(466, 90, 13, "PRACTICE DRAWING - MADE UP")
    c += _pdf_text(466, 72, 9, "Not a real building. For trying QuantiSheet.")
    c += _pdf_text(466, 56, 9, "A-101  FLOOR PLAN")
    c += _pdf_text(466, 36, 11, "SCALE: 1/4\" = 1'-0\"")
    body = c.encode("latin-1")
    objs = [b"<</Type/Catalog/Pages 2 0 R>>",
            b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
            b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 792 612]/Contents 4 0 R"
            b"/Resources<</Font<</F1 5 0 R>>>>>>",
            b"<</Length " + str(len(body)).encode() + b">>stream\n" + body +
            b"\nendstream",
            b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica"
            b"/Encoding/WinAnsiEncoding>>",
            b"<</Title(Practice floor plan - made up)/Producer(QuantiSheet)>>"]
    out = bytearray(b"%PDF-1.4\n")
    offs = []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += f"{i} 0 obj".encode() + o + b"endobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for o in offs:
        out += f"{o:010d} 00000 n \n".encode()
    out += (f"trailer<</Size {len(objs) + 1}/Root 1 0 R/Info 6 0 R>>\n"
            f"startxref\n{xref}\n%%EOF\n").encode()
    return bytes(out)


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
    for name in ("web-qs.js", "web-brand.js", "web-edit.js", "web-redact.js", "web-jobs.js",
                 "web-py.js",
                 "web-estimate.js", "web-bid.js", "web-calc.js", "web-pdf.js",
                 "web-bidprep.js",
                 "web-sign.js",
                 "web-phone.js", "web-tablet.js", "web-ocr.js",
                 "web-protect.js", "web-formcalc.js",
                 "pdf-lib.min.js",
                 "pdf-lib.LICENSE.md"):
        shutil.copy2(os.path.join(ROOT, "web_app", name), out)
    os.makedirs(os.path.join(out, "sample"))
    with open(os.path.join(out, "sample", "practice-floor-plan.pdf"),
              "wb") as f:
        f.write(sample_plan_pdf())
    has_py = py_files(out)
    has_ocr = has_py and ocr_files(out)
    with open(os.path.join(out, "index.html"), "w", encoding="utf-8",
              newline="\n") as f:
        f.write(index_page(text))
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
         "app.sign")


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
    check = "--no-check" not in argv     # (a quick local build only)
    argv = [a for a in argv if a != "--no-check"]
    out = argv[0] if argv else os.path.join(ROOT, "web_app", "dist")
    build(out)
    size = sum(os.path.getsize(os.path.join(b, f))
               for b, _d, fs in os.walk(out) for f in fs)
    print("built", out, f"({size / 1e6:.1f} MB)")
    if check:
        deploy_check(out)
    else:
        print("note: --no-check: the deploy check didn't run - this build "
              "is not to go live")
    print("zip:", zip_it(out))
    return 0


def deploy_check(out):
    """tools/web_test/deploy_check.js (Dec 11): /app/ served with the site's
    /app/ security policy opens a PDF with no violation, the Python engine
    reaches ready, and a 30 ft line calibrates and measures 30.00 ft at
    page-fit, 75% and 200% on mixed sheet sizes. No zip when it fails."""
    node = shutil.which("node")
    if not node:
        raise SystemExit("the deploy check needs Node.js and Playwright "
                         "(npm i playwright): not zipped. --no-check skips "
                         "it for a local build that won't go live.")
    cmd = [node, os.path.join(ROOT, "tools", "web_test", "deploy_check.js"),
           out]
    with open(os.path.join(out, "version.json"), encoding="utf-8") as f:
        if not json.load(f).get("estimate") and os.environ.get(
                "QS_PYODIDE", "").endswith("_no_pyodide_"):
            cmd.append("--no-engine")
    r = subprocess.run(cmd, cwd=ROOT)
    if r.returncode:
        raise SystemExit("the deploy check failed (above): not zipped, not "
                         "to go live")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
