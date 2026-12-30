"""QuantiSheet on the web (Dec 1, Jon: a web version for phones and tablets,
to live on quantisheet.com). The page runs in a phone's browser; these
check the build and the page script without one (tools/web_test/run.js
plays it in a phone-sized browser)."""
import importlib.util
import json
import os
import re
import zipfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _tool():
    spec = importlib.util.spec_from_file_location(
        "build_web_app", os.path.join(ROOT, "tools", "build_web_app.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _has_py313():
    try:
        _tool()._python313()
        return True
    except SystemExit:
        return False


@pytest.fixture(autouse=True)
def _no_engine_without_py313(monkeypatch, tmp_path):
    """The web engine (py/app.zip) is compiled for Python 3.13 (Pyodide's);
    where there's none (Jon's PC has 3.12) these build checks leave the
    engine out, as a build without the Pyodide files does."""
    if not _has_py313():
        monkeypatch.setenv("QS_PYODIDE", str(tmp_path / "no-pyodide-here"))


def _read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def test_the_build_swaps_in_the_web_scripts(tmp_path):
    tool = _tool()
    out = tool.build(str(tmp_path / "dist"))
    viewer = _read(out, "pdfjs", "web", "viewer.html")
    assert "web-qs.js" in viewer and "takeoff.js" in viewer
    # the add-on's own scripts (they talk to the add-on) are left out
    assert "viewer-qs.js" not in viewer and "core.js\"" not in viewer
    assert "<title>QuantiSheet</title>" in viewer
    for name in ("index.html", "takeoff.js", "web-qs.js", "web-edit.js",
                 "web-redact.js", "web-jobs.js", "pdf-lib.min.js", "pdf-lib.LICENSE.md",
                 "version.json"):
        assert os.path.isfile(os.path.join(out, name)), name
    with open(os.path.join(out, "version.json"), encoding="utf-8") as f:
        assert json.load(f)["version"] == tool.web_version()
    # the shared takeoff column is the add-on's, unchanged
    assert _read(out, "takeoff.js") == _read("browser_extension", "takeoff.js")


def test_the_add_on_viewer_still_has_the_lines_the_build_replaces():
    assert _tool().OLD_LINES in _read("browser_extension", "pdfjs", "web",
                                      "viewer.html")


def test_the_web_page_sends_nothing_anywhere():
    js = _read("web_app", "web-qs.js")
    # the one address in it: the source code link (AGPL-3.0, w6l), a link
    # the person taps, never fetched
    src = 'const SOURCE_URL = "https://github.com/Jondou6/quantisheet-source";'
    assert js.count(src) == 1
    js = js.replace(src, "")
    # and the Terms of Use (Dec 28), also a link the person taps
    terms = 'const TERMS_URL = "https://quantisheet.com/terms.html";'
    assert js.count(terms) == 1
    js = js.replace(terms, "")
    # and QuantiSuite on the first screen (Dec 29), links the person taps
    suite = 'const SUITE_URL = "https://quantisuite.com/";'
    assert js.count(suite) == 1
    js = js.replace(suite, "")
    for word in ("fetch(", "XMLHttpRequest", "sendBeacon", "WebSocket",
                 "chrome.runtime", "http://", "https://"):
        assert word not in js, word
    assert "Nothing is uploaded" in js
    # PDF.js is told not to open a sample file or run a PDF's scripts
    assert "defaultUrl" in js and "enableScripting" in js


def test_the_csv_holds_quantities_only_and_is_safe_in_a_spreadsheet():
    js = _read("web_app", "web-qs.js")
    assert re.search(r"function csvCell", js)
    # a cell starting = + - @ is made plain text (formula-safe)
    assert "=+\\-@" in js or "[=+\\-@" in js
    for word in ("price", "cost", "$"):
        assert word not in js.lower().split("csvtext")[1][:600], word


def test_finger_taps_reach_further_for_a_line_end():
    t = _read("browser_extension", "takeoff.js")
    assert 'e.pointerType === "touch" ? 12 : 9' in t
    assert "window.QS_WEB" in t and "window.QSTakeoff" in t


def test_the_pdf_can_be_edited_and_saved_on_any_screen():
    """Dec 1 (Jon): "at quantisheet.com/app we need to be able to edit the
    pdf" - PDF.js's own editing tools, shown on a phone with Edit, and
    Save PDF writes the edits into the downloaded PDF."""
    js = _read("web_app", "web-qs.js")
    assert 'o.set("annotationEditorMode", 0)' in js
    assert "qsWebEdit" in js and "qsWebSavePdf" in js
    assert "body.qsEditing #editorModeButtons{display:flex!important}" in js
    assert "app.downloadOrSave()" in js
    t = _read("browser_extension", "takeoff.js")
    assert '"switchannotationeditormode"' in t and "stop: () =>" in t


def test_full_editing_ships_with_its_library_and_fresh_script_tags(tmp_path):
    """Dec 1 (Jon, via Chief): change and delete the PDF's own words, move
    text, white-out, redact, shapes, page tools, Save PDF keeping it all -
    web-edit.js with pdf-lib (MIT). Each script tag carries ?v=<version>
    so a browser holding an older copy fetches the new one."""
    tool = _tool()
    out = tool.build(str(tmp_path / "dist"))
    viewer = _read(out, "pdfjs", "web", "viewer.html")
    v = tool.web_version()
    for name in ("pdf-lib.min.js", "web-qs.js", "takeoff.js", "web-edit.js"):
        assert f'src="../../{name}?v={v}"' in viewer, name
    lic = _read(out, "pdf-lib.LICENSE.md")
    assert "MIT" in lic or "Permission is hereby granted" in lic
    js = _read("web_app", "web-edit.js").replace(
        '"http://www.w3.org/2000/svg"', "SVG_NAMESPACE")
    for word in ("fetch(", "XMLHttpRequest", "sendBeacon", "WebSocket",
                 "http://", "https://"):
        assert word not in js, word
    for want in ("removeRuns", "applyPages", "flatten", "remapPages",
                 '"whiteout"', '"redact"', '"ellipse"', '"arrow"'):
        assert want in js, want
    # Chief's live-site fixes are kept in the source
    qs = _read("web_app", "web-qs.js")
    for want in (".toolbar{z-index:100003!important}", "function stopTakeoff",
                 "function editClicked", "Open a PDF first",
                 "@media (min-width: 700px) and (max-width: 959px)"):
        assert want in qs, want


def test_jobs_are_the_pdf_itself_and_stay_in_this_browser():
    """Web stage W2 (Dec 1): Save Job downloads the PDF with the takeoff
    inside (quantisheet_webmarks.json, the name app/webmarks.py takes in
    on open); the desktop's own takeoff in a PDF is read; recent jobs are
    kept in this browser's IndexedDB, never uploaded."""
    js = _read("web_app", "web-jobs.js")
    assert 'const EMB = "quantisheet_webmarks.json"' in js
    from app import webmarks
    assert webmarks.EMBEDDED == "quantisheet_webmarks.json"
    assert '"Takeoff:"' in js and '"quantisheet_scale.json"' in js
    assert "indexedDB.open" in js
    for word in ("fetch(", "XMLHttpRequest", "sendBeacon", "WebSocket",
                 "http://", "https://"):
        assert word not in js, word
    t = _read("browser_extension", "takeoff.js")
    assert "function load(d, how)" in t and 'k.startsWith("qs-takeoff:file:")' in t


def test_a_phone_opens_a_pdf_without_the_outline_over_it():
    """Chief, Dec 1: on a phone a PDF with bookmarks opened with PDF.js's
    outline sidebar covering the page."""
    js = _read("web_app", "web-qs.js")
    assert 'o.set("sidebarViewOnLoad", 0)' in js
    assert 'matchMedia("(max-width: 699px)").matches' in js


def test_the_calculators_ship_and_send_nothing(tmp_path):
    """Web stage W5 (Dec 1, Jon: "Build stage 5"): the desktop's own
    Calculators dialog runs in the browser (app/webqt.py stands in for the
    Qt widgets); its result HTML is shown with only bold, italics, line
    breaks and the OK / OVER colors kept."""
    tool = _tool()
    assert "web-calc.js" in tool.SCRIPTS
    out = tool.build(str(tmp_path / "dist"))
    assert os.path.isfile(os.path.join(out, "web-calc.js"))
    js = _read("web_app", "web-calc.js")
    for word in ("fetch(", "XMLHttpRequest", "sendBeacon", "WebSocket",
                 "http://", "https://"):
        assert word not in js, word
    assert "function safeHtml" in js and '"calc_add"' in js
    assert "Calculators…" in _read("web_app", "web-estimate.js")


def test_the_phone_layout_ships_and_sends_nothing(tmp_path):
    """Web stage W6: on a phone the website's tools, in the website's
    order, sit in touch-sized bars (web-phone.js); nothing in it talks to a
    server, and the web version's number says W6."""
    tool = _tool()
    assert "web-phone.js" in tool.SCRIPTS
    # the phone layout came in stage w6; every later stage keeps it (w7a: Dec 11)
    assert int(re.match(r"w(\d+)", tool.WEB_STAGE).group(1)) >= 6
    out = tool.build(str(tmp_path / "dist"))
    assert os.path.isfile(os.path.join(out, "web-phone.js"))
    with open(os.path.join(out, "pdfjs", "web", "viewer.html"), encoding="utf-8") as f:
        assert "web-phone.js?v=" in f.read()
    js = _read("web_app", "web-phone.js")
    for word in ("fetch(", "XMLHttpRequest", "sendBeacon", "WebSocket",
                 "http://", "https://"):
        assert word not in js, word
    order = ["qsWebOpen", "qsWebEdit", "qsWebSavePdf", "qsWebSign", "qsTakeoffBtn",
             "qsWebEstimate", "qsWebService", "qsWebBid", "qsWebCalc"]
    assert '"' + '", "'.join(order[:5]) + '",' in js
    assert "max-width: 699px" in js
    # the iPad layout, and the page reaching under the home bar
    assert "web-tablet.js" in tool.SCRIPTS
    tab = _read("web_app", "web-tablet.js")
    for word in ("fetch(", "XMLHttpRequest", "sendBeacon", "WebSocket", "http://", "https://"):
        assert word not in tab, word
    with open(os.path.join(out, "pdfjs", "web", "viewer.html"), encoding="utf-8") as f:
        assert "viewport-fit=cover" in f.read()


def test_a_phone_picks_words_with_handles_before_typing():
    """Chief's iPhone list, item 11 (Dec 6): changing the PDF's own words
    on a phone. A tap picks the words (a finger's width of reach), with a
    box, a handle at each corner, and Edit / Delete; the box drags the
    words, a corner sizes them, a tap on it types in a 16 px+ box focused
    in the tap (an iPhone opens its keyboard only then). One finger still
    scrolls with Text on. Played for real by tools/web_test/
    phone_words_run.js; the website (a wide screen) is as before."""
    js = _read("web_app", "web-edit.js")
    for word in ("function phoneTap", "function pickBox", "qsWordSel", "qsWordMenu",
                 '["nw", "ne", "sw", "se"]', '"manipulation"', "16 / fs",
                 'box.addEventListener("click"'):
        assert word in js, word
    for word in ("fetch(", "XMLHttpRequest", "sendBeacon", "WebSocket"):
        assert word not in js, word
    run = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "tools", "web_test", "phone_words_run.js")
    assert os.path.isfile(run)


def test_fill_and_sign_ships_with_the_desktop_tools_and_sends_nothing(tmp_path):
    """Fill & Sign on the web (web-sign.js): the desktop's Fill & Sign tools
    in the desktop's order; the drawn signature stays in this browser
    (nothing in it talks to a server); Save PDF writes the ink in."""
    tool = _tool()
    assert "web-sign.js" in tool.SCRIPTS
    assert tool.SCRIPTS.index("web-sign.js") < tool.SCRIPTS.index("web-phone.js")
    out = tool.build(str(tmp_path / "dist"))
    assert os.path.isfile(os.path.join(out, "web-sign.js"))
    with open(os.path.join(out, "pdfjs", "web", "viewer.html"), encoding="utf-8") as f:
        assert "web-sign.js?v=" in f.read()
    js = _read("web_app", "web-sign.js")
    for word in ("fetch(", "XMLHttpRequest", "sendBeacon", "WebSocket",
                 "http://", "https://"):
        assert word not in js, word
    labels = ['"Signature"', '"Initials"', '"Fill Text"', '"Check Mark"', '"Date"']
    at = [js.index(x) for x in labels]
    assert at == sorted(at)
    # the same names and order as the desktop's Fill & Sign tools
    mw = _read("app", "main_window.py")
    desk = [mw.index('("Fill & Sign", ' + x) for x in labels]
    assert desk == sorted(desk)
    edit = _read("web_app", "web-edit.js")
    assert 'kind === "ink"' in edit and "inkOps(page, s)" in edit


def test_the_web_engine_is_only_the_listed_modules_compiled(tmp_path):
    """Jon, Dec 2 (via Chief): py/app.zip is public, so it must not hold the
    desktop's source - only the modules the web needs (tools/
    web_modules.txt), compiled for Python 3.13, docstrings out; no main
    window, no AI, no licensing; the update checker is a stub without its
    addresses."""
    tool = _tool()
    mods = tool.web_modules()
    assert "app.webapi" in mods and "app.main_window" not in mods
    assert not [m for m in mods if m == "app.ai" or m.startswith(tool.NEVER)]
    if not _has_py313() or not os.path.isfile(os.path.join(
            tool.pyodide_dir(), tool.PYODIDE_CORE)):
        pytest.skip("needs Python 3.13 and the Pyodide files")
    out = tool.build(str(tmp_path / "dist"))
    z = zipfile.ZipFile(os.path.join(out, "py", "app.zip"))
    names = z.namelist()
    assert not [n for n in names if n.endswith(".py")]
    pyc = [n for n in names if n.endswith(".pyc")]
    assert len(pyc) == len(mods)
    import importlib.util as iu
    assert all(z.read(n)[:4] == z.read(pyc[0])[:4] for n in pyc)
    stub = z.read("app/updatecheck.pyc")
    assert b"r2.dev" not in stub and b"pub-" not in stub
    for n in pyc:
        data = z.read(n)
        assert b"r2.dev" not in data and b"Chief" not in data, n


def test_the_public_web_files_carry_no_names(tmp_path):
    """Chief, Dec 2: the live takeoff.js had comments naming people. The
    build refuses a public file of ours with a name, an account or an
    update address in it."""
    tool = _tool()
    out = tool.build(str(tmp_path / "dist"))      # clean now
    p = os.path.join(out, "web-qs.js")
    with open(p, "a", encoding="utf-8") as f:
        f.write("\n// found by Chief\n")
    with pytest.raises(SystemExit) as e:
        tool.check_public(out)
    assert "web-qs.js" in str(e.value)


def test_make_searchable_ships_with_its_engine_and_asks_no_cdn(tmp_path, monkeypatch):
    """Make Searchable (OCR) on the web (web-ocr.js, Dec 8): Tesseract
    (tesseract.js 7, Apache-2.0) from the build's own ocr/ folder - every
    path is given, so nothing comes from a CDN - and the desktop's OCR
    code (app/webapi_ocr.py) for the PDF. Without the OCR files the build
    still works and says the tool isn't in it. (tools/web_test/ocr_run.js
    plays it on a desktop, iPad and iPhone; ocr_webkit_run.py in WebKit.)"""
    tool = _tool()
    assert "web-ocr.js" in tool.SCRIPTS
    assert {"app.webapi_ocr", "app.pdfcore", "app.ocr",
            "app.ocr_engine"} <= set(tool.web_modules())
    monkeypatch.setenv("QS_OCR", str(tmp_path / "none"))
    out = tool.build(str(tmp_path / "dist"))
    assert os.path.isfile(os.path.join(out, "web-ocr.js"))
    assert not os.path.isdir(os.path.join(out, "ocr"))
    with open(os.path.join(out, "version.json"), encoding="utf-8") as f:
        assert "ocr" not in json.load(f)
    with open(os.path.join(out, "pdfjs", "web", "viewer.html"), encoding="utf-8") as f:
        assert "web-ocr.js?v=" in f.read()
    js = _read("web_app", "web-ocr.js")
    for word in ("XMLHttpRequest", "sendBeacon", "WebSocket", "localStorage",
                 "http://", "https://", "cdn"):
        assert word not in js, word
    # the three places tesseract.js would otherwise fetch from a CDN
    for word in ("workerPath:", "corePath:", "langPath:", 'cacheMethod: "none"'):
        assert word in js, word
    # a second reader checks before the open PDF is replaced; pages are
    # marked; a page with nothing readable is said to be unread
    assert "secondCheck(" in js and "Text read by OCR" in js
    assert "still can't" in js
    # the engine's files are pinned, and only LSTM cores + English ship
    assert len(tool.OCR_SHA) == 3 and all(len(v) == 64 for v in tool.OCR_SHA.values())
    rels = [r for _p, _m, r in tool.OCR_FILES]
    assert "lang/eng.traineddata.gz" in rels and "LICENSE-tesseract.js.txt" in rels
    assert "LICENSE-tesseract.js-core.txt" in rels
def test_password_and_split_ship_and_send_nothing(tmp_path):
    """Password & Split on the web (web-protect.js, Dec 8): the desktop's
    Password Protect, Remove Security, Split and Extract (app/
    webapi_protect.py, in the engine's module list); the page sends
    nothing anywhere and checks each file with PDF.js before saving it
    (tools/web_test/protect_run.js plays it on a desktop, iPad and
    iPhone)."""
    tool = _tool()
    assert "web-protect.js" in tool.SCRIPTS
    assert tool.SCRIPTS.index("web-protect.js") > tool.SCRIPTS.index("web-tablet.js")
    assert {"app.webapi_protect", "app.pdfcore2"} <= set(tool.web_modules())
    out = tool.build(str(tmp_path / "dist"))
    assert os.path.isfile(os.path.join(out, "web-protect.js"))
    with open(os.path.join(out, "pdfjs", "web", "viewer.html"), encoding="utf-8") as f:
        assert "web-protect.js?v=" in f.read()
    js = _read("web_app", "web-protect.js")
    for word in ("fetch(", "XMLHttpRequest", "sendBeacon", "WebSocket",
                 "localStorage", "http://", "https://"):
        assert word not in js, word
    # a second reader checks before any download; passwords aren't kept
    assert "checkProtected(" in js and "checkPart(" in js
    assert 'py.globals.set("_qs_args", "")' in js


def test_pages_has_extract_for_the_ticked_pages():
    """Extract in the Pages window (Dec 9): each page has a tick, and
    Extract saves the ticked pages as a new PDF through the desktop's
    code (extract_picked), checked by PDF.js before the download
    (tools/web_test/extract_run.js plays it on a desktop, iPad and
    iPhone)."""
    edit = _read("web_app", "web-edit.js")
    assert "label.tick" in edit and "QSEdit.pagesPicked" in edit
    js = _read("web_app", "web-protect.js")
    assert 'x.dataset.a = "qsextract"' in js
    assert 'call("extract_picked"' in js and "checkPart(out, src" in js
    from app import webapi
    assert "extract_picked" in webapi.CALLS



def test_app_is_the_viewer_itself_and_only_it_is_indexed(tmp_path):
    """Dec 11 (chief, live on quantisheet.com/app/ since 4:10 PM ET): /app/
    is the viewer page, not a meta-refresh stub; it has its own title,
    description and a line for no JavaScript, and was the one indexed
    page. The viewer under pdfjs/web/ is noindex and names /app/. Dec 29
    (chief): /app/ itself is noindex, nofollow, as the site's header says."""
    out = _tool().build(str(tmp_path / "dist"))
    index = _read(out, "index.html")
    viewer = _read(out, "pdfjs", "web", "viewer.html")
    assert "http-equiv=\"refresh\"" not in index
    canon = '<link rel="canonical" href="https://quantisheet.com/app/">'
    assert canon in index and canon in viewer
    # Dec 29 (chief): /app/ is not indexed either, matching the site's
    # X-Robots-Tag for /app/ (noindex, nofollow)
    assert '<meta name="robots" content="noindex, nofollow">' in index
    assert "index, follow" not in index.replace("noindex, follow", "")
    assert '<meta name="robots" content="noindex, follow">' in viewer
    # the base comes right after the charset; relative, so the same folder
    # works at /app/, at / and inside the phone and tablet apps
    assert '<meta charset="utf-8">\n    <base href="pdfjs/web/">' in index
    assert "<base" not in viewer
    assert "<title>QuantiSheet on the web: plan takeoff" in index
    assert '<meta name="description" content="QuantiSheet on the web:' in index
    assert "<noscript><p>QuantiSheet on the web needs JavaScript." in index
    # Mozilla's licence block and the Adobe CMap notice stay as they are
    for page in (index, viewer):
        assert "Copyright 2012 Mozilla Foundation" in page
        assert "Copyright 1990-2015 Adobe Systems Incorporated." in page
    # everything else is the viewer's own page, line for line
    def rest(t):
        return [ln for ln in t.splitlines() if not any(
            k in ln for k in ("<base", "<title>", "robots", "description",
                              "<noscript>"))]
    assert rest(index) == rest(viewer)


def test_the_brand_strip_comes_right_after_web_qs(tmp_path):
    tool = _tool()
    s = tool.SCRIPTS
    assert s[s.index("web-qs.js") + 1] == "web-brand.js"
    out = tool.build(str(tmp_path / "dist"))
    assert os.path.isfile(os.path.join(out, "web-brand.js"))
    viewer = _read(out, "pdfjs", "web", "viewer.html")
    assert viewer.index("web-qs.js?v=") < viewer.index("web-brand.js?v=") \
        < viewer.index("takeoff.js?v=")
    js = _read("web_app", "web-brand.js")
    # links only to the site itself, never fetches anything, and stays out
    # of the phone and tablet apps (served from localhost)
    assert "fetch(" not in js and "XMLHttpRequest" not in js
    assert '"/#platforms"' in js and "http" not in js.replace(
        "^https?:", "")
    assert 'location.hostname === "localhost"' in js
    # every platform named, with Mac as coming soon until it ships (Dec 16)
    assert "Windows, iPhone, iPad, Android and Linux" in js
    assert "Mac coming soon" in js and "Mac app is coming soon" in js
    assert "Windows, Mac," not in js
    # the Help Center on the site: first screen, >> menu and the phone's More
    assert '"/help/"' in js
    for i in ("qsBrandHelp", "qsBrandMenuHelp", "qsMoreHelp"):
        assert '"' + i + '"' in js


def test_the_app_policy_is_the_one_quantisheet_com_serves():
    """Dec 11: /app/ gets its own policy, not the site's strict one (which
    blocked blob: PDFs, WebAssembly, workers and inline styles). The deploy
    check serves the build with this file. Dec 12: Aerial Site Takeoff may
    reach only the USGS aerial photo service and the OpenStreetMap address
    lookup, nothing else."""
    from app import extnames
    csp = _read("cloudflare", "site", "app-csp.txt").strip()
    assert csp == (
        "default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; "
        "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
        "font-src 'self' data:; connect-src 'self' blob: data: "
        # Team Chat (Dec 12): the user's own channel webhooks, only
        + " ".join("https://" + h for h in extnames.CHAT_HOSTS) + " "
        # Aerial Site Takeoff (Dec 12): the USGS photo and the address lookup
        "https://imagery.nationalmap.gov https://nominatim.openstreetmap.org "
        # error reports and usage statistics (Dec 17, web-telemetry.js):
        # Sentry and PostHog, only after the person chooses
        "https://o4512614465404928.ingest.us.sentry.io https://us.i.posthog.com "
        # AI on phones (Dec 22, web-ai.js): the person's own Cloud AI key,
        # sent from the device straight to the Cloud AI
        "https://" + extnames.CLOUD_AI_HOST + "; "
        "worker-src 'self' blob:; frame-src 'self' blob:; "
        "media-src 'self' blob: data:; object-src 'none'; base-uri 'self'; "
        "form-action 'self'; frame-ancestors 'self'")
    check = _read("tools", "web_test", "deploy_check.js")
    assert "app-csp.txt" in check and "securitypolicyviolation" in check
    # every build runs it before the zip is made
    assert "deploy_check(out)" in _read("tools", "build_web_app.py")


def test_the_practice_drawing_is_in_the_build(tmp_path):
    """Dec 11 (approved by Jon): Try Sample Floor Plan opens a made-up
    practice floor plan from the build, its scale set to 1/4" = 1'-0"."""
    import fitz
    tool = _tool()
    out = tool.build(str(tmp_path / "dist"))
    path = os.path.join(out, "sample", "practice-floor-plan.pdf")
    doc = fitz.open(path)
    text = doc[0].get_text()
    assert len(doc) == 1 and "PRACTICE DRAWING - MADE UP" in text
    assert "SCALE: 1/4\" = 1'-0\"" in text
    js = _read("web_app", "web-qs.js")
    assert '"Try Sample Floor Plan"' in js and "practice drawing (made up)" in js
    assert "ppu: 18" in js and tool.SAMPLE_PPF == 18
    assert "../../sample/practice-floor-plan.pdf" in js
def test_translate_document_ships_with_its_engine_and_asks_no_other_site(
        tmp_path, monkeypatch):
    """Translate Document on the web (web-translate.js, Dec 10): the
    desktop's page work (app/translate_doc.py through app/
    webapi_translate.py) and, for the words, the Bergamot engine and
    Mozilla's language models from the build's own translate/ folder -
    every file pinned by sha256 (tools/translate_models.json), nothing
    from another site, the PDF's words never sent anywhere. Without the
    files the build still works and has no Translate button.
    (tools/web_test/translate_run.js plays it, really translating, on a
    desktop, iPad and iPhone.)"""
    tool = _tool()
    assert "web-translate.js" in tool.SCRIPTS
    assert {"app.translate_doc", "app.webapi_translate"} <= set(
        tool.web_modules())
    monkeypatch.setenv("QS_TRANSLATE", str(tmp_path / "none"))
    out = tool.build(str(tmp_path / "dist"))
    assert os.path.isfile(os.path.join(out, "web-translate.js"))
    assert not os.path.isdir(os.path.join(out, "translate"))
    with open(os.path.join(out, "version.json"), encoding="utf-8") as f:
        assert "translate" not in json.load(f)
    with open(os.path.join(out, "pdfjs", "web", "viewer.html"),
              encoding="utf-8") as f:
        assert "web-translate.js?v=" in f.read()
    js = _read("web_app", "web-translate.js")
    for word in ("XMLHttpRequest", "sendBeacon", "WebSocket", "localStorage",
                 "http://", "https://", "cdn"):
        assert word not in js, word
    # every fetch is for a file of this same site
    assert js.count("fetch(") == js.count("fetch(site(")
    assert "Nothing is uploaded" in js and "secondCheck(" in js
    assert "which governs" in js
    # the phone's More tools and the >> menu's icon
    phone = _read("web_app", "web-phone.js")
    assert '"qsWebTranslate"' in phone and "qsWebTranslate: SVG(" in phone
    assert "qsTranslateMenu:" in _read("web_app", "web-qs.js")
    # the files are pinned: the engine and, for each of eight languages,
    # a model to and from English
    man = tool.translate_manifest()
    assert len(man["engine"]["sha256"]) == 64
    assert len(man["pairs"]) == 16 and man["default_pairs"] == ["en-es",
                                                                "es-en"]
    for pair, info in man["pairs"].items():
        kinds = [f["kind"] for f in info["files"]]
        assert kinds.count("model") == 1 and kinds.count("lex") == 1
        assert 1 <= kinds.count("vocab") <= 2, pair
        assert all(len(f["sha256"]) == 64 and f["bytes"] > 1000
                   for f in info["files"])
    assert set(man["languages"]) == {p.split("-")[1] for p in man["pairs"]
                                     } | {"en"}


def test_a_changed_translation_file_stops_the_build(tmp_path, monkeypatch):
    tool = _tool()
    src = tmp_path / "translate"
    src.mkdir()
    (src / tool.translate_manifest()["engine"]["name"]).write_bytes(b"not it")
    monkeypatch.setenv("QS_TRANSLATE", str(src))
    with pytest.raises(SystemExit, match="sha256"):
        tool.translate_files(str(tmp_path / "out"))
