# quantisheet.com: the /app/ security policy

The website (a Cloudflare Pages project with its own `_worker.js`) serves
the web version under `/app/`. The site's strict policy (no `blob:`, no
WebAssembly, no inline styles) breaks the viewer there: PDFs (opened as
`blob:`), the Python engine (Pyodide, WebAssembly), the PDF and OCR
workers, and the viewer's own styles. On Dec 11 a worker deploy put the
strict policy on every path, `/app/` included, and the web version stopped
opening PDFs until the worker was fixed.

`app-csp.txt` is the policy `/app/` must be served with, word for word.
The worker picks out every path that starts with `/app/` and sends that
policy instead of the site's.

Before any worker deploy or web build goes live:

1. Start from the worker that is live now (the one with the `/app/`
   policy), never an older copy.
2. Build the web version (this runs the deploy check, and makes no zip
   when it fails):

       python tools/fetch_pyodide.py
       python tools/build_web_app.py out/web

3. Check the worker you are about to deploy carries the same policy:

       node tools/web_test/deploy_check.js out/web --worker path/to/_worker.js

The check serves the build at `/app/` with `app-csp.txt` and checks that a
PDF opens with no policy violation, the Python engine reaches ready, and a
30 ft reference line calibrates and measures 30.00 ft and 600.00 sq ft at
page-fit, 75% and 200% on a plan set of mixed sheet sizes, as a computer
and as an iPhone. `--csp FILE` serves another policy instead (the site's
strict one must fail it). The same check runs in CI on every change to
the web files (`.github/workflows/web-check.yml`).
