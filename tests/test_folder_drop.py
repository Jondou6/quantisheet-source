"""A folder dropped on the window becomes the project folder (Nov 28).
Made-up files only."""
import os

import pytest


def test_a_dropped_folder_becomes_the_project_folder(tmp_path, monkeypatch):
    pytest.importorskip("PySide6.QtWidgets")
    import fitz
    from PySide6.QtCore import QMimeData, QPoint, Qt, QUrl
    from PySide6.QtGui import QDropEvent
    from PySide6.QtWidgets import QApplication, QMessageBox
    from app import settings
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)
    monkeypatch.setenv("QUANTISHEET_SMOKE", "1")
    for name in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, name,
                            staticmethod(lambda *a, **k: 0))
    job = tmp_path / "Made-up Job"
    job.mkdir()
    doc = fitz.open()
    doc.new_page()
    doc.save(str(job / "A-101.pdf"))
    doc.close()
    from app.main_window import MainWindow
    w = MainWindow()
    said = []
    monkeypatch.setattr(w, "_flash", lambda t, ms=0: said.append(t))
    try:
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(job))])
        assert len(w._dropped_folders(mime)) == 1
        assert w._dropped_pdfs(mime) == [] and w._dropped_zips(mime) == []
        ev = QDropEvent(QPoint(50, 50), Qt.CopyAction, mime, Qt.LeftButton,
                        Qt.NoModifier)
        w.dropEvent(ev)
        assert ev.isAccepted()
        assert os.path.normcase(w.documents.folder) == os.path.normcase(
            str(job))
        assert os.path.normcase(settings.get("project_folder")) == \
            os.path.normcase(str(job))
        assert not w.docs_dock.isHidden()
        assert any("Project folder: Made-up Job" in t for t in said)
        assert w.tabs.count() == 0 or not getattr(w, "_path", None)
        # a PDF dragged along with a folder: the PDF opens, as before
        both = QMimeData()
        both.setUrls([QUrl.fromLocalFile(str(job)),
                      QUrl.fromLocalFile(str(job / "A-101.pdf"))])
        w.dropEvent(QDropEvent(QPoint(50, 50), Qt.CopyAction, both,
                               Qt.LeftButton, Qt.NoModifier))
        assert os.path.normcase(w._path) == os.path.normcase(
            str(job / "A-101.pdf"))
    finally:
        for i in range(w.tabs.count()):
            v = getattr(w.tabs.widget(i), "view", None)
            if v is not None:
                v.dirty = False
        w.close()
        app.processEvents()
