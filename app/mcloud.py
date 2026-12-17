"""Model Cloud link (Dec 12, Jon: "build all" - send RFIs and submittals
into a GC's Model Cloud, like the GC Portal link): send an RFI, a
submittal package, a pay application or a bid into an Model Cloud
(Model Cloud) project.

How it signs in: Model Cloud Platform Services (APS) three-legged OAuth with
PKCE, for a "Desktop, Mobile, Single-Page App" APS app - only its Client
ID is needed, no secret. (A "Traditional Web App" works too, with its
Client Secret.) The app's Callback URL must be CALLBACK. Sign In opens
the Model Cloud's page in the browser; after the person signs in, Model Cloud sends
the browser to CALLBACK, which QuantiSheet answers on this computer and
takes the code from. If that page can't be reached (another program on
the port), the person pastes the address the browser shows. Tokens are
kept encrypted on this computer (secretstore) and renewed by QuantiSheet.
Nothing goes through any server of ours.

What it needs: the Model Cloud developer app (extnames.MODEL_CLOUD_DEV_SITE),
and the app added to the Model Cloud account of the project you send to - an
account admin does that once (Account Admin > Custom Integrations). A sub
sending into a GC's Model Cloud needs the GC to add it; Model Cloud gives
no other way in. The person must be a member of the project, and for RFIs
must have an RFI role that may create RFIs (Model Cloud's own rule).

What it sends:
* an RFI: a new RFI in the project (title, question, due date, cost and
  schedule impact, priority, the drawing as its location, our number as
  its reference). Its PDF and files go into the project's Files, in
  "QuantiSheet RFIs", and the RFI's question names them. The RFI is
  submitted to the project's RFI manager; where the project's workflow
  lets this account only make drafts, it is left as a draft and the
  message says so.
* a submittal package, pay application or bid: the PDF into the project's
  Files, in "Submittals", "Pay Applications" or "Bids". (Model Cloud's
  own submittal items are set up by the GC's submittal manager from a spec
  section; the package PDF is what they take from a subcontractor.)

Pure Python (urllib), no Qt; tests replace _open (calls that carry a credential never
follow a redirect) and urlopen (the file storage upload).
"""
import base64
import hashlib
import http.server
import json
import os
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from . import extnames, settings

BASE = extnames.MODEL_CLOUD_API
AUTH = BASE + "/authentication/v2"
PORT = 8642
CALLBACK = f"http://localhost:{PORT}/aps/callback"
SCOPES = "data:read data:write data:create account:read"
S_TOKENS = "mcloud_tokens"             # secretstore: JSON access/refresh
S_SECRET = "mcloud_client_secret"      # secretstore (web apps only)
FOLDERS = {"rfi": "QuantiSheet RFIs", "submittal": "Submittals",
           "payapp": "Pay Applications", "bid": "Bids"}
MAX_FILE = 100 * 1024 * 1024
IMPACT = {"Yes": "Yes", "Yes, unknown": "Unknown", "No": "No", "None": "No",
          "No impact": "No", "Undetermined": "Unknown", "TBD": "Unknown",
          "Unknown": "Unknown"}
PRIORITY = {"High": "High", "Urgent": "High", "Normal": "Normal",
            "Medium": "Normal", "Low": "Low"}
JSONAPI = "application/vnd.api+json"


class ModelCloudError(RuntimeError):
    pass


# ---------------------------------------------------------- settings
def client_id():
    return (settings.get("mcloud_client_id") or "").strip()


def _secret():
    from . import secretstore
    return (secretstore.get_secret(S_SECRET) or "").strip()


def configure(cid, secret=""):
    """Keep the APS app's Client ID (settings) and, for a web app, its
    Secret (encrypted)."""
    from . import secretstore
    cid, secret = (cid or "").strip(), (secret or "").strip()
    if not cid:
        raise ModelCloudError("Enter the Model Cloud (APS) app's Client ID.")
    if cid != client_id():
        _save_tokens(None)                 # another app: sign in again
    settings.set("mcloud_client_id", cid)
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


def hub():
    """(id, name) of the Model Cloud account picked, or (None, "")."""
    return (settings.get("mcloud_hub_id") or None,
            settings.get("mcloud_hub_name") or "")


def set_hub(hid, name=""):
    settings.set("mcloud_hub_id", str(hid))
    settings.set("mcloud_hub_name", str(name or "")[:120])


def sign_out():
    _save_tokens(None)
    settings.set("mcloud_hub_id", None)
    settings.set("mcloud_hub_name", "")


# ---------------------------------------------------------- http
class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """urllib keeps the Authorization header when it follows a redirect,
    even to another host: a call that carries the Model Cloud token or the
    app's secret never follows one (it fails with the 3xx instead)."""
    def redirect_request(self, *a, **kw):
        return None


def _open(req, timeout):
    """Send a request that carries a credential (tests replace this)."""
    return urllib.request.build_opener(_NoRedirect).open(req,
                                                         timeout=timeout)


def _modelcloud_url(url):
    """Only the Model Cloud's own API host gets the token: a "next page" link or
    any other address from an answer is refused when it points elsewhere."""
    u = urllib.parse.urlsplit(url)
    if u.scheme != "https" or (u.hostname or "").lower() != \
            urllib.parse.urlsplit(BASE).hostname or u.port not in \
            (None, 443) or u.username or u.password:
        raise ModelCloudError("Model Cloud sent an address that isn't its own "
                       "(" + (u.hostname or url)[:80] + "); nothing was "
                       "sent there.")
    return url


# ---------------------------------------------------------- sign in
_PENDING = {}


def authorize_url():
    """The Model Cloud sign-in page, with a fresh PKCE pair and state."""
    if not client_id():
        raise ModelCloudError("Set up the Model Cloud app first (its Client ID).")
    verifier = secrets.token_urlsafe(64)[:96]
    challenge = base64.urlsafe_b64encode(hashlib.sha256(
        verifier.encode()).digest()).decode().rstrip("=")
    state = secrets.token_urlsafe(16)
    _PENDING.clear()
    _PENDING.update(verifier=verifier, state=state)
    q = urllib.parse.urlencode({
        "response_type": "code", "client_id": client_id(),
        "redirect_uri": CALLBACK, "scope": SCOPES, "state": state,
        "code_challenge": challenge, "code_challenge_method": "S256"})
    return f"{AUTH}/authorize?{q}"


def _token_call(fields):
    from . import policy
    url = AUTH + "/token"
    policy.check("mcloud", url)
    headers = {"Content-Type": "application/x-www-form-urlencoded",
               "Accept": "application/json"}
    secret = _secret()
    fields = dict(fields)
    if secret:
        raw = f"{client_id()}:{secret}".encode()
        headers["Authorization"] = "Basic " + base64.b64encode(raw).decode()
    else:
        fields["client_id"] = client_id()
    req = urllib.request.Request(url, method="POST", headers=headers,
                                 data=urllib.parse.urlencode(fields).encode())
    try:
        with _open(req, timeout=60) as r:
            t = json.loads(r.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        if e.code in (400, 401):
            raise ModelCloudError("Model Cloud didn't accept that. Sign in again (a "
                           "sign-in works once, for a few minutes), and "
                           "check the app's Client ID and that its Callback "
                           f"URL is {CALLBACK}.")
        raise ModelCloudError(f"Model Cloud sign-in failed ({e.code}).")
    except urllib.error.URLError as e:
        raise ModelCloudError(f"Can't reach Model Cloud ({e.reason}).")
    if not t.get("access_token"):
        raise ModelCloudError("Model Cloud sent no access token.")
    t["expires_at"] = time.time() + int(t.get("expires_in") or 3600) - 120
    old = _tokens()
    _save_tokens({"access_token": t["access_token"],
                  "refresh_token": t.get("refresh_token") or
                  old.get("refresh_token"),
                  "expires_at": t["expires_at"]})
    return t


def finish_sign_in(code_or_url, state=None):
    """Trade the code (or the whole callback address) for tokens."""
    code = str(code_or_url or "").strip()
    if "code=" in code:
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(code).query)
        code = q.get("code", [""])[0]
        state = state or q.get("state", [None])[0]
    if not code:
        raise ModelCloudError("Paste the address the browser shows after you "
                       "signed in to Model Cloud.")
    if state is not None and _PENDING.get("state") and \
            state != _PENDING["state"]:
        raise ModelCloudError("That sign-in isn't the one QuantiSheet started: "
                       "sign in again.")
    fields = {"grant_type": "authorization_code", "code": code,
              "redirect_uri": CALLBACK}
    if _PENDING.get("verifier"):
        fields["code_verifier"] = _PENDING["verifier"]
    _token_call(fields)
    _PENDING.clear()
    return True


class _Catch(http.server.BaseHTTPRequestHandler):
    got = None

    def do_GET(self):                                     # noqa: N802
        u = urllib.parse.urlsplit(self.path)
        if u.path != "/aps/callback":
            self.send_response(404)
            self.end_headers()
            return
        q = urllib.parse.parse_qs(u.query)
        type(self).got = {"code": q.get("code", [""])[0],
                          "state": q.get("state", [None])[0],
                          "error": q.get("error_description",
                                         q.get("error", [""]))[0]}
        ok = bool(type(self).got["code"])
        body = ("<html><body style='font:16px system-ui;margin:3em'>"
                "<h2>QuantiSheet</h2><p>" +
                ("Signed in to Model Cloud. You can close this tab and go back "
                 "to QuantiSheet." if ok else
                 "Model Cloud didn't sign you in. Go back to QuantiSheet and "
                 "try again.") + "</p></body></html>").encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def wait_for_callback(timeout=300, ready=None):
    """Answer CALLBACK on this computer (localhost only) until Model Cloud
    sends the browser there; then finish the sign-in. False when the port
    is taken or the time runs out (the person pastes the address)."""
    try:
        srv = http.server.HTTPServer(("127.0.0.1", PORT), _Catch)
    except OSError:
        return False
    _Catch.got = None
    srv.timeout = 0.5
    end = time.time() + timeout
    try:
        if ready:
            ready()
        while _Catch.got is None and time.time() < end:
            srv.handle_request()
    finally:
        srv.server_close()
    got = _Catch.got
    if not got:
        return False
    if not got["code"]:
        raise ModelCloudError("Model Cloud didn't sign you in" + (
            f": {got['error']}" if got["error"] else "") + ".")
    return finish_sign_in(got["code"], got["state"])


def wait_in_background(done, timeout=300):
    """wait_for_callback on a thread; done(result or ModelCloudError)."""
    def run():
        try:
            done(wait_for_callback(timeout))
        except ModelCloudError as e:
            done(e)
    t = threading.Thread(target=run, daemon=True)
    t.start()
    return t


def _access():
    t = _tokens()
    if not t.get("refresh_token"):
        raise ModelCloudError("Sign in to Model Cloud first (Project > Model Cloud "
                       "Link).")
    if t.get("access_token") and float(t.get("expires_at") or 0) > \
            time.time():
        return t["access_token"]
    return _token_call({"grant_type": "refresh_token",
                        "refresh_token": t["refresh_token"],
                        "scope": SCOPES})["access_token"]


# ---------------------------------------------------------- API
def api(method, path, params=None, body=None, ctype="application/json",
        _retry=True):
    """A call to Model Cloud Platform Services; the JSON answer."""
    from . import policy
    url = _modelcloud_url(path if "://" in path else BASE + path)
    if params:
        url += "?" + urllib.parse.urlencode(params)
    policy.check("mcloud", url)
    headers = {"Authorization": f"Bearer {_access()}",
               "Accept": "application/json" if ctype != JSONAPI else JSONAPI}
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = ctype
    req = urllib.request.Request(url, data=data, method=method,
                                 headers=headers)
    try:
        with _open(req, timeout=120) as r:
            raw = r.read()
    except urllib.error.HTTPError as e:
        if e.code == 401 and _retry:
            t = _tokens()
            t["expires_at"] = 0                # renew once, then retry
            _save_tokens(t)
            return api(method, path, params, body, ctype, _retry=False)
        try:
            err = json.loads(e.read().decode("utf-8") or "{}")
        except Exception:                              # noqa: BLE001
            err = {}
        msg = ""
        if isinstance(err, dict):
            msg = err.get("detail") or err.get("message") or \
                err.get("developerMessage") or err.get("title") or ""
            if not msg and isinstance(err.get("errors"), list) and \
                    err["errors"]:
                e0 = err["errors"][0]
                msg = (e0.get("detail") or e0.get("title") or "") if \
                    isinstance(e0, dict) else str(e0)
        if e.code == 403:
            msg = ("Model Cloud says this account may not do that here. An "
                   "account admin has to add the app (Account Admin > "
                   "Custom Integrations), and your role on the project has "
                   "to allow it" + (f" ({msg})" if msg else "") + ".")
        elif e.code == 404:
            msg = "Model Cloud can't find that project or folder" + (
                f" ({msg})" if msg else "") + "."
        err_ = ModelCloudError(f"Model Cloud: {msg or e.reason} ({e.code})")
        err_.code = e.code
        raise err_
    except urllib.error.URLError as e:
        raise ModelCloudError(f"Can't reach Model Cloud ({e.reason}).")
    return json.loads(raw.decode("utf-8")) if raw.strip() else {}


def _data(got):
    d = got.get("data") if isinstance(got, dict) else None
    return d if isinstance(d, list) else []


def hubs():
    """The Model Cloud (and BIM 360) accounts this sign-in sees."""
    return [{"id": h["id"], "name": (h.get("attributes") or {}).get("name")
             or h["id"]} for h in _data(api("GET", "/project/v1/hubs"))
            if isinstance(h, dict) and h.get("id")]


def projects(hub_id=None):
    hid = hub_id or hub()[0]
    if not hid:
        raise ModelCloudError("Pick the Model Cloud account first.")
    out, url = [], f"/project/v1/hubs/{urllib.parse.quote(hid)}/projects"
    params = {"page[limit]": 200}
    for _page in range(50):
        got = api("GET", url, params)
        for p in _data(got):
            a = p.get("attributes") or {}
            out.append({"id": p["id"], "name": a.get("name") or p["id"]})
        nxt = ((got.get("links") or {}).get("next") or {}).get("href") \
            if isinstance(got, dict) else None
        if not nxt:
            break
        url, params = nxt, None
    return out


def _bare(project_id):
    """Model Cloud's construction APIs take the id without "b."."""
    p = str(project_id)
    return p[2:] if p.startswith("b.") else p


def _dm(project_id):
    """The Data Management APIs take it with "b."."""
    p = str(project_id)
    return p if p.startswith("b.") else "b." + p


# ---------------------------------------------------------- files
def _project_files(project_id, hub_id=None):
    hid = hub_id or hub()[0]
    got = api("GET", f"/project/v1/hubs/{urllib.parse.quote(hid)}/projects/"
                     f"{_dm(project_id)}/topFolders")
    tops = _data(got)
    for f in tops:
        a = f.get("attributes") or {}
        if (a.get("name") or a.get("displayName") or "") == "Project Files":
            return f["id"]
    if tops:
        return tops[0]["id"]
    raise ModelCloudError("That project has no Files folder this account can see.")


def folder_id(project_id, name, hub_id=None):
    """The id of Project Files > `name`, made when it isn't there."""
    pid = _dm(project_id)
    parent = _project_files(pid, hub_id)
    got = api("GET", f"/data/v1/projects/{pid}/folders/"
                     f"{urllib.parse.quote(parent)}/contents",
              {"filter[type]": "folders"})
    for f in _data(got):
        a = f.get("attributes") or {}
        if str(a.get("name") or a.get("displayName") or "").strip().lower() \
                == name.lower():
            return f["id"]
    made = api("POST", f"/data/v1/projects/{pid}/folders", body={
        "jsonapi": {"version": "1.0"},
        "data": {"type": "folders", "attributes": {
            "name": name, "extension": {
                "type": extnames.MODEL_CLOUD_TYPES["folders"],
                "version": "1.0"}},
            "relationships": {"parent": {"data": {
                "type": "folders", "id": parent}}}}}, ctype=JSONAPI)
    return (made.get("data") or {}).get("id")


def _put_s3(url, data):
    from . import policy
    policy.check("mcloud", url)
    req = urllib.request.Request(url, data=data, method="PUT", headers={
        "Content-Type": "application/octet-stream"})
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            r.read()
    except urllib.error.HTTPError as e:
        raise ModelCloudError(f"The upload to Model Cloud failed ({e.code}).")
    except urllib.error.URLError as e:
        raise ModelCloudError(f"Can't reach the Model Cloud's file storage ({e.reason}).")


def upload(project_id, path, folder_name, hub_id=None):
    """Put a file into the project's Files, in Project Files >
    folder_name. A file of the same name there gets " (2)" and so on
    rather than replacing it. Returns {"id", "name", "folder"}."""
    if not os.path.isfile(path):
        raise ModelCloudError(f"{path} isn't there.")
    if os.path.getsize(path) > MAX_FILE:
        raise ModelCloudError(f"{os.path.basename(path)} is over 100 MB.")
    pid = _dm(project_id)
    fid = folder_id(pid, folder_name, hub_id)
    with open(path, "rb") as fh:
        data = fh.read()
    stem, ext = os.path.splitext(os.path.basename(path))
    for n in range(1, 20):
        name = f"{stem}{'' if n == 1 else f' ({n})'}{ext}"
        st = api("POST", f"/data/v1/projects/{pid}/storage", body={
            "jsonapi": {"version": "1.0"},
            "data": {"type": "objects", "attributes": {"name": name},
                     "relationships": {"target": {"data": {
                         "type": "folders", "id": fid}}}}}, ctype=JSONAPI)
        sid = (st.get("data") or {}).get("id") or ""
        if ":os.object:" not in sid or "/" not in sid:
            raise ModelCloudError("Model Cloud gave no place to put the file.")
        bucket, obj = sid.split(":os.object:", 1)[1].split("/", 1)
        q = f"/oss/v2/buckets/{urllib.parse.quote(bucket)}/objects/" \
            f"{urllib.parse.quote(obj, safe='')}/signeds3upload"
        signed = api("GET", q)
        urls = signed.get("urls") or []
        if not urls:
            raise ModelCloudError("Model Cloud gave no upload address.")
        _put_s3(urls[0], data)
        api("POST", q, body={"uploadKey": signed.get("uploadKey")})
        try:
            got = api("POST", f"/data/v1/projects/{pid}/items", body={
                "jsonapi": {"version": "1.0"},
                "data": {"type": "items", "attributes": {
                    "displayName": name, "extension": {
                        "type": extnames.MODEL_CLOUD_TYPES["items"],
                        "version": "1.0"}},
                    "relationships": {
                        "tip": {"data": {"type": "versions", "id": "1"}},
                        "parent": {"data": {"type": "folders",
                                            "id": fid}}}},
                "included": [{"type": "versions", "id": "1", "attributes": {
                    "name": name, "extension": {
                        "type": extnames.MODEL_CLOUD_TYPES["versions"],
                        "version": "1.0"}},
                    "relationships": {"storage": {"data": {
                        "type": "objects", "id": sid}}}}]}, ctype=JSONAPI)
        except ModelCloudError as e:
            if getattr(e, "code", None) == 409:          # that name is taken
                continue
            raise
        return {"id": (got.get("data") or {}).get("id"), "name": name,
                "folder": folder_name}
    raise ModelCloudError("Too many files of that name in the folder.")


def send_document(project_id, path, kind, hub_id=None):
    """A submittal package ("submittal"), pay application ("payapp") or
    bid ("bid") PDF into the project's Files."""
    return upload(project_id, path, FOLDERS[kind], hub_id)


# ---------------------------------------------------------- RFIs
def _rfi_base(project_id):
    return f"/construction/rfis/v3/projects/{_bare(project_id)}"


def rfi_type(project_id):
    """The project's RFI type to use (the first active one), or None."""
    try:
        got = api("GET", _rfi_base(project_id) + "/rfi-types")
    except ModelCloudError:
        return None
    rows = got.get("results") if isinstance(got, dict) else got
    for t in rows or []:
        if isinstance(t, dict) and t.get("id") and \
                t.get("isActive", True) is not False:
            return t["id"]
    return None


def rfi_body(rec, files=(), status="submitted", type_id=None):
    """The new Model Cloud RFI from a Project Center RFI record."""
    title = str(rec.get("subject") or "").strip()
    q = str(rec.get("question") or "").strip()
    if not title or not q:
        raise ModelCloudError("The RFI needs a subject and a question.")
    if files:
        q += ("\n\nAttached in Files > Project Files > " + FOLDERS["rfi"] +
              ": " + ", ".join(files) + ".")
    b = {"title": title[:255], "question": q, "status": status,
         "location": {"description": str(rec.get("drawing") or rec.get(
             "location") or "See question")[:255]}}
    if rec.get("_no"):
        b["reference"] = str(rec["_no"])[:20]
    if rec.get("due"):
        b["dueDate"] = str(rec["due"])[:10] + "T00:00:00.000Z"
    for key, field in (("cost_impact", "costImpact"),
                       ("schedule_impact", "scheduleImpact")):
        v = IMPACT.get(str(rec.get(key) or ""))
        if v:
            b[field] = v
    p = PRIORITY.get(str(rec.get("priority") or ""))
    if p:
        b["priority"] = p
    if type_id:
        b["rfiTypeId"] = type_id
    return b


def send_rfi(project_id, rec, files=(), hub_id=None):
    """A new RFI in the Model Cloud project, its PDF and files in the
    project's Files. Returns {id, number, link, status, files}."""
    names = [upload(project_id, f, FOLDERS["rfi"], hub_id)["name"]
             for f in files]
    tid = rfi_type(project_id)
    url = _rfi_base(project_id) + "/rfis"
    try:
        got = api("POST", url, body=rfi_body(rec, names, "submitted", tid))
    except ModelCloudError as e:
        # a workflow that lets this account only make drafts
        if getattr(e, "code", None) not in (400, 403, 409, 422):
            raise
        got = api("POST", url, body=rfi_body(rec, names, "draft", tid))
    rid = got.get("id")
    return {"id": rid, "number": got.get("customIdentifier") or
            got.get("displayId") or "", "status": got.get("status") or "",
            "files": names,
            "link": f"{extnames.MODEL_CLOUD_RFI_LINK}"
                    f"{_bare(project_id)}?preview={rid}" if rid else ""}


# ---------------------------------------------------------- link
def project_link(store):
    """(Model Cloud project id, name) this QuantiSheet project sends
    to."""
    return (store.setting("mcloud_project_id") or None,
            store.setting("mcloud_project_name") or "")


def set_project_link(store, pid, name=""):
    store.set_setting("mcloud_project_id", str(pid))
    store.set_setting("mcloud_project_name", str(name or "")[:120])
