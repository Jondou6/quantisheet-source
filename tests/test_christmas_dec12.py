"""Christmas on the first screen (Dec 12): "Merry Christmas" / "Jesus is
the reason for the season", Dec 1 to Jan 6, on the desktop's start page and
the web app's first screen, with the Santa hat worn by the "M" of "Merry"
(Dec 15; never on the QuantiSheet name or icon)."""
import datetime
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_season_days():
    from app.startpage import christmas
    d = datetime.date
    assert not christmas(d(2026, 11, 30))
    assert christmas(d(2026, 12, 1))
    assert christmas(d(2026, 12, 25))
    assert christmas(d(2027, 1, 6))
    assert not christmas(d(2027, 1, 7))
    assert not christmas(d(2027, 7, 4))


def test_web_uses_same_days_and_words():
    with open(os.path.join(ROOT, "web_app", "web-qs.js"), encoding="utf-8") as f:
        js = f.read()
    assert re.search(r"getMonth\(\) === 11 \|\| \(d\.getMonth\(\) === 0 && d\.getDate\(\) <= 6\)", js)
    assert '"Merry Christmas"' in js
    # the app's first screen matches quantisheet.com (chief, Dec 12)
    assert '"Jesus is the Reason For The Season"' in js
    assert '"#1f6b3a"' in js
    assert "const XMAS_ON = true;" in js


def test_web_hat_on_merry_line_not_logo():
    with open(os.path.join(ROOT, "web_app", "web-qs.js"), encoding="utf-8") as f:
        js = f.read()
    with open(os.path.join(ROOT, "web_app", "web-brand.js"), encoding="utf-8") as f:
        brand = f.read()
    assert "merry.appendChild(hat)" in js
    # worn by the M: seated on the M's measured cap height over its middle,
    # not floating past the end of the line; the words stay one text
    assert 'createTextNode("Merry Christmas")' in js
    assert "at.mid - brimX" in js and "lift + top + sink - brimY" in js
    assert "actualBoundingBoxAscent" in js
    assert "right:-12px" not in js and "scaleX(-1) rotate(-14deg)" not in js
    assert "title.appendChild(hat)" not in js
    assert "QSXmas.hat(" not in brand


def test_start_page_shows_it_in_season(qapp, monkeypatch):
    from PySide6.QtGui import QAction
    from app import startpage
    monkeypatch.setattr(startpage, "christmas", lambda day=None: True)
    page = startpage.StartPage([("Open", "a PDF", "open", QAction("o"))])
    merry, reason = page.xmas
    assert merry.text() == "Merry Christmas"
    # the hat is on the M of Merry, not on the app's icon beside the title
    assert isinstance(merry, startpage.MerryLabel)
    assert page.findChild(type(merry).__mro__[1], "StartXmasLogo") is None
    assert not hasattr(startpage, "hat_logo")
    assert reason.text() == "Jesus is the reason for the season"
    monkeypatch.setattr(startpage, "christmas", lambda day=None: False)
    page = startpage.StartPage([("Open", "a PDF", "open", QAction("o"))])
    assert page.xmas is None


def test_desktop_hat_sits_on_the_m(qapp, monkeypatch):
    """Room is kept above the line for the hat, and the brim lands on the
    M's cap height (the label paints it there)."""
    from PySide6.QtGui import QAction, QFontMetricsF
    from app import startpage
    monkeypatch.setattr(startpage, "christmas", lambda day=None: True)
    page = startpage.StartPage([("Open", "a PDF", "open", QAction("o"))])
    merry = page.xmas[0]
    merry.show()
    fm, k, sink, top, left = merry._geometry()
    assert merry.contentsMargins().top() == top > 0
    # the brim's bottom (y 37 of the 48 x 40 drawing) sits on the cap
    # height, sunk a pixel or two into the letter: no gap
    assert 0 < sink <= fm.height() * 0.1
    assert top >= merry.BRIM_Y * k - sink - (fm.ascent() - fm.capHeight())
    img = merry.grab().toImage()
    assert not img.isNull()
