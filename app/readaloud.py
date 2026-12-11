"""Read Aloud (View > Read Aloud, Dec 10: Acrobat's Read Out Loud, Foxit
and PDF-XChange have it): the words of a page, cut into pieces a voice
can say one at a time, so reading can pause, stop and move on to the
next page. No Qt here; readaloud_ui.py does the speaking, and the web
version does the same with the browser's own voice.

    pieces(text)        -> ["A sentence.", "The next one.", ...]
    page_text(doc, n)   -> the page's words in reading order
    plan(doc, first, last) -> [(page, piece), ...]
"""
import re

MAX_PIECE = 280          # characters said in one go (a pause lands between)
_END = re.compile(r"(?<=[.!?:;])\s+")


def pieces(text):
    """The text as pieces short enough to say in one breath: sentences,
    and a long sentence cut at a comma or a space."""
    out = []
    for para in re.split(r"\n\s*\n", str(text or "")):
        para = " ".join(para.split())
        if not para:
            continue
        for s in _END.split(para):
            s = s.strip()
            while len(s) > MAX_PIECE:
                cut = s.rfind(", ", 0, MAX_PIECE)
                if cut < MAX_PIECE // 3:
                    cut = s.rfind(" ", 0, MAX_PIECE)
                if cut <= 0:
                    cut = MAX_PIECE - 1
                out.append(s[:cut + 1].strip())
                s = s[cut + 1:].strip()
            if s and re.search(r"\w", s):
                out.append(s)
    return out


def page_text(doc, pno):
    """The page's words, top to bottom and left to right in each block."""
    try:
        page = doc[pno]
        blocks = page.get_text("blocks", sort=True)
    except Exception:
        return ""
    return "\n\n".join(b[4].strip() for b in blocks
                       if len(b) > 6 and b[6] == 0 and b[4].strip())


def plan(doc, first, last=None):
    """[(page, piece)] for pages first..last (0-based, inclusive); a page
    with no words gives nothing."""
    last = first if last is None else last
    out = []
    for pno in range(max(0, first), min(doc.page_count - 1, last) + 1):
        out += [(pno, p) for p in pieces(page_text(doc, pno))]
    return out
