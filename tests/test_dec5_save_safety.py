"""Dec 5 stress test (ported from pdfstudio-construction PR 22) plus the
Mac case CoS hit on Dec 6: after save, close and reopen, the 'changed by
someone else' box came up even though nobody else had edited the file.

PR 22: AutoSave never refreshed the stored fingerprint (view._seen), so
the next Save thought someone else had changed the file. AutoSave also
now refuses to overwrite a real outside save, and every in-place save is
reopened and read back (MuPDF 1.28 can write a broken trailer on a second
incremental save of the same open document).

Mac: in a synced folder (Dropbox, iCloud, OneDrive, CloudStorage)
changed_since no longer treats an mtime-only change as a conflict.
Those clients retouch mtime after open or save without changing the
bytes, which is enough to raise the box after a clean save / close /
reopen. On a normal disk, an mtime change still counts (see
test_p0_safety). Size and the first/last 64 KB still catch a real
same-size overwrite.
"""
import os

import fitz
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import autosave, jobsafe, settings                       # noqa: E402
from app import main_window as mw                                 # noqa: E402
from test_gui import win, qapp, ANSWERS                           # noqa: E402,F401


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
    os.replace(their, path)
    theirs = open(path, "rb").read()
    assert win.autosaver.tick(force=True) == 1       # a recovery copy
    assert open(path, "rb").read() == theirs          # theirs untouched
    assert "someone else" in win.autosaver.problem
    assert os.path.exists(autosave.recovery_paths(win._view, path)[0])
    assert win._view.dirty


# ---- save, close, reopen (the Mac report) ---------------------------------------

def test_save_close_reopen_does_not_warn(qapp, win, monkeypatch):
    """Save, close the tab, reopen, then save again: no false conflict."""
    path = win._path
    _mark(win)
    assert win.save_file()
    assert not jobsafe.changed_since(path, win._view._seen)
    assert win.close_tab(0)
    assert win.open_path(path)
    assert not jobsafe.changed_since(path, win._view._seen)
    boxes = []
    monkeypatch.setattr(mw.QMessageBox, "exec",
                        lambda self: boxes.append(self.text()) or 0)
    _mark(win, 250)
    assert win.save_file()
    assert not [b for b in boxes if "changed by someone" in b]
    assert not jobsafe.changed_since(path, win._view._seen)


def test_save_close_reopen_mtime_touch_does_not_warn(qapp, win, tmp_path,
                                                     monkeypatch):
    """After save, close and reopen in a synced folder, a sync client
    can retouch mtime without changing the bytes. That must not raise
    the box."""
    folder = tmp_path / "Dropbox" / "Jobs"
    folder.mkdir(parents=True)
    path = str(folder / "plan.pdf")
    open(path, "wb").write(open(win._path, "rb").read())
    assert win.close_tab(0)
    assert win.open_path(path)
    _mark(win)
    assert win.save_file()
    assert win.close_tab(0)
    assert win.open_path(path)
    st = os.stat(path)
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 2_000_000_000))
    assert not jobsafe.changed_since(path, win._view._seen)
    boxes = []
    monkeypatch.setattr(mw.QMessageBox, "exec",
                        lambda self: boxes.append(self.text()) or 0)
    _mark(win, 250)
    assert win.save_file()
    assert not [b for b in boxes if "changed by someone" in b]


def test_mtime_only_change_in_synced_folder_is_not_someone_else(tmp_path):
    folder = tmp_path / "Dropbox"
    folder.mkdir()
    path = str(folder / "a.pdf")
    open(path, "wb").write(b"%PDF-1.7\n" + b"A" * 1000)
    seen = jobsafe.fingerprint(path)
    st = os.stat(path)
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000_000))
    now = jobsafe.fingerprint(path)
    assert now[0] == seen[0] and now[2] == seen[2]
    assert now[1] != seen[1]
    assert not jobsafe.changed_since(path, seen)


def test_mtime_only_change_on_a_local_disk_still_counts(tmp_path):
    """Unsynced files keep the original rule: a later mtime is a conflict
    (test_lock_and_changed_on_disk uses the same signal)."""
    path = str(tmp_path / "a.pdf")
    open(path, "wb").write(b"%PDF-1.7\n" + b"A" * 1000)
    seen = jobsafe.fingerprint(path)
    st = os.stat(path)
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000_000))
    assert jobsafe.changed_since(path, seen)


def test_real_edit_is_still_someone_else(tmp_path):
    """A same-size overwrite that changes the bytes is still a conflict,
    even when mtime is forced back (the share case from review 1, Nov 4)."""
    path = str(tmp_path / "z.pdf")
    open(path, "wb").write(b"A" * 1000)
    seen = jobsafe.fingerprint(path)
    st = os.stat(path)
    open(path, "wb").write(b"B" * 1000)
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns))
    assert jobsafe.changed_since(path, seen)


def test_mac_icloud_and_dropbox_paths_are_synced():
    assert jobsafe.is_synced_folder(
        "/Users/x/Library/Mobile Documents/com~apple~CloudDocs/Jobs/a.pdf")
    assert jobsafe.is_synced_folder(
        "/Users/x/Library/CloudStorage/Dropbox-Personal/Jobs/a.pdf")
    assert jobsafe.is_synced_folder("/Users/x/Dropbox/Jobs/a.pdf")
    assert not jobsafe.is_synced_folder("/Users/x/Documents/Jobs/a.pdf")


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


# ---- PARTIAL Dropbox check (Dec 7) -------------------------------------------
# What the GitHub macOS runner can show without a Dropbox account: a PDF in
# a folder laid out like the Mac Dropbox app's (~/Library/CloudStorage/
# Dropbox/...), AutoSave, Save twice, a sync-style mtime touch, close and
# reopen, Save again: no "changed by someone else" box, and the file reopens
# whole with every mark. It cannot sign in to Dropbox or prove real sync;
# the real check waits for a Mac with Dropbox signed in.

def test_partial_dropbox_cloudstorage_save_twice_and_reopen(qapp, win,
                                                            monkeypatch):
    home = os.path.expanduser("~")        # the tests' own throwaway home
    folder = os.path.join(home, "Library", "CloudStorage", "Dropbox", "Jobs")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "Plan A101.pdf")
    open(path, "wb").write(open(win._path, "rb").read())
    assert jobsafe.is_synced_folder(path)
    assert win.close_tab(0)
    assert win.open_path(path)
    pages = win._view.doc.page_count
    before = _whole(path, pages)
    boxes = []
    monkeypatch.setattr(mw.QMessageBox, "exec",
                        lambda self: boxes.append(self.text()) or 0)
    settings.set("autosave_mode", "file")
    win.autosaver.restart()
    _mark(win, 100)
    assert win.autosaver.tick(force=True) == 1
    _mark(win, 200)
    assert win.save_file()
    _mark(win, 300)
    assert win.save_file()
    assert _whole(path, pages) == before + 3
    # the sync client retouches the file's time without changing it
    st = os.stat(path)
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 3_000_000_000))
    assert win.close_tab(0)
    assert win.open_path(path)
    _mark(win, 400)
    assert win.save_file()
    assert not [b for b in boxes if "changed by someone" in b], boxes
    assert _whole(path, pages) == before + 4
    assert not os.path.exists(path + ".quantisheet-tmp")
