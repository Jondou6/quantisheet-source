#!/usr/bin/env python3
"""Fill packaging/ipad/WebContent with the pinned QuantiSheet web build.

The web build (PDF.js + Pyodide, about 52 MB, 286 files) is not kept in
git. This downloads each file listed in web-manifest.sha256 from the live
site and checks its SHA-256, so the iPad app always bundles exactly the
pinned build (1.1.69-w8h-0d65829). A local copy can be used instead with
--source DIR (for example /workspace/qs-web/srcw5m).

    python3 packaging/ipad/tools/fetch_web_bundle.py [--source DIR]
"""
import argparse
import hashlib
import re
import os
import shutil
import sys
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
IPAD = os.path.dirname(HERE)
MANIFEST = os.path.join(IPAD, "web-manifest.sha256")
DEST = os.path.join(IPAD, "WebContent")
BASE_URL = "https://quantisheet.com/app/"


def read_manifest(path):
    entries = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.rstrip("\n")
            if not line.strip():
                continue
            digest, rel = line.split("  ", 1)
            if rel.startswith("/") or ".." in rel.split("/"):
                raise SystemExit("bad manifest path: " + rel)
            entries.append((digest, rel))
    return entries


# Cloudflare Web Analytics injects a beacon <script> into HTML responses
# from quantisheet.com (seen Dec 4, 2026: run 47423620556 failed on
# index.html and pdfjs/web/viewer.html). Remove it before checking the
# pinned SHA-256, so the bundled copy is the original web build.
CF_BEACON = re.compile(
    rb'<script\b[^>]*\bsrc="https://static\.cloudflareinsights\.com/[^"]*"[^>]*>'
    rb'\s*</script>\n?')


def strip_cf_beacon(path):
    if not path.lower().endswith((".html", ".htm")):
        return 0
    with open(path, "rb") as fh:
        data = fh.read()
    new, n = CF_BEACON.subn(b"", data)
    if n:
        with open(path, "wb") as fh:
            fh.write(new)
    return n


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", help="local folder with the web build")
    # files of the pinned build that the live site does not serve yet
    OVERLAY = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web-overlay")
    ap.add_argument("--base-url", default=BASE_URL)
    ap.add_argument("--dest", default=DEST)
    ap.add_argument("--test-live", action="store_true",
                    help="simulator tests only: take whatever is live now and "
                         "report, not fail on, files that differ from the pin "
                         "(the pin itself is unchanged; never for a release)")
    args = ap.parse_args(argv)

    entries = read_manifest(MANIFEST)
    fetched = reused = 0
    bad = []
    for digest, rel in entries:
        out = os.path.join(args.dest, rel)
        if os.path.isfile(out) and sha256(out) == digest:
            reused += 1
            continue
        os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
        overlay = os.path.join(OVERLAY, rel)
        if args.source:
            shutil.copyfile(os.path.join(args.source, rel), out)
        elif os.path.isfile(overlay):
            # a file of a web build that is not live yet (web-overlay/README.md)
            shutil.copyfile(overlay, out)
        else:
            url = args.base_url + urllib.request.quote(rel)
            req = urllib.request.Request(url, headers={"User-Agent": "quantisheet-ipad-build"})
            try:
                with urllib.request.urlopen(req, timeout=120) as resp, open(out, "wb") as fh:
                    shutil.copyfileobj(resp, fh)
            except urllib.error.HTTPError as e:
                bad.append(rel + f"  (HTTP {e.code} from the live site)")
                continue
        stripped = strip_cf_beacon(out)
        if stripped:
            print(f"removed Cloudflare analytics beacon from {rel}")
        if sha256(out) != digest:
            bad.append(rel + "  (got " + sha256(out) + ")")
        fetched += 1

    # drop files that are no longer in the manifest
    wanted = {rel for _, rel in entries}
    for root, _dirs, files in os.walk(args.dest):
        for name in files:
            full = os.path.join(root, name)
            rel = os.path.relpath(full, args.dest).replace(os.sep, "/")
            if rel not in wanted and name != ".gitkeep":
                os.remove(full)

    print(f"web bundle: {len(entries)} files, {fetched} fetched, {reused} already ok")
    if bad:
        print("SHA-256 mismatch (live site changed? update web-manifest.sha256 on purpose):")
        for rel in bad:
            print("  " + rel)
        if args.test_live:
            print("--test-live: continuing with the live files (NOT the pinned build)")
            return 0
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
