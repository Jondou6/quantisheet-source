"""Print Preview everywhere (Dec 29: "program needs to support print
preview"). The desktop (Windows, Mac, Linux) shows File > Print Preview
when Print is pressed (tests/test_gui.py::test_print_shows_the_preview_first);
the web build (computer, iPad, iPhone, Android) has the same preview in
web_app/web-print.js. Browser run:
tools/web_test/print_run.js with the file made here
(python3 tests/test_print_preview_dec29.py OUT.pdf)."""
import os
import sys

import fitz

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def made_up(path):
    """Two 36x24 sheets (a rectangle markup on the first) and a letter page."""
    d = fitz.open()
    for i, (w, h) in enumerate([(2592, 1728), (2592, 1728), (612, 792)]):
        p = d.new_page(width=w, height=h)
        p.insert_text((100, 300), f"Made-up sheet {i + 1}", fontsize=60 if w > 1000 else 30)
        p.draw_rect(fitz.Rect(20, 20, w - 20, h - 20), color=(0, 0, 0), width=3)
    d[0].add_rect_annot(fitz.Rect(400, 400, 900, 800)).update()
    d.save(path)
    return path


def _read(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return f.read()


def test_made_up_file(tmp_path):
    d = fitz.open(made_up(str(tmp_path / "p.pdf")))
    assert len(d) == 3 and d[0].first_annot is not None


def test_web_build_carries_print_preview():
    build = _read("tools", "build_web_app.py")
    assert build.count('"web-print.js"') >= 2          # loaded and copied
    js = _read("web_app", "web-print.js")
    # every Print path ends in window.print; the preview takes it over
    assert "window.print = ours" in js and "const nativePrint = window.print" in js
    # the pages come from the job (edits and takeoff inside), as Save Job
    assert "QSJobs.jobBytes" in js
    for words in ("Show this preview every time I print", "Print Preview", "This page",
                  "ARCH D", "Tabloid", "Landscape"):
        assert words in js
    # the >> menu and the phone's More sheet both have it
    assert "qsPrintPreviewMenu" in js and "qsPrintPreviewMore" in js


def test_desktop_print_goes_through_the_preview():
    mw = _read("app", "main_window.py")
    assert 'settings.get("print_preview_first", True)' in mw
    assert "def print_direct(self)" in mw
    assert "Show this preview every time I print" in _read("app", "print_preview.py")


if __name__ == "__main__":
    print(made_up(sys.argv[1] if len(sys.argv) > 1 else "print-made-up.pdf"))


def test_web_print_lays_this_browsers_takeoff_over_the_pages():
    """The takeoff measured in the browser is the job's attachment, not
    drawn on the pages, so Print Preview and the printed pages lay it over
    each page as the screen draws it (Dec 29; browser run:
    tools/web_test/print_takeoff_run.js)."""
    js = _read("web_app", "web-print.js")
    assert "takeoffOver(ctx, index, vp1, x, y, w, h)" in js
    assert "T.pageLayer(index)" in js
    # a browser that won't print over the drawing still prints the page
    assert "ctx.getImageData(0, 0, 1, 1)" in js
    tk = _read("browser_extension", "takeoff.js")
    assert "pageLayer: (page) =>" in tk
