"""Live Xero link and the Gusto payroll report, against a pretend Xero on
this computer and made-up report files. Made-up organisation, keys and
costs; the real Xero was never called."""
import base64
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import acct_gusto as gusto, acct_xero as xero        # noqa: E402
from app import acctlink, policy, settings                     # noqa: E402
from app.acctlink import LinkError                             # noqa: E402

TENANT = "aaaa-tenant-1"
JOB = "tc-1|Smith Kitchen"


def _bill(i, option="Smith Kitchen", status="AUTHORISED", amount=100.0,
          date="2026-11-05", inclusive=False):
    return {"Type": "ACCPAY", "InvoiceID": f"inv-{i}",
            "InvoiceNumber": f"B-{i}", "Status": status,
            "DateString": date + "T00:00:00",
            "Date": "/Date(1730764800000+0000)/",
            "LineAmountTypes": "Inclusive" if inclusive else "Exclusive",
            "Contact": {"Name": "Made-Up Lumber"},
            "LineItems": [
                {"LineItemID": f"l-{i}-1", "Description": f"Studs {i}",
                 "Quantity": 2, "LineAmount": amount, "TaxAmount": 10.0,
                 "AccountCode": "500", "ItemCode": "",
                 "Tracking": [{"TrackingCategoryID": "tc-1", "Name": "Job",
                               "Option": option}]},
                {"LineItemID": f"l-{i}-2", "Description": "Shop rags",
                 "Quantity": 1, "LineAmount": 5.0, "AccountCode": "600",
                 "Tracking": []}]}


def _data():
    bills = [_bill(i, amount=10.0 + i) for i in range(1, 151)]  # 2 pages
    bills += [_bill(900, status="DRAFT"), _bill(901, option="Other Job"),
              _bill(902, amount=110.0, inclusive=True, date="2026-12-03")]
    return {
        "TrackingCategories": [
            {"TrackingCategoryID": "tc-1", "Name": "Job", "Status": "ACTIVE",
             "Options": [{"Name": "Smith Kitchen", "Status": "ACTIVE"},
                         {"Name": "Other Job", "Status": "ACTIVE"},
                         {"Name": "Old Job", "Status": "ARCHIVED"}]}],
        "Accounts": [{"Code": "500", "Name": "06 10 00 Rough Carpentry"},
                     {"Code": "600", "Name": "Office Supplies"},
                     {"Code": "510", "Name": "Equipment Rental"}],
        "Invoices": bills,
        "BankTransactions": [
            {"Type": "SPEND", "BankTransactionID": "bt-1",
             "Status": "AUTHORISED", "Reference": "CARD 4411",
             "DateString": "2026-12-04T00:00:00",
             "Contact": {"Name": "Rent-A-Lift"},
             "LineItems": [{"LineItemID": "bl-1", "LineAmount": 310.5,
                            "AccountCode": "510", "Description": "Lift",
                            "Tracking": [{"TrackingCategoryID": "tc-1",
                                          "Option": "Smith Kitchen"}]}]},
            {"Type": "SPEND", "BankTransactionID": "bt-2",
             "Status": "DELETED", "DateString": "2026-12-04T00:00:00",
             "LineItems": [{"LineAmount": 999, "Tracking": [
                 {"TrackingCategoryID": "tc-1",
                  "Option": "Smith Kitchen"}]}]}]}


class Fake(BaseHTTPRequestHandler):
    log, data = [], {}
    access, refresh = "tok-1", "ref-1"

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
        want = "Basic " + base64.b64encode(b"cid:s3cret").decode()
        if self.headers.get("Authorization") != want:
            return self._json(401, {"error": "invalid_client"})
        if form.get("grant_type") == "authorization_code":
            if form.get("code") != "CODE123" or \
                    form.get("redirect_uri") != xero.REDIRECT:
                return self._json(400, {"error": "invalid_grant"})
        elif form.get("refresh_token") != Fake.refresh:
            return self._json(400, {"error": "invalid_grant"})
        n = int(Fake.access.split("-")[1]) + 1
        Fake.access, Fake.refresh = f"tok-{n}", f"ref-{n}"   # rotates
        self._json(200, {"access_token": Fake.access, "expires_in": 1800,
                         "refresh_token": Fake.refresh})

    def do_GET(self):
        u = urlsplit(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        Fake.log.append(("GET", u.path, q))
        if self.headers.get("Authorization") != f"Bearer {Fake.access}":
            return self._json(401, {"Title": "Unauthorized"})
        if u.path == "/connections":
            return self._json(200, [
                {"tenantId": TENANT, "tenantName": "Pretend Builders",
                 "tenantType": "ORGANISATION"},
                {"tenantId": "practice", "tenantName": "A Practice",
                 "tenantType": "PRACTICE"}])
        if self.headers.get("xero-tenant-id") != TENANT:
            return self._json(403, {"Detail": "no tenant"})
        key = u.path.rsplit("/", 1)[-1]
        rows = Fake.data.get(key)
        if rows is None:
            return self._json(404, {})
        if key in ("Invoices", "BankTransactions"):
            where = q.get("where", "")
            if "DateTime(" in where:
                y, m, d = where.split("DateTime(")[1].rstrip(")").split(",")
                day = f"{int(y):04d}-{int(m):02d}-{int(d):02d}"
                rows = [r for r in rows if r["DateString"][:10] >= day]
            page = int(q.get("page", 1))
            rows = rows[(page - 1) * 100:page * 100]
        self._json(200, {key: rows})


@pytest.fixture
def fake(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)
    monkeypatch.setattr(policy, "_cache", {})
    Fake.log, Fake.data = [], _data()
    Fake.access, Fake.refresh = "tok-1", "ref-1"
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()


def client(fake, **kw):
    kw.setdefault("client_id", "cid")
    kw.setdefault("secret", "s3cret")
    kw.setdefault("tokens", {})
    return xero.Client(redirect=xero.REDIRECT,
                       hosts=(fake + "/identity/connect/authorize",
                              fake + "/connect/token", fake), **kw)


def landed(c, code="CODE123"):
    state = parse_qs(urlsplit(c.authorize_url()).query)["state"][0]
    return f"{xero.REDIRECT}?code={code}&scope=x&state={state}"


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

    def setting(self, k):
        return self.settings.get(k)

    def set_setting(self, k, v):
        self.settings[k] = v


def test_sign_in_asks_the_granular_scopes(fake):
    c = client(fake)
    q = parse_qs(urlsplit(c.authorize_url()).query)
    assert q["scope"][0] == xero.SCOPE
    assert "accounting.invoices.read" in xero.SCOPE
    assert q["redirect_uri"][0] == xero.REDIRECT
    with pytest.raises(LinkError, match="code="):
        c.finish("http://localhost:5050/callback?scope=x")
    with pytest.raises(acctlink.SignInRefused, match="transactions.read"):
        c.finish("http://localhost:5050/callback?error=invalid_scope")
    assert c.finish(landed(c))
    assert c.signed_in and c.tenant == TENANT
    assert c.tenant_name == "Pretend Builders"
    assert [o["id"] for o in c.tokens["orgs"]] == [TENANT]   # no practice


def test_wrong_keys_are_said_plainly(fake):
    c = client(fake, secret="nope")
    with pytest.raises(acctlink.SignInRefused, match="Client Secret"):
        c.finish(landed(c))


def test_jobs_are_the_tracking_options(fake):
    c = client(fake)
    c.finish(landed(c))
    assert [j["name"] for j in c.jobs()] == ["Job: Other Job",
                                            "Job: Smith Kitchen"]


def test_costs_come_in_once_then_update(fake):
    c = client(fake)
    c.finish(landed(c))
    rows, notes = c.cost_rows(JOB)
    assert not notes
    # 150 bills over two pages + the tax-inclusive bill + the spend; the
    # draft, the other job, the untracked lines and the deleted spend stay
    # out
    assert len(rows) == 150 + 1 + 1
    store = Store()
    res = acctlink.bring_in(store, rows, "Xero")
    assert res["added"] == 152 and not res["problems"]
    by = {r["link_key"]: r for r in store.recs.values()}
    first = by["xero:bill:inv-1:l-1-1"]
    assert first["cost_code"] == "06 10 00" and first["amount"] == 11.0
    assert first["vendor"] == "Made-Up Lumber" and first["invoice"] == "B-1"
    assert first["date"] == "2026-11-05" and first["quantity"] == 2.0
    assert by["xero:bill:inv-902:l-902-1"]["amount"] == 100.0  # tax out
    lift = by["xero:spend:bt-1:bl-1"]
    assert lift["category"] == "Equipment" and lift["amount"] == 310.5
    assert lift["invoice"] == "CARD 4411"
    # again: nothing twice; then a change in Xero is brought up to date
    res = acctlink.bring_in(store, c.cost_rows(JOB)[0], "Xero")
    assert (res["added"], res["updated"]) == (0, 0)
    Fake.data["Invoices"][0]["LineItems"][0]["LineAmount"] = 500
    res = acctlink.bring_in(store, c.cost_rows(JOB)[0], "Xero")
    assert (res["added"], res["updated"]) == (0, 1)


def test_since_and_nothing_marked(fake):
    c = client(fake)
    c.finish(landed(c))
    rows, _n = c.cost_rows(JOB, since="2026-12-01")
    assert len(rows) == 2
    assert any("DateTime(2026, 12, 1)" in g[2].get("where", "")
               for g in Fake.log if g[0] == "GET")
    for b in Fake.data["Invoices"]:
        b["LineItems"][0]["Tracking"] = []
    Fake.data["BankTransactions"] = []
    rows, notes = c.cost_rows(JOB)
    assert rows == [] and "tracking option" in notes[0]


def test_refresh_token_rotates_and_is_kept(fake):
    c = client(fake)
    c.finish(landed(c))
    old = c.tokens["refresh_token"]
    c.tokens["expires"] = 0
    c.jobs()
    assert c.tokens["refresh_token"] != old
    assert c.tokens["refresh_token"] == Fake.refresh
    Fake.refresh = "gone"
    c.tokens["expires"] = 0
    with pytest.raises(LinkError, match="Sign in again"):
        c.jobs()
    assert not c.signed_in


def test_it_only_reads(fake):
    c = client(fake)
    c.finish(landed(c))
    c.cost_rows(JOB)
    assert {m for m, p, _q in Fake.log if p != "/connect/token"} == {"GET"}


def test_keys_are_kept_encrypted_not_in_plain_settings(fake):
    c = client(fake)
    c.save_keys()
    c.finish(landed(c))
    again = xero.Client(hosts=(fake, fake + "/connect/token", fake))
    assert again.secret == "s3cret" and again.signed_in


def test_it_switch(fake, monkeypatch):
    c = client(fake)
    monkeypatch.setattr(policy, "_cache", {"DisableAccountingLinks": True})
    with pytest.raises(policy.Blocked):
        c.finish(landed(c))
    assert "api.xero.com" in policy.NETWORK["accounting"][1]


def test_xero_dates():
    assert xero.xero_date({"DateString": "2026-12-01T00:00:00"}) == \
        "2026-12-01"
    assert xero.xero_date({"Date": "/Date(1796083200000+0000)/"}) == \
        "2026-12-01"


# ---- Gusto payroll report --------------------------------------------------

JOURNAL = """Payroll Journal,,,,,,,
Pretend Builders LLC,,,,,,,
,,,,,,,
Check Date,Employee,Department,Total Hours,Gross Pay,Employer Taxes,Company Contributions,SSN
12/05/2026,Alex Tester,Smith Kitchen,40,"1,200.00",95.50,50.00,000-00-0000
12/05/2026,Alex Tester,Smith Kitchen,4,150.00,11.00,,000-00-0000
12/05/2026,Robin Sample,Other Job,38,"1,100.00",88.00,40.00,000-00-0001
12/12/2026,Alex Tester,Smith Kitchen,36,"1,080.00",86.00,50.00,000-00-0000
Totals,,,,"3,530.00",,,
"""


def test_gusto_report_rows_for_a_project():
    rep = gusto.read(JOURNAL)
    assert rep["projects"] == ["Other Job", "Smith Kitchen"]
    assert rep["ignored"] == ["SSN"]
    rows, notes = gusto.cost_rows(rep, "Smith Kitchen", "01 31 00")
    assert [(r[0], r[1], r[4], r[7]) for r in rows] == [
        ("2026-12-05", "Alex Tester", "1506.50", "44"),
        ("2026-12-12", "Alex Tester", "1216.00", "36")]
    assert rows[0][2] == "01 31 00" and rows[0][3] == "Labor"
    assert "SSN" in notes[-1]
    gross, _n = gusto.cost_rows(rep, "Smith Kitchen", employer=False)
    assert [r[4] for r in gross] == ["1350.00", "1080.00"]
    every, _n = gusto.cost_rows(rep, "")
    assert len(every) == 3
    store = Store()
    res = acctlink.bring_in(store, rows, "Gusto")
    assert res["added"] == 2 and not res["problems"]
    rec = next(iter(store.recs.values()))
    assert rec["category"] == "Labor" and rec["quantity"] == 44.0
    # the same file again: nothing twice
    res = acctlink.bring_in(store, gusto.cost_rows(rep, "Smith Kitchen",
                                                   "01 31 00")[0], "Gusto")
    assert (res["added"], res["updated"]) == (0, 0)


def test_gusto_first_and_last_names_and_not_a_report():
    rep = gusto.read("Pay Date,First Name,Last Name,Gross Earnings\n"
                     "2026-12-05,Pat,Example,900\n")
    rows, notes = gusto.cost_rows(rep)
    assert rows[0][1] == "Pat Example" and rows[0][4] == "900.00"
    assert "gross pay only" in notes[-1]
    with pytest.raises(gusto.GustoError, match="Payroll Journal"):
        gusto.read("Name,Phone\nA,1\n")


def test_xero_and_gusto_in_the_window(qtbot, fake, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox, QWidget

    from app import acct_link_ui as ui
    said = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: said.append(a[2]))

    class Center(QWidget):
        home_dirty = False
        shown = None

        def show_tool(self, key):
            self.shown = key
    c = Center()
    qtbot.addWidget(c)
    c.store = Store()
    opened = []
    dlg = ui.AccountingLinkDialog(c, xero_client=client(fake),
                                  jobcost_sources=[], open_url=opened.append)
    qtbot.addWidget(dlg)
    names = [dlg.system.itemText(i) for i in range(dlg.system.count())]
    assert names[3:] == ["Xero", "Gusto payroll (report file)"]
    dlg.system.setCurrentIndex(3)
    p = dlg.pages["xero"]
    url = p.open_sign_in()
    assert opened == [url]
    state = parse_qs(urlsplit(url).query)["state"][0]
    p.pasted.setText(f"{xero.REDIRECT}?code=CODE123&state={state}")
    assert p.finish_sign_in() is True
    assert "Pretend Builders" in p.state.text() and p.job.count() == 2
    p.job.setCurrentIndex(p.job.findData(JOB))
    res = dlg.bring_in()
    assert res["added"] == 152 and c.shown == "cost"
    assert c.store.settings["acctlink"]["system"] == "xero"
    # Gusto
    dlg.system.setCurrentIndex(4)
    g = dlg.pages["gusto"]
    assert dlg.bring_in() is None and "report file first" in said[-1]
    f = tmp_path / "journal.csv"
    f.write_text(JOURNAL, encoding="utf-8")
    g.choose(str(f))
    assert g.project.count() == 3
    g.project.setCurrentIndex(g.project.findData("Smith Kitchen"))
    res = dlg.bring_in()
    assert res["added"] == 2 and "from Gusto" in dlg.result.text()
