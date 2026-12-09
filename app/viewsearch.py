"""Search This PDF on the right-click menu (Dec 8).

Reading a spec book, Roger wanted a search one right-click away. The page
menu (and the markup menu) now has "Search This PDF…", which opens Find for
the whole document. With text selected, or a word under the right-click, a
second line searches for it straight away and lists every hit with its
sheet (panels.SearchBar).
"""
import fitz

TERM_MAX = 80          # longer selections are a paragraph, not a search


def term_at(view):
    """What a right-click asks to search for: the selected text, else the
    word under the click. '' when there is none."""
    if view is None:
        return ""
    try:
        text = " ".join((view.selected_text() or "").split())
    except Exception:                                     # noqa: BLE001
        text = ""
    if not text:
        pt = getattr(view, "_menu_pt", None)
        if pt is not None:
            try:
                from . import annotate, textsel
                ws = view.page_words()
                i = textsel.word_at(ws, annotate.to_page(
                    view.pg, fitz.Point(pt)), near=2)
                text = ws[i][4] if i is not None else ""
            except Exception:                             # noqa: BLE001
                text = ""
        text = text.strip(" .,;:()[]\"'")
    if len(text) > TERM_MAX:
        return ""
    return text


def short(text, n=30):
    return text if len(text) <= n else text[:n - 1].rstrip() + "…"


def search_pdf(win, text=""):
    """Open Find for the document; with `text`, search for it and go to
    the first hit."""
    win.find()
    bar = getattr(win, "search", None)
    if bar is None or not text or getattr(win, "_view", None) is None:
        return
    bar.edit.setText(text)
    bar.step(1)


def add_to_menu(win, menu, before=None, at_end=False):
    """The Search This PDF lines, at the top of `menu` (above `before`),
    or under a separator at the bottom with `at_end` (the markup menu,
    where the right-click was on a markup, not on a word)."""
    from PySide6.QtGui import QAction
    if not hasattr(win, "find"):
        return []
    view = getattr(win, "_view", None)
    term = "" if at_end and not (view is not None and
                                 view.selected_text()) else term_at(view)
    acts = []
    if term:
        a = QAction(f"Search This PDF for “{short(term)}”", menu)
        a.triggered.connect(lambda _=False, t=term: search_pdf(win, t))
        acts.append(a)
    # the key is only shown (after the tab): a real shortcut here would
    # clash with Edit > Find's Ctrl+F while the menu is kept
    a = QAction("Search This PDF…\tCtrl+F", menu)
    a.triggered.connect(lambda _=False: search_pdf(win))
    acts.append(a)
    if at_end:
        sep = menu.addSeparator()
        for a in acts:
            menu.addAction(a)
        return [sep] + acts
    if before is None:
        before = menu.actions()[0] if menu.actions() else None
    for a in acts:
        menu.insertAction(before, a)
    sep = menu.insertSeparator(before) if before is not None else \
        menu.addSeparator()
    return acts + [sep]
