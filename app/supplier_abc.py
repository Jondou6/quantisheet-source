"""Live prices from ABC Supply with your company's own ABC Supply keys.

Search ABC Supply's catalogue, tick the items you buy, and their prices
for your own account at your branch (your contract pricing, as
myABCSupply shows it) are saved in a supplier price list file, the same
kind Supplier Price List Import makes, so Material Order List and Link
to Cost Item use them. Update Prices asks ABC Supply again for every
item in that file and shows what moved. It only reads and prices:
nothing is ordered.

Why your own keys: ABC Supply gives each customer keys to its own
account ("Individual Business" integration, apidocs.abcsupply.com): sign
up at partners-developer.abcsupply.com, make an app (it starts in ABC's
sandbox), then Request Production Access with your ABC account number
and myABCSupply email; ABC Supply answers in a day or two. A secret
can't ship inside a program whose source is public, and ABC prices each
account differently, so there is no one key for everyone. The Client ID
and Client Secret stay on this computer, encrypted for this user.

Hosts (apidocs.abcsupply.com, Authorization Methods and each API's
page): tokens at auth.partners.abcsupply.com, calls at
partners.abcsupply.com; the sandbox signs in at
sandbox.auth.partners.abcsupply.com and calls partners-sb.abcsupply.com.

Items sold by length ("dimensional", such as coil or trim cut to
length) are priced per piece by a length ABC lists; they are left out
of a price list here and said so.

No Qt here; written from ABC Supply's published guide and tested
against a pretend ABC Supply on this computer
(tests/test_supplier_abc.py).
"""
import base64
import datetime
import time
from decimal import Decimal, InvalidOperation

from . import acctlink, secretstore, settings
from .acctlink import LinkError, SignInRefused, Unauthorized

NAME = "ABC Supply"
HOSTS = {False: ("https://auth.partners.abcsupply.com/oauth2/"
                 "ausvvp0xuwGKLenYy357", "https://partners.abcsupply.com"),
         True: ("https://sandbox.auth.partners.abcsupply.com/oauth2/"
                "aus1vp07knpuqf6Xz0h8", "https://partners-sb.abcsupply.com")}
SCOPE = "location.read product.read account.read pricing.read"
S_ID = "abc_client_id"
S_SECRET = "abc_client_secret"              # encrypted (secretstore)
S_SANDBOX = "abc_sandbox"
S_ACCOUNT = "abc_account"                   # {"ship_to", "branch", "name"}
PRICE_BATCH = 50
SEARCH_PAGE = 50


def _dec(v):
    try:
        d = Decimal(str(v))
    except (InvalidOperation, ValueError):
        return None
    return d if d.is_finite() else None


class Client:
    def __init__(self, client_id=None, secret=None, sandbox=None,
                 hosts=None):
        self.client_id = (settings.get(S_ID) or "") if client_id is None \
            else client_id
        self.secret = secretstore.get_secret(S_SECRET) if secret is None \
            else secret
        self.sandbox = bool(settings.get(S_SANDBOX)) if sandbox is None \
            else bool(sandbox)
        self.auth, self.api = hosts or HOSTS[self.sandbox]
        self._fixed_hosts = hosts is not None
        self._token = ""
        self._expires = 0

    def save_keys(self):
        settings.set(S_ID, self.client_id.strip())
        settings.set(S_SANDBOX, self.sandbox)
        secretstore.set_secret(S_SECRET, self.secret.strip())

    # ---- sign-in (the app's own keys; no person signs in) ----------------
    def sign_in(self):
        if not self.client_id.strip() or not self.secret.strip():
            raise LinkError("Type your ABC Supply app's Client ID and "
                            "Client Secret first.")
        basic = base64.b64encode(
            f"{self.client_id.strip()}:{self.secret.strip()}"
            .encode("utf-8")).decode("ascii")
        try:
            _s, data = acctlink.send(
                NAME, f"{self.auth}/v1/token",
                form={"grant_type": "client_credentials", "scope": SCOPE},
                headers={"Authorization": f"Basic {basic}"})
        except Unauthorized:
            raise SignInRefused(
                "ABC Supply didn't accept the keys. Check the Client ID "
                "and Client Secret, and that the sandbox box matches the "
                "keys.") from None
        except LinkError as e:
            if "error 400" in str(e):
                raise SignInRefused(
                    "ABC Supply didn't accept the keys"
                    + (str(e).split("error 400", 1)[1].rstrip(".") or "")
                    + ". If the app is new, pricing needs the Individual "
                    "Business kind of app.") from None
            raise
        if not isinstance(data, dict) or not data.get("access_token"):
            raise LinkError("ABC Supply didn't return a sign-in. Try "
                            "again.")
        self._token = data["access_token"]
        self._expires = time.time() + float(data.get("expires_in") or
                                            1800) - 120
        return True

    def _call(self, path, body=None):
        if not self._token or time.time() > self._expires:
            self.sign_in()
        for attempt in (0, 1):
            try:
                return acctlink.send(
                    NAME, f"{self.api}{path}", body=body,
                    headers={"Authorization": f"Bearer {self._token}"})[1]
            except Unauthorized as e:
                if attempt:
                    raise LinkError(
                        "ABC Supply says these keys can't see that account"
                        + (f" ({e})" if str(e) else "") + ". Production "
                        "keys only see the ABC account they were approved "
                        "for.") from None
                self.sign_in()

    # ---- your accounts and branches --------------------------------------
    def accounts(self):
        """Your Ship-To accounts: [{"ship_to", "name", "branches":
        [{"number", "name", "home"}]}]. Retired ones (no branch) are left
        out, as ABC asks."""
        out = []
        for page in range(1, 21):
            got = self._call("/api/account/v1/search/accounts", {
                "filters": [{"key": "accountType", "condition": "equals",
                             "values": ["Ship-To"], "joinCondition": None}],
                "pagination": {"itemsPerPage": 100, "pageNumber": page}})
            for s in (got or {}).get("shipTos") or []:
                branches = [{"number": str(b.get("number") or ""),
                             "name": str(b.get("name") or ""),
                             "home": bool(b.get("homeBranch"))}
                            for b in s.get("branches") or []
                            if isinstance(b, dict) and b.get("number")]
                if not branches or not s.get("number"):
                    continue
                branches.sort(key=lambda b: (not b["home"], b["number"]))
                out.append({"ship_to": str(s["number"]),
                            "name": str(s.get("name") or ""),
                            "branches": branches})
            pg = (got or {}).get("pagination") or {}
            if page >= int(pg.get("totalPages") or 1):
                break
        return out

    # ---- the catalogue ----------------------------------------------------
    def search(self, text, branch="", page=1):
        """(items, total found): [{"sku", "desc", "units": [codes],
        "by_length"}] whose description or item number has `text`."""
        text = " ".join(str(text or "").split())
        if len(text) < 2:
            raise LinkError("Type at least two letters to search for.")
        key = "itemNumber" if (" " not in text and
                               any(ch.isdigit() for ch in text) and
                               text.upper() == text) else "itemDescription"
        filters = [{"key": key, "condition": "contains", "values": [text],
                    "joinCondition": "and" if branch else None}]
        if branch:
            filters.append({"key": "branchNumber", "condition": "equals",
                            "values": [str(branch)], "joinCondition": None})
        got = self._call("/api/product/v1/search/items", {
            "filters": filters,
            "pagination": {"itemsPerPage": SEARCH_PAGE,
                           "pageNumber": int(page)}})
        items = []
        for it in (got or {}).get("items") or []:
            if not isinstance(it, dict) or not it.get("itemNumber"):
                continue
            if str(it.get("status") or "Active").lower() != "active":
                continue
            items.append({
                "sku": str(it["itemNumber"]),
                "desc": " ".join(str(it.get("itemDescription") or "")
                                 .split()),
                "units": [str(u.get("code")) for u in it.get("uoms") or []
                          if isinstance(u, dict) and u.get("code")],
                "by_length": bool(it.get("isDimensional"))})
        total = int(((got or {}).get("pagination") or {})
                    .get("totalItems") or len(items))
        return items, total

    def prices(self, ship_to, branch, lines):
        """Your price for each line: lines = [{"sku", "unit"}]. Returns
        {(sku, unit): {"price": Decimal or None, "unit", "why"}} - price
        None with the reason when ABC has no price to give."""
        if not ship_to or not branch:
            raise LinkError("Pick your ABC Supply account and branch "
                            "first.")
        out = {}
        lines = list(lines)
        for at in range(0, len(lines), PRICE_BATCH):
            chunk = lines[at:at + PRICE_BATCH]
            req = []
            for n, ln in enumerate(chunk):
                row = {"id": str(n), "itemNumber": str(ln["sku"]),
                       "quantity": 1}
                if ln.get("unit"):
                    row["uom"] = str(ln["unit"])
                req.append(row)
            got = self._call("/api/pricing/v2/prices", {
                "requestId": f"qs-{int(time.time())}-{at}",
                "shipToNumber": str(ship_to), "branchNumber": str(branch),
                "purpose": "estimating", "lines": req})
            back = {str(x.get("id")): x for x in (got or {}).get("lines")
                    or [] if isinstance(x, dict)}
            for n, ln in enumerate(chunk):
                x = back.get(str(n)) or {}
                st = x.get("status") or {}
                price = _dec(x.get("unitPrice"))
                ok = str(st.get("code") or "").upper() == "OK"
                why = ""
                if not x:
                    why = "ABC Supply gave no answer for this item"
                elif not ok:
                    why = str(st.get("message") or
                              "ABC Supply couldn't price it")
                elif not price or price <= 0:
                    why = ("the branch stocks it but has no price entered; "
                           "call the branch")
                out[(str(ln["sku"]), str(ln.get("unit") or ""))] = {
                    "price": None if why else price,
                    "unit": str(x.get("uom") or ln.get("unit") or ""),
                    "why": why}
        return out


# ---- the price list file ---------------------------------------------------

def _today():
    return datetime.date.today().isoformat()


def new_list(ship_to, branch, name=""):
    from .estimating import supplier_prices as sp
    return {"kind": sp.KIND, "version": sp.VERSION, "supplier": NAME,
            "effective": _today(), "source_file": "ABC Supply (live)",
            "imported": _today(), "items": [],
            "abc": {"ship_to": str(ship_to), "branch": str(branch),
                    "name": str(name or "")}}


def is_abc(pl):
    return isinstance(pl, dict) and isinstance(pl.get("abc"), dict) and \
        bool(pl["abc"].get("ship_to"))


def add_items(client, pl, picks):
    """Price the picked search results ([{"sku", "desc", "unit"}]) and put
    them in the list (an item already there gets the new price). Returns
    {"added", "updated", "skipped": [(sku, why)]}."""
    picks = [p for p in picks if p.get("sku")]
    skipped = [(p["sku"], "sold by length; ABC prices it per piece by "
                "length") for p in picks if p.get("by_length")]
    picks = [p for p in picks if not p.get("by_length")]
    got = client.prices(pl["abc"]["ship_to"], pl["abc"]["branch"], picks)
    have = {(str(i.get("sku")), str(i.get("unit") or "")): i
            for i in pl["items"]}
    added = updated = 0
    for p in picks:
        r = got[(str(p["sku"]), str(p.get("unit") or ""))]
        if r["price"] is None:
            skipped.append((p["sku"], r["why"]))
            continue
        key = (str(p["sku"]), r["unit"])
        item = have.get(key) or have.get((str(p["sku"]), ""))
        if item is None:
            item = {"sku": str(p["sku"])[:60], "pack": "1", "category": ""}
            pl["items"].append(item)
            have[key] = item
            added += 1
        else:
            updated += 1
        item.update(desc=str(p.get("desc") or item.get("desc") or "")[:300],
                    unit=r["unit"][:12], price=str(r["price"]),
                    checked=_today())
    pl["effective"] = _today()
    return {"added": added, "updated": updated, "skipped": skipped}


def update_prices(client, pl):
    """Ask ABC Supply again for every item in the list. Returns {"same",
    "changed": [(sku, desc, old, new)], "skipped": [(sku, why)]}; the
    list's prices and date are brought up to date (save it after)."""
    if not is_abc(pl):
        raise LinkError("That price list wasn't made from ABC Supply here, "
                        "so it has no account and branch to price for.")
    lines = [{"sku": i.get("sku"), "unit": i.get("unit") or ""}
             for i in pl["items"] if i.get("sku")]
    got = client.prices(pl["abc"]["ship_to"], pl["abc"]["branch"], lines)
    same, changed, skipped = 0, [], []
    for i in pl["items"]:
        r = got.get((str(i.get("sku")), str(i.get("unit") or "")))
        if r is None:
            continue
        if r["price"] is None:
            skipped.append((i["sku"], r["why"]))
            continue
        old = _dec(i.get("price"))
        if old is not None and old == r["price"]:
            same += 1
        else:
            changed.append((i["sku"], i.get("desc") or "",
                            str(old) if old is not None else "",
                            str(r["price"])))
            i["price"] = str(r["price"])
        i["checked"] = _today()
    pl["effective"] = _today()
    return {"same": same, "changed": changed, "skipped": skipped}
