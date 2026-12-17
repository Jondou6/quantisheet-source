"""OneDrive / SharePoint and Google Drive open and save (app/clouddrive.py,
app/clouddrive_ui.py) against in-memory stand-ins for Microsoft Graph and
the Google Drive API: no network, and no real account."""
import json
import os
import re
import threading
import urllib.parse
import urllib.request

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import clouddrive as cd                              # noqa: E402
from app import dropbox_sync as dbx                           # noqa: E402
from app import policy, settings                              # noqa: E402
from test_gui import ANSWERS, qapp, win                       # noqa: E402,F401

CID = "11111111-2222-3333-4444-555555555555"
GCID = "1234-abc.apps.googleusercontent.com"
RT = "RT-secret-refresh-0001"
CODE = "AUTH-CODE-secret-777"


def _resp(status, body=None, headers=None):
    raw = body if isinstance(body, bytes) else \
        json.dumps(body if body is not None else {}).encode()
    return dbx.Response(status, headers or {}, body=raw)


class Fake:
    """What both stand-ins share: tokens and a call log."""

    def __init__(self):
        self.calls = []
        self.access = set()
        self.refresh = {RT}
        self.n = 0
        self.forms = []

    def token(self, data):
        f = dict(urllib.parse.parse_qsl(data.decode()))
        self.forms.append(f)
        if f["grant_type"] == "authorization_code":
            if f.get("code") != CODE or not f.get("code_verifier"):
                return _resp(400, {"error": "invalid_grant"})
            new_rt = RT
        else:
            if f.get("refresh_token") not in self.refresh:
                return _resp(400, {"error": "invalid_grant"})
            new_rt = f["refresh_token"]
        self.n += 1
        at = f"AT-{self.n}"
        self.access.add(at)
        return _resp(200, {"access_token": at, "expires_in": 3600,
                           "refresh_token": new_rt})

    def authed(self, headers):
        return headers.get("Authorization", "")[7:] in self.access


class FakeGraph(Fake):
    def __init__(self):
        super().__init__()
        self.items = {}            # id -> item
        self.sessions = {}
        self.add("root", None, "root", folder=True)

    def add(self, iid, parent, name, data=None, folder=False):
        self.n += 1
        self.items[iid] = {"id": iid, "parent": parent, "name": name,
                           "data": data, "folder": folder,
                           "etag": f'"{{E{self.n}}},1"'}
        return self.items[iid]

    def js(self, it):
        d = {"id": it["id"], "name": it["name"], "eTag": it["etag"],
             "lastModifiedDateTime": "2026-12-10T10:00:00Z",
             "parentReference": {"driveId": "D1", "id": it["parent"]}}
        if it["folder"]:
            d["folder"] = {"childCount": 0}
        else:
            d["file"] = {}
            d["size"] = len(it["data"])
            d["@microsoft.graph.downloadUrl"] = \
                "https://dl.example.sharepoint.com/get/" + it["id"]
        return d

    def __call__(self, method, url, headers, data, timeout):
        u = urllib.parse.urlsplit(url)
        self.calls.append((method, u.netloc + u.path))
        if u.netloc == "login.microsoftonline.com":
            return self.token(data)
        if u.netloc == "dl.example.sharepoint.com":
            assert "Authorization" not in headers
            return _resp(200, self.items[u.path.rsplit("/", 1)[1]]["data"])
        if u.netloc == "up.example.1drv.com":
            assert "Authorization" not in headers
            s = self.sessions[u.path]
            m = re.match(r"bytes (\d+)-(\d+)/(\d+)",
                         headers["Content-Range"])
            a, b, tot = (int(x) for x in m.groups())
            assert a == len(s["data"]) and b - a + 1 == len(data)
            s["data"] += data
            if len(s["data"]) < tot:
                return _resp(202, {"nextExpectedRanges": [f"{b + 1}-"]})
            if s["id"]:
                it = self.items[s["id"]]
                it["data"] = s["data"]
                self.n += 1
                it["etag"] = f'"{{E{self.n}}},2"'
            else:
                it = self.add(f"N{self.n}", s["parent"], s["name"],
                              s["data"])
            return _resp(201, self.js(it))
        assert u.netloc == "graph.microsoft.com"
        if not self.authed(headers):
            return _resp(401, {"error": {"code": "InvalidAuthenticationToken"}})
        path = u.path[len("/v1.0"):]
        if path == "/me":
            return _resp(200, {"displayName": "Pat Morgan",
                               "mail": "pat@example.com"})
        if path == "/sites":
            return _resp(200, {"value": [{"id": "S1",
                                          "displayName": "Estimating"}]})
        if path == "/sites/S1/drives":
            return _resp(200, {"value": [{"id": "D1", "name": "Documents"}]})
        if path == "/me/drive/root/children":
            path = "/drives/D1/items/root/children"
        if path == "/me/drive/root":
            path = "/drives/D1/items/root"
        m = re.match(r"/drives/D1/items/([^/:]+)(.*)", path)
        assert m, path
        iid, rest = m.group(1), urllib.parse.unquote(m.group(2))
        it = self.items.get(iid)
        if it is None:
            return _resp(404, {"error": {"code": "itemNotFound"}})
        if rest == "/children":
            kids = [self.js(k) for k in self.items.values()
                    if k["parent"] == iid]
            return _resp(200, {"value": kids})
        if rest == "":
            return _resp(200, self.js(it))
        if rest == "/createUploadSession":
            if headers.get("If-Match") and headers["If-Match"] != it["etag"]:
                return _resp(412, {"error": {"code": "resourceModified"}})
            key = f"/up/{len(self.sessions)}"
            self.sessions[key] = {"id": iid, "data": b""}
            return _resp(200, {"uploadUrl": "https://up.example.1drv.com"
                               + key})
        m2 = re.match(r":/(.+):/createUploadSession", rest)
        assert m2, rest
        name = m2.group(1)
        if any(k["parent"] == iid and k["name"].lower() == name.lower()
               for k in self.items.values()):
            return _resp(409, {"error": {"code": "nameAlreadyExists"}})
        key = f"/up/{len(self.sessions)}"
        self.sessions[key] = {"id": None, "parent": iid, "name": name,
                              "data": b""}
        return _resp(200, {"uploadUrl": "https://up.example.1drv.com" + key})


class FakeDrive(Fake):
    def __init__(self):
        super().__init__()
        self.files = {}
        self.sessions = {}

    def add(self, fid, parent, name, data=None, mime="application/pdf"):
        self.n += 1
        self.files[fid] = {"id": fid, "parents": [parent], "name": name,
                           "data": data, "mimeType": mime,
                           "headRevisionId": f"r{self.n}"}
        return self.files[fid]

    def js(self, f):
        d = {k: f[k] for k in ("id", "name", "mimeType", "parents")}
        if f["data"] is not None:
            d["size"] = str(len(f["data"]))
            d["headRevisionId"] = f["headRevisionId"]
        d["modifiedTime"] = "2026-12-10T10:00:00Z"
        return d

    def __call__(self, method, url, headers, data, timeout):
        u = urllib.parse.urlsplit(url)
        q = dict(urllib.parse.parse_qsl(u.query))
        self.calls.append((method, u.netloc + u.path))
        if u.netloc == "oauth2.googleapis.com":
            return self.token(data)
        if not self.authed(headers):
            return _resp(401, {"error": {"code": 401}})
        if u.path == "/drive/v3/about":
            return _resp(200, {"user": {"displayName": "Pat Morgan",
                                        "emailAddress": "pat@example.com"}})
        if u.path == "/drive/v3/drives":
            return _resp(200, {"drives": [{"id": "SD1", "name": "Jobs"}]})
        if u.path == "/drive/v3/files":
            m = re.match(r"'(.+)' in parents", q["q"])
            kids = [self.js(f) for f in self.files.values()
                    if m and f["parents"] == [m.group(1)]]
            return _resp(200, {"files": kids})
        if u.path.startswith("/upload/drive/v3/files"):
            fid = u.path.rsplit("/", 1)[1] if method == "PATCH" else None
            key = f"S{len(self.sessions)}"
            self.sessions[key] = {"id": fid, "meta": json.loads(data)}
            return _resp(200, b"", {"Location": "https://www.googleapis.com"
                                    "/upload/session/" + key})
        if u.path.startswith("/upload/session/"):
            s = self.sessions[u.path.rsplit("/", 1)[1]]
            if s["id"]:
                f = self.files[s["id"]]
                f["data"] = data
                self.n += 1
                f["headRevisionId"] = f"r{self.n}"
            else:
                f = self.add(f"G{self.n}", s["meta"]["parents"][0],
                             s["meta"]["name"], data)
            return _resp(200, {"id": f["id"]})
        fid = u.path.rsplit("/", 1)[1]
        f = self.files.get(fid)
        if f is None:
            return _resp(404, {"error": {"code": 404}})
        if q.get("alt") == "media":
            return _resp(200, f["data"])
        return _resp(200, self.js(f))


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", {
        "onedrive_client_id": CID, "gdrive_client_id": GCID,
        "gdrive_client_secret": "GOCSPX-not-a-secret",
        "author": "Pat Morgan"})
    monkeypatch.setattr(policy, "all_set", lambda: {})
    return tmp_path


def _keys():
    settings.set("onedrive_client_id", CID)
    settings.set("gdrive_client_id", GCID)
    settings.set("gdrive_client_secret", "GOCSPX-not-a-secret")


def _ms(fake):
    c = cd.Microsoft(send=fake)
    c.exchange_code(CODE, "verifier", "http://localhost:53918")
    return c


def _g(fake):
    c = cd.Google(send=fake)
    c.exchange_code(CODE, "verifier", "http://127.0.0.1:53918")
    return c


# ---- sign-in ----------------------------------------------------------------
def test_authorize_urls(cfg):
    u = urllib.parse.urlsplit(cd.authorize_url(
        "microsoft", "CH", "ST", "http://localhost:53918"))
    q = dict(urllib.parse.parse_qsl(u.query))
    assert u.netloc == "login.microsoftonline.com"
    assert u.path == "/common/oauth2/v2.0/authorize"
    assert q["client_id"] == CID and q["code_challenge_method"] == "S256"
    assert q["code_challenge"] == "CH" and q["state"] == "ST"
    assert "offline_access" in q["scope"] and "client_secret" not in q
    settings.set("onedrive_tenant", "contoso.example")
    assert "/contoso.example/" in cd.authorize_url("microsoft", "C", "S", "r")
    g = urllib.parse.urlsplit(cd.authorize_url(
        "google", "CH", "ST", "http://127.0.0.1:53918"))
    gq = dict(urllib.parse.parse_qsl(g.query))
    assert g.netloc == "accounts.google.com"
    assert gq["access_type"] == "offline" and gq["client_id"] == GCID
    assert "client_secret" not in gq


def test_sign_in_keeps_only_the_refresh_token(cfg):
    fake = FakeGraph()
    c = _ms(fake)
    assert cd.signed_in("microsoft") and not cd.signed_in("google")
    t = cd.load_tokens("microsoft")
    assert t == {"refresh_token": RT, "client_id": CID,
                 "name": "Pat Morgan", "email": "pat@example.com"}
    assert "client_secret" not in fake.forms[0]
    assert fake.forms[0]["code_verifier"] == "verifier"
    # raw bytes: on Windows the file is DPAPI-encrypted, not text
    raw = open(cd._token_path("microsoft"), "rb").read()
    assert b"AT-" not in raw
    if os.name != "nt":
        assert oct(os.stat(cd._token_path("microsoft")).st_mode)[-3:] == "600"
    # another client ID: the old sign-in is not used
    settings.set("onedrive_client_id", "other")
    assert not cd.signed_in("microsoft")
    settings.set("onedrive_client_id", CID)
    c.sign_out()
    assert not cd.signed_in("microsoft")
    g = FakeDrive()
    _g(g)
    assert g.forms[0]["client_secret"] == "GOCSPX-not-a-secret"
    assert cd.signed_in("google")


def test_bad_code_and_revoked_sign_in(cfg):
    fake = FakeGraph()
    c = cd.Microsoft(send=fake)
    with pytest.raises(cd.CloudError, match="didn't work"):
        c.exchange_code("wrong", "v", "r")
    c = _ms(fake)
    fake.refresh.clear()
    fake.access.clear()
    c._access = None
    with pytest.raises(cd.NotSignedIn):
        c.list({"place": "me"})
    assert not cd.signed_in("microsoft")


def test_expired_access_token_is_refreshed_once(cfg):
    fake = FakeGraph()
    c = _ms(fake)
    fake.access.clear()                      # the service forgot it
    assert c.list({"place": "me"}) == []
    assert [f["grant_type"] for f in fake.forms] == \
        ["authorization_code", "refresh_token"]


def test_receiver_takes_only_the_right_state(cfg):
    rec, url, verifier, redirect = cd.begin_sign_in("microsoft", port=0)
    try:
        assert redirect == f"http://localhost:{rec.port}"
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        base = f"http://127.0.0.1:{rec.port}/"
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with pytest.raises(urllib.error.HTTPError):
            opener.open(base + "?code=x&state=wrong", timeout=5)
        assert rec.code is None
        body = opener.open(base + "?code=THECODE&state=" + q["state"],
                           timeout=5).read().decode()
        assert "connected" in body and "THECODE" not in body
        assert rec.wait(2) == "THECODE"
    finally:
        rec.close()


def test_policy_turns_it_off(cfg, monkeypatch):
    assert cd.allowed()
    monkeypatch.setattr(policy, "all_set",
                        lambda: {"DisableCloudDrives": True})
    assert not cd.allowed()
    with pytest.raises(policy.Blocked):
        cd.Microsoft(send=FakeGraph(), tokens={}).list({"place": "me"})
    monkeypatch.setattr(policy, "all_set",
                        lambda: {"OneDriveClientId": "from-it"})
    assert cd.client_id("microsoft") == "from-it"
    assert policy.NETWORK["clouddrives"][0] == "DisableCloudDrives"


# ---- Microsoft ------------------------------------------------------------------
def _graph_with_files():
    fake = FakeGraph()
    fake.add("F1", "root", "Jobs", folder=True)
    fake.add("P1", "F1", "A-101.pdf", b"%PDF-1.7 plan one")
    fake.add("P2", "root", "zeta.pdf", b"%PDF-1.7 z")
    return fake


def test_onedrive_browse_open_save_back(cfg, tmp_path):
    fake = _graph_with_files()
    c = _ms(fake)
    assert [p["name"] for p in c.places()] == ["My files",
                                               "SharePoint sites"]
    top = c.list({"place": "me"})
    assert [(i["name"], i["folder"]) for i in top] == [("Jobs", True),
                                                       ("zeta.pdf", False)]
    files = c.list(top[0]["ref"])
    item = files[0]
    assert item["name"] == "A-101.pdf" and item["ref"] == {"drive": "D1",
                                                           "id": "P1"}
    local = cd.fetch(c, item)
    assert open(local, "rb").read() == b"%PDF-1.7 plan one"
    assert local.startswith(os.path.join(str(cfg), "cfg", "Cloud"))
    link = cd.read_link(local)
    assert link["provider"] == "microsoft" and link["rev"] == \
        fake.items["P1"]["etag"]
    assert not cd.changed_locally(local)
    with open(local, "wb") as f:
        f.write(b"%PDF-1.7 plan one, marked up" * 3)
    assert cd.changed_locally(local)
    # opening again would lose the changes
    with pytest.raises(cd.LocalChanges):
        cd.fetch(c, item)
    cd.save_back(c, local)
    assert fake.items["P1"]["data"].endswith(b"marked up")
    assert cd.read_link(local)["rev"] == fake.items["P1"]["etag"]
    assert not cd.changed_locally(local)
    # the upload went to the session address without the sign-in
    assert ("PUT", "up.example.1drv.com/up/0") in fake.calls


def test_onedrive_conflict_never_overwrites_silently(cfg):
    fake = _graph_with_files()
    c = _ms(fake)
    item = c.list({"drive": "D1", "id": "F1"})[0]
    local = cd.fetch(c, item)
    fake.items["P1"]["data"] = b"someone else's"
    fake.items["P1"]["etag"] = '"{OTHER},9"'
    with open(local, "ab") as f:
        f.write(b" mine")
    with pytest.raises(cd.Conflict):
        cd.save_back(c, local)
    assert fake.items["P1"]["data"] == b"someone else's"
    cd.save_back(c, local, overwrite=True)
    assert fake.items["P1"]["data"].endswith(b" mine")


def test_onedrive_new_file_and_name_taken(cfg, tmp_path):
    fake = _graph_with_files()
    c = _ms(fake)
    src = tmp_path / "bid.pdf"
    src.write_bytes(b"%PDF bid " * 10)
    folder = {"drive": "D1", "id": "F1"}
    cd.save_new(c, str(src), folder, "Bid set.pdf")
    made = [i for i in fake.items.values() if i["name"] == "Bid set.pdf"]
    assert made and made[0]["parent"] == "F1"
    assert cd.read_link(str(src))["ref"]["id"] == made[0]["id"]
    with pytest.raises(cd.Conflict):
        cd.save_new(c, str(src), folder, "A-101.pdf")
    assert fake.items["P1"]["data"] == b"%PDF-1.7 plan one"
    # saved once, Save Back now goes there
    src.write_bytes(b"%PDF bid, revised")
    cd.save_back(c, str(src))
    assert made[0]["data"] == b"%PDF bid, revised"


def test_onedrive_big_file_goes_up_in_pieces(cfg, tmp_path, monkeypatch):
    monkeypatch.setattr(cd, "MS_CHUNK", 1000)
    fake = _graph_with_files()
    c = _ms(fake)
    src = tmp_path / "big.pdf"
    src.write_bytes(bytes(range(256)) * 13)             # 3328 bytes
    seen = []
    cd.save_new(c, str(src), {"drive": "D1", "id": "root"}, "big.pdf",
                progress=lambda d, t: seen.append((d, t)))
    assert seen == [(1000, 3328), (2000, 3328), (3000, 3328), (3328, 3328)]
    got = [i for i in fake.items.values() if i["name"] == "big.pdf"][0]
    assert got["data"] == src.read_bytes()


def test_sharepoint_sites_and_gone_file(cfg):
    fake = _graph_with_files()
    c = _ms(fake)
    sites = c.list({"place": "sites"})
    assert sites == [{"name": "Estimating", "folder": True,
                      "ref": {"site": "S1"}}]
    libs = c.list(sites[0]["ref"])
    assert libs[0]["ref"] == {"drive": "D1", "id": "root"}
    assert [i["name"] for i in c.list(libs[0]["ref"])] == ["Jobs",
                                                           "zeta.pdf"]
    item = c.list({"drive": "D1", "id": "F1"})[0]
    local = cd.fetch(c, item)
    del fake.items["P1"]
    with pytest.raises(cd.NotFound):
        cd.save_back(c, local)


def test_cancel_stops_a_download(cfg):
    fake = _graph_with_files()
    c = _ms(fake)
    item = c.list({"drive": "D1", "id": "F1"})[0]
    with pytest.raises(cd.Cancelled):
        cd.fetch(c, item, cancel=lambda: True)
    local = cd.local_path_for("microsoft", item)
    assert not os.path.exists(local) and not os.path.exists(local + ".part")


# ---- Google ---------------------------------------------------------------------
def _drive_with_files():
    fake = FakeDrive()
    fake.add("GF", "root", "Jobs", mime=cd.G_FOLDER)
    fake.add("GP", "GF", "A-101.pdf", b"%PDF-1.7 plan one")
    fake.add("GD", "GF", "Notes", mime="application/vnd.google-apps.document")
    return fake


def test_google_browse_open_save_back(cfg):
    fake = _drive_with_files()
    c = _g(fake)
    assert [p["name"] for p in c.places()] == ["My Drive", "Shared with me",
                                               "Shared drives"]
    top = c.list({"id": "root"})
    assert [(i["name"], i["folder"]) for i in top] == [("Jobs", True)]
    files = c.list(top[0]["ref"])
    assert [i["name"] for i in files] == ["A-101.pdf"]     # no Google Doc
    local = cd.fetch(c, files[0])
    assert open(local, "rb").read() == b"%PDF-1.7 plan one"
    with open(local, "ab") as f:
        f.write(b" + markups")
    cd.save_back(c, local)
    assert fake.files["GP"]["data"].endswith(b"+ markups")
    assert cd.read_link(local)["rev"] == fake.files["GP"]["headRevisionId"]
    assert c.list({"place": "drives"}) == [
        {"name": "Jobs", "folder": True, "ref": {"id": "SD1"}}]


def test_google_conflict_and_new_file(cfg, tmp_path):
    fake = _drive_with_files()
    c = _g(fake)
    item = c.list({"id": "GF"})[0]
    local = cd.fetch(c, item)
    fake.files["GP"]["data"] = b"theirs"
    fake.files["GP"]["headRevisionId"] = "r-other"
    with pytest.raises(cd.Conflict):
        cd.save_back(c, local)
    assert fake.files["GP"]["data"] == b"theirs"
    src = tmp_path / "new.pdf"
    src.write_bytes(b"%PDF new")
    with pytest.raises(cd.Conflict):
        cd.save_new(c, str(src), {"id": "GF"}, "a-101.PDF")
    cd.save_new(c, str(src), {"id": "GF"}, "new.pdf")
    assert any(f["name"] == "new.pdf" and f["data"] == b"%PDF new"
               for f in fake.files.values())


def test_nothing_secret_is_logged(cfg, caplog):
    import logging
    caplog.set_level(logging.DEBUG)
    fake = _graph_with_files()
    c = _ms(fake)
    cd.fetch(c, c.list({"drive": "D1", "id": "F1"})[0])
    text = caplog.text
    assert RT not in text and CODE not in text and "AT-" not in text


# ---- the window -----------------------------------------------------------------
def test_menu_and_open_save_in_the_window(cfg, win, tmp_path, monkeypatch):
    import fitz
    from PySide6.QtWidgets import QMessageBox
    from app import clouddrive_ui as ui
    _keys()
    acts = getattr(win, "_cloud_actions", {})
    assert set(acts) == {ui.OPEN_MS, ui.OPEN_G, ui.SAVE_BACK, ui.SAVE_COPY,
                         ui.SETTINGS}
    said = []
    monkeypatch.setattr(ui, "_say", lambda p, t, icon=None: said.append(t))
    d = fitz.open()
    d.new_page().insert_text((72, 72), "Cloud plan")
    data = d.tobytes()
    fake = FakeGraph()
    fake.add("F1", "root", "Jobs", folder=True)
    fake.add("P1", "F1", "Cloud plan.pdf", data)
    c = _ms(fake)
    b = ui.CloudBrowser(win, c, "open")
    assert b.load(None) and b.tree.topLevelItemCount() == 2
    b.load(b.tree.topLevelItem(0).data(0, ui.ROLE))        # My files
    b.load(b.tree.topLevelItem(0).data(0, ui.ROLE))        # Jobs
    assert b.where.text() == "My files > Jobs"
    b.tree.topLevelItem(0).setSelected(True)
    b._accept()
    item = b.selected[0]
    assert item["name"] == "Cloud plan.pdf" and item["where"] == \
        "My files > Jobs"
    opened = ui.open_from(win, "microsoft", client=c, pick=[item])
    assert len(opened) == 1 and win._path == opened[0]
    # mark it up, save back
    from app import annotate
    win._view.apply_marks([(0, "add_rect", {"rect": [50, 50, 120, 90]})])
    assert ui.save_back(win, client=c)
    assert fake.items["P1"]["data"] != data
    mine = fake.items["P1"]["data"]
    # someone else saves; mine goes up as a copy, theirs stays
    fake.items["P1"]["data"] = b"theirs"
    fake.items["P1"]["etag"] = '"{X},7"'
    win._view.apply_marks([(0, "add_rect", {"rect": [150, 50, 220, 90]})])
    assert ui.save_back(win, client=c, choice="copy")
    assert fake.items["P1"]["data"] == b"theirs"
    copies = [i for i in fake.items.values() if "copy by" in i["name"]]
    assert len(copies) == 1 and copies[0]["parent"] == "F1"
    assert copies[0]["data"] != mine
    # a file that never came from the cloud
    other = tmp_path / "local-only.pdf"
    other.write_bytes(data)
    win.open_path(str(other))
    assert ui.save_back(win, client=c) is False
    assert "Save a Copy to the Cloud" in said[-1]
    assert ui.save_copy(win, "microsoft", client=c,
                        folder={"drive": "D1", "id": "F1"}, name="Copy")
    assert any(i["name"] == "Copy.pdf" for i in fake.items.values())
    # save-mode browser: a file can't go in the list of places
    sb = ui.CloudBrowser(win, c, "save", "x.pdf")
    sb.load(None)
    sb._accept()
    assert "Open the folder" in said[-1] and not sb.selected


def test_settings_dialog(cfg, win, monkeypatch):
    from app import clouddrive_ui as ui
    _keys()
    d = ui.SettingsDialog(win, "google")
    assert d.cid.text() == GCID and d.extra.text() == "GOCSPX-not-a-secret"
    assert d.state.text() == "Not signed in."
    d.cid.setText("  new-id  ")
    d.which.setCurrentIndex(0)                 # to Microsoft: Google kept
    assert cd.client_id("google") == "new-id"
    assert d.cid.text() == CID and "Tenant" in d.extra_label.text()
    _ms(FakeGraph())
    d._state()
    assert d.state.text() == "Signed in as Pat Morgan (pat@example.com)."
    d._sign()
    assert d.state.text() == "Not signed in."
    d.done(0)
