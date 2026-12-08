# Web files not live yet

Web build 1.1.60-w6r-8981de9 (live w6p plus Fill Bid Form from Excel and
the w6r fixes; zip SHA-256 454acca7...af3d) is pinned in web-manifest.sha256
before it is deployed to quantisheet.com. These are the only files that
differ from live w6p; fetch_web_bundle.py takes them from here and every
other file from the live site, checking every hash against the manifest.

When w6r is deployed: delete this folder and re-pin to the live hashes
(the live py/app.zip is re-zipped on deploy, so its hash changes).
