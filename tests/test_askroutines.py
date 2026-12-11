"""Question Sets for Ask the Project, and the spoken answer (made-up
specs; a stand-in AI and a stand-in voice)."""
import json
import os

import fitz
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import askproject as ap, askroutines as ar, settings  # noqa: E402
from test_gui import ANSWERS, qapp, win                        # noqa: E402,F401

CHUNKS = [
    {"ref": ("page", 1), "where": "Specs p.2", "text":
     "WARRANTY. The roofing manufacturer shall provide a twenty year no "
     "dollar limit warranty covering membrane and flashings."},
    {"ref": ("page", 4), "where": "Specs p.5", "text":
     "LIQUIDATED DAMAGES. The contractor shall pay 500 dollars per "
     "calendar day for each day beyond substantial completion."},
    {"ref": ("page", 6), "where": "Specs p.7", "text":
     "BID BOND. Each bid shall be accompanied by a bid bond of five "
     "percent of the bid amount."}]
for _c in CHUNKS:
    _c["_w"] = ap.Counter(ap._words(_c["text"]))


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", {})
    return tmp_path


def test_built_in_sets_until_saved(cfg):
    got = ar.routines()
    assert set(got) == {"Bid day check", "Before we start work", "Closeout"}
    assert "What are the liquidated damages?" in got["Bid day check"]
    ar.save("  My   set ", "1. What is the warranty?\n- what is the "
            "warranty?\n\n * Is a bid bond required?\nno")
    got = ar.routines()
    assert got["My set"] == ["What is the warranty?",
                             "Is a bid bond required?"]
    assert "Closeout" in got                       # built-ins were kept
    assert ar.delete("Closeout") and "Closeout" not in ar.routines()
    assert not ar.delete("Closeout")
    assert "Closeout" in ar.restore_built_in()
    with pytest.raises(ar.RoutineError):
        ar.save("", "A question?")
    with pytest.raises(ar.RoutineError):
        ar.save("Empty", "\n \n")
    assert len(ar.clean_questions([f"Question number {i}?"
                                   for i in range(90)])) == ar.MAX_QUESTIONS


def test_export_and_import(cfg):
    ar.save("Roof check", ["What is the warranty?"])
    out = ar.export_file("Roof check", str(cfg / "roof.qsask"))
    ar.delete("Roof check")
    assert ar.import_file(out) == "Roof check"
    assert ar.routines()["Roof check"] == ["What is the warranty?"]
    bad = cfg / "bad.qsask"
    bad.write_text(json.dumps({"name": "x", "questions": "no"}))
    with pytest.raises(ar.RoutineError):
        ar.import_file(str(bad))
    bad.write_text("nope")
    with pytest.raises(ar.RoutineError):
        ar.import_file(str(bad))
    with pytest.raises(ar.RoutineError):
        ar.export_file("Missing", str(cfg / "m.qsask"))


def test_run_without_an_ai_gives_passages(cfg):
    seen = []
    res = ar.run(["What is the roofing warranty?",
                  "What are the liquidated damages?",
                  "Where is the helicopter pad?"], CHUNKS, use_ai=False,
                 progress=lambda i, n, q: seen.append((i, n)))
    assert seen == [(0, 3), (1, 3), (2, 3)]
    assert res[0]["hits"][0]["where"] == "Specs p.2" and not res[0]["ai"]
    assert res[1]["hits"][0]["where"] == "Specs p.5"
    assert res[2]["hits"] == []
    text = ar.report_text("Bid day check", res, "Job 3059")
    assert text.startswith("Bid day check - Job 3059")
    assert "1. What is the roofing warranty?" in text
    assert "[1] Specs p.2: WARRANTY." in text
    assert "3. Where is the helicopter pad?\n   Not found in the project "\
        "documents." in text
    assert ("3 questions: 1 answered, 0 for you to fill in, 0 to check, "
            "2 not in the documents.") in text
    stop = ar.run(["What is the warranty?", "Bid bond?"], CHUNKS,
                  use_ai=False, progress=lambda i, n, q: i < 1)
    assert len(stop) == 1


def test_run_with_a_stand_in_ai(cfg):
    asked = []

    def ai(prompt):
        asked.append(prompt)
        return "Twenty years, no dollar limit [1]. [9]"
    res = ar.run(["What is the roofing warranty?"], CHUNKS, ask=ai)
    assert res[0]["ai"] and res[0]["answer"] == \
        "Twenty years, no dollar limit [1]."
    assert "QUESTION: What is the roofing warranty?" in asked[0]
    assert "Answer (AI, check the sources): Twenty years" in \
        ar.report_text("S", res)
    assert ar.spoken(res[0]) == "Twenty years, no dollar limit."
    plain = ar.run(["What is the roofing warranty?"], CHUNKS,
                   use_ai=False)[0]
    assert ar.spoken(plain) == "Warranty, twenty year (Specs p.2)."
    assert "   Warranty: twenty year (Specs p.2)." in \
        ar.report_text("S", [plain])
    assert ap.NOT_FOUND == ar.spoken(
        ap.answer("helicopter?", CHUNKS, use_ai=False))

    def broken(prompt):
        raise OSError("AI is off")
    res = ar.run(["What is the roofing warranty?"], CHUNKS, ask=broken)
    assert res[0]["error"] == "AI is off" and res[0]["hits"]
    assert "No AI answer; the best passages:" in ar.report_text("S", res)


class Voice:
    """Stands in for the computer's voice: writes down what it is told."""

    def __init__(self):
        from PySide6.QtCore import QObject, Signal

        class Sig(QObject):
            stateChanged = Signal(object)
        self._s = Sig()
        self.stateChanged = self._s.stateChanged
        self.said = []

    def say(self, text):
        self.said.append(text)

    def stop(self, *a):
        pass

    def pause(self, *a):
        pass

    def resume(self):
        pass

    def setRate(self, r):
        pass

    def availableVoices(self):
        return []

    def state(self):
        return None


def test_dialogs(cfg, win, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from app import askproject_ui, askroutines_ui, readaloud_ui
    monkeypatch.setattr(QMessageBox, "question",
                        lambda *a, **k: QMessageBox.Yes)
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: 0)
    d = fitz.open()
    for text in ("SECTION 07 54 23 TPO ROOFING general requirements.",
                 "WARRANTY. The roofing manufacturer shall provide a twenty "
                 "year no dollar limit warranty covering the membrane.",
                 "LIQUIDATED DAMAGES. The contractor shall pay 500 dollars "
                 "per calendar day beyond substantial completion."):
        d.new_page().insert_textbox(fitz.Rect(50, 50, 550, 700), text,
                                    fontsize=11)
    path = str(tmp_path / "Job 3059 specs.pdf")
    d.save(path)
    win.open_path(path)
    voice = Voice()
    monkeypatch.setattr(readaloud_ui, "_engine", lambda name=None: voice)
    # the stand-in is the computer's voice: Lily (when her model is on
    # this computer) would be picked ahead of it
    monkeypatch.setattr(readaloud_ui.readaloud_lily, "available",
                        lambda: False)
    win._reader = None
    dlg = askproject_ui.AskDialog(win, win._view.doc, None)
    dlg.use_ai.setChecked(False)
    # not ticked: nothing is said
    dlg.ask("What is the roofing warranty?")
    assert voice.said == [] and dlg.spoken == ""
    dlg.speak.setChecked(True)
    assert settings.get("ask_speak") is True
    dlg.ask("What is the roofing warranty?")
    # the answer read from the page is what's said, not a whole passage
    assert dlg.spoken.startswith("Warranty, twenty year (")
    assert voice.said and "twenty year" in voice.said[0]
    # the AI's answer is what gets said when there is one
    voice.said.clear()
    dlg.use_ai.setChecked(True)
    dlg.ask("What is the roofing warranty?", ask=lambda p: "Twenty years "
            "[1].", wait=True)
    assert dlg.spoken == "Twenty years."
    assert voice.said[-1] == "Twenty years."
    # question sets
    dlg.use_ai.setChecked(False)
    sets = dlg.question_sets(show=False)
    assert sets.pick.count() == 3
    assert sets.new("Roof and money") == "Roof and money"
    sets.text.setPlainText("What is the roofing warranty?\n"
                           "What are the liquidated damages?\n"
                           "Where is the helicopter pad?")
    assert sets.save() and "Roof and money" in ar.routines()
    res = sets.run()
    assert len(res) == 3 and sets.state.text().startswith(
        "3 questions: 1 answered")
    rep = sets.report.toPlainText()
    assert rep.startswith("Roof and money - Job 3059 specs")
    assert "warranty covering the membrane" in rep
    out = sets.save_report(str(tmp_path / "report.txt"))
    assert open(out, encoding="utf-8").read() == rep
    sets.copy()
    from PySide6.QtWidgets import QApplication
    assert QApplication.clipboard().text() == rep
    f = sets.export_set(str(tmp_path / "set.qsask"))
    sets.delete()
    assert "Roof and money" not in ar.routines()
    assert sets.import_set(f) == "Roof and money"
    assert sets.pick.currentText() == "Roof and money"
    # with a stand-in AI
    dlg.use_ai.setChecked(True)
    res = sets.run(ask=lambda p: "Five hundred dollars a day [1].")
    assert res[1]["ai"] and "Answer (AI, check the sources)" in \
        sets.report.toPlainText()
    sets.close()
    dlg.close()
