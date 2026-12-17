"""New RFI Here drops a pin (Dec 12, chief's audit, Jon's yes).
Made-up files."""
import os

import fitz
import pytest

from app import annotate, rfilog


def _sheet(path=None, pages=2):
    d = fitz.open()
    for i in range(pages):
        p = d.new_page(width=1728, height=1152)
        p.insert_text((1300, 1100), f"A{i + 1}.1", fontsize=20)
    if path:
        d.save(path)
        d.close()
        return path
    return d


# ---- the log (desktop, web and scripts share it) ---------------------------

def test_add_pin_links_the_rfi_to_a_pin():
    d = _sheet()
    it = rfilog.add_pin(d, 1, (400, 300), title="Door 104 hardware?",
                        question="Which set goes on door 104?")
    assert it["number"] == "RFI-001" and it["page"] == 1
    assert it["sheet"] and it["status"] == "Open"
    pg = d[1]                       # kept: its markups live on it
    found = annotate.find_annots(pg, it["markup"])
    assert len(found) == 1
    a = found[0]
    assert rfilog.is_pin(d, a)
    assert abs(a.rect.x0 - 400) < 2 and abs(a.rect.y0 - 300) < 2
    text = a.info["content"]
    assert text.startswith("[RFI-001 · Open]\nDoor 104 hardware?\n")
    assert "Which set goes on door 104?" in text
    assert rfilog.item_for_annot(d, 1, a)["id"] == it["id"]


def test_pin_tag_follows_the_status_and_survives_saving(tmp_path):
    d = _sheet()
    it = rfilog.add_pin(d, 0, (100, 100), title="Q")
    rfilog.update(d, it["id"], status="Answered")
    p = str(tmp_path / "j.pdf")
    d.save(p)
    d2 = fitz.open(p)
    pg = d2[0]
    a = annotate.find_annots(pg, it["markup"])[0]
    assert a.info["content"].startswith("[RFI-001 · Answered]")
    assert rfilog.item_for_annot(d2, 0, a)["number"] == "RFI-001"


def test_pin_stays_on_the_page_near_the_edge():
    d = _sheet()
    it = rfilog.add_pin(d, 0, (5000, -40), title="Edge")
    pg = d[0]
    a = annotate.find_annots(pg, it["markup"])[0]
    assert pg.rect.contains(a.rect)


def test_pin_numbers_follow_on():
    d = _sheet()
    rfilog.add(d, "RFI", title="first")
    it = rfilog.add_pin(d, 0, (50, 50), title="second")
    assert it["number"] == "RFI-002"


def test_bad_page_is_refused():
    d = _sheet()
    with pytest.raises(ValueError):
        rfilog.add_pin(d, 9, (10, 10))


# ---- the web (app/webapi.py, run by web-rfipin.js) --------------------------

def test_web_pin_from_a_pdf_point(tmp_path):
    from app import webapi
    src = _sheet(str(tmp_path / "job.pdf"))
    out = str(tmp_path / "next.pdf")
    # PDF.js gives PDF space: origin at the bottom left
    got = webapi.rfi_pin(src, out, 0, 400, 1152 - 300,
                         {"title": "Footing at grid C?",
                          "question": "Depth not shown", "due": "2026-12-20"})
    assert got["number"] == "RFI-001" and got["page"] == 0
    d = fitz.open(out)
    it = rfilog.items(d)[0]
    assert it["due"] == "2026-12-20" and it["question"] == "Depth not shown"
    pg = d[0]
    a = annotate.find_annots(pg, it["markup"])[0]
    assert abs(a.rect.x0 - 400) < 2 and abs(a.rect.y0 - 300) < 2
    lst = webapi.rfi_list(out)
    assert [x["number"] for x in lst["items"]] == ["RFI-001"]
    assert lst["items"][0]["pin"] is True


def test_web_pin_on_a_rotated_page(tmp_path):
    from app import webapi
    d = _sheet()
    d[0].set_rotation(90)
    src = str(tmp_path / "r.pdf")
    d.save(src)
    out = str(tmp_path / "r2.pdf")
    webapi.rfi_pin(src, out, 0, 200, 900, {"title": "Rotated"})
    d2 = fitz.open(out)
    it = rfilog.items(d2)[0]
    pg = d2[0]
    a = annotate.find_annots(pg, it["markup"])[0]
    # PDF space (200, 900) is the unrotated page's (200, 1152 - 900)
    assert abs(a.rect.x0 - 200) < 2 and min(abs(a.rect.y0 - 252),
                                            abs(a.rect.y1 - 252)) < 2


# ---- the desktop ------------------------------------------------------------

@pytest.fixture
def win(tmp_path, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6.QtWidgets")
    from PySide6.QtWidgets import QApplication, QMessageBox
    from app import settings
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)
    for name in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: 0))
    monkeypatch.setattr(QMessageBox, "exec", lambda self: 0)
    monkeypatch.setenv("QUANTISHEET_SMOKE", "1")
    from app.main_window import MainWindow
    w = MainWindow()
    w.resize(1300, 900)
    yield w, tmp_path, app
    for v in w._all_views():
        v.dirty = False
    w.close()
    w.deleteLater()
    app.processEvents()


def test_desktop_new_rfi_here_drops_a_pin(win, monkeypatch):
    from app import rfi_ui
    w, tmp, app = win
    monkeypatch.setattr(rfi_ui.RfiDialog, "exec", lambda self: 1)
    assert w.open_path(_sheet(str(tmp / "p.pdf")))
    app.processEvents()
    v = w._view
    pt = fitz.Point(300, 400)
    it = w.new_rfi_at(pt)
    assert it and it["markup"] and it["page"] == 0
    a = annotate.find_annots(v.pg, it["markup"])[0]
    want = annotate.to_page(v.pg, pt)
    assert abs(a.rect.x0 - want.x) < 2 and abs(a.rect.y0 - want.y) < 2
    assert a.info["content"].startswith(rfilog.tag_of_item(it))
    # right-click the pin: Open RFI-001… (not Create RFI From This Markup)
    v.select(a)
    assert v._rfi_menu_label() == f"Open {it['number']}…"
    opened = []
    monkeypatch.setattr(w.rfis, "edit", lambda r=None: opened.append(
        w.rfis._selected(r)["id"]))
    w.new_rfi("RFI", from_selection=True)
    assert opened == [it["id"]]
    assert len(rfilog.items(v.doc)) == 1          # no second RFI
    # Go To in the log comes back to the pin
    went = []
    monkeypatch.setattr(w, "_go_annot", lambda p, r: went.append((p, r)))
    w.rfis.refresh()
    w.rfis.table.selectRow(0)
    w.rfis.go()
    assert went == [(0, it["markup"])]
    # one Undo takes the pin back
    assert v.history.undo_label() == f"New RFI Here ({it['number']})"
    w.undo()
    v = w._view
    pg = v.doc[0]
    assert not annotate.find_annots(pg, it["markup"])
    assert rfilog.items(v.doc) == []


def test_desktop_cancel_leaves_the_drawing_alone(win, monkeypatch):
    from app import rfi_ui
    w, tmp, app = win
    monkeypatch.setattr(rfi_ui.RfiDialog, "exec", lambda self: 0)
    assert w.open_path(_sheet(str(tmp / "p.pdf")))
    app.processEvents()
    n = len(list(annotate.iter_annots(w._view.pg)))
    assert w.new_rfi_at(fitz.Point(300, 400)) is None
    assert len(list(annotate.iter_annots(w._view.pg))) == n
    assert rfilog.items(w._view.doc) == []
