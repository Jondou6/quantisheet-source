"""Bookmark editing (Dec 7: everything a full PDF editor does with
bookmarks, kept simple). No Qt here: the Bookmarks panel (docks.py) and
the web version (webapi_pdf.py) share it.

The outline is handled as PyMuPDF's table of contents: a list of
[level, title, page (1-based), destination?]. Each function takes that
list and returns a new one (or changes a copy), so the panel saves it
with save(doc, toc) as one undoable step. A bookmark's "branch" is the
bookmark and everything nested under it; moving one moves its branch.
"""
import copy
import re

import fitz


def load(doc):
    """The outline with destinations (so a bookmark that lands on a spot
    of a page, not just the page, keeps landing there)."""
    toc = doc.get_toc(simple=False)
    out = []
    for e in toc:
        lvl, title, page = int(e[0]), str(e[1]), int(e[2])
        dest = e[3] if len(e) > 3 and isinstance(e[3], dict) else None
        out.append([lvl, title, page] + ([_clean_dest(dest)] if dest else []))
    return out


def _clean_dest(dest):
    """Only what set_toc needs to write the destination again."""
    d = {}
    for k in ("kind", "to", "zoom", "page", "uri", "file", "collapse",
              "color", "bold", "italic"):
        if k in dest and dest[k] is not None:
            d[k] = dest[k]
    d.pop("xref", None)
    return d


def fix_levels(toc):
    """Levels a PDF can hold: the first is 1 and none jumps more than one
    deeper than the one before."""
    out, prev = [], 0
    for e in toc:
        e = list(e)
        e[0] = max(1, min(int(e[0]), prev + 1))
        prev = e[0]
        out.append(e)
    return out


def save(doc, toc):
    """Write the outline into the PDF. Pages past the end are clamped
    (a PDF can't hold a bookmark to a page it doesn't have)."""
    n = doc.page_count
    rows = []
    for e in fix_levels(toc):
        e = list(e)
        e[2] = max(1, min(int(e[2]), n)) if n else 1
        if len(e) > 3 and isinstance(e[3], dict):
            d = dict(e[3])
            if "page" in d:
                d["page"] = e[2] - 1
            e[3] = d
        rows.append(e)
    doc.set_toc(rows)


def branch_end(toc, i):
    """Index just past bookmark i's branch."""
    lvl = toc[i][0]
    j = i + 1
    while j < len(toc) and toc[j][0] > lvl:
        j += 1
    return j


def _prev_sibling(toc, i):
    lvl = toc[i][0]
    j = i - 1
    while j >= 0 and toc[j][0] > lvl:
        j -= 1
    return j if j >= 0 and toc[j][0] == lvl else None


def _next_sibling(toc, i):
    j = branch_end(toc, i)
    return j if j < len(toc) and toc[j][0] == toc[i][0] else None


def move_up(toc, i):
    """Swap bookmark i's branch with the one above it at the same level.
    Returns (new toc, new index of the bookmark)."""
    toc = copy.deepcopy(toc)
    p = _prev_sibling(toc, i)
    if p is None:
        return toc, i
    end = branch_end(toc, i)
    mine = toc[i:end]
    del toc[i:end]
    toc[p:p] = mine
    return toc, p


def move_down(toc, i):
    toc = copy.deepcopy(toc)
    nx = _next_sibling(toc, i)
    if nx is None:
        return toc, i
    end = branch_end(toc, i)
    nend = branch_end(toc, nx)
    theirs = toc[nx:nend]
    del toc[nx:nend]
    toc[i:i] = theirs
    return toc, i + len(theirs)


def indent(toc, i):
    """Nest bookmark i (and its branch) under the bookmark above it."""
    toc = copy.deepcopy(toc)
    if _prev_sibling(toc, i) is None:
        return toc, i
    for k in range(i, branch_end(toc, i)):
        toc[k][0] += 1
    return toc, i


def outdent(toc, i):
    """Bring bookmark i out one level: it becomes the next bookmark after
    its parent's branch, keeping its own branch."""
    toc = copy.deepcopy(toc)
    if toc[i][0] <= 1:
        return toc, i
    parent = i - 1
    while parent >= 0 and toc[parent][0] >= toc[i][0]:
        parent -= 1
    end = branch_end(toc, i)
    mine = toc[i:end]
    for e in mine:
        e[0] -= 1
    del toc[i:end]
    pend = branch_end(toc, parent) if parent >= 0 else len(toc)
    toc[pend:pend] = mine
    return toc, pend


def add(toc, title, page, after=None, child=False):
    """A new bookmark to `page` (1-based): after bookmark `after`'s
    branch (or at the end), nested under it when `child`."""
    toc = copy.deepcopy(toc)
    title = re.sub(r"\s+", " ", str(title or "")).strip() or f"Page {page}"
    if after is None or not 0 <= after < len(toc):
        lvl = 1
        at = len(toc)
        # a top-level bookmark goes in page order, as people expect
        for k, e in enumerate(toc):
            if e[0] == 1 and e[2] > page:
                at = k
                break
        toc.insert(at, [lvl, title, int(page)])
        return toc, at
    lvl = toc[after][0] + (1 if child else 0)
    at = after + 1 if child else branch_end(toc, after)
    toc.insert(at, [lvl, title, int(page)])
    return toc, at


def rename(toc, i, title):
    toc = copy.deepcopy(toc)
    t = re.sub(r"\s+", " ", str(title or "")).strip()
    if t:
        toc[i][1] = t
    return toc


def set_page(toc, i, page, y=None):
    """Point bookmark i at `page` (1-based), at height `y` on it when
    given (the spot showing at the top of the screen)."""
    toc = copy.deepcopy(toc)
    e = toc[i][:3]
    e[2] = int(page)
    if y is not None:
        e.append({"kind": fitz.LINK_GOTO, "page": int(page) - 1,
                  "to": fitz.Point(0, float(y)), "zoom": 0})
    toc[i] = e
    return toc


def remove(toc, i):
    toc = copy.deepcopy(toc)
    del toc[i:branch_end(toc, i)]
    return fix_levels(toc)


def sort_by_page(toc):
    """Each level in page order (children stay under their bookmark)."""
    def build(start, end, lvl):
        groups, k = [], start
        while k < end:
            e = branch_end(toc, k)
            groups.append((toc[k][2], k, e))
            k = e
        groups.sort(key=lambda g: (g[0], g[1]))
        out = []
        for _p, s, e in groups:
            out.append(copy.deepcopy(toc[s]))
            out.extend(build(s + 1, e, lvl + 1))
        return out
    toc = fix_levels(toc)
    return build(0, len(toc), 1)


def every_n(page_count, n=1, label="Page {n}", start=1):
    """Top-level bookmarks to every n-th page ("Page 1", "Page 4"...).
    `label` may use {n} for the page number."""
    n = max(1, int(n))
    out = []
    for p in range(max(1, int(start)), page_count + 1, n):
        out.append([1, str(label).replace("{n}", str(p)), p])
    return out


def to_text(toc):
    """One line per bookmark: a tab per level, the title, a tab, the
    page. Opens in Notepad or Excel; from_text reads it back."""
    return "".join("\t" * (e[0] - 1) + e[1].replace("\t", " ") +
                   "\t" + str(e[2]) + "\n" for e in toc)


def from_text(text, page_count=None):
    """Bookmarks from a text file: one per line, indented with tabs (or
    every 2-4 spaces) to nest, the page number last ("Floor Plans 12",
    "Floor Plans ..... 12" or "Floor Plans<tab>12"). Lines without a page
    number go to the page of the line before. Returns (toc, problems)."""
    toc, problems, last_page = [], [], 1
    lines = str(text or "").splitlines()
    # the indent step is the smallest run of leading spaces in the file
    steps = [len(re.match(r"^ *", ln).group(0)) for ln in lines
             if ln.strip() and ln.startswith(" ")]
    unit = max(1, min(steps)) if steps else 4
    for no, raw in enumerate(lines, 1):
        if not raw.strip():
            continue
        lead = re.match(r"^[\t ]*", raw).group(0)
        tabs = lead.count("\t")
        spaces = len(lead.replace("\t", ""))
        lvl = 1 + tabs + spaces // unit
        body = raw.strip()
        m = re.match(r"^(.*?)[\s.…]*?(?:\t|\s{1,}|\.{2,}\s*)(\d{1,5})$",
                     body)
        if m and m.group(1).strip():
            title, page = m.group(1).strip(" .\t"), int(m.group(2))
        else:
            title, page = body, last_page
            problems.append(f"Line {no}: no page number - used page "
                            f"{last_page}.")
        if page_count and not 1 <= page <= page_count:
            problems.append(f"Line {no}: page {page} isn't in this PDF "
                            f"(it has {page_count}).")
            page = max(1, min(page, page_count))
        last_page = page
        toc.append([lvl, title, page])
    return fix_levels(toc), problems


def to_html(toc, title="Bookmarks"):
    """A plain web page of the outline (nested lists)."""
    import html
    out = [f"<!DOCTYPE html><meta charset='utf-8'><title>{html.escape(title)}"
           f"</title><h1>{html.escape(title)}</h1>"]
    depth = 0
    for e in fix_levels(toc):
        while depth < e[0]:
            out.append("<ul>")
            depth += 1
        while depth > e[0]:
            out.append("</ul>")
            depth -= 1
        out.append(f"<li>{html.escape(e[1])} <small>(page {e[2]})</small>"
                   "</li>")
    out.append("</ul>" * depth)
    return "\n".join(out)


def from_highlights(doc, level=1):
    """A bookmark for every highlighted passage, titled with the words
    highlighted, landing on the spot. In page order."""
    out = []
    for pno in range(doc.page_count):
        page = doc[pno]
        for a in page.annots(types=[fitz.PDF_ANNOT_HIGHLIGHT]):
            # the words whose middle is under the highlight
            r = a.rect
            got = [w[4] for w in page.get_text("words")
                   if r.contains(fitz.Point((w[0] + w[2]) / 2,
                                            (w[1] + w[3]) / 2))]
            words = re.sub(r"\s+", " ", " ".join(got) or
                           a.info.get("content") or "").strip()
            if not words:
                continue
            y = a.rect.y0
            out.append([level, words[:120], pno + 1,
                        {"kind": fitz.LINK_GOTO, "page": pno,
                         "to": fitz.Point(0, y), "zoom": 0}])
    return out


def find_replace(toc, find, replace, match_case=False):
    """Change words in every title. Returns (toc, how many titles)."""
    toc = copy.deepcopy(toc)
    if not find:
        return toc, 0
    flags = 0 if match_case else re.I
    n = 0
    for e in toc:
        new = re.sub(re.escape(find), lambda _m: replace, e[1], flags=flags)
        if new != e[1]:
            e[1] = new.strip() or e[1]
            n += 1
    return toc, n


def change_case(toc, how):
    """"upper", "lower", "title" (Each Word) or "sentence"."""
    toc = copy.deepcopy(toc)
    for e in toc:
        t = e[1]
        if how == "upper":
            t = t.upper()
        elif how == "lower":
            t = t.lower()
        elif how == "title":
            t = re.sub(r"[A-Za-z][A-Za-z']*",
                       lambda m: m.group(0)[0].upper() + m.group(0)[1:].lower(),
                       t)
        elif how == "sentence":
            t = t[:1].upper() + t[1:].lower()
        e[1] = t
    return toc


def add_text(toc, before="", after=""):
    """Put words in front of / after every title ("A-" + "101")."""
    toc = copy.deepcopy(toc)
    for e in toc:
        e[1] = f"{before}{e[1]}{after}"
    return toc


def merge_duplicates(toc):
    """Bookmarks side by side with the same title and page become one;
    their branches are joined. Returns (toc, how many removed)."""
    toc = fix_levels(copy.deepcopy(toc))
    removed = 0
    i = 0
    while i < len(toc):
        nx = _next_sibling(toc, i)
        while nx is not None and toc[nx][1].strip().lower() == \
                toc[i][1].strip().lower() and toc[nx][2] == toc[i][2]:
            del toc[nx]                  # its children now follow ours
            removed += 1
            # the removed one's children sit after our branch: they are
            # one level deeper than us already, so they join our branch
            nx = _next_sibling(toc, i)
        i += 1
    return toc, removed


def problems(doc, toc=None):
    """Bookmarks that go nowhere useful: [(index, why)]."""
    toc = load(doc) if toc is None else toc
    bad = []
    for i, e in enumerate(toc):
        if not 1 <= e[2] <= doc.page_count:
            bad.append((i, f"goes to page {e[2]}, which isn't in the PDF"))
        elif not e[1].strip():
            bad.append((i, "has no title"))
    return bad
