# Web files not live yet (test branch only)

Web build 1.1.61-w6u-d9c0e17 (zip SHA-256 9d89f488...80c0: w6t plus the
iPhone fix that starts on the main tools with Edit off) is pinned in
web-manifest.sha256 before it is deployed. These are the files that differ
from web w6p; fetch_web_bundle.py takes them from here and every other file
from the live site, checking every hash against the manifest.

Simulator checks only. Before this goes to `ipad`: deploy the web build,
delete this folder and re-pin to the live hashes (the live py/app.zip is
re-zipped on deploy, so its hash changes).
