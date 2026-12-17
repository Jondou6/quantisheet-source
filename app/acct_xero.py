"""Live link to Xero with your company's own Xero app keys (Dec 12).

Sign in once, pick the tracking option that is this job (Xero files a
cost to a job with a tracking category such as "Job" or "Project"), and
the job's costs come into Direct Costs: the lines of approved and paid
bills (accounts payable invoices) and of spend money transactions that
carry that tracking option. Bringing them in again adds what is new and
brings a cost that changed in Xero up to date; nothing is added twice.
It only reads: nothing is written to Xero. Payroll and Xero Projects
aren't read (separate Xero services); Import Hours covers labor, and the
Gusto payroll report file can be brought in beside it (acct_gusto.py).

Why your own keys: Xero's sign-in (OAuth 2.0 authorization code) needs a
client secret, which can't ship inside a program whose source is public.
The company makes a Web app once at developer.xero.com (free while it is
connected to a handful of organisations; Xero's own pricing page says how
many) and types its Client ID and Client Secret here. The app's Redirect
URI can be http://localhost:5050/callback: after the sign-in the browser
lands on a page that doesn't load, and its address (with code= in it) is
pasted here, as with the Books Online link.

Scopes: apps made after March 2, 2026 must ask for Xero's granular
scopes; this asks for offline_access accounting.invoices.read
accounting.banktransactions.read accounting.settings.read. An older app
that was given only accounting.transactions.read can set the scopes in
the box under the keys.

Hosts (developer.xero.com, OAuth 2.0 and the Accounting API): sign-in at
login.xero.com, tokens at identity.xero.com, calls at api.xero.com.

No Qt here; tested against a pretend Xero on this computer
(tests/test_acct_xero.py). Not yet run against a real Xero organisation.
"""
import base64
import datetime as _dt
import json
import re
import secrets
import time
import urllib.parse
from decimal import Decimal, InvalidOperation

from . import acctlink, secretstore, settings
from .acctlink import LinkError, SignInRefused, Unauthorized

NAME = "Xero"
AUTH = "https://login.xero.com/identity/connect/authorize"
TOKEN = "https://identity.xero.com/connect/token"
API = "https://api.xero.com"
SCOPE = ("offline_access accounting.invoices.read "
         "accounting.banktransactions.read accounting.settings.read")
REDIRECT = "http://localhost:5050/callback"
MAX_PAGES = 200
S_ID = "xero_client_id"
S_SECRET = "xero_client_secret"             # encrypted (secretstore)
S_TOKENS = "xero_tokens"                    # encrypted (secretstore)
S_REDIRECT = "xero_redirect"
S_SCOPE = "xero_scope"
LIVE = ("AUTHORISED", "PAID")


class Client:
    def __init__(self, client_id=None, secret=None, redirect=None,
                 scope=None, tokens=None, hosts=None, save=True):
        self.client_id = (settings.get(S_ID) or "") if client_id is None \
            else client_id
        self.secret = secretstore.get_secret(S_SECRET) if secret is None \
            else secret
        self.redirect = (settings.get(S_REDIRECT) or REDIRECT) \
            if redirect is None else redirect
        self.scope = (settings.get(S_SCOPE) or SCOPE) if scope is None \
            else scope
        self.auth, self.token_url, self.api = hosts or (AUTH, TOKEN, API)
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
        settings.set(S_REDIRECT, self.redirect.strip())
        settings.set(S_SCOPE, " ".join(self.scope.split()))
        secretstore.set_secret(S_SECRET, self.secret.strip())

    @property
    def tenant(self):
        return str(self.tokens.get("tenant") or "")

    @property
    def tenant_name(self):
        return str(self.tokens.get("tenant_name") or "")

    @property
    def signed_in(self):
        return bool(self.tokens.get("refresh_token") and self.tenant)

    def sign_out(self):
        self.tokens = {}
        if self._save:
            secretstore.set_secret(S_TOKENS, "")

    def _need_keys(self):
        if not self.client_id.strip() or not self.secret.strip():
            raise LinkError("Type your Xero app's Client ID and Client "
                            "Secret first.")

    def authorize_url(self):
        if not self.client_id.strip():
            raise LinkError("Type your Xero app's Client ID first.")
        if not re.match(r"(https://|http://localhost)", self.redirect.strip(),
                        re.I):
            raise LinkError("Type the Redirect URI you added to your Xero "
                            "app (such as http://localhost:5050/callback).")
        self._state = secrets.token_urlsafe(12)
        q = urllib.parse.urlencode({
            "response_type": "code", "client_id": self.client_id.strip(),
            "redirect_uri": self.redirect.strip(),
            "scope": " ".join(self.scope.split()), "state": self._state})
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
            raise SignInRefused("Xero didn't accept the keys. Check the "
                                "Client ID and Client Secret.") from None
        except LinkError as e:
            if "error 400" in str(e):
                raise SignInRefused(
                    "Xero didn't accept the sign-in"
                    + (str(e).split("error 400", 1)[1].rstrip(".") or "")
                    + ". Sign in again and paste the new address; a code "
                    "works once and only for a few minutes.") from None
            raise
        if not isinstance(data, dict) or not data.get("access_token"):
            raise LinkError("Xero didn't return a sign-in. Try the sign-in "
                            "again.")
        # Xero gives a new refresh token every time; the old one stops
        # working, so the new one is kept at once
        self.tokens.update({
            "access_token": data["access_token"],
            "refresh_token": data.get("refresh_token") or
            self.tokens.get("refresh_token") or "",
            "expires": time.time() + float(data.get("expires_in") or 1800)
            - 120})
        return True

    def _keep(self):
        if self._save:
            secretstore.set_secret(S_TOKENS, json.dumps(self.tokens))

    def finish(self, pasted):
        """Finish sign-in with the address of the page Xero sent the
        browser to (or just its code)."""
        text = "".join(str(pasted or "").split())
        code = text
        if "?" in text or "code=" in text or "error=" in text:
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(text).query
                                      or text.split("?", 1)[-1])
            if q.get("error"):
                raise SignInRefused(
                    f"Xero says access wasn't allowed ({q['error'][0]}). "
                    + ("Your app may need the older scope "
                       "accounting.transactions.read: type it in Scopes. "
                       if q["error"][0] == "invalid_scope" else
                       "Sign in again and choose Allow access."))
            code = (q.get("code") or [""])[0]
            state = (q.get("state") or [""])[0]
            if self._state and state and state != self._state:
                raise LinkError("That address is from an earlier sign-in. "
                                "Click Open Xero Sign-In again and paste "
                                "the new one.")
        if not code:
            raise LinkError("Paste the whole address of the page you landed "
                            "on after Allow access. It has code= in it.")
        self.tokens = {}
        self._token({"grant_type": "authorization_code", "code": code,
                     "redirect_uri": self.redirect.strip()})
        orgs = self.organisations()
        if not orgs:
            raise LinkError("The sign-in worked but no Xero organisation "
                            "was connected. Sign in again and pick one.")
        self.tokens["tenant"] = orgs[0]["id"]
        self.tokens["tenant_name"] = orgs[0]["name"]
        self.tokens["orgs"] = orgs
        self._keep()
        return True

    def use_organisation(self, tenant_id):
        for o in self.tokens.get("orgs") or []:
            if o["id"] == tenant_id:
                self.tokens["tenant"] = o["id"]
                self.tokens["tenant_name"] = o["name"]
                self._keep()
                return True
        raise LinkError("That organisation isn't connected to this "
                        "sign-in.")

    def refresh(self):
        rt = self.tokens.get("refresh_token")
        if not rt:
            raise LinkError("Sign in to Xero again.")
        self._token({"grant_type": "refresh_token", "refresh_token": rt})
        self._keep()
        return True

    def _renew(self):
        try:
            self.refresh()
        except SignInRefused:
            self.sign_out()
            raise LinkError("The Xero sign-in has ended (it lasts 60 days "
                            "without a use). Sign in again.") from None

    # ---- calls -----------------------------------------------------------
    def _call(self, path, params=None, tenant=True):
        url = self.api + path + ("?" + urllib.parse.urlencode(params)
                                 if params else "")
        h = {"Authorization": f"Bearer {self.tokens.get('access_token', '')}"}
        if tenant:
            h["xero-tenant-id"] = self.tenant
        return acctlink.send(NAME, url, headers=h)[1]

    def get(self, path, params=None, tenant=True):
        if not self.tokens.get("refresh_token"):
            raise LinkError("Sign in to Xero first.")
        if not self.tokens.get("access_token") or \
                time.time() > self.tokens.get("expires", 0):
            self._renew()
        try:
            return self._call(path, params, tenant)
        except Unauthorized:
            self._renew()
            try:
                return self._call(path, params, tenant)
            except Unauthorized:
                raise LinkError("Xero refused the sign-in. Sign in "
                                "again.") from None

    def organisations(self):
        got = self.get("/connections", tenant=False)
        return [{"id": str(c.get("tenantId") or ""),
                 "name": str(c.get("tenantName") or "")}
                for c in (got if isinstance(got, list) else [])
                if isinstance(c, dict) and c.get("tenantId") and
                str(c.get("tenantType") or "ORGANISATION") == "ORGANISATION"]

    def jobs(self):
        """Every tracking option: [{"id": "<category id>|<option name>",
        "name": "Job: Smith Kitchen", "category", "option"}], by name."""
        got = self.get("/api.xro/2.0/TrackingCategories") or {}
        out = []
        for tc in got.get("TrackingCategories") or []:
            if str(tc.get("Status") or "ACTIVE") != "ACTIVE":
                continue
            cid, cname = str(tc.get("TrackingCategoryID") or ""), \
                str(tc.get("Name") or "")
            for o in tc.get("Options") or []:
                if str(o.get("Status") or "ACTIVE") != "ACTIVE":
                    continue
                on = str(o.get("Name") or "")
                out.append({"id": f"{cid}|{on}", "name": f"{cname}: {on}",
                            "category": cname, "option": on})
        return sorted(out, key=lambda j: j["name"].lower())

    def accounts(self):
        got = self.get("/api.xro/2.0/Accounts") or {}
        return {str(a.get("Code") or ""): str(a.get("Name") or "")
                for a in got.get("Accounts") or [] if a.get("Code")}

    def _paged(self, path, key, where):
        out = []
        for page in range(1, MAX_PAGES + 1):
            got = self.get(path, {"where": where, "page": page}) or {}
            rows = [r for r in got.get(key) or [] if isinstance(r, dict)]
            out += rows
            if len(rows) < 100:
                break
        return out

    def cost_rows(self, job_id, since="", code_from="auto"):
        """(rows in acctlink.HEAD order, notes) for the tracking option
        `job_id` ("<category id>|<option name>"). `since`: only
        transactions dated then or later (YYYY-MM-DD)."""
        cid, _, option = str(job_id or "").partition("|")
        if not option:
            raise LinkError("Pick the job's tracking option first.")
        accounts = self.accounts()
        day = _day(since)
        when = ""
        if day:
            y, m, d = day.split("-")
            when = f" AND Date >= DateTime({int(y)}, {int(m)}, {int(d)})"
        rows, other = [], 0
        bills = self._paged("/api.xro/2.0/Invoices", "Invoices",
                            'Type=="ACCPAY"' + when)
        for b in bills:
            if str(b.get("Status") or "") not in LIVE:
                continue
            got, n = txn_rows("bill", b, cid, option, accounts, code_from)
            rows += got
            other += n
        spends = self._paged("/api.xro/2.0/BankTransactions",
                             "BankTransactions", 'Type=="SPEND"' + when)
        for s in spends:
            if str(s.get("Status") or "") != "AUTHORISED":
                continue
            got, n = txn_rows("spend", s, cid, option, accounts, code_from)
            rows += got
            other += n
        notes = []
        if not rows and other:
            notes.append(f"Xero has {other} cost line(s) in that time, none "
                         "with this tracking option. A cost counts for a "
                         "job when its line has the job's tracking option "
                         "picked in Xero.")
        return rows, notes


def _dec(v):
    try:
        return Decimal(str(v))
    except (InvalidOperation, ValueError):
        return None


def _day(v):
    t = str(v or "").strip()
    return t if re.fullmatch(r"\d{4}-\d{2}-\d{2}", t) else ""


def xero_date(txn):
    """A transaction's date as YYYY-MM-DD: from DateString, or Xero's
    "/Date(1733011200000+0000)/"."""
    s = str(txn.get("DateString") or "")
    if re.match(r"\d{4}-\d{2}-\d{2}", s):
        return s[:10]
    m = re.search(r"/Date\((-?\d+)", str(txn.get("Date") or ""))
    if m:
        return _dt.datetime.fromtimestamp(int(m.group(1)) / 1000,
                                          _dt.timezone.utc).date().isoformat()
    s = str(txn.get("Date") or "")
    return s[:10] if re.match(r"\d{4}-\d{2}-\d{2}", s) else ""


def _tracked(line, cid, option):
    for t in line.get("Tracking") or []:
        if not isinstance(t, dict):
            continue
        same_cat = not cid or str(t.get("TrackingCategoryID") or "") == cid
        if same_cat and str(t.get("Option") or "").strip().lower() == \
                option.strip().lower():
            return True
    return False


def txn_rows(kind, txn, cid, option, accounts=None, code_from="auto"):
    """(rows for the lines of one bill or spend marked with the tracking
    option, how many lines were for something else)."""
    accounts = accounts or {}
    rows, other = [], 0
    date = xero_date(txn)
    vendor = str((txn.get("Contact") or {}).get("Name") or "")
    ref = str(txn.get("InvoiceNumber") or txn.get("Reference") or "")
    tid = str(txn.get("InvoiceID") or txn.get("BankTransactionID") or "")
    inclusive = str(txn.get("LineAmountTypes") or "") == "Inclusive"
    for i, ln in enumerate(txn.get("LineItems") or []):
        if not isinstance(ln, dict):
            continue
        if not _tracked(ln, cid, option):
            other += 1
            continue
        amt = _dec(ln.get("LineAmount"))
        if amt is None:
            continue
        if inclusive:
            amt -= _dec(ln.get("TaxAmount")) or Decimal(0)
        acct = accounts.get(str(ln.get("AccountCode") or ""), "")
        names = {"item": str(ln.get("ItemCode") or ""),
                 "class": "",
                 "account": acct or str(ln.get("AccountCode") or "")}
        code = acctlink.pick_code(names, "item" if code_from == "item" else
                                  "account" if code_from == "account" else
                                  "auto")
        desc = " ".join(str(ln.get("Description") or "").split())[:300]
        qty = _dec(ln.get("Quantity"))
        key = f"xero:{kind}:{tid}:{ln.get('LineItemID') or i}"
        rows.append([date, vendor, code,
                     acctlink.guess_category(acct, names["item"], desc),
                     str(amt.quantize(Decimal("0.01"))), desc, ref,
                     "" if qty is None else str(qty), "", key])
    return rows, other
