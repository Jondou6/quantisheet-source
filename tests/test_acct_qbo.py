"""Live QuickBooks Online link, against a pretend QuickBooks on this
computer. Made-up company, customers, keys and costs; the real service
was never called."""
import base64
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import acct_qbo as qbo, acctlink, policy, settings   # noqa: E402
from app.acctlink import LinkError                            # noqa: E402

REALM = "4620816365"
CUSTOMERS = [
    {"Id": "10", "FullyQualifiedName": "Test Owner LLC", "Active": True},
    {"Id": "11", "FullyQualifiedName": "Test Owner LLC:Fire Station 9",
     "ParentRef": {"value": "10"}, "IsProject": True},
    {"Id": "12", "FullyQualifiedName": "Test Owner LLC:Fire Station 9:"
     "Change Orders", "ParentRef": {"value": "11"}},
    {"Id": "20", "FullyQualifiedName": "Someone Else"}]


def _line(n, amount, customer, item=None, account=None, cls=None, qty=None,
          desc=""):
    if item:
        d = {"ItemRef": {"name": item}, "CustomerRef": {"value": customer},
             "AccountRef": {"name": "COGS"}}
        if qty:
            d["Qty"] = qty
        key = "ItemBasedExpenseLineDetail"
    else:
        d = {"AccountRef": {"name": account or "Job Expenses"},
             "CustomerRef": {"value": customer}}
        key = "AccountBasedExpenseLineDetail"
    if cls:
        d["ClassRef"] = {"name": cls}
    if not customer:
        d.pop("CustomerRef")
    return {"Id": str(n), "Amount": amount, "Description": desc,
            "DetailType": key, key: d}


def _data():
    bills = [{"Id": str(100 + i), "TxnDate": "2026-11-%02d" % (i % 28 + 1),
              "DocNumber": f"INV-{i}", "VendorRef": {"name": "Made-Up Supply"},
              "Line": [_line(1, 10.0 + i, "11",
                             item="03 30 00 Concrete", qty=2,
                             desc=f"Load {i}")]}
             for i in range(1, 1003)]                   # two pages
    bills.append({"Id": "5000", "TxnDate": "2026-12-01", "DocNumber": "S-1",
                  "VendorRef": {"name": "Pretend Subs Inc"},
                  "Line": [_line(1, 2500, "12", account="Subcontractors",
                                 cls="09 29 00 Drywall", desc="CO 1 board"),
                           _line(2, 400, "20", account="Job Expenses"),
                           _line(3, 99, "", account="Office Supplies"),
                           {"Id": "4", "Amount": 2999,
                            "DetailType": "SubTotalLineDetail"}]})
    return {
        "Customer": list(CUSTOMERS),
        "Bill": bills,
        "Purchase": [
            {"Id": "7", "TxnDate": "2026-12-02", "PaymentType": "Check",
             "EntityRef": {"name": "Rent-A-Lift"}, "DocNumber": "1042",
             "Line": [_line(1, 310.5, "11", account="Equipment Rental")]},
            {"Id": "8", "TxnDate": "2026-12-03", "PaymentType": "CreditCard",
             "Credit": True, "EntityRef": {"name": "Rent-A-Lift"},
             "Line": [_line(1, 10.5, "11", account="Equipment Rental")]}],
        "VendorCredit": [
            {"Id": "9", "TxnDate": "2026-12-04",
             "VendorRef": {"name": "Made-Up Supply"}, "DocNumber": "CR-1",
             "Line": [_line(1, 50, "11", item="03 30 00 Concrete")]}],
        "Item": [
            {"Id": "1", "Name": "2x4x8 SPF stud", "Sku": "LBR-248",
             "Type": "NonInventory", "PurchaseCost": 3.87,
             "PurchaseDesc": "2x4-8 stud, made-up price",
             "ParentRef": {"name": "Lumber"}},
            {"Id": "2", "Name": "Design hours", "Type": "Service"},
            {"Id": "3", "Name": "Lumber", "Type": "Category"}]}


class Fake(BaseHTTPRequestHandler):
    log = []
    data = {}
    access = "tok-1"
    refresh = "ref-1"
    die = False                      # access token stops working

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
        form = {k: v[0] for k, v in parse_qs(self.rfile.read(int(
            self.headers.get("Content-Length") or 0)).decode()).items()}
        Fake.log.append(("POST", self.path, form))
        if self.path != "/oauth2/v1/tokens/bearer":
            return self._json(404, {})
        want = "Basic " + base64.b64encode(b"cid:s3cret").decode()
        if self.headers.get("Authorization") != want:
            return self._json(401, {"error": "invalid_client"})
        if form.get("grant_type") == "authorization_code":
            if form.get("code") != "CODE123" or \
                    form.get("redirect_uri") != qbo.PLAYGROUND:
                return self._json(400, {"error": "invalid_grant",
                                        "error_description":
                                        "Invalid authorization code"})
        elif form.get("refresh_token") != Fake.refresh:
            return self._json(400, {"error": "invalid_grant"})
        else:
            n = int(Fake.access.split("-")[1]) + 1
            Fake.access, Fake.refresh = f"tok-{n}", f"ref-{n}"
            Fake.die = False
        self._json(200, {"access_token": Fake.access, "token_type": "bearer",
                         "refresh_token": Fake.refresh, "expires_in": 3600,
                         "x_refresh_token_expires_in": 8726400})

    def do_GET(self):
        u = urlsplit(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        Fake.log.append(("GET", u.path, q))
        if Fake.die or self.headers.get("Authorization") != \
                f"Bearer {Fake.access}":
            return self._json(401, {"fault": {"error": [
                {"message": "AuthenticationFailed"}]}})
        base = f"/v3/company/{REALM}"
        if q.get("minorversion") != str(qbo.MINOR):
            return self._json(400, {"Fault": {"Error": [
                {"Message": "no minorversion"}]}})
        if u.path == f"{base}/companyinfo/{REALM}":
            return self._json(200, {"CompanyInfo": {
                "CompanyName": "Pretend Builders Sandbox"}})
        if u.path != f"{base}/query":
            return self._json(404, {})
        words = q["query"].split()
        entity = words[3]
        start = int(words[words.index("STARTPOSITION") + 1])
        most = int(words[words.index("MAXRESULTS") + 1])
        rows = Fake.data.get(entity, [])
        if "TxnDate" in words:
            day = words[words.index("TxnDate") + 2].strip("'")
            rows = [r for r in rows if r["TxnDate"] >= day]
        page = rows[start - 1:start - 1 + most]
        self._json(200, {"QueryResponse": {entity: page} if page else {},
                         "time": "2026-12-10T00:00:00Z"})


@pytest.fixture
def fake(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)
    monkeypatch.setattr(policy, "_cache", {})
    Fake.log, Fake.data = [], _data()
    Fake.access, Fake.refresh, Fake.die = "tok-1", "ref-1", False
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()


def client(fake, **kw):
    kw.setdefault("client_id", "cid")
    kw.setdefault("secret", "s3cret")
    kw.setdefault("tokens", {})
    return qbo.Client(sandbox=True, redirect=qbo.PLAYGROUND,
                      hosts=(fake + "/connect/oauth2",
                             fake + "/oauth2/v1/tokens/bearer", fake), **kw)


def landed(c, code="CODE123", realm=REALM):
    state = parse_qs(urlsplit(c.authorize_url()).query)["state"][0]
    return (f"{qbo.PLAYGROUND}?code={code}&state={state}&realmId={realm}")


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


def test_sign_in_address_and_pasted_address(fake):
    c = client(fake)
    q = parse_qs(urlsplit(c.authorize_url()).query)
    assert q["client_id"] == ["cid"] and q["response_type"] == ["code"]
    assert q["scope"] == [qbo.SCOPE]
    assert q["redirect_uri"] == [qbo.PLAYGROUND] and q["state"][0]
    assert not c.signed_in
    with pytest.raises(LinkError, match="whole address"):
        c.finish("")
    with pytest.raises(LinkError, match="works once"):
        c.finish(landed(c, code="WRONG"))
    with pytest.raises(LinkError, match="wasn't allowed"):
        c.finish(qbo.PLAYGROUND + "?error=access_denied&state=x")
    old = landed(c)
    c.authorize_url()                          # a newer sign-in started
    with pytest.raises(LinkError, match="earlier sign-in"):
        c.finish(old)
    assert c.finish(landed(c)) and c.signed_in and c.realm == REALM
    assert c.company_name() == "Pretend Builders Sandbox"
    # a bare code needs the Company ID typed
    c2 = client(fake)
    with pytest.raises(LinkError, match="Company ID"):
        c2.finish("CODE123")
    assert c2.finish("CODE123", REALM)


def test_wrong_keys_are_said_plainly(fake):
    c = client(fake, secret="nope")
    with pytest.raises(LinkError, match="Client ID and Client Secret"):
        c.finish(landed(c))
    with pytest.raises(LinkError, match="Client ID first"):
        client(fake, client_id="").authorize_url()


def test_refresh_token_from_the_playground(fake):
    c = client(fake)
    with pytest.raises(LinkError):
        c.use_refresh_token("bad-token", REALM)
    assert not c.signed_in
    assert c.use_refresh_token("ref-1", REALM)
    assert c.signed_in and c.tokens["refresh_token"] == "ref-2"
    assert len(c.jobs()) == 4


def test_jobs_and_family(fake):
    c = client(fake)
    c.finish(landed(c))
    jobs = c.jobs()
    assert [j["name"] for j in jobs][:2] == ["Someone Else",
                                            "Test Owner LLC"]
    assert next(j for j in jobs if j["id"] == "11")["project"]
    assert qbo.family("11", jobs) == {"11", "12"}
    assert qbo.family("10", jobs) == {"10", "11", "12"}


def test_costs_come_in_once_then_update(fake):
    c = client(fake)
    c.finish(landed(c))
    rows, notes = c.cost_rows("11")
    assert not notes
    # 1002 bills (two pages) + the sub's line under a sub-customer + the
    # check + the card refund + the vendor credit; other customers' and
    # office lines and the subtotal line stay out
    assert len(rows) == 1002 + 1 + 1 + 1 + 1
    store = Store()
    res = acctlink.bring_in(store, rows, "QuickBooks")
    assert res["added"] == 1006 and res["updated"] == 0
    assert not res["problems"]
    by = {r["link_key"]: r for r in store.recs.values()}
    first = by[f"qbo:{REALM}:Bill:101:1"]
    assert first["cost_code"] == "03 30 00" and first["amount"] == 11.0
    assert first["vendor"] == "Made-Up Supply"
    assert first["invoice"] == "INV-1" and first["quantity"] == 2.0
    assert first["status"] == "Approved" and first["source"] == "QuickBooks"
    assert first["category"] == "Material"
    sub = by[f"qbo:{REALM}:Bill:5000:1"]
    assert sub["cost_code"] == "09 29 00" and sub["amount"] == 2500.0
    assert sub["category"] == "Subcontractor"
    lift = by[f"qbo:{REALM}:Purchase:7:1"]
    assert lift["cost_code"] == "Equipment Rental"
    assert lift["category"] == "Equipment" and lift["amount"] == 310.5
    assert by[f"qbo:{REALM}:Purchase:8:1"]["amount"] == -10.5
    assert by[f"qbo:{REALM}:VendorCredit:9:1"]["amount"] == -50.0
    total = sum(r["amount"] for r in store.recs.values())
    assert round(total, 2) == round(
        sum(10 + i for i in range(1, 1003)) + 2500 + 310.5 - 10.5 - 50, 2)

    # again: nothing twice
    res = acctlink.bring_in(store, c.cost_rows("11")[0], "QuickBooks")
    assert (res["added"], res["updated"], res["same"]) == (0, 0, 1006)

    # a bill corrected in QuickBooks, and a new one
    Fake.data["Bill"][0]["Line"][0]["Amount"] = 500
    Fake.data["Bill"].append({
        "Id": "6000", "TxnDate": "2026-12-09", "DocNumber": "N-1",
        "VendorRef": {"name": "Made-Up Supply"},
        "Line": [_line(1, 75, "11", item="03 30 00 Concrete")]})
    res = acctlink.bring_in(store, c.cost_rows("11")[0], "QuickBooks")
    assert (res["added"], res["updated"]) == (1, 1)
    assert res["total"] == 75 + (500 - 11)
    assert len(store.recs) == 1007
    assert "1 cost(s) added, 1 brought up to date" in \
        acctlink.summary(res, "QuickBooks")


def test_since_and_code_from_and_none_marked(fake):
    c = client(fake)
    c.finish(landed(c))
    rows, _ = c.cost_rows("11", since="2026-12-01")
    assert len(rows) == 4
    rows, _ = c.cost_rows("11", since="2026-12-01", code_from="account")
    assert {r[2] for r in rows} == {"Subcontractors", "Equipment Rental",
                                    "COGS"}
    assert rows[0][2] == "Subcontractors"
    rows, notes = c.cost_rows("20", since="2026-12-05")
    assert rows == [] and not notes
    Fake.data["Customer"].append({"Id": "30", "FullyQualifiedName": "Empty"})
    rows, notes = c.cost_rows("30")
    assert rows == [] and "none marked for this customer" in notes[0]


def test_sign_in_renews_itself_and_ends_plainly(fake):
    c = client(fake)
    c.finish(landed(c))
    Fake.die = True                         # the hour ran out
    assert len(c.jobs()) == 4               # renewed quietly, asked again
    assert c.tokens["refresh_token"] == "ref-2"
    Fake.die, Fake.refresh = True, "revoked"
    with pytest.raises(LinkError, match="has ended"):
        c.jobs()
    assert not c.signed_in


def test_items_become_a_price_list(fake, tmp_path):
    from app.estimating import supplier_prices as sp
    c = client(fake)
    c.finish(landed(c))
    items, blank = c.items()
    assert blank == 1 and len(items) == 1          # the Category isn't one
    assert items[0] == {"sku": "LBR-248", "desc": "2x4-8 stud, made-up "
                        "price", "unit": "", "price": "3.87", "pack": "1",
                        "category": "Lumber"}
    pl = qbo.price_list(items, "Pretend Builders")
    out = sp.save(pl, str(tmp_path / "qb-items.json"))
    again = sp.load(out)
    assert again["supplier"] == "QuickBooks items (Pretend Builders)"
    assert sp.find(again, sku="LBR-248")["price"] == "3.87"


def test_it_only_reads(fake):
    c = client(fake)
    c.finish(landed(c))
    c.jobs()
    c.cost_rows("11", since="2026-12-01")
    c.items()
    posts = [p for p in Fake.log if p[0] == "POST"]
    assert posts and all(p[1] == "/oauth2/v1/tokens/bearer" for p in posts)


def test_keys_are_kept_encrypted_not_in_plain_settings(fake):
    hosts = (fake + "/connect/oauth2", fake + "/oauth2/v1/tokens/bearer",
             fake)
    c = qbo.Client(client_id="cid", secret="s3cret", sandbox=True,
                   redirect=qbo.PLAYGROUND, tokens={}, hosts=hosts)
    c.save_keys()
    c.finish(landed(c))
    again = qbo.Client(hosts=hosts)
    assert again.client_id == "cid" and again.secret == "s3cret"
    assert again.sandbox and again.signed_in and again.realm == REALM
    assert len(again.jobs()) == 4
    again.sign_out()
    assert not qbo.Client(hosts=hosts).signed_in


def test_it_switch(fake, monkeypatch):
    assert policy.NETWORK["accounting"][0] == "DisableAccountingLinks"
    assert "DisableAccountingLinks" in policy.SETTINGS
    for host in ("appcenter.intuit.com", "oauth.platform.intuit.com",
                 "quickbooks.api.intuit.com",
                 "sandbox-quickbooks.api.intuit.com"):
        assert host in policy.NETWORK["accounting"][1]
    monkeypatch.setattr(policy, "allowed", lambda cat: cat != "accounting")
    c = client(fake)
    with pytest.raises(policy.Blocked):
        c.finish(landed(c))
    assert not any(p[0] == "POST" for p in Fake.log)


def test_code_and_category_guessing():
    assert acctlink.leading_code("03 30 00 Concrete") == "03 30 00"
    assert acctlink.leading_code("Job Costs:033000 Concrete") == "033000"
    assert acctlink.leading_code("3-100 Footings") == "3-100"
    assert acctlink.leading_code("Concrete") == ""
    assert acctlink.leading_code("2024 Truck") == ""
    assert acctlink.pick_code({"item": "Rebar", "class": "03 20 00 Rebar",
                               "account": "COGS"}) == "03 20 00"
    assert acctlink.pick_code({"item": "Rebar", "class": "03 20 00 Rebar",
                               "account": "COGS"}, "item") == "Rebar"
    assert acctlink.pick_code({"item": "", "class": "",
                               "account": "Job Costs:Permits"}) == "Permits"
    assert acctlink.guess_category("Subcontractors") == "Subcontractor"
    assert acctlink.guess_category("Direct Labor") == "Labor"
    assert acctlink.guess_category("Permits") == "Other"
