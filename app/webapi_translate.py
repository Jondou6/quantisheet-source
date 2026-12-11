"""Translate a whole PDF on the web (Dec 10; web_app/web-translate.js
through web-py.js): the desktop's own page work (app/translate_doc.py),
run in the browser. The words are translated by the page itself, on the
device, between the two calls; nothing is uploaded.

    translate_texts {path, pages?, language, mark?}
        the texts to translate, each once, in page order, and what was
        found on the pages (pieces, scanned pages, ...)
    translate_apply {path, out, language, texts, translations, pages?,
                     mark?, stopped?}
        writes the translated copy to `out` and says what was done.
        `texts` is the list translate_texts gave; `translations` is as
        long, with "" (or the same words) where there is none
"""
import fitz

from . import translate_doc as td


def _open(path):
    doc = fitz.open(path)
    if doc.needs_pass:
        doc.close()
        raise ValueError("This PDF is protected. Remove Security first "
                         "(Password & Split), then translate the unlocked "
                         "copy.")
    return doc


def translate_texts(path, language, pages=None, mark=True):
    doc = _open(path)
    try:
        found = td.units(doc, pages)
    finally:
        doc.close()
    info = found["info"]
    if not info["pieces"]:
        raise ValueError(td.nothing_message(info))
    return {"texts": td.ask_list(found["units"], language, bool(mark)),
            "info": info}


def translate_apply(path, out, language, texts, translations, pages=None,
                    mark=True, stopped=False):
    if len(texts) != len(translations):
        raise ValueError("The translations don't match the texts.")
    doc = _open(path)
    try:
        found = td.units(doc, pages)
        got = {a: b for a, b in zip(texts, translations)
               if isinstance(b, str) and b.strip()}
        done, same = td.collect(found["units"], got, language, bool(mark))
        if not [k for k in done if k != td.NOTICE_ID]:
            raise ValueError("Nothing came back translated - the text may "
                             f"already be in {language}.")
        made = td.build(doc, found["units"], done, language, bool(mark))
        td.save(doc, out)
    finally:
        doc.close()
    state = {"stopped": bool(stopped), "error": None, "unchanged": same}
    text, warn = td.summary(found["info"], state, made, language)
    # read back: the copy opens, has every page, and its words changed
    chk = fitz.open(out)
    try:
        if chk.page_count != found["info"]["page_count"]:
            raise ValueError("The translated copy didn't check out (its "
                             "page count changed), so nothing was saved.")
    finally:
        chk.close()
    return {"text": text, "warnings": warn, "made": made,
            "pages": found["info"]["page_count"]}


CALLS = {"translate_texts": translate_texts,
         "translate_apply": translate_apply}
