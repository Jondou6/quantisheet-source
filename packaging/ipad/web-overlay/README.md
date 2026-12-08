# Web files not live yet

Web build 1.1.60-w6q-01bae28 (live w6p plus Fill Bid Form from Excel, PR 28
and a save fix; zip SHA-256 e70d3974...dae2) is pinned in web-manifest.sha256
before it is deployed to quantisheet.com. These are the only files that
differ from live w6p; fetch_web_bundle.py takes them from here and every
other file from the live site, checking every hash against the manifest.

When w6q is deployed: delete this folder and re-pin to the live hashes
(the live py/app.zip is re-zipped on deploy, so its hash changes).
