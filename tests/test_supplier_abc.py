"""Live ABC Supply prices, against a pretend ABC Supply on this
computer. Made-up account, branch, items and prices; the real service
was never called."""
import base64
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import policy, settings, supplier_abc as abc          # noqa: E402
from app.acctlink import LinkError                             # noqa: E402

CATALOG = {f"02TEST{i:03d}": {"desc": f"Made-up shingle {i}", "uoms":
                              ["BD", "SQ"], "price": 30 + i}
           for i in range(1, 121)}
CATALOG["COIL24"] = {"desc": "Made-up trim coil", "uoms": ["RL"],
                     "price": 99, "dim": True}
CATALOG["NOPRICE1"] = {"desc": "Made-up vent, no price", "uoms": ["EA"],
                       "price": 0}
CATALOG["OLD1"] = {"desc": "Made-up shingle retired", "uoms": ["BD"],
                   "price": 5, "status": "Inactive"}


class Fake(BaseHTTPRequestHandler):
    log = []
    tokens = 0
    prices = {}
    expire = False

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
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if self.path == "/oauth2/x/v1/token":
            form = {k: v[0] for k, v in parse_qs(raw.decode()).items()}
            Fake.log.append(("token", form))
            want = "Basic " + base64.b64encode(b"cid:s3cret").decode()
            if self.headers.get("Authorization") != want:
                return self._json(401, {"error": "invalid_client"})
            if form.get("grant_type") != "client_credentials" or \
                    "pricing.read" not in form.get("scope", ""):
                return self._json(400, {"error": "invalid_scope"})
            Fake.tokens += 1
            Fake.expire = False
            return self._json(200, {"access_token": f"tok-{Fake.tokens}",
                                    "token_type": "Bearer",
                                    "expires_in": 1800})
        body = json.loads(raw or b"{}")
        Fake.log.append((self.path, body))
        if Fake.expire or self.headers.get("Authorization") != \
                f"Bearer tok-{Fake.tokens}":
            return self._json(401, {"message": "Unauthorized"})
        if self.path == "/api/account/v1/search/accounts":
            f = body["filters"][0]
            assert f["key"] == "accountType" and f["values"] == ["Ship-To"]
            return self._json(200, {
                "pagination": {"itemsPerPage": 100, "pageNumber": 1,
                               "totalPages": 1, "totalItems": 2},
                "shipTos": [
                    {"name": "Pretend Roofing - Shop", "number": "2010466-2",
                     "branches": [{"homeBranch": False, "number": "512",
                                   "name": "Other Town"},
                                  {"homeBranch": True, "number": "340",
                                   "name": "Home Town"}]},
                    {"name": "Retired ship-to", "number": "999-1",
                     "branches": []}]})
        if self.path == "/api/product/v1/search/items":
            f = body["filters"][0]
            text = f["values"][0].lower()
            hits = [(k, v) for k, v in CATALOG.items()
                    if text in (k if f["key"] == "itemNumber"
                                else v["desc"]).lower()]
            n, page = body["pagination"]["itemsPerPage"], \
                body["pagination"]["pageNumber"]
            part = hits[(page - 1) * n:page * n]
            return self._json(200, {
                "pagination": {"itemsPerPage": n, "pageNumber": page,
                               "totalPages": -(-len(hits) // n),
                               "totalItems": len(hits)},
                "items": [{"itemNumber": k, "itemDescription": v["desc"],
                           "isDimensional": bool(v.get("dim")),
                           "status": v.get("status", "Active"),
                           "uoms": [{"code": u, "name": u}
                                    for u in v["uoms"]]}
                          for k, v in part]})
        if self.path == "/api/pricing/v2/prices":
            if body.get("shipToNumber") != "2010466-2":
                return self._json(401, {"message": "No access to ship-to"})
            if len(body["lines"]) > 50 or body.get("purpose") != \
                    "estimating" or body.get("branchNumber") != "340":
                return self._json(400, {"message": "bad request"})
            lines = []
            for ln in body["lines"]:
                item = CATALOG.get(ln["itemNumber"])
                if item is None:
                    lines.append({"id": ln["id"], "itemNumber":
                                  ln["itemNumber"], "status": {
                                      "code": "Error", "message":
                                      "Contact the branch for pricing"}})
                    continue
                uom = ln.get("uom") or item["uoms"][0]
                price = Fake.prices.get(ln["itemNumber"], item["price"])
                if uom == "SQ":
                    price *= 3
                lines.append({"id": ln["id"], "itemNumber":
                              ln["itemNumber"], "quantity": 1, "uom": uom,
                              "unitPrice": price,
                              "currency": {"code": "USD", "symbol": "$"},
                              "status": {"code": "OK", "message":
                                         "Priced Successfully"}})
            return self._json(200, dict(body, lines=lines))
        self._json(404, {})


@pytest.fixture
def fake(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)
    monkeypatch.setattr(policy, "_cache", {})
    Fake.log, Fake.tokens, Fake.prices, Fake.expire = [], 0, {}, False
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()


def client(fake, **kw):
    kw.setdefault("client_id", "cid")
    kw.setdefault("secret", "s3cret")
    return abc.Client(sandbox=True, hosts=(fake + "/oauth2/x", fake), **kw)


def test_keys_and_accounts(fake):
    with pytest.raises(LinkError, match="Client ID and Client Secret "
                       "first"):
        client(fake, secret="").sign_in()
    with pytest.raises(LinkError, match="didn't accept the keys"):
        client(fake, secret="wrong").accounts()
    c = client(fake)
    accts = c.accounts()
    assert len(accts) == 1                       # the retired one is out
    assert accts[0]["ship_to"] == "2010466-2"
    assert [b["number"] for b in accts[0]["branches"]] == ["340", "512"]
    assert accts[0]["branches"][0]["home"]
    assert Fake.tokens == 1
    assert Fake.log[0][1]["scope"] == abc.SCOPE


def test_search(fake):
    c = client(fake)
    with pytest.raises(LinkError, match="two letters"):
        c.search("x")
    items, total = c.search("shingle", branch="340")
    assert total == 121 and len(items) == 50
    assert items[0] == {"sku": "02TEST001", "desc": "Made-up shingle 1",
                        "units": ["BD", "SQ"], "by_length": False}
    sent = Fake.log[-1][1]["filters"]
    assert sent[0]["key"] == "itemDescription" and \
        sent[0]["joinCondition"] == "and"
    assert sent[1] == {"key": "branchNumber", "condition": "equals",
                       "values": ["340"], "joinCondition": None}
    items, total = c.search("shingle", page=3)
    assert len(items) == 20                      # the retired one is out
    items, _ = c.search("COIL24")                # an item number
    assert Fake.log[-1][1]["filters"][0]["key"] == "itemNumber"
    assert items[0]["by_length"]


def test_prices_in_batches_and_reasons(fake):
    c = client(fake)
    lines = [{"sku": k, "unit": "BD"} for k in list(CATALOG)[:120]]
    lines += [{"sku": "NOPRICE1", "unit": ""}, {"sku": "GONE", "unit": ""}]
    got = c.prices("2010466-2", "340", lines)
    calls = [x for x in Fake.log if x[0] == "/api/pricing/v2/prices"]
    assert [len(x[1]["lines"]) for x in calls] == [50, 50, 22]
    assert str(got[("02TEST001", "BD")]["price"]) == "31"
    assert got[("NOPRICE1", "")]["price"] is None
    assert "call the branch" in got[("NOPRICE1", "")]["why"]
    assert "Contact the branch" in got[("GONE", "")]["why"]
    with pytest.raises(LinkError, match="can't see that account"):
        c.prices("someone-elses", "340", [{"sku": "02TEST001"}])
    with pytest.raises(LinkError, match="account and branch"):
        c.prices("", "", [])


def test_token_is_renewed_when_it_runs_out(fake):
    c = client(fake)
    c.accounts()
    Fake.expire = True
    assert c.search("shingle")[1] == 121
    assert Fake.tokens == 2


def test_price_list_made_then_updated(fake, tmp_path):
    from app.estimating import supplier_prices as sp
    c = client(fake)
    pl = abc.new_list("2010466-2", "340", "Pretend Roofing - Shop")
    picks = [{"sku": "02TEST001", "desc": "Made-up shingle 1", "unit": "BD"},
             {"sku": "02TEST002", "desc": "Made-up shingle 2", "unit": "SQ"},
             {"sku": "COIL24", "desc": "Made-up trim coil", "unit": "RL",
              "by_length": True},
             {"sku": "NOPRICE1", "desc": "Made-up vent", "unit": ""}]
    res = abc.add_items(c, pl, picks)
    assert (res["added"], res["updated"]) == (2, 0)
    assert [s[0] for s in res["skipped"]] == ["COIL24", "NOPRICE1"]
    assert "sold by length" in res["skipped"][0][1]
    path = sp.save(pl, str(tmp_path / "abc.json"))
    again = sp.load(path)                        # an ordinary price list
    assert again["supplier"] == "ABC Supply" and abc.is_abc(again)
    assert sp.find(again, sku="02TEST001")["price"] == "31"
    assert sp.find(again, sku="02TEST002") == {
        "sku": "02TEST002", "pack": "1", "category": "",
        "desc": "Made-up shingle 2", "unit": "SQ", "price": "96",
        "checked": again["effective"]}

    Fake.prices = {"02TEST001": 33.5}            # ABC's price moved
    res = abc.update_prices(c, again)
    assert res["same"] == 1 and not res["skipped"]
    assert res["changed"] == [("02TEST001", "Made-up shingle 1", "31",
                               "33.5")]
    assert sp.find(again, sku="02TEST001")["price"] == "33.5"
    sp.save(again, path, overwrite=True)
    # picking an item already in the list re-prices it, not a second row
    res = abc.add_items(c, again, picks[:1])
    assert (res["added"], res["updated"]) == (0, 1) and \
        len(again["items"]) == 2
    with pytest.raises(LinkError, match="wasn't made from ABC Supply"):
        abc.update_prices(c, {"kind": sp.KIND, "items": []})


def test_nothing_is_ordered(fake):
    c = client(fake)
    c.accounts()
    c.search("shingle")
    c.prices("2010466-2", "340", [{"sku": "02TEST001", "unit": "BD"}])
    paths = {x[0] for x in Fake.log}
    assert paths == {"token", "/api/account/v1/search/accounts",
                     "/api/product/v1/search/items",
                     "/api/pricing/v2/prices"}
    assert "order" not in abc.SCOPE


def test_keys_are_kept_encrypted_and_hosts_listed(fake):
    c = client(fake)
    c.save_keys()
    again = abc.Client(hosts=(fake + "/oauth2/x", fake))
    assert again.client_id == "cid" and again.secret == "s3cret"
    assert again.sandbox
    raw = open(settings.PATH, encoding="utf-8").read()
    assert "s3cret" not in raw or not __import__(
        "app.secretstore", fromlist=["x"]).encrypted()
    from urllib.parse import urlsplit
    for pair in abc.HOSTS.values():
        for url in pair:
            assert urlsplit(url).hostname in policy.NETWORK["accounting"][1]
