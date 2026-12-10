"""Signing templates and bulk send (made-up contracts, a stand-in hub)."""
import json
import os

import fitz
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import esign, esign_bulk, mail                       # noqa: E402
from test_esign import _contract, _fields, env                # noqa: E402,F401
from test_gui import ANSWERS, qapp, win                       # noqa: E402,F401

LAYOUT = [(0, "signature", 0, (120, 576, 260, 604)),
          (0, "date", 0, (360, 588, 450, 604)),
          (0, "signature", 1, (120, 626, 260, 654))]
ME = {"name": "Pat Morgan", "email": "jon@example.com", "order": 2}


def _made(tmp, name="SC-002.pdf"):
    path = _contract(tmp / name)
    _fields(path, LAYOUT)
    return str(path)


def test_template_round_trip(env):
    tmp = env[0]
    doc = fitz.open(_made(tmp))
    tpl = esign_bulk.save(esign_bulk.make(
        doc, "Subcontract", ["Subcontractor", "Project Manager"],
        "Subcontract", "Please sign.", 14))
    assert tpl["roles"] == ["Subcontractor", "Project Manager"]
    assert len(tpl["fields"]) == 3 and tpl["days"] == 14
    assert list(esign_bulk.templates()) == ["Subcontract"]
    other = fitz.open(str(_contract(tmp / "SC-003.pdf")))
    marks, skipped = esign_bulk.marks(other, tpl)
    assert len(marks) == 3 and skipped == 0
    from app import annotate
    for pno, kind, payload in marks:
        annotate.apply_op(other, annotate.new_op(kind, pno, **payload))
    got = esign.fields(other)
    assert [(f["kind"], f["signer"]) for f in got] == \
        [("signature", 0), ("date", 0), ("signature", 1)]
    for f, (_p, _k, _s, rect) in zip(got, LAYOUT):
        assert f["rect"] == pytest.approx(rect, abs=0.6)
    # used a second time: nothing is doubled up
    assert esign_bulk.marks(other, tpl) == ([], 0)


def test_template_needs_boxes_and_a_name(env):
    tmp = env[0]
    plain = fitz.open(str(_contract(tmp / "plain.pdf")))
    with pytest.raises(esign.ESignError):
        esign_bulk.make(plain, "X")
    with pytest.raises(esign.ESignError):
        esign_bulk.make(fitz.open(_made(tmp)), "  ")
    tpl = esign_bulk.make(fitz.open(_made(tmp, "b.pdf")), "T", ["Sub"])
    assert tpl["roles"] == ["Sub", "Signer 2"]


def test_template_other_page_size_and_fewer_pages(env):
    tmp = env[0]
    doc = fitz.open(_made(tmp))
    tpl = esign_bulk.make(doc, "T")
    tpl["fields"].append(dict(tpl["fields"][0], page=3))
    big = fitz.open()
    big.new_page(width=1190, height=1684)          # twice A4
    marks, skipped = esign_bulk.marks(big, tpl)
    assert skipped == 1 and len(marks) == 3
    assert marks[0][2]["rect"] == pytest.approx([240, 1152, 520, 1208],
                                                abs=1)


def test_template_file_export_import(env):
    tmp = env[0]
    esign_bulk.save(esign_bulk.make(fitz.open(_made(tmp)), "Waiver",
                                    ["Sub"], message="Thanks"))
    out = esign_bulk.export_file("Waiver", str(tmp / "w.qssign"))
    esign_bulk.delete("Waiver")
    assert esign_bulk.templates() == {}
    tpl = esign_bulk.import_file(out)
    assert tpl["name"] == "Waiver" and tpl["message"] == "Thanks"
    assert len(esign_bulk.templates()["Waiver"]["fields"]) == 3
    bad = tmp / "bad.qssign"
    bad.write_text(json.dumps({"name": "x", "fields": [{"kind": "nope"}]}))
    with pytest.raises(esign.ESignError):
        esign_bulk.import_file(str(bad))
    bad.write_text("not json")
    with pytest.raises(esign.ESignError):
        esign_bulk.import_file(str(bad))
    with pytest.raises(esign.ESignError):
        esign_bulk.export_file("Missing", str(tmp / "m.qssign"))


def test_parse_people():
    people, bad = esign_bulk.parse_people(
        "Name,Email\n"
        "Lee Volt, lee@volt.example\n"
        "sam@pipe.example\tSam Pipe\n"
        "\"Rivera, Ana\" <ana@rivera.example>\n"
        "kim.stone@stone.example\n"
        "LEE@volt.example, Lee again\n"
        "No address here\n\n")
    assert people == [
        {"name": "Lee Volt", "email": "lee@volt.example"},
        {"name": "Sam Pipe", "email": "sam@pipe.example"},
        {"name": "Rivera, Ana", "email": "ana@rivera.example"},
        {"name": "Kim Stone", "email": "kim.stone@stone.example"}]
    assert bad == ["No address here"]


def test_bulk_send_separate_requests(env):
    tmp, H, Client = env
    path = _made(tmp)
    people = [{"name": "Lee Volt", "email": "lee@volt.example"},
              {"name": "Sam Pipe", "email": "sam@pipe.example"},
              {"name": "Ana Rivera", "email": "ana@rivera.example"}]
    seen = []
    sent, failed = esign_bulk.bulk_send(
        path, people, [{"name": "", "email": "", "order": 1}, ME], 0,
        "Lien waiver", "Please sign.",
        progress=lambda i, n, p: seen.append((i, n, p["name"])))
    assert failed == [] and len(sent) == 3
    assert len({e["id"] for e in sent}) == 3
    assert len({e["batch"] for e in sent}) == 1
    assert [e["title"] for e in sent] == [
        "Lien waiver - Lee Volt", "Lien waiver - Sam Pipe",
        "Lien waiver - Ana Rivera"]
    for e, p in zip(sent, people):
        assert [s["email"] for s in e["signers"]] == \
            [p["email"], "jon@example.com"]
        assert e["signers"][0]["link"] != sent[0]["signers"][1]["link"]
    reg = esign.registry()
    assert all(reg[e["id"]]["batch"] == sent[0]["batch"] for e in sent)
    # each person was emailed their own link; the second signer waits
    to = [m["to"][0] if isinstance(m, dict) else m[0][0]
          for m in mail.OUTBOX]
    assert sorted(to) == sorted(p["email"] for p in people)
    assert seen[0] == (0, 3, "Lee Volt") and len(seen) == 3
    summ = esign_bulk.summary(reg.values())[sent[0]["batch"]]
    assert summ["total"] == 3 and summ["completed"] == 0
    assert sorted(summ["waiting"]) == ["Ana Rivera", "Lee Volt", "Sam Pipe"]


def test_bulk_send_one_failure_does_not_stop_the_rest(env, monkeypatch):
    tmp, H, Client = env
    path = _made(tmp)
    real = esign.send

    def send(p, signers, *a, **k):
        if signers[0]["email"].startswith("sam@"):
            raise OSError("relay did not answer")
        return real(p, signers, *a, **k)
    monkeypatch.setattr(esign, "send", send)
    people = [{"name": "Lee Volt", "email": "lee@volt.example"},
              {"name": "Sam Pipe", "email": "sam@pipe.example"},
              {"name": "Ana Rivera", "email": "ana@rivera.example"}]
    sent, failed = esign_bulk.bulk_send(path, people,
                                        [{"name": "", "email": ""}, ME])
    assert [e["signers"][0]["name"] for e in sent] == ["Lee Volt",
                                                       "Ana Rivera"]
    assert failed == [(people[1], "relay did not answer")]


def test_bulk_send_limits_and_stop(env):
    tmp = env[0]
    path = _made(tmp)
    with pytest.raises(esign.ESignError):
        esign_bulk.bulk_send(path, [], [ME])
    many = [{"name": f"P{i}", "email": f"p{i}@x.example"}
            for i in range(esign_bulk.MAX_BULK + 1)]
    with pytest.raises(esign.ESignError):
        esign_bulk.bulk_send(path, many, [{"name": "", "email": ""}, ME])
    with pytest.raises(esign.ESignError):
        esign_bulk.bulk_send(path, many[:2], [ME], slot=4)
    # boxes for two signers but one listed: stops at the first, not 200
    sent, failed = esign_bulk.bulk_send(path, many[:50],
                                        [{"name": "", "email": ""}])
    assert sent == [] and len(failed) == 1
    # Stop on the progress box
    sent, failed = esign_bulk.bulk_send(
        path, many[:5], [{"name": "", "email": ""}, ME],
        progress=lambda i, n, p: i < 2)
    assert len(sent) == 2 and failed == []


def test_dialogs(env, win, monkeypatch):
    tmp = env[0]
    from PySide6.QtWidgets import QMessageBox
    from app import esign_bulk_ui as ui
    from app.esign_ui import RequestDialog, TrackerDialog
    monkeypatch.setattr(QMessageBox, "question",
                        lambda *a, **k: QMessageBox.Yes)
    monkeypatch.setattr(QMessageBox, "information",
                        lambda *a, **k: print("INFO", a[1:]))
    monkeypatch.setattr(QMessageBox, "warning",
                        lambda *a, **k: print("WARN", a[1:]))
    win.open_path(_made(tmp))
    d = RequestDialog(win)
    d.roles = ["Subcontractor", "Project Manager"]
    d.msg.setPlainText("Please sign and return.")
    tpl = ui.save_template(d, "Subcontract")
    assert tpl and d.tpl.currentText() == "Subcontract"
    d.close()
    # another PDF: Use puts the boxes on in one undo step
    win.open_path(str(_contract(tmp / "SC-004.pdf")))
    d = RequestDialog(win)
    assert d.tpl.count() == 1
    assert ui.use_template(d) == 3
    assert len(esign.fields(win._view.doc)) == 3
    assert d.msg.toPlainText() == "Please sign and return."
    assert d.who.itemText(1).endswith("Project Manager") or \
        "Pat Morgan" in d.who.itemText(0)
    win.undo()
    assert esign.fields(win._view.doc) == []
    assert ui.use_template(d) == 3
    # bulk: row 2 is blank, so the list fills it; row 1 is me
    d.signers.item(0, 0).setText("Pat Morgan")
    d.signers.item(0, 1).setText("jon@example.com")
    b = ui.BulkDialog(d)
    assert b.slot.currentIndex() == 1
    b.text.setPlainText("Lee Volt, lee@volt.example\n"
                        "Sam Pipe, sam@pipe.example\nnobody\n")
    assert "2 people" in b.count.text() and "nobody" in b.count.text()
    assert b.go.isEnabled()
    b.send()
    assert len(b.sent) == 2 and not b.failed
    assert [s["name"] for s in b.sent[0]["signers"]] == ["Pat Morgan",
                                                         "Lee Volt"]
    t = TrackerDialog(win)
    assert t.table.rowCount() == 2
    t.table.selectRow(0)
    assert "bulk send of 2" in t.info.text()
    t.close()
    d.close()
