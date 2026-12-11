"""Live link to Acumatica with your company's own site and sign-in.

Type your Acumatica site's address and sign in with an Acumatica user,
pick the project, and its costs come into the job's Direct Costs: the
lines of released AP Bills marked for that project, with the cost code,
quantity and unit (Debit Adjustments come in as a minus). Bringing them
in again adds what is new and brings a changed cost up to date; nothing
is added twice. It only reads: nothing is written to Acumatica.

No keys to register: Acumatica's web service signs a user in on the
company's own site (POST /entity/auth/login) and this link signs out
again after every read, as Acumatica asks, so it doesn't hold one of the
licence's web-service seats. Acumatica's guide says this user-and-
password sign-in will be retired in a later version in favour of OAuth;
when your site stops accepting it, this link will say so.

It reads the "Default" endpoint every Acumatica site has, at the newest
version the site lists (GET /entity), entities Project and Bill.

No Qt here; written from Acumatica's published guide and tested against
a pretend Acumatica on this computer (tests/test_acct_acumatica.py). It
has not been run against a real Acumatica site.
"""
import http.cookiejar
import re
import urllib.parse
import urllib.request
from decimal import Decimal, InvalidOperation

from . import acctlink, secretstore, settings
from .acctlink import LinkError, SignInRefused, Unauthorized

NAME = "Acumatica"
S_URL = "acumatica_url"
S_USER = "acumatica_user"
S_TENANT = "acumatica_tenant"
S_BRANCH = "acumatica_branch"
S_PASSWORD = "acumatica_password"           # encrypted (secretstore)
FALLBACK_VERSION = "23.200.001"
PAGE = 200
MAX_PAGES = 250
RELEASED = ("open", "closed", "released")
MINUS = "debit adj"                 # "Debit Adj.": a vendor's credit
SKIP = ("prepayment",)


def clean_url(url):
    """https://site/instance from what was typed (a login page's address
    works too)."""
    u = str(url or "").strip().rstrip("/")
    if u and "://" not in u:
        u = "https://" + u
    u = re.sub(r"/(Frames/Login\.aspx|Main|entity)(\?.*|/.*)?$", "", u,
               flags=re.I)
    return u.rstrip("/")


def _v(obj, key, default=""):
    """Acumatica wraps every field: {"value": ...}."""
    x = (obj or {}).get(key)
    if isinstance(x, dict):
        x = x.get("value")
    return default if x is None else x


def _dec(v):
    try:
        d = Decimal(str(v))
    except (InvalidOperation, ValueError):
        return None
    return d if d.is_finite() else None


class Client:
    def __init__(self, url=None, user=None, password=None, tenant=None,
                 branch=None, save=True):
        g = settings.get
        self.url = clean_url(g(S_URL) if url is None else url)
        self.user = (g(S_USER) or "") if user is None else user
        self.tenant = (g(S_TENANT) or "") if tenant is None else tenant
        self.branch = (g(S_BRANCH) or "") if branch is None else branch
        self.password = secretstore.get_secret(S_PASSWORD) \
            if password is None else password
        self._save = save
        self._opener = None
        self._version = ""

    def save_keys(self, keep_password=True):
        settings.set(S_URL, self.url)
        settings.set(S_USER, self.user.strip())
        settings.set(S_TENANT, self.tenant.strip())
        settings.set(S_BRANCH, self.branch.strip())
        secretstore.set_secret(S_PASSWORD,
                               self.password if keep_password else "")

    # ---- sign in, sign out -----------------------------------------------
    def __enter__(self):
        self.login()
        return self

    def __exit__(self, *exc):
        self.logout()
        return False

    def login(self):
        if not self.url:
            raise LinkError("Type your Acumatica site's address, such as "
                            "https://yourcompany.acumatica.com.")
        if not self.user.strip() or not self.password:
            raise LinkError("Type the Acumatica user name and password.")
        self._version = ""
        self._opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        body = {"name": self.user.strip(), "password": self.password}
        if self.tenant.strip():
            body["tenant"] = self.tenant.strip()
        if self.branch.strip():
            body["branch"] = self.branch.strip()
        try:
            acctlink.send(NAME, f"{self.url}/entity/auth/login", body=body,
                          opener=self._opener)
        except Unauthorized:
            self._opener = None
            raise SignInRefused(
                "Acumatica didn't accept the sign-in. Check the user name "
                "and password, and the tenant if your site has more than "
                "one.") from None
        except LinkError as e:
            self._opener = None
            if "error 400" in str(e) or "error 500" in str(e):
                raise SignInRefused(
                    "Acumatica didn't accept the sign-in"
                    + (": " + str(e).split(": ", 1)[1] if ": " in str(e)
                       else ".")
                    + " Check the user name, password, tenant and "
                    "branch.") from None
            if "error 404" in str(e):
                raise LinkError(
                    "That address doesn't answer like an Acumatica site. "
                    "Type the address you sign in to Acumatica at, up to "
                    "and including the site's name.") from None
            raise
        return True

    def logout(self):
        if self._opener is None:
            return
        try:
            acctlink.send(NAME, f"{self.url}/entity/auth/logout",
                          method="POST", body={}, opener=self._opener)
        except (LinkError, Unauthorized):
            pass                         # the session ends by itself later
        self._opener = None

    # ---- calls -----------------------------------------------------------
    def _get(self, path, params=None):
        if self._opener is None:
            raise LinkError("Sign in to Acumatica first.")
        url = f"{self.url}{path}"
        if params:
            url += "?" + urllib.parse.urlencode(
                params, quote_via=urllib.parse.quote, safe="$,'")
        try:
            return acctlink.send(NAME, url, opener=self._opener)[1]
        except Unauthorized:
            raise LinkError("Acumatica ended the sign-in. Try "
                            "again.") from None

    def version(self):
        """The newest version of the Default endpoint the site has."""
        if self._opener is None:
            raise LinkError("Sign in to Acumatica first.")
        if self._version:
            return self._version
        best = None
        try:
            got = self._get("/entity")
            for e in (got or {}).get("endpoints") or []:
                if str(e.get("name")) != "Default":
                    continue
                key = tuple(int(n) for n in
                            re.findall(r"\d+", str(e.get("version"))))
                if best is None or key > best[0]:
                    best = (key, str(e.get("version")))
        except LinkError:
            pass
        self._version = best[1] if best else FALLBACK_VERSION
        return self._version

    def _pages(self, entity, params):
        out = []
        base = f"/entity/Default/{self.version()}/{entity}"
        for page in range(MAX_PAGES):
            got = self._get(base, dict(params, **{
                "$top": PAGE, "$skip": page * PAGE}))
            if not isinstance(got, list):
                break
            out += [r for r in got if isinstance(r, dict)]
            if len(got) < PAGE:
                break
        return out

    def projects(self):
        """[{"id", "name"}] of the projects, by id."""
        out = []
        for p in self._pages("Project", {
                "$select": "ProjectID,Description,Status"}):
            pid = str(_v(p, "ProjectID")).strip()
            if not pid or pid.upper() == "X":       # X: the non-project
                continue
            if str(_v(p, "Status")).lower() in ("cancelled", "canceled"):
                continue
            out.append({"id": pid, "name": str(_v(p, "Description"))})
        return sorted(out, key=lambda p: p["id"].lower())

    def cost_rows(self, project, since=""):
        """(rows in acctlink.HEAD order, notes) for the project."""
        params = {"$expand": "Details"}
        since = str(since or "").strip()[:10]
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", since):
            params["$filter"] = (f"Date ge datetimeoffset'{since}"
                                 "T00:00:00+00:00'")
        else:
            since = ""
        rows, unreleased, other = [], 0, 0
        want = str(project).strip().lower()
        for bill in self._pages("Bill", params):
            got, held, n = bill_rows(bill, want, self.tenant or self.url,
                                     since)
            rows += got
            unreleased += held
            other += n
        notes = []
        if unreleased:
            notes.append(f"{unreleased} line(s) for this project are on "
                         "bills not released yet (on hold or balanced); "
                         "they come in once released.")
        if not rows and not unreleased and other:
            notes.append(f"Acumatica has {other} bill line(s) in that "
                         "time, none for this project.")
        return rows, notes


def bill_rows(bill, project, where="", since=""):
    """(rows, lines held back because the bill isn't released, lines for
    other projects) from one Bill with its Details."""
    kind = str(_v(bill, "Type")).strip().lower()
    if kind in SKIP:
        return [], 0, 0
    day = str(_v(bill, "Date"))[:10]
    if since and day and day < since:
        return [], 0, 0
    released = str(_v(bill, "Status")).strip().lower() in RELEASED
    minus = kind.startswith(MINUS)
    ref = str(_v(bill, "ReferenceNbr")).strip()
    rows, held, other = [], 0, 0
    for n, d in enumerate(bill.get("Details") or [], 1):
        if not isinstance(d, dict):
            continue
        amt = _dec(_v(d, "Amount", None))
        if amt is None:
            amt = _dec(_v(d, "ExtendedCost", None))
        if not amt:
            continue
        if str(_v(d, "Project")).strip().lower() != project:
            other += 1
            continue
        if not released:
            held += 1
            continue
        code = str(_v(d, "CostCode")).strip()
        if not code or set(code) <= {"0"}:          # 0000: "no cost code"
            code = str(_v(d, "ProjectTask")).strip() or \
                str(_v(d, "Account")).strip()
        # a line's own "Description" is its account's name, not the cost's
        desc = str(_v(d, "TransactionDescription") or
                   _v(bill, "Description"))
        qty = _dec(_v(d, "Qty", None))
        amt = amt.quantize(Decimal("0.01"))
        rows.append([
            day, str(_v(bill, "Vendor")) or "(from Acumatica)", code,
            acctlink.guess_category(_v(d, "InventoryID"),
                                    _v(d, "Description"), desc),
            str(-amt if minus else amt), " ".join(desc.split())[:300],
            str(_v(bill, "VendorRef") or ref),
            str(qty) if qty else "", str(_v(d, "UOM")) if qty else "",
            f"acu:{where}:{_v(bill, 'Type')}:{ref}:{d.get('id') or n}"])
    return rows, held, other
