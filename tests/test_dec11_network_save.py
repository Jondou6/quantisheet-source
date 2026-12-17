"""Dec 11: Save failed on a mapped network drive with "[WinError 5] Access
is denied: '....pdf.quantisheet-tmp' -> '....pdf'", and the job folder was
left holding the PDF, a .bak, a .quantisheet-tmp and a lock file.

* After Undo or a page change the document lives in memory, and the save
  swapped the temp file in with one try and no fallback. Every whole-file
  save now goes through savesafe.write_whole: the swap is retried, then
  the saved bytes are written over the file in place.
* When the file truly can't be written (open in another program that
  locks it, read-only), the message says so and offers Save As; the file
  on disk and the open document, with its changes, are as they were.
* No temp file outlives a save, failed or not. Safety copies and saved
  versions live in this computer's data folder, not beside the PDF; what
  older versions left beside it is moved there.
"""
import os
import time

import fitz
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import openerrors, safeio, settings, versions        # noqa: E402
from app import main_window as mw                             # noqa: E402,F401
from test_gui import win, qapp, ANSWERS                       # noqa: E402,F401


def _mark(win, x=100):
    win._view.apply_marks([(0, "add_rect", {"rect": [x, 100, x + 60, 160]})])
    assert win._view.dirty


def _annots(path):
    d = fitz.open(path)
    try:
        assert not d.is_repaired and d.page_count > 0
        return sum(len(list(p.annots())) for p in d)
    finally:
        d.close()


def _beside(path):
    return sorted(os.listdir(os.path.dirname(path)))


def _refuse_swap(monkeypatch, path, times=None):
    """os.replace onto `path` fails the way Windows does while the file
    is open somewhere. `times` = how many times (None: always)."""
    real = os.replace
    seen = []

    def replace(src, dst, *a, **k):
        if os.path.abspath(dst) == os.path.abspath(path) and \
                (times is None or len(seen) < times):
            seen.append(src)
            raise PermissionError(13, "Access is denied", src, 5, dst)
        return real(src, dst, *a, **k)
    monkeypatch.setattr(os, "replace", replace)
    monkeypatch.setattr(time, "sleep", lambda s: None)
    return seen


def _in_memory(win):
    """What Undo does: the open document becomes an in-memory one."""
    _mark(win)
    _mark(win, 200)
    win._restore(win._view.doc.tobytes())
    assert not win._view.doc.name


# ---- the failure itself ---------------------------------------------------------

def test_save_after_undo_when_windows_refuses_the_swap(qapp, win,
                                                       monkeypatch):
    path = win._path
    before = _annots(path)
    _in_memory(win)
    seen = _refuse_swap(monkeypatch, path)
    assert win.save_file()
    assert len(seen) > 1                          # it was tried again
    assert _annots(path) == before + 2            # and written over
    assert not win._view.dirty
    # nothing new beside the PDF: no temp file, no .bak, no versions folder
    assert _beside(path) == ["cfg", "plan.pdf"]
    # the document is open from its file again, so AutoSave can use it
    assert os.path.abspath(win._view.doc.name) == os.path.abspath(path)
    _mark(win, 300)
    settings.set("autosave_mode", "file")
    assert win.autosaver.tick(force=True) == 1
    assert _annots(path) == before + 3


def test_a_brief_lock_is_waited_out(qapp, win, monkeypatch):
    path = win._path
    before = _annots(path)
    _in_memory(win)
    seen = _refuse_swap(monkeypatch, path, times=2)
    assert win.save_file()
    assert len(seen) == 2
    assert _annots(path) == before + 2
    assert _beside(path) == ["cfg", "plan.pdf"]


@pytest.mark.parametrize("from_file", [False, True])
def test_file_locked_by_another_program_says_so_and_keeps_everything(
        qapp, win, monkeypatch, from_file):
    path = win._path
    on_disk = open(path, "rb").read()
    if from_file:                       # still open from the file itself
        _mark(win)
        _mark(win, 200)
        win._view.needs_full_save = True
    else:
        _in_memory(win)
    marks = sum(len(list(p.annots())) for p in win._view.doc)
    _refuse_swap(monkeypatch, path)
    real_open = open

    def locked(f, mode="r", *a, **k):
        if "+" in mode and os.path.abspath(f) == os.path.abspath(path):
            raise PermissionError(13, "Permission denied", f)
        return real_open(f, mode, *a, **k)
    monkeypatch.setattr(safeio, "open", locked, raising=False)
    told = []
    win._ask_save_failed = lambda text: told.append(text) or "ok"
    assert win.save_file() is False
    assert len(told) == 1
    assert "Save As" in told[0] and "plan.pdf" in told[0]
    assert "WinError" not in told[0] and "quantisheet-tmp" not in told[0]
    assert open(path, "rb").read() == on_disk     # the file as it was
    assert _beside(path) == ["cfg", "plan.pdf"]   # no temp file left
    v = win._view                                 # the work is still here
    assert v.dirty and not v.doc.is_closed
    assert sum(len(list(p.annots())) for p in v.doc) == marks
    # Save As under another name then works
    monkeypatch.undo()
    other = os.path.join(os.path.dirname(path), "plan 2.pdf")
    assert win.save_as(other)
    assert _annots(other) == marks


def test_save_as_is_offered(qapp, win, monkeypatch):
    path = win._path
    _in_memory(win)
    err = safeio.FileInUseError(safeio.in_use_message(path))
    monkeypatch.setattr(win, "_write",
                        lambda *a, **k: (_ for _ in ()).throw(err))
    called = []
    monkeypatch.setattr(win, "save_as", lambda *a, **k: called.append(1))
    win._ask_save_failed = lambda text: "save_as"
    assert win.save_file() is False
    qapp.processEvents()
    assert called == [1]


def test_incremental_save_that_is_refused_says_so(qapp, win, monkeypatch):
    path = win._path
    on_disk = open(path, "rb").read()
    _mark(win)
    real = fitz.Document.save

    def save(self, name, *a, **k):
        if k.get("incremental"):
            raise RuntimeError("cannot open file for appending")
        return real(self, name, *a, **k)
    monkeypatch.setattr(fitz.Document, "save", save)
    told = []
    win._ask_save_failed = lambda text: told.append(text) or "ok"
    assert win.save_file() is False
    assert "Save As" in told[0]
    assert open(path, "rb").read() == on_disk
    assert win._view.dirty
    assert _beside(path) == ["cfg", "plan.pdf"]
    # AutoSave keeps a recovery copy instead, and doesn't ask anything
    settings.set("autosave_mode", "file")
    assert win.autosaver.tick(force=True) == 1
    assert "recovery copy" in win.autosaver.problem
    assert len(told) == 1


# ---- nothing left beside the PDF ---------------------------------------------

def test_saves_leave_only_the_pdf_in_its_folder(qapp, win):
    path = win._path
    settings.set("autosave_mode", "file")
    for i in range(3):
        _mark(win, 100 + 70 * i)
        assert win.autosaver.tick(force=True) == 1     # in place
        _mark(win, 120 + 70 * i)
        assert win.save_file()
    assert _beside(path) == ["cfg", "plan.pdf"]
    # the safety copy from before the first in-place save is on this
    # computer, and so are the saved versions
    assert os.path.isfile(safeio.backup_path(path))
    assert versions.list_revisions(path)
    assert os.path.isdir(versions.local_dir(path))


def test_leftovers_from_older_versions_are_moved_out(qapp, win, tmp_path):
    job = tmp_path / "job"
    job.mkdir()
    path = str(job / "sub.pdf")
    d = fitz.open()
    d.new_page()
    d.save(path)
    d.close()
    good = open(path, "rb").read()
    open(path + ".bak", "wb").write(good)
    open(path + ".quantisheet-tmp", "wb").write(good)
    old = time.time() - 3600
    os.utime(path + ".quantisheet-tmp", (old, old))
    versions_dir = path + ".versions"
    os.makedirs(versions_dir)
    open(os.path.join(versions_dir, "main_abc.pdf"), "wb").write(good)
    import json
    json.dump({"revisions": [{"id": "abc", "label": "auto", "branch": "main",
                              "ts": old, "file": "main_abc.pdf",
                              "size": len(good)}]},
              open(os.path.join(versions_dir, "index.json"), "w"))
    assert win.open_path(path)
    assert _beside(path) == ["sub.pdf", "sub.pdf.versions"]
    kept = [c["kind"] for c in openerrors.good_copies(path)]
    assert "backup" in kept                       # the .bak was kept, moved
    _mark(win)
    assert win.save_file()
    assert _beside(path) == ["sub.pdf"]
    assert versions.load_revision(path, "abc") == good   # history kept
    win._view.dirty = False


def test_a_temp_file_being_written_now_is_left_alone(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    path = str(tmp_path / "a.pdf")
    open(path, "wb").write(b"%PDF-1.7\n")
    open(path + ".quantisheet-tmp", "wb").write(b"someone is saving")
    open(path + ".bak", "wb").write(b"not ours, not a PDF")
    assert safeio.tidy_beside(path) == []
    assert os.path.exists(path + ".quantisheet-tmp")
    assert os.path.exists(path + ".bak")


def test_replace_file_puts_the_old_file_back_when_the_write_breaks(
        tmp_path, monkeypatch):
    import shutil
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    path = str(tmp_path / "a.pdf")
    tmp = path + ".quantisheet-tmp"
    open(path, "wb").write(b"old " * 1000)
    open(tmp, "wb").write(b"new " * 2000)
    _refuse_swap(monkeypatch, path)
    real = shutil.copyfileobj
    n = []

    def breaks(src, dst, *a):
        n.append(1)
        if len(n) == 1:
            dst.write(b"half")
            raise OSError(5, "The network name is no longer available")
        return real(src, dst, *a)
    monkeypatch.setattr(shutil, "copyfileobj", breaks)
    with pytest.raises(safeio.FileInUseError):
        safeio.replace_file(tmp, path)
    assert open(path, "rb").read() == b"old " * 1000
