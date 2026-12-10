"""Live Acumatica link, against a pretend Acumatica on this computer.
Made-up site, user, projects and bills; a real Acumatica was never
called."""
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import acct_acumatica as acu, acctlink, policy, settings  # noqa: E402
from app.acctlink import LinkError                                # noqa: E402


def v(x):
    return {"value": x}


def detail(i, project, amount, code="", task="", desc="", qty=None,
           uom="", acct="Materials"):
    d = {"id": f"d-{i}", "Account": v("50000"), "Amount": v(amount),
         "ExtendedCost": v(amount), "Description": v(acct),
         "TransactionDescription": v(desc), "Project": v(project),
         "CostCode": v(code) if code else {},
         "ProjectTask": v(task) if task else {}, "InventoryID": {}}
    if qty:
        d["Qty"], d["UOM"] = v(qty), v(uom)
    return d


def bills():
    out = [{"id": f"b-{i}", "Type": v("Bill"), "Status": v("Open"),
            "ReferenceNbr": v(f"{i:06d}"), "Vendor": v("MADEUPSUP"),
            "VendorRef": v(f"INV-{i}"), "Date": v(
                "2026-11-%02dT00:00:00+00:00" % (i % 28 + 1)),
            "Details": [detail(i, "FIRE9", 100 + i, code="03-300",
                               desc=f"Load {i}", qty=4, uom="CY")]}
           for i in range(1, 451)]                       # three pages
    out += [
        {"id": "b-x1", "Type": v("Bill"), "Status": v("Closed"),
         "ReferenceNbr": v("900001"), "Vendor": v("PRETENDSUB"),
         "VendorRef": v("S-1"), "Date": v("2026-12-01T00:00:00+00:00"),
         "Description": v("Drywall draw 1"),
         "Details": [detail(1, "FIRE9", 2500, code="0000", task="DRYWALL",
                            acct="Subcontract Costs"),
                     detail(2, "OTHERJOB", 400, code="01-000"),
                     detail(3, "X", 99)]},
        {"id": "b-x2", "Type": v("Debit Adj."), "Status": v("Open"),
         "ReferenceNbr": v("900002"), "Vendor": v("MADEUPSUP"),
         "VendorRef": v("CR-1"), "Date": v("2026-12-02T00:00:00+00:00"),
         "Details": [detail(1, "FIRE9", 50, code="03-300")]},
        {"id": "b-x3", "Type": v("Bill"), "Status": v("On Hold"),
         "ReferenceNbr": v("900003"), "Vendor": v("MADEUPSUP"),
         "Date": v("2026-12-03T00:00:00+00:00"),
         "Details": [detail(1, "FIRE9", 777, code="03-300")]},
        {"id": "b-x4", "Type": v("Prepayment"), "Status": v("Open"),
         "ReferenceNbr": v("900004"), "Vendor": v("MADEUPSUP"),
         "Date": v("2026-12-03T00:00:00+00:00"),
         "Details": [detail(1, "FIRE9", 1000, code="03-300")]}]
    return out


class Fake(BaseHTTPRequestHandler):
    log = []
    bills = []
    sessions = 0
    no_list = False

    def log_message(self, *a):
        pass

    def _send(self, code, obj=None, cookie=None):
        raw = b"" if obj is None else json.dumps(obj).encode()
        self.send_response(code)
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self):
        body = json.loads(self.rfile.read(
            int(self.headers.get("Content-Length") or 0)) or b"{}")
        Fake.log.append(("POST", self.path, body))
        if self.path == "/Site/entity/auth/login":
            if body.get("name") != "apiuser" or \
                    body.get("password") != "pw-123" or \
                    body.get("tenant") != "Pretend":
                return self._send(500, {
                    "message": "An error has occurred.",
                    "exceptionMessage": "Invalid credentials. Please try "
                    "again."})
            Fake.sessions += 1
            return self._send(204, cookie=".ASPXAUTH=ok; path=/")
        if self.path == "/Site/entity/auth/logout":
            Fake.sessions -= 1
            return self._send(204, cookie=".ASPXAUTH=; path=/")
        self._send(404, {})

    def do_GET(self):
        u = urlsplit(self.path)
        q = {k: x[0] for k, x in parse_qs(u.query).items()}
        Fake.log.append(("GET", u.path, q))
        if ".ASPXAUTH=ok" not in (self.headers.get("Cookie") or ""):
            return self._send(401, {"message": "Not signed in"})
        if u.path == "/Site/entity":
            if Fake.no_list:
                return self._send(404, {})
            return self._send(200, {"version": {"acumaticaBuildVersion":
                                                "24.210.0020"},
                                    "endpoints": [
                {"name": "Default", "version": "22.200.001"},
                {"name": "Default", "version": "24.200.001"},
                {"name": "Default", "version": "23.200.001"},
                {"name": "Manufacturing", "version": "25.100.001"}]})
        top, skip = int(q.get("$top", 0)), int(q.get("$skip", 0))
        ver = "23.200.001" if Fake.no_list else "24.200.001"
        if u.path == f"/Site/entity/Default/{ver}/Project":
            rows = [{"ProjectID": v("X"), "Description": v("Non-Project")},
                    {"ProjectID": v("FIRE9"), "Description":
                     v("Fire Station 9"), "Status": v("Active")},
                    {"ProjectID": v("OLD1"), "Description": v("Dropped"),
                     "Status": v("Cancelled")},
                    {"ProjectID": v("ANNEX"), "Description": v("Annex"),
                     "Status": v("Active")}]
            return self._send(200, rows[skip:skip + top])
        if u.path == f"/Site/entity/Default/{ver}/Bill":
            if q.get("$expand") != "Details":
                return self._send(400, {"message": "no details asked"})
            rows = Fake.bills
            f = q.get("$filter")
            if f:
                day = f.split("'")[1][:10]
                rows = [b for b in rows if b["Date"]["value"][:10] >= day]
            return self._send(200, rows[skip:skip + top])
        self._send(404, {})


@pytest.fixture
def fake(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)
    monkeypatch.setattr(policy, "_cache", {})
    Fake.log, Fake.bills, Fake.sessions, Fake.no_list = [], bills(), 0, False
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}/Site"
    srv.shutdown()
    srv.server_close()


def client(fake, **kw):
    kw.setdefault("user", "apiuser")
    kw.setdefault("password", "pw-123")
    kw.setdefault("tenant", "Pretend")
    kw.setdefault("branch", "")
    return acu.Client(url=fake, **kw)


class Store:
    def __init__(self):
        self.recs, self.settings = {}, {}

    def list(self, coll):
        return [dict(r) for r in self.recs.values()]

    def save_record(self, coll, rec):
        rec = dict(rec)
        rec.setdefault("_id", f"c{len(self.recs) + 1}")
        self.recs[rec["_id"]] = rec
        return rec

    def setting(self, key, default=None):
        return self.settings.get(key, default)

    def set_setting(self, key, value):
        self.settings[key] = value


def test_address_is_tidied():
    assert acu.clean_url("pretend.acumatica.com/") == \
        "https://pretend.acumatica.com"
    assert acu.clean_url("https://erp.example.com/Site/Frames/Login.aspx"
                         "?ReturnUrl=x") == "https://erp.example.com/Site"
    assert acu.clean_url("https://erp.example.com/Site/Main?ScreenId=1") \
        == "https://erp.example.com/Site"
    assert acu.clean_url("") == ""


def test_sign_in_and_out(fake):
    with pytest.raises(LinkError, match="address"):
        acu.Client(url="", user="a", password="b", tenant="",
                   branch="").login()
    with pytest.raises(LinkError, match="user name and password"):
        client(fake, password="").login()
    with pytest.raises(LinkError, match="didn't accept the sign-in.*Invalid "
                       "credentials"):
        client(fake, password="wrong").login()
    c = client(fake)
    with pytest.raises(LinkError, match="Sign in"):
        c.projects()
    with c:
        assert Fake.sessions == 1
        assert c.version() == "24.200.001"       # the newest Default
        assert c.projects() == [{"id": "ANNEX", "name": "Annex"},
                                {"id": "FIRE9", "name": "Fire Station 9"}]
    assert Fake.sessions == 0                    # the seat is given back
    # signed out even when a read fails
    with pytest.raises(ZeroDivisionError):
        with client(fake):
            1 / 0
    assert Fake.sessions == 0


def test_a_site_that_lists_no_versions_uses_the_fallback(fake):
    Fake.no_list = True
    with client(fake) as c:
        assert c.version() == acu.FALLBACK_VERSION
        assert len(c.projects()) == 2


def test_costs_come_in_once_then_update(fake):
    with client(fake) as c:
        rows, notes = c.cost_rows("fire9")
    # 450 bills over three pages + the sub's line + the debit adjustment;
    # another project's line, the non-project line, the bill on hold and
    # the prepayment stay out
    assert len(rows) == 452
    assert "1 line(s) for this project are on bills not released" in notes[0]
    store = Store()
    res = acctlink.bring_in(store, rows, "Acumatica")
    assert res["added"] == 452 and not res["problems"]
    by = {r["link_key"]: r for r in store.recs.values()}
    first = by["acu:Pretend:Bill:000001:d-1"]
    assert first["cost_code"] == "03-300" and first["amount"] == 101.0
    assert first["vendor"] == "MADEUPSUP" and first["invoice"] == "INV-1"
    assert first["quantity"] == 4.0 and first["unit"] == "CY"
    assert first["date"] == "2026-11-02" and first["source"] == "Acumatica"
    sub = by["acu:Pretend:Bill:900001:d-1"]
    assert sub["cost_code"] == "DRYWALL"         # 0000 isn't a cost code
    assert sub["category"] == "Subcontractor"
    assert sub["description"] == "Drywall draw 1"
    assert by["acu:Pretend:Debit Adj.:900002:d-1"]["amount"] == -50.0

    with client(fake) as c:
        res = acctlink.bring_in(store, c.cost_rows("FIRE9")[0], "Acumatica")
    assert (res["added"], res["updated"], res["same"]) == (0, 0, 452)

    Fake.bills[0]["Details"][0]["Amount"] = v(900)
    Fake.bills[-2]["Status"] = v("Open")          # the held bill released
    with client(fake) as c:
        rows, notes = c.cost_rows("FIRE9")
    res = acctlink.bring_in(store, rows, "Acumatica")
    assert (res["added"], res["updated"]) == (1, 1) and not notes
    assert res["total"] == 777 + (900 - 101)
    assert Fake.sessions == 0


def test_since_and_no_lines_for_the_project(fake):
    with client(fake) as c:
        rows, _ = c.cost_rows("FIRE9", since="2026-12-01")
        assert len(rows) == 2
        rows, notes = c.cost_rows("ANNEX")
    assert rows == [] and "none for this project" in notes[0]
    f = [g[2].get("$filter") for g in Fake.log
         if g[0] == "GET" and g[1].endswith("/Bill")]
    assert f[0] == "Date ge datetimeoffset'2026-12-01T00:00:00+00:00'"


def test_it_only_reads(fake):
    with client(fake) as c:
        c.projects()
        c.cost_rows("FIRE9", since="2026-12-01")
    posts = [p[1] for p in Fake.log if p[0] == "POST"]
    assert posts == ["/Site/entity/auth/login", "/Site/entity/auth/logout"]


def test_password_is_kept_encrypted_or_not_at_all(fake):
    c = client(fake)
    c.save_keys()
    again = acu.Client()
    assert (again.url, again.user, again.tenant) == (fake, "apiuser",
                                                     "Pretend")
    assert again.password == "pw-123"
    with again:
        assert len(again.projects()) == 2
    c.save_keys(keep_password=False)
    assert acu.Client().password == ""


def test_plain_http_is_refused_off_this_computer():
    c = acu.Client(url="http://erp.example.com/Site", user="u",
                   password="p", tenant="", branch="")
    with pytest.raises(LinkError, match="https://"):
        c.login()


def test_it_switch(fake, monkeypatch):
    monkeypatch.setattr(policy, "allowed", lambda cat: cat != "accounting")
    with pytest.raises(policy.Blocked):
        client(fake).login()
    assert not Fake.log
