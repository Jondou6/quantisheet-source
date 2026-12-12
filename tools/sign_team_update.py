"""Sign the team copy's version.json for this version and lay out the
files to upload to R2, at the same paths the program will ask for:

    python tools/sign_team_update.py

    -> release/r2_upload/private/team/version.json (+ the installer):
       the private bucket behind updates.quantisheet.com
    -> release/r2_upload/<old folder>/team/version.json (+ the installer):
       the old public folder, while private/legacy_update_base.txt names it
       (copies before 1.1.58 still look there)

The private key is read from ~/QuantiSheet Keys/update_signing_key.pem and
stays there (never copied, printed or put in the repo). Uploading the two
files is a separate step."""
import os
import shutil
import subprocess
import sys
from urllib.parse import urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
from app import __version__ as V                     # noqa: E402
from app import updatecheck                          # noqa: E402

KEY = os.path.join(os.path.expanduser("~"), "QuantiSheet Keys",
                   "update_signing_key.pem")
SETUP = f"QuantiSheet-Beta-Setup-{V}.exe"


def _sign(src, url, out, notes, allow_host=None):
    os.makedirs(out, exist_ok=True)
    cmd = [sys.executable, os.path.join(ROOT, "tools",
                                        "make_update_manifest.py"),
           "sign", "--key", KEY, "--installer", src, "--url", url,
           "--out", os.path.join(out, "version.json")]
    if os.path.isfile(notes):
        cmd += ["--notes-file", notes]
    if allow_host:
        cmd += ["--allow-host", allow_host]
    r = subprocess.run(cmd)
    if r.returncode:
        sys.exit(r.returncode)
    shutil.copy2(src, os.path.join(out, SETUP))
    for n in sorted(os.listdir(out)):
        print("  ", n, os.path.getsize(os.path.join(out, n)), "bytes")


def main():
    import r2_release
    if not os.path.isfile(KEY):
        sys.exit(f"no signing key at {KEY}")
    src = os.path.join(ROOT, "release", SETUP)
    if not os.path.isfile(src):
        sys.exit(f"missing {src}")
    notes = os.path.join(ROOT, "docs", f"TEAM_NOTES_{V}.txt")
    up = os.path.join(ROOT, "release", "r2_upload")
    print("private (updates.quantisheet.com):", updatecheck.MANIFEST_URL)
    _sign(src, updatecheck.UPDATE_BASE.rstrip("/") + "/team/" + SETUP,
          os.path.join(up, r2_release.PRIVATE_DIR, "team"), notes)
    legacy = r2_release.legacy_base()
    if legacy:
        # the address itself isn't printed (it stays private)
        print("old public folder (for copies before 1.1.58):")
        _sign(src, legacy + "/team/" + SETUP,
              os.path.join(up, urlparse(legacy).path.strip("/"), "team"),
              notes, allow_host=urlparse(legacy).hostname)
    else:
        print("no private/legacy_update_base.txt: the old public folder "
              "isn't updated")



if __name__ == "__main__":
    main()
