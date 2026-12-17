"""Dec 11: GC Portal Link - sign in with a pasted code, pick the company and
project, send an RFI (with its PDF) and a pay app / bid PDF into
Documents. GC Portal itself is faked: urlopen is replaced."""
import io
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from test_pm import _team, env                                # noqa: E402,F401

from app import extnames, policy, gcportal, secretstore, settings  # noqa: E402
from app.pm import actions                                    # noqa: E402

LOGIN, _API = extnames.GC_PORTAL_ENVS["production"]
API_HOST = urllib.parse.urlsplit(_API).hostname
from app.pm.store import ProjectStore                         # noqa: E402


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass


class FakeGCPortal:
    def __init__(self):
        self.calls = []
        self.refresh = 0
        self.folders = [{"id": 7, "name": "Drawings"}]

    def __call__(self, req, timeout=None):
        url = urllib.parse.urlsplit(req.full_url)
        q = dict(urllib.parse.parse_qsl(url.query))
        body = req.data or b""
        self.calls.append((req.get_method(), url.netloc + url.path, q,
                           dict(req.header_items()), body))
        out = self.answer(req.get_method(), url.netloc, url.path, q, body,
                          dict(req.header_items()))
        if isinstance(out, int):
            raise urllib.error.HTTPError(req.full_url, out, "no", {},
                                         io.BytesIO(b'{"message":"no"}'))
        return _Resp(json.dumps(out).encode())

    def answer(self, m, host, path, q, body, h):
        if path == "/oauth/token":
            f = dict(urllib.parse.parse_qsl(body.decode()))
            assert f["client_secret"] == "sec" and f["redirect_uri"] == \
                gcportal.OOB
            if f["grant_type"] == "authorization_code":
                return 400 if f["code"] != "abc123" else {
                    "access_token": "A1", "refresh_token": "R1",
                    "expires_in": 5400}
            self.refresh += 1
            assert f["refresh_token"] == "R1"
            return {"access_token": "A2", "refresh_token": "R2",
                    "expires_in": 5400}
        assert host == API_HOST
        assert h["Authorization"].startswith("Bearer A")
        if path == "/rest/v1.0/companies":
            return [{"id": 11, "name": "Big GC"}]
        assert h.get(extnames.GC_PORTAL_COMPANY_HEADER.capitalize()) == "11"
        if path == "/rest/v1.0/projects":
            return [{"id": 501, "name": "Aiken Clinic",
                     "project_number": "24-07"}]
        if path.endswith("/potential_rfi_managers"):
            return [{"id": 9, "name": "Gina GC"}]
        if path == "/rest/v1.0/projects/501/rfis" and m == "POST":
            return {"id": 777, "number": "14"}
        if path == "/rest/v1.0/folders" and m == "GET":
            return {"id": 1, "folders": self.folders, "files": []}
        if path == "/rest/v1.0/folders" and m == "POST":
            name = json.loads(body)["folder"]["name"]
            self.folders.append({"id": 40 + len(self.folders),
                                 "name": name})
            return self.folders[-1]
        if path == "/rest/v1.0/files" and m == "POST":
            return {"id": 900, "name": "x.pdf"}
        raise AssertionError(path)


@pytest.fixture
def fake(env, monkeypatch):
    f = FakeGCPortal()
    monkeypatch.setattr(urllib.request, "urlopen", f)
    monkeypatch.setattr(gcportal, "_open", f)
    store = {}
    monkeypatch.setattr(secretstore, "set_secret",
                        lambda k, v: store.__setitem__(k, v))
    monkeypatch.setattr(secretstore, "get_secret",
                        lambda k: store.get(k, ""))
    return f


def _signed_in():
    gcportal.configure("cid", "sec")
    gcportal.finish_sign_in(LOGIN + "/x?code=abc123")
    gcportal.set_company(11, "Big GC")


def test_sign_in_with_the_pasted_code_and_renew(fake):
    with pytest.raises(gcportal.GCPortalError):
        gcportal.configure("cid", "")
    gcportal.configure("cid", "sec")
    url = gcportal.authorize_url()
    assert url.startswith(LOGIN + "/oauth/authorize?")
    assert "redirect_uri=urn%3Aietf%3Awg%3Aoauth%3A2.0%3Aoob" in url
    assert not gcportal.signed_in()
    with pytest.raises(gcportal.GCPortalError):
        gcportal.finish_sign_in("wrong")
    gcportal.finish_sign_in("abc123")
    assert gcportal.signed_in()
    assert gcportal.companies() == [{"id": 11, "name": "Big GC"}]
    # an expired token is renewed with the refresh token, once
    t = json.loads(secretstore.get_secret(gcportal.S_TOKENS))
    t["expires_at"] = 0
    secretstore.set_secret(gcportal.S_TOKENS, json.dumps(t))
    gcportal.companies()
    assert fake.refresh == 1
    assert json.loads(secretstore.get_secret(gcportal.S_TOKENS))[
        "refresh_token"] == "R2"
    gcportal.sign_out()
    assert not gcportal.signed_in()


def test_rfi_and_pay_app_go_to_the_linked_project(fake, tmp_path):
    _signed_in()
    s = ProjectStore(str(tmp_path / "p"))
    _team(s)
    rfi = s.save_record("rfi", {
        "subject": "Footing depth at grid C", "question": "How deep?",
        "to": "Ann Arch", "due": "2026-12-18", "drawing": "S-101",
        "schedule_impact": "Yes", "schedule_days": 3})
    ctx = actions.Ctx(s)
    asked = []
    ctx.ask = lambda title, opts: asked.append(title) or opts[0]
    labels = [a[0] for a in actions.available("rfi", rfi)]
    assert "Send to GC Portal" in labels
    rfi = actions.run(ctx, "rfi", rfi, "Send to GC Portal")
    assert rfi["gcportal_id"] == 777 and rfi["gcportal_no"] == "14"
    assert asked == ["Send to which GC Portal project?"]
    assert gcportal.project_link(s) == (501, "Aiken Clinic")
    post = [c for c in fake.calls if c[1].endswith("/projects/501/rfis")][0]
    body = post[4]
    for part in (b'name="rfi[subject]"\r\n\r\nFooting depth at grid C',
                 b'name="rfi[rfi_manager_id]"\r\n\r\n9',
                 b'name="rfi[question][body]"\r\n\r\nHow deep?',
                 b'name="rfi[due_date]"\r\n\r\n2026-12-18',
                 b'name="rfi[schedule_impact][status]"\r\n\r\nyes_known',
                 b'name="rfi[schedule_impact][value]"\r\n\r\n3',
                 b'name="rfi[question][attachments][]"; filename='):
        assert part in body
    assert b"%PDF" in body
    assert "Send to GC Portal" not in [a[0] for a in
                                     actions.available("rfi", rfi)]
    # pay app: the G702/G703 PDF into Documents > Pay Applications
    pa = s.save_record("payapp", {"period_to": "2026-11-30", "lines": [
        {"item": "1", "description": "Concrete", "scheduled": 1000,
         "this_period": 500}]})
    pa = actions.run(ctx, "payapp", pa, "Send to GC Portal")
    assert pa["gcportal_file"] and pa["gcportal_sent"]
    made = [c for c in fake.calls if c[0] == "POST" and
            c[1].endswith("/rest/v1.0/folders")]
    assert json.loads(made[0][4]) == {"folder": {"name": "Pay Applications"}}
    up = [c for c in fake.calls if c[1].endswith("/rest/v1.0/files")][-1]
    assert up[2] == {"project_id": "501"}
    assert b'name="file[unique_name]"\r\n\r\ntrue' in up[4]
    # the bid folder is made once, then found
    bid = tmp_path / "Our Bid.pdf"
    bid.write_bytes(b"%PDF-1.4 bid")
    gcportal.send_document(501, str(bid), "bid")
    gcportal.send_document(501, str(bid), "bid")
    assert sum(1 for c in fake.calls if c[0] == "POST" and
               c[1].endswith("/folders")) == 2


def test_not_signed_in_or_turned_off(fake, tmp_path, monkeypatch):
    s = ProjectStore(str(tmp_path / "p"))
    rfi = s.save_record("rfi", {"subject": "S", "question": "Q"})
    assert "Send to GC Portal" not in [a[0] for a in
                                     actions.available("rfi", rfi)]
    gcportal.configure("cid", "sec")
    said = []
    ctx = actions.Ctx(s, notify=said.append)
    assert actions.run(ctx, "rfi", rfi, "Send to GC Portal") is None
    assert "GC Portal Link" in said[-1]
    _signed_in()
    monkeypatch.setattr(policy, "allowed", lambda cat: cat != "gcportal")
    assert actions.run(ctx, "rfi", rfi, "Send to GC Portal") is None
    assert "DisableGCPortal" in said[-1]


def test_rfi_needs_subject_question_and_manager():
    with pytest.raises(gcportal.GCPortalError):
        gcportal.rfi_fields({"subject": "S"}, 9)
    with pytest.raises(gcportal.GCPortalError):
        gcportal.rfi_fields({"subject": "S", "question": "Q"}, None)
    f = dict(gcportal.rfi_fields({"subject": "S", "question": "Q",
                                 "cost_impact": "Undetermined"}, 9))
    assert f["rfi[cost_impact][status]"] == "tbd"


def test_gcportal_window(fake, monkeypatch, tmp_path):
    from PySide6.QtWidgets import QApplication, QMessageBox
    QApplication.instance() or QApplication([])
    monkeypatch.setattr(QMessageBox, "information",
                        staticmethod(lambda *a, **k: 0))
    monkeypatch.setattr(QMessageBox, "warning",
                        staticmethod(lambda *a, **k: 0))
    from app import gcportal_ui
    d = gcportal_ui.GCPortalDialog()
    assert not d.b_bid.isEnabled()
    d.cid.setText("cid")
    d.secret.setText("sec")
    assert d.sign_in(code="abc123") is True
    assert gcportal.company() == (11, "Big GC")
    assert d.b_bid.isEnabled()
    bid = tmp_path / "Bid.pdf"
    bid.write_bytes(b"%PDF-1.4")
    got = d.send_bid(str(bid), "24-07 - Aiken Clinic")
    assert got["folder"] == "Bids"
    d.sign_out()
    assert not d.b_co.isEnabled()
