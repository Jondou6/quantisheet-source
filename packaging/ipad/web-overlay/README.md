# Web files not served by the live site as pinned

Web build 1.1.62-w6v-99d33c5 (zip SHA-256 bc298d5b...569f: the iPhone
main-tools fix, Calculators on the start screen, Bid Prep, OCR, Password &
Split, and everything since w6p) is pinned in web-manifest.sha256. These
are the files that differ from web w6p; fetch_web_bundle.py takes them from
here and every other file from the live site, checking every hash against
the manifest.

When this build is live: delete this folder and re-pin to the live hashes
(the live py/app.zip is re-zipped on deploy, so its hash changes).
