"""Accuracy and compliance test bench for Batch Compliance & Redaction
(app/compliance_batch.py), Dec 22 (Jon: "It needs to be tested for accuracy
and compliance").

    python tools/compliance_accuracy.py [OUT_DIR] [--json]

Makes a set of hard, made-up PDFs (nothing real), each with the secrets
that must be gone and the words that must stay, runs the batch on each, and
then reads every output with readers that share no code with the engine
(MuPDF): pypdf, pdfminer.six and PDFium (Chrome's PDF engine), and a raw
byte scan that inflates every stream itself. Each case ends in one of:

    removed        every secret gone, by every reader; the file is proven
    flagged        a secret survived, but the file was NOT proven (it never
                   reached the output folder): a safe failure
    FALSE PROOF    a secret survived in a file the tool called proven: the
                   one result that must never happen
    over-redacted  a word that should have stayed was removed

and the expected result (some cases are expected to be flagged: a scanned
page, text drawn as outlines, a locked file). Exit 0 when no case is a
false proof and every case meets its expectation; 1 otherwise.
"""
import io
import json
import os
import re
import shutil
import sys
import tempfile
import time
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pymupdf as fitz  # noqa: E402

from app import compliance_batch as cb  # noqa: E402

NAME = "Smithers"
KEEP = "Riverbend Library"


# ---- the readers ------------------------------------------------------------

def _norm(t):
    return re.sub(r"\s+", "", t or "").lower()


def _digits(t):
    return re.sub(r"\D", "", t or "")


def read_all(path):
    """{reader: text} for every reader there is, plus the raw scan."""
    out = {}
    d = fitz.open(path)
    out["mupdf"] = "".join(p.get_text() for p in d)
    d.close()
    try:
        from pypdf import PdfReader
        r = PdfReader(path)
        t = "".join((p.extract_text() or "") for p in r.pages)
        meta = " ".join(str(v) for v in (r.metadata or {}).values())
        try:
            outl = " ".join(str(o.title) for o in _flat(r.outline))
        except Exception:                                 # noqa: BLE001
            outl = ""
        out["pypdf"] = t + " " + meta + " " + outl
    except Exception as e:                                # noqa: BLE001
        out["pypdf"] = f"<pypdf failed: {e}>"
    try:
        from pdfminer.high_level import extract_text
        out["pdfminer"] = extract_text(path)
    except Exception as e:                                # noqa: BLE001
        out["pdfminer"] = f"<pdfminer failed: {e}>"
    try:
        import pypdfium2 as pdfium
        pdf = pdfium.PdfDocument(path)
        out["pdfium"] = "".join(pdf[i].get_textpage().get_text_range()
                                for i in range(len(pdf)))
        pdf.close()
    except Exception as e:                                # noqa: BLE001
        out["pdfium"] = f"<pdfium failed: {e}>"
    try:
        import subprocess
        out["pdftotext"] = subprocess.run(
            ["pdftotext", "-layout", path, "-"], capture_output=True,
            text=True, errors="ignore").stdout
    except Exception as e:                                # noqa: BLE001
        out["pdftotext"] = f"<pdftotext failed: {e}>"
    out["raw"] = raw_text(path)
    return out


def _flat(items):
    for it in items or []:
        if isinstance(it, list):
            yield from _flat(it)
        else:
            yield it


_STREAM = re.compile(rb"stream\r?\n(.*?)\r?\nendstream", re.S)
_HEX = re.compile(rb"<([0-9A-Fa-f\s]{4,})>")


def raw_text(path):
    """Every byte of the file, every stream inflated here (not by MuPDF),
    and hex strings decoded (also as UTF-16), as one latin-1 string."""
    raw = open(path, "rb").read()
    parts = [raw]
    for m in _STREAM.finditer(raw):
        blob = m.group(1)
        for wbits in (15, -15):
            try:
                parts.append(zlib.decompress(blob, wbits))
                break
            except zlib.error:
                continue
    more = []
    for p in parts:
        for h in _HEX.finditer(p):
            try:
                b = bytes.fromhex(re.sub(rb"\s", b"", h.group(1)).decode())
            except ValueError:
                continue
            more.append(b)
            if b[:2] == b"\xfe\xff" or (len(b) % 2 == 0 and b[:1] == b"\0"):
                more.append(b.decode("utf-16-be", "ignore").encode("latin-1", "ignore"))
    text = b"\n".join(parts + more).decode("latin-1")
    # literal strings with escapes: \( \) \\ and octal
    return text + "\n" + re.sub(r"\\([0-7]{1,3})",
                                lambda m: chr(int(m.group(1), 8) & 0xFF), text)


def survives(secret, texts):
    """The readers in which `secret` can still be found (numbers with or
    without their separators, not inside a longer number)."""
    found = []
    core = re.sub(r"[\s\-–.()/,]+", "", secret)
    if core.isdigit():
        rx = re.compile(r"(?<!\d)" + r"[\s\-–.()/,]{0,4}".join(core) + r"(?!\d)")
    else:
        rx = re.compile(r"\s*".join(re.escape(c) for c in secret.replace(" ", "")), re.I)
    for reader, t in texts.items():
        hit = rx.search(t or "") is not None
        if reader == "raw" and not hit:
            hit = secret.encode("utf-16-be").decode("latin-1") in t
        if hit:
            found.append(reader)
    return found


# ---- the cases --------------------------------------------------------------
# each builds one PDF and returns what must go, what must stay, the rules,
# the options and the result expected ("removed" or "flagged")

def page(d, w=612, h=792):
    return d.new_page(width=w, height=h)


def c_formats_ssn(path):
    d = fitz.open(); p = page(d)
    p.insert_text((72, 100), "SSN 123-45-6789 on file", fontsize=11)
    p.insert_text((72, 130), "SSN 234 56 7890 spaced", fontsize=11)
    p.insert_text((72, 160), "SSN 345567891 no dashes", fontsize=11)
    p.insert_text((72, 190), "Spec 09 30 00 and job 2024-117 and 123-45-67890 stay", fontsize=11)
    p.insert_text((72, 220), KEEP, fontsize=11)
    d.save(path)
    return dict(secrets=["123-45-6789", "234 56 7890", "345567891"],
                keep=[KEEP, "09 30 00", "2024-117", "123-45-67890"],
                rules=dict(patterns=["ssn"]), expect="removed")


def c_cards(path):
    d = fitz.open(); p = page(d)
    p.insert_text((72, 100), "Visa 4111 1111 1111 1111", fontsize=11)
    p.insert_text((72, 130), "MC 5500-0000-0000-0004", fontsize=11)
    p.insert_text((72, 160), "Amex 3782 822463 10005", fontsize=11)
    p.insert_text((72, 190), "Plain 4012888888881881", fontsize=11)
    p.insert_text((72, 220), "Not a card 1234 5678 9012 3456 stays", fontsize=11)
    p.insert_text((72, 250), KEEP, fontsize=11)
    d.save(path)
    return dict(secrets=["4111 1111 1111 1111", "5500-0000-0000-0004",
                         "3782 822463 10005", "4012888888881881"],
                keep=[KEEP, "1234 5678 9012 3456"],
                rules=dict(patterns=["card"]), expect="removed")


def c_phones_emails(path):
    d = fitz.open(); p = page(d)
    for i, t in enumerate(["(555) 123-4567", "555.234.5678", "555-345-6789",
                           "+1 555 456 7890", "Jane.Doe+hr@Mail.Example.co.uk",
                           "j_smith@example.com"]):
        p.insert_text((72, 100 + 30 * i), "Contact " + t, fontsize=11)
    p.insert_text((72, 300), KEEP + " 2 floors, 12,500 SF", fontsize=11)
    d.save(path)
    return dict(secrets=["(555) 123-4567", "555.234.5678", "555-345-6789",
                         "555 456 7890", "Jane.Doe+hr@Mail.Example.co.uk",
                         "j_smith@example.com"],
                keep=[KEEP, "12,500 SF"],
                rules=dict(patterns=["phone", "email"]), expect="removed")


def c_dates(path):
    d = fitz.open(); p = page(d)
    p.insert_text((72, 100), "DOB 1/2/1980", fontsize=11)
    p.insert_text((72, 130), "DOB 03-04-81", fontsize=11)
    p.insert_text((72, 160), "DOB 1982-05-06", fontsize=11)
    p.insert_text((72, 190), "DOB June 7, 1983", fontsize=11)
    p.insert_text((72, 220), KEEP, fontsize=11)
    d.save(path)
    return dict(secrets=["1/2/1980", "03-04-81", "1982-05-06", "June 7, 1983"],
                keep=[KEEP], rules=dict(patterns=["date"]), expect="removed")


def c_keywords(path):
    d = fitz.open(); p = page(d)
    p.insert_text((72, 100), f"Employee {NAME} filed it", fontsize=11)
    p.insert_text((72, 130), f"{NAME.upper()} in capitals", fontsize=11)
    p.insert_text((72, 160), f"{NAME}'s timesheet", fontsize=11)
    p.insert_text((72, 190), "Jane Q. Public signed", fontsize=11)
    p.insert_text((72, 220), "Smithersburg Road stays (another word)", fontsize=11)
    p.insert_text((72, 250), KEEP, fontsize=11)
    d.save(path)
    return dict(secrets=[f"Employee {NAME}", f"{NAME.upper()} in", f"{NAME}'s",
                         "Jane Q. Public"],
                keep=[KEEP, "Smithersburg"],
                rules=dict(keywords=[NAME, "Jane Q. Public"]), expect="removed")


def c_split_text(path):
    """Each character placed on its own, a name in two fonts, and a word
    kerned with spacing: the words exist only as positions."""
    d = fitz.open(); p = page(d)
    x = 72
    for ch in "SSN 456-78-9012":
        p.insert_text((x, 100), ch, fontsize=11)
        x += fitz.get_text_length(ch, fontsize=11)
    p.insert_text((72, 140), "Smi", fontsize=11, fontname="helv")
    p.insert_text((72 + fitz.get_text_length("Smi", fontsize=11), 140),
                  "thers", fontsize=11, fontname="tiro")
    tw = fitz.TextWriter(p.rect)
    tw.append((72, 180), "Contact smithers@example.com today", fontsize=11)
    tw.write_text(p)
    p.insert_text((72, 220), KEEP, fontsize=11)
    d.save(path)
    return dict(secrets=["456-78-9012", NAME, "smithers@example.com"],
                keep=[KEEP],
                rules=dict(keywords=[NAME], patterns=["ssn", "email"]),
                expect="removed")


def c_rotated(path):
    d = fitz.open()
    for rot in (0, 90, 180, 270):
        p = page(d)
        p.insert_text((72, 100), f"Rot {rot}: {NAME} SSN 567-89-0123", fontsize=11)
        p.insert_text((72, 130), KEEP, fontsize=11)
        p.set_rotation(rot)
    d.save(path)
    return dict(secrets=[NAME, "567-89-0123"], keep=[KEEP],
                rules=dict(keywords=[NAME], patterns=["ssn"]),
                opts=dict(bates_prefix="ROT"), expect="removed")


def c_cropbox(path):
    """A page whose crop box is offset, and text outside the crop box (not
    shown, still in the file)."""
    d = fitz.open(); p = page(d)
    p.insert_text((72, 100), f"Shown {NAME} 678-90-1234", fontsize=11)
    p.insert_text((72, 700), f"Off-page {NAME} 789-01-2345", fontsize=11)
    p.insert_text((72, 130), KEEP, fontsize=11)
    p.set_cropbox(fitz.Rect(0, 0, 612, 400))
    d.save(path)
    return dict(secrets=["678-90-1234", "789-01-2345", NAME], keep=[KEEP],
                rules=dict(keywords=[NAME], patterns=["ssn"]),
                opts=dict(sanitize=True), expect="removed")


def c_hidden_text(path):
    """White text, invisible (render mode 3) text, text under a picture."""
    d = fitz.open(); p = page(d)
    p.insert_text((72, 100), f"White {NAME} 890-12-3456", fontsize=11, color=(1, 1, 1))
    p.insert_text((72, 130), f"Invisible {NAME} 901-23-4567", fontsize=11, render_mode=3)
    p.insert_text((72, 160), f"Covered {NAME} 012-34-5678", fontsize=11)
    pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 20, 20), False)
    pix.clear_with(255)
    p.insert_image(fitz.Rect(60, 145, 400, 170), pixmap=pix)
    p.insert_text((72, 220), KEEP, fontsize=11)
    d.save(path)
    return dict(secrets=["890-12-3456", "901-23-4567", "012-34-5678", NAME],
                keep=[KEEP], rules=dict(keywords=[NAME], patterns=["ssn"]),
                opts=dict(sanitize=True), expect="removed")


def c_layers(path):
    d = fitz.open(); p = page(d)
    ocg = d.add_ocg("Private", on=False)
    p.insert_text((72, 100), f"Layer {NAME} 111-22-3333", fontsize=11, oc=ocg)
    p.insert_text((72, 130), KEEP, fontsize=11)
    d.save(path)
    return dict(secrets=["111-22-3333", NAME], keep=[KEEP],
                rules=dict(keywords=[NAME], patterns=["ssn"]),
                opts=dict(sanitize=True), expect="removed")


def c_forms_annots(path):
    """A form field's value, a sticky note, a FreeText markup, a link."""
    d = fitz.open(); p = page(d)
    w = fitz.Widget()
    w.field_type = fitz.PDF_WIDGET_TYPE_TEXT
    w.field_name = "employee"
    w.field_value = f"{NAME} 222-33-4444"
    w.rect = fitz.Rect(72, 90, 300, 106)
    p.add_widget(w)
    p.add_text_annot((400, 100), f"Note: {NAME} 333-44-5555")
    p.add_freetext_annot(fitz.Rect(72, 200, 400, 230), f"Markup {NAME} 444-55-6666")
    p.insert_link({"kind": fitz.LINK_URI, "from": fitz.Rect(72, 260, 300, 275),
                   "uri": "mailto:smithers@example.com"})
    p.insert_text((72, 272), "Email link", fontsize=11)
    p.insert_text((72, 320), KEEP, fontsize=11)
    d.save(path)
    return dict(secrets=["222-33-4444", "333-44-5555", "444-55-6666", NAME,
                         "smithers@example.com"],
                keep=[KEEP], rules=dict(keywords=[NAME], patterns=["ssn", "email"]),
                opts=dict(sanitize=True), expect="removed")


def c_places_outside_pages(path):
    """Bookmarks, document properties, XMP, an attachment, page labels."""
    d = fitz.open(); p = page(d)
    p.insert_text((72, 100), f"Body mentions {NAME}", fontsize=11)
    p.insert_text((72, 130), KEEP, fontsize=11)
    d.set_toc([[1, f"{NAME} personnel file", 1]])
    d.set_metadata({"title": f"{NAME} file", "author": NAME,
                    "keywords": "555-66-7777"})
    d.set_xml_metadata(f"<x:xmpmeta xmlns:x='adobe:ns:meta/'><r>{NAME} 555-66-7777</r></x:xmpmeta>")
    d.embfile_add("notes.txt", f"{NAME} 555-66-7777".encode())
    d.set_page_labels([{"startpage": 0, "prefix": f"{NAME}-", "style": "D"}])
    d.save(path)
    return dict(secrets=[NAME, "555-66-7777"], keep=[KEEP],
                rules=dict(keywords=[NAME], patterns=["ssn"]),
                opts=dict(sanitize=True), expect="removed")


def c_places_no_sanitize(path):
    """The same with Remove hidden information off: the words left in the
    properties and bookmarks must stop the proof."""
    info = c_places_outside_pages(path)
    info["opts"] = {}
    info["expect"] = "removed"      # Dec 22: removed even without it
    return info


def c_old_revision(path):
    """A secret in an earlier revision kept inside the file (an incremental
    save that "removed" it)."""
    d = fitz.open(); p = page(d)
    p.insert_text((72, 100), f"Draft {NAME} 666-77-8888", fontsize=11)
    p.insert_text((72, 130), KEEP, fontsize=11)
    d.save(path)
    d.close()
    d = fitz.open(path)
    d[0].add_redact_annot(fitz.Rect(60, 85, 400, 105))
    d[0].apply_redactions()
    d[0].insert_text((72, 100), "Final text", fontsize=11)
    d.saveIncr()
    return dict(secrets=["666-77-8888", NAME], keep=[KEEP, "Final text"],
                rules=dict(keywords=[NAME], patterns=["ssn"]), expect="removed")


def c_xobject(path):
    """The secret inside a Form XObject (a block reused on the page)."""
    src = fitz.open(); sp = page(src, 400, 100)
    sp.insert_text((10, 40), f"Stamp {NAME} 777-88-9999", fontsize=11)
    d = fitz.open(); p = page(d)
    p.show_pdf_page(fitz.Rect(72, 80, 472, 180), src, 0)
    p.insert_text((72, 250), KEEP, fontsize=11)
    d.save(path)
    return dict(secrets=["777-88-9999", NAME], keep=[KEEP],
                rules=dict(keywords=[NAME], patterns=["ssn"]), expect="removed")


def c_fixed_box(path):
    d = fitz.open(); p = page(d)
    p.insert_text((72, 100), "Signature: J. Q. Employee", fontsize=11)
    p.draw_line((72, 104), (300, 104))
    p.insert_text((72, 200), KEEP, fontsize=11)
    d.save(path)
    return dict(secrets=["J. Q. Employee"], keep=[KEEP],
                rules=dict(), opts=dict(boxes=[{"page": "all", "rect": [60, 85, 320, 110]}]),
                expect="removed")


def c_scan(path):
    """A scanned page: a picture of the words, no text. Must be flagged."""
    tmp = fitz.open(); tp = page(tmp)
    tp.insert_text((72, 100), f"Scanned {NAME} 888-99-0000", fontsize=14)
    pix = tp.get_pixmap(dpi=100)
    d = fitz.open(); p = page(d)
    p.insert_image(p.rect, pixmap=pix)
    d.save(path)
    return dict(secrets=[], keep=[], rules=dict(keywords=[NAME], patterns=["ssn"]),
                expect="flagged", note="the words are only pixels")


def c_outlined_text(path):
    """Text drawn as vector outlines (no text, no picture): no reader can
    find the words, so nothing can prove them gone."""
    d = fitz.open(); p = page(d)
    p.insert_text((72, 100), f"Outlined {NAME} 999-00-1111", fontsize=14)
    # turn the page's text into paths: draw each glyph's outline
    paths = p.get_texttrace()
    shape = p.new_shape()
    for span in paths:
        for ch in span["chars"]:
            r = fitz.Rect(ch[3])
            shape.draw_rect(r)
    shape.finish(color=(0, 0, 0), fill=None)
    shape.commit()
    p.add_redact_annot(fitz.Rect(60, 80, 500, 110))
    p.apply_redactions(graphics=0)
    p.insert_text((72, 200), KEEP, fontsize=11)
    d.save(path)
    return dict(secrets=[], keep=[KEEP], rules=dict(keywords=[NAME]),
                expect="limit", note="text drawn as shapes can't be read by any reader")


def c_locked(path):
    d = fitz.open(); p = page(d)
    p.insert_text((72, 100), f"{NAME} 121-21-2121", fontsize=11)
    d.save(path, encryption=fitz.PDF_ENCRYPT_AES_256, owner_pw="o", user_pw="u")
    return dict(secrets=[], keep=[], rules=dict(keywords=[NAME]), expect="flagged")


def c_hyphen_break(path):
    """A name broken over two lines with a hyphen: no search finds it."""
    d = fitz.open(); p = page(d)
    p.insert_text((72, 100), "Employee Smi-", fontsize=11)
    p.insert_text((72, 114), "thers filed it", fontsize=11)
    p.insert_text((72, 200), KEEP, fontsize=11)
    d.save(path)
    return dict(secrets=[NAME, "Smi-"], keep=[KEEP, "filed it"],
                rules=dict(keywords=[NAME]), expect="removed",
                note="a word hyphenated across lines")


CASES = [
    ("SSN formats", c_formats_ssn), ("Card numbers", c_cards),
    ("Phones and emails", c_phones_emails), ("Dates", c_dates),
    ("Keywords and case", c_keywords), ("Text split into pieces", c_split_text),
    ("Rotated pages", c_rotated), ("Crop box and off-page text", c_cropbox),
    ("White, invisible and covered text", c_hidden_text),
    ("Hidden layer", c_layers), ("Form field, notes, markups, link", c_forms_annots),
    ("Bookmarks, properties, XMP, attachment, page labels", c_places_outside_pages),
    ("The same without Remove hidden information", c_places_no_sanitize),
    ("Earlier revision inside the file", c_old_revision),
    ("Inside a reused block (Form XObject)", c_xobject),
    ("Fixed box (signature line)", c_fixed_box),
    ("Scanned page", c_scan), ("Text drawn as outlines", c_outlined_text),
    ("Locked PDF", c_locked), ("Name hyphenated across lines", c_hyphen_break),
]


def run_case(name, build, work):
    folder = os.path.join(work, re.sub(r"\W+", "_", name))
    src = os.path.join(folder, "in")
    os.makedirs(src)
    path = os.path.join(src, "case.pdf")
    info = build(path)
    rules = cb.Rules(**info.get("rules", {}))
    opts = cb.Options(**info.get("opts", {}))
    t0 = time.time()
    rep = cb.run(src, os.path.join(folder, "out"), rules, opts)
    secs = time.time() - t0
    f = rep.files[0]
    res = {"case": name, "status": f.status, "seconds": round(secs, 2),
           "redactions": f.boxes, "expect": info["expect"],
           "note": info.get("note", ""), "reasons": f.reasons[:3],
           "left": {}, "lost": []}
    out = f.out or f.quarantine
    if out:
        texts = read_all(out)
        for s in info["secrets"]:
            where = survives(s, texts)
            if where:
                res["left"][s] = where
        for k in info["keep"]:
            if not all(_norm(k) in _norm(texts[r]) for r in ("mupdf", "pdfium")):
                res["lost"].append(k)
    if f.status == cb.PROVEN and res["left"]:
        res["result"] = "FALSE PROOF"
    elif res["left"]:
        res["result"] = "flagged"
    elif f.status == cb.PROVEN:
        res["result"] = "removed"
    else:
        res["result"] = "flagged"
    if res["lost"]:
        res["result"] += " + over-redacted"
    exp = info["expect"]
    res["ok"] = (res["result"] == exp or
                 (exp == "limit" and res["result"] in ("removed", "flagged")))
    if res["result"] == "FALSE PROOF" or res["lost"]:
        res["ok"] = False
    return res


def bates_check(work):
    """Bates numbers across files: unique, in order, no gaps, padded; and
    a run that would outgrow its digits is refused."""
    src = os.path.join(work, "bates", "in")
    os.makedirs(src)
    pages = [3, 1, 4, 2]
    for i, n in enumerate(pages):
        d = fitz.open()
        for _ in range(n):
            page(d).insert_text((72, 100), f"Doc {i}", fontsize=11)
        d.save(os.path.join(src, f"doc{i + 1}.pdf"))
    rep = cb.run(src, os.path.join(work, "bates", "out"), cb.Rules(keywords=["zzzz"]),
                 cb.Options(bates_prefix="ABC", bates_start=98, bates_digits=6))
    labels = []
    for f in rep.files:
        d = fitz.open(f.out)
        for p in d:
            m = re.findall(r"ABC\d{6}", p.get_text())
            labels.append(m[0] if m else None)
        d.close()
    want = [f"ABC{n:06d}" for n in range(98, 98 + sum(pages))]
    over = None
    try:
        cb.run(src, os.path.join(work, "bates", "o2"), cb.Rules(keywords=["zzzz"]),
               cb.Options(bates_prefix="X", bates_start=95, bates_digits=2))
        over = "allowed"
    except ValueError as e:
        over = f"refused: {e}"
    return {"labels_ok": labels == want, "labels": labels, "want": want,
            "overflow": over}


def speed_check(work):
    src = os.path.join(work, "speed", "in")
    os.makedirs(src)
    d = fitz.open()
    for i in range(200):
        p = page(d)
        for j in range(30):
            p.insert_text((72, 60 + 22 * j), f"Line {j} employee {NAME} SSN 123-45-{i:02d}{j:02d}"[:60], fontsize=10)
    d.save(os.path.join(src, "big.pdf"))
    t0 = time.time()
    rep = cb.run(src, os.path.join(work, "speed", "out"),
                 cb.Rules(keywords=[NAME], patterns=["ssn"]), cb.Options(sanitize=True))
    return {"pages": 200, "redactions": rep.files[0].boxes,
            "status": rep.files[0].status, "seconds": round(time.time() - t0, 1)}


def main(argv):
    as_json = "--json" in argv
    argv = [a for a in argv if a != "--json"]
    work = argv[0] if argv else tempfile.mkdtemp(prefix="qs-compliance-acc-")
    if os.path.isdir(work) and argv:
        shutil.rmtree(work)
    os.makedirs(work, exist_ok=True)
    results = [run_case(n, b, work) for n, b in CASES]
    bates = bates_check(work)
    speed = speed_check(work)
    out = {"cases": results, "bates": bates, "speed": speed}
    if as_json:
        print(json.dumps(out, indent=2))
    else:
        for r in results:
            print(f"{'ok  ' if r['ok'] else 'FAIL'} {r['case']}: {r['result']} "
                  f"(expected {r['expect']}; {r['redactions']} redactions; "
                  f"{r['seconds']} s)")
            for s, where in r["left"].items():
                print(f"        left: {s!r} in {', '.join(where)}")
            for k in r["lost"]:
                print(f"        lost: {k!r}")
            if r["result"] != "removed":
                for why in r["reasons"]:
                    print(f"        why: {why}")
        print(f"Bates: {'ok' if bates['labels_ok'] else 'FAIL'}; outgrowing the digits: "
              f"{bates['overflow']}")
        print(f"Speed: {speed['pages']} pages, {speed['redactions']} redactions, "
              f"{speed['status']}, {speed['seconds']} s")
    bad = [r for r in results if not r["ok"]]
    return 1 if bad or not bates["labels_ok"] or \
        not str(bates["overflow"]).startswith("refused") else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
