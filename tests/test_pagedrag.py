"""Dragging page thumbnails reorders the pages (Nov 30, Jon: "The drag
and drop feature is not working trying to move pdf pages when trying to
organize them"). Qt's snap mode only moved the pictures; the drop is now
handled by the lists themselves. Made-up pages only."""
import os

import fitz
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import pagedrag                                     # noqa: E402
from test_gui import win, qapp                               # noqa: E402,F401


def _doc(path, n=6):
    d = fitz.open()
    for i in range(n):
        d.new_page().insert_text((72, 72), f"PAGE {i + 1}", fontsize=20)
    d.save(path)
    return path


def _texts(doc):
    return [doc[i].get_text().strip() for i in range(doc.page_count)]


def test_new_order():
    assert pagedrag.new_order(5, [3], 0) == [3, 0, 1, 2, 4]
    assert pagedrag.new_order(5, [0], 5) == [1, 2, 3, 4, 0]
    assert pagedrag.new_order(5, [0], 3) == [1, 2, 0, 3, 4]
    assert pagedrag.new_order(5, [1, 3], 0) == [1, 3, 0, 2, 4]
    assert pagedrag.new_order(5, [3, 1], 5) == [0, 2, 4, 1, 3]
    assert pagedrag.new_order(5, [2], 2) == [0, 1, 2, 3, 4]   # in place
    assert pagedrag.new_order(5, [2], 3) == [0, 1, 2, 3, 4]
    assert pagedrag.new_order(5, [9, -1], 0) == [0, 1, 2, 3, 4]


def _drop(view, row, after=False):
    """Play the drop of the view's selected items onto row `row` (its
    left/top half, or the other half with `after`), the way a mouse drag
    ends: a real QDropEvent carrying the list's own drag data."""
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtGui import QDropEvent
    from PySide6.QtWidgets import QListView
    r = view.visualItemRect(view.item(row))
    across = view.flow() == QListView.LeftToRight and view.isWrapping()
    if across:
        pt = QPoint(r.right() - 3 if after else r.left() + 3,
                    r.center().y())
    else:
        pt = QPoint(r.center().x(),
                    r.bottom() - 3 if after else r.top() + 3)
    md = view.mimeData(view.selectedItems())
    view._dragging = True                  # as during startDrag()
    try:
        ev = QDropEvent(pt, Qt.MoveAction, md, Qt.LeftButton,
                        Qt.NoModifier)
        view.dropEvent(ev)
    finally:
        view._dragging = False
    return ev


def test_dragging_in_organize_pages_moves_the_pages(qapp, win, tmp_path):
    from PySide6.QtCore import Qt
    from app.organize import OrganizeDialog
    win.open_path(_doc(str(tmp_path / "org.pdf")))
    v = win._view
    dlg = OrganizeDialog(v.doc, win)
    dlg.show()
    qapp.processEvents()
    lst = dlg.list
    assert lst.dragEnabled() and lst.viewport().acceptDrops()
    assert lst.movement() == lst.Movement.Static      # never free-floating
    # one page: page 5 dropped on the first page's left half
    lst.clearSelection()
    lst.item(4).setSelected(True)
    ev = _drop(lst, 0)
    assert ev.isAccepted()
    assert lst.count() == 6
    assert [s for s, _r in dlg.plan()] == [4, 0, 1, 2, 3, 5]
    assert lst.item(0).text().startswith("1  (was 5)")
    # two pages at once, dropped past the last page's middle
    lst.clearSelection()
    lst.item(1).setSelected(True)
    lst.item(2).setSelected(True)
    _drop(lst, 5, after=True)
    assert [s for s, _r in dlg.plan()] == [4, 2, 3, 5, 0, 1]
    assert sorted(lst.row(i) for i in lst.selectedItems()) == [4, 5]
    # dropped on itself: nothing changes
    before = dlg.plan()
    lst.clearSelection()
    lst.item(2).setSelected(True)
    _drop(lst, 2)
    assert dlg.plan() == before
    # files from outside are not taken by this grid
    from PySide6.QtCore import QMimeData, QPoint, QUrl
    from PySide6.QtGui import QDropEvent
    md = QMimeData()
    md.setUrls([QUrl.fromLocalFile(str(tmp_path / "x.pdf"))])
    ev = QDropEvent(QPoint(5, 5), Qt.CopyAction, md, Qt.LeftButton,
                    Qt.NoModifier)
    lst.dropEvent(ev)
    assert not ev.isAccepted() and dlg.plan() == before
    # Apply puts the document in that order
    assert win.organize_pages(dialog=dlg) == 6
    assert _texts(v.doc) == ["PAGE 5", "PAGE 3", "PAGE 4", "PAGE 6",
                             "PAGE 1", "PAGE 2"]
    win.undo()
    assert _texts(v.doc)[0] == "PAGE 1"
    dlg.close()


def test_dragging_in_the_pages_panel_moves_the_pages(qapp, win, tmp_path):
    win.open_path(_doc(str(tmp_path / "panel.pdf")))
    v = win._view
    t = win.thumbs
    t.show()
    t.resize(200, 1400)
    qapp.processEvents()
    assert t.dragEnabled() and t.viewport().acceptDrops()
    assert t.movement() == t.Movement.Static
    # one page: page 1 dropped below page 3
    t.clearSelection()
    t.item(0).setSelected(True)
    _drop(t, 2, after=True)
    qapp.processEvents()
    assert _texts(v.doc) == ["PAGE 2", "PAGE 3", "PAGE 1", "PAGE 4",
                             "PAGE 5", "PAGE 6"]
    # several pages: 5 and 6 dropped above page 1 - one undo step
    t.clearSelection()
    t.item(4).setSelected(True)
    t.item(5).setSelected(True)
    _drop(t, 0)
    qapp.processEvents()
    assert _texts(v.doc) == ["PAGE 5", "PAGE 6", "PAGE 2", "PAGE 3",
                             "PAGE 1", "PAGE 4"]
    assert t.count() == 6
    win.undo()
    assert _texts(v.doc) == ["PAGE 2", "PAGE 3", "PAGE 1", "PAGE 4",
                             "PAGE 5", "PAGE 6"]
    # a PDF dropped from outside still inserts (not a reorder)
    got = []
    t.files_dropped.connect(lambda paths, at: got.append((paths, at)))
    from PySide6.QtCore import QMimeData, QPoint, Qt, QUrl
    from PySide6.QtGui import QDropEvent
    extra = _doc(str(tmp_path / "extra.pdf"), 1)
    md = QMimeData()
    md.setUrls([QUrl.fromLocalFile(extra)])
    r = t.visualItemRect(t.item(1))
    t.dropEvent(QDropEvent(QPoint(r.center().x(), r.top() + 3),
                           Qt.CopyAction, md, Qt.LeftButton, Qt.NoModifier))
    assert got and got[0][1] == 1


def test_a_drag_never_removes_pages_from_the_list():
    """Qt's own startDrag deletes the dragged items after a "move" drop
    it did not handle itself; ours must not (the list would lose pages)."""
    import inspect
    from app import organize, panels
    for cls in (organize.PageGrid, panels.ThumbList):
        src = inspect.getsource(cls.startDrag)
        assert "pagedrag.start_drag" in src and "super()" not in src
        body = inspect.getsource(cls)            # and nothing replaces it
        assert body.count("def startDrag(") == 1
    src = inspect.getsource(pagedrag.start_drag)
    assert "takeItem" not in src and "clearOrRemove" not in src


def test_reorder_keeps_every_page_once(tmp_path):
    from app import pagetools
    d = fitz.open(_doc(str(tmp_path / "r.pdf"), 4))
    pagetools.reorder(d, [3, 0, 1, 2])
    assert _texts(d) == ["PAGE 4", "PAGE 1", "PAGE 2", "PAGE 3"]
    for bad in ([0, 1, 2], [0, 0, 1, 2], [0, 1, 2, 9]):
        with pytest.raises(ValueError):
            pagetools.reorder(d, bad)
    assert d.page_count == 4


def _job_pdf(path, n=6):
    """Made-up pages, a scale on every page, a made-up assembly file and
    an attachment of the user's own - the kinds of file a reorder must
    keep."""
    from app import annotate, embfiles
    _doc(path, n)
    d = fitz.open(path)
    for i in range(n):
        annotate.apply_op(d, annotate.new_op("set_scale", i, ppu=10 + i,
                                             unit="ft", name=f"S{i + 1}"))
    embfiles.put(d, "quantisheet_assemblies.json", b'{"made-up": 1}')
    d.embfile_add("notes.txt", b"made-up attachment", filename="notes.txt",
                  desc="mine")
    d.saveIncr()
    d.close()
    return path


def _files(doc):
    from app import embfiles
    return {n: bytes(embfiles.get(doc, n)) for n in embfiles.names(doc)}


def _scales(doc):
    from app import annotate
    return {i: s.get("name") for i, s in annotate.read_scales(doc).items()}


def test_reordering_several_pages_keeps_every_file_in_the_pdf(tmp_path):
    """Nov 30, Chief of Staff's stress test: a several-page reorder wiped
    the takeoff data out of the PDF (select() strips embedded files) -
    one swap of two pages dropped all 84 scales, still gone after save."""
    from app import pagetools
    path = _job_pdf(str(tmp_path / "job.pdf"))
    d = fitz.open(path)
    files = _files(d)
    assert "quantisheet_assemblies.json" in files and "notes.txt" in files
    pagetools.reorder(d, [1, 0, 2, 3, 4, 5])          # swap two neighbours
    assert _files(d).keys() == files.keys()
    assert _files(d)["quantisheet_assemblies.json"] == b'{"made-up": 1}'
    assert _files(d)["notes.txt"] == b"made-up attachment"
    assert _scales(d) == {0: "S2", 1: "S1", 2: "S3", 3: "S4", 4: "S5",
                          5: "S6"}
    out = str(tmp_path / "saved.pdf")
    d.save(out)
    d.close()
    s = fitz.open(out)                                 # and after saving
    assert set(_files(s)) == set(files)
    assert _scales(s)[0] == "S2" and len(_scales(s)) == 6
    s.close()


def test_organize_apply_keeps_every_file_in_the_pdf(tmp_path):
    from app.organize import apply_plan
    d = fitz.open(_job_pdf(str(tmp_path / "org.pdf")))
    files = _files(d)
    apply_plan(d, [(5, 0), (0, 90), (0, 0), (2, 0), (4, 0)])  # drop 2 and 4
    assert set(_files(d)) == set(files)
    assert _files(d)["notes.txt"] == b"made-up attachment"
    sc = _scales(d)
    assert sc[0] == "S6" and sc[1] == "S1" and sc[3] == "S3"
    assert sc[4] == "S5"


def test_many_random_reorders_never_lose_a_file(tmp_path):
    import random
    from app import pagetools
    d = fitz.open(_job_pdf(str(tmp_path / "many.pdf"), 12))
    files = _files(d)
    rnd = random.Random(7)
    track = list(range(12))                 # which original page is where
    for _ in range(25):
        order = list(range(12))
        rnd.shuffle(order)
        pagetools.reorder(d, order)
        track = [track[o] for o in order]
        assert set(_files(d)) == set(files)
    assert _scales(d) == {i: f"S{track[i] + 1}" for i in range(12)}
    assert _texts(d) == [f"PAGE {track[i] + 1}" for i in range(12)]


def test_closing_organize_stops_the_thumbnails(qapp, win, tmp_path):
    from app.organize import OrganizeDialog
    win.open_path(_doc(str(tmp_path / "big.pdf"), 40))
    dlg = OrganizeDialog(win._view.doc, win)
    assert dlg._queue
    dlg.reject()
    assert dlg._queue == []
    dlg._load_some()                         # a late timer: does nothing
    qapp.processEvents()


def test_a_copy_keeps_its_own_pages_scale_when_another_is_deleted(
        tmp_path):
    """Nov 30, Chief of Staff on 1.1.53: duplicating one page and deleting
    another in the same Apply gave the copy the deleted page's scale."""
    from app.organize import apply_plan
    d = fitz.open(_job_pdf(str(tmp_path / "dup.pdf")))
    # page 3 (index 2) deleted; page 2 copied into its place
    apply_plan(d, [(0, 0), (1, 0), (1, 0), (3, 0), (4, 0), (5, 0)])
    assert _texts(d) == ["PAGE 1", "PAGE 2", "PAGE 2", "PAGE 4",
                         "PAGE 5", "PAGE 6"]
    assert _scales(d) == {0: "S1", 1: "S2", 2: "S2", 3: "S4", 4: "S5",
                          5: "S6"}
    # every copy, wherever it lands, carries its source's scale
    d = fitz.open(_job_pdf(str(tmp_path / "dup2.pdf")))
    apply_plan(d, [(5, 0), (0, 0), (5, 0), (2, 90), (0, 0)])
    assert _scales(d) == {0: "S6", 1: "S1", 2: "S6", 3: "S3", 4: "S1"}
    # a page with no scale stays without one, even in a deleted page's slot
    from app import jobdata
    d = fitz.open(_job_pdf(str(tmp_path / "dup3.pdf")))
    sc = jobdata._scales(d)
    del sc[1]
    jobdata._write_scales(d, sc)
    apply_plan(d, [(0, 0), (1, 0), (1, 0), (3, 0)])    # drops 3, 5, 6
    assert _scales(d) == {0: "S1", 3: "S4"}
    assert set(_files(d)) >= {"quantisheet_assemblies.json", "notes.txt"}


def test_organize_pages_frees_its_window_each_time(qapp, win, tmp_path,
                                                   monkeypatch):
    """Nov 30, Chief of Staff: each open and close of Organize Pages kept
    ~50 MB (the window and its page pictures stayed with the main
    window)."""
    import gc
    from PySide6.QtWidgets import QDialog
    from app import organize
    win.open_path(_doc(str(tmp_path / "mem.pdf"), 30))
    made = []
    real_init = organize.OrganizeDialog.__init__

    def init(self, *a, **k):
        real_init(self, *a, **k)
        made.append(self)
    monkeypatch.setattr(organize.OrganizeDialog, "__init__", init)
    monkeypatch.setattr(organize.OrganizeDialog, "exec",
                        lambda self: QDialog.Rejected)
    for _ in range(3):
        assert win.organize_pages() == 0
    qapp.processEvents()
    from PySide6.QtCore import QCoreApplication, QEvent
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    gc.collect()
    assert len(made) == 3
    assert not [c for c in win.findChildren(organize.OrganizeDialog)]
    for dlg in made:
        assert dlg._thumbs == {} and dlg._queue == []
    # Apply still works through the same path
    monkeypatch.setattr(organize.OrganizeDialog, "exec",
                        lambda self: (self.move(2, 0), QDialog.Accepted)[1])
    assert win.organize_pages() == 30
    assert _texts(win._view.doc)[0] == "PAGE 3"


def test_chief_of_staffs_exact_repro_of_the_copied_scale(tmp_path):
    """RESULTS_1.1.53.md bug A, step for step: S1 on page 1, S2 on page 2;
    duplicate page 1, delete old page 2, Apply. 1.1.53 gave {0: S1, 1: S2}."""
    from app import annotate
    from app.organize import apply_plan
    path = _doc(str(tmp_path / "a.pdf"), 4)
    d = fitz.open(path)
    annotate.apply_op(d, annotate.new_op("set_scale", 0, ppu=1.0, unit="ft",
                                         name="S1"))
    annotate.apply_op(d, annotate.new_op("set_scale", 1, ppu=9.0, unit="ft",
                                         name="S2"))
    apply_plan(d, [(0, 0), (0, 0), (2, 0), (3, 0)])
    assert _texts(d) == ["PAGE 1", "PAGE 1", "PAGE 3", "PAGE 4"]
    assert _scales(d) == {0: "S1", 1: "S1"}
