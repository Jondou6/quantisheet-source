# Web files not served by the live site as pinned

Web build 1.1.62-w7t-26bdc87 (pdfstudio-construction main at 26bdc87, PR 141;
zip SHA-256 4075de89...f644: every calculator in Estimate > More tools >
Calculators, the green Christmas greeting with the hat on "Merry Christmas",
and everything merged since w6v) is pinned in web-manifest.sha256. Every
file of that build except pdfjs/ and pyodide/ is kept here (they are
unchanged from w6v); fetch_web_bundle.py takes these from here and the rest
from the live site, checking every hash against the manifest.

When this build is live: delete these files and re-pin to the live hashes
(the live py/app.zip is re-zipped on deploy, so its hash changes).
