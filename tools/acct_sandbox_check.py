"""Try the live accounting and supplier links against the real services
(their free developer sandboxes, or production) from a terminal.

    python tools/acct_sandbox_check.py quickbooks KEYS_FOLDER [--production]
    python tools/acct_sandbox_check.py abc KEYS_FOLDER [--production] [WORDS]
    python tools/acct_sandbox_check.py acumatica KEYS_FOLDER

KEYS_FOLDER holds your own app's keys as small text files:
  quickbooks  client_id.txt, client_secret.txt, and either
              refresh_token.txt + realm_id.txt (from Intuit's OAuth 2.0
              Playground), or redirect_uri.txt (then it prints the
              sign-in address and asks for the address you land on)
  abc         client_id.txt, client_secret.txt
  acumatica   url.txt, user.txt, password.txt, and tenant.txt if needed

It only reads. Nothing is saved (a new QuickBooks refresh token, which
Intuit hands out now and then, is written back to refresh_token.txt so
the folder keeps working), and no key, code, token or password is ever
printed.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from app import acctlink                                     # noqa: E402


def _read(folder, name, default=None):
    try:
        with open(os.path.join(folder, name), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        if default is None:
            raise
        return default


def quickbooks(folder, production, ask, out):
    from app import acct_qbo as qbo
    c = qbo.Client(client_id=_read(folder, "client_id.txt"),
                   secret=_read(folder, "client_secret.txt"),
                   sandbox=not production,
                   redirect=_read(folder, "redirect_uri.txt",
                                  qbo.PLAYGROUND),
                   tokens={}, save=False)
    token = _read(folder, "refresh_token.txt", "")
    if token:
        c.use_refresh_token(token, _read(folder, "realm_id.txt"))
        if c.tokens.get("refresh_token") != token:
            with open(os.path.join(folder, "refresh_token.txt"), "w",
                      encoding="utf-8") as f:
                f.write(c.tokens["refresh_token"])
    else:
        out("Open this address, sign in, choose Connect:")
        out("  " + c.authorize_url())
        c.finish(ask("Paste the address of the page you land on: "))
    out("Signed in: OK")
    out("Company: " + c.company_name())
    jobs = c.jobs()
    out(f"Customers and projects: {len(jobs)}")
    for j in jobs[:8]:
        out(f"  {j['id']}  {j['name']}" + ("  (project)" if j["project"]
                                           else ""))
    best = (None, [], [])
    for j in jobs:
        rows, notes = c.cost_rows(j["id"], jobs)
        if len(rows) > len(best[1]):
            best = (j, rows, notes)
        if len(best[1]) >= 5:
            break
    j, rows, _notes = best
    if j is None:
        out("No customer has a cost line marked for it.")
    else:
        recs, problems = acctlink.costs(rows, "QuickBooks")
        out(f"Cost lines for {j['name']}: {len(rows)}; as Direct Costs: "
            f"{len(recs)}, problems: {len(problems)}")
        for r in recs[:5]:
            out(f"  {r['date']}  {r['vendor'][:24]:24}  "
                f"{r['cost_code'][:20]:20}  {r['category']:13}  "
                f"{r['amount']:>10.2f}")
        for p in problems[:3]:
            out("  problem: " + p)
    items, blank = c.items()
    out(f"Items with a purchase cost: {len(items)} (without: {blank})")
    for it in items[:5]:
        out(f"  {it['sku'][:24]:24}  {it['price']:>10}  {it['desc'][:40]}")
    return 0


def abc_supply(folder, production, words, out):
    from app import supplier_abc as abc
    c = abc.Client(client_id=_read(folder, "client_id.txt"),
                   secret=_read(folder, "client_secret.txt"),
                   sandbox=not production)
    c.sign_in()
    out("Keys accepted: OK")
    accts = c.accounts()
    out(f"Ship-To accounts: {len(accts)}")
    for a in accts[:5]:
        out(f"  {a['ship_to']}  {a['name']}  branches: "
            + ", ".join(b["number"] for b in a["branches"][:6]))
    branch = accts[0]["branches"][0]["number"] if accts else ""
    items, total = c.search(words or "shingle", branch)
    out(f"Search {words or 'shingle'!r} at branch {branch or '(any)'}: "
        f"{total} found, {len(items)} shown")
    for it in items[:5]:
        out(f"  {it['sku']}  {it['desc'][:50]}  units: "
            + ",".join(it["units"]) + ("  (by length)" if it["by_length"]
                                       else ""))
    if accts and items:
        picks = [{"sku": it["sku"], "unit": (it["units"] or [""])[0]}
                 for it in items if not it["by_length"]][:5]
        got = c.prices(accts[0]["ship_to"], branch, picks)
        out("Prices:")
        for (sku, unit), r in got.items():
            out(f"  {sku}  {r['unit'] or unit}  "
                + (str(r["price"]) if r["price"] is not None
                   else "no price: " + r["why"]))
    return 0


def acumatica(folder, out):
    from app import acct_acumatica as acu
    c = acu.Client(url=_read(folder, "url.txt"),
                   user=_read(folder, "user.txt"),
                   password=_read(folder, "password.txt"),
                   tenant=_read(folder, "tenant.txt", ""),
                   branch=_read(folder, "branch.txt", ""), save=False)
    with c:
        out("Signed in: OK")
        out("Default endpoint version: " + c.version())
        ps = c.projects()
        out(f"Projects: {len(ps)}")
        for p in ps[:8]:
            out(f"  {p['id']}  {p['name']}")
        for p in ps[:20]:
            rows, notes = c.cost_rows(p["id"])
            if rows:
                recs, problems = acctlink.costs(rows, "Acumatica")
                out(f"Bill lines for {p['id']}: {len(rows)}; as Direct "
                    f"Costs: {len(recs)}, problems: {len(problems)}")
                for r in recs[:5]:
                    out(f"  {r['date']}  {r['vendor'][:20]:20}  "
                        f"{r['cost_code'][:16]:16}  {r['amount']:>10.2f}")
                break
        else:
            out("No project among the first 20 has a released bill line.")
    out("Signed out: OK")
    return 0


def main(argv=None, ask=input, out=print):
    argv = list(sys.argv[1:] if argv is None else argv)
    flags = [a for a in argv if a.startswith("--")]
    args = [a for a in argv if not a.startswith("--")]
    if len(args) < 2 or args[0] not in ("quickbooks", "abc", "acumatica"):
        out(__doc__)
        return 2
    production = "--production" in flags
    try:
        if args[0] == "quickbooks":
            return quickbooks(args[1], production, ask, out)
        if args[0] == "abc":
            return abc_supply(args[1], production, " ".join(args[2:]), out)
        return acumatica(args[1], out)
    except acctlink.LinkError as e:
        out("Stopped: " + str(e))
        return 1
    except OSError as e:
        out(f"Stopped: a key file is missing ({e}).")
        return 2


if __name__ == "__main__":
    sys.exit(main())
