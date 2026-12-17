"""The Help Center at quantisheet.com/help/ (Dec 16): static pages made by
tools/build_help_center.py into help_center/site/, uploaded as they are.
Nothing here needs Qt except the last test."""
import html.parser
import importlib.util
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(ROOT, "help_center", "site")


def _tool():
    spec = importlib.util.spec_from_file_location(
        "build_help_center", os.path.join(ROOT, "tools", "build_help_center.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


WORKFLOWS = ["open-and-set-scale", "measure", "count", "build-an-estimate",
             "export", "bid-prep", "bid-form-fill", "markup", "compare", "ocr"]


def test_site_is_what_the_tool_makes(tmp_path):
    """help_center/site/ is committed for deploying: it must be today's
    build (run python tools/build_help_center.py after editing PAGES)."""
    tool = _tool()
    out = tool.build(str(tmp_path / "site"))
    want = sorted(os.listdir(out)) + sorted(os.listdir(os.path.join(out, "img")))
    got = sorted(os.listdir(SITE)) + sorted(os.listdir(os.path.join(SITE, "img")))
    assert got == want
    for name, text in tool.files().items():
        with open(os.path.join(SITE, name), encoding="utf-8") as f:
            assert f.read() == text, name + " is out of date"


def test_every_main_workflow_has_a_page_with_its_screenshot():
    tool = _tool()
    assert [p["slug"] for p in tool.PAGES] == WORKFLOWS
    for p in tool.PAGES:
        assert os.path.getsize(os.path.join(SITE, "img", p["img"])) > 20000
        page = open(os.path.join(SITE, p["slug"] + ".html"), encoding="utf-8").read()
        assert 'src="img/' + p["img"] + '"' in page and 'alt="' in page
        assert p["computer"] and p["web"]
    assert os.path.isfile(os.path.join(SITE, "getting-started.html"))


class _Links(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.refs, self.inline = [], []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        for k in ("href", "src"):
            if a.get(k):
                self.refs.append(a[k])
        if "style" in a or any(k.startswith("on") for k in a):
            self.inline.append((tag, a))
        if tag == "script" and not a.get("src"):
            self.inline.append((tag, a))
        if tag == "style":
            self.inline.append((tag, a))


def test_links_work_and_nothing_inline_or_from_another_site():
    """The site's strict policy: no inline script or style, no other site."""
    for name in os.listdir(SITE):
        if not name.endswith(".html"):
            continue
        p = _Links()
        p.feed(open(os.path.join(SITE, name), encoding="utf-8").read())
        assert not p.inline, (name, p.inline)
        for ref in p.refs:
            assert not re.match(r"^(https?:)?//", ref), (name, ref)
            if ref.startswith("/"):
                continue            # the site's own pages: /, /app/, /img/
            assert os.path.exists(os.path.join(SITE, ref.split("#")[0])), (name, ref)


def test_search_index_covers_every_page_and_ocr_needs_no_tesseract():
    tool = _tool()
    idx = open(os.path.join(SITE, "search-index.js"), encoding="utf-8").read()
    for p in tool.PAGES:
        assert '"url": "' + p["slug"] + '.html"' in idx
    ocr = open(os.path.join(SITE, "ocr.html"), encoding="utf-8").read()
    assert "OCR is built in" in ocr and "do not need to install Tesseract" in ocr
    start = open(os.path.join(SITE, "getting-started.html"), encoding="utf-8").read()
    assert "The Mac app is coming soon" in start


def test_help_url():
    hc = open(os.path.join(ROOT, "app", "helpcenter.py"), encoding="utf-8").read()
    assert 'HELP_URL = "https://quantisheet.com/help/"' in hc
    src = open(os.path.join(ROOT, "app", "mw_menus.py"), encoding="utf-8").read()
    assert '"Online Help Center"' in src and "self.online_help_center()" in src
