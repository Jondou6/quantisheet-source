# Web files not served by the live site as pinned

Web build 1.1.69-w8h-0d65829 (pdfstudio-construction main at 0d65829; zip
SHA-256 b14fe956...7566) is pinned in web-manifest.sha256. Every file of
that build except pyodide/ and translate/ (but translate/NOTICE.txt
is here) is kept here; fetch_web_bundle.py takes these from here and the
rest from the live site, checking every hash against the manifest.

When this build is live: delete these files and re-pin to the live hashes
(the live py/app.zip is re-zipped on deploy, so its hash changes).
