"""Live link to the GC Portal: read a project's RFIs and Submittals into
the Project Center (Project Center > GC Portal Sign-In and Sync).

For jobs where an owner or GC runs the project in the GC Portal and invites
you to it: pick the project and its RFIs and Submittals come into the
Project Center's logs, each marked with where it came from. Syncing
again updates what changed; nothing is added twice (gcportal_files.
import_log). It only reads from the GC Portal: nothing is written there.

The sign-in is the same one GC Portal Link uses (gcportal.py): the
company's own app keys (extnames.GC_PORTAL_DEV_SITE), the OAuth 2.0 code
pasted back, and the tokens kept encrypted on this computer. Signing in
here signs in there too, and the other way round.

Hosts: extnames.GC_PORTAL_ENVS (production and the developer sandbox).
Every call carries the company header (extnames.GC_PORTAL_COMPANY_HEADER).

No Qt here (gcportal_live_ui.py is the window); tested against a fake
GC Portal on this computer (tests/test_gcportal_live.py).
"""
import json
import logging
import time
import urllib.error
import urllib.parse
import urllib.request

from . import extnames, gcportal_files, policy, secretstore, settings

log = logging.getLogger(__name__)

OOB = "urn:ietf:wg:oauth:2.0:oob"
HOSTS = {False: extnames.GC_PORTAL_ENVS["production"],
         True: extnames.GC_PORTAL_ENVS["sandbox"]}
# the same keys and sign-in as GC Portal Link (gcportal.py)
S_ID = "gcportal_client_id"
S_SECRET = "gcportal_client_secret"         # encrypted (secretstore)
S_TOKENS = "gcportal_tokens"                # encrypted (secretstore)
S_ENV = "gcportal_env"                      # "production" or "sandbox"
S_COMPANY = "gcportal_live_company"         # {"id", "name"}
TIMEOUT = 60
PER_PAGE = 100
MAX_PAGES = 50


class GCPortalLiveError(Exception):
    """Said to the user in plain words."""


class SignInRefused(GCPortalLiveError):
    """GC Portal refused the keys, the code or the saved sign-in."""


class Client:
    def __init__(self, client_id=None, secret=None, sandbox=None,
                 tokens=None, hosts=None, save=True):
        self.client_id = (settings.get(S_ID) or "") if client_id is None \
            else client_id
        self.secret = secretstore.get_secret(S_SECRET) if secret is None \
            else secret
        self.sandbox = settings.get(S_ENV) == "sandbox" if sandbox is None \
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
        settings.set(S_ENV, "sandbox" if self.sandbox else "production")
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
            raise GCPortalLiveError("Type your GC Portal app's Client ID first.")
        q = urllib.parse.urlencode({"response_type": "code",
                                    "client_id": self.client_id.strip(),
                                    "redirect_uri": OOB})
        return f"{self.login}/oauth/authorize?{q}"

    def _token(self, body):
        if not self.client_id.strip() or not self.secret.strip():
            raise GCPortalLiveError("Type your GC Portal app's Client ID and "
                               "Client Secret first.")
        body = dict(body, client_id=self.client_id.strip(),
                    client_secret=self.secret.strip(), redirect_uri=OOB)
        url = f"{self.login}/oauth/token"
        try:
            data = self._send(url, body=body, auth=False)
        except _Unauthorized:
            raise SignInRefused(
                "GC Portal didn't accept the sign-in. Check the Client ID "
                "and Client Secret (and the sandbox box), then sign in "
                "again.") from None
        if not isinstance(data, dict) or not data.get("access_token"):
            raise GCPortalLiveError("GC Portal didn't return a sign-in. Try the "
                               "sign-in again.")
        self.tokens = {"access_token": data["access_token"],
                       "refresh_token": data.get("refresh_token") or "",
                       "expires_at": time.time() +
                       float(data.get("expires_in") or 5400) - 120}
        if self._save:
            secretstore.set_secret(S_TOKENS, json.dumps(self.tokens))
        return True

    def exchange(self, code):
        """Finish sign-in with the code GC Portal showed."""
        code = "".join(str(code or "").split())
        if not code:
            raise GCPortalLiveError("Paste the code GC Portal showed after you "
                               "allowed access.")
        return self._token({"grant_type": "authorization_code",
                            "code": code})

    def refresh(self):
        rt = self.tokens.get("refresh_token")
        if not rt:
            raise GCPortalLiveError("Sign in to GC Portal again.")
        return self._token({"grant_type": "refresh_token",
                            "refresh_token": rt})

    # ---- calls -----------------------------------------------------------
    def _send(self, url, body=None, auth=True, company=None):
        policy.check("gcportal", url)
        headers = {"Accept": "application/json"}
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if auth:
            headers["Authorization"] = \
                f"Bearer {self.tokens.get('access_token', '')}"
            if company:
                headers[extnames.GC_PORTAL_COMPANY_HEADER] = str(company)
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
                raise GCPortalLiveError(
                    "GC Portal says this sign-in isn't allowed to see that"
                    + (f" ({why})" if why else "") + ". Ask the project's "
                    "GC Portal admin for access to its RFIs and "
                    "Submittals.") from e
            if e.code == 429:
                raise GCPortalLiveError("GC Portal is asking to slow down. Wait a "
                                   "minute and try again.") from e
            raise GCPortalLiveError(f"GC Portal answered with error {e.code}"
                               + (f": {why}" if why else ".")) from e
        except (urllib.error.URLError, OSError) as e:
            raise GCPortalLiveError("GC Portal couldn't be reached. Check the "
                               f"internet connection ({e}).") from e
        try:
            return json.loads(raw) if raw.strip() else {}
        except ValueError as e:
            raise GCPortalLiveError("The GC Portal's answer couldn't be read.") from e

    def get(self, path, params=None, company=None):
        """One GET, signing in again quietly when the sign-in ran out."""
        if not self.signed_in:
            raise GCPortalLiveError("Sign in to GC Portal first.")
        if self.tokens.get("expires_at", 0) and \
                time.time() > float(self.tokens["expires_at"]) and \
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
                raise GCPortalLiveError("The GC Portal sign-in has ended. Sign in "
                                   "again.") from None
            try:
                return self._send(url, company=company)
            except _Unauthorized:
                raise GCPortalLiveError("GC Portal refused the sign-in. Sign in "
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


# ---- the GC Portal's items as Project Center records ---------------------------

def _name(v):
    """A person or company from the GC Portal's {"name": ...} (or a list)."""
    if isinstance(v, list):
        return ", ".join(n for n in (_name(x) for x in v) if n)
    if isinstance(v, dict):
        return str(v.get("name") or v.get("login") or "").strip()
    return str(v or "").strip()


def _day(v):
    return str(v or "")[:10]


def _plain(v):
    """GC Portal sends some text as HTML."""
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
    rec = {"source": gcportal_files.SOURCE,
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
    rec = {"source": gcportal_files.SOURCE,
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
    """Bring the GC Portal project's RFIs and Submittals into the Project
    Center. Returns {kind: (added, updated)}; a kind the sign-in may not
    see is {"kind": "the reason"} instead."""
    out = {}
    for kind in kinds:
        try:
            recs = client.rfis(company, project) if kind == "rfi" else \
                client.submittals(company, project)
        except GCPortalLiveError as e:
            out[kind] = str(e)
            continue
        recs = [r for r in recs if r.get("subject" if kind == "rfi"
                                         else "title")]
        out[kind] = gcportal_files.import_log(store, recs, kind)
    return out
