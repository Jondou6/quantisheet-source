"""The drawing process (Stage 4, Oct 19).

MuPDF keeps Python's lock while it draws, so a drawing thread still froze
the window (0.85 s gaps on the plant set). This runs in its own process:
it opens the same file from disk and draws the sheet itself - no markups;
the window adds those from the open document, so they are always current.

Imports nothing but fitz and the standard library, so the process starts
quickly. Talks over a multiprocessing Pipe:

  -> ("render", rid, path, page, zoom, clip, thin, sig)
       clip: None for the whole page, or (x0, y0, x1, y1) in page points
  <- ("img", rid, sig, x, y, w, h, stride, bytes)   sig: of the page on disk
  <- ("err", rid, message)
  -> ("segments", rid, path, page, sig)       lines of the drawing, for snap
  <- ("segs", rid, sig, count, bytes)         array('d'): x0 y0 x1 y1 ...
  -> ("count", rid, path)                     page count of a file
  <- ("count", rid, "12" | "?")
  -> ("release", rid, path)                   close the file (tab closed,
  <- ("released", rid, "n")                   Copy Back about to replace it)
  -> ("open", rid, path)                      open the file ahead of use
  <- ("opened", rid, "n pages" | "")          (a pool helper, Dec 5)
  -> ("search", rid, path, pages, term, case, sig_by_page)
  <- ("found", rid, [(page, (x0, y0, x1, y1), text around it), ...],
      {page: label},
      [pages whose sig differed])
  -> ("labels", rid, path, pages)             sheet number - title
  <- ("labels", rid, {(page xref, contents xrefs): label})
  -> ("thumb", rid, page, zoom, sig, path)    a small picture of a sheet,
  <- ("img", rid, sig, x, y, w, h, stride, bytes)   no display list kept
  -> ("stop",)
"""
import os
from collections import OrderedDict, deque
from .dmoney import c2 as _c2


def page_sig(doc, pno):
    """What the sheet's drawing is made of. The window compares this with
    its own document: unsaved changes to the drawing (not markups) make
    them differ, and then it draws the page itself."""
    pg = doc[pno]
    parts = []
    for x in pg.get_contents():
        parts.append((x, len(doc.xref_stream_raw(x) or b"")))
    r = pg.rect
    return (pg.xref, pg.rotation, _c2(r.width), _c2(r.height),
            tuple(parts))


def _search_flags():
    import fitz
    return fitz.TEXT_PRESERVE_LIGATURES | fitz.TEXT_PRESERVE_WHITESPACE \
        | fitz.TEXT_DEHYPHENATE          # what the Find bar has always used


def _squash(t):
    """Text for the may-it-be-here check: no spaces, line breaks or
    hyphens, any case - so it can only say yes more often than
    search_for, never less."""
    return "".join(t.casefold().translate(_NO_HYPHENS).split())


_NO_HYPHENS = {ord(c): None for c in "-\u00ad\u2010\u2011"}


def page_label(pg, texts, key, tp=None):
    """'A-101 - FLOOR PLAN' for the page, kept per file version."""
    got = texts.get(key)
    if got is not None and got.get("label") is not None:
        return got["label"]
    try:
        from app import sheets
        number, title = sheets.sheet_info(sheets.page_words(pg, tp),
                                          pg.rect.width, pg.rect.height)
        lab = " - ".join(x for x in (number, title) if x)
    except Exception:                                     # noqa: BLE001
        lab = ""
    texts.setdefault(key, {})["label"] = lab
    return lab


def _words_in(words, box):
    """Words [(x0, y0, x1, y1, text, ...)] touching `box`, left to right,
    as one string."""
    x0, y0, x1, y1 = box
    got = [w for w in words if w[0] < x1 and w[2] > x0 and
           w[1] < y1 and w[3] > y0]
    got.sort(key=lambda w: (round(w[1]), w[0]))
    return " ".join(w[4] for w in got)


def snippet(pg, r, tp=None, room=110, words=None):
    """A line of text around a hit, for the results list (from the words:
    get_textbox walks every character in Python, 10 ms a call)."""
    try:
        if words is None:
            words = pg.get_text("words", textpage=tp)
        mid = (r.y0 + r.y1) / 2
        t = _words_in(words, (r.x0 - room, mid - 0.5, r.x1 + room,
                              mid + 0.5))
    except Exception:                                     # noqa: BLE001
        t = ""
    return t[:90]


def search_pages(doc, pages, term, case, sigs, texts, fkey):
    """Find `term` on `pages` (the Find bar's search, Dec 5: spread over
    the drawing processes). Each sheet's text is read once per file
    version and kept (squashed), so the next word skips every sheet that
    can't have it. Returns (hits, labels of sheets with hits, sheets whose
    drawing differs from the window's sig - the window searches those)."""
    flags = _search_flags()
    want = _squash(term)
    hits, labels, stale = [], {}, []
    for pno in pages:
        pg = doc[pno]
        if sigs and sigs.get(pno) is not None and \
                tuple(sigs[pno]) != page_sig(doc, pno):
            stale.append(pno)
            continue
        key = (fkey[0], fkey[1], pno)
        got = texts.get(key)
        tp = None
        if got is not None and got.get("text") is not None:
            if want and want not in got["text"]:
                continue
        else:
            tp = pg.get_textpage(flags=flags)
            got = texts.setdefault(key, {})
            got["text"] = _squash(tp.extractText())
            if want and want not in got["text"]:
                continue
            # 50 kB of squashed text a sheet at most is kept
            if len(got["text"]) > 50000:
                got["text"] = None
        if tp is None:
            tp = pg.get_textpage(flags=flags)
        if case and " ".join(term.split()) not in \
                " ".join(tp.extractText().split()):
            continue                     # not with these capitals
        found = []
        rects = pg.search_for(term, textpage=tp, flags=flags)
        words = pg.get_text("words", textpage=tp) if rects else []
        for r in rects:
            if case and term not in _words_in(
                    words, (r.x0 - 1, r.y0 - 1, r.x1 + 1, r.y1 + 1)) and \
                    term not in pg.get_textbox(r + (-1, -1, 1, 1),
                                               textpage=tp):
                continue
            found.append((pno, (r.x0, r.y0, r.x1, r.y1),
                          snippet(pg, r, tp, words=words)))
        if found:
            hits.extend(found)
            labels[pno] = page_label(pg, texts, key, tp)
    return hits, labels, stale


def _serve(conn):                                   # runs in the child
    import fitz
    docs = OrderedDict()          # path -> (doc, (mtime_ns, size))
    lists = OrderedDict()         # (path, stamp, page) -> display list

    def open_doc(path):
        st = os.stat(path)
        stamp = (st.st_mtime_ns, st.st_size)
        hit = docs.get(path)
        if hit is not None and hit[1] == stamp:
            docs.move_to_end(path)
            return hit[0], stamp
        if hit is not None:                    # saved since: open it again
            hit[0].close()
            for k in [k for k in lists if k[0] == path]:
                del lists[k]
            for k in [k for k in texts if k[0] == path]:
                del texts[k]
        doc = fitz.open(path)
        docs[path] = (doc, stamp)
        while len(docs) > 4:
            gone, (old, _) = docs.popitem(last=False)
            old.close()
            # its display lists go with it (Dec 11 audit: they were left
            # behind, holding a closed document's pages)
            for k in [k for k in lists if k[0] == gone]:
                del lists[k]
            for k in [k for k in texts if k[0] == gone]:
                del texts[k]
        return doc, stamp

    inbox = deque()
    # ids cancelled before they were served, oldest first. Past 5000 the
    # oldest go (Dec 11 audit: it used to clear them all, so a render
    # cancelled just then ran anyway)
    cancelled = OrderedDict()
    texts = {}            # (path, stamp, page) -> {"text":, "label":}

    def cancel(ids):
        for i in ids:
            cancelled[i] = None
            cancelled.move_to_end(i)
        while len(cancelled) > 5000:
            cancelled.popitem(last=False)

    def drain():
        """Read what has already arrived, so a cancel that came in behind
        a render is seen before that render starts."""
        while conn.poll():
            m = conn.recv()
            if m and m[0] == "cancel":
                cancel(m[1])
            else:
                inbox.append(m)

    while True:
        try:
            drain()
            msg = inbox.popleft() if inbox else conn.recv()
        except (EOFError, OSError):
            return
        if msg and msg[0] == "cancel":
            cancel(msg[1])
            continue
        if msg and len(msg) > 1 and msg[1] in cancelled:
            cancelled.pop(msg[1], None)        # nobody wants it: skip it
            continue
        if not msg or msg[0] == "stop":
            return
        if msg[0] == "release":
            # let go of the file: Windows won't replace a file another
            # process has open (Chief's re-test, Nov 7: Copy Back got
            # "Access denied" with nothing else holding the original)
            _, rid, path = msg
            want = os.path.normcase(os.path.abspath(path))
            n = 0
            for p in [p for p in docs
                      if os.path.normcase(os.path.abspath(p)) == want]:
                try:
                    docs.pop(p)[0].close()
                except Exception:                       # noqa: BLE001
                    pass
                n += 1
                for k in [k for k in lists if k[0] == p]:
                    del lists[k]
                for k in [k for k in texts if k[0] == p]:
                    del texts[k]
            try:
                conn.send(("released", rid, str(n)))
            except Exception:                           # noqa: BLE001
                return
            continue
        if msg[0] == "open":
            _, rid, path = msg
            try:
                doc, _stamp = open_doc(path)
                n = str(doc.page_count)
            except Exception:                           # noqa: BLE001
                n = ""
            try:
                conn.send(("opened", rid, n))
            except Exception:                           # noqa: BLE001
                return
            continue
        if msg[0] == "search":
            _, rid, path, pages, term, case, sigs = msg
            try:
                doc, stamp = open_doc(path)
                hits, labels, stale = search_pages(
                    doc, pages, term, case, sigs, texts, (path, stamp))
                conn.send(("found", rid, hits, labels, stale))
            except Exception as e:                      # noqa: BLE001
                try:
                    conn.send(("err", rid, f"{type(e).__name__}: {e}"))
                except Exception:                       # noqa: BLE001
                    return
            continue
        if msg[0] == "labels":
            _, rid, path, pages = msg
            try:
                doc, stamp = open_doc(path)
                out = {}
                for i in pages:
                    pg = doc[i]
                    out[(pg.xref, tuple(pg.get_contents()))] = \
                        page_label(pg, texts, (path, stamp, i))
                conn.send(("labels", rid, out))
            except Exception as e:                      # noqa: BLE001
                try:
                    conn.send(("err", rid, f"{type(e).__name__}: {e}"))
                except Exception:                       # noqa: BLE001
                    return
            continue
        if msg[0] == "thumb":
            # the thumbnail panel (Dec 5): drawn straight from the page, so
            # the display lists kept for the sheet on screen stay
            _, rid, pno, zoom, want, path = msg
            try:
                doc, _stamp = open_doc(path)
                sig = page_sig(doc, pno)
                if want and tuple(want) != sig:       # () = the file's
                    conn.send(("img", rid, sig, 0, 0, 0, 0, 0, b""))
                    continue
                fitz.TOOLS.set_graphics_min_line_width(0.0)
                pix = doc[pno].get_pixmap(matrix=fitz.Matrix(zoom, zoom),
                                          alpha=False, annots=False)
                conn.send(("img", rid, sig, pix.x, pix.y, pix.width,
                           pix.height, pix.stride, bytes(pix.samples)))
            except Exception as e:                      # noqa: BLE001
                try:
                    conn.send(("err", rid, f"{type(e).__name__}: {e}"))
                except Exception:                       # noqa: BLE001
                    return
            continue
        if msg[0] == "count":
            _, rid, path = msg
            try:
                with fitz.open(path) as d:
                    n = str(d.page_count)
            except Exception:                           # noqa: BLE001
                n = "?"
            try:
                conn.send(("count", rid, n))
            except Exception:                           # noqa: BLE001
                return
            continue
        if msg[0] == "segments":
            _, rid, path, pno, want = msg
            try:
                from array import array
                from app import snap
                doc, stamp = open_doc(path)
                sig = page_sig(doc, pno)
                if want is not None and tuple(want) != sig:
                    conn.send(("segs", rid, sig, 0, b""))
                    continue
                flat = array("d")
                n = 0
                for a, b in snap.page_segments(doc[pno]):
                    flat.extend((a[0], a[1], b[0], b[1]))
                    n += 1
                conn.send(("segs", rid, sig, n, flat.tobytes()))
            except Exception as e:                      # noqa: BLE001
                try:
                    conn.send(("err", rid, f"{type(e).__name__}: {e}"))
                except Exception:                       # noqa: BLE001
                    return
            continue
        if msg[0] != "render":
            continue
        _, rid, path, pno, zoom, clip, thin, want = msg
        try:
            doc, stamp = open_doc(path)
            sig = page_sig(doc, pno)
            if want is not None and tuple(want) != sig:
                conn.send(("img", rid, sig, 0, 0, 0, 0, 0, b""))
                continue
            key = (path, stamp, pno)
            dl = lists.get(key)
            if dl is None:
                dl = doc[pno].get_displaylist(annots=False)
                lists[key] = dl
                while len(lists) > 6:
                    lists.popitem(last=False)
            else:
                lists.move_to_end(key)
            fitz.TOOLS.set_graphics_min_line_width(1.0 if thin else 0.0)
            kw = {"matrix": fitz.Matrix(zoom, zoom), "alpha": False}
            if clip is not None:
                kw["clip"] = fitz.Rect(clip)
            pix = dl.get_pixmap(**kw)
            conn.send(("img", rid, sig, pix.x, pix.y, pix.width, pix.height,
                       pix.stride, bytes(pix.samples)))
        except Exception as e:                          # noqa: BLE001
            try:
                conn.send(("err", rid, f"{type(e).__name__}: {e}"))
            except Exception:                           # noqa: BLE001
                return
