# Web files not live yet

The Android app pins web build 1.1.68-w8g-b3deb2a (web-manifest.sha256,
hashes from quantisheet-web-1.1.68-w8g-b3deb2a.zip, a4ad02f3...83ae). The
files here are every file of that build except pyodide/, translate/ and
pdfjs/ (only pdfjs/web/viewer.html changed). tools/prepare_assets.py copies
them into the assets first; every file is still checked against the
manifest, and everything else is fetched from the live site.

When the live site serves this build, delete this folder: the build then
takes every file from the live site.
