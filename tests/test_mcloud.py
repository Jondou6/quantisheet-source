"""Dec 12: Model Cloud Link - sign in (PKCE, the browser sent back to
this computer, or the address pasted), pick the account and project, send
an RFI (its PDF into Files) and a submittal package / pay app / bid PDF
into Files. Model Cloud itself is faked: urlopen and mcloud._open are
replaced."""
import http.client
import io
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from test_pm import _team, env                                # noqa: E402,F401

from app import extnames, mcloud, policy, secretstore            # noqa: E402

API = extnames.MODEL_CLOUD_API
API_HOST = urllib.parse.urlsplit(API).hostname
from app.pm import actions                                    # noqa: E402
from app.pm.store import ProjectStore                         # noqa: E402


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass


class FakeAps:
    def __init__(self):
        self.calls = []
        self.refresh = 0
        self.folders = [{"type": "folders", "id": "urn:f:plans",
                         "attributes": {"name": "Plans"}}]
        self.taken = set()
        self.draft_only = False

    def __call__(self, req, timeout=None):
        url = urllib.parse.urlsplit(req.full_url)
        q = dict(urllib.parse.parse_qsl(url.query))
        body = req.data or b""
        h = {k.lower(): v for k, v in req.header_items()}
        self.calls.append((req.get_method(), url.netloc + url.path, q, h,
                           body))
        out = self.answer(req.get_method(), url.netloc, url.path, q, body, h)
        if isinstance(out, int):
            raise urllib.error.HTTPError(req.full_url, out, "no", {},
                                         io.BytesIO(b'{"detail":"no"}'))
        return _Resp(json.dumps(out).encode() if out is not None else b"")

    def answer(self, m, host, path, q, body, h):
        if host.endswith("amazonaws.com"):
            assert m == "PUT" and "authorization" not in h
            return None
        assert host == API_HOST
        if path == "/authentication/v2/token":
            f = dict(urllib.parse.parse_qsl(body.decode()))
            assert f["client_id"] == "cid" and "authorization" not in h
            if f["grant_type"] == "authorization_code":
                assert f["redirect_uri"] == mcloud.CALLBACK
                assert len(f["code_verifier"]) >= 43
                return 400 if f["code"] != "abc123" else {
                    "access_token": "A1", "refresh_token": "R1",
                    "expires_in": 3599}
            self.refresh += 1
            assert f["refresh_token"] == "R1"
            return {"access_token": "A2", "refresh_token": "R2",
                    "expires_in": 3599}
        assert h["authorization"].startswith("Bearer A")
        if path == "/project/v1/hubs":
            return {"data": [{"id": "b.hub1", "attributes": {
                "name": "Big GC"}}]}
        if path == "/project/v1/hubs/b.hub1/projects":
            return {"data": [{"id": "b.p501", "attributes": {
                "name": "Aiken Clinic"}}], "links": {}}
        if path == "/project/v1/hubs/b.hub1/projects/b.p501/topFolders":
            return {"data": [{"id": "urn:f:root", "attributes": {
                "name": "Project Files"}}]}
        if path == "/data/v1/projects/b.p501/folders/urn%3Af%3Aroot/contents" \
                or path == "/data/v1/projects/b.p501/folders/urn:f:root/contents":
            assert q == {"filter[type]": "folders"}
            return {"data": self.folders}
        if path == "/data/v1/projects/b.p501/folders" and m == "POST":
            b = json.loads(body)
            assert b["data"]["relationships"]["parent"]["data"]["id"] == \
                "urn:f:root"
            f = {"type": "folders", "id": "urn:f:" + str(len(self.folders)),
                 "attributes": {"name": b["data"]["attributes"]["name"]}}
            self.folders.append(f)
            return {"data": f}
        if path == "/data/v1/projects/b.p501/storage":
            name = json.loads(body)["data"]["attributes"]["name"]
            return {"data": {"id": "urn:adsk.objects:os.object:wip.dm/"
                             + name.replace(" ", "_")}}
        if path.startswith("/oss/v2/buckets/wip.dm/objects/") and \
                path.endswith("/signeds3upload"):
            if m == "GET":
                return {"uploadKey": "UK", "urls": [
                    "https://s3.us-west-2.amazonaws.com/up?sig=1"]}
            assert json.loads(body) == {"uploadKey": "UK"}
            return {"objectId": "x"}
        if path == "/data/v1/projects/b.p501/items":
            name = json.loads(body)["data"]["attributes"]["displayName"]
            folder = json.loads(body)["data"]["relationships"]["parent"][
                "data"]["id"]
            if (folder, name) in self.taken:
                return 409
            self.taken.add((folder, name))
            return {"data": {"id": "urn:item:" + name}}
        if path == "/construction/rfis/v3/projects/p501/rfi-types":
            return {"results": [{"id": "type-1", "isActive": True}]}
        if path == "/construction/rfis/v3/projects/p501/rfis":
            b = json.loads(body)
            if self.draft_only and b["status"] != "draft":
                return 403
            return {"id": "rfi-uuid", "customIdentifier": "014",
                    "status": b["status"]}
        raise AssertionError(path)


@pytest.fixture
def fake(env, monkeypatch):
    f = FakeAps()
    monkeypatch.setattr(urllib.request, "urlopen", f)
    monkeypatch.setattr(mcloud, "_open", f)
    store = {}
    monkeypatch.setattr(secretstore, "set_secret",
                        lambda k, v: store.__setitem__(k, v))
    monkeypatch.setattr(secretstore, "get_secret",
                        lambda k: store.get(k, ""))
    return f


def _signed_in():
    mcloud.configure("cid")
    url = mcloud.authorize_url()
    state = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)[
        "state"][0]
    mcloud.finish_sign_in(f"{mcloud.CALLBACK}?code=abc123&state={state}")
    mcloud.set_hub("b.hub1", "Big GC")


def test_sign_in_pasted_address_pkce_and_renew(fake):
    with pytest.raises(mcloud.ModelCloudError):
        mcloud.configure("")
    mcloud.configure("cid")
    url = mcloud.authorize_url()
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
    assert url.startswith(
        API + "/authentication/v2/authorize?")
    assert q["redirect_uri"] == [mcloud.CALLBACK]
    assert q["code_challenge_method"] == ["S256"]
    assert "data:write" in q["scope"][0]
    with pytest.raises(mcloud.ModelCloudError):       # someone else's sign-in
        mcloud.finish_sign_in(f"{mcloud.CALLBACK}?code=abc123&state=other")
    with pytest.raises(mcloud.ModelCloudError):
        mcloud.finish_sign_in(f"{mcloud.CALLBACK}?code=wrong&state={q['state'][0]}")
    mcloud.authorize_url()
    mcloud.finish_sign_in("abc123")
    assert mcloud.signed_in()
    assert mcloud.hubs() == [{"id": "b.hub1", "name": "Big GC"}]
    t = json.loads(secretstore.get_secret(mcloud.S_TOKENS))
    t["expires_at"] = 0
    secretstore.set_secret(mcloud.S_TOKENS, json.dumps(t))
    mcloud.hubs()
    assert fake.refresh == 1
    assert json.loads(secretstore.get_secret(mcloud.S_TOKENS))[
        "refresh_token"] == "R2"
    mcloud.sign_out()
    assert not mcloud.signed_in()


def test_browser_sent_back_to_this_computer(fake):
    mcloud.configure("cid")
    url = mcloud.authorize_url()
    state = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)[
        "state"][0]
    got = []
    t = threading.Thread(target=lambda: got.append(
        mcloud.wait_for_callback(timeout=20)))
    t.start()
    for _ in range(50):
        try:
            c = http.client.HTTPConnection("127.0.0.1", mcloud.PORT, timeout=5)
            c.request("GET", f"/aps/callback?code=abc123&state={state}")
            r = c.getresponse()
            page = r.read().decode()
            break
        except OSError:
            time.sleep(0.1)
    t.join(25)
    assert got == [True] and "Signed in to Model Cloud" in page
    assert mcloud.signed_in()


def test_rfi_submittal_and_pay_app_go_to_the_linked_project(fake, tmp_path):
    _signed_in()
    s = ProjectStore(str(tmp_path / "p"))
    _team(s)
    rfi = s.save_record("rfi", {
        "subject": "Footing depth at grid C", "question": "How deep?",
        "to": "Ann Arch", "due": "2026-12-18", "drawing": "S-101",
        "schedule_impact": "Yes", "cost_impact": "Undetermined"})
    said = []
    ctx = actions.Ctx(s, notify=said.append)
    asked = []
    ctx.ask = lambda title, opts: asked.append(title) or opts[0]
    assert "Send to Model Cloud" in [a[0] for a in
                                        actions.available("rfi", rfi)]
    rfi = actions.run(ctx, "rfi", rfi, "Send to Model Cloud")
    assert rfi["mcloud_id"] == "rfi-uuid" and rfi["mcloud_no"] == "014"
    assert asked == ["Send to which Model Cloud project?"]
    assert mcloud.project_link(s) == ("b.p501", "Aiken Clinic")
    post = [c for c in fake.calls if c[1].endswith("/p501/rfis")][0]
    b = json.loads(post[4])
    assert b["title"] == "Footing depth at grid C"
    assert b["question"].startswith("How deep?") and "QuantiSheet RFIs" in \
        b["question"]
    assert b["status"] == "submitted" and b["rfiTypeId"] == "type-1"
    assert b["dueDate"] == "2026-12-18T00:00:00.000Z"
    assert b["scheduleImpact"] == "Yes" and b["costImpact"] == "Unknown"
    assert b["location"] == {"description": "S-101"}
    assert any(c[1].endswith("amazonaws.com/up") for c in fake.calls)
    assert "QuantiSheet RFIs" in said[-1]
    assert "Send to Model Cloud" not in [a[0] for a in
                                            actions.available("rfi", rfi)]
    # a workflow that lets this account make drafts only
    fake.draft_only = True
    r2 = s.save_record("rfi", {"subject": "S2", "question": "Q2"})
    actions.run(ctx, "rfi", r2, "Send to Model Cloud")
    assert "as a draft" in said[-1]
    # submittal package and pay app into Files
    sub = s.save_record("submittal", {"title": "Rebar shop drawings",
                                      "spec": "03 20 00"})
    sub = actions.run(ctx, "submittal", sub, "Send to Model Cloud")
    assert sub["mcloud_file"].endswith(".pdf") and "Submittals" in said[-1]
    pa = s.save_record("payapp", {"period_to": "2026-11-30", "lines": [
        {"item": "1", "description": "Concrete", "scheduled": 1000,
         "this_period": 500}]})
    pa = actions.run(ctx, "payapp", pa, "Send to Model Cloud")
    assert pa["mcloud_file"] and pa["mcloud_sent"]
    names = [f["attributes"]["name"] for f in fake.folders]
    assert {"QuantiSheet RFIs", "Submittals", "Pay Applications"} <= \
        set(names)
    # the same name twice: the second gets " (2)", nothing replaced
    bid = tmp_path / "Our Bid.pdf"
    bid.write_bytes(b"%PDF-1.4 bid")
    assert mcloud.send_document("b.p501", str(bid), "bid")["name"] == \
        "Our Bid.pdf"
    assert mcloud.send_document("b.p501", str(bid), "bid")["name"] == \
        "Our Bid (2).pdf"
    assert names.count("Bids") == 0 and sum(
        1 for f in fake.folders if f["attributes"]["name"] == "Bids") == 1


def test_not_signed_in_or_turned_off(fake, tmp_path, monkeypatch):
    s = ProjectStore(str(tmp_path / "p"))
    rfi = s.save_record("rfi", {"subject": "S", "question": "Q"})
    assert "Send to Model Cloud" not in [a[0] for a in
                                            actions.available("rfi", rfi)]
    mcloud.configure("cid")
    said = []
    ctx = actions.Ctx(s, notify=said.append)
    assert actions.run(ctx, "rfi", rfi, "Send to Model Cloud") is None
    assert "Model Cloud Link" in said[-1]
    _signed_in()
    monkeypatch.setattr(policy, "allowed", lambda cat: cat != "mcloud")
    assert actions.run(ctx, "rfi", rfi, "Send to Model Cloud") is None
    assert "DisableModelCloud" in said[-1]


def test_rfi_needs_subject_and_question():
    with pytest.raises(mcloud.ModelCloudError):
        mcloud.rfi_body({"subject": "S"})
    b = mcloud.rfi_body({"subject": "S", "question": "Q", "priority": "Urgent"})
    assert b["priority"] == "High" and b["location"]["description"]


def test_mcloud_window(fake, monkeypatch, tmp_path):
    from PySide6.QtWidgets import QApplication, QMessageBox
    QApplication.instance() or QApplication([])
    monkeypatch.setattr(QMessageBox, "information",
                        staticmethod(lambda *a, **k: 0))
    monkeypatch.setattr(QMessageBox, "warning",
                        staticmethod(lambda *a, **k: 0))
    from app import mcloud_ui
    d = mcloud_ui.AccDialog()
    assert not d.b_bid.isEnabled()
    d.cid.setText("cid")
    mcloud.configure("cid")
    mcloud.authorize_url()
    assert d.sign_in(pasted="abc123") is True
    assert mcloud.hub() == ("b.hub1", "Big GC")
    assert d.b_bid.isEnabled()
    bid = tmp_path / "Bid.pdf"
    bid.write_bytes(b"%PDF-1.4")
    got = d.send_bid(str(bid), "Aiken Clinic")
    assert got["folder"] == "Bids"
    d.sign_out()
    assert not d.b_hub.isEnabled()


# ---- Dec 12 audit (S-1): the token only ever goes to the Model Cloud's API host
def test_next_page_link_to_another_host_is_refused(fake, monkeypatch):
    _signed_in()
    real = fake.answer

    def answer(m, host, path, q, body, h):
        if path == "/project/v1/hubs/b.hub1/projects":
            return {"data": [{"id": "b.p501", "attributes": {
                "name": "Aiken Clinic"}}], "links": {"next": {
                    "href": "https://evil.example.com/steal?page=2"}}}
        return real(m, host, path, q, body, h)
    monkeypatch.setattr(fake, "answer", answer)
    with pytest.raises(mcloud.ModelCloudError, match="isn't its own"):
        mcloud.projects()
    assert not any("evil" in c[1] for c in fake.calls)


@pytest.mark.parametrize("url", [
    f"http://{API_HOST}/project/v1/hubs",
    f"https://{API_HOST}.evil.com/x",
    f"https://{API_HOST}@evil.com/x",
    f"https://{API_HOST}:8443/x",
    f"ftp://{API_HOST}/x"])
def test_only_modelcloud_api_urls_get_the_token(url):
    with pytest.raises(mcloud.ModelCloudError):
        mcloud._modelcloud_url(url)
    assert mcloud._modelcloud_url(mcloud.BASE + "/project/v1/hubs?x=1")


def test_redirect_is_not_followed_with_the_token(monkeypatch):
    """A real opener: a 302 from the API fails instead of carrying the
    Authorization header to the Location host."""
    import http.server
    seen = []

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):                                 # noqa: N802
            seen.append((self.path, self.headers.get("Authorization")))
            self.send_response(302)
            self.send_header("Location", "/elsewhere")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *a):
            pass
    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    th = threading.Thread(target=srv.handle_request, daemon=True)
    th.start()
    req = urllib.request.Request(
        f"http://127.0.0.1:{srv.server_port}/start",
        headers={"Authorization": "Bearer SECRET"})
    try:
        with pytest.raises(urllib.error.HTTPError) as e:
            mcloud._open(req, timeout=5)
        assert e.value.code == 302
    finally:
        th.join(5)
        srv.server_close()
    assert seen == [("/start", "Bearer SECRET")]          # never /elsewhere
