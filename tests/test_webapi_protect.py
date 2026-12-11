"""Passwords and splitting on the web (app/webapi_protect.py, Dec 8): the
desktop's Password Protect, Remove Security, Split and Extract, called as
the web page calls them. Each file made is read back with pypdf (and
pikepdf when installed): readers that share no code with PyMuPDF, so a
file that only PyMuPDF thinks is right fails here."""
import json
import os

import fitz
import pytest
from pypdf import PdfReader

from app import webapi, webapi_protect

try:
    import pikepdf
except ImportError:                      # pypdf alone still checks
    pikepdf = None


def _call(fn, **args):
    return json.loads(webapi.call(fn, json.dumps(args)))


def _pdf(path, pages=6, toc=None, encrypt=None):
    """A made-up plan set: page k says 'Sheet A-<k+1> made-up'."""
    d = fitz.open()
    for k in range(pages):
        p = d.new_page()
        p.insert_text((72, 72), f"Sheet A-{k + 1} made-up page {k + 1}")
    if toc:
        d.set_toc(toc)
    kw = encrypt or {}
    d.save(str(path), **kw)
    return str(path)


def _words(reader, k):
    return reader.pages[k].extract_text().split()


# ---- protect -------------------------------------------------------------

def test_protect_needs_the_open_password_and_keeps_the_limits(tmp_path):
    src = _pdf(tmp_path / "plans.pdf")
    out = str(tmp_path / "plans-protected.pdf")
    got = _call("protect", path=src, out=out, open_password="open-123",
                owner_password="owner-456", allow_print=True,
                allow_copy=False, allow_edit=False)
    assert got["ok"], got
    assert got["pages"] == 6 and "AES-256" in got["checked"]
    r = PdfReader(out)
    assert r.is_encrypted
    assert r.decrypt("wrong") == 0
    assert r.decrypt("open-123") != 0            # user password
    assert len(r.pages) == 6 and "A-3" in " ".join(_words(r, 2))
    assert r.decrypt("owner-456") != 0
    # AES-256 (V5, R6) and the permissions asked for
    enc = r.trailer["/Encrypt"]
    assert enc["/V"] == 5 and enc["/R"] == 6
    p = int(enc["/P"])
    assert p & (1 << 2)                           # print
    assert not p & (1 << 4)                       # copy
    assert not p & (1 << 3)                       # modify
    if pikepdf:
        with pytest.raises(pikepdf.PasswordError):
            pikepdf.open(out)
        with pikepdf.open(out, password="open-123") as q:
            assert len(q.pages) == 6
            a = q.allow
            assert a.print_highres and not a.extract and not a.modify_other
            assert q.encryption.R == 6


def test_protect_with_only_a_permissions_password_opens_without_one(tmp_path):
    src = _pdf(tmp_path / "plans.pdf", pages=3)
    out = str(tmp_path / "limits.pdf")
    got = _call("protect", path=src, out=out, owner_password="owner-only",
                allow_print=False, allow_copy=True, allow_edit=False)
    assert got["ok"], got
    r = PdfReader(out)
    assert r.is_encrypted and r.decrypt("") != 0
    p = int(r.trailer["/Encrypt"]["/P"])
    assert not p & (1 << 2) and p & (1 << 4)
    if pikepdf:
        with pikepdf.open(out) as q:
            assert not q.allow.print_highres and q.allow.extract


def test_protect_asks_for_a_password(tmp_path):
    src = _pdf(tmp_path / "plans.pdf", pages=1)
    got = _call("protect", path=src, out=str(tmp_path / "x.pdf"))
    assert not got["ok"] and "at least one password" in got["error"]
    assert not os.path.exists(tmp_path / "x.pdf")


def test_someone_elses_protection_is_not_changed_without_its_password(tmp_path):
    """An owner-password PDF (prints only, AES-128, as the Dec 8 spec
    book): Protect and Remove Security both need its permissions
    password, and nothing is written without it."""
    src = _pdf(tmp_path / "theirs.pdf", pages=2, encrypt=dict(
        encryption=fitz.PDF_ENCRYPT_AES_128, owner_pw="their-owner",
        permissions=fitz.PDF_PERM_PRINT))
    for fn, extra in (("protect", {"open_password": "mine"}),
                      ("unprotect", {})):
        out = str(tmp_path / f"{fn}.pdf")
        got = _call(fn, path=src, out=out, password="guess", **extra)
        assert not got["ok"] and "permissions password" in got["error"], fn
        assert not os.path.exists(out), fn
    info = _call("security_info", path=src)
    assert info["encrypted"] and info["rights"] == "user"
    assert info["allowed"]["print"] and not info["allowed"]["edit"]
    # with it: unlocked, and pypdf agrees there's no encryption left
    out = str(tmp_path / "unlocked.pdf")
    got = _call("unprotect", path=src, out=out, password="their-owner")
    assert got["ok"], got
    r = PdfReader(out)
    assert not r.is_encrypted and len(r.pages) == 2


def test_the_open_password_alone_does_not_remove_a_permissions_password(tmp_path):
    src = _pdf(tmp_path / "two.pdf", pages=2, encrypt=dict(
        encryption=fitz.PDF_ENCRYPT_AES_256, user_pw="u-pass",
        owner_pw="o-pass", permissions=fitz.PDF_PERM_PRINT))
    info = _call("security_info", path=src)
    assert info["needs_password"] and "pages" not in info
    assert _call("security_info", path=src, password="u-pass")["rights"] == "user"
    got = _call("unprotect", path=src, out=str(tmp_path / "o.pdf"),
                password="u-pass")
    assert not got["ok"] and "permissions password" in got["error"]
    got = _call("unprotect", path=src, out=str(tmp_path / "o.pdf"),
                password="o-pass")
    assert got["ok"] and not PdfReader(str(tmp_path / "o.pdf")).is_encrypted


def test_a_protected_copy_that_does_not_check_out_is_not_kept(tmp_path, monkeypatch):
    """The check is real: a save that quietly skipped the encryption is
    caught and the file removed."""
    from app import acrobat

    def plain(doc, path, **kw):
        doc.save(path)
    monkeypatch.setattr(acrobat, "save_protected", plain)
    src = _pdf(tmp_path / "plans.pdf", pages=1)
    out = str(tmp_path / "p.pdf")
    got = _call("protect", path=src, out=out, open_password="x")
    assert not got["ok"] and "didn't check out" in got["error"]
    assert not os.path.exists(out)


# ---- split and extract -------------------------------------------------

def test_split_every_n_pages_each_part_has_its_pages(tmp_path):
    src = _pdf(tmp_path / "set.pdf", pages=7)
    got = _call("split_parts", path=src, out_dir=str(tmp_path / "parts"),
                every=3, base="set", zip_path=str(tmp_path / "parts.zip"))
    assert got["ok"], got
    assert [(p["first"], p["last"]) for p in got["parts"]] == [(1, 3), (4, 6), (7, 7)]
    for part in got["parts"]:
        r = PdfReader(part["path"])
        assert len(r.pages) == part["pages"]
        for k in range(len(r.pages)):
            assert f"A-{part['first'] + k}" in _words(r, k)
    import zipfile
    names = zipfile.ZipFile(tmp_path / "parts.zip").namelist()
    assert names == [p["name"] for p in got["parts"]]
    assert names[0] == "set - 01 pages 1-3.pdf"


def test_split_at_bookmarks(tmp_path):
    src = _pdf(tmp_path / "set.pdf", pages=6,
               toc=[[1, "Architectural", 2], [2, "A-2 detail", 3],
                    [1, "Structural", 5]])
    info = _call("security_info", path=src)
    assert [b["title"] for b in info["bookmarks"]] == ["Architectural", "Structural"]
    got = _call("split_parts", path=src, out_dir=str(tmp_path / "parts"),
                by_bookmarks=True, base="set")
    assert got["ok"], got
    assert [(p["first"], p["last"]) for p in got["parts"]] == [(1, 1), (2, 4), (5, 6)]
    assert got["parts"][1]["name"] == "set - 02 Architectural.pdf"
    r = PdfReader(got["parts"][2]["path"])
    assert len(r.pages) == 2 and "A-5" in _words(r, 0)


def test_split_by_typed_ranges_and_bad_ranges(tmp_path):
    src = _pdf(tmp_path / "set.pdf", pages=10)
    got = _call("split_parts", path=src, out_dir=str(tmp_path / "parts"),
                ranges="1-3, 4-9 10", base="set")
    assert got["ok"], got
    assert [(p["first"], p["last"]) for p in got["parts"]] == [(1, 3), (4, 9), (10, 10)]
    assert got["parts"][2]["name"] == "set - 03 page 10.pdf"
    for bad, says in (("9-4", "first page comes first"), ("0-2", "pages 1 to 10"),
                      ("12", "pages 1 to 10"), ("a-b", "isn't a page"), ("", "Type the pages")):
        got = _call("split_parts", path=src, out_dir=str(tmp_path / "p2"),
                    ranges=bad, base="set")
        assert not got["ok"] and says in got["error"], bad


def test_extract_pages_into_one_file(tmp_path):
    src = _pdf(tmp_path / "set.pdf", pages=8)
    out = str(tmp_path / "picked.pdf")
    got = _call("extract_part", path=src, out=out, pages="2, 5-6, 2")
    assert got["ok"], got
    assert got["pages"] == [2, 5, 6]
    r = PdfReader(out)
    assert [_words(r, k)[1] for k in range(3)] == ["A-2", "A-5", "A-6"]


def test_extract_the_pages_ticked_in_pages_as_shown(tmp_path):
    """Extract in the Pages window (Dec 9): the ticked pages, in the order
    shown there and turned as shown there; the source isn't changed."""
    src = _pdf(tmp_path / "set.pdf", pages=8)
    before = open(src, "rb").read()
    out = str(tmp_path / "ticked.pdf")
    got = _call("extract_picked", path=src, out=out, picks=[
        {"page": 6, "rotate": 90}, {"page": 2, "rotate": 0},
        {"page": 3, "rotate": 270}, {"page": 6, "rotate": 0}])
    assert got["ok"], got
    assert got["pages"] == [6, 2, 3] and got["rotations"] == [90, 0, 270]
    r = PdfReader(out)
    assert [_words(r, k)[1] for k in range(3)] == ["A-6", "A-2", "A-3"]
    assert [r.pages[k].rotation for k in range(3)] == [90, 0, 270]
    assert open(src, "rb").read() == before
    for bad, why in (([], "Tick the pages"), ([{"page": 9}], "pages 1 to 8"),
                     ([{"page": 1, "rotate": 45}], "quarter turn")):
        got = _call("extract_picked", path=src, out=str(tmp_path / "no.pdf"),
                    picks=bad)
        assert not got["ok"] and why in got["error"], got
        assert not os.path.exists(tmp_path / "no.pdf")


def test_a_protected_pdf_is_not_split_into_unprotected_parts(tmp_path):
    src = _pdf(tmp_path / "theirs.pdf", pages=4, encrypt=dict(
        encryption=fitz.PDF_ENCRYPT_AES_128, owner_pw="their-owner",
        permissions=fitz.PDF_PERM_PRINT))
    got = _call("split_parts", path=src, out_dir=str(tmp_path / "parts"),
                every=1, base="x")
    assert not got["ok"] and "Remove Security first" in got["error"]
    assert not os.listdir(tmp_path / "parts") if os.path.isdir(tmp_path / "parts") else True
    got = _call("extract_part", path=src, out=str(tmp_path / "e.pdf"), pages="1")
    assert not got["ok"] and "Remove Security first" in got["error"]
    got = _call("extract_picked", path=src, out=str(tmp_path / "e.pdf"),
                picks=[{"page": 1}])
    assert not got["ok"] and "Remove Security first" in got["error"]


def test_parse_pages():
    assert webapi_protect.parse_pages("1-3,5 8-", 10) == [(0, 2), (4, 4), (7, 9)]
    assert webapi_protect.parse_pages("-2", 10) == [(0, 1)]
    assert webapi_protect.parse_pages("4–6", 10) == [(3, 5)]


# ---- a PDF its owner locked against changes: the editor's marked-up copy ----

def test_an_owner_locked_pdf_is_unlocked_for_the_marked_up_copy(tmp_path):
    """It opens without a password but can't be changed: the web editor
    writes its edits into an unlocked copy made from this (after the page
    asks). The locked file itself is left as it was."""
    src = _pdf(tmp_path / "theirs.pdf", pages=3, encrypt=dict(
        encryption=fitz.PDF_ENCRYPT_AES_128, owner_pw="their-owner",
        permissions=fitz.PDF_PERM_PRINT))
    before = open(src, "rb").read()
    out = str(tmp_path / "copy.pdf")
    got = _call("unlock_marked_copy", path=src, out=out)
    assert got["ok"], got
    assert got["pages"] == 3 and got["allowed"]["print"] and \
        not got["allowed"]["edit"]
    r = PdfReader(out)
    assert not r.is_encrypted and len(r.pages) == 3
    assert open(src, "rb").read() == before


def test_a_pdf_that_needs_a_password_is_never_unlocked_that_way(tmp_path):
    src = _pdf(tmp_path / "secret.pdf", pages=2, encrypt=dict(
        encryption=fitz.PDF_ENCRYPT_AES_256, user_pw="u-pass",
        owner_pw="o-pass", permissions=fitz.PDF_PERM_PRINT))
    out = str(tmp_path / "copy.pdf")
    got = _call("unlock_marked_copy", path=src, out=out)
    assert not got["ok"] and "needs a password" in got["error"]
    assert not os.path.exists(out)
    plain = _pdf(tmp_path / "plain.pdf", pages=1)
    got = _call("unlock_marked_copy", path=plain, out=out)
    assert not got["ok"] and "isn't protected" in got["error"]
    assert not os.path.exists(out)


def test_the_web_editor_asks_before_it_saves_an_unlocked_copy():
    """web-edit.js: the unlocked copy is made only after the yes/no, and
    every place that writes into the PDF goes through it."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    read = lambda n: open(os.path.join(root, "web_app", n),
                          encoding="utf-8").read()
    edit = read("web-edit.js")
    fn = edit[edit.index("async function unlocked("):
              edit.index("QSEdit.unlocked = unlocked")]
    assert fn.index("askUnlock(") < fn.index('"unlock_marked_copy"')
    assert "Nothing was saved" in fn
    assert edit.count("await unlocked(") == 2        # edits, page changes
    assert "QSEdit.unlocked(base, \"takeoff\")" in read("web-jobs.js")
    assert "QSEdit.unlocked(bytes, \"markups\")" in read("web-review.js")
