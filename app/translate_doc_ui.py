"""Review > AI: Translate Document (Dec 10): the window and the run for
app/translate_doc.py. The open PDF is translated into a new file beside
it ("plans (Spanish).pdf"); the PDF that is open is never changed.

The words are translated by the AI the user set up in Review > AI
Connection - the AI on this PC by default, so nothing leaves it. The
window says who does the work and where the text goes before anything
is sent.
"""
import os
import time

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog,
                               QDialogButtonBox, QFileDialog, QFormLayout,
                               QLabel, QLineEdit, QMessageBox,
                               QProgressDialog, QRadioButton, QVBoxLayout)

from . import settings, translate_doc

TITLE = "Translate Document"


class TranslateDialog(QDialog):
    """Language, pages and the notice line. `info_for(pages)` returns
    translate_doc.units()["info"] for a page choice (or raises
    ValueError with words for the user)."""

    def __init__(self, parent, page, page_count, who, privacy, info_for):
        super().__init__(parent)
        self.setWindowTitle(TITLE)
        self._info_for = info_for
        self._page = page
        lay = QVBoxLayout(self)
        intro = QLabel(
            "Makes a translated copy of this PDF. Drawings, pictures, "
            "tables, markups and takeoff stay where they are; the words "
            "are replaced in place. Numbers, dimensions and sheet numbers "
            "are left as they are. This PDF is not changed.")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        form = QFormLayout()
        self.language = QComboBox()
        self.language.setEditable(True)
        self.language.addItems(list(translate_doc.LANGUAGES))
        last = settings.get("translate_doc_language")
        if last:
            self.language.setCurrentText(str(last))
        form.addRow("Translate into:", self.language)
        lay.addLayout(form)
        self.all_pages = QRadioButton(f"All {page_count} pages")
        self.this_page = QRadioButton(f"This page ({page + 1})")
        self.some = QRadioButton("Pages:")
        self.pages = QLineEdit()
        self.pages.setPlaceholderText("1-5, 8")
        self.all_pages.setChecked(True)
        for w in (self.all_pages, self.this_page, self.some, self.pages):
            lay.addWidget(w)
        self.mark = QCheckBox("Mark each page as a machine translation "
                              "(a small line at the bottom)")
        self.mark.setChecked(True)
        lay.addWidget(self.mark)
        self.note = QLabel("")
        self.note.setWordWrap(True)
        lay.addWidget(self.note)
        who_l = QLabel(f"{who} does the translating. {privacy} A machine "
                       "translation can be wrong: check it against the "
                       "original, which governs.")
        who_l.setWordWrap(True)
        lay.addWidget(who_l)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Translate")
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.buttons = bb
        for w in (self.all_pages, self.this_page, self.some):
            w.toggled.connect(self._count)
        self.pages.editingFinished.connect(self._count)
        self.pages.textEdited.connect(lambda _t: self.some.setChecked(True))
        self.info = None
        self._count()

    def page_spec(self):
        if self.this_page.isChecked():
            return str(self._page + 1)
        if self.some.isChecked():
            return self.pages.text().strip() or None
        return None

    def _count(self, *_a):
        try:
            if self.some.isChecked() and not self.pages.text().strip():
                raise ValueError("Type the pages, like 1-5, 8.")
            self.info = self._info_for(self.page_spec())
        except ValueError as e:
            self.info = None
            self.note.setText(str(e))
            return
        i = self.info
        text = (f"{i['pieces']} piece{'s' if i['pieces'] != 1 else ''} of "
                f"text to translate on {len(i['pages'])} "
                f"page{'s' if len(i['pages']) != 1 else ''} (about "
                f"{i['characters']:,} characters).")
        if i["scanned_pages"]:
            text += (f" {len(i['scanned_pages'])} scanned "
                     f"page{'s' if len(i['scanned_pages']) != 1 else ''} "
                     "with no text will be left as they are: run Make "
                     "Searchable (OCR) first to translate them.")
        if i["characters"] > 60000:
            text += (" That is a lot of text: on the AI on a PC it can "
                     "take a long time. You can keep working, and Cancel "
                     "keeps the pages done so far.")
        self.note.setText(text)

    def _ok(self):
        self._count()
        if self.info is None:
            return
        if not self.language.currentText().strip():
            self.note.setText("Pick the language to translate into.")
            return
        if not self.info["pieces"]:
            self.note.setText(translate_doc.nothing_message(self.info))
            return
        self.accept()


def default_out(path, language):
    base = os.path.splitext(path or "document.pdf")[0]
    return f"{base} ({language}).pdf"


def _write(tmp, out):
    os.replace(tmp, out)


def run(win, language=None, pages=None, out=None, texts_fn=None,
        mark=True, ask=True, open_copy=True):
    """Translate the open PDF into a copy. With `texts_fn` (a function
    from a list of texts to their translations) it runs here and returns
    the result; otherwise the AI does it off the window's thread and the
    progress box is returned. None when nothing was started."""
    v = win._view
    if not v or getattr(v, "doc", None) is None:
        return None
    from .ai import review
    data = v.doc.tobytes()                # the PDF as it stands, edits in
    import fitz

    def info_for(spec):
        d = fitz.open(stream=data, filetype="pdf")
        try:
            return translate_doc.units(d, spec)["info"]
        finally:
            d.close()
    if ask:
        dlg = TranslateDialog(win, v.page, v.doc.page_count,
                              review.ai_name(cap=True),
                              review.privacy_note(), info_for)
        if language:
            dlg.language.setCurrentText(language)
        if dlg.exec() != QDialog.Accepted:
            return None
        language = dlg.language.currentText().strip()
        pages, mark = dlg.page_spec(), dlg.mark.isChecked()
    language = (language or "Spanish").strip()
    settings.set("translate_doc_language", language)
    src = getattr(win, "_path", None) or ""
    if out is None:
        out, _ = QFileDialog.getSaveFileName(
            win, "Save the translated copy as", default_out(src, language),
            "PDF (*.pdf)")
        if not out:
            return None
    if not out.lower().endswith(".pdf"):
        out += ".pdf"
    if src and os.path.abspath(out) == os.path.abspath(src):
        QMessageBox.warning(win, TITLE, "Pick another name: the translated "
                            "copy can't replace the PDF that is open.")
        return None
    tmp = out + ".translating"

    def finished(res):
        _write(tmp, out)
        text = res["text"]
        if res["warnings"]:
            text += "\n\n" + "\n".join("- " + w for w in res["warnings"])
        text += f"\n\nSaved as {out}. The PDF that was open is unchanged."
        win._translate_result = res
        if open_copy:
            try:
                win.open_path(out)
            except Exception:                             # noqa: BLE001
                pass
        if ask:
            QMessageBox.information(win, TITLE, text)
        else:
            win._flash(res["text"])
        return res

    def clean():
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except OSError:
            pass
    if texts_fn is not None:              # given directly: run here
        try:
            res = translate_doc.translate_file(data, tmp, language,
                                               texts_fn, pages, mark)
        except Exception as e:            # noqa: BLE001
            clean()
            QMessageBox.warning(win, TITLE, str(e))
            return None
        return finished(res)

    # the AI can take minutes a page: off the window's thread, with a box
    # that shows how far it is and can be cancelled
    from . import bg
    token = review.Cancel()
    state = {"k": 0, "n": 0, "at": time.monotonic(), "over": False,
             "cancelled": False, "late": False}
    busy = QProgressDialog(
        f"Translating into {language} with {review.ai_name()}. "
        f"{review.privacy_note()} You can keep working. Cancel keeps the "
        "pages translated so far.", "Cancel", 0, 0, win)
    busy.setWindowTitle(TITLE)
    busy.setMinimumDuration(0)
    busy.setAutoClose(False)
    busy.setAutoReset(False)
    busy.setModal(False)
    limit = win._ai_limit() * 2           # the longest one batch may take

    def progress(k, n):                   # called on the worker thread
        state["k"], state["n"], state["at"] = k, n, time.monotonic()

    def cancel():
        if not state["over"] and not state["cancelled"]:
            state["cancelled"] = True
            token.cancel_soon()
    busy.canceled.connect(cancel)

    def tick():
        if state["over"]:
            return
        if state["n"]:
            busy.setMaximum(state["n"])
            busy.setValue(min(state["k"], state["n"] - 1))
        if time.monotonic() - state["at"] > limit:
            state["late"] = True
            cancel()
    watch = QTimer(busy)
    watch.timeout.connect(tick)
    watch.start(500)
    busy.show()
    win._translate_doc_busy = busy

    def end():
        state["over"] = True
        watch.stop()
        busy.close()

    def done(res):
        end()
        if state["late"]:
            res["warnings"].insert(
                0, f"{review.ai_name(cap=True)} didn't answer in "
                f"{win._minutes(limit)}, so it was stopped there.")
        finished(res)

    def failed(msg):
        end()
        clean()
        if state["late"]:
            msg = (f"{review.ai_name(cap=True)} didn't answer in "
                   f"{win._minutes(limit)}, so the translation was "
                   "stopped. Nothing was saved.")
        elif state["cancelled"]:
            win._flash("Translate Document cancelled - nothing was saved")
            return
        QMessageBox.warning(win, TITLE, str(msg))

    def translate(texts):
        return review.translate_texts(texts, language,
                                      batch=max(1, len(texts)))
    bg.run(lambda: review.run_cancellable(
        token, translate_doc.translate_file, data, tmp, language, translate,
        pages, mark, progress, lambda: state["cancelled"]), done, failed,
        win)
    return busy
