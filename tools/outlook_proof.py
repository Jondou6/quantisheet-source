"""Make the Outlook proof's manifest for the https address its page is
served from (outlook_addin_proof/README.md):

    python tools/outlook_proof.py manifest https://<host>/<folder>

Writes outlook_addin_proof/manifest.xml. That command hosts, installs
and submits nothing.

    python tools/outlook_proof.py host

(Jon, Nov 28: yes to hosting the one test page.) Puts the proof's page,
script and icons in the tester download bucket under outlook-proof/ -
beside, not inside, the testers' folder - with the key saved on this PC,
writes the manifest for that address and reads the page back to check
it. Nothing is added to any Outlook by this."""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.join(ROOT, "outlook_addin_proof")


def manifest(host):
    host = host.rstrip("/")
    if not re.fullmatch(r"https://[A-Za-z0-9.-]+(?::\d+)?(?:/[A-Za-z0-9._~/-]*)?",
                        host):
        raise SystemExit("give the https address the files are served "
                         "from, for example https://example.com/proof")
    with open(os.path.join(HERE, "manifest.template.xml"),
              encoding="utf-8") as f:
        text = f.read()
    origin = re.match(r"https://[^/]+", host).group(0)
    text = text.replace("<AppDomain>__HOST__</AppDomain>",
                        f"<AppDomain>{origin}</AppDomain>")
    return text.replace("__HOST__", host)


FILES = (("proof.html", "text/html; charset=utf-8"),
         ("proof.js", "text/javascript; charset=utf-8"),
         ("icon-16.png", "image/png"), ("icon-32.png", "image/png"),
         ("icon-64.png", "image/png"), ("icon-128.png", "image/png"))
PREFIX = "outlook-proof"


def host(put=None, fetch=None):
    """Upload the proof's files and write its manifest. Returns 0 when
    the page reads back the same from the web."""
    import urllib.parse
    import urllib.request
    sys.path.insert(0, ROOT)
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import r2_release
    from app import updatecheck
    # the proof page sits in the old public bucket (it must be public)
    legacy = r2_release.legacy_base()
    if not legacy:
        raise SystemExit("needs private/legacy_update_base.txt")
    base = urllib.parse.urlparse(legacy)
    address = f"https://{base.netloc}/{PREFIX}"
    cred = None if put else r2_release.load_cred()
    for name, ctype in FILES:
        path = os.path.join(HERE, name)
        st = (put or (lambda k, p, t: r2_release.put(cred, k, p, t)))(
            f"{PREFIX}/{name}", path, ctype)
        print("uploaded", name, "- HTTP", st)
    out = os.path.join(HERE, "manifest.xml")
    with open(out, "w", encoding="utf-8") as f:
        f.write(manifest(address))
    print("wrote", os.path.relpath(out, ROOT))

    def read(url):
        req = urllib.request.Request(url, headers={"User-Agent": "QS"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.read(), r.headers.get("content-type", "")
    same = True
    for name, ctype in FILES[:2]:
        with open(os.path.join(HERE, name), "rb") as f:
            mine = f.read()
        try:
            got, kind = (fetch or read)(f"{address}/{name}")
        except Exception as e:                            # noqa: BLE001
            got, kind = b"", f"not read: {type(e).__name__}"
        ok = got == mine and kind.split(";")[0] == ctype.split(";")[0]
        same = same and ok
        print(f"{name} on the web: {'same as here' if ok else 'DIFFERENT'}"
              f" ({kind})")
    print("the proof's page is at https://<the download address>/"
          f"{PREFIX}/proof.html")
    return 0 if same else 1


def main(argv):
    if argv == ["host"]:
        return host()
    if len(argv) != 2 or argv[0] != "manifest":
        print(__doc__)
        return 2
    out = os.path.join(HERE, "manifest.xml")
    with open(out, "w", encoding="utf-8") as f:
        f.write(manifest(argv[1]))
    print("wrote", out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
