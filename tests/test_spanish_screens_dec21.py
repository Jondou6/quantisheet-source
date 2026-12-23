"""QuantiSheet's screens in Spanish (Dec 21, the Dec 15 feature list's
Spanish screens): the one word list (app/data/lang/es.json), the look-up
(app/uilang.py), the desktop's windows, the punch packets and sub links
for Spanish-speaking subs, and the web build's copy (web-lang.js).
Made-up files."""
import json
import os
import re

import pytest

from app import punchpacket, uilang

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture
def es(monkeypatch):
    monkeypatch.setenv("QUANTISHEET_LANG", "es")
    uilang._reset()
    yield
    uilang._reset()


def _words():
    with open(uilang.WORDS, encoding="utf-8") as f:
        return json.load(f)


# ---- the word list ---------------------------------------------------------------

def test_word_list_is_whole_and_reads_back():
    data = _words()
    w = data["strings"]
    assert len(w) > 1200
    for k, v in w.items():
        assert k.strip() == k and v.strip() == v and v, k
        assert k.count("{") == v.count("{"), k
    # a Spanish name leads back to one English command (two spellings of
    # one word, Color / Colour, are the only shared ones)
    back = {}
    for k, v in w.items():
        back.setdefault(v.lower(), set()).add(k.lower())
    shared = {v: ks for v, ks in back.items() if len(ks) > 1}
    assert set(shared) <= {"color"}, shared
    for pat, rep in data["patterns"]:
        re.compile(pat)
        assert "$1" in rep
    # the windows' phrases (Dec 21): whole, braces kept, no command lost
    ph = data["phrases"]
    assert len(ph) > 2500
    for k, v in ph.items():
        assert k.strip() == k and v.strip() == v and v, k
        assert k.count("{") == v.count("{"), k
        assert k.count("<") == v.count("<"), k


def test_window_phrases_are_spanish():
    os.environ["QUANTISHEET_LANG"] = "es"
    uilang._reset()
    try:
        assert uilang.tr("Select a row first.") == "Elija primero una fila."
        assert uilang.tr("Pick the spec book (project manual) PDF.").startswith("Elija")
        assert uilang.tr("Overhead && profit:") == "Gastos generales y utilidad:"
        assert uilang.tr("O&&M years (optional):") == "Años de O&&M (opcional):"
        assert uilang.tr("Accounting &program:") == "&Programa contable:"
        assert uilang.tr("Addenda and Q&A (in order)").startswith("Adendas")
        # a phrase that shares its Spanish with a command still leads back
        # to the command
        assert uilang.english(uilang.tr("Undo")) == "Undo"
    finally:
        os.environ.pop("QUANTISHEET_LANG", None)
        uilang._reset()


def test_the_commands_people_use_most_are_in_it():
    w = _words()["strings"]
    for k in ("File", "Open", "Save", "Takeoff", "Estimate", "Markup",
              "Punch List", "New Punch Item", "Send Punch Items to Subs",
              "Length", "Area", "Count", "Scale", "Calibrate (Set Scale)",
              "Undo", "Redo", "Help", "Cancel", "OK", "More tools",
              "Punch Pin (New Punch Item Here)", "Make Packet"):
        assert k in w, k


# ---- the look-up -----------------------------------------------------------------

def test_tr_keeps_mnemonics_dots_keys_and_shortcuts(es):
    assert uilang.language() == "es"
    tr = uilang.tr
    assert tr("&File") == "&Archivo"
    assert tr("Save As…") == "Guardar como…"
    assert tr("Go to Page...") == "Ir a la página..."
    assert tr("&Save As…\tCtrl+Shift+S") == "&Guardar como…\tCtrl+Shift+S"
    assert tr("Area (Shift+A)") == "Área (Shift+A)"
    assert tr("Protect && Repair") == "Proteger y reparar"
    assert tr("Trade:") == "Oficio:"
    assert tr("  Punch List ") == "  Lista de pendientes "
    assert tr("📷 Take photo") == "📷 Tomar foto"
    assert tr("Page 3 of 12") == "Página 3 de 12"
    assert tr("Open a PDF: Drawings, specs or any PDF") == \
        "Abrir un PDF: Planos, especificaciones o cualquier PDF"
    # what isn't in the list, a name, a number: as it was
    for t in ("Riverbend Branch Library", "A-101", "1/4\" = 1'-0\"", "",
              None, "Cracked tile at the entry"):
        assert tr(t) == t


def test_english_finds_the_command_again(es):
    for k in ("&File", "Save As…", "Labor Rates && Crews…", "&Help",
              "Send Punch Items to Subs…"):
        assert uilang.english(uilang.tr(k)).replace("&&", "&") \
            .replace("&", "") == k.replace("&&", "&").replace("&", "")
    from app.ribbon import clean
    assert clean(uilang.tr("Send Punch Items to Subs…")) == \
        "Send Punch Items to Subs"
    assert clean(uilang.tr("&File")) == "File"


def test_english_is_the_default(monkeypatch):
    monkeypatch.delenv("QUANTISHEET_LANG", raising=False)
    monkeypatch.setattr(uilang, "choice", lambda: "en")
    uilang._reset()
    try:
        assert uilang.language() == "en"
        assert uilang.tr("Save") == "Save"
        assert uilang.english("Guardar") == "Guardar"
    finally:
        uilang._reset()


def test_auto_follows_the_computer(monkeypatch):
    monkeypatch.delenv("QUANTISHEET_LANG", raising=False)
    monkeypatch.setattr(uilang, "choice", lambda: "auto")
    for sysl, want in (("es", "es"), ("en", "en"), ("fr", "fr"),
                       ("de", "en")):
        monkeypatch.setattr(uilang, "system_language", lambda s=sysl: s)
        uilang._reset()
        assert uilang.language() == want
    uilang._reset()


def test_set_language_is_saved(monkeypatch):
    saved = {}
    from app import settings
    monkeypatch.setattr(settings, "set", lambda k, v: saved.update({k: v}))
    assert uilang.set_language("es") == "es"
    assert saved == {"ui_language": "es"}
    with pytest.raises(ValueError):
        uilang.set_language("de")


# ---- the desktop's windows -------------------------------------------------------

def test_a_dialog_shows_in_spanish(es, qapp_es):
    from PySide6.QtWidgets import (QComboBox, QDialog, QFormLayout, QLabel,
                                   QLineEdit, QPushButton, QTableWidget,
                                   QVBoxLayout)
    d = QDialog()
    d.setWindowTitle("Send Punch Items to Subs")
    v = QVBoxLayout(d)
    lab = QLabel("<b>Photos and voice notes</b>")
    v.addWidget(lab)
    t = QTableWidget(0, 2)
    t.setHorizontalHeaderLabels(["Sub (Assigned to)", "Open items"])
    v.addWidget(t)
    f = QFormLayout()
    e = QLineEdit("Cracked tile")
    e.setPlaceholderText("e.g. Room 204, north wall")
    f.addRow("Location:", e)
    pr = QComboBox()
    pr.addItem("High", "high")
    pr.addItem("Electrical")           # no value of its own: left alone
    f.addRow("Priority:", pr)
    v.addLayout(f)
    b = QPushButton("Cancel")
    v.addWidget(b)
    d.show()
    qapp_es.processEvents()
    assert d.windowTitle() == "Enviar pendientes a los subcontratistas"
    assert lab.text() == "<b>Fotos y notas de voz</b>"
    assert t.horizontalHeaderItem(0).text() == \
        "Subcontratista (asignado a)"
    assert e.text() == "Cracked tile"                     # typed: never
    assert e.placeholderText() == "p. ej. cuarto 204, muro norte"
    assert f.labelForField(e).text() == "Ubicación:"
    assert pr.itemText(0) == "Alta" and pr.itemData(0) == "high"
    assert pr.itemText(1) == "Electrical"
    assert b.text() == "Cancelar"
    d.close()


def test_menus_translate_as_they_open_and_keep_shortcuts(es, qapp_es):
    from PySide6.QtGui import QAction
    from PySide6.QtWidgets import QMenu
    m = QMenu("&File")
    a = QAction("Save &As…", m)
    a.setShortcut("Ctrl+Shift+S")
    m.addAction(a)
    m.popup(m.pos())
    qapp_es.processEvents()
    assert a.text().replace("&", "") == "Guardar como…"
    assert a.shortcut().toString() == "Ctrl+Shift+S"
    assert m.title() == "&Archivo"
    late = QAction("Print…", m)               # added after it opened
    m.addAction(late)
    m.hide()
    m.popup(m.pos())
    qapp_es.processEvents()
    assert late.text() == "Imprimir…"
    m.hide()


@pytest.fixture
def qapp_es(es):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    f = uilang.install(app)
    yield app
    if f is not None:
        app.removeEventFilter(f)


def test_language_menu_is_in_view(monkeypatch):
    src = open(os.path.join(ROOT, "app", "mw_menus.py"),
               encoding="utf-8").read()
    assert 'addMenu("Language (Idioma, Langue)")' in src
    assert [c for c, _n in uilang.LANGS] == ["auto", "en", "es", "fr"]


# ---- the subs' punch packets and links -------------------------------------------

def _doc():
    from test_field_pins import _two_subs
    return _two_subs()


def test_packet_in_spanish_and_its_reply(tmp_path):
    d = _doc()
    out = str(tmp_path / "abc.html")
    got = punchpacket.make(d, out, "ABC Tile", "Acme GC", "pm@acme.test",
                           "Riverbend", lang="es")
    page = open(out, encoding="utf-8").read()
    assert '<html lang="es">' in page
    for s in ("Lista de pendientes para ABC Tile", "1 pendiente de Acme GC",
              "Enviar respuesta", "Agregar una foto del arreglo",
              "Escribir sobre este pendiente", "abierto"):
        assert s in page, s
    assert "Cracked tile" in page            # the GC's own words, as typed
    assert "Punch list for" not in page and "Send Back" not in page
    pk = punchpacket.packets(d)[-1]
    assert pk["lang"] == "es"
    reply = {"kind": punchpacket.KIND, "token": got["token"],
             "opened": "2026-12-21T09:41", "viewed": {},
             "items": {"P-001": {"done": True, "note": "Ya se cambió"}}}
    r = punchpacket.take_reply(d, json.dumps(reply).encode())
    assert r["done"] == 1                    # the reply is the same file
    # English stays the default
    out2 = str(tmp_path / "en.html")
    punchpacket.make(d, out2, "Pro Paint", "", "", "Job")
    assert "Punch list for Pro Paint" in open(out2, encoding="utf-8").read()


def test_relay_link_in_spanish():
    from test_field_pins import _Client
    d = _doc()
    got = punchpacket.post_to_hub(d, _Client(), "ABC Tile", "Acme", "",
                                  "Job", lang="es")
    assert got["link"] == f"/punch.html?t={got['token']}&lang=es"
    page = open(os.path.join(ROOT, "app", "collab", "web", "punch.html"),
                encoding="utf-8").read()
    assert 'get("lang")' in page and " es: {" in page
    assert "Lista de pendientes para " in page and "Enviar esta respuesta" in page


def test_web_packet_takes_the_language(tmp_path):
    from app import webapi_field
    d = _doc()
    src = str(tmp_path / "job.pdf")
    d.save(src)
    out = str(tmp_path / "p.html")
    webapi_field.punch_packet(src, out, assignee="ABC Tile", lang="es")
    assert '<html lang="es">' in open(out, encoding="utf-8").read()
    js = open(os.path.join(ROOT, "web_app", "web-field.js"),
              encoding="utf-8").read()
    assert "qsFdLang" in js and "lang }" in js


# ---- the web build ---------------------------------------------------------------

def test_web_build_carries_the_words_and_pdfjs_spanish():
    src = open(os.path.join(ROOT, "tools", "build_web_app.py"),
               encoding="utf-8").read()
    assert '"web-lang.js"' in src and 'LANG_CODES = ("es", "fr")' in src
    loc = os.path.join(ROOT, "browser_extension", "pdfjs", "web", "locale")
    with open(os.path.join(loc, "locale.json"), encoding="utf-8") as f:
        paths = json.load(f)
    assert paths["es-es"] == "es-ES/viewer.ftl" and paths["en-us"]
    assert os.path.getsize(os.path.join(loc, "es-ES", "viewer.ftl")) > 10000
    js = open(os.path.join(ROOT, "web_app", "web-lang.js"),
              encoding="utf-8").read()
    assert '"../../lang/" + code + ".json"' in js and "localeProperties" in js
    # the PDF's own words and what people type are never changed
    assert ".textLayer" in js and "textarea" in js and "contenteditable" in js
    # the three scripts that found the Pages item by its words
    for name in ("web-ocr.js", "web-review.js", "web-protect.js"):
        s = open(os.path.join(ROOT, "web_app", name), encoding="utf-8").read()
        assert "QSLang.english(x)" in s, name
