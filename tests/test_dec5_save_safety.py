"""Dec 5 stress test: AutoSave then Ctrl+S wrote a PDF that reopened with
no pages, every Save after an AutoSave said someone else had changed the
file, and measurement labels were drawn sideways on rotated sheets.

* A second incremental save of the same open document (MuPDF 1.28) writes
  a broken trailer: the document is now reopened after every in-place save.
* Every save is read back before it is kept; a full rewrite that doesn't
  read back leaves the file on disk as it was.
* AutoSave remembers what it wrote (no false warning) and never writes
  over someone else's save.
* A damaged file offers QuantiSheet's own good copy (.bak / versions).
* Labels and count numbers read upright on /Rotate 90, 180 and 270 sheets.
"""
import os

import fitz
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import annotate, autosave, jobsafe, settings          # noqa: E402
from app import main_window as mw                             # noqa: E402
from app import openerrors                                    # noqa: E402
from test_gui import win, qapp, ANSWERS                       # noqa: E402,F401


def _whole(path, pages=None):
    d = fitz.open(path)
    try:
        assert not d.is_repaired, f"{path} needed repair"
        assert d.page_count > 0
        if pages is not None:
            assert d.page_count == pages
        return sum(len(list(p.annots())) for p in d)
    finally:
        d.close()


def _mark(win, x=100):
    win._view.apply_marks([(0, "add_rect", {"rect": [x, 100, x + 60, 160]})])
    assert win._view.dirty


# ---- the MuPDF behaviour this guards against ---------------------------------

def test_mupdf_second_incremental_save_of_one_open_doc(tmp_path):
    """Documents why the fix reopens after an in-place save. If a later
    PyMuPDF stops breaking the file, this test still passes."""
    p = str(tmp_path / "a.pdf")
    d = fitz.open()
    d.new_page()
    d.save(p)
    d.close()
    d = fitz.open(p)
    d[0].add_rect_annot((10, 10, 50, 50))
    d.save(p, incremental=True, encryption=fitz.PDF_ENCRYPT_KEEP)
    d.close()
    d = fitz.open(p)                            # reopened: fine again
    d[0].add_rect_annot((60, 10, 90, 50))
    d.save(p, incremental=True, encryption=fitz.PDF_ENCRYPT_KEEP)
    d.close()
    assert mw.saved_file_ok(p, 1)


# ---- AutoSave then Save ----------------------------------------------------------

def test_autosave_then_save_keeps_a_whole_file(qapp, win, monkeypatch):
    path = win._path
    pages = win._view.doc.page_count
    settings.set("autosave_mode", "file")
    win.autosaver.restart()
    asked = []
    real = win._changed_on_disk
    monkeypatch.setattr(win, "_changed_on_disk",
                        lambda p, ask=None: asked.append(p) or real(
                            p, ask=lambda: "overwrite"))
    before = _whole(path)
    for i in range(3):                       # AutoSave, Save, again...
        _mark(win, 100 + 70 * i)
        assert win.autosaver.tick(force=True) == 1
        assert not jobsafe.changed_since(path, win._view._seen), \
            "AutoSave left the 'someone else changed it' check stale"
        assert _whole(path, pages) == before + 2 * i + 1
        assert win.save_file()               # nothing new since AutoSave
        assert _whole(path, pages) == before + 2 * i + 1
        _mark(win, 100 + 70 * i + 35)
        assert win.save_file()
        assert _whole(path, pages) == before + 2 * i + 2
    # the box never came up: nobody else changed the file
    assert all(not jobsafe.changed_since(p, win._view._seen) for p in asked)
    # and the open tab is the saved file
    assert win._view.doc.name == os.path.abspath(path) or \
        win._view.doc.name == path


def test_save_twice_in_a_row_with_changes(qapp, win):
    path = win._path
    for x in (100, 200, 300):
        _mark(win, x)
        assert win.save_file()
        _whole(path, win._view.doc.page_count)


def test_no_false_warning_box_after_autosave(qapp, win, monkeypatch):
    settings.set("autosave_mode", "file")
    _mark(win)
    assert win.autosaver.tick(force=True) == 1
    boxes = []
    monkeypatch.setattr(mw.QMessageBox, "exec",
                        lambda self: boxes.append(self.text()) or 0)
    _mark(win, 250)
    assert win.save_file()
    assert not [b for b in boxes if "changed by someone" in b]


def test_autosave_never_overwrites_someone_elses_save(qapp, win):
    path = win._path
    settings.set("autosave_mode", "file")
    _mark(win)
    # someone else saves the file (a whole new version)
    other = fitz.open(path)
    other[0].insert_text((50, 50), "their change")
    their = path + ".theirs.pdf"
    other.save(their)
    other.close()
    # their save lands in the file itself: Windows won't let a file be
    # renamed over one this program has open (MuPDF holds it, as other
    # Windows PDF editors do), so a save over it writes in place, as
    # QuantiSheet's own does (savesafe.write_whole)
    with open(their, "rb") as src:
        theirs = src.read()
    os.remove(their)
    with open(path, "r+b") as f:
        f.write(theirs)
        f.truncate()
    assert open(path, "rb").read() == theirs
    assert win.autosaver.tick(force=True) == 1       # a recovery copy
    assert open(path, "rb").read() == theirs          # theirs untouched
    assert "someone else" in win.autosaver.problem
    assert os.path.exists(autosave.recovery_paths(win._view, path)[0])
    assert win._view.dirty


# ---- a save that doesn't read back is never kept ---------------------------------

def test_full_rewrite_that_doesnt_read_back_leaves_the_file(qapp, win,
                                                            monkeypatch):
    path = win._path
    win._view.needs_full_save = True         # forces the whole-file path
    _mark(win)
    on_disk = open(path, "rb").read()
    monkeypatch.setattr(mw, "saved_file_ok", lambda *a, **k: False)
    with pytest.raises(RuntimeError, match="not changed"):
        win._write(path)
    assert open(path, "rb").read() == on_disk
    assert not os.path.exists(path + ".quantisheet-tmp")
    assert not win._view.doc.is_closed       # the tab still has the work


def test_bad_incremental_save_is_rewritten_whole(qapp, win, monkeypatch):
    path = win._path
    _mark(win)
    calls = []
    real = mw.saved_file_ok

    def first_bad(p, *a, **k):
        calls.append(p)
        return False if len(calls) == 1 else real(p, *a, **k)
    monkeypatch.setattr(mw, "saved_file_ok", first_bad)
    win._write(path)
    assert len(calls) == 2 and calls[1].endswith(".quantisheet-tmp")
    monkeypatch.setattr(mw, "saved_file_ok", real)
    _whole(path, win._view.doc.page_count)


def test_saved_file_ok(tmp_path):
    p = str(tmp_path / "ok.pdf")
    d = fitz.open()
    d.new_page()
    d.new_page()
    d.save(p)
    d.close()
    assert mw.saved_file_ok(p, 2)
    assert not mw.saved_file_ok(p, 3)
    data = open(p, "rb").read()
    bad = str(tmp_path / "bad.pdf")
    open(bad, "wb").write(data[:data.rfind(b"xref")])
    assert not mw.saved_file_ok(bad)
    assert not mw.saved_file_ok(str(tmp_path / "missing.pdf"))


# ---- a damaged file offers the good copy -----------------------------------------

def _two_pages(path):
    d = fitz.open()
    d.new_page()
    d.new_page()
    d.save(path)
    d.close()


def test_damaged_file_offers_the_backup(qapp, win, tmp_path):
    path = str(tmp_path / "job.pdf")
    _two_pages(path)
    good = open(path, "rb").read()
    open(path + ".bak", "wb").write(good)
    open(path, "wb").write(good[:good.rfind(b"xref")] + b"garbage")
    offered = []
    assert win._open_failed(path, ValueError("no pages"), "damaged",
                            recover=lambda head, c: offered.append(c) or 0)
    assert offered and offered[0][0]["kind"] == "backup"
    assert open(path, "rb").read() == good              # put back
    aside = str(tmp_path / "job (damaged).pdf")
    assert os.path.exists(aside)                        # damaged one kept
    assert os.path.normcase(win._path) == os.path.normcase(path)


def test_damaged_file_offers_the_last_version(tmp_path):
    from app import versions
    path = str(tmp_path / "job.pdf")
    _two_pages(path)
    versions.auto_revision(path, open(path, "rb").read())
    open(path, "wb").write(b"%PDF-1.7\nbroken")
    copies = openerrors.good_copies(path)
    assert [c["kind"] for c in copies] == ["version"]
    assert "last saved version" in copies[0]["label"]


def test_damaged_file_cancel_changes_nothing(qapp, win, tmp_path):
    path = str(tmp_path / "job.pdf")
    _two_pages(path)
    good = open(path, "rb").read()
    open(path + ".bak", "wb").write(good)
    open(path, "wb").write(b"%PDF-1.7\nbroken")
    assert not win._open_failed(path, ValueError("no pages"), "damaged",
                                recover=lambda head, c: None)
    assert open(path, "rb").read() == b"%PDF-1.7\nbroken"
    assert not os.path.exists(str(tmp_path / "job (damaged).pdf"))


def test_no_good_copy_still_offers_repair(qapp, win, tmp_path):
    path = str(tmp_path / "x.pdf")
    _two_pages(path)
    data = open(path, "rb").read()
    open(path, "wb").write(data[:data.rfind(b"xref")])
    assert openerrors.good_copies(path) == []
    asked = []
    win._open_failed(path, RuntimeError("syntax error"),
                     ask=lambda t: asked.append(t) or False,
                     recover=lambda *a: pytest.fail("nothing to offer"))
    assert asked


# ---- labels upright on rotated sheets --------------------------------------------

def _ink_box(page, annot):
    """Width and height, as the reader sees them, of an annotation."""
    r = fitz.Rect(annot.rect) * page.rotation_matrix
    return r.width, r.height


@pytest.mark.parametrize("rot", [0, 90, 180, 270])
def test_measure_labels_upright_on_rotated_sheets(rot):
    d = fitz.open()
    pg = d.new_page(width=800, height=600)
    pg.set_rotation(rot)
    annotate.apply_op(d, {"kind": "add_polyline", "page": 0, "id": "l1",
                          "payload": {"pts": [[100, 100], [300, 100]],
                                      "label": "Wall: 20.00 ft",
                                      "measure": {"type": "length",
                                                  "value": 20, "unit": "ft",
                                                  "group": "Wall"}}},
                      fresh=True)
    annotate.apply_op(d, {"kind": "add_count", "page": 0, "id": "c1",
                          "payload": {"pt": [400, 300], "n": 12,
                                      "measure": {"type": "count",
                                                  "value": 1, "unit": "ea",
                                                  "group": "Doors"}}},
                      fresh=True)
    pg = d[0]
    texts = [a for a in pg.annots() if a.type[0] == fitz.PDF_ANNOT_FREE_TEXT]
    assert len(texts) >= 2
    for a in texts:
        w, h = _ink_box(pg, a)
        assert w > h, f"label {a.info.get('content')!r} is sideways"
        rt, rv = d.xref_get_key(a.xref, "Rotate")
        assert (int(rv) if rt == "int" else 0) % 360 == rot
    # the label still sits beside the line, as the reader sees it
    lab = [a for a in texts if "Wall" in (a.info.get("content") or "")][0]
    line_mid = fitz.Point(200, 100) * pg.rotation_matrix
    lr = fitz.Rect(lab.rect) * pg.rotation_matrix
    assert abs(lr.x0 - (line_mid.x + 4)) < 1.5


def test_relabel_keeps_the_label_in_place_on_rotated_sheet():
    d = fitz.open()
    pg = d.new_page(width=800, height=600)
    pg.set_rotation(270)
    pt = fitz.Point(250, 120)
    a = annotate._label(pg, pt, "10 ft", 8, (1, 0, 0), True)
    r = fitz.Rect(a.rect)
    again = annotate._label_anchor(pg, r)
    # (MuPDF grows a boxed label by half its border, as on a flat sheet)
    assert abs(again.x - pt.x) <= 0.5 and abs(again.y - pt.y) <= 0.5


def test_no_good_copy_asks_before_repairing(qapp, win, tmp_path, monkeypatch):
    """Without a good copy the usual "Repair a copy now?" box is still
    asked - never a repair without asking."""
    path = str(tmp_path / "y.pdf")
    _two_pages(path)
    data = open(path, "rb").read()
    open(path, "wb").write(data[:data.rfind(b"xref")])
    asked = []
    monkeypatch.setattr(mw.QMessageBox, "warning", staticmethod(
        lambda *a, **k: asked.append(a[2]) or mw.QMessageBox.Cancel))
    assert not win._open_failed(path, RuntimeError("syntax error"))
    assert asked and "Repair a copy now?" in asked[0]
    assert not os.path.exists(str(tmp_path / "y (repaired).pdf"))
