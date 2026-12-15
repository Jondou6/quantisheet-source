"""Open from and save to OneDrive, SharePoint and Google Drive (Dec 10,
2026: the competitor review's "open and save straight to OneDrive,
SharePoint, Google Drive"). The Qt side is clouddrive_ui.py; nothing here
imports Qt, so it is tested with stand-in services
(tests/test_clouddrive.py).

Same rules as Dropbox (dropbox_sync.py), whose PKCE helpers and HTTP
layer this uses:

  * The company registers its own free app with Microsoft or Google and
    pastes its ID into File > Copies & Cloud > Cloud Drive Settings (or
    IT sets it for everyone). QuantiSheet ships no key of its own, so no
    account or payment is needed on QuantiSheet's side.
  * Sign-in is OAuth 2 with PKCE in the user's browser, coming back to a
    one-shot listener on this computer only. Microsoft needs no secret.
    Google gives desktop apps a "client secret" that Google itself says
    is not confidential; it is kept with the sign-in.
  * Network use only when the user runs a command. IT can turn it off
    (policy DisableCloudDrives, or OfflineMode).
  * A file opened from the cloud is downloaded to a working copy under
    <settings.DIR>/Cloud/. A sidecar remembers where it came from and
    which version, so Save Back never silently overwrites a version
    someone else saved meanwhile (Conflict).
  * Never logged and never in a URL: tokens, codes, file contents.

Microsoft (OneDrive, OneDrive for Business and SharePoint libraries) is
Microsoft Graph v1.0; uploads always go through an upload session, which
takes any size and honours If-Match. Google Drive is the Drive API v3
with resumable uploads; Google has no If-Match for files, so the version
is checked just before the upload.
"""
import hashlib
import http.server
import json
import logging
import os
import re
import secrets
import threading
import time
import urllib.parse

from . import dropbox_sync as dbx
from . import settings

log = logging.getLogger(__name__)

WORK_DIR = "Cloud"
LINKS_DIR = ".links"
TIMEOUT = 120
READ = 1024 * 1024
MS_CHUNK = 327680 * 16                   # 5 MiB, a multiple of 320 KiB
REDIRECT_PORT = 53918
_lock = threading.RLock()


class CloudError(RuntimeError):
    """str(e) is a plain message for the user."""


class NotSignedIn(CloudError):
    pass


class NotFound(CloudError):
    pass


class Cancelled(CloudError):
    pass


class LocalChanges(CloudError):
    """The working copy has changes not yet saved back."""


class Conflict(CloudError):
    """The cloud file is not the version we opened, or a new file's name
    is taken. `remote` is the cloud item when known."""

    def __init__(self, msg, remote=None):
        super().__init__(msg)
        self.remote = remote


PROVIDERS = {
    "microsoft": {
        "title": "OneDrive or SharePoint", "short": "OneDrive",
        "id_setting": "onedrive_client_id", "id_policy": "OneDriveClientId",
        "id_name": "Application (client) ID",
        "register": "https://entra.microsoft.com/#view/Microsoft_AAD_"
                    "RegisteredApps/ApplicationsListBlade",
        "scopes": ("offline_access", "User.Read", "Files.ReadWrite.All",
                   "Sites.Read.All"),
        "hosts": ["login.microsoftonline.com", "graph.microsoft.com",
                  "*.sharepoint.com", "*.1drv.com",
                  "*.files.1drv.com"],
        "redirect_host": "localhost",
    },
    "google": {
        "title": "Google Drive", "short": "Google Drive",
        "id_setting": "gdrive_client_id", "id_policy": "GoogleDriveClientId",
        "id_name": "Client ID",
        "register": "https://console.cloud.google.com/apis/credentials",
        "scopes": ("https://www.googleapis.com/auth/drive",),
        "hosts": ["accounts.google.com", "oauth2.googleapis.com",
                  "www.googleapis.com"],
        "redirect_host": "127.0.0.1",
    },
}
MS_AUTH = "https://login.microsoftonline.com/{tenant}/oauth2/v2.0/"
GRAPH = "https://graph.microsoft.com/v1.0"
G_AUTH = "https://accounts.google.com/o/oauth2/v2/auth"
G_TOKEN = "https://oauth2.googleapis.com/token"
G_API = "https://www.googleapis.com/drive/v3"
G_UP = "https://www.googleapis.com/upload/drive/v3"
G_FOLDER = "application/vnd.google-apps.folder"


# ---- policy and settings ---------------------------------------------------
def allowed():
    from . import policy
    return policy.allowed("clouddrives")


def check_allowed(url=""):
    from . import policy
    policy.check("clouddrives", url)


def client_id(provider):
    from . import policy
    p = PROVIDERS[provider]
    return str(policy.get(p["id_policy"]) or settings.get(p["id_setting"])
               or "").strip()


def set_client_id(provider, value):
    settings.set(PROVIDERS[provider]["id_setting"], (value or "").strip())


def tenant():
    """Microsoft: "common" (any account), or the company's tenant ID or
    domain for a single-tenant app."""
    t = str(settings.get("onedrive_tenant") or "common").strip()
    return t if re.fullmatch(r"[A-Za-z0-9.\-]{1,80}", t) else "common"


def google_secret():
    return str(settings.get("gdrive_client_secret") or "").strip()


def redirect_port():
    try:
        p = int(settings.get("cloud_redirect_port") or REDIRECT_PORT)
    except (TypeError, ValueError):
        p = REDIRECT_PORT
    return p if 1024 <= p <= 65535 else REDIRECT_PORT


def redirect_uri(provider, port=None):
    host = PROVIDERS[provider]["redirect_host"]
    return f"http://{host}:{redirect_port() if port is None else port}"


def authorize_url(provider, challenge, state, redirect):
    p = PROVIDERS[provider]
    q = {"client_id": client_id(provider), "response_type": "code",
         "redirect_uri": redirect, "scope": " ".join(p["scopes"]),
         "state": state, "code_challenge": challenge,
         "code_challenge_method": "S256"}
    if provider == "microsoft":
        base = MS_AUTH.format(tenant=tenant()) + "authorize"
        q["response_mode"] = "query"
        q["prompt"] = "select_account"
    else:
        base = G_AUTH
        q["access_type"] = "offline"
        q["prompt"] = "consent"          # so a refresh token comes back
    return base + "?" + urllib.parse.urlencode(
        q, quote_via=urllib.parse.quote)


# ---- the stored sign-in --------------------------------------------------------
def _token_path(provider):
    from . import secretstore
    ext = "dpapi" if secretstore.available() else "json"
    return os.path.join(settings.DIR, f"cloud-{provider}-token.{ext}")


def load_tokens(provider):
    from . import secretstore
    try:
        with open(_token_path(provider), "rb") as f:
            raw = f.read()
        if secretstore.available():
            raw = secretstore.unprotect(raw)
        data = json.loads(raw.decode("utf-8"))
    except OSError:
        return {}
    except Exception:                                     # noqa: BLE001
        log.warning("the stored %s sign-in can't be read; sign in again",
                    provider)
        return {}
    return data if isinstance(data, dict) else {}


def save_tokens(provider, data):
    from . import secretstore
    keep = {k: data.get(k) for k in ("refresh_token", "client_id", "name",
                                     "email") if data.get(k)}
    raw = json.dumps(keep).encode("utf-8")
    p = _token_path(provider)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    if secretstore.available():
        raw = secretstore.protect(raw, "The cloud drive sign-in")
    try:
        os.remove(tmp)
    except OSError:
        pass
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(raw)
    os.replace(tmp, p)


def clear_tokens(provider):
    for ext in ("dpapi", "json"):
        try:
            os.remove(os.path.join(settings.DIR,
                                   f"cloud-{provider}-token.{ext}"))
        except OSError:
            pass


def signed_in(provider):
    t = load_tokens(provider)
    return bool(t.get("refresh_token")) and \
        t.get("client_id") == client_id(provider)


# ---- working copies ----------------------------------------------------------
def _safe(name):
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name or "file").strip(" .")
    return name[:150] or "file"


def work_root():
    return os.path.join(settings.DIR, WORK_DIR)


def local_path_for(provider, item):
    """Where the working copy of a cloud item lives: one folder per item,
    so two files with the same name never collide."""
    key = hashlib.sha256(json.dumps(item["ref"], sort_keys=True)
                         .encode()).hexdigest()[:16]
    return os.path.join(work_root(), provider, key, _safe(item["name"]))


def _sidecar(local):
    key = hashlib.sha256(os.path.normcase(os.path.abspath(local))
                         .encode("utf-8")).hexdigest()[:32]
    return os.path.join(work_root(), LINKS_DIR, key + ".json")


def read_link(local):
    """{provider, ref, parent, name, rev, size, mtime} or None."""
    if not local:
        return None
    try:
        with open(_sidecar(local), encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return None
    return d if isinstance(d, dict) and d.get("provider") in PROVIDERS \
        else None


def write_link(local, provider, item):
    st = os.stat(local)
    d = {"provider": provider, "ref": item["ref"],
         "parent": item.get("parent"), "name": item["name"],
         "rev": item.get("rev") or "", "size": st.st_size,
         "mtime": st.st_mtime, "where": item.get("where") or ""}
    p = _sidecar(local)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f)
    os.replace(tmp, p)
    return d


def forget_link(local):
    try:
        os.remove(_sidecar(local))
    except OSError:
        pass


def changed_locally(local, link=None):
    link = link or read_link(local)
    if not link:
        return False
    try:
        st = os.stat(local)
    except OSError:
        return False
    return st.st_size != link.get("size") or \
        abs(st.st_mtime - float(link.get("mtime") or 0)) > 1


# ---- one signed-in account ----------------------------------------------------
class Client:
    """Shared plumbing: tokens, refresh, authorised requests. `send` is
    the test's stand-in for the network (method, url, headers, data,
    timeout) -> dbx.Response."""

    provider = ""
    token_url = ""

    def __init__(self, tokens=None, send=None, persist=True, cid=None):
        self.cid = client_id(self.provider) if cid is None else cid
        self.tokens = dict(load_tokens(self.provider) if tokens is None
                           else tokens)
        if self.tokens.get("client_id") not in (None, self.cid):
            self.tokens = {}
        self._send = send
        self.persist = persist
        self._access = None
        self._expires = 0.0
        self.title = PROVIDERS[self.provider]["short"]

    # -- plumbing
    def _t(self, method, url, headers=None, data=None, timeout=TIMEOUT):
        check_allowed(url)
        try:
            return (self._send or dbx.transport)(method, url, headers or {},
                                                 data, timeout)
        except dbx.NetworkError:
            raise CloudError(f"Can't reach {self.title}. Check the "
                             "internet connection (or ask IT whether it is "
                             "blocked) and try again.") from None

    def _extra(self):
        return {}

    def _form(self, fields):
        fields = dict(fields, client_id=self.cid, **self._extra())
        r = self._t("POST", self.token_url, {
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json"},
            urllib.parse.urlencode(fields).encode("ascii"))
        try:
            data = r.json() or {}
        finally:
            r.close()
        log.info("%s token (%s) -> %s", self.provider,
                 fields.get("grant_type"), r.status)
        return r.status, data if isinstance(data, dict) else {}

    def exchange_code(self, code, verifier, redirect):
        if not self.cid:
            raise CloudError(f"Set the {self.title} "
                             f"{PROVIDERS[self.provider]['id_name']} first.")
        status, data = self._form({
            "grant_type": "authorization_code", "code": (code or "").strip(),
            "code_verifier": verifier, "redirect_uri": redirect})
        if status != 200 or not data.get("access_token"):
            err = str(data.get("error") or "")
            if err == "invalid_grant":
                raise CloudError("That sign-in didn't work (it may have "
                                 "expired). Try signing in again.")
            if err in ("invalid_client", "unauthorized_client"):
                raise CloudError(
                    f"{self.title} doesn't accept the "
                    f"{PROVIDERS[self.provider]['id_name']}. Check it in "
                    "Cloud Drive Settings, and that the app is registered "
                    "as a desktop app (see Set-Up Steps).")
            raise CloudError(f"{self.title} refused the sign-in "
                             f"({status} {err}).".replace(" )", ")"))
        self._take(data)
        if not self.tokens.get("refresh_token"):
            raise CloudError(f"{self.title} didn't give offline access. "
                             "Try signing in again.")
        self.tokens["client_id"] = self.cid
        try:
            who = self.account()
            self.tokens.update(name=who.get("name") or "",
                               email=who.get("email") or "")
        except CloudError:
            pass
        self._save()

    def _take(self, data):
        self._access = data["access_token"]
        self._expires = time.time() + float(data.get("expires_in") or 3600)
        if data.get("refresh_token"):       # Microsoft rotates it
            self.tokens["refresh_token"] = data["refresh_token"]

    def _save(self):
        if self.persist:
            save_tokens(self.provider, self.tokens)

    def refresh(self):
        with _lock:
            rt = self.tokens.get("refresh_token")
            if not rt or not self.cid:
                raise NotSignedIn(f"Sign in to {self.title} first (File > "
                                  "Copies & Cloud > Cloud Drive Settings).")
            status, data = self._form({"grant_type": "refresh_token",
                                       "refresh_token": rt})
            if status == 200 and data.get("access_token"):
                had = self.tokens.get("refresh_token")
                self._take(data)
                if self.tokens.get("refresh_token") != had:
                    self._save()
                return
            if status in (400, 401):
                self.tokens, self._access = {}, None
                if self.persist:
                    clear_tokens(self.provider)
                raise NotSignedIn(f"{self.title} signed you out (the "
                                  "sign-in was revoked or expired). Sign "
                                  "in again.")
            raise CloudError(f"{self.title} did not answer the sign-in "
                             f"({status}). Try again.")

    def _token(self):
        with _lock:
            if not self._access or time.time() > self._expires - 60:
                self.refresh()
            return self._access

    def sign_out(self):
        self.tokens, self._access = {}, None
        if self.persist:
            clear_tokens(self.provider)

    def _authed(self, method, url, headers=None, data=None, name=""):
        check_allowed(url)
        for attempt in (0, 1):
            h = dict(headers or {})
            h["Authorization"] = "Bearer " + self._token()
            r = self._t(method, url, h, data)
            log.info("%s %s -> %s", self.provider, name or method, r.status)
            if r.status == 401 and attempt == 0:
                r.close()
                with _lock:
                    self._access = None
                continue
            return r
        raise NotSignedIn(f"Sign in to {self.title} again.")

    def _fail(self, r, what):
        """Raise the right error for a failed answer."""
        try:
            raw = r.read(65536).decode("utf-8", "replace")
        finally:
            r.close()
        code = ""
        try:
            err = (json.loads(raw) or {}).get("error")
            if isinstance(err, dict):
                code = str(err.get("code") or err.get("status") or "")
                if not code and err.get("errors"):
                    code = str(err["errors"][0].get("reason") or "")
        except (ValueError, AttributeError, IndexError, TypeError):
            pass
        if r.status == 404:
            raise NotFound(f"{what}: it is no longer in {self.title} (moved, "
                           "renamed or deleted).")
        if r.status in (409, 412):
            raise Conflict(f"{what}: someone saved a newer version in "
                           f"{self.title}, or that name is already there.")
        if r.status == 401:
            raise NotSignedIn(f"Sign in to {self.title} again.")
        if r.status == 403:
            raise CloudError(f"{what}: {self.title} says you don't have "
                             "permission for that" +
                             (f" ({code})." if code else "."))
        if r.status == 429 or r.status >= 500:
            raise CloudError(f"{what}: {self.title} is busy right now "
                             f"({r.status}). Try again in a minute.")
        if r.status == 507 or "quota" in code.lower():
            raise CloudError(f"{what}: the {self.title} storage is full.")
        raise CloudError(f"{what}: {self.title} answered {r.status}"
                         + (f" ({code})." if code else "."))

    def _json(self, method, url, body=None, name="", what="That",
              headers=None, ok=(200, 201)):
        h = dict(headers or {})
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            h["Content-Type"] = "application/json"
        r = self._authed(method, url, h, data, name)
        if r.status not in ok:
            self._fail(r, what)
        try:
            return r.json() or {}
        finally:
            r.close()

    def _pull(self, r, dest, size, progress, cancel):
        """Stream an answer to dest (through a .part file)."""
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        tmp = dest + ".part"
        got = 0
        try:
            with open(tmp, "wb") as f:
                while True:
                    if cancel and cancel():
                        raise Cancelled("Stopped.")
                    block = r.read(READ)
                    if not block:
                        break
                    f.write(block)
                    got += len(block)
                    if progress:
                        progress(got, size or 0)
            if size and got != size:
                raise CloudError("The download stopped part way. Try again.")
            os.replace(tmp, dest)
        finally:
            r.close()
            try:
                os.remove(tmp)
            except OSError:
                pass
        return got


class Microsoft(Client):
    """OneDrive, OneDrive for Business and SharePoint document libraries
    through Microsoft Graph."""

    provider = "microsoft"
    SELECT = ("$select=id,name,size,folder,file,eTag,lastModifiedDateTime,"
              "parentReference,remoteItem&$top=200")

    @property
    def token_url(self):
        return MS_AUTH.format(tenant=tenant()) + "token"

    def _extra(self):
        return {"scope": " ".join(PROVIDERS["microsoft"]["scopes"])}

    def account(self):
        me = self._json("GET", GRAPH + "/me?$select=displayName,mail,"
                        "userPrincipalName", name="me", what="Sign-in")
        return {"name": me.get("displayName") or "",
                "email": me.get("mail") or me.get("userPrincipalName") or ""}

    @staticmethod
    def _item(it, where=""):
        src = it.get("remoteItem") or it
        par = src.get("parentReference") or it.get("parentReference") or {}
        drive = par.get("driveId") or ""
        return {"name": it.get("name") or src.get("name") or "",
                "folder": "folder" in src, "size": src.get("size") or 0,
                "modified": src.get("lastModifiedDateTime") or "",
                "rev": src.get("eTag") or "", "where": where,
                "ref": {"drive": drive, "id": src.get("id") or ""},
                "parent": {"drive": drive, "id": par.get("id") or ""}}

    def places(self):
        """The top level: where browsing can start."""
        return [{"name": "My files", "folder": True, "ref": {"place": "me"}},
                {"name": "SharePoint sites", "folder": True,
                 "ref": {"place": "sites"}}]

    def _pages(self, url, name, what):
        out = []
        while url and len(out) < 5000:
            d = self._json("GET", url, name=name, what=what)
            out += d.get("value") or []
            url = d.get("@odata.nextLink")
        return out

    def list(self, ref):
        """The folders and files in a place or folder, folders first."""
        place = ref.get("place")
        what = "That folder"
        if place == "sites":
            rows = self._pages(GRAPH + "/sites?search=*&$select=id,"
                               "displayName,name,webUrl&$top=200", "sites",
                               "SharePoint sites")
            out = [{"name": s.get("displayName") or s.get("name") or "",
                    "folder": True, "ref": {"site": s.get("id") or ""}}
                   for s in rows if s.get("id")]
        elif ref.get("site"):
            rows = self._pages(f"{GRAPH}/sites/{ref['site']}/drives"
                               "?$select=id,name", "site drives", what)
            out = [{"name": d.get("name") or "Documents", "folder": True,
                    "ref": {"drive": d["id"], "id": "root"}}
                   for d in rows if d.get("id")]
        else:
            if place == "me":
                url = f"{GRAPH}/me/drive/root/children?{self.SELECT}"
            else:
                url = (f"{GRAPH}/drives/{ref['drive']}/items/{ref['id']}"
                       f"/children?{self.SELECT}")
            out = [self._item(it) for it in self._pages(url, "children",
                                                        what)]
        out = [o for o in out if o["name"]]
        out.sort(key=lambda o: (not o["folder"], o["name"].lower()))
        return out

    def _url(self, ref):
        if ref.get("place") == "me":
            return f"{GRAPH}/me/drive/root"
        return f"{GRAPH}/drives/{ref['drive']}/items/{ref['id']}"

    def metadata(self, ref):
        it = self._json("GET", self._url(ref) + "?$select=id,name,size,"
                        "folder,file,eTag,lastModifiedDateTime,"
                        "parentReference,@microsoft.graph.downloadUrl",
                        name="item", what="That file")
        out = self._item(it)
        if ref.get("place") == "me":            # the root's own drive
            out["ref"] = {"drive": (it.get("parentReference") or {})
                          .get("driveId") or "", "id": it.get("id") or ""}
        out["download"] = it.get("@microsoft.graph.downloadUrl") or ""
        return out

    def download(self, item, dest, progress=None, cancel=None):
        meta = self.metadata(item["ref"])
        if meta.get("download"):
            # a short-lived address that needs (and must not get) the token
            r = self._t("GET", meta["download"])
        else:
            r = self._authed("GET", self._url(item["ref"]) + "/content",
                             name="content")
        if r.status != 200:
            self._fail(r, f"Opening {item['name']}")
        self._pull(r, dest, meta.get("size"), progress, cancel)
        return meta

    def _session(self, url, body, etag, what):
        h = {"If-Match": etag} if etag else {}
        d = self._json("POST", url + "/createUploadSession", body,
                       name="createUploadSession", what=what, headers=h)
        if not d.get("uploadUrl"):
            raise CloudError(f"{what}: {self.title} did not start the "
                             "upload.")
        return d["uploadUrl"]

    def _send_file(self, up, local, what, progress, cancel):
        size = os.path.getsize(local)
        if not size:
            raise CloudError("That file is empty.")
        sent, last = 0, None
        with open(local, "rb") as f:
            while sent < size:
                if cancel and cancel():
                    try:
                        self._t("DELETE", up).close()
                    except CloudError:
                        pass
                    raise Cancelled("Stopped.")
                block = f.read(MS_CHUNK)
                # no Authorization here: the address itself is the key
                r = self._t("PUT", up, {
                    "Content-Length": str(len(block)),
                    "Content-Range": f"bytes {sent}-{sent + len(block) - 1}"
                                     f"/{size}"}, block)
                if r.status not in (200, 201, 202):
                    self._fail(r, what)
                sent += len(block)
                if progress:
                    progress(sent, size)
                last = r
                if sent < size:
                    r.close()
        try:
            it = last.json() or {}
        finally:
            last.close()
        if not it.get("id"):
            raise CloudError(f"{what}: {self.title} did not confirm the "
                             "upload.")
        return self._item(it)

    def upload_existing(self, ref, local, rev, progress=None, cancel=None):
        """Replace the cloud file, only if it is still version `rev`."""
        what = "Saving"
        up = self._session(self._url(ref), {"item": {
            "@microsoft.graph.conflictBehavior": "replace"}}, rev, what)
        return self._send_file(up, local, what, progress, cancel)

    def upload_new(self, folder, name, local, progress=None, cancel=None):
        """A new file in a folder; a name already there is a Conflict."""
        what = f"Saving {name}"
        url = self._url(folder) + ":/" + urllib.parse.quote(name) + ":"
        up = self._session(url, {"item": {
            "@microsoft.graph.conflictBehavior": "fail", "name": name}},
            None, what)
        return self._send_file(up, local, what, progress, cancel)


class Google(Client):
    provider = "google"
    token_url = G_TOKEN
    FIELDS = ("id,name,mimeType,size,modifiedTime,headRevisionId,"
              "md5Checksum,parents,driveId")
    ALL = "supportsAllDrives=true"

    def _extra(self):
        s = google_secret()
        return {"client_secret": s} if s else {}

    def account(self):
        d = self._json("GET", G_API + "/about?fields=user(displayName,"
                       "emailAddress)", name="about", what="Sign-in")
        u = d.get("user") or {}
        return {"name": u.get("displayName") or "",
                "email": u.get("emailAddress") or ""}

    @staticmethod
    def _item(f):
        par = (f.get("parents") or [""])[0]
        return {"name": f.get("name") or "",
                "folder": f.get("mimeType") == G_FOLDER,
                "size": int(f.get("size") or 0),
                "modified": f.get("modifiedTime") or "",
                "rev": f.get("headRevisionId") or f.get("md5Checksum") or "",
                "ref": {"id": f.get("id") or ""},
                "parent": {"id": par} if par else None,
                "native": (f.get("mimeType") or "").startswith(
                    "application/vnd.google-apps.") and
                f.get("mimeType") != G_FOLDER}

    def places(self):
        return [{"name": "My Drive", "folder": True, "ref": {"id": "root"}},
                {"name": "Shared with me", "folder": True,
                 "ref": {"place": "shared"}},
                {"name": "Shared drives", "folder": True,
                 "ref": {"place": "drives"}}]

    def list(self, ref):
        what = "That folder"
        if ref.get("place") == "drives":
            out, token = [], ""
            while len(out) < 2000:
                d = self._json("GET", G_API + "/drives?pageSize=100"
                               + (f"&pageToken={token}" if token else ""),
                               name="drives", what="Shared drives")
                out += [{"name": x.get("name") or "", "folder": True,
                         "ref": {"id": x["id"]}}
                        for x in d.get("drives") or [] if x.get("id")]
                token = d.get("nextPageToken") or ""
                if not token:
                    break
        else:
            q = "sharedWithMe and trashed=false" \
                if ref.get("place") == "shared" else \
                "'{}' in parents and trashed=false".format(
                    str(ref["id"]).replace("\\", "\\\\").replace("'", "\\'"))
            out, token = [], ""
            while len(out) < 5000:
                url = (f"{G_API}/files?q={urllib.parse.quote(q)}"
                       f"&fields=nextPageToken,files({self.FIELDS})"
                       f"&pageSize=200&{self.ALL}"
                       "&includeItemsFromAllDrives=true"
                       + (f"&pageToken={urllib.parse.quote(token)}"
                          if token else ""))
                d = self._json("GET", url, name="files.list", what=what)
                out += [self._item(f) for f in d.get("files") or []]
                token = d.get("nextPageToken") or ""
                if not token:
                    break
            # Google's own Docs, Sheets and Slides have no file to open
            out = [o for o in out if not o.get("native")]
        out = [o for o in out if o["name"]]
        out.sort(key=lambda o: (not o["folder"], o["name"].lower()))
        return out

    def metadata(self, ref):
        f = self._json("GET", f"{G_API}/files/{ref['id']}?fields="
                       f"{self.FIELDS}&{self.ALL}", name="files.get",
                       what="That file")
        return self._item(f)

    def download(self, item, dest, progress=None, cancel=None):
        meta = self.metadata(item["ref"])
        r = self._authed("GET", f"{G_API}/files/{item['ref']['id']}"
                         f"?alt=media&{self.ALL}", name="files.get media")
        if r.status != 200:
            self._fail(r, f"Opening {item['name']}")
        self._pull(r, dest, meta.get("size"), progress, cancel)
        return meta

    def _resumable(self, method, url, body, local, what, progress, cancel):
        size = os.path.getsize(local)
        if not size:
            raise CloudError("That file is empty.")
        h = {"Content-Type": "application/json; charset=UTF-8",
             "X-Upload-Content-Type": "application/octet-stream",
             "X-Upload-Content-Length": str(size)}
        r = self._authed(method, url, h, json.dumps(body).encode("utf-8"),
                         name="upload start")
        if r.status != 200:
            self._fail(r, what)
        where = r.headers.get("location")
        r.close()
        if not where:
            raise CloudError(f"{what}: {self.title} did not start the "
                             "upload.")
        if cancel and cancel():
            raise Cancelled("Stopped.")
        with open(local, "rb") as f:
            data = f.read()
        r = self._authed("PUT", where, {
            "Content-Length": str(size),
            "Content-Type": "application/octet-stream"}, data,
            name="upload")
        if r.status not in (200, 201):
            self._fail(r, what)
        try:
            got = r.json() or {}
        finally:
            r.close()
        if progress:
            progress(size, size)
        if not got.get("id"):
            raise CloudError(f"{what}: {self.title} did not confirm the "
                             "upload.")
        return self.metadata({"id": got["id"]})

    def upload_existing(self, ref, local, rev, progress=None, cancel=None):
        now = self.metadata(ref)
        if rev and now.get("rev") and now["rev"] != rev:
            raise Conflict("Saving: someone saved a newer version in "
                           "Google Drive.", remote=now)
        return self._resumable(
            "PATCH", f"{G_UP}/files/{ref['id']}?uploadType=resumable&"
            f"{self.ALL}", {}, local, "Saving", progress, cancel)

    def upload_new(self, folder, name, local, progress=None, cancel=None):
        # Drive allows two files with one name; we don't
        for it in self.list(folder):
            if it["name"].lower() == name.lower() and not it["folder"]:
                raise Conflict(f"Saving {name}: that name is already in "
                               "this folder.", remote=it)
        return self._resumable(
            "POST", f"{G_UP}/files?uploadType=resumable&{self.ALL}",
            {"name": name, "parents": [folder["id"]]}, local,
            f"Saving {name}", progress, cancel)


CLIENTS = {"microsoft": Microsoft, "google": Google}


def client(provider, **kw):
    return CLIENTS[provider](**kw)


# ---- open and save back -------------------------------------------------------
def fetch(cl, item, progress=None, cancel=None, replace_local=False):
    """Download a cloud file to its working copy; returns the local path.
    A working copy with changes not yet saved back is kept unless
    replace_local (CloudError otherwise)."""
    local = local_path_for(cl.provider, item)
    link = read_link(local)
    if os.path.isfile(local) and link and changed_locally(local, link) \
            and not replace_local:
        raise LocalChanges("The copy on this computer has changes that were "
                           "not saved back yet.")
    meta = cl.download(item, local, progress, cancel)
    meta["name"] = meta.get("name") or item["name"]
    meta["where"] = item.get("where") or ""
    write_link(local, cl.provider, meta)
    return local


def save_back(cl, local, progress=None, cancel=None, overwrite=False):
    """Send the working copy back over the cloud file it came from.
    Conflict when the cloud file changed since (unless overwrite)."""
    link = read_link(local)
    if not link or link.get("provider") != cl.provider:
        raise CloudError("This file did not come from " + cl.title + ".")
    rev = None if overwrite else link.get("rev")
    meta = cl.upload_existing(link["ref"], local, rev, progress, cancel)
    meta["where"] = link.get("where") or ""
    meta["name"] = meta.get("name") or link["name"]
    return write_link(local, cl.provider, meta)


def save_new(cl, local, folder, name, progress=None, cancel=None):
    """Save a local file as a new cloud file and remember the link."""
    name = _safe(name)
    meta = cl.upload_new(folder, name, local, progress, cancel)
    meta["name"] = meta.get("name") or name
    return write_link(local, cl.provider, meta)


# ---- the browser coming back --------------------------------------------------
_PAGE = ("<!doctype html><meta charset='utf-8'><title>QuantiSheet</title>"
         "<body style='font-family:sans-serif;margin:3em'><h2>{head}</h2>"
         "<p>{text}</p></body>")


class Receiver:
    """Waits for the browser to come back to http://localhost:<port>/ with
    ?code=...&state=... . Listens on this computer only; a wrong state is
    refused and the wait goes on. One code is taken, then it stops."""

    def __init__(self, state, port=None):
        self.state = state
        self.port = redirect_port() if port is None else port
        self.code = None
        self.error = None
        self.done = threading.Event()
        self.servers = []
        self._threads = []

    def start(self):
        owner = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):         # the URL holds the code
                pass

            def _reply(self, status, head, text):
                body = _PAGE.format(head=head, text=text).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("Referrer-Policy", "no-referrer")
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                u = urllib.parse.urlsplit(self.path)
                if u.path not in ("/", "") or owner.done.is_set():
                    self._reply(404, "Not found", "")
                    return
                q = urllib.parse.parse_qs(u.query)
                got = (q.get("state") or [""])[0]
                if not got or not secrets.compare_digest(
                        got.encode(), owner.state.encode()):
                    self._reply(400, "This sign-in isn't QuantiSheet's",
                                "Start the sign-in again from QuantiSheet.")
                    return
                if q.get("error"):
                    owner.error = (q.get("error_description") or
                                   q.get("error"))[0]
                    owner.done.set()
                    self._reply(200, "Sign-in cancelled",
                                "You can close this tab.")
                    return
                code = (q.get("code") or [""])[0]
                if not code:
                    self._reply(400, "No sign-in code", "Try again.")
                    return
                owner.code = code
                owner.done.set()
                self._reply(200, "QuantiSheet is connected",
                            "You can close this tab and go back to "
                            "QuantiSheet.")

        class V6(http.server.HTTPServer):
            import socket as _s
            address_family = _s.AF_INET6

        first = http.server.HTTPServer(("127.0.0.1", self.port), Handler)
        self.port = first.server_address[1]
        self.servers.append(first)
        try:            # a browser may reach "localhost" as ::1
            self.servers.append(V6(("::1", self.port), Handler))
        except OSError:
            pass
        for srv in self.servers:
            srv.timeout = 0.5
            t = threading.Thread(target=self._serve, args=(srv,),
                                 daemon=True, name="cloud-signin")
            t.start()
            self._threads.append(t)
        return self

    def _serve(self, srv):
        try:
            while not self.done.is_set():
                srv.handle_request()
        except Exception:                                 # noqa: BLE001
            log.debug("sign-in listener stopped", exc_info=True)

    def wait(self, timeout=None):
        self.done.wait(timeout)
        return self.code

    def close(self):
        self.done.set()
        for t in self._threads:
            t.join(2)
        for srv in self.servers:
            try:
                srv.server_close()
            except OSError:
                pass
        self.servers = []


def _store_copy():
    try:
        from . import macstore
        return macstore.is_store_build()
    except Exception:                                     # noqa: BLE001
        return False


def begin_sign_in(provider, port=None):
    """(receiver, url to open in the browser, verifier, redirect)."""
    if _store_copy():
        # Mac App Store copy (Apple review, Dec 15, 2.4.5): it may not
        # accept incoming connections, which this sign-in needs to hear
        # the browser come back
        raise CloudError(PROVIDERS[provider].get("title", "This cloud drive")
                         + " sign-in isn't part of the Mac App Store version "
                         "of QuantiSheet. The direct-download Mac version "
                         "has it. Dropbox works here.")
    if not client_id(provider):
        raise CloudError("Set the " + PROVIDERS[provider]["id_name"] +
                         " first.")
    verifier, challenge = dbx.pkce_pair()
    state = dbx.new_state()
    rec = Receiver(state, port)
    try:
        rec.start()
    except OSError:
        raise CloudError(
            f"Port {rec.port} on this computer is in use, so the browser "
            "can't come back to QuantiSheet. Close the program using it, "
            "or ask IT to set another port (cloud_redirect_port) and add "
            "it to the app's redirect addresses.") from None
    redirect = redirect_uri(provider, rec.port)
    return rec, authorize_url(provider, challenge, state, redirect), \
        verifier, redirect
