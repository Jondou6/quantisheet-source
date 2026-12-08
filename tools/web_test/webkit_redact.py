"""Redaction that keeps the page as text, tried in real WebKit (Safari's
engine, the WebKitGTK port) at iPhone and iPad sizes: the PDF engine
(Pyodide) loads, Search & Redact finds and marks, and the redacted PDF is
read back by other readers (PyMuPDF, pypdf, pdfminer when installed).

    sudo apt-get install webkit2gtk-driver xvfb && pip install selenium
    python3 tools/build_web_app.py DIR
    xvfb-run -a python3 tools/web_test/webkit_redact.py DIR
"""
import base64
import functools
import http.server
import os
import sys
import tempfile
import threading
import time

import fitz
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.webkitgtk.options import Options
from selenium.webdriver.webkitgtk.service import Service

DIR = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "web_app/dist")
bad = 0


def say(ok, what):
    global bad
    if not ok:
        bad += 1
    print(("ok   " if ok else "FAIL ") + what, flush=True)


def made_up(path):
    d = fitz.open()
    for rot in (0, 90):
        p = d.new_page(width=612, height=792)
        p.insert_text((72, 100), "UNIT PRICE 48250 DOLLARS", fontsize=12)
        p.insert_text((72, 130), "KEEP THIS LINE VISIBLE", fontsize=12)
        p.insert_text((72, 160), "Call 555-123-4567 or bob@example.com", fontsize=12)
        if rot:
            p.set_rotation(rot)
    d.save(path)


def readers(path):
    out = {"mupdf": "".join(pg.get_text() for pg in fitz.open(path))}
    try:
        from pypdf import PdfReader
        out["pypdf"] = "".join(pg.extract_text() or "" for pg in PdfReader(path).pages)
    except ImportError:
        pass
    try:
        from pdfminer.high_level import extract_text
        out["pdfminer"] = extract_text(path)
    except ImportError:
        pass
    return {k: "".join(v.split()) for k, v in out.items()}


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
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0),
                                          functools.partial(Quiet, directory=DIR))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = "http://127.0.0.1:%d/" % srv.server_address[1]
    work = tempfile.mkdtemp(prefix="qs-webkit-redact-")
    pdf = os.path.join(work, "Made-up Price Sheet.pdf")
    made_up(pdf)
    for name, w, h in (("phone", 390, 760), ("iPad upright", 820, 1100)):
        d = webdriver.WebKitGTK(options=Options(), service=Service("/usr/bin/WebKitWebDriver"))
        J = d.execute_script
        try:
            d.set_window_rect(0, 0, w, h)
            d.get(url)
            time.sleep(3)
            d.find_element(By.ID, "fileInput").send_keys(pdf)
            for _ in range(60):
                if J("return !!(window.PDFViewerApplication && PDFViewerApplication.pagesCount === 2 && document.querySelector('.page canvas'))"):
                    break
                time.sleep(0.5)
            if not J("return document.body.classList.contains('qsEditing')"):
                J("document.getElementById('qsWebEdit').click()")
                time.sleep(0.5)
            btn = J("""const b = document.getElementById('qsEditFindRedact'); if (!b || !b.offsetParent) return null;
                       const r = b.getBoundingClientRect();
                       return [Math.round(r.width), Math.round(r.height), r.right <= innerWidth && r.bottom <= innerHeight]""")
            say(bool(btn) and btn[0] >= 44 and btn[1] >= 44 and btn[2],
                name + ": Find (Search & Redact) on the edit bar, finger-sized, in view " + str(btn))
            J("document.getElementById('qsEditFindRedact').click()")
            time.sleep(0.5)
            J("const k = document.getElementById('qsRedactKind'); k.value = 'Phone numbers'; k.dispatchEvent(new Event('change'))")
            J("document.querySelector('#qsRedact [data-a=find]').click()")
            res = ""
            for _ in range(240):                      # the engine loads (first time)
                res = J("return document.getElementById('qsRedactResult').textContent")
                if "match" in res or "bad" in J("return document.getElementById('qsRedactResult').className"):
                    break
                time.sleep(0.5)
            say(res.startswith("2 matches on 2 pages"), name + ": Search & Redact found the phone number on both pages (one turned): " + res)
            d.save_screenshot(os.path.join(work, "%s-search.png" % name.replace(" ", "-")))
            J("document.querySelector('#qsRedact [data-a=mark]').click()")
            time.sleep(0.5)
            d.set_script_timeout(240)
            got = d.execute_async_script("""const done = arguments[arguments.length - 1];
                window.QSEdit.bake().then((r) => {
                  let s = ''; const b = new Uint8Array(r.bytes);
                  for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode.apply(null, b.subarray(i, i + 0x8000));
                  done({ b64: btoa(s), report: r.report });
                }).catch((e) => done({ err: String(e && e.message || e) }));""")
            say("b64" in got, name + ": the redacted PDF was made " + str(got.get("err", "")))
            if "b64" in got:
                out = os.path.join(work, "%s.pdf" % name.replace(" ", "-"))
                with open(out, "wb") as f:
                    f.write(base64.b64decode(got["b64"]))
                t = readers(out)
                say(all("555-123-4567" not in v for v in t.values()),
                    name + ": no reader finds the phone number (" + ", ".join(t) + ")")
                say(all(k in t["mupdf"] for k in ("UNITPRICE48250DOLLARS", "KEEPTHISLINEVISIBLE", "bob@example.com")),
                    name + ": the rest of the page is still text")
                say(got["report"].get("redact", {}).get("proof") == "PASS", name + ": proof PASS " + str(got["report"].get("redact")))
        finally:
            d.quit()
    srv.shutdown()
    print("files in", work)
    print("all ok" if not bad else "%d FAILED" % bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
