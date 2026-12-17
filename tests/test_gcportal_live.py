"""GC Portal Sign-In and Sync, against a fake GC Portal on this computer. Made-up
company, project, keys and items; the real service was never called."""
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import extnames, policy, gcportal_live as api, settings  # noqa: E402

RFIS = [{"id": 900 + i, "number": str(i), "subject": f"Question {i}",
         "status": "open" if i % 2 else "closed",
         "due_date": "2026-12-20", "created_at": "2026-12-01T10:00:00Z",
         "assignees": [{"name": "Ann Architect"}],
         "responsible_contractor": {"name": "Dig Co"},
         "questions": [{"body": f"<p>How deep is footing {i}?</p>",
                        "answers": [{"body": "<p>42 in</p>",
                                     "official": True}] if i % 2 == 0
                        else []}]}
        for i in range(1, 121)]
SUBS = [{"id": 5, "formatted_number": "03 20 00-1",
         "title": "Rebar shop drawings",
         "specification_section": {"number": "03 20 00"},
         "status": {"name": "Open"}, "due_date": "2027-01-15"}]


class Fake(BaseHTTPRequestHandler):
    log = []
    access = "tok-1"
    refresh = "ref-1"
    forbid_submittals = False

    def log_message(self, *a):
        pass

    def _json(self, code, obj):
        raw = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self):
        body = json.loads(self.rfile.read(
            int(self.headers.get("Content-Length") or 0)) or b"{}")
        Fake.log.append(("POST", self.path, body))
        if self.path != "/oauth/token":
            return self._json(404, {})
        if body.get("client_secret") != "s3cret" or \
                body.get("redirect_uri") != api.OOB:
            return self._json(401, {"error": "invalid_client"})
        if body.get("grant_type") == "authorization_code":
            if body.get("code") != "CODE123":
                return self._json(400, {"error_description":
                                        "The code is not valid"})
        elif body.get("refresh_token") != Fake.refresh:
            return self._json(401, {"error": "invalid_grant"})
        else:
            n = int(Fake.access.split("-")[1]) + 1
            Fake.access, Fake.refresh = f"tok-{n}", f"ref-{n}"
        self._json(200, {"access_token": Fake.access,
                         "refresh_token": Fake.refresh, "expires_in": 5400})

    def do_GET(self):
        u = urlsplit(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        Fake.log.append(("GET", u.path, q,
                         self.headers.get(extnames.GC_PORTAL_COMPANY_HEADER)))
        if self.headers.get("Authorization") != f"Bearer {Fake.access}":
            return self._json(401, {"error": "expired"})
        page, per = int(q.get("page", 1)), int(q.get("per_page", 100))

        def cut(items):
            return items[(page - 1) * per: page * per]
        if u.path == "/rest/v1.0/companies":
            return self._json(200, cut([{"id": 77, "name": "Owner Corp"}]))
        if u.path == "/rest/v1.0/projects":
            if self.headers.get(extnames.GC_PORTAL_COMPANY_HEADER) != "77":
                return self._json(400, {"message": "Missing "
                                        "company header!"})
            return self._json(200, cut([{"id": 501, "name": "Shelter Cove",
                                         "project_number": "3059"}]))
        if u.path == "/rest/v1.0/projects/501/rfis":
            return self._json(200, cut(RFIS))
        if u.path == "/rest/v1.0/projects/501/submittals":
            if Fake.forbid_submittals:
                return self._json(403, {"message": "Forbidden"})
            return self._json(200, cut(SUBS))
        self._json(404, {"message": "not found"})


@pytest.fixture
def fake(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)
    monkeypatch.setattr(policy, "check", lambda *a, **k: None)
    Fake.log, Fake.access, Fake.refresh = [], "tok-1", "ref-1"
    Fake.forbid_submittals = False
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    yield base
    srv.shutdown()


def client(base, **kw):
    kw.setdefault("client_id", "cid")
    kw.setdefault("secret", "s3cret")
    kw.setdefault("tokens", {})
    return api.Client(sandbox=True, hosts=(base, base), save=False, **kw)


class Store:
    def __init__(self):
        self.recs = {"rfi": [], "submittal": []}
        self.settings = {}

    def list(self, coll):
        return list(self.recs[coll])

    def save_record(self, coll, rec):
        rec = dict(rec)
        if "_id" in rec:
            self.recs[coll] = [rec if r["_id"] == rec["_id"] else r
                               for r in self.recs[coll]]
        else:
            rec["_id"] = str(len(self.recs[coll]) + 1)
            self.recs[coll].append(rec)
        return rec

    def setting(self, key, default=None):
        return self.settings.get(key, default)

    def set_setting(self, key, value):
        self.settings[key] = value


def test_sign_in_url_and_code(fake):
    c = client(fake)
    url = c.authorize_url()
    assert url.startswith(fake + "/oauth/authorize?response_type=code")
    assert "client_id=cid" in url and "redirect_uri=urn%3Aietf" in url
    assert not c.signed_in
    with pytest.raises(api.GCPortalLiveError, match="code is not valid"):
        c.exchange("nope")
    with pytest.raises(api.GCPortalLiveError, match="Paste the code"):
        c.exchange("  ")
    assert c.exchange(" CODE123 ") and c.signed_in
    assert api.Client(client_id="", secret="", tokens={},
                      save=False).login == \
        extnames.GC_PORTAL_ENVS["production"][0]
    with pytest.raises(api.GCPortalLiveError, match="Client ID"):
        api.Client(client_id="", secret="", tokens={},
                   save=False).authorize_url()


def test_wrong_secret_says_sign_in_again(fake):
    c = client(fake, secret="wrong")
    with pytest.raises(api.SignInRefused, match="Client Secret"):
        c.exchange("CODE123")
    assert not c.signed_in


def test_lists_pages_and_company_header(fake):
    c = client(fake)
    c.exchange("CODE123")
    assert c.companies() == [{"id": 77, "name": "Owner Corp"}]
    assert c.projects(77) == [{"id": 501, "name": "Shelter Cove",
                               "number": "3059"}]
    rfis = c.rfis(77, 501)
    assert len(rfis) == 120                       # two pages of 100
    gets = [e for e in Fake.log if e[0] == "GET" and e[1].endswith("/rfis")]
    assert [g[2]["page"] for g in gets] == ["1", "2"]
    assert all(g[3] == "77" for g in gets)
    r2 = rfis[1]
    assert r2 == {"source": "GC Portal", "ext_no": "2",
                  "subject": "Question 2", "status": "Closed",
                  "question": "How deep is footing 2?", "answer": "42 in",
                  "to": "Ann Architect", "company": "Dig Co",
                  "due": "2026-12-20", "sent": "2026-12-01",
                  "ext_id": "902"}
    assert rfis[0]["status"] == "Open" and "answer" not in rfis[0]
    (s,) = c.submittals(77, 501)
    assert s["ext_no"] == "03 20 00-1" and s["spec"] == "03 20 00"
    assert s["status"] == "In Review" and s["due"] == "2027-01-15"


def test_expired_sign_in_is_renewed_quietly(fake):
    c = client(fake)
    c.exchange("CODE123")
    Fake.access = "tok-9"                   # the server forgot our token
    assert c.companies()[0]["id"] == 77
    assert c.tokens["access_token"] == "tok-10"
    assert c.tokens["refresh_token"] == "ref-10"
    # and when the refresh is refused too, it says to sign in again
    Fake.access, Fake.refresh = "tok-50", "ref-50"
    with pytest.raises(api.GCPortalLiveError, match="Sign in again"):
        c.companies()
    assert not c.signed_in
    with pytest.raises(api.GCPortalLiveError, match="Sign in to GC Portal first"):
        c.companies()


def test_sync_adds_once_then_updates(fake):
    c = client(fake)
    c.exchange("CODE123")
    store = Store()
    assert api.sync(c, store, 77, 501) == {"rfi": (120, 0),
                                          "submittal": (1, 0)}
    assert api.sync(c, store, 77, 501) == {"rfi": (0, 0),
                                          "submittal": (0, 0)}
    RFIS[0]["status"] = "closed"
    try:
        assert api.sync(c, store, 77, 501)["rfi"] == (0, 1)
    finally:
        RFIS[0]["status"] = "open"
    assert len(store.list("rfi")) == 120
    assert not any(e[0] in ("PUT", "PATCH", "DELETE") for e in Fake.log)
    posts = [e for e in Fake.log if e[0] == "POST"]
    assert all(p[1] == "/oauth/token" for p in posts)   # nothing written


def test_a_tool_you_may_not_see_is_said_and_the_rest_comes_in(fake):
    c = client(fake)
    c.exchange("CODE123")
    Fake.forbid_submittals = True
    res = api.sync(c, Store(), 77, 501)
    assert res["rfi"] == (120, 0)
    assert "isn't allowed" in res["submittal"]


def test_keys_are_kept_encrypted_not_in_plain_settings(fake):
    c = api.Client(client_id="cid", secret="s3cret", sandbox=True,
                   tokens={}, hosts=(fake, fake))
    c.save_keys()
    c.exchange("CODE123")
    again = api.Client(hosts=(fake, fake))
    assert again.client_id == "cid" and again.secret == "s3cret"
    assert again.sandbox and again.signed_in
    assert again.companies()[0]["name"] == "Owner Corp"
    again.sign_out()
    assert not api.Client(hosts=(fake, fake)).signed_in


def test_it_switch_blocks_the_calls(fake, monkeypatch):
    monkeypatch.undo()
    # the same switch and hosts as GC Portal Link
    assert policy.NETWORK["gcportal"][0] == "DisableGCPortal"
    assert "DisableGCPortal" in policy.SETTINGS
    monkeypatch.setattr(policy, "allowed", lambda cat: cat != "gcportal")
    with pytest.raises(policy.Blocked):
        api.Client(client_id="x", secret="y", tokens={"access_token": "t"},
                   save=False).me()


def test_window(qtbot, fake, monkeypatch):
    from PySide6.QtWidgets import QMessageBox, QWidget
    from app import gcportal_live_ui as ui
    said = []
    monkeypatch.setattr(QMessageBox, "warning",
                        lambda *a: said.append(a[2]))
    monkeypatch.setattr(QMessageBox, "information",
                        lambda *a: said.append(a[2]))

    class Center(QWidget):
        home_dirty = False
    c = Center()
    qtbot.addWidget(c)
    c.store = Store()
    opened = []
    dlg = ui.GCPortalLiveDialog(c, client=client(fake, client_id="", secret=""),
                           open_url=opened.append)
    qtbot.addWidget(dlg)
    assert not dlg.b_sync.isEnabled()
    assert dlg.open_sign_in() is None and "Client ID" in said[-1]
    dlg.cid.setText("cid")
    dlg.secret.setText("s3cret")
    assert dlg.open_sign_in() == opened[0]
    dlg.code.setText("bad")
    assert dlg.finish_sign_in() is False and "not valid" in said[-1]
    dlg.code.setText("CODE123")
    assert dlg.finish_sign_in() is True
    assert dlg.company.currentText() == "Owner Corp"
    assert dlg.project.currentText() == "3059  Shelter Cove"
    res = dlg.sync()
    assert res["rfi"] == (120, 0)
    assert "RFIs: 120 added, 0 updated." in dlg.result.text()
    assert c.store.settings["gcportal_live"]["project"] == 501 and c.home_dirty
    dlg.sign_out()
    assert not dlg.b_sync.isEnabled() and dlg.project.count() == 0


def test_terminal_check_prints_no_secret(fake, tmp_path, monkeypatch):
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))), "tools"))
    import gcportal_sandbox_check as chk
    (tmp_path / "client_id.txt").write_text("cid\n")
    (tmp_path / "client_secret.txt").write_text("s3cret\n")
    monkeypatch.setitem(api.HOSTS, True, (fake, fake))
    lines = []
    assert chk.main([str(tmp_path)], ask=lambda _p: "CODE123",
                    out=lines.append) == 0
    text = "\n".join(lines)
    assert "Signed in: OK" in text and "Companies: 1" in text
    assert "RFIs in Shelter Cove: 120" in text
    assert "s3cret" not in text and "tok-" not in text and \
        "CODE123" not in text
    assert chk.main([str(tmp_path)], ask=lambda _p: "bad",
                    out=lines.append) == 1
    assert chk.main([], out=lines.append) == 2
