"""QuantiSheet's screens in French (Dec 22, Jon: "keep building" - the Dec
15 feature list's Spanish screens item also asked for other languages;
French is the one Canada needs, and Quebec requires it): the word list
(app/data/lang/fr.json), the look-up (app/uilang.py) in French, the
desktop's windows, the punch packets and sub links in French, and the web
build's copy (web-lang.js, PDF.js's French). Made-up files."""
import json
import os
import re

import pytest

from app import punchpacket, uilang

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture
def fr(monkeypatch):
    monkeypatch.setenv("QUANTISHEET_LANG", "fr")
    uilang._reset()
    yield
    uilang._reset()


def _words(code="fr"):
    with open(uilang.words(code), encoding="utf-8") as f:
        return json.load(f)


# ---- the word list ---------------------------------------------------------------

def test_word_list_is_whole_and_matches_spanish():
    data, es = _words(), _words("es")
    assert data["language"] == "fr" and data["name"] == "Français"
    w, ph = data["strings"], data["phrases"]
    assert len(w) > 1300 and len(ph) > 2700
    for part in (w, ph):
        for k, v in part.items():
            assert k.strip() == k and v.strip() == v and v, k
            assert k.count("{") == v.count("{"), k
            assert k.count("\n") == v.count("\n"), k
            assert re.findall(r"\{\w+\}", k) == re.findall(r"\{\w+\}", v), k
    for k, v in ph.items():
        assert k.count("<") == v.count("<"), k
    # every phrase the Spanish list has is in French too, unless it reads
    # the same in both (OK, PDF, Excel...)
    missing = [k for k in list(es["strings"]) + list(es["phrases"])
               if k not in w and k not in ph]
    assert len(missing) < 120, missing[:20]
    for k in missing:
        assert len(k) < 40, k
    for pat, rep in data["patterns"]:
        re.compile(pat)
        assert "$1" in rep
    assert [p for p, _r in data["patterns"]] == \
        [p for p, _r in es["patterns"]]


def test_canadian_construction_words():
    w = _words()["strings"]
    assert w["Takeoff"] == "Métré"
    assert w["Punch List"] == "Liste de déficiences"
    assert w["Submittals"] == "Dessins d'atelier"
    assert w["Estimate"] == "Estimation"
    assert w["Français" if "Français" in w else "English"]


def test_the_commands_people_use_most_are_in_it():
    w = _words()["strings"]
    for k in ("File", "Open", "Save", "Takeoff", "Estimate", "Markup",
              "Punch List", "New Punch Item", "Send Punch Items to Subs",
              "Length", "Area", "Count", "Scale", "Calibrate (Set Scale)",
              "Undo", "Redo", "Help", "Cancel", "More tools",
              "Punch Pin (New Punch Item Here)", "Make Packet",
              "Language (Idioma, Langue)"):
        assert k in w, k


# ---- the look-up -----------------------------------------------------------------

def test_tr_in_french(fr):
    assert uilang.language() == "fr"
    tr = uilang.tr
    assert tr("&File") == "&Fichier"
    assert tr("Save As…") == "Enregistrer sous…"
    assert tr("&Save As…\tCtrl+Shift+S") == "&Enregistrer sous…\tCtrl+Shift+S"
    assert tr("Area (Shift+A)") == "Superficie (Shift+A)"
    assert tr("Trade:") == "Corps de métier :"          # French colon
    assert tr("Page 3 of 12") == "Page 3 de 12"
    assert tr("Select a row first.") == "Choisissez d'abord une rangée."
    assert tr("Overhead && profit:") == "Frais généraux et profit :"
    assert tr("Open a PDF: Drawings, specs or any PDF") == \
        "Ouvrir un PDF : Plans, devis ou tout PDF"
    for t in ("Riverbend Branch Library", "A-101", "", None,
              "Cracked tile at the entry"):
        assert tr(t) == t


def test_english_finds_the_command_again(fr):
    for k in ("&File", "Save As…", "Labor Rates && Crews…", "&Help",
              "Send Punch Items to Subs…", "Undo"):
        assert uilang.english(uilang.tr(k)).replace("&&", "&") \
            .replace("&", "") == k.replace("&&", "&").replace("&", "")
    from app.ribbon import clean
    assert clean(uilang.tr("Send Punch Items to Subs…")) == \
        "Send Punch Items to Subs"


def test_each_french_command_leads_back(fr):
    w = _words()["strings"]
    back = {}
    for k, v in w.items():
        back.setdefault(v.lower(), set()).add(k)
    for k, v in w.items():
        if len(back[v.lower()]) == 1 and "&" not in k:
            assert uilang.english(v) == k, k


def test_auto_follows_a_french_computer(monkeypatch):
    monkeypatch.delenv("QUANTISHEET_LANG", raising=False)
    monkeypatch.setattr(uilang, "choice", lambda: "auto")
    monkeypatch.setattr(uilang, "system_language", lambda: "fr")
    uilang._reset()
    try:
        assert uilang.language() == "fr"
        assert uilang.tr("Save") == "Enregistrer"
    finally:
        uilang._reset()


def test_french_is_saved_and_the_restart_note_is_readable(monkeypatch):
    saved = {}
    from app import settings
    monkeypatch.setattr(settings, "set", lambda k, v: saved.update({k: v}))
    assert uilang.set_language("fr") == "fr"
    assert saved == {"ui_language": "fr"}
    note = uilang.restart_note("fr", "en")
    assert note.splitlines() == [
        "Redémarrez QuantiSheet pour voir les écrans en français.",
        "Restart QuantiSheet to see the screens in French."]
    assert uilang.restart_note("es", "fr").splitlines()[1].startswith(
        "Redémarrez")
    assert ("fr", "Français") in uilang.LANGS


# ---- the desktop's windows -------------------------------------------------------

@pytest.fixture
def qapp_fr(fr):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    f = uilang.install(app)
    assert f is not None
    yield app
    app.removeEventFilter(f)


def test_a_dialog_shows_in_french(qapp_fr):
    from PySide6.QtWidgets import (QComboBox, QDialog, QFormLayout, QLabel,
                                   QLineEdit, QPushButton, QVBoxLayout)
    d = QDialog()
    d.setWindowTitle("Send Punch Items to Subs")
    v = QVBoxLayout(d)
    lab = QLabel("<b>Photos and voice notes</b>")
    v.addWidget(lab)
    f = QFormLayout()
    e = QLineEdit("Cracked tile")
    e.setPlaceholderText("e.g. Room 204, north wall")
    f.addRow("Priority:", e)
    pr = QComboBox()
    pr.addItem("High", "high")
    f.addRow("Packet language:", pr)
    v.addLayout(f)
    b = QPushButton("Cancel")
    v.addWidget(b)
    d.show()
    qapp_fr.processEvents()
    assert d.windowTitle() == "Envoyer les déficiences aux sous-traitants"
    assert lab.text() == "<b>Photos et notes vocales</b>"
    assert e.text() == "Cracked tile"
    assert e.placeholderText() == "p. ex. Pièce 204, mur nord"
    assert f.labelForField(e).text() == "Priorité :"
    assert f.labelForField(pr).text() == "Langue du dossier :"
    assert pr.itemText(0) == "Élevée" and pr.itemData(0) == "high"
    assert b.text() == "Annuler"
    d.close()


def test_language_menu_names_all_three():
    src = open(os.path.join(ROOT, "app", "mw_menus.py"),
               encoding="utf-8").read()
    assert 'addMenu("Language (Idioma, Langue)")' in src
    es = _words("es")["strings"]
    assert es["Language (Idioma, Langue)"].startswith("Idioma")
    assert _words()["strings"]["Language (Idioma, Langue)"].startswith(
        "Langue")


# ---- the subs' punch packets and links -------------------------------------------

def _doc():
    from test_field_pins import _two_subs
    return _two_subs()


def test_packet_in_french_and_its_reply(tmp_path):
    d = _doc()
    out = str(tmp_path / "abc.html")
    got = punchpacket.make(d, out, "ABC Tile", "Acme GC", "pm@acme.test",
                           "Riverbend", lang="fr")
    page = open(out, encoding="utf-8").read()
    assert '<html lang="fr">' in page
    for s in ("Liste de déficiences pour ABC Tile",
              "1 déficience de Acme GC", "Renvoyer",
              "Ajouter une photo de la correction",
              "Écrire au sujet de cette déficience", "ouverte"):
        assert s in page, s
    assert "Cracked tile" in page
    assert "Punch list for" not in page and "Send Back" not in page
    assert punchpacket.packets(d)[-1]["lang"] == "fr"
    reply = {"kind": punchpacket.KIND, "token": got["token"],
             "opened": "2026-12-22T09:41", "viewed": {},
             "items": {"P-001": {"done": True, "note": "Remplacé"}}}
    assert punchpacket.take_reply(d, json.dumps(reply).encode())["done"] == 1
    assert ("fr", "Français") in punchpacket.PACKET_LANGS
    # every packet word is in French too
    assert set(punchpacket.WORDS["fr"]) == set(punchpacket.WORDS["en"])


def test_relay_link_in_french():
    from test_field_pins import _Client
    d = _doc()
    got = punchpacket.post_to_hub(d, _Client(), "ABC Tile", "Acme", "",
                                  "Job", lang="fr")
    assert got["link"] == f"/punch.html?t={got['token']}&lang=fr"
    page = open(os.path.join(ROOT, "app", "collab", "web", "punch.html"),
                encoding="utf-8").read()
    assert " fr: {" in page and "Liste de déficiences pour " in page
    assert "Object.hasOwn(WORDS" in page


def test_web_packet_takes_french(tmp_path):
    from app import webapi_field
    d = _doc()
    src = str(tmp_path / "job.pdf")
    d.save(src)
    out = str(tmp_path / "p.html")
    webapi_field.punch_packet(src, out, assignee="ABC Tile", lang="fr")
    assert '<html lang="fr">' in open(out, encoding="utf-8").read()
    js = open(os.path.join(ROOT, "web_app", "web-field.js"),
              encoding="utf-8").read()
    assert "<option value='fr'>Français</option>" in js


# ---- the web build and the guides ------------------------------------------------

def test_web_build_carries_french():
    src = open(os.path.join(ROOT, "tools", "build_web_app.py"),
               encoding="utf-8").read()
    assert 'LANG_CODES = ("es", "fr")' in src and '# w8p: ' in src
    loc = os.path.join(ROOT, "browser_extension", "pdfjs", "web", "locale")
    with open(os.path.join(loc, "locale.json"), encoding="utf-8") as f:
        paths = json.load(f)
    assert paths["fr"] == "fr/viewer.ftl"
    assert os.path.getsize(os.path.join(loc, "fr", "viewer.ftl")) > 10000
    js = open(os.path.join(ROOT, "web_app", "web-lang.js"),
              encoding="utf-8").read()
    assert 'const CODES = ["es", "fr"]' in js
    assert 'fr: "fr"' in js and '["fr", "Français"]' in js
    assert "Language (Idioma, Langue)" in js


def test_guides_say_french():
    g = open(os.path.join(ROOT, "docs", "guide", "guide_src.txt"),
             encoding="utf-8").read()
    assert "**Screens in French** (1.1.71)" in g
    assert "English, Español or Français" in g
    i = open(os.path.join(ROOT, "docs", "guide", "guide_src_ios.txt"),
             encoding="utf-8").read()
    assert "{{store<w8p|**Next update.** }}**Screens in French:**" in i
