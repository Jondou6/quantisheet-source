"""Password protection and splitting for QuantiSheet on the web (Dec 8,
the Acrobat gap plan, item 2): the desktop's own Password Protect
(acrobat.save_protected: AES-256, an open password, a permissions
password, allow printing / copying / editing), Remove Security, Split
Document (every N pages, at each top-level bookmark, or by page ranges)
and Extract (acrobat2.split, page_ops.extract_pages), run in the browser
by web-protect.js through web-py.js. Same code as the desktop, nothing
uploaded.

Every file written here is opened again and checked before the page is
told it is done (protect: it needs the open password, the passwords
unlock it, the permissions are the ones asked for, the page count is
the same; split: each part has the pages it says). A file that fails
its check is deleted and the call fails: never a file that isn't what
the screen says.

Someone else's protection is not lifted: Remove Security, and changing
the protection of a file that is already protected, need the file's
permissions (owner) password. Splitting a protected file needs Remove
Security first, so a part is never quietly saved without a password the
original had.

The one exception (Dec 10, the owner's decision): a PDF that opens
without a password but whose owner restricted changes. The web editor
can't write edits into it, so the edits go into a new, unlocked
marked-up copy (unlock_marked_copy) after the page asks; the file
itself is never changed. A PDF that needs a password to open is never
saved unlocked this way.

    security_info {path, password?}       is it protected, how, what is
                                          allowed; its pages and top-level
                                          bookmarks
    protect      {path, out, open_password, owner_password, allow_print,
                  allow_copy, allow_edit, password?}
    unprotect    {path, out, password}
    unlock_marked_copy {path, out}         an owner-restricted PDF (no
                                          password to open), unlocked, for
                                          the editor's marked-up copy
    split_parts  {path, out_dir, every? | by_bookmarks? | ranges?, base,
                  zip_path?}                    one PDF per part (and a .zip)
    extract_part {path, out, pages}        the pages, in one PDF
    extract_picked {path, out, picks}      the pages ticked in Pages, in the
                                          order and turned as shown there:
                                          picks [{page, rotate}]
"""
import os
import re
import zipfile

import fitz

from . import acrobat, acrobat2, page_ops, safeio

# the permission bits (PDF 32000-1, table 22; PyMuPDF's names)
_PRINT = getattr(fitz, "PDF_PERM_PRINT", 1 << 2)
_MODIFY = getattr(fitz, "PDF_PERM_MODIFY", 1 << 3)
_COPY = getattr(fitz, "PDF_PERM_COPY", 1 << 4)
_ANNOTATE = getattr(fitz, "PDF_PERM_ANNOTATE", 1 << 5)
_ASSEMBLE = getattr(fitz, "PDF_PERM_ASSEMBLE", 1 << 10)

NEED_OWNER = ("This PDF is protected by its owner. Type its permissions "
              "password to change or remove the protection.")


def _open(path, password=""):
    """(doc, rights): rights is "none" (not protected), "owner" (the
    permissions password was typed, or the file has none), "user" (only
    the open password) or "locked" (it needs a password to open)."""
    doc = fitz.open(path)
    # (a file that needs a password shows no metadata until it is opened)
    if not doc.needs_pass and not safeio.is_encrypted(doc):
        return doc, "none"
    code = doc.authenticate(password) if password else 0
    if code & 4:
        return doc, "owner"
    if doc.needs_pass and not code:
        return doc, "locked"
    return doc, "user"


def _allowed(perm):
    perm = int(perm)                   # (/P is negative: the high bits)
    return {"print": bool(perm & _PRINT), "copy": bool(perm & _COPY),
            "edit": bool(perm & _MODIFY), "comment": bool(perm & _ANNOTATE),
            "assemble": bool(perm & _ASSEMBLE)}


def security_info(path, password=""):
    doc, rights = _open(path, password)
    try:
        enc = (doc.metadata or {}).get("encryption") or ""
        info = {"encrypted": rights != "none", "method": enc,
                "needs_password": rights == "locked",
                "rights": rights}
        if rights == "locked":
            return info
        info["allowed"] = _allowed(doc.permissions)
        info["pages"] = doc.page_count
        info["bookmarks"] = [{"title": t, "page": p}
                             for lvl, t, p, *_ in doc.get_toc()
                             if lvl == 1 and p >= 1]
        return info
    finally:
        doc.close()


def _check_protected(out, pages, open_password, owner_password,
                     allow_print, allow_copy, allow_edit):
    """The saved file, opened again: what the screen will say about it.
    Returns the list of things checked; raises (and deletes it) when one
    is wrong."""
    owner = owner_password or open_password
    bad = []
    d = fitz.open(out)
    try:
        if bool(d.needs_pass) != bool(open_password):
            bad.append("it opens without the password" if open_password
                       else "it asks for a password to open")
        if open_password and not d.authenticate(open_password):
            bad.append("the open password doesn't open it")
        enc = (d.metadata or {}).get("encryption") or ""
        if "AES" not in enc.upper() or "256" not in enc:
            bad.append(f"it isn't AES-256 encrypted ({enc or 'not encrypted'})")
        if not (d.authenticate(owner) & 4):
            bad.append("the permissions password doesn't unlock it")
        if d.page_count != pages:
            bad.append(f"it has {d.page_count} pages, not {pages}")
    finally:
        d.close()
    # the permissions anyone with the open password (or no password) gets
    d = fitz.open(out)
    try:
        if open_password:
            d.authenticate(open_password)
        got = _allowed(d.permissions) if open_password != owner or not \
            open_password else None
    finally:
        d.close()
    if got is not None:
        want = {"print": allow_print, "copy": allow_copy, "edit": allow_edit}
        for k, v in want.items():
            if got[k] != bool(v):
                bad.append(f"{k} is {'allowed' if got[k] else 'not allowed'}")
    if bad:
        try:
            os.remove(out)
        except OSError:
            pass
        raise ValueError("The protected copy didn't check out (" +
                         "; ".join(bad) + "), so it wasn't saved.")
    return ["AES-256", "needs the open password" if open_password
            else "opens without a password", "permissions password unlocks it",
            f"{pages} pages"]


def protect(path, out, open_password="", owner_password="", allow_print=True,
            allow_copy=True, allow_edit=False, password=""):
    open_password = str(open_password or "")
    owner_password = str(owner_password or "")
    if not open_password and not owner_password:
        raise ValueError("Enter at least one password.")
    doc, rights = _open(path, password)
    try:
        if rights not in ("none", "owner"):
            raise ValueError(NEED_OWNER)
        pages = doc.page_count
        acrobat.save_protected(doc, out, open_password=open_password,
                               owner_password=owner_password,
                               allow_print=bool(allow_print),
                               allow_copy=bool(allow_copy),
                               allow_edit=bool(allow_edit))
    finally:
        doc.close()
    checked = _check_protected(out, pages, open_password, owner_password,
                               allow_print, allow_copy, allow_edit)
    return {"out": out, "pages": pages, "checked": checked,
            "same_password": bool(open_password) and (
                not owner_password or owner_password == open_password)}


def unprotect(path, out, password=""):
    doc, rights = _open(path, password)
    try:
        if rights == "none":
            raise ValueError("This PDF isn't protected.")
        if rights != "owner":
            raise ValueError(NEED_OWNER)
        pages = doc.page_count
        acrobat.save_unprotected(doc, out)
    finally:
        doc.close()
    d = fitz.open(out)
    try:
        ok = not safeio.is_encrypted(d) and not d.needs_pass and \
            d.page_count == pages
    finally:
        d.close()
    if not ok:
        try:
            os.remove(out)
        except OSError:
            pass
        raise ValueError("The unlocked copy didn't check out, so it wasn't "
                         "saved.")
    return {"out": out, "pages": pages}


def unlock_marked_copy(path, out):
    """The bytes the web editor writes a marked-up copy from: `path`
    without its owner's restrictions. Only for a PDF anyone can open
    (no open password): one that needs a password is refused, so a
    confidential file is never saved without its password."""
    doc = fitz.open(path)
    try:
        if doc.needs_pass:
            raise ValueError(
                "This PDF needs a password to open, so a marked-up copy "
                "without the password isn't made. Use Password & Split > "
                "Remove Security with its permissions password first.")
        if not safeio.is_encrypted(doc):
            raise ValueError("This PDF isn't protected.")
        pages = doc.page_count
        allowed = _allowed(doc.permissions)
        acrobat.save_unprotected(doc, out)
    finally:
        doc.close()
    d = fitz.open(out)
    try:
        ok = not safeio.is_encrypted(d) and not d.needs_pass and \
            d.page_count == pages
    finally:
        d.close()
    if not ok:
        try:
            os.remove(out)
        except OSError:
            pass
        raise ValueError("The unlocked copy didn't check out, so it wasn't "
                         "saved.")
    return {"out": out, "pages": pages, "allowed": allowed}


def parse_pages(text, n):
    """'1-3, 5, 8-' (1-based, as typed) -> [(0, 2), (4, 4), (7, n-1)]."""
    out = []
    for part in re.split(r"[,;\s]+", str(text or "").strip()):
        if not part:
            continue
        m = re.fullmatch(r"(\d*)\s*[-–]\s*(\d*)|(\d+)", part)
        if not m:
            raise ValueError(f"'{part}' isn't a page or a range like 4-9.")
        if m.group(3):
            a = b = int(m.group(3))
        else:
            a = int(m.group(1) or 1)
            b = int(m.group(2) or n)
        if not (1 <= a <= n and 1 <= b <= n):
            raise ValueError(f"{part}: this PDF has pages 1 to {n}.")
        if b < a:
            raise ValueError(f"{part}: the first page comes first (e.g. "
                             f"{b}-{a}).")
        out.append((a - 1, b - 1))
    if not out:
        raise ValueError("Type the pages, e.g. 1-3, 4-9, 10.")
    return out


def _unprotected(path):
    doc, rights = _open(path)
    if rights != "none":
        doc.close()
        raise ValueError("This PDF is protected. Use Remove Security first "
                         "(it needs the permissions password), then split "
                         "the unlocked copy.")
    return doc


def _check_part(path, src, first, last):
    """The part has the pages it says: the same count, and each page's
    words are the source page's."""
    d = fitz.open(path)
    try:
        if d.page_count != last - first + 1:
            return False
        for k in range(d.page_count):
            if d[k].get_text("text").split() != \
                    src[first + k].get_text("text").split():
                return False
        return True
    finally:
        d.close()


def split_parts(path, out_dir, every=None, by_bookmarks=False, ranges=None,
                base="document", zip_path=None):
    doc = _unprotected(path)
    try:
        n = doc.page_count
        given = parse_pages(ranges, n) if ranges is not None else None
        for f in os.listdir(out_dir) if os.path.isdir(out_dir) else ():
            os.remove(os.path.join(out_dir, f))    # last time's parts
        paths = acrobat2.split(doc, out_dir, every=every,
                               by_bookmarks=bool(by_bookmarks),
                               base=base or "document", ranges=given)
        # the ranges again, as split made them, for the screen and the check
        if given is not None:
            spans = given
        elif by_bookmarks:
            marks = [p - 1 for lvl, t, p, *_ in doc.get_toc()
                     if lvl == 1 and p >= 1]
            if marks[0] > 0:
                marks.insert(0, 0)
            spans = [(s, (marks[i + 1] - 1 if i + 1 < len(marks) else n - 1))
                     for i, s in enumerate(marks)]
            spans = [s for s in spans if s[1] >= s[0]]
        else:
            k = max(1, int(every or 1))
            spans = [(s, min(n, s + k) - 1) for s in range(0, n, k)]
        if len(spans) != len(paths):
            raise ValueError("The parts didn't come out as planned; nothing "
                             "was saved.")
        parts = []
        for p, (a, b) in zip(paths, spans):
            if not _check_part(p, doc, a, b):
                raise ValueError(f"{os.path.basename(p)} didn't check out "
                                 "against the original; nothing was saved.")
            parts.append({"path": p, "name": os.path.basename(p),
                          "first": a + 1, "last": b + 1,
                          "pages": b - a + 1})
    finally:
        doc.close()
    got = {"parts": parts}
    if zip_path:
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_STORED) as z:
            for part in parts:
                z.write(part["path"], part["name"])
        got["zip"] = zip_path
    return got


def extract_part(path, out, pages):
    doc = _unprotected(path)
    try:
        n = doc.page_count
        want = []
        for a, b in parse_pages(pages, n):
            want.extend(range(a, b + 1))
        seen = list(dict.fromkeys(want))      # a page typed twice: once
        part = page_ops.extract_pages(doc, seen)
        try:
            part.save(out, garbage=safeio.gc_level(part), deflate=True)
        finally:
            part.close()
        d = fitz.open(out)
        try:
            ok = d.page_count == len(seen) and all(
                d[k].get_text("text").split() ==
                doc[i].get_text("text").split() for k, i in enumerate(seen))
        finally:
            d.close()
        if not ok:
            os.remove(out)
            raise ValueError("The extracted pages didn't check out against "
                             "the original; nothing was saved.")
        return {"out": out, "pages": [i + 1 for i in seen]}
    finally:
        doc.close()


def extract_picked(path, out, picks):
    """The pages ticked in the Pages window (Dec 9), as one PDF: in the
    order they are shown there and turned as they are shown there (`picks`
    [{page: 1-based, rotate: extra degrees}]). Checked as extract_part's:
    the count, each page's words, and each page's rotation."""
    doc = _unprotected(path)
    try:
        n = doc.page_count
        want = []
        for p in picks or ():
            page, rot = int(p.get("page") or 0), int(p.get("rotate") or 0)
            if not 1 <= page <= n:
                raise ValueError(f"Page {page}: this PDF has pages 1 to {n}.")
            if rot % 90:
                raise ValueError("A page turns a quarter turn at a time.")
            if page - 1 not in [i for i, _r in want]:
                want.append((page - 1, rot % 360))
        if not want:
            raise ValueError("Tick the pages to extract first.")
        part = page_ops.extract_pages(doc, [i for i, _r in want])
        try:
            turned = []
            for k, (i, rot) in enumerate(want):
                turned.append((doc[i].rotation + rot) % 360)
                if rot:
                    part[k].set_rotation(turned[k])
            part.save(out, garbage=safeio.gc_level(part), deflate=True)
        finally:
            part.close()
        d = fitz.open(out)
        try:
            ok = d.page_count == len(want) and all(
                d[k].get_text("text").split() ==
                doc[i].get_text("text").split() and
                d[k].rotation == turned[k]
                for k, (i, _r) in enumerate(want))
        finally:
            d.close()
        if not ok:
            os.remove(out)
            raise ValueError("The extracted pages didn't check out against "
                             "the original; nothing was saved.")
        return {"out": out, "pages": [i + 1 for i, _r in want],
                "rotations": turned}
    finally:
        doc.close()


CALLS = {"security_info": security_info, "protect": protect,
         "unprotect": unprotect, "unlock_marked_copy": unlock_marked_copy,
         "split_parts": split_parts,
         "extract_part": extract_part, "extract_picked": extract_picked}
