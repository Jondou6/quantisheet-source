"""QuantiSheet on the web, tried in real WebKit (Safari's engine, the
WebKitGTK port) - the Playwright suites run Chromium, which missed the
squeezed >> menu Roger saw on his iPad (Dec 7).

    sudo apt-get install webkit2gtk-driver xvfb && pip install selenium
    python3 tools/build_web_app.py DIR
    xvfb-run -a python3 tools/web_test/webkit_run.py DIR

Checks at iPad sizes (an 11-inch iPad on its side in Safari, upright, an
iPad mini upright) and a phone: the top row on one line and on screen; the
>> menu a short list, Print first, names on one line; with no PDF the
thumbnails button and the rail say to open one; with a PDF the thumbnails
show beside the rail and a rail tool picks; the phone keeps its bars.
"""
import functools
import http.server
import os
import sys
import threading
import time

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.webkitgtk.options import Options
from selenium.webdriver.webkitgtk.service import Service

DIR = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "web_app/dist")
HERE = os.path.dirname(os.path.abspath(__file__))
bad = 0


def say(ok, what):
    global bad
    if not ok:
        bad += 1
    print(("ok   " if ok else "FAIL ") + what, flush=True)


def plan(path):
    s = b"BT /F1 12 Tf 72 700 Td (MADE-UP PLAN A-101) Tj ET\n2 w 100 400 m 388 400 l S\n"
    objs = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
            b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 792 612]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
            b"<</Length %d>>stream\n" % len(s) + s + b"\nendstream",
            b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    out, offs = b"%PDF-1.4\n", []
    for i, o in enumerate(objs):
        offs.append(len(out))
        out += b"%d 0 obj" % (i + 1) + o + b"endobj\n"
    x = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offs)
    out += b"trailer<</Size %d/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, x)
    with open(path, "wb") as f:
        f.write(out)


class Quiet(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map,
                      ".mjs": "text/javascript", ".js": "text/javascript",
                      ".wasm": "application/wasm", ".ftl": "text/plain"}

    def log_message(self, *a):
        pass

    def handle(self):
        try:
            super().handle()
        except (BrokenPipeError, ConnectionResetError):
            pass


def main():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=DIR))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = "http://127.0.0.1:%d/" % srv.server_address[1]
    pdf = os.path.join("/tmp", "qs-webkit-plan.pdf")
    plan(pdf)
    for name, w, h in (("iPad 11 on its side", 1194, 760), ("iPad upright", 820, 1100),
                       ("iPad mini upright", 768, 960), ("phone", 390, 760)):
        d = webdriver.WebKitGTK(options=Options(), service=Service("/usr/bin/WebKitWebDriver"))
        J = d.execute_script
        try:
            d.set_window_rect(0, 0, w, h)
            d.get(url)
            time.sleep(3)
            iw = J("return innerWidth")
            if name == "phone":
                # Edit starts on: the edit bar is in the bottom bar's place
                st = J("return [document.body.classList.contains('qsPhone'),"
                       " ['qsBottomBar', 'qsEditBar'].some((i) => getComputedStyle(document.getElementById(i)).display !== 'none'),"
                       " document.documentElement.scrollWidth <= innerWidth]")
                say(st[0] and st[1] and st[2], name + ": the phone layout and its bar along the bottom, nothing off the side " + str(st))
                d.save_screenshot("/tmp/qs-webkit-%d.png" % w)
                continue
            row = J("""const ids = ['sidebarToggleButton','qsWebOpen','qsWebEdit','qsWebSavePdf','qsWebSign','qsTakeoffBtn',
                       'viewFindButton','downloadButton','secondaryToolbarToggleButton'];
                     const r = ids.map((i) => document.getElementById(i).getBoundingClientRect());
                     return [document.body.classList.contains('qsTablet'), Math.max(...r.map((q) => q.right)),
                             new Set(r.map((q) => Math.round(q.top + q.height / 2))).size, Math.min(...r.map((q) => q.height)),
                             document.documentElement.scrollWidth]""")
            say(row[0] and row[1] <= iw and row[2] == 1 and row[3] >= 44 and row[4] <= iw,
                name + ": the iPad layout, one top row on screen, 44 px " + str(row))
            # no PDF yet
            say(J("return getComputedStyle(document.getElementById('qsEditBar')).display !== 'none'"), name + ": the first screen has the rail")
            d.find_element(By.ID, "sidebarToggleButton").click()
            time.sleep(0.5)
            st = J("return [document.getElementById('outerContainer').classList.contains('sidebarOpen'),"
                   " (document.getElementById('qsWebTell') || {}).textContent || '']")
            say(not st[0] and "Open a PDF first" in st[1], name + ": no PDF: the thumbnails button says to open one " + str(st))
            # >>
            d.find_element(By.ID, "secondaryToolbarToggleButton").click()
            time.sleep(0.6)
            menu = J("""return [...document.querySelectorAll('#secondaryToolbar button')].filter((x) => x.offsetParent).map((x) => {
                       const q = x.getBoundingClientRect(), t = x.querySelector('span').getBoundingClientRect();
                       return [x.id, Math.round(q.width), Math.round(q.height), t.right <= q.right + 0.5 && t.height < 30, q.right <= innerWidth]; })""")
            ids = ",".join(m[0] for m in menu)
            say(ids == "secondaryPrint,firstPage,lastPage,pageRotateCw,pageRotateCcw,documentProperties",
                name + ": >> is a short menu, Print first: " + ids)
            say(all(m[1] >= 240 and m[2] >= 44 and m[3] and m[4] for m in menu),
                name + ": >> rows full width, finger-sized, names on one line " + str([m[1:] for m in menu][:2]))
            d.save_screenshot("/tmp/qs-webkit-%d-more.png" % w)
            d.find_element(By.ID, "secondaryToolbarToggleButton").click()
            # a PDF
            d.find_element(By.ID, "fileInput").send_keys(pdf)
            time.sleep(3)
            d.find_element(By.ID, "sidebarToggleButton").click()
            time.sleep(1.2)
            st = J("""const s = document.getElementById('sidebarContainer').getBoundingClientRect();
                      const r = document.getElementById('qsEditBar').getBoundingClientRect();
                      const e = document.elementFromPoint(s.left + s.width / 2, s.top + 100);
                      return [document.getElementById('outerContainer').classList.contains('sidebarOpen'), Math.round(s.left), Math.round(r.right),
                              !!(e && e.closest('#sidebarContainer'))]""")
            say(st[0] and st[1] == st[2] and st[3], name + ": with a PDF: the thumbnails show, beside the rail " + str(st))
            d.save_screenshot("/tmp/qs-webkit-%d-thumbs.png" % w)
            d.find_element(By.ID, "sidebarToggleButton").click()
            time.sleep(0.6)
            d.find_element(By.CSS_SELECTOR, "#qsEditBar [data-edit=text]").click()
            time.sleep(0.5)
            st = J("return [window.QSEdit.tool(), getComputedStyle(document.getElementById('qsTabOpts')).display]")
            say(st[0] == "text" and st[1] != "none", name + ": a rail tool picks, its options show " + str(st))
        finally:
            d.quit()
    srv.shutdown()
    print("pictures in /tmp/qs-webkit-*.png")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
