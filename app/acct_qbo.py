"""Live link to QuickBooks Online with your company's own Intuit app keys.

Sign in once, pick the customer or project that is this job, and its
costs come into the job's Direct Costs: the lines of Bills, Expenses and
Checks, and Vendor Credits (as a minus) that are marked for that customer
or one of its sub-customers. Bringing them in again adds what is new and
brings a cost that changed in QuickBooks up to date; nothing is added
twice. The Products and Services list, with each item's purchase cost,
can be saved as a supplier price list file. It only reads: nothing is
written to QuickBooks. Payroll isn't read (QuickBooks keeps paycheck
costs out of this part of its service); Import Hours covers labor.

Why your own keys: Intuit's sign-in (OAuth 2.0 authorization code) needs
a client secret, and a secret can't ship inside a program whose source
is public. The Client ID and Client Secret come from an app your company
makes once at developer.intuit.com (free: Intuit's Builder tier, which
allows 500,000 reads a month). Production keys for your real books need
Intuit's short app questionnaire first; the Development keys work at
once with Intuit's sandbox company.

Intuit only sends the sign-in back to a web address registered on your
app (an https one for production), so there is no code to copy as with
Procore. Two ways in, both here:
  * register a Redirect URI on your app, sign in, and paste the address
    of the page you land on (it carries the code and the company's id);
  * or get a refresh token for your app in Intuit's OAuth 2.0 Playground
    and paste it with the Company ID.

Hosts (developer.intuit.com, OAuth 2.0 and "API basics"): sign-in at
appcenter.intuit.com, tokens at oauth.platform.intuit.com, calls at
quickbooks.api.intuit.com (the sandbox company at
sandbox-quickbooks.api.intuit.com).

No Qt here; tested against a pretend QuickBooks on this computer
(tests/test_acct_qbo.py).
"""
import base64
import json
import secrets
import time
import urllib.parse
from decimal import Decimal, InvalidOperation

from . import acctlink, secretstore, settings
from .acctlink import LinkError, SignInRefused, Unauthorized

NAME = "QuickBooks"
AUTH = "https://appcenter.intuit.com/connect/oauth2"
TOKEN = "https://oauth.platform.intuit.com/oauth2/v1/tokens/bearer"
API = {False: "https://quickbooks.api.intuit.com",
       True: "https://sandbox-quickbooks.api.intuit.com"}
SCOPE = "com.intuit.quickbooks.accounting"
PLAYGROUND = "https://developer.intuit.com/v2/OAuth2Playground/RedirectUrl"
MINOR = 75
PAGE = 1000
MAX_PAGES = 100
S_ID = "qbo_client_id"
S_SECRET = "qbo_client_secret"              # encrypted (secretstore)
S_TOKENS = "qbo_tokens"                     # encrypted (secretstore)
S_SANDBOX = "qbo_sandbox"
S_REDIRECT = "qbo_redirect"
S_CODE_FROM = "qbo_code_from"
CODE_FROM = ("auto", "item", "class", "account")
COST_TYPES = ("Bill", "Purchase", "VendorCredit")


class Client:
    def __init__(self, client_id=None, secret=None, sandbox=None,
                 redirect=None, tokens=None, hosts=None, save=True):
        self.client_id = (settings.get(S_ID) or "") if client_id is None \
            else client_id
        self.secret = secretstore.get_secret(S_SECRET) if secret is None \
            else secret
        self.sandbox = bool(settings.get(S_SANDBOX)) if sandbox is None \
            else bool(sandbox)
        self.redirect = (settings.get(S_REDIRECT) or PLAYGROUND) \
            if redirect is None else redirect
        # hosts: (sign-in page, token address, calls) - a test's pretend
        self.auth, self.token_url, self.api = hosts or (
            AUTH, TOKEN, API[self.sandbox])
        self._fixed_hosts = hosts is not None
        self._save = save
        self._state = ""
        if tokens is None:
            try:
                tokens = json.loads(secretstore.get_secret(S_TOKENS) or "{}")
            except ValueError:
                tokens = {}
        self.tokens = tokens if isinstance(tokens, dict) else {}

    # ---- keys and sign-in ------------------------------------------------
    def save_keys(self):
        settings.set(S_ID, self.client_id.strip())
        settings.set(S_SANDBOX, self.sandbox)
        settings.set(S_REDIRECT, self.redirect.strip())
        secretstore.set_secret(S_SECRET, self.secret.strip())

    @property
    def realm(self):
        return str(self.tokens.get("realm") or "")

    @property
    def signed_in(self):
        return bool(self.tokens.get("refresh_token") and self.realm)

    def sign_out(self):
        self.tokens = {}
        if self._save:
            secretstore.set_secret(S_TOKENS, "")

    def _need_keys(self):
        if not self.client_id.strip() or not self.secret.strip():
            raise LinkError("Type your Intuit app's Client ID and Client "
                            "Secret first.")

    def authorize_url(self):
        if not self.client_id.strip():
            raise LinkError("Type your Intuit app's Client ID first.")
        if not self.redirect.strip().lower().startswith(("https://",
                                                         "http://localhost")):
            raise LinkError("Type the Redirect URI you added to your Intuit "
                            "app. It starts with https://.")
        self._state = secrets.token_urlsafe(12)
        q = urllib.parse.urlencode({
            "client_id": self.client_id.strip(), "response_type": "code",
            "scope": SCOPE, "redirect_uri": self.redirect.strip(),
            "state": self._state})
        return f"{self.auth}?{q}"

    def _token(self, form):
        self._need_keys()
        basic = base64.b64encode(
            f"{self.client_id.strip()}:{self.secret.strip()}"
            .encode("utf-8")).decode("ascii")
        try:
            _s, data = acctlink.send(
                NAME, self.token_url, form=form,
                headers={"Authorization": f"Basic {basic}"})
        except Unauthorized:
            raise SignInRefused(
                "QuickBooks didn't accept the keys. Check the Client ID "
                "and Client Secret, and that the sandbox box matches the "
                "keys (Development keys go with the sandbox).") from None
        except LinkError as e:
            if "error 400" in str(e):
                raise SignInRefused(
                    "QuickBooks didn't accept the sign-in"
                    + (str(e).split("error 400", 1)[1].rstrip(".") or "")
                    + ". Sign in again and paste the new address; a code "
                    "works once and only for a few minutes.") from None
            raise
        if not isinstance(data, dict) or not data.get("access_token"):
            raise LinkError("QuickBooks didn't return a sign-in. Try the "
                            "sign-in again.")
        self.tokens = {
            "access_token": data["access_token"],
            # Intuit hands a new refresh token now and then: keep the latest
            "refresh_token": data.get("refresh_token") or
            self.tokens.get("refresh_token") or "",
            "expires": time.time() + float(data.get("expires_in") or 3600)
            - 120,
            "realm": self.tokens.get("realm") or ""}
        return True

    def _keep(self):
        if self._save:
            secretstore.set_secret(S_TOKENS, json.dumps(self.tokens))

    def finish(self, pasted, realm=""):
        """Finish sign-in with the address of the page QuickBooks sent the
        browser to (or just its code, with the Company ID typed)."""
        text = "".join(str(pasted or "").split())
        realm = "".join(str(realm or "").split())
        code = text
        if "?" in text or "code=" in text:
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(text).query
                                      or text.split("?", 1)[-1])
            if q.get("error"):
                raise SignInRefused("QuickBooks says access wasn't allowed "
                                    f"({q['error'][0]}). Sign in again and "
                                    "choose Connect.")
            code = (q.get("code") or [""])[0]
            realm = (q.get("realmId") or [realm])[0]
            state = (q.get("state") or [""])[0]
            if self._state and state and state != self._state:
                raise LinkError("That address is from an earlier sign-in. "
                                "Click Open QuickBooks Sign-In again and "
                                "paste the new one.")
        if not code:
            raise LinkError("Paste the whole address of the page you "
                            "landed on after you chose Connect. It has "
                            "code= in it.")
        if not realm:
            raise LinkError("That address has no company in it. Type the "
                            "Company ID (QuickBooks: the gear > Additional "
                            "info, or Ctrl+Alt+?).")
        self._token({"grant_type": "authorization_code", "code": code,
                     "redirect_uri": self.redirect.strip()})
        self.tokens["realm"] = realm
        self._keep()
        return True

    def use_refresh_token(self, token, realm):
        """Sign in with a refresh token made for this app in Intuit's
        OAuth 2.0 Playground, and the Company ID it is for."""
        token = "".join(str(token or "").split())
        realm = "".join(str(realm or "").split())
        if not token or not realm:
            raise LinkError("Paste the refresh token and type the Company "
                            "ID it is for.")
        old = self.tokens
        self.tokens = {"refresh_token": token, "realm": realm}
        try:
            self.refresh()
        except LinkError:
            self.tokens = old
            raise
        return True

    def refresh(self):
        rt = self.tokens.get("refresh_token")
        if not rt:
            raise LinkError("Sign in to QuickBooks again.")
        self._token({"grant_type": "refresh_token", "refresh_token": rt})
        self._keep()
        return True

    # ---- calls -----------------------------------------------------------
    def _call(self, path, params=None):
        q = dict(params or {}, minorversion=MINOR)
        url = (f"{self.api}/v3/company/{urllib.parse.quote(self.realm)}"
               f"{path}?{urllib.parse.urlencode(q)}")
        return acctlink.send(NAME, url, headers={
            "Authorization": f"Bearer {self.tokens.get('access_token', '')}"
        })[1]

    def get(self, path, params=None):
        """One GET, signing in again quietly when the sign-in ran out."""
        if not self.signed_in:
            raise LinkError("Sign in to QuickBooks first.")
        if not self.tokens.get("access_token") or \
                time.time() > self.tokens.get("expires", 0):
            self._renew()
        try:
            return self._call(path, params)
        except Unauthorized:
            self._renew()
            try:
                return self._call(path, params)
            except Unauthorized:
                raise LinkError("QuickBooks refused the sign-in. Sign in "
                                "again.") from None

    def _renew(self):
        try:
            self.refresh()
        except SignInRefused:
            self.sign_out()
            raise LinkError("The QuickBooks sign-in has ended. Sign in "
                            "again.") from None

    def query(self, entity, where=""):
        """Every row of `SELECT * FROM entity [WHERE ...]`."""
        out = []
        for page in range(MAX_PAGES):
            q = (f"SELECT * FROM {entity}" + (f" WHERE {where}" if where
                                              else "")
                 + f" STARTPOSITION {page * PAGE + 1} MAXRESULTS {PAGE}")
            got = self.get("/query", {"query": q})
            rows = ((got or {}).get("QueryResponse") or {}).get(entity) or []
            out += [r for r in rows if isinstance(r, dict)]
            if len(rows) < PAGE:
                break
        return out

    def company_name(self):
        got = self.get(f"/companyinfo/{urllib.parse.quote(self.realm)}")
        return str(((got or {}).get("CompanyInfo") or {})
                   .get("CompanyName") or "")

    def jobs(self):
        """Customers, sub-customers and projects: [{"id", "name",
        "parent", "project"}], by name."""
        out = [{"id": str(c.get("Id") or ""),
                "name": str(c.get("FullyQualifiedName") or
                            c.get("DisplayName") or ""),
                "parent": str((c.get("ParentRef") or {}).get("value") or ""),
                "project": bool(c.get("IsProject"))}
               for c in self.query("Customer", "Active = true")]
        return sorted((j for j in out if j["id"]),
                      key=lambda j: j["name"].lower())

    def cost_rows(self, job_id, jobs=None, since="", code_from="auto"):
        """(rows in acctlink.HEAD order, notes) for the customer and its
        sub-customers. `since`: only transactions dated then or later."""
        ids = family(job_id, self.jobs() if jobs is None else jobs)
        where = f"TxnDate >= '{_day(since)}'" if _day(since) else ""
        rows, other, notes = [], 0, []
        for kind in COST_TYPES:
            for txn in self.query(kind, where):
                got, n = txn_rows(kind, txn, ids, self.realm, code_from)
                rows += got
                other += n
        if not rows and other:
            notes.append(f"QuickBooks has {other} cost line(s) in that "
                         "time, none marked for this customer. A cost "
                         "counts for a job when its line has the customer "
                         "or project picked in QuickBooks.")
        return rows, notes

    def items(self):
        """(items for a supplier price list, how many had no cost)."""
        out, blank = [], 0
        for it in self.query("Item", "Active = true"):
            if str(it.get("Type") or "") == "Category":
                continue
            cost = _dec(it.get("PurchaseCost"))
            if not cost or cost <= 0:
                blank += 1
                continue
            name = str(it.get("Name") or "")
            out.append({
                "sku": " ".join(str(it.get("Sku") or name).split())[:60],
                "desc": " ".join(str(it.get("PurchaseDesc") or
                                     it.get("Description") or name)
                                 .split())[:300],
                "unit": "", "price": str(cost), "pack": "1",
                "category": str((it.get("ParentRef") or {}).get("name") or
                                it.get("Type") or "")[:60]})
        return out, blank


def _dec(v):
    try:
        d = Decimal(str(v))
    except (InvalidOperation, ValueError):
        return None
    return d if d.is_finite() else None


def _day(v):
    t = str(v or "").strip()[:10]
    return t if len(t) == 10 and t[4] == "-" and t[7] == "-" and \
        t.replace("-", "").isdigit() else ""


def family(job_id, jobs):
    """The customer's id and those of every sub-customer under it."""
    ids = {str(job_id)}
    grew = True
    while grew:
        grew = False
        for j in jobs:
            if j["parent"] in ids and j["id"] not in ids:
                ids.add(j["id"])
                grew = True
    return ids


def txn_rows(kind, txn, ids, realm="", code_from="auto"):
    """(rows for the lines of one Bill / Purchase / VendorCredit that are
    marked for a customer in `ids`, how many cost lines were for others)."""
    rows, other = [], 0
    minus = kind == "VendorCredit" or (kind == "Purchase" and
                                       bool(txn.get("Credit")))
    vendor = (txn.get("VendorRef") or txn.get("EntityRef") or {}).get("name")
    rate = _dec(txn.get("ExchangeRate")) or Decimal(1)
    for line in txn.get("Line") or []:
        if not isinstance(line, dict):
            continue
        d = line.get("AccountBasedExpenseLineDetail") or \
            line.get("ItemBasedExpenseLineDetail")
        if not isinstance(d, dict):
            continue
        amt = _dec(line.get("Amount"))
        if not amt:
            continue
        if str((d.get("CustomerRef") or {}).get("value") or "") not in ids:
            other += 1
            continue
        amt = (amt * rate).quantize(Decimal("0.01"))
        names = {"item": (d.get("ItemRef") or {}).get("name"),
                 "class": (d.get("ClassRef") or {}).get("name"),
                 "account": (d.get("AccountRef") or {}).get("name")}
        qty = _dec(d.get("Qty"))
        rows.append([
            str(txn.get("TxnDate") or "")[:10],
            vendor or "(from QuickBooks)",
            acctlink.pick_code(names, code_from),
            acctlink.guess_category(*names.values()),
            str(-amt if minus else amt),
            " ".join(str(line.get("Description") or
                         txn.get("PrivateNote") or "").split())[:300],
            str(txn.get("DocNumber") or ""),
            str(qty) if qty and "ItemRef" in d else "", "",
            f"qbo:{realm}:{kind}:{txn.get('Id')}:"
            f"{line.get('Id') or line.get('LineNum') or len(rows)}"])
    return rows, other


def price_list(items, company=""):
    """The items as a supplier price list (estimating/supplier_prices)."""
    import datetime
    from .estimating import supplier_prices as sp
    today = datetime.date.today().isoformat()
    return {"kind": sp.KIND, "version": sp.VERSION,
            "supplier": ("QuickBooks items"
                         + (f" ({company})" if company else ""))[:120],
            "effective": today, "source_file": "QuickBooks Online",
            "imported": today, "items": items}
