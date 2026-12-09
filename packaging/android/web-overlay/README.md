# Web files not live yet

The Android app pins web build 1.1.62-w6v-99d33c5 (web-manifest.sha256,
hashes from quantisheet-web-1.1.62-w6v-99d33c5.zip, bc298d5b...). The files
here are the ones that differ from what https://quantisheet.com/app/
served when the pin was made. tools/prepare_assets.py copies them into the
assets first; every file is still checked against the manifest, and
everything else is fetched from the live site.

When the live site serves this build, delete this folder: the build then
fetches every file from the site.
