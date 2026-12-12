"""Procore link (Dec 11, Jon: "fold a Procore link into the PreconSuite
work"): send an RFI, a pay application or a bid into a GC's (or your own
company's) Procore project.

How it signs in: Procore's OAuth 2.0 for installed programs. The person
clicks Sign In, Procore's page opens in their browser, they sign in and
Procore shows a code; they paste the code into QuantiSheet. QuantiSheet
keeps the tokens encrypted on this computer (secretstore) and renews them
itself. Nothing goes through any server of ours.

What it needs from Procore: an app's Client ID and Client Secret
(developers.procore.com), and the app installed in the Procore company
whose project you send to - a Procore company admin does that once
(Company Admin > App Management). A sub sending into a GC's Procore needs
the GC to install it; Procore gives no other way in.

What it sends:
* an RFI: a new RFI in the project (subject, question, due date, schedule
  and cost impact, drawing number), with the RFI's PDF and its files
  attached. Procore numbers it and routes it to the RFI manager.
* a pay application: the G702/G703 PDF into the project's Documents, in a
  "Pay Applications" folder. (Procore's own Invoicing works from a
  commitment the GC sets up; the PDF is what the GC's Procore takes from a
  subcontractor everywhere.)
* a bid: the bid or proposal PDF into the project's Documents, in a
  "Bids" folder.

Pure Python (urllib), no Qt; tests replace urlopen.
"""
import json
import mimetypes
import os
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

from . import settings

ENVS = {
    "production": ("https://login.procore.com", "https://api.procore.com"),
    "sandbox": ("https://login-sandbox.procore.com",
                "https://sandbox.procore.com"),
}
OOB = "urn:ietf:wg:oauth:2.0:oob"
S_TOKENS = "procore_tokens"           # secretstore: JSON access/refresh
S_SECRET = "procore_client_secret"    # secretstore
FOLDERS = {"payapp": "Pay Applications", "bid": "Bids"}
MAX_FILE = 100 * 1024 * 1024
IMPACT = {"Yes": "yes_known", "Yes, unknown": "yes_unknown",
          "No": "no_impact", "None": "no_impact", "No impact": "no_impact",
          "Undetermined": "tbd", "TBD": "tbd", "N/A": "n_a"}


class ProcoreError(RuntimeError):
    pass


# ---------------------------------------------------------- settings
def env():
    e = settings.get("procore_env") or "production"
    return e if e in ENVS else "production"


def client_id():
    return (settings.get("procore_client_id") or "").strip()


def _secret():
    from . import secretstore
    return (secretstore.get_secret(S_SECRET) or "").strip()


def configure(cid, secret, environment="production"):
    """Keep the app's Client ID (settings) and Secret (encrypted)."""
    from . import secretstore
    cid, secret = (cid or "").strip(), (secret or "").strip()
    if not cid or not secret:
        raise ProcoreError("Enter the Procore app's Client ID and Client "
                           "Secret.")
    if environment not in ENVS:
        raise ProcoreError("Production or sandbox.")
    if cid != client_id() or environment != env():
        _save_tokens(None)                 # another app: sign in again
    settings.set("procore_client_id", cid)
    settings.set("procore_env", environment)
    secretstore.set_secret(S_SECRET, secret)


def _tokens():
    from . import secretstore
    raw = secretstore.get_secret(S_TOKENS) or ""
    try:
        t = json.loads(raw) if raw else {}
    except ValueError:
        t = {}
    return t if isinstance(t, dict) else {}


def _save_tokens(t):
    from . import secretstore
    secretstore.set_secret(S_TOKENS, json.dumps(t) if t else "")


def signed_in():
    return bool(client_id() and _tokens().get("refresh_token"))


def company():
    """(id, name) of the Procore company picked, or (None, "")."""
    cid = settings.get("procore_company_id")
    return (int(cid) if str(cid or "").isdigit() else None,
            settings.get("procore_company_name") or "")


def set_company(cid, name=""):
    settings.set("procore_company_id", int(cid))
    settings.set("procore_company_name", str(name or "")[:120])


def sign_out():
    _save_tokens(None)
    settings.set("procore_company_id", None)
    settings.set("procore_company_name", "")


# ---------------------------------------------------------- sign in
def authorize_url():
    """The page that asks the person to sign in to Procore and shows the
    code to paste back."""
    if not client_id():
        raise ProcoreError("Set up the Procore app first (Client ID and "
                           "Secret).")
    q = urllib.parse.urlencode({"response_type": "code",
                                "client_id": client_id(),
                                "redirect_uri": OOB})
    return f"{ENVS[env()][0]}/oauth/authorize?{q}"


def _token_call(fields):
    from . import policy
    url = ENVS[env()][0] + "/oauth/token"
    policy.check("procore", url)
    body = urllib.parse.urlencode(dict(fields, client_id=client_id(),
                                       client_secret=_secret(),
                                       redirect_uri=OOB)).encode()
    req = urllib.request.Request(url, data=body, method="POST", headers={
        "Content-Type": "application/x-www-form-urlencoded",
        "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            t = json.loads(r.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        if e.code in (400, 401):
            raise ProcoreError("Procore didn't accept that. Sign in again "
                               "(a code works once, for a few minutes), and "
                               "check the app's Client ID and Secret.")
        raise ProcoreError(f"Procore sign-in failed ({e.code}).")
    except urllib.error.URLError as e:
        raise ProcoreError(f"Can't reach Procore ({e.reason}).")
    if not t.get("access_token"):
        raise ProcoreError("Procore sent no access token.")
    t["expires_at"] = time.time() + int(t.get("expires_in") or 5400) - 120
    _save_tokens({k: t.get(k) for k in ("access_token", "refresh_token",
                                        "expires_at")})
    return t


def finish_sign_in(code):
    """Trade the code Procore showed for tokens."""
    code = str(code or "").strip()
    if "code=" in code:                        # the whole address pasted
        code = urllib.parse.parse_qs(urllib.parse.urlsplit(code).query) \
            .get("code", [""])[0]
    if not code:
        raise ProcoreError("Paste the code Procore showed after you signed "
                           "in.")
    _token_call({"grant_type": "authorization_code", "code": code})
    return True


def _access():
    t = _tokens()
    if not t.get("refresh_token"):
        raise ProcoreError("Sign in to Procore first (Project > Procore "
                           "Link).")
    if t.get("access_token") and float(t.get("expires_at") or 0) > \
            time.time():
        return t["access_token"]
    # each refresh gives a new refresh token; the old one is spent
    return _token_call({"grant_type": "refresh_token",
                        "refresh_token": t["refresh_token"]})["access_token"]


# ---------------------------------------------------------- API
def _multipart(fields):
    """(body, content type) for [(name, value)]; a value that is a
    (filename, bytes) pair is a file."""
    b = uuid.uuid4().hex
    out = []
    for name, val in fields:
        out.append(f"--{b}\r\n".encode())
        if isinstance(val, tuple):
            fn, data = val
            ctype = mimetypes.guess_type(fn)[0] or "application/octet-stream"
            safe = fn.replace('"', "'").replace("\r", " ").replace("\n", " ")
            out.append(f'Content-Disposition: form-data; name="{name}"; '
                       f'filename="{safe}"\r\nContent-Type: {ctype}\r\n\r\n'
                       .encode())
            out.append(data)
        else:
            out.append(f'Content-Disposition: form-data; name="{name}"'
                       f"\r\n\r\n".encode())
            out.append(str(val).encode("utf-8"))
        out.append(b"\r\n")
    out.append(f"--{b}--\r\n".encode())
    return b"".join(out), f"multipart/form-data; boundary={b}"


def api(method, path, params=None, body=None, fields=None, company_id=None,
        _retry=True):
    """A call to the Procore REST API; the JSON answer."""
    from . import policy
    url = ENVS[env()][1] + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    policy.check("procore", url)
    headers = {"Authorization": f"Bearer {_access()}",
               "Accept": "application/json"}
    cid = company_id or company()[0]
    if cid:
        headers["Procore-Company-Id"] = str(cid)
    data = None
    if fields is not None:
        data, headers["Content-Type"] = _multipart(fields)
    elif body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method=method,
                                 headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            raw = r.read()
    except urllib.error.HTTPError as e:
        if e.code == 401 and _retry:
            t = _tokens()
            t["expires_at"] = 0                # renew once, then retry
            _save_tokens(t)
            return api(method, path, params, body, fields, company_id,
                       _retry=False)
        try:
            err = json.loads(e.read().decode("utf-8") or "{}")
        except Exception:                              # noqa: BLE001
            err = {}
        msg = err.get("message") or err.get("error") or ""
        if isinstance(err.get("errors"), dict):
            msg = "; ".join(f"{k} {', '.join(map(str, v)) if isinstance(v, list) else v}"
                            for k, v in err["errors"].items())
        if e.code == 403:
            msg = ("Procore says this account may not do that here. A "
                   "Procore company admin has to install the app in this "
                   "company, and your Procore permissions on the project "
                   "have to allow it" + (f" ({msg})" if msg else "") + ".")
        elif e.code == 404:
            msg = "Procore can't find that project or folder" + (
                f" ({msg})" if msg else "") + "."
        raise ProcoreError(f"Procore: {msg or e.reason} ({e.code})")
    except urllib.error.URLError as e:
        raise ProcoreError(f"Can't reach Procore ({e.reason}).")
    return json.loads(raw.decode("utf-8")) if raw.strip() else {}


def me():
    return api("GET", "/rest/v1.0/me")


def companies():
    return [{"id": c["id"], "name": c.get("name") or str(c["id"])}
            for c in api("GET", "/rest/v1.0/companies", company_id=0)
            if isinstance(c, dict) and c.get("id")]


def projects(company_id=None):
    cid = company_id or company()[0]
    if not cid:
        raise ProcoreError("Pick the Procore company first.")
    out = []
    page = 1
    while page < 50:
        got = api("GET", "/rest/v1.0/projects",
                  {"company_id": cid, "page": page, "per_page": 100},
                  company_id=cid)
        out += [{"id": p["id"], "name": p.get("name") or "",
                 "number": p.get("project_number") or ""}
                for p in got if isinstance(p, dict) and p.get("id")]
        if len(got) < 100:
            break
        page += 1
    return out


def rfi_managers(project_id):
    """[(id, name)] who may manage RFIs on the project."""
    got = api("GET", f"/rest/v1.0/projects/{int(project_id)}/rfis/"
                     "potential_rfi_managers")
    return [(p["id"], p.get("name") or p.get("login") or str(p["id"]))
            for p in got if isinstance(p, dict) and p.get("id")]


# ---------------------------------------------------------- what's sent
def rfi_fields(rec, manager_id, files=()):
    """The multipart fields of a new Procore RFI from a Project Center
    RFI record."""
    subj = str(rec.get("subject") or "").strip()
    q = str(rec.get("question") or "").strip()
    if not subj or not q:
        raise ProcoreError("The RFI needs a subject and a question.")
    if not manager_id:
        raise ProcoreError("Pick the RFI manager on the Procore project.")
    f = [("rfi[subject]", subj[:255]),
         ("rfi[rfi_manager_id]", int(manager_id)),
         ("rfi[question][body]", q)]
    if rec.get("_no"):
        f.append(("rfi[reference]", f"QuantiSheet {rec['_no']}"))
    if rec.get("due"):
        f.append(("rfi[due_date]", str(rec["due"])[:10]))
    if rec.get("drawing"):
        f.append(("rfi[drawing_number]", str(rec["drawing"])[:100]))
    for key, amount_key, field in (("schedule_impact", "schedule_days",
                                    "schedule_impact"),
                                   ("cost_impact", "cost_amount",
                                    "cost_impact")):
        st = IMPACT.get(str(rec.get(key) or ""))
        if st:
            f.append((f"rfi[{field}][status]", st))
            if st == "yes_known" and rec.get(amount_key) not in (None, ""):
                f.append((f"rfi[{field}][value]", rec[amount_key]))
    for path in files:
        f.append(("rfi[question][attachments][]", _file(path)))
    return f


def _file(path):
    size = os.path.getsize(path)
    if size > MAX_FILE:
        raise ProcoreError(f"{os.path.basename(path)} is over 100 MB.")
    with open(path, "rb") as fh:
        return (os.path.basename(path), fh.read())


def send_rfi(project_id, rec, manager_id, files=()):
    """A new RFI in the Procore project. Returns {id, number, link}."""
    got = api("POST", f"/rest/v1.0/projects/{int(project_id)}/rfis",
              fields=rfi_fields(rec, manager_id, files))
    return {"id": got.get("id"), "number": got.get("number") or
            got.get("full_number") or "",
            "link": f"{web_base()}/{int(project_id)}/project/rfi/show/"
                    f"{got.get('id')}" if got.get("id") else ""}


def web_base():
    return "https://app.procore.com" if env() == "production" else \
        "https://sandbox.procore.com"


def folder_id(project_id, name):
    """The id of the top-level Documents folder called `name`, made when
    it isn't there."""
    root = api("GET", "/rest/v1.0/folders", {"project_id": int(project_id)})
    for f in (root.get("folders") or []) if isinstance(root, dict) else []:
        if str(f.get("name") or "").strip().lower() == name.lower():
            return f["id"]
    made = api("POST", "/rest/v1.0/folders", {"project_id": int(project_id)},
               body={"folder": {"name": name}})
    return made.get("id")


def upload(project_id, path, folder):
    """Put a file into the project's Documents, in `folder`; a file of the
    same name gets a new name rather than replacing it."""
    if not os.path.isfile(path):
        raise ProcoreError(f"{path} isn't there.")
    parent = folder_id(project_id, folder)
    got = api("POST", "/rest/v1.0/files", {"project_id": int(project_id)},
              fields=[("file[parent_id]", parent),
                      ("file[name]", os.path.basename(path)),
                      ("file[unique_name]", "true"),
                      ("file[data]", _file(path))])
    return {"id": got.get("id"), "name": got.get("name") or
            os.path.basename(path), "folder": folder}


def send_document(project_id, path, kind):
    """A pay application ("payapp") or bid ("bid") PDF into Documents."""
    return upload(project_id, path, FOLDERS[kind])


def project_link(store):
    """(Procore project id, name) this QuantiSheet project sends to."""
    pid = store.setting("procore_project_id")
    return (int(pid) if str(pid or "").isdigit() else None,
            store.setting("procore_project_name") or "")


def set_project_link(store, pid, name=""):
    store.set_setting("procore_project_id", int(pid))
    store.set_setting("procore_project_name", str(name or "")[:120])
