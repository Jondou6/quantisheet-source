"""The Accounting Link window (Project Center) and the Live Supplier
Prices page (Estimating Tools), against the pretend services of the
other tests. Made-up data only; no real service was called."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import test_acct_acumatica as t_acu                             # noqa: E402
import test_acct_qbo as t_qbo                                   # noqa: E402
import test_acct_sage300 as t_sage                              # noqa: E402
import test_supplier_abc as t_abc                               # noqa: E402
from app import acct_acumatica as acu, settings                 # noqa: E402

qbo_fake = t_qbo.fake
acu_fake = t_acu.fake
abc_fake = t_abc.fake


@pytest.fixture
def said(monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    out = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: out.append(a[2]))
    monkeypatch.setattr(QMessageBox, "information",
                        lambda *a: out.append(a[2]))
    return out


def center(qtbot, number="26-001"):
    from PySide6.QtWidgets import QWidget

    class Store(t_qbo.Store):
        data = {"number": number}

    class Center(QWidget):
        home_dirty = False
        shown = None

        def show_tool(self, key):
            self.shown = key
    c = Center()
    qtbot.addWidget(c)
    c.store = Store()
    return c


def test_quickbooks_in_the_window(qtbot, qbo_fake, said, tmp_path):
    from app import acct_link_ui as ui
    c = center(qtbot)
    opened = []
    dlg = ui.AccountingLinkDialog(
        c, qbo_client=t_qbo.client(qbo_fake, client_id="", secret=""),
        acu_client=acu.Client(url="", user="", password="", tenant="",
                              branch="", save=False),
        sage_sources=[], open_url=opened.append)
    qtbot.addWidget(dlg)
    assert [dlg.system.itemText(i) for i in range(3)] == [
        "QuickBooks Online", "Sage 300 CRE (read on this PC)", "Acumatica"]
    p = dlg.pages["qbo"]
    assert not p.job.isEnabled() and not p.b_items.isEnabled()
    assert p.open_sign_in() is None and "Client ID" in said[-1]
    assert dlg.bring_in() is None and "Sign in" in said[-1]
    p.cid.setText("cid")
    p.secret.setText("s3cret")
    url = p.open_sign_in()
    assert opened == [url] and "code=" in p.state.text()
    p.pasted.setText(t_qbo.qbo.PLAYGROUND + "?code=WRONG&realmId=1")
    assert p.finish_sign_in() is False and "works once" in said[-1]
    from urllib.parse import parse_qs, urlsplit
    state = parse_qs(urlsplit(url).query)["state"][0]
    p.pasted.setText(f"{t_qbo.qbo.PLAYGROUND}?code=CODE123&state={state}"
                     f"&realmId={t_qbo.REALM}")
    assert p.finish_sign_in() is True
    assert "Pretend Builders Sandbox" in p.state.text()
    assert p.job.count() == 4 and p.realm.text() == t_qbo.REALM
    p.job.setCurrentIndex(p.job.findData("11"))
    assert "(project)" in p.job.currentText()
    dlg.since.setText("12/1/2026")
    assert dlg.bring_in() is None and "YYYY-MM-DD" in said[-1]
    dlg.since.setText("2026-12-01")
    res = dlg.bring_in()
    assert res["added"] == 4
    assert "4 cost(s) added from QuickBooks" in dlg.result.text()
    assert c.store.settings["acctlink"] == {
        "system": "qbo", "job": "11",
        "name": "Test Owner LLC:Fire Station 9  (project)"}
    assert c.home_dirty and c.shown == "cost"
    dlg.since.clear()
    res = dlg.bring_in()
    assert res["added"] == 1002 and res["same"] == 4
    out = p.save_items(str(tmp_path / "qb.json"))
    assert os.path.exists(out) and "1 item(s) with their purchase cost" \
        in dlg.result.text()
    # the next time, this project remembers its QuickBooks customer
    dlg2 = ui.AccountingLinkDialog(c, qbo_client=p.client, sage_sources=[])
    qtbot.addWidget(dlg2)
    assert dlg2.pages["qbo"].job.currentData() == "11"
    p.sign_out()
    assert not p.job.isEnabled() and p.job.count() == 0


def test_refresh_token_in_the_window(qtbot, qbo_fake, said):
    from app import acct_link_ui as ui
    c = center(qtbot)
    dlg = ui.AccountingLinkDialog(c, qbo_client=t_qbo.client(qbo_fake),
                                  sage_sources=[])
    qtbot.addWidget(dlg)
    p = dlg.pages["qbo"]
    assert p.use_token() is False and "Company ID" in said[-1]
    p.token.setText("ref-1")
    p.realm.setText(t_qbo.REALM)
    assert p.use_token() is True and p.job.count() == 4
    assert p.token.text() == ""


def test_sage_in_the_window(qtbot, said, tmp_path, monkeypatch):
    from app import acct_link_ui as ui
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)
    c = center(qtbot)
    run = t_sage.Runner()
    dlg = ui.AccountingLinkDialog(
        c, qbo_client=t_qbo.qbo.Client(client_id="", secret="", tokens={},
                                       sandbox=False, redirect="",
                                       save=False),
        sage_run=run, sage_sources=[
            {"name": "Other DB", "driver": "SQL Server", "bits": 64},
            {"name": "Timberline Data Source", "driver": "Timberline Data",
             "bits": 32}])
    qtbot.addWidget(dlg)
    dlg.system.setCurrentIndex(dlg.system.findData("sage300"))
    p = dlg.pages["sage300"]
    assert dlg.stack.currentWidget() is p
    assert p.job.text() == "26-001"               # the project's number
    assert p.source.currentData() == "Timberline Data Source"
    p.user.setText("jon")
    p.password.setText("pw")
    res = dlg.bring_in()
    assert res["added"] == 5
    conn, sql, bits = run.calls[0]
    assert conn == "DSN=Timberline Data Source;UID=jon;PWD=pw;"
    assert sql.endswith("WHERE Job = '26-001'") and bits == 32
    assert "5 cost(s) added from Sage 300 CRE" in dlg.result.text()
    assert "Left out, not costs" in dlg.result.text()
    assert c.store.settings["acctlink"]["system"] == "sage300"
    assert settings.get("sage300_user") == "jon"
    assert "pw" not in open(settings.PATH, encoding="utf-8").read()
    # a job Sage has nothing for
    dlg.pages["sage300"]._run = t_sage.Runner(rows=[])
    assert dlg.bring_in() is None and "no job cost transactions" in said[-1]


def test_sage_page_off_windows_says_so(qtbot, monkeypatch):
    from app import acct_link_ui as ui, acct_sage300 as sage
    monkeypatch.setattr(sage, "available", lambda: False)
    c = center(qtbot)
    dlg = ui.AccountingLinkDialog(c, qbo_client=t_qbo.qbo.Client(
        client_id="", secret="", tokens={}, sandbox=False, redirect="",
        save=False), sage_sources=[])
    qtbot.addWidget(dlg)
    p = dlg.pages["sage300"]
    from PySide6.QtWidgets import QLabel
    text = " ".join(lab.text() for lab in p.findChildren(QLabel))
    assert "works on Windows" in text
    assert "Import Actual Costs from Accounting" in text
    assert not p.job.isEnabled()


def test_acumatica_in_the_window(qtbot, acu_fake, said):
    from app import acct_link_ui as ui
    c = center(qtbot)
    dlg = ui.AccountingLinkDialog(
        c, qbo_client=t_qbo.qbo.Client(client_id="", secret="", tokens={},
                                       sandbox=False, redirect="",
                                       save=False),
        acu_client=acu.Client(url="", user="", password="", tenant="",
                              branch="", save=False), sage_sources=[])
    qtbot.addWidget(dlg)
    dlg.system.setCurrentIndex(dlg.system.findData("acumatica"))
    p = dlg.pages["acumatica"]
    assert dlg.bring_in() is None and "List Projects" in said[-1]
    assert p.load_projects() is None and "address" in said[-1]
    p.url.setText(acu_fake + "/Frames/Login.aspx")
    p.user.setText("apiuser")
    p.password.setText("nope")
    p.tenant.setText("Pretend")
    assert p.load_projects() is None and "didn't accept" in said[-1]
    p.password.setText("pw-123")
    assert len(p.load_projects()) == 2 and p.url.text() == acu_fake
    p.project.setCurrentIndex(p.project.findData("FIRE9"))
    res = dlg.bring_in()
    assert res["added"] == 452
    assert "452 cost(s) added from Acumatica" in dlg.result.text()
    assert "not released" in dlg.result.text()
    assert c.store.settings["acctlink"]["job"] == "FIRE9"
    assert t_acu.Fake.sessions == 0               # signed out again


def test_live_prices_page(qtbot, abc_fake, tmp_path, monkeypatch):
    from PySide6.QtCore import Qt
    from app.estimating import supplier_prices as sp, ui as est

    class Tools:
        mw = doc = None
    p = est.LivePricesPage(Tools(), client=t_abc.client(abc_fake,
                                                       client_id="",
                                                       secret=""))
    qtbot.addWidget(p)
    p._safe(p.connect)
    assert "Client ID and Client Secret first" in p.msg.text()
    p.cid.setText("cid")
    p.secret.setText("s3cret")
    p._safe(p.connect)
    assert "1 account(s)" in p.msg.text()
    assert p.account.currentData()["ship_to"] == "2010466-2"
    assert p.branch.currentData() == "340"
    p._safe(p.add)
    assert "Tick the items" in p.msg.text()
    p.text.setText("shingle")
    p._safe(p.search)
    assert p.table.rowCount() == 50 and "121 item(s) found" in p.msg.text()
    p.table.item(0, 0).setCheckState(Qt.Checked)
    p.table.item(1, 0).setCheckState(Qt.Checked)
    p.table.cellWidget(1, 3).setCurrentText("SQ")
    path = str(tmp_path / "abc.json")
    res = p.add(path)
    assert res["added"] == 2
    assert p.table.item(0, 4).text() == "31 / BD"
    assert p.table.item(1, 4).text() == "96 / SQ"
    assert sp.find(sp.load(path), sku="02TEST002")["price"] == "96"
    assert "2 item(s)" in p.file_lab.text()
    t_abc.Fake.prices = {"02TEST001": 35}
    res = p.update()
    assert len(res["changed"]) == 1 and res["same"] == 1
    assert p.table.item(0, 4).text() == "31 → 35"
    assert sp.find(sp.load(path), sku="02TEST001")["price"] == "35"
    # a price list from a file import has nothing to ask ABC about
    other = sp.save({"kind": sp.KIND, "version": 1, "supplier": "X",
                     "items": []}, str(tmp_path / "other.json"))
    p._safe(lambda: p.open_list(other))
    assert "wasn't made from ABC Supply" in p.msg.text()
    # and it is one of the Estimating Tools pages, with its how-to
    assert ("live_prices", "Live Supplier Prices…") in est.PAGES
    assert est.PAGE_CLASSES["live_prices"] is est.LivePricesPage


def test_menu_item_is_in_the_project_center():
    import inspect
    from app.pm import center as pc
    src = inspect.getsource(pc)
    assert "Accounting Link…" in src


def _tool():
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))), "tools"))
    import acct_sandbox_check
    return acct_sandbox_check


def test_terminal_check_quickbooks_prints_no_secret(qbo_fake, tmp_path,
                                                    monkeypatch):
    chk = _tool()
    qbo = t_qbo.qbo
    monkeypatch.setattr(qbo, "TOKEN", qbo_fake + "/oauth2/v1/tokens/bearer")
    monkeypatch.setattr(qbo, "API", {True: qbo_fake, False: qbo_fake})
    (tmp_path / "client_id.txt").write_text("cid\n")
    (tmp_path / "client_secret.txt").write_text("s3cret\n")
    (tmp_path / "refresh_token.txt").write_text("ref-1\n")
    (tmp_path / "realm_id.txt").write_text(t_qbo.REALM + "\n")
    out = []
    assert chk.main(["quickbooks", str(tmp_path)], out=out.append) == 0
    text = "\n".join(out)
    assert "Signed in: OK" in text and "Pretend Builders Sandbox" in text
    assert "Customers and projects: 4" in text
    assert "as Direct Costs:" in text and "Items with a purchase cost: 1" \
        in text
    for secret in ("s3cret", "ref-1", "ref-2", "tok-"):
        assert secret not in text
    # Intuit handed out a new refresh token: the folder keeps working
    assert (tmp_path / "refresh_token.txt").read_text() == "ref-2"
    assert chk.main(["quickbooks", str(tmp_path / "none")],
                    out=out.append) == 2
    assert chk.main([], out=out.append) == 2


def test_terminal_check_abc_and_acumatica(abc_fake, tmp_path, monkeypatch):
    chk = _tool()
    abc = t_abc.abc
    monkeypatch.setattr(abc, "HOSTS", {True: (abc_fake + "/oauth2/x",
                                              abc_fake)})
    (tmp_path / "client_id.txt").write_text("cid")
    (tmp_path / "client_secret.txt").write_text("s3cret")
    out = []
    assert chk.main(["abc", str(tmp_path), "shingle"], out=out.append) == 0
    text = "\n".join(out)
    assert "Keys accepted: OK" in text and "2010466-2" in text
    assert "121 found" in text and "02TEST001  BD  31" in text
    assert "s3cret" not in text and "tok-" not in text
    (tmp_path / "client_secret.txt").write_text("wrong")
    out = []
    assert chk.main(["abc", str(tmp_path)], out=out.append) == 1
    assert "didn't accept the keys" in out[-1]
