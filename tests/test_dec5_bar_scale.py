"""Dec 5 stress test: C-7's 0-10-20' graphic scale bar wasn't read. The
bar's own labels are now measured: 0 to N on the sheet is N feet."""
import fitz
import pytest

from app import autoscale


def _bar(page, x0, y, ppf, step, n=3, suffix="'", turned=False):
    """Labels 0, step, 2*step... printed along a bar, ppf points a foot."""
    for i in range(n):
        num = str(i * step)
        lab = num + (suffix if i == n - 1 else "")
        d = i * step * ppf
        half = fitz.get_text_length(num, fontsize=7) / 2   # centred on tick
        if turned:            # text turned 90 degrees, running down
            page.insert_text(fitz.Point(x0, y + d - half), lab, fontsize=7,
                             rotate=270)
        else:
            page.insert_text(fitz.Point(x0 + d - half, y), lab, fontsize=7)


def _words(page):
    return page.get_text("words")


@pytest.mark.parametrize("step,ppf,label", [(10, 7.2, '1" = 10\''),
                                            (20, 3.6, '1" = 20\''),
                                            (4, 6.0, None)])
def test_bar_labels_measured(step, ppf, label):
    d = fitz.open()
    pg = d.new_page(width=1224, height=792)
    pg.insert_text((100, 100), "SITE PLAN", fontsize=12)
    _bar(pg, 900, 700, ppf, step)
    got = autoscale.bar_scale(_words(pg))
    assert got is not None
    assert abs(got[1] - ppf) / ppf < 0.05
    if label:
        assert got[0] == label


def test_bar_on_a_turned_sheet():
    d = fitz.open()
    pg = d.new_page(width=1224, height=792)
    _bar(pg, 900, 200, 7.2, 10, turned=True)
    got = autoscale.bar_scale(_words(pg))
    assert got is not None and abs(got[1] - 7.2) < 0.4


def test_uneven_or_lonely_numbers_are_not_a_bar():
    d = fitz.open()
    pg = d.new_page(width=1224, height=792)
    for x, t in ((100, "0"), (150, "10"), (330, "20")):   # not even steps
        pg.insert_text((x, 300), t, fontsize=7)
    for x, t in ((500, "0"), (560, "10")):                 # no third label
        pg.insert_text((x, 400), t, fontsize=7)
    pg.insert_text((700, 500), "ROOM 101  0  20", fontsize=7)
    assert autoscale.bar_scale(_words(pg)) is None


def test_detect_reads_the_bar(monkeypatch):
    d = fitz.open()
    pg = d.new_page(width=1224, height=792)
    pg.insert_text((100, 100), "C-7 GRADING PLAN", fontsize=12)
    _bar(pg, 900, 700, 3.6, 20)
    rows = autoscale.detect(d, use_ocr=False)
    assert rows[0]["source"] == "bar" and rows[0]["status"] == "check"
    assert rows[0]["label"] == '1" = 20\''
