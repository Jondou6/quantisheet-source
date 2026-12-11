"""Live link to Procore with your company's own Procore app keys.

For jobs where an owner or GC runs the project in Procore and invites
you: sign in once, pick the company and project, and bring that
project's RFIs and Submittals into the Project Center. Bringing them in
again updates what changed; nothing is added twice (procore_link.
import_log). It only reads from Procore: nothing is written there.

Why your own keys: Procore's sign-in (OAuth 2.0 authorization code) needs
a client secret, and a secret can't be shipped inside a program whose
source is public. So the Client ID and Client Secret come from an app
your company registers once in Procore's Developer Portal (free), with
the redirect "urn:ietf:wg:oauth:2.0:oob". They are kept on this computer
only, encrypted for this user (secretstore), and are never logged.

Hosts (procore.github.io/documentation, OAuth endpoints and "Making your
first call"): sign-in at login.procore.com, calls at api.procore.com;
the development sandbox signs in at login-sandbox.procore.com and calls
sandbox.procore.com. Every call carries "Procore-Company-Id".

No Qt here (procore_api_ui.py is the window); tested against a fake
Procore on this computer (tests/test_procore_api.py).
"""
import json
import logging
import time
import urllib.error
import urllib.parse
import urllib.request

from . import policy, secretstore, settings

log = logging.getLogger(__name__)

OOB = "urn:ietf:wg:oauth:2.0:oob"
HOSTS = {False: ("https://login.procore.com", "https://api.procore.com"),
         True: ("https://login-sandbox.procore.com",
                "https://sandbox.procore.com")}
S_ID = "procore_client_id"
S_SECRET = "procore_client_secret"          # encrypted (secretstore)
S_TOKENS = "procore_tokens"                 # encrypted (secretstore)
S_SANDBOX = "procore_sandbox"
S_COMPANY = "procore_company"               # {"id", "name"}
TIMEOUT = 60
PER_PAGE = 100
MAX_PAGES = 50


class ProcoreError(Exception):
    """Said to the user in plain words."""


class SignInRefused(ProcoreError):
    """Procore refused the keys, the code or the saved sign-in."""


class Client:
    def __init__(self, client_id=None, secret=None, sandbox=None,
                 tokens=None, hosts=None, save=True):
        self.client_id = (settings.get(S_ID) or "") if client_id is None \
            else client_id
        self.secret = secretstore.get_secret(S_SECRET) if secret is None \
            else secret
        self.sandbox = bool(settings.get(S_SANDBOX)) if sandbox is None \
            else bool(sandbox)
        self.login, self.api = hosts or HOSTS[self.sandbox]
        self._fixed_hosts = hosts is not None
        self._save = save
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
        secretstore.set_secret(S_SECRET, self.secret.strip())

    @property
    def signed_in(self):
        return bool(self.tokens.get("refresh_token") or
                    self.tokens.get("access_token"))

    def sign_out(self):
        self.tokens = {}
        if self._save:
            secretstore.set_secret(S_TOKENS, "")

    def authorize_url(self):
        if not self.client_id.strip():
            raise ProcoreError("Type your Procore app's Client ID first.")
        q = urllib.parse.urlencode({"response_type": "code",
                                    "client_id": self.client_id.strip(),
                                    "redirect_uri": OOB})
        return f"{self.login}/oauth/authorize?{q}"

    def _token(self, body):
        if not self.client_id.strip() or not self.secret.strip():
            raise ProcoreError("Type your Procore app's Client ID and "
                               "Client Secret first.")
        body = dict(body, client_id=self.client_id.strip(),
                    client_secret=self.secret.strip(), redirect_uri=OOB)
        url = f"{self.login}/oauth/token"
        try:
            data = self._send(url, body=body, auth=False)
        except _Unauthorized:
            raise SignInRefused(
                "Procore didn't accept the sign-in. Check the Client ID "
                "and Client Secret (and the sandbox box), then sign in "
                "again.") from None
        if not isinstance(data, dict) or not data.get("access_token"):
            raise ProcoreError("Procore didn't return a sign-in. Try the "
                               "sign-in again.")
        self.tokens = {"access_token": data["access_token"],
                       "refresh_token": data.get("refresh_token") or "",
                       "expires": time.time() +
                       float(data.get("expires_in") or 5400) - 120}
        if self._save:
            secretstore.set_secret(S_TOKENS, json.dumps(self.tokens))
        return True

    def exchange(self, code):
        """Finish sign-in with the code Procore showed."""
        code = "".join(str(code or "").split())
        if not code:
            raise ProcoreError("Paste the code Procore showed after you "
                               "allowed access.")
        return self._token({"grant_type": "authorization_code",
                            "code": code})

    def refresh(self):
        rt = self.tokens.get("refresh_token")
        if not rt:
            raise ProcoreError("Sign in to Procore again.")
        return self._token({"grant_type": "refresh_token",
                            "refresh_token": rt})

    # ---- calls -----------------------------------------------------------
    def _send(self, url, body=None, auth=True, company=None):
        policy.check("procore", url)
        headers = {"Accept": "application/json"}
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if auth:
            headers["Authorization"] = \
                f"Bearer {self.tokens.get('access_token', '')}"
            if company:
                headers["Procore-Company-Id"] = str(company)
        req = urllib.request.Request(url, data=data, headers=headers,
                                     method="POST" if data else "GET")
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                raw = resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code == 401:
                raise _Unauthorized() from e
            why = ""
            try:
                j = json.loads(e.read().decode("utf-8", "replace"))
                why = str(j.get("error_description") or j.get("message")
                          or j.get("error") or j.get("errors") or "")[:200]
            except Exception:                             # noqa: BLE001
                pass
            if e.code == 403:
                raise ProcoreError(
                    "Procore says this sign-in isn't allowed to see that"
                    + (f" ({why})" if why else "") + ". Ask the project's "
                    "Procore admin for access to its RFIs and "
                    "Submittals.") from e
            if e.code == 429:
                raise ProcoreError("Procore is asking to slow down. Wait a "
                                   "minute and try again.") from e
            raise ProcoreError(f"Procore answered with error {e.code}"
                               + (f": {why}" if why else ".")) from e
        except (urllib.error.URLError, OSError) as e:
            raise ProcoreError("Procore couldn't be reached. Check the "
                               f"internet connection ({e}).") from e
        try:
            return json.loads(raw) if raw.strip() else {}
        except ValueError as e:
            raise ProcoreError("Procore's answer couldn't be read.") from e

    def get(self, path, params=None, company=None):
        """One GET, signing in again quietly when the sign-in ran out."""
        if not self.signed_in:
            raise ProcoreError("Sign in to Procore first.")
        if self.tokens.get("expires", 0) and \
                time.time() > self.tokens["expires"] and \
                self.tokens.get("refresh_token"):
            self.refresh()
        url = f"{self.api}{path}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        try:
            return self._send(url, company=company)
        except _Unauthorized:
            try:
                self.refresh()
            except SignInRefused:
                self.sign_out()
                raise ProcoreError("The Procore sign-in has ended. Sign in "
                                   "again.") from None
            try:
                return self._send(url, company=company)
            except _Unauthorized:
                raise ProcoreError("Procore refused the sign-in. Sign in "
                                   "again.") from None

    def pages(self, path, params=None, company=None):
        """Every item of a list call."""
        out = []
        for page in range(1, MAX_PAGES + 1):
            got = self.get(path, dict(params or {}, page=page,
                                      per_page=PER_PAGE), company)
            if not isinstance(got, list):
                break
            out += got
            if len(got) < PER_PAGE:
                break
        return out

    def me(self):
        return self.get("/rest/v1.0/me")

    def companies(self):
        return [{"id": c.get("id"), "name": c.get("name") or ""}
                for c in self.pages("/rest/v1.0/companies")
                if isinstance(c, dict)]

    def projects(self, company):
        return [{"id": p.get("id"),
                 "name": p.get("display_name") or p.get("name") or "",
                 "number": p.get("project_number") or ""}
                for p in self.pages("/rest/v1.0/projects",
                                    {"company_id": company}, company)
                if isinstance(p, dict)]

    def rfis(self, company, project):
        return [rfi_record(r) for r in self.pages(
            f"/rest/v1.0/projects/{project}/rfis", None, company)
            if isinstance(r, dict)]

    def submittals(self, company, project):
        return [submittal_record(r) for r in self.pages(
            f"/rest/v1.0/projects/{project}/submittals", None, company)
            if isinstance(r, dict)]


class _Unauthorized(Exception):
    pass


# ---- Procore's items as Project Center records ---------------------------

def _name(v):
    """A person or company from Procore's {"name": ...} (or a list)."""
    if isinstance(v, list):
        return ", ".join(n for n in (_name(x) for x in v) if n)
    if isinstance(v, dict):
        return str(v.get("name") or v.get("login") or "").strip()
    return str(v or "").strip()


def _day(v):
    return str(v or "")[:10]


def _plain(v):
    """Procore sends some text as HTML."""
    import html
    import re
    t = re.sub(r"<br\s*/?>|</p>|</div>", "\n", str(v or ""), flags=re.I)
    t = html.unescape(re.sub(r"<[^>]+>", "", t))
    return "\n".join(ln.strip() for ln in t.splitlines()).strip()


def rfi_record(r):
    qs = r.get("questions") or []
    q0 = qs[0] if qs and isinstance(qs[0], dict) else {}
    answers = [a for a in (q0.get("answers") or []) if isinstance(a, dict)]
    official = [a for a in answers if a.get("official")] or answers[-1:]
    status = str(r.get("status") or "").lower()
    rec = {"source": "Procore",
           "ext_no": str(r.get("full_number") or r.get("number") or
                         r.get("id") or ""),
           "subject": str(r.get("subject") or r.get("title") or "").strip(),
           "status": {"draft": "Draft", "open": "Open"}.get(
               status, "Closed" if "closed" in status else "Open"),
           "question": _plain(q0.get("plain_text_body") or q0.get("body")),
           "answer": _plain(official[0].get("plain_text_body") or
                            official[0].get("body")) if official else "",
           "to": _name(r.get("ball_in_court") or r.get("assignees") or
                       r.get("assignee")),
           "from": _name(r.get("received_from")),
           "company": _name(r.get("responsible_contractor")),
           "due": _day(r.get("due_date")),
           "sent": _day(r.get("initiated_at") or r.get("created_at")),
           "answered": _day(r.get("time_resolved") or r.get("closed_at")),
           "location": _name(r.get("location")),
           "drawing": str(r.get("drawing_number") or "").strip(),
           "ext_id": str(r.get("id") or "")}
    return {k: v for k, v in rec.items() if v}


def submittal_record(r):
    status = r.get("status")
    status = _name(status) if isinstance(status, dict) else str(status or "")
    spec = r.get("specification_section")
    if isinstance(spec, dict):
        spec = spec.get("number") or spec.get("label") or ""
    rec = {"source": "Procore",
           "ext_no": str(r.get("formatted_number") or r.get("number") or
                         r.get("id") or ""),
           "title": str(r.get("title") or "").strip(),
           "spec": str(spec or "").strip(),
           "status": {"draft": "Draft", "open": "In Review",
                      "closed": "Closed"}.get(status.lower(), status),
           "type": _name(r.get("type")) if isinstance(r.get("type"), dict)
           else str(r.get("type") or ""),
           "company": _name(r.get("responsible_contractor")),
           "to": _name(r.get("ball_in_court")),
           "due": _day(r.get("due_date") or r.get("final_due_date")),
           "required": _day(r.get("required_on_site_date")),
           "sent": _day(r.get("issue_date") or r.get("created_at")),
           "ext_id": str(r.get("id") or "")}
    return {k: v for k, v in rec.items() if v}


def sync(client, store, company, project, kinds=("rfi", "submittal")):
    """Bring the Procore project's RFIs and Submittals into the Project
    Center. Returns {kind: (added, updated)}; a kind the sign-in may not
    see is {"kind": "the reason"} instead."""
    from . import procore_link
    out = {}
    for kind in kinds:
        try:
            recs = client.rfis(company, project) if kind == "rfi" else \
                client.submittals(company, project)
        except ProcoreError as e:
            out[kind] = str(e)
            continue
        recs = [r for r in recs if r.get("subject" if kind == "rfi"
                                         else "title")]
        out[kind] = procore_link.import_log(store, recs, kind)
    return out
