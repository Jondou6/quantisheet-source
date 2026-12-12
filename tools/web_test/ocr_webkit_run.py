"""Make Searchable (OCR) on the web, tried in real WebKit (Safari's engine,
the WebKitGTK port): the iPhone and iPad app is a WKWebView, and the
Playwright suite (ocr_run.js) runs Chromium. This checks that Tesseract's
worker and WebAssembly start in WebKit, read a scan, and that the page is
marked - at an iPad's size and a phone's.

    sudo apt-get install webkit2gtk-driver xvfb && pip install selenium
    QS_PYODIDE=... QS_OCR=... python3 tools/build_web_app.py DIR
    python3 tools/web_test/ocr_made_up.py WORK
    xvfb-run -a python3 tools/web_test/ocr_webkit_run.py DIR "WORK/Made-up Scans.pdf"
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

DIR = os.path.abspath(sys.argv[1])
PDF = os.path.abspath(sys.argv[2])
bad = 0


def say(ok, what):
    global bad
    if not ok:
        bad += 1
    print(("ok   " if ok else "FAIL ") + what, flush=True)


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


def wait(J, js, secs):
    end = time.time() + secs
    while time.time() < end:
        if J("return " + js):
            return True
        time.sleep(0.5)
    return False


def main():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=DIR))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = "http://127.0.0.1:%d/" % srv.server_address[1]
    for name, w, h in (("iPad upright", 820, 1100), ("phone", 390, 760)):
        d = webdriver.WebKitGTK(options=Options(), service=Service("/usr/bin/WebKitWebDriver"))
        J = d.execute_script
        try:
            d.set_window_rect(0, 0, w, h)
            d.get(url)
            time.sleep(3)
            d.find_element(By.ID, "fileInput").send_keys(PDF)
            say(wait(J, "window.PDFViewerApplication.pagesCount === 7", 30), name + ": the 7-page PDF opened")
            J("window.QSOcr.open()")
            ok = wait(J, "!!document.querySelector('#qsOcr [data-a=go]')", 240)
            say(ok, name + ": the plan is shown (the PDF engine loaded in WebKit)")
            if not ok:
                print(J("return document.querySelector('#qsOcr').innerText"))
                continue
            box = J("const b = document.querySelector('#qsOcr .box').getBoundingClientRect();"
                    "return b.left >= 0 && b.right <= innerWidth + 1 && b.bottom <= innerHeight + 1")
            say(box, name + ": the window fits the screen")
            t0 = time.time()
            d.find_element(By.CSS_SELECTOR, "#qsOcr [data-a=go]").click()
            ok = wait(J, "!!document.querySelector('#qsOcr [data-a=done]') || "
                         "/warn/.test(document.querySelector('#qsOcr .msg').className)", 600)
            text = J("return document.querySelector('#qsOcr .body').innerText + ' | ' + document.querySelector('#qsOcr .msg').innerText")
            say(ok and "3 pages made searchable: 2-3, 6 " in text,
                name + ": Tesseract read the scans in WebKit in %d s: %s" % (time.time() - t0, text[:150].replace("\n", " ")))
            say("fragments found on 7" in text, name + ": page 7 (scribbles) reported as not read")
            d.save_screenshot("/tmp/qs-webkit-ocr-%d-done.png" % w)
            if J("return !!document.querySelector('#qsOcr [data-a=done]')"):
                d.find_element(By.CSS_SELECTOR, "#qsOcr [data-a=done]").click()
            J("window.PDFViewerApplication.page = 2")
            say(wait(J, "!!document.querySelector('.page[data-page-number=\"2\"] .qsOcrChip')", 15),
                name + ": page 2 shows 'Text read by OCR'")
            got = J("""const cb = arguments[arguments.length - 1]; return (async () => {
                         const p = await window.PDFViewerApplication.pdfDocument.getPage(2);
                         return (await p.getTextContent()).items.map((i) => i.str).join(' '); })()""")
            say("ADDENDUM" in (got or "") and "concrete" in (got or ""), name + ": page 2's text is in the open PDF: " + (got or "")[:80])
            time.sleep(1)
            d.save_screenshot("/tmp/qs-webkit-ocr-%d-page.png" % w)
        finally:
            d.quit()
    srv.shutdown()
    print("%d FAILED" % bad if bad else "all passed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
