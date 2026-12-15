# Web files not served by the live site as pinned

Web build 1.1.62-w7v-8d024ad (pdfstudio-construction main at 8d024ad, PRs
144-145; zip SHA-256 94bfa3ec...e414: the Santa hat worn by the "M" of
"Merry Christmas" on the start screen, plus w7u's Haul tab in Calculators
and More calculators, on top of w7t)
is pinned in web-manifest.sha256. Every
file of that build except pdfjs/ and pyodide/ is kept here (they are
unchanged from w6v); fetch_web_bundle.py takes these from here and the rest
from the live site, checking every hash against the manifest.

When this build is live: delete these files and re-pin to the live hashes
(the live py/app.zip is re-zipped on deploy, so its hash changes).
