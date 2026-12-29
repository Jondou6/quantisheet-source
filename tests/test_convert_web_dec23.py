"""Convert on the web (Dec 23): the desktop's Convert Selected To
(measure_tools.convert, a length <-> area on the same points) in the web
build's Copy As box, in place of the first measurement. An area with
cut-outs stays an area, as on a computer. The browser test is the Convert
part of tools/web_test/copyas_run.js (desktop and phone)."""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_both_have_it():
    tools = open(os.path.join(ROOT, "app", "measure_tools.py"), encoding="utf-8").read()
    assert "def convert(" in tools and "return -1                      # its cutouts" in tools
    js = open(os.path.join(ROOT, "browser_extension", "takeoff.js"), encoding="utf-8").read()
    for bit in ("<button id='qsConvert'", "function copyAs(convert)", '"Convert to a Length"',
                'areaOf(c) === m'):
        assert bit in js, bit
    web = open(os.path.join(ROOT, "tools", "web_test", "copyas_run.js"), encoding="utf-8").read()
    assert "#qsConvert" in web
