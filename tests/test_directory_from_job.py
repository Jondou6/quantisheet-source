"""Add From This Job: the Company Directory picks up the companies
already on a job (made-up companies)."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import settings, subdir                              # noqa: E402


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)


class Store:
    name = "Shelter Cove"

    def __init__(self):
        self.recs = {
            "member": [
                {"name": "Ann Architect", "company": "Design Group",
                 "role": "Architect", "email": "ann@design.example"},
                {"name": "Steve Rogers", "company": "Dig Co",
                 "role": "Subcontractor", "email": "steve@dig.example",
                 "phone": "555-0101", "trade": "Sitework"},
                {"name": "Pat Parts", "company": "Supply House",
                 "role": "Supplier", "email": "pat@supply.example"}],
            "bidpkg": [
                {"title": "Electrical", "trades": "26 Electrical",
                 "bidders": [
                     {"company": "Volt LLC", "contact": "Vic",
                      "email": "vic@volt.example; b@volt.example",
                      "phone": "555-0102"},
                     {"company": "DIG CO.", "email": "est@dig.example"}]}],
            "commitment": [
                {"title": "Sitework", "vendor": "Steve Rogers",
                 "type": "Subcontract"},
                {"title": "Rebar", "vendor": "Steel Yard",
                 "type": "Purchase Order"}],
            "cost": [
                {"vendor": "Ready Mix Co", "cost_code": "03 30 00"},
                {"vendor": "(from accounting)", "cost_code": "01 50 00"},
                {"vendor": "ap@billing.example", "cost_code": "01 50 00"}]}

    def list(self, coll):
        return list(self.recs.get(coll, []))


def test_job_companies_are_found_once_each():
    rows = subdir.from_project(Store())
    by = {r["company"]: r for r in rows}
    assert list(by) == ["Dig Co", "Supply House", "Volt LLC", "Steel Yard",
                        "Ready Mix Co"]
    dig = by["Dig Co"]
    assert dig["contact"] == "Steve Rogers" and dig["phone"] == "555-0101"
    assert dig["email"] == "steve@dig.example" and dig["trade"] == "Sitework"
    assert dig["source"] == "From Shelter Cove"
    assert by["Supply House"]["type"] == "Supplier"
    volt = by["Volt LLC"]
    assert volt["email"] == "vic@volt.example" and volt["division"] == "26"
    assert volt["trade"] == "26 Electrical"
    assert by["Steel Yard"]["type"] == "Supplier"
    assert by["Ready Mix Co"]["division"] == "03"
    assert "Design Group" not in by            # the architect is not a sub


def test_only_new_ones_are_added_and_only_once():
    subdir.upsert({"company": "Volt, LLC", "email": "old@volt.example",
                   "notes": "ours"})
    store = Store()
    new = subdir.new_from_project(store)
    assert [r["company"] for r in new] == ["Dig Co", "Supply House",
                                           "Steel Yard", "Ready Mix Co"]
    assert subdir.add_from_project(store) == 4
    assert subdir.add_from_project(store) == 0
    cs = subdir.load()
    assert len(cs) == 5 and all(c.get("id") for c in cs)
    volt = next(c for c in cs if c["company"] == "Volt, LLC")
    assert volt["email"] == "old@volt.example" and volt["notes"] == "ours"
    assert subdir.search("sitework")[0]["company"] == "Dig Co"


def test_window_button_and_hint(qtbot, monkeypatch):
    from PySide6.QtWidgets import QMessageBox, QWidget
    from app import subdir_ui
    said = []
    monkeypatch.setattr(QMessageBox, "information",
                        lambda *a: said.append(a[2]))
    monkeypatch.setattr(QMessageBox, "question",
                        lambda *a: (said.append(a[2]), QMessageBox.Yes)[1])

    class Center(QWidget):
        pass
    c = Center()
    qtbot.addWidget(c)
    c.store = Store()
    page = subdir_ui.DirectoryPage(c)
    qtbot.addWidget(page)
    page.refresh()
    assert "5 company(ies) on this job" in page.hint.text()
    assert page.w.from_job() == 5
    assert "Add 5 company(ies)" in said[-1] and "Volt LLC" in said[-1]
    page.refresh()
    assert page.hint.text() == ""
    assert page.w.table.rowCount() == 5
    assert page.w.from_job() == 0 and "already in your directory" in said[-1]
    w = subdir_ui.DirectoryWidget()
    qtbot.addWidget(w)
    assert w.from_job() == 0 and "Open a project" in said[-1]
