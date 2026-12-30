"""Dec 12 (Jon: close the Dec 12 comparison gaps): the Regional Cost Database, Excel
Live Sync and the Sync Folder - cores, desktop windows and web calls."""
import json
import os
import re
import zipfile

import openpyxl
import pytest

from app import (bidboard, costbook, estimate as est, locfactors, regionaldb,
                 settings, syncfolder, xlsync)
from estimate_helpers import area, blank_doc

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture
def home(tmp_path, monkeypatch):
    d = tmp_path / "cfg"
    d.mkdir()
    monkeypatch.setattr(settings, "DIR", str(d))
    monkeypatch.setattr(settings, "PATH", str(d / "settings.json"))
    monkeypatch.setattr(settings, "_cache", None)
    return d


# ---- Regional Cost Database ------------------------------------------------------

def test_database_ships_every_state_and_365_metros():
    d = regionaldb.shipped()
    assert len(d["states"]) == 51
    assert len(d["metros"]) == 365
    tx = d["states"]["Texas"]
    assert tx["abbr"] == "TX" and tx["materials"] == pytest.approx(0.962)
    assert 0.8 < tx["labor"] < 0.95
    # every source file is in the repository with its notes
    src = os.path.join(ROOT, "data", "regional_sources")
    for n in ("SOURCES.md", "bea_rpp_goods_2025_state.csv",
              "bea_rpp_goods_2025_metro.csv",
              "oews_may2025_state_median_hourly.csv"):
        assert os.path.isfile(os.path.join(src, n)), n


def test_starter_book_prices_labor_in_every_state():
    path = os.path.join(costbook.SHIPPED, "QuantiSheet Starter 2026.json")
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    assert len(raw["rates"]) == 52                 # 50 states + DC + national
    assert raw["version"] == "2026.5"
    # Texas carpenter = national rate x TX median / US median (BLS OEWS)
    nat = raw["rates"]["national"]["Carpenter"]
    assert raw["rates"]["Texas"]["Carpenter"] == pytest.approx(
        nat * 23.51 / 29.12, abs=0.01)
    # the first eight states are exactly as they were
    assert raw["rates"]["Florida"]["Carpenter"] == 35.1
    assert raw["index"]["Florida"] == 0.9806
    assert raw["index"]["Texas"] == pytest.approx(0.962)


def test_metros_are_location_factors_found_by_city(home):
    rows = locfactors.starter_rows()
    names = {r["region"] for r in rows}
    assert "Seattle-Tacoma-Bellevue, WA" in names and "Texas" in names
    r = locfactors.find_region("Austin")
    assert r["region"] == "Austin-Round Rock, TX"
    assert r["labor"] == regionaldb.state("TX")["labor"]
    adj = locfactors.adjustment(6000, 3000, 1000, "Seattle")
    assert adj["found"] and adj["total"] > 0


def test_update_check_install_and_compare(home):
    cur = regionaldb.load()
    newer = json.loads(json.dumps(cur))
    newer["version"] = "2099.1.1"
    newer["states"]["Ohio"]["materials"] = 0.99
    newer["metros"].append({"name": "Testville, OH", "states": ["OH"],
                            "cities": ["Testville"], "materials": 1.1,
                            "labor": 1.0, "equipment": 1.1})
    data, diff, is_newer = regionaldb.check_update(
        get=lambda url: json.dumps(newer))
    assert is_newer and diff["metros_added"] == ["Testville, OH"]
    assert ("Ohio", "materials", cur["states"]["Ohio"]["materials"],
            0.99) in diff["states"]
    assert "Version" in regionaldb.describe(diff)
    regionaldb.install(data)
    assert regionaldb.version() == "2099.1.1"
    assert locfactors.find_region("Testville")["materials"] == 1.1
    # a broken or wrong file is refused, nothing installed
    with pytest.raises(regionaldb.RegionalError):
        regionaldb.check_update(get=lambda url: '{"states": 1}')
    bad = dict(newer, version="2100.1")
    bad["states"] = dict(newer["states"], Ohio=dict(
        newer["states"]["Ohio"], labor=40))
    with pytest.raises(regionaldb.RegionalError):
        regionaldb.validate(bad)
    assert regionaldb.version() == "2099.1.1"


def test_your_edits_win_and_export(home, tmp_path):
    locfactors.save([dict(locfactors.find_region("Austin"), labor=1.05)])
    assert locfactors.find_region("Austin")["labor"] == 1.05
    p = regionaldb.export_csv(str(tmp_path / "r.csv"))
    text = open(p, encoding="utf-8").read()
    assert "Austin-Round Rock, TX" in text and "Carpenter wage vs US" in text


def test_regional_window(home, qtbot=None):
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from app.regionaldb_ui import RegionalCostDialog
    doc = blank_doc()
    dlg = RegionalCostDialog(None, doc, "Austin")
    assert dlg.table.rowCount() == 1
    assert dlg.trades.rowCount() > 15            # Texas's trade rates
    assert dlg.use_for_job() == "Austin-Round Rock, TX"
    from app import jobinfo
    assert jobinfo.region(doc) == "Austin-Round Rock, TX"
    dlg.search.setText("zzzz")
    assert dlg.table.rowCount() == 0 and "Nothing" in dlg.message.text()


# ---- Excel Live Sync --------------------------------------------------------------

def _job():
    doc = blank_doc()
    area(doc, "Slab", 10, 20)
    area(doc, "Carpet", 5, 5, x0=400)
    est.set_price(doc, "Slab", "area", "sq ft", unit_cost=6.5)
    return doc


def _book(p):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Summary"
    ws["B1"] = "=QuantiSheet!L2*1.1"
    wb.create_sheet("Notes")["A1"] = "keep me"
    wb.save(p)
    return p


def test_excel_sync_both_ways_keeps_other_sheets(home, tmp_path):
    doc, p = _job(), _book(str(tmp_path / "bid.xlsx"))
    r = xlsync.sync(doc, p)
    assert r["written"] and r["lines"] == 2 and r["total"] == 1300.0
    wb = openpyxl.load_workbook(p)
    assert wb.sheetnames == ["Summary", "Notes", "QuantiSheet"]
    assert wb["Summary"]["B1"].value == "=QuantiSheet!L2*1.1"
    assert wb["Notes"]["A1"].value == "keep me"
    ws = wb["QuantiSheet"]
    assert ws["L2"].value == 1300.0
    assert ws["B4"].value == "Carpet" and ws["B5"].value == "Slab"
    assert ws["F4"].fill.fgColor.rgb == xlsync.YELLOW
    # Excel -> QuantiSheet
    ws["H4"] = 4.25
    ws["F5"] = 5
    wb.save(p)
    r = xlsync.sync(doc, p)
    assert r["to_qs"] == 2 and not r["conflicts"]
    got = {g["name"]: g for g in est.lines(doc)}
    assert got["Carpet"]["unit_cost"] == 4.25 and got["Slab"]["waste"] == 5
    # QuantiSheet -> Excel
    est.set_price(doc, "Carpet", "area", "sq ft", unit_cost=9)
    r = xlsync.sync(doc, p)
    assert r["to_xl"] == 1
    ws = openpyxl.load_workbook(p)["QuantiSheet"]
    assert ws["H4"].value == 9.0
    assert ws["L2"].value == pytest.approx(225 + 1365)
    # one backup copy per write
    assert len(os.listdir(xlsync.backup_dir())) >= 2


def test_excel_sync_conflict_is_kept_until_picked(home, tmp_path):
    doc, p = _job(), _book(str(tmp_path / "bid.xlsx"))
    xlsync.sync(doc, p)
    est.set_price(doc, "Slab", "area", "sq ft", waste=3)
    wb = openpyxl.load_workbook(p)
    wb["QuantiSheet"]["F5"] = 7
    wb.save(p)
    r = xlsync.sync(doc, p)
    assert len(r["conflicts"]) == 1 and r["conflicts"][0]["field"] == "waste"
    assert "Excel has 7.0" in xlsync.describe_conflict(r["conflicts"][0])
    # neither side was overwritten
    assert {g["name"]: g["waste"] for g in est.lines(doc)}["Slab"] == 3
    assert openpyxl.load_workbook(p)["QuantiSheet"]["F5"].value == 7
    # still a conflict on the next round
    assert xlsync.sync(doc, p)["conflicts"]
    r = xlsync.resolve(doc, p, [["Slab|area|sq ft", "waste", "excel"]])
    assert not r["conflicts"]
    assert {g["name"]: g["waste"] for g in est.lines(doc)}["Slab"] == 7


def _set_cached(p, ref, value):
    """Give a formula cell the value Excel would have saved with it."""
    with zipfile.ZipFile(p) as z:
        parts = {n: z.read(n) for n in z.namelist()}
    for n in parts:
        if n.startswith("xl/worksheets/"):
            x = parts[n].decode()
            if f'r="{ref}"' in x and "<f>" in x:
                x = re.sub(r'(<c r="%s"[^>]*>)(<f>[^<]*</f>)(<v>[^<]*</v>|'
                           r'<v/>)?' % ref, r"\g<1>\g<2><v>%s</v>" % value, x)
                parts[n] = x.encode()
    with zipfile.ZipFile(p, "w") as z:
        for n, b in parts.items():
            z.writestr(n, b)


def test_excel_formula_is_read_and_never_overwritten(home, tmp_path):
    doc, p = _job(), str(tmp_path / "bid.xlsx")
    xlsync.new_workbook(p)
    xlsync.sync(doc, p)
    wb = openpyxl.load_workbook(p)
    wb["My Pricing"]["B3"] = 8
    wb["QuantiSheet"]["H5"] = "='My Pricing'!B3"
    wb.save(p)
    # never calculated (no value saved yet): not read as $0
    r = xlsync.sync(doc, p)
    assert {g["name"]: g["unit_cost"] for g in est.lines(doc)}["Slab"] == 6.5
    _set_cached(p, "H5", 8)
    r = xlsync.sync(doc, p)
    assert r["to_qs"] == 1
    assert {g["name"]: g["unit_cost"] for g in est.lines(doc)}["Slab"] == 8
    est.set_price(doc, "Slab", "area", "sq ft", unit_cost=9)
    r = xlsync.sync(doc, p)
    assert r["conflicts"] and r["conflicts"][0].get("formula")
    assert openpyxl.load_workbook(p)["QuantiSheet"]["H5"].value == \
        "='My Pricing'!B3"


def test_excel_waits_while_excel_has_it_open(home, tmp_path):
    doc, p = _job(), _book(str(tmp_path / "bid.xlsx"))
    xlsync.sync(doc, p)
    lock = tmp_path / "~$bid.xlsx"
    lock.write_text("x")
    est.set_price(doc, "Carpet", "area", "sq ft", unit_cost=3)
    r = xlsync.sync(doc, p)
    assert not r["written"] and "Excel has the workbook open" in r["waiting"]
    lock.unlink()
    r = xlsync.sync(doc, p)          # the owed change goes in now
    assert r["written"]
    assert openpyxl.load_workbook(p)["QuantiSheet"]["H4"].value == 3
    # LibreOffice (Linux) leaves its own lock file
    (tmp_path / ".~lock.bid.xlsx#").write_text("x")
    assert xlsync.excel_has_it_open(p)


def test_excel_rows_never_move(home, tmp_path):
    doc, p = _job(), _book(str(tmp_path / "bid.xlsx"))
    xlsync.sync(doc, p)
    area(doc, "Asphalt", 2, 2, x0=700)        # sorts first, goes last
    xlsync.sync(doc, p)
    ws = openpyxl.load_workbook(p)["QuantiSheet"]
    assert [ws[f"B{i}"].value for i in (4, 5, 6)] == ["Carpet", "Slab",
                                                      "Asphalt"]
    # a line taken out of the takeoff keeps its row at 0
    page = doc[0]
    gone = [a.xref for a in page.annots() if "Asphalt" in json.dumps(a.info)
            or "Asphalt" in str(a.info.get("subject") or "")]
    for x in gone:
        page.delete_annot(page.load_annot(x))
    xlsync.sync(doc, p)
    ws = openpyxl.load_workbook(p)["QuantiSheet"]
    assert ws["B6"].value == "Asphalt" and ws["E6"].value == 0
    assert ws["M6"].value == xlsync.GONE


def test_excel_link_travels_in_the_job(home, tmp_path):
    doc, p = _job(), _book(str(tmp_path / "bid.xlsx"))
    xlsync.sync(doc, p)
    out = str(tmp_path / "job.pdf")
    doc.save(out)
    import fitz
    link = xlsync.read_link(fitz.open(out))
    assert link["sheet"] == "bid.xlsx" and link["base"]


# ---- Sync Folder --------------------------------------------------------------

class Devices:
    """Two or three devices on one shared folder, each with its own data
    folder (as two PCs and a phone would be)."""

    def __init__(self, tmp_path, monkeypatch):
        self.tmp, self.mp = tmp_path, monkeypatch
        self.shared = tmp_path / "OneDrive"
        self.shared.mkdir()

    def use(self, name):
        d = self.tmp / ("dev-" + name)
        d.mkdir(exist_ok=True)
        self.mp.setattr(settings, "DIR", str(d))
        self.mp.setattr(settings, "PATH", str(d / "settings.json"))
        self.mp.setattr(settings, "_cache", None)
        settings.set(syncfolder.NAME_KEY, name)
        if not syncfolder.folder():
            syncfolder.set_folder(str(self.shared))


@pytest.fixture
def devs(tmp_path, monkeypatch):
    return Devices(tmp_path, monkeypatch)


def _bid(project, **kw):
    return bidboard.save(dict({"project": project, "gc": "Acme"}, **kw))


def test_bid_board_shared_between_devices(devs):
    devs.use("PC")
    a = _bid("Riverbend Library", due="2026-12-20")
    syncfolder.sync()
    devs.use("Phone")
    assert bidboard.load() == []
    r = syncfolder.sync()
    assert r["changed"]["bidboard"] == 1
    assert [o["project"] for o in bidboard.load()] == ["Riverbend Library"]
    # the phone changes the amount, the PC the status: both kept
    o = bidboard.get(a["id"])
    bidboard.save(dict(o, amount="1250000"))
    syncfolder.sync()
    devs.use("PC")
    bidboard.set_status(a["id"], "Accepted")
    r = syncfolder.sync()
    assert not r["conflicts"]
    o = bidboard.get(a["id"])
    assert o["amount"] == "1250000.00" and o["status"] == "Accepted"
    devs.use("Phone")
    syncfolder.sync()
    o = bidboard.get(a["id"])
    assert o["amount"] == "1250000.00" and o["status"] == "Accepted"
    assert {d["name"] for d in syncfolder.devices()} == {"PC", "Phone"}


def test_same_field_both_devices_is_a_conflict_nothing_lost(devs):
    devs.use("PC")
    a = _bid("Fire Station 4")
    syncfolder.sync()
    devs.use("Laptop")
    syncfolder.sync()
    bidboard.save(dict(bidboard.get(a["id"]), amount="900000"))
    devs.use("PC")
    bidboard.save(dict(bidboard.get(a["id"]), amount="950000"))
    syncfolder.sync()                      # PC first
    devs.use("Laptop")
    r = syncfolder.sync()                  # Laptop's edit is the later one
    assert len(r["conflicts"]) == 1
    c = r["conflicts"][0]
    assert c["field"] == "amount" and c["collection"] == "Bid Board"
    assert {c["kept"], c["lost"]} == {"900000.00", "950000.00"}
    kept = bidboard.get(a["id"])["amount"]
    assert kept == c["kept"]
    # the set-aside value can be put back in one click, then shared
    saved = syncfolder.conflicts()
    assert saved and "Fire Station 4" in syncfolder.describe_conflict(
        saved[0])
    syncfolder.use_other_value(saved[0]["id"])
    assert bidboard.get(a["id"])["amount"] == c["lost"]
    syncfolder.sync()
    devs.use("PC")
    syncfolder.sync()
    assert bidboard.get(a["id"])["amount"] == c["lost"]


def test_delete_shared_and_delete_vs_edit_keeps_it(devs):
    devs.use("PC")
    a = _bid("Old Job")
    b = _bid("Keep Job")
    syncfolder.sync()
    devs.use("Phone")
    syncfolder.sync()
    bidboard.remove(a["id"])
    syncfolder.sync()
    devs.use("PC")
    syncfolder.sync()
    assert [o["project"] for o in bidboard.load()] == ["Keep Job"]
    # deleted on the PC, changed on the phone later: kept, and said once
    bidboard.remove(b["id"])
    syncfolder.sync()
    devs.use("Phone")
    o = bidboard.get(b["id"])
    bidboard.save(dict(o, notes="walk Tuesday"))
    r = syncfolder.sync()
    assert bidboard.get(b["id"])["notes"] == "walk Tuesday"
    assert any(c["kind"] == "kept" for c in r["conflicts"])
    assert not syncfolder.sync()["conflicts"]          # said once
    devs.use("PC")
    syncfolder.sync()
    assert bidboard.get(b["id"])["notes"] == "walk Tuesday"
    assert not syncfolder.sync()["conflicts"]


def test_location_factor_edits_are_shared(devs):
    devs.use("PC")
    locfactors.save([dict(locfactors.find_region("Austin"), labor=1.07)])
    syncfolder.sync()
    devs.use("Phone")
    syncfolder.sync()
    assert locfactors.find_region("Austin")["labor"] == 1.07


def test_phone_bundle_round_trip(devs):
    devs.use("PC")
    _bid("Harbor Pier")
    syncfolder.sync()
    p = syncfolder.write_bundle()
    text = open(p, encoding="utf-8").read()
    devs.use("iPhone")
    r = syncfolder.take_bundle(text)
    assert [o["project"] for o in bidboard.load()] == ["Harbor Pier"]
    o = bidboard.load()[0]
    bidboard.save(dict(o, estimator="Roger"))
    back = syncfolder.take_bundle(text)["bundle"]   # the phone saves this
    with open(p, "w", encoding="utf-8") as f:
        f.write(back)
    devs.use("PC")
    syncfolder.write_bundle()                       # picks up the phone's
    syncfolder.sync()
    assert bidboard.load()[0]["estimator"] == "Roger"
    with pytest.raises(syncfolder.SyncError):
        syncfolder.take_bundle("not json")
    del r


def test_jobs_never_saved_over_another_devices_save(devs, tmp_path):
    devs.use("PC")
    src = tmp_path / "Riverbend.pdf"
    d = blank_doc()
    d.save(str(src))
    job = syncfolder.add_job(str(src))
    seen = syncfolder.fingerprint(job)
    assert syncfolder.save_target(job, seen)[0] == job
    with open(job, "ab") as f:                     # another device saved
        f.write(b"\n% saved elsewhere\n")
    target, why = syncfolder.save_target(job, seen)
    assert target != job and "(from PC" in target and "Another device" in why
    # cloud services' copies are found
    other = os.path.join(os.path.dirname(job), "Riverbend (1).pdf")
    d.save(other)
    copies = syncfolder.cloud_copies()
    assert [c["name"] for c in copies] == ["Riverbend (1).pdf"]
    assert copies[0]["copy_of"] == "Riverbend.pdf"


def test_unreachable_folder_changes_nothing(devs, tmp_path):
    devs.use("PC")
    _bid("Offline Job")
    settings.set(syncfolder.KEY, str(tmp_path / "gone"))
    with pytest.raises(syncfolder.SyncError):
        syncfolder.sync()
    assert [o["project"] for o in bidboard.load()] == ["Offline Job"]


def test_unreadable_device_file_is_skipped(devs):
    devs.use("PC")
    _bid("A")
    syncfolder.sync()
    bad = os.path.join(syncfolder.root(), syncfolder.DEVICES, "half.json")
    with open(bad, "w") as f:
        f.write('{"format": 1, "records": {')         # still uploading
    assert syncfolder.sync()["ok"]


# ---- desktop windows ------------------------------------------------------------

@pytest.fixture
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_main_window_menus(home, qapp, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    for name in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, name,
                            staticmethod(lambda *a, **k: 0))
    from app.main_window import MainWindow
    w = MainWindow()
    try:
        texts = {a.text() for a in w.findChildren(type(w.menuBar(
        ).actions()[0]))}
        assert "Regional Cost Database…" in texts
        assert "Excel Live Sync…" in texts
        assert "Sync Folder (OneDrive, Dropbox, Google Drive)…" in texts
        dlg = w.sync_folder(show=False)
        assert "Not syncing" in dlg.status.text()
        assert w.excel_live_sync(show=False) is None     # no job open
    finally:
        w.close()


def test_sync_folder_window(devs, qapp, tmp_path):
    devs.use("PC")
    _bid("Window Job")
    from app.syncfolder_ui import SyncFolderDialog
    dlg = SyncFolderDialog(None)
    dlg.pick.addItem(str(devs.shared), str(devs.shared))
    dlg.pick.setCurrentIndex(dlg.pick.findData(str(devs.shared)))
    r = dlg.use_folder()
    assert r["ok"] and "Synced with 1 device" in dlg.status.text()
    assert dlg.devs.rowCount() == 1 and "(this device)" in \
        dlg.devs.item(0, 0).text()
    # the bundle a phone opens is kept in the folder
    assert os.path.isfile(os.path.join(syncfolder.root(),
                                       syncfolder.BUNDLE))
    dlg.stop()
    assert not syncfolder.folder()


def test_excel_sync_window(home, qapp, tmp_path):
    from app.xlsync_ui import ExcelSyncDialog, tick

    class Win:
        pass
    doc, p = _job(), _book(str(tmp_path / "bid.xlsx"))
    win = Win()
    dlg = ExcelSyncDialog(win, doc)
    assert not dlg.sync_btn.isEnabled()
    r = dlg.link(p)
    assert r["written"] and "bid.xlsx" in dlg.where.text()
    est.set_price(doc, "Slab", "area", "sq ft", waste=3)
    wb = openpyxl.load_workbook(p)
    wb["QuantiSheet"]["F5"] = 7
    wb.save(p)
    dlg.sync()
    assert dlg.table.rowCount() == 1
    dlg.pick("excel")
    assert dlg.table.rowCount() == 0
    # the watcher syncs a change made in Excel
    win._view = type("V", (), {"doc": doc})()
    tick(win)
    wb = openpyxl.load_workbook(p)
    wb["QuantiSheet"]["H4"] = 2.5
    wb.save(p)
    r = tick(win)
    assert r and r["to_qs"] == 1
    assert tick(win) is None                     # nothing new


# ---- the web build (iPhone, iPad, Android, browser) -----------------------------

def _web(name, **args):
    from app import webapi
    got = json.loads(webapi.call(name, json.dumps(args)))
    assert got["ok"], got
    return got


def test_web_sync_folder_round_trip_with_a_pc(devs, tmp_path, monkeypatch):
    """The page copies the folder's device files into its own /sync, runs
    sync_run, and writes back its own file: a PC on the same folder sees
    the browser's bids and the browser sees the PC's."""
    import shutil
    from app import webapi_sync
    mount = tmp_path / "page-sync"
    monkeypatch.setattr(webapi_sync, "MOUNT", str(mount))
    shared = devs.shared / syncfolder.DIRNAME / syncfolder.DEVICES
    devs.use("PC")
    _bid("Test Pier")
    syncfolder.sync()
    devs.use("Browser")
    _bid("Test Gym")
    page = mount / syncfolder.DIRNAME / syncfolder.DEVICES
    page.mkdir(parents=True)
    names = sorted(os.listdir(shared))
    for n in names:
        shutil.copy(shared / n, page / n)
    (page / "stale.json").write_text("{}")          # a file no longer there
    r = _web("sync_run", names=names)
    assert r["changed"]["bidboard"] == 1 and not (page / "stale.json").exists()
    assert {o["project"] for o in bidboard.load()} == {"Test Pier", "Test Gym"}
    (shared / r["mine_name"]).write_text(r["mine"], encoding="utf-8")
    assert json.loads(r["bundle"])
    assert _web("sync_status")["name"] == "Browser"
    devs.use("PC")
    syncfolder.sync()
    assert {o["project"] for o in bidboard.load()} == {"Test Pier", "Test Gym"}


def test_web_phone_sync_file(devs):
    devs.use("PC")
    _bid("Test Dock")
    syncfolder.sync()
    text = open(syncfolder.write_bundle(), encoding="utf-8").read()
    devs.use("iPhone")
    r = _web("sync_take", text=text)
    assert [o["project"] for o in bidboard.load()] == ["Test Dock"]
    assert json.loads(_web("sync_make")["bundle"]) and r["bundle"]
    assert _web("sync_conflicts")["ok"]


def test_web_excel_live_sync(home, tmp_path):
    job = str(tmp_path / "job.pdf")
    _job().save(job)
    book = _book(str(tmp_path / "bid.xlsx"))
    out = str(tmp_path / "next.pdf")
    r = _web("xl_sync", path=job, out=out, sheet=book)
    assert r["sheet_changed"] and r["doc_changed"] and r["lines"] == 2
    assert _web("xl_link", path=out)["link"]["sheet"] == "bid.xlsx"
    # nothing new: the page doesn't reopen the job
    r = _web("xl_sync", path=out, out=str(tmp_path / "n2.pdf"), sheet=book)
    assert not r["sheet_changed"] and not r["doc_changed"]
    wb = openpyxl.load_workbook(book)
    wb["QuantiSheet"]["H4"] = 3.5
    wb.save(book)
    r = _web("xl_sync", path=out, out=str(tmp_path / "n3.pdf"), sheet=book)
    assert r["to_qs"] == 1 and r["doc_changed"]
    import fitz
    got = {g["name"]: g for g in est.lines(fitz.open(str(tmp_path / "n3.pdf")))}
    assert got["Carpet"]["unit_cost"] == 3.5
    _web("xl_unlink", path=str(tmp_path / "n3.pdf"), out=str(tmp_path / "n4.pdf"))
    assert _web("xl_link", path=str(tmp_path / "n4.pdf"))["link"] is None
    _web("xl_new", out=str(tmp_path / "new.xlsx"))
    assert "My Pricing" in openpyxl.load_workbook(str(tmp_path / "new.xlsx")).sheetnames


def test_web_regional_window_runs_headless(tmp_path):
    from test_webqt import _run
    from test_webapi import _path
    job = _path(tmp_path)
    got = _run("""
from app import webapi
call = lambda n, **a: json.loads(webapi.call(n, json.dumps(a)))
s = call("dlg_open", name="regional", path=%r)
assert s["ok"], s
tables = [r for r in s["rows"] if r["kind"] == "table"]
print(json.dumps({"heads": [t["heads"] for t in tables],
                  "buttons": [r.get("text") or r.get("label") for r in s["rows"] if r["kind"] == "button"]}))
""" % job, tmp_path)
    assert any("Materials" in h for h in got["heads"]), got
    assert any("Use for This Job" in (b or "") for b in got["buttons"]), got


def test_web_wiring_for_sync_and_excel():
    import sys
    from app import webapi
    mods = open(os.path.join(ROOT, "tools", "web_modules.txt")).read().split()
    for m in ("app.statewages", "app.regionaldb", "app.regionaldb_ui",
              "app.syncfolder", "app.xlsync", "app.webapi_sync"):
        assert m in mods, m
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import build_web_app
    assert "web-sync.js" in build_web_app.SCRIPTS
    assert "regional_costs.json" in build_web_app.APP_DATA
    js = open(os.path.join(ROOT, "web_app", "web-sync.js"), encoding="utf-8").read()
    for name in ("sync_run", "sync_take", "sync_make", "xl_sync", "xl_resolve",
                 "xl_new", "xl_unlink", "sync_put_back", "sync_dismiss"):
        assert f'"{name}"' in js and name in webapi.CALLS, name
    assert "regional" in webapi.DIALOGS
    phone = open(os.path.join(ROOT, "web_app", "web-phone.js"), encoding="utf-8").read()
    assert '"qsWebSync"' in phone and "qsWebSync: SVG(" in phone


def test_trade_rates_before_the_price_database_has_the_starter_book(home):
    rates = regionaldb.trade_rates("TX")
    assert rates["Carpenter"] == pytest.approx(34.53)
    assert regionaldb.trade_rates("Nowhere") == {}
