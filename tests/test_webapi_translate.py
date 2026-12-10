"""Translate Document on the web (app/webapi_translate.py, Dec 10), called
as the web page calls it: the texts go out once each, the page translates
them (here a stand-in), and the copy is written and read back with pypdf,
which shares no code with PyMuPDF."""
import json

import pytest
from pypdf import PdfReader

from app import webapi
from test_translate_doc import _spec, fake


def _call(fn, **args):
    return json.loads(webapi.call(fn, json.dumps(args)))


def test_texts_then_apply(tmp_path):
    src, out = str(tmp_path / "in.pdf"), str(tmp_path / "out.pdf")
    _spec(src)
    got = _call("translate_texts", path=src, language="Spanish")
    assert got["ok"], got
    texts = got["texts"]
    assert "Tape and finish all joints." in texts
    assert not any(t in ("A-501", "3'-6\"", "1,250 SF") for t in texts)
    assert texts[-1].startswith("Machine translation into Spanish")
    assert got["info"]["pieces"] >= 8
    res = _call("translate_apply", path=src, out=out, language="Spanish",
                texts=texts, translations=fake(texts))
    assert res["ok"], res
    assert res["pages"] == 1 and res["text"].startswith("Translated ")
    words = " ".join(PdfReader(out).pages[0].extract_text().split())
    assert "Tapeo ando" in words and "allo jointso." in words
    assert "A-501" in words and "1,250 SF" in words
    assert "Machineo translationo" in words


def test_a_stop_part_way_keeps_what_was_translated(tmp_path):
    src, out = str(tmp_path / "in.pdf"), str(tmp_path / "out.pdf")
    _spec(src)
    texts = _call("translate_texts", path=src, language="Spanish",
                  mark=False)["texts"]
    half = fake(texts[:3]) + [""] * (len(texts) - 3)
    res = _call("translate_apply", path=src, out=out, language="Spanish",
                texts=texts, translations=half, mark=False, stopped=True)
    assert res["ok"] and res["made"]["written"] == 3
    assert any("stopped early" in w for w in res["warnings"])


def test_what_cannot_be_done_is_said(tmp_path):
    src = str(tmp_path / "in.pdf")
    _spec(src)
    bad = _call("translate_texts", path=src, language="Spanish", pages="7")
    assert not bad["ok"] and "between 1 and 1" in bad["error"]
    texts = _call("translate_texts", path=src, language="Spanish")["texts"]
    same = _call("translate_apply", path=src, out=str(tmp_path / "o.pdf"),
                 language="Spanish", texts=texts, translations=texts)
    assert not same["ok"] and "already be in Spanish" in same["error"]
    short = _call("translate_apply", path=src, out=str(tmp_path / "o.pdf"),
                  language="Spanish", texts=texts, translations=texts[:1])
    assert not short["ok"] and "don't match" in short["error"]
    import fitz
    d = fitz.open()
    d.new_page().insert_text((72, 72), "Made-up locked words")
    locked = str(tmp_path / "locked.pdf")
    d.save(locked, encryption=fitz.PDF_ENCRYPT_AES_256, user_pw="open-me",
           owner_pw="own-me")
    got = _call("translate_texts", path=locked, language="Spanish")
    assert not got["ok"] and "Remove Security" in got["error"]
