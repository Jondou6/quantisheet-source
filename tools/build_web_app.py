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
and release/web/quantisheet-web-<version>.zip beside it.

Nothing in it talks to a server: the PDF is opened from the device and
stays there.
"""
import json
import os
import shutil
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXT = os.path.join(ROOT, "browser_extension")
OLD_LINES = ('  <script src="../../core.js"></script>\n'
             '  <script src="../../viewer-qs.js"></script>\n'
             '  <script src="../../takeoff.js"></script>\n')
NEW_LINES = ('  <script src="../../web-qs.js"></script>\n'
             '  <script src="../../takeoff.js"></script>\n')
INDEX = """<!doctype html>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>QuantiSheet on the web</title>
<meta http-equiv="refresh" content="0; url=pdfjs/web/viewer.html">
<p style="font:16px system-ui,sans-serif;padding:24px">
<a href="pdfjs/web/viewer.html">Open QuantiSheet on the web</a></p>
"""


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
    text = text.replace(OLD_LINES, NEW_LINES)
    text = text.replace(
        "<!-- Open in QuantiSheet: the only change to Mozilla's viewer page -->",
        "<!-- QuantiSheet on the web: the only change to Mozilla's viewer "
        "page -->")
    if "<title>" in text:
        start = text.index("<title>")
        end = text.index("</title>", start)
        text = text[:start] + "<title>QuantiSheet</title>" + text[end + 8:]
    return text


def build(out):
    if os.path.isdir(out):
        shutil.rmtree(out)
    os.makedirs(out)
    shutil.copytree(os.path.join(EXT, "pdfjs"), os.path.join(out, "pdfjs"))
    viewer = os.path.join(out, "pdfjs", "web", "viewer.html")
    with open(viewer, encoding="utf-8") as f:
        text = viewer_page(f.read())
    with open(viewer, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    shutil.copy2(os.path.join(EXT, "takeoff.js"), out)
    shutil.copy2(os.path.join(ROOT, "web_app", "web-qs.js"), out)
    with open(os.path.join(out, "index.html"), "w", encoding="utf-8") as f:
        f.write(INDEX)
    with open(os.path.join(out, "version.json"), "w", encoding="utf-8") as f:
        json.dump({"version": version()}, f)
    return out


def zip_it(out):
    rel = os.path.join(ROOT, "release", "web")
    os.makedirs(rel, exist_ok=True)
    path = os.path.join(rel, f"quantisheet-web-{version()}.zip")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for base, _dirs, files in os.walk(out):
            for name in sorted(files):
                full = os.path.join(base, name)
                z.write(full, os.path.relpath(full, out))
    return path


def main(argv):
    out = argv[0] if argv else os.path.join(ROOT, "web_app", "dist")
    build(out)
    size = sum(os.path.getsize(os.path.join(b, f))
               for b, _d, fs in os.walk(out) for f in fs)
    print("built", out, f"({size / 1e6:.1f} MB)")
    print("zip:", zip_it(out))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
