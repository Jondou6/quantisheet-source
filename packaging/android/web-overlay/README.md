# Web files not live yet

The Android app pins web build 1.1.69-w8g-1c0b77c (web-manifest.sha256,
hashes from quantisheet-web-1.1.69-w8g-1c0b77c.zip, 20c41b9e...4c5e). The
files here are every file of that build except pyodide/ and translate/ (but
translate/NOTICE.txt). tools/prepare_assets.py copies
them into the assets first; every file is still checked against the
manifest, and everything else is fetched from the live site.

When the live site serves this build, delete this folder: the build then
takes every file from the live site.
