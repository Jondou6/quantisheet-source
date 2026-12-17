"""Try GC Portal Sign-In and Sync against the real GC Portal (the free developer
sandbox, or production) from a terminal.

    python tools/gcportal_sandbox_check.py KEYS_FOLDER [--production]

KEYS_FOLDER holds client_id.txt and client_secret.txt (your own GC Portal
app's). It opens nothing by itself: it prints the sign-in address, you
open it, allow access and paste the code back. Then it lists the
companies, the projects of the first company, and how many RFIs and
Submittals the first project has. It only reads. Nothing is saved, and
the secret, the code and the tokens are never printed.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from app import gcportal_live as api                           # noqa: E402


def _read(folder, name):
    with open(os.path.join(folder, name), encoding="utf-8") as f:
        return f.read().strip()


def main(argv=None, ask=input, out=print):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0].startswith("-"):
        out(__doc__)
        return 2
    c = api.Client(client_id=_read(argv[0], "client_id.txt"),
                   secret=_read(argv[0], "client_secret.txt"),
                   sandbox="--production" not in argv, tokens={},
                   save=False)
    out("Open this address, sign in, allow access:")
    out("  " + c.authorize_url())
    try:
        c.exchange(ask("Paste the code the GC Portal shows: "))
        out("Signed in: OK")
        cs = c.companies()
        out(f"Companies: {len(cs)}")
        for co in cs[:5]:
            out(f"  {co['id']}  {co['name']}")
        if not cs:
            return 0
        ps = c.projects(cs[0]["id"])
        out(f"Projects in {cs[0]['name']}: {len(ps)}")
        for p in ps[:5]:
            out(f"  {p['id']}  {p['number']}  {p['name']}")
        if not ps:
            return 0
        for word, fn in (("RFIs", c.rfis), ("Submittals", c.submittals)):
            try:
                items = fn(cs[0]["id"], ps[0]["id"])
                out(f"{word} in {ps[0]['name']}: {len(items)}")
                if items:
                    out("  first item's fields: " + ", ".join(
                        sorted(k for k in items[0] if k != "ext_id")))
            except api.GCPortalLiveError as e:
                out(f"{word}: {e}")
    except api.GCPortalLiveError as e:
        out(f"FAILED: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
