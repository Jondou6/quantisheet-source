"""Mark Up Photo (Dec 23): draw arrows, circles, boxes, pen lines and
words on a field photo before it goes into the PDF. Desktop: the punch item
window and the Daily Log. Web (iPhone, iPad, Android): the Mark Up button on
each photo picked for a punch item or a daily log (web_app/web-field.js;
tools/web_test/photomarkup_run.js drives it)."""
import io
import os

import fitz

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(*p):
    return open(os.path.join(ROOT, *p), encoding="utf-8").read()


def _app(monkeypatch=None):
    from PySide6.QtWidgets import QApplication, QMessageBox
    assert QApplication.instance() or QApplication([])
    if monkeypatch:
        said = []
        for k in ("information", "warning"):
            monkeypatch.setattr(QMessageBox, k, staticmethod(lambda *a, **kw: said.append(a)))
    import app.main_window  # noqa: F401  (import order)


def _jpeg(w=400, h=300, rgb=(200, 200, 200)):
    pm = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, w, h), 0)
    pm.set_rect(pm.irect, rgb)
    return pm.tobytes("jpeg")


def _px(data, x, y):
    pm = fitz.Pixmap(io.BytesIO(data).getvalue())
    return pm.pixel(x, y)


def test_burn_draws_each_mark():
    _app()
    from app.photomarkup_ui import burn
    out = burn(_jpeg(), [
        {"kind": "box", "color": "#e0201b", "pts": [(20, 20), (120, 100)]},
        {"kind": "arrow", "color": "#111111", "pts": [(200, 250), (300, 150)]},
        {"kind": "circle", "color": "#ffd60a", "pts": [(250, 20), (390, 120)]},
        {"kind": "pen", "color": "#e0201b", "pts": [(10, 280), (60, 290), (110, 280)]},
        {"kind": "text", "color": "#ffffff", "pts": [(150, 200)], "text": "CRACK"},
    ])
    assert out[:2] == b"\xff\xd8"
    r, g, b = _px(out, 20, 60)[:3]          # left edge of the red box
    assert r > 170 and g < 90 and b < 90
    r, g, b = _px(out, 70, 60)[:3]          # inside the box stays grey
    assert abs(r - 200) < 20 and abs(g - 200) < 20
    r, g, b = _px(out, 250, 200)[:3]        # on the black arrow
    assert r < 70 and g < 70 and b < 70
    r, g, b = _px(out, 390, 70)[:3]         # right side of the yellow circle
    assert r > 180 and g > 150 and b < 100


def test_big_photo_is_shrunk_and_bad_bytes_refused():
    _app()
    from app import photomarkup_ui as pm
    out = pm.burn(_jpeg(3000, 1500), [{"kind": "pen", "color": "#e0201b", "pts": [(5, 5), (50, 50)]}])
    p = fitz.Pixmap(out)
    assert (p.width, p.height) == (pm.MAX_SIDE, pm.MAX_SIDE // 2)
    try:
        pm.burn(b"not a photo", [])
    except ValueError as e:
        assert "couldn't be read" in str(e)
    else:
        raise AssertionError("bad bytes were accepted")


def test_dialog_undo_and_result():
    _app()
    from app.photomarkup_ui import PhotoMarkupDialog
    d = PhotoMarkupDialog(_jpeg())
    assert d.result_bytes() is None and not d.undo_btn.isEnabled()
    assert d.tool() == "arrow"
    d.marks.append({"kind": "box", "color": d.color, "pts": [(10, 10), (90, 90)]})
    d.marks.append({"kind": "pen", "color": d.color, "pts": [(5, 5), (8, 9)]})
    d.changed()
    assert d.undo_btn.isEnabled()
    d.undo()
    assert len(d.marks) == 1
    assert _px(d.result_bytes(), 10, 50)[0] > 170


def test_punch_item_window_marks_up_new_and_saved_photos(monkeypatch):
    _app(monkeypatch)
    from app import fieldpins
    from app.fieldpins_ui import PunchItemDialog
    doc = fitz.open(); doc.new_page()
    pd = PunchItemDialog(None, doc, page=0)
    pd.new_photos.append({"data": _jpeg(), "name": "a.jpg"})
    pd._fill()
    assert pd.mark_up() is None          # nothing picked yet
    pd.media_list.item(0).setSelected(True)

    def draw(dlg):
        dlg.marks.append({"kind": "circle", "color": "#e0201b", "pts": [(50, 50), (200, 200)]})
        return dlg.result_bytes()
    out = pd.mark_up(data_fn=draw)
    assert out and pd.new_photos[0]["data"] == out and len(pd.new_photos) == 1
    assert pd.new_photos[0]["name"] == "marked-up.jpg"
    # a photo already in the PDF keeps its original; the marked-up one is added
    got = fieldpins.punch_here(doc, 0, (100, 100), {"description": "Cracked tile"},
                               photos=[{"data": _jpeg(), "name": "orig.jpg"}])
    pid = got["id"] if isinstance(got, dict) else got
    pd2 = PunchItemDialog(None, doc, pid=pid)
    assert pd2.media_list.count() == 1
    pd2.media_list.item(0).setSelected(True)
    pd2.mark_up(data_fn=draw)
    assert len(pd2.new_photos) == 1 and pd2.media_list.count() == 2


def test_daily_log_marks_up_a_photo(tmp_path, monkeypatch):
    _app(monkeypatch)
    from app import fielddaily
    from app.fielddaily_ui import DayDialog
    p = tmp_path / "site.jpg"
    p.write_bytes(_jpeg())
    doc = fitz.open(); doc.new_page()
    dd = DayDialog(doc, None)
    assert dd.mark_up() is None          # no photos yet
    dd.photos.append(str(p))
    out = dd.mark_up(0, data_fn=lambda dlg: (dlg.marks.append(
        {"kind": "arrow", "color": "#e0201b", "pts": [(20, 20), (300, 200)]}), dlg.result_bytes())[1])
    assert dd.photos[0] == ("site-marked.jpg", out)
    dd.save()
    assert len(fielddaily.days(doc)[0].get("photos") or []) == 1


def test_web_mark_up_button_and_guides():
    js = _read("web_app", "web-field.js")
    assert "function markUp(" in js and "data-m=" in js
    for k in ("pen", "arrow", "circle", "box", "text"):
        assert "'" + k + "'" in js or '"' + k + '"' in js
    for f in ("guide_src.txt", "guide_src_ios.txt"):
        assert "Mark Up Photo" in _read("docs", "guide", f) or "Mark Up" in _read("docs", "guide", f)
