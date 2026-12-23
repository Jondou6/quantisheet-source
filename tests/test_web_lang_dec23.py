"""The Dec 22-23 web tools in Spanish and French (Dec 23, Jon: "keep
building"): PDF Tools > Pages (Booklet, Reduce File Size, Header & Footer,
Bates, Watermark, Flatten, Stitch Sheets, Replace Pages, Import/Export
Markups, Compare Text), Check Scan Quality and Batch Compliance & Redaction
were English only. The word lists (app/data/lang/es.json, fr.json) now
carry them, and their result messages by pattern."""
import json
import os

import pytest

from app import uilang

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CASES = [
    ("Make the Layout", "Hacer la distribución", "Faire la mise en page"),
    ("Booklet (fold and staple)", "Folleto (doblar y engrapar)", "Livret (plier et agrafer)"),
    ("Make a Smaller Copy", "Hacer una copia más pequeña", "Faire une copie plus petite"),
    ("Add Bates Numbers", "Agregar números Bates", "Ajouter les numéros Bates"),
    ("Stitch These Sheets", "Unir estas hojas", "Joindre ces feuilles"),
    ("Straighten Tilted Pages", "Enderezar páginas torcidas", "Redresser les pages inclinées"),
    ("Batch Compliance & Redaction", "Cumplimiento y tachado por lotes", "Conformité et caviardage par lots"),
    ("Redact and prove", "Tachar y demostrar", "Caviarder et prouver"),
    ("None (pick below)", "Ninguno (elija abajo)", "Aucun (choisir ci-dessous)"),
    ("Choose PDFs…", "Elegir PDF…", "Choisir des PDF…"),
    ("Saved bk_booklet.pdf: 2 sheet(s), both sides.",
     "Guardado: bk_booklet.pdf: 2 hoja(s), por ambos lados.",
     "Enregistré : bk_booklet.pdf : 2 feuille(s), recto verso."),
    ("Imported 3 markup(s).", "Se importaron 3 marca(s).", "3 annotation(s) importée(s)."),
    ("Watermarked 6 page(s). Save PDF keeps it; Undo in the editing tools takes it back.",
     "Marca de agua en 6 página(s). Guardar PDF la conserva; Deshacer en las herramientas de edición la revierte.",
     "Filigrane sur 6 page(s). Enregistrer le PDF le garde; Annuler dans les outils d'édition le défait."),
    ("Flattened 1 markup(s) and 2 form field(s) into the pages.",
     "Se aplanó 1 marca(s) y 2 campo(s) de formulario en las páginas.",
     "1 annotation(s) et 2 champ(s) de formulaire aplati(s) dans les pages."),
]


@pytest.mark.parametrize("en,es,fr", CASES)
def test_new_web_tools_in_spanish_and_french(en, es, fr):
    assert uilang.tr(en, "es") == es
    assert uilang.tr(en, "fr") == fr


def test_both_lists_have_the_same_new_phrases():
    es = json.load(open(os.path.join(ROOT, "app", "data", "lang", "es.json"), encoding="utf-8"))
    fr = json.load(open(os.path.join(ROOT, "app", "data", "lang", "fr.json"), encoding="utf-8"))
    for en, _e, _f in CASES[:10]:
        key = en.rstrip("…")
        assert key in es["phrases"] or key in es["strings"]
        assert key in fr["phrases"] or key in fr["strings"]
    assert [p for p, _ in es["patterns"]] == [p for p, _ in fr["patterns"]]


def test_web_build_copies_the_lists():
    src = open(os.path.join(ROOT, "tools", "build_web_app.py"), encoding="utf-8").read()
    assert 'LANG_CODES = ("es", "fr")' in src
