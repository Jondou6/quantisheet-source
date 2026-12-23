"""QuantiSheet's screens in Spanish (Dec 21, Jon: "do the next features" -
the Dec 15 feature list's Spanish screens, for Spanish-speaking crews)
and French (Dec 22, Jon: "keep building" - the same item's "other
languages", for Canada, where Quebec requires French).

One word list per language serves every version: app/data/lang/es.json
and app/data/lang/fr.json. The desktop
(Windows, Mac, Linux) reads it here; the web build (iPhone, iPad,
Android and a browser) copies it and web_app/web-lang.js reads it.

How the words change: nothing in QuantiSheet's own code is rewritten.
When a window, menu or button is shown, its English words are looked up
in the list and the Spanish put in their place. A phrase that is not in
the list stays English, so a screen can be part Spanish while the list
grows. The command names the code looks things up by stay English
inside (english() undoes a translation), so saved Quick Access buttons,
shortcuts and ribbon layouts keep working in either language.

    language()            "en", "es" or "fr" - the setting, or the
                          computer's own language when it is "auto"
    set_language(code)    "auto", "en", "es" or "fr" (next start)
    tr(text, lang=None)   the Spanish / French for text, or text unchanged
    english(text)         the English a translated text came from
    install(app)          translate each window, menu and button as it
                          shows (desktop)

The list's "strings" are exact phrases. Before a phrase is looked up, a
menu's & mnemonic, a trailing "..." or "…", a trailing ":" and a
"\\t<shortcut>" are taken off and put back after. "patterns" are
regular expressions for phrases with numbers in them ("Page 3 of 12").
"""
import json
import logging
import os
import re

log = logging.getLogger(__name__)

LANGS = (("auto", "Same as this computer"), ("en", "English"),
         ("es", "Español"), ("fr", "Français"))
CODES = ("es", "fr")             # the languages with a word list
SETTING = "ui_language"
_HERE = os.path.dirname(os.path.abspath(__file__))
WORDS = os.path.join(_HERE, "data", "lang", "es.json")


def words(lang):
    """The word list of one language (app/data/lang/<code>.json)."""
    return os.path.join(_HERE, "data", "lang", "%s.json" % lang)

_table = None          # {"es": (exact, lower, patterns, reverse)}
_lang = None


def _load(lang="es"):
    global _table
    if _table is None:
        _table = {}
    if lang in _table:
        return _table[lang]
    exact, phrases, patterns = {}, {}, []
    path = words(lang)
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        exact = {k: v for k, v in data.get("strings", {}).items()
                 if isinstance(k, str) and isinstance(v, str) and v}
        # window phrases: translated the same way, but such a phrase
        # never has to lead back to English (only commands do)
        phrases = {k: v for k, v in data.get("phrases", {}).items()
                   if isinstance(k, str) and isinstance(v, str) and v
                   and k not in exact}
        for pat, rep in data.get("patterns", []):
            try:
                patterns.append((re.compile(pat), rep))
            except re.error:
                log.warning("bad pattern in %s: %s", path, pat)
    except (OSError, ValueError):
        log.warning("%s word list not read", lang, exc_info=True)
    reverse = {}
    for k, v in exact.items():
        reverse.setdefault(v, k)
        reverse.setdefault(v.lower(), k)
    exact.update(phrases)
    lower = {k.lower(): v for k, v in exact.items()}
    _table[lang] = (exact, lower, patterns, reverse)
    return _table[lang]


def system_language():
    """The computer's own language, two letters."""
    try:
        from PySide6.QtCore import QLocale
        name = QLocale.system().name()
    except Exception:                                     # noqa: BLE001
        import locale
        name = (locale.getlocale()[0] or "") if hasattr(locale, "getlocale") \
            else ""
    return (name or "en")[:2].lower()


def choice():
    """The setting as saved: auto, en, es or fr."""
    try:
        from . import settings
        v = settings.get(SETTING, "auto")
    except Exception:                                     # noqa: BLE001
        v = "auto"
    return v if v in ("auto", "en") + CODES else "auto"


def language():
    """The language the screens are in now: en, es or fr."""
    global _lang
    if _lang is None:
        c = os.environ.get("QUANTISHEET_LANG") or choice()
        if c == "auto":
            c = system_language()
        _lang = c if c in CODES else "en"
    return _lang


def set_language(code):
    """Save auto / en / es / fr. The screens change the next time
    QuantiSheet starts (the open windows were built in the old language)."""
    from . import settings
    if code not in ("auto", "en") + CODES:
        raise ValueError(code)
    settings.set(SETTING, code)
    return code


def _reset():
    """For tests: read the setting and the list again."""
    global _lang, _table
    _lang = None
    _table = None


_AMP = re.compile(r"(?<!&)&(?![&\s])")         # a mnemonic, not "&&"
_WRAPPED = re.compile(r"^(<(\w+)>)([^<>]+)(</\2>)$")
_SYM = re.compile(r"^[^\w(\"'“$]+")
_TAIL = re.compile(r"(\s*(?:…|\.\.\.|:))$")
_KEY = re.compile(r"^(.*?)(\s+\([^()]{1,30}\))$")    # "Area (Shift+A)"


def _strip_amp(t):
    return t.replace("&&", "\0").replace("&", "").replace("\0", "&")


def _exact(core, lang):
    exact, lower, _p, _r = _load(lang)
    got = exact.get(core)
    return got if got is not None else lower.get(core.lower())


def _pattern(core, lang):
    for rx, rep in _load(lang)[2]:
        m = rx.fullmatch(core)
        if m:
            out = rep
            for i, g in enumerate(m.groups(), 1):
                g = g or ""
                inner = _look(g, lang) if re.search(r"[A-Za-z]{2}", g) \
                    else None
                out = out.replace("$%d" % i, inner if inner else g)
            return out
    return None


def _look(core, lang):
    """Exact phrase, then without a trailing ... / : , then "Name: what
    it does" (both halves), then a phrase with a key after it "Area
    (Shift+A)", then the patterns."""
    got = _exact(core, lang)
    if got is not None:
        return got
    m = _TAIL.search(core)
    if m:
        got = _exact(core[:m.start()].strip(), lang)
        if got is not None:
            tail = m.group(1)
            if lang == "fr" and tail == ":":      # French: "Lieu :"
                tail = " :"
            return got + tail
    if ": " in core:
        a, b = core.split(": ", 1)
        ta, tb = _exact(a, lang), _look(b, lang)
        if ta is not None and tb is not None:
            return ta + (" : " if lang == "fr" else ": ") + tb
    m = _KEY.match(core)
    if m:
        got = _look(m.group(1), lang)
        if got is not None:
            return got + m.group(2)
    return _pattern(core, lang)


def tr(text, lang=None):
    """The Spanish or French for one phrase of the screen, or the phrase
    unchanged.

    Keeps a menu's & (on the first letter of the Spanish), a trailing
    "…" / "..." / ":", a "\\tCtrl+S" shortcut and a "  (Ctrl+S)" after a
    tool tip."""
    if not text or not isinstance(text, str):
        return text
    lang = lang or language()
    if lang == "en":
        return text
    shortcut = ""
    if "\t" in text:
        text, shortcut = text.split("\t", 1)
        shortcut = "\t" + shortcut
    had_amp = bool(_AMP.search(text))           # "&File"
    escaped = had_amp or "&&" in text           # "&File", "Protect && Repair"
    core = _strip_amp(text) if escaped else text
    lead = core[:len(core) - len(core.lstrip())]
    trail = core[len(core.rstrip()):]
    core = core.strip()
    if not core:
        return text + shortcut
    head = ""
    got = _look(core, lang)
    m = _SYM.match(core)                  # an icon in front stays in front
    if got is None and m:
        head = m.group(0)
        got = _look(core[len(head):], lang)
    if got is None and escaped:           # "Q&A", "O&M": a plain &, not a key
        raw = _look(text.strip(), lang)
        if raw is not None:
            return text[:len(text) - len(text.lstrip())] + raw + shortcut
    if got is None:
        return text + shortcut
    lead += head
    out = got
    if escaped:
        out = out.replace("&", "&&")
    if had_amp:
        out = "&" + out
    return lead + out + trail + shortcut


def english(text):
    """The English phrase a translated one came from (the phrase itself
    when it was not translated). Code that finds a command or a menu by
    its name compares english(x.text()), so it works in either
    language."""
    if not text or not isinstance(text, str) or language() not in CODES:
        return text
    _e, _l, _p, reverse = _load(language())
    shortcut = ""
    if "\t" in text:
        text, shortcut = text.split("\t", 1)
        shortcut = "\t" + shortcut
    had_amp = bool(_AMP.search(text))
    escaped = had_amp or "&&" in text
    core = (_strip_amp(text) if escaped else text).strip()
    tail = ""
    got = reverse.get(core)
    if got is None:
        m = _TAIL.search(core)
        if m:
            tail = m.group(1)
            got = reverse.get(core[:m.start()].strip())
    if got is None:
        return text + shortcut
    out = got + tail
    if escaped:
        out = out.replace("&", "&&")
    if had_amp:
        out = "&" + out
    return out + shortcut


# ---- desktop: translate what shows ------------------------------------------

_DONE = "_qs_lang"            # a widget's dynamic property: translated


def translate_action(a):
    """An action's text, tool tip and status tip (once)."""
    if a is None or a.property(_DONE):
        return
    a.setProperty(_DONE, True)
    t = a.text()
    s = tr(t)
    if s != t:
        a.setText(s)
        if a.iconText() == _strip_amp(t).replace("…", "").strip():
            a.setIconText(_strip_amp(s).replace("…", "").strip())
    for get, put in ((a.toolTip, a.setToolTip),
                     (a.statusTip, a.setStatusTip)):
        v = get()
        if v:
            s2 = tr(v)
            if s2 != v:
                put(s2)
    m = a.menu()
    if m is not None:
        translate_menu(m)


def translate_menu(m):
    t = m.title()
    s = tr(t)
    if s != t:
        m.setTitle(s)
    for a in m.actions():
        translate_action(a)


def translate_widget(w):
    """The words of one widget (not its children; each child is done when
    it shows). Typed text - line edits, text boxes, tables, lists and
    combo boxes - is never touched: it is the user's own, or a value the
    code reads back."""
    from PySide6.QtWidgets import (QAbstractButton, QComboBox, QGroupBox,
                                   QLabel,
                                   QLineEdit, QMenu, QMenuBar, QTabBar,
                                   QTabWidget, QDockWidget,
                                   QPlainTextEdit, QTextEdit, QTableWidget,
                                   QTreeWidget)
    if isinstance(w, QMenu):          # actions are added to menus later:
        translate_menu(w)             # each action is done once itself
        return
    if isinstance(w, QMenuBar):
        for a in w.actions():
            translate_action(a)
        return
    if w.property(_DONE):
        return
    w.setProperty(_DONE, True)
    if w.isWindow():
        t = w.windowTitle()
        s = tr(t)
        if s != t:
            w.setWindowTitle(s)
    if isinstance(w, QDockWidget):
        t = w.windowTitle()
        s = tr(t)
        if s != t:
            w.setWindowTitle(s)
    tip = w.toolTip()
    if tip:
        s = tr(tip)
        if s != tip:
            w.setToolTip(s)
    if type(w).__name__ == "RibbonButton":
        lab = getattr(w, "_label", "")
        s = tr(lab.replace("&&", "&"))
        if s and s != lab.replace("&&", "&"):
            w._label = s.replace("&", "&&")
            w.setText(w._label)
            try:
                w._apply_metrics()
            except Exception:                             # noqa: BLE001
                pass
    elif isinstance(w, QAbstractButton):
        t = w.text()
        s = tr(t)
        if s != t:
            w.setText(s)
    elif isinstance(w, QLabel):
        t = w.text()
        m = _WRAPPED.match(t or "")
        if m:                              # "<b>Photos and voice notes</b>"
            s = tr(m.group(3))
            if s != m.group(3):
                w.setText(m.group(1) + s + m.group(4))
        elif t and not t.lstrip().startswith("<"):
            s = tr(t)
            if s != t:
                w.setText(s)
    elif isinstance(w, QGroupBox):
        t = w.title()
        s = tr(t)
        if s != t:
            w.setTitle(s)
    elif isinstance(w, (QLineEdit, QPlainTextEdit, QTextEdit)):
        ph = w.placeholderText()
        if ph:
            s = tr(ph)
            if s != ph:
                w.setPlaceholderText(s)
    if isinstance(w, QComboBox):     # only choices that carry their own
        for i in range(w.count()):   # value: the words are just a name
            if w.itemData(i) is not None:
                t = w.itemText(i)
                s = tr(t)
                if s != t:
                    w.setItemText(i, s)
    if isinstance(w, (QTableWidget, QTreeWidget)):    # column names
        heads = ([w.horizontalHeaderItem(i) for i in range(w.columnCount())]
                 if isinstance(w, QTableWidget) else [])
        for it in heads:
            if it is not None and it.text():
                s = tr(it.text())
                if s != it.text():
                    it.setText(s)
        if isinstance(w, QTreeWidget):
            h = w.headerItem()
            for i in range(w.columnCount()):
                s = tr(h.text(i))
                if s != h.text(i):
                    h.setText(i, s)
    if isinstance(w, QTabWidget):
        w = w.tabBar()
    if isinstance(w, QTabBar):
        for i in range(w.count()):
            t = w.tabText(i)
            s = tr(t)
            if s != t:
                w.setTabText(i, s)


def translate_window(win):
    """Every action of a window that is already built (its menus, the
    ribbon's commands and Ctrl+K's list), once it has finished starting."""
    from PySide6.QtGui import QAction
    from PySide6.QtWidgets import QWidget
    for a in win.findChildren(QAction):
        translate_action(a)
    for w in win.findChildren(QWidget):      # tool tips a button took
        tip = w.toolTip()                    # back from its action
        if tip:
            s = tr(tip)
            if s != tip:
                w.setToolTip(s)


def install(app):
    """Translate each window, menu and button the first time it shows.
    Does nothing when the screens are in English."""
    if language() not in CODES:
        return None
    from PySide6.QtCore import QEvent, QObject
    from PySide6.QtWidgets import QWidget

    class _Filter(QObject):
        def eventFilter(self, obj, ev):                   # noqa: N802
            try:
                if ev.type() == QEvent.Show and isinstance(obj, QWidget):
                    translate_widget(obj)
            except Exception:                             # noqa: BLE001
                log.debug("translate", exc_info=True)
            return False

    f = _Filter(app)
    app.installEventFilter(f)
    app._qs_lang_filter = f
    log.info("screens in %s (%d phrases)", language(),
             len(_load(language())[0]))
    return f


# "Restart to see the screens in <new>", in the new language and then in
# the one the screens are in now, so whoever chose it can read it
_RESTART = {
    "en": {"en": "Restart QuantiSheet to see the screens in English.",
           "es": "Restart QuantiSheet to see the screens in Spanish.",
           "fr": "Restart QuantiSheet to see the screens in French."},
    "es": {"en": "Reinicie QuantiSheet para ver las pantallas en inglés.",
           "es": "Reinicie QuantiSheet para ver las pantallas en español.",
           "fr": "Reinicie QuantiSheet para ver las pantallas en francés."},
    "fr": {"en": "Redémarrez QuantiSheet pour voir les écrans en anglais.",
           "es": "Redémarrez QuantiSheet pour voir les écrans en espagnol.",
           "fr": "Redémarrez QuantiSheet pour voir les écrans en français."},
}


def restart_note(new, now):
    """The restart message for a change from now to new (two lines when
    the languages differ)."""
    lines = [_RESTART[new][new]]
    if now != new:
        lines.append(_RESTART[now][new])
    return "\n".join(lines)


def choose(code, parent=None):
    """Save the language (auto, en, es or fr). The windows were built in
    the old language, so with a parent window ask for a restart when the
    language actually changes."""
    now = language()
    set_language(code)
    if parent is not None:
        from PySide6.QtWidgets import QMessageBox
        new = code
        if code == "auto":
            new = system_language()
        new = new if new in CODES else "en"
        if new != now:
            QMessageBox.information(parent, "QuantiSheet",
                                    restart_note(new, now))
    return code
