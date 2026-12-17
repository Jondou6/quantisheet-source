# Web files not served by the live site as pinned

Web build 1.1.68-w8g-b3deb2a (pdfstudio-construction main at b3deb2a; zip
SHA-256 a4ad02f3...83ae) is pinned in web-manifest.sha256. Every file of
that build except pyodide/, translate/ and pdfjs/ (only pdfjs/web/viewer.html
changed) is kept here; fetch_web_bundle.py takes these from here and the
rest from the live site, checking every hash against the manifest.

When this build is live: delete these files and re-pin to the live hashes
(the live py/app.zip is re-zipped on deploy, so its hash changes).
