"""Aerial Site Takeoff (Dec 12): site items, trade quantities, linked
estimate lines, export, and Find Turf & Pavement on a made-up photo."""
import csv
import math

import pytest

fitz = pytest.importorskip("fitz")
np = pytest.importorskip("numpy")
pytest.importorskip("cv2")

from app import (aerial, aerial_find, annotate, estimate,  # noqa: E402
                 estimate_lines as el, sitetakeoff as st)

G = [{"name": "Asphalt paving", "type": "area", "unit": "sq ft",
      "quantity": 43560.0, "count": 3},
     {"name": "Parking stripe", "type": "length", "unit": "ft",
      "quantity": 1600.0, "count": 40},
     {"name": "Parking stall", "type": "count", "unit": "ea",
      "quantity": 80.0, "count": 80},
     {"name": "Turf", "type": "area", "unit": "sq ft", "quantity": 21780.0,
      "count": 2},
     {"name": "Sidewalk", "type": "area", "unit": "sq ft",
      "quantity": 2000.0, "count": 1},
     {"name": "Landscape beds", "type": "area", "unit": "sq ft",
      "quantity": 1080.0, "count": 1},
     {"name": "Room", "type": "area", "unit": "sq ft", "quantity": 500.0}]


def _row(rs, desc_start):
    return next(r for r in rs if r["desc"].startswith(desc_start))


def test_trade_quantities_with_defaults():
    rs = st.rows(G)
    assert _row(rs, "Asphalt paving")["qty"] == pytest.approx(4840.0)
    # 1 acre at 2 in, 145 pcf: 43560 * 2/12 * 145 / 2000
    assert _row(rs, "Hot mix")["qty"] == pytest.approx(526.35)
    # 2 coats at 60 SF/gal: ceil(43560 * 2 / 60) = 1452
    assert _row(rs, "Pavement sealer")["qty"] == 1452
    assert _row(rs, "Traffic paint")["qty"] == 5          # ceil(1600/320)
    assert _row(rs, "Parking stall")["qty"] == 80
    assert _row(rs, "Mowing, per visit")["qty"] == pytest.approx(0.5)
    assert _row(rs, "Mowing, season")["qty"] == pytest.approx(14.0)
    assert _row(rs, "Mulch")["qty"] == pytest.approx(10.0)   # 1080*3/12/27
    assert _row(rs, "Snow plowing, per push (asphalt)")["qty"] == \
        pytest.approx(1.0)
    # 4 lb / 1000 SF x 12 events on an acre: 43.56 * 4 / 2000 * 12
    assert _row(rs, "De-icing salt, season (12 events, asphalt)")["qty"] \
        == pytest.approx(1.04544)
    assert _row(rs, "Ice melt")["qty"] == pytest.approx(120.0)
    # crack fill is off by default, and a room is not a site item
    assert not [r for r in rs if r["desc"].startswith("Crack")]
    assert {r["group"] for r in rs} <= {it["name"] for it in
                                         st.BY_KEY.values()}


def test_scopes_and_params():
    rs = st.rows(G, scopes=["striping"], params={"stripe_lf_gal": 200,
                                                  "asphalt_in": "x"})
    assert {r["scope"] for r in rs} == {"striping"}
    assert _row(rs, "Traffic paint")["qty"] == 8
    rs = st.rows(G, scopes=["paving"], params={"asphalt_in": 3,
                                                "asphalt_pcf": 1e9})
    r = _row(rs, "Hot mix")
    assert r["desc"] == "Hot mix asphalt, 3 in"
    assert r["qty"] == pytest.approx(43560 * 3 / 12 * 145 / 2000)  # pcf
    p = st.clean_params({"mow_visits": float("nan"), "seal_coats": True})
    assert p == st.defaults()


def test_other_units_are_left_out_and_said():
    g = [{"name": "Turf", "type": "area", "unit": "sq m", "quantity": 100}]
    assert st.rows(g) == []
    assert "sq m" in st.problems(g)[0]


def _aerial_doc():
    d = fitz.open()
    png = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 400, 300), 0)
    png.clear_with(200)
    aerial.add_aerial_page_from(d, png.tobytes("png"), 0.3048, 33.7, -78.9,
                                "test", "")
    return d


def _poly(d, group, w_ft, h_ft, x=10, y=10):
    sc = annotate.read_scales(d)[0]
    ppu = sc["ppu"]
    pts = [[x, y], [x + w_ft * ppu, y], [x + w_ft * ppu, y + h_ft * ppu],
           [x, y + h_ft * ppu]]
    annotate.apply_op(d, annotate.new_op("add_polygon", 0, pts=pts,
                                         color=[0, 0, 0], measure={
                                             "type": "area",
                                             "value": w_ft * h_ft,
                                             "unit": "sq ft",
                                             "group": group}))


def test_linked_lines_follow_the_takeoff_and_update_not_duplicate():
    d = _aerial_doc()
    _poly(d, "Asphalt paving", 100, 90)
    groups = estimate.lines(d)
    rs = st.rows(groups, scopes=["sealcoat"])
    ids, upd = st.add_to_estimate(d, rs)
    assert len(ids) == 2 and not upd
    pr = {p["desc"]: p for p in el.priced(d)}
    assert pr["Pavement sealer, 2 coats"]["quantity"] == 300  # 9000*2/60
    # draw more paving: the line follows
    _poly(d, "Asphalt paving", 30, 30, y=150)
    pr = {p["desc"]: p for p in el.priced(d)}
    assert pr["Pavement sealer, 2 coats"]["quantity"] == 330
    # add again with 3 coats: same lines, new formula, nothing added
    rs = st.rows(estimate.lines(d), ["sealcoat"], {"seal_coats": 3})
    ids, upd = st.add_to_estimate(d, rs)
    assert not ids and len(upd) == 2
    pr = {p["desc"]: p for p in el.priced(d)}
    assert pr["Pavement sealer, 3 coats"]["quantity"] == math.ceil(
        9900 * 3 / 60)
    assert len(el.read(d)) == 2


def test_export_csv(tmp_path):
    rs = st.rows(G, ["striping"])
    p = st.export(str(tmp_path / "s.csv"), rs, st.measured_table(G))
    rows = list(csv.reader(open(p, encoding="utf-8-sig")))
    assert rows[0] == st.HEADERS
    assert ["Striping and markings", "Traffic paint", "5.00", "GAL",
            "Parking stripe", "1,600.00 LF", "32 17 23"] in rows
    assert any(r and r[0] == "Asphalt paving" and "1.000 acres" in r[5]
               for r in rows)
    p = st.export(str(tmp_path / "s.xlsx"), rs)
    assert p.endswith(".xlsx")


def test_chest_item_starts_the_right_tool():
    assert st.chest_item("stripe")["tool"] == "measure_polylength"
    assert st.chest_item("turf")["tool"] == "measure_area"
    assert st.chest_item("stall")["tool"] == "count"
    assert st.chest_item("asphalt")["subject"] == "Asphalt paving"


# ---------------------------------------------------- Find Turf & Pavement
def _site(w=400, h=300):
    """A made-up site at 1 ft/px: a lawn on the left, an asphalt lot with
    a lawn island (a hole) and parked cars, a concrete pad, a tree."""
    rng = np.random.default_rng(1)
    rgb = np.full((h, w, 3), (120, 100, 80), np.uint8)       # bare soil
    fc = np.full((h, w, 3), (90, 120, 100), np.uint8)
    rgb[:, :120] = (70, 130, 60)                               # lawn
    fc[:, :120] = (200, 70, 130)
    rgb[40:260, 150:380] = (85, 85, 88)                        # asphalt
    fc[40:260, 150:380] = (80, 85, 85)
    rgb[120:160, 240:290] = (70, 130, 60)                      # island
    fc[120:160, 240:290] = (200, 70, 130)
    for x in range(160, 360, 30):                              # cars
        rgb[60:70, x:x + 8] = (200, 30, 30)
    rgb[270:295, 150:200] = (205, 205, 200)                    # concrete
    fc[270:295, 150:200] = (190, 205, 205)
    yy, xx = np.ogrid[:h, :w]
    tree = (yy - 60) ** 2 + (xx - 60) ** 2 < 20 ** 2           # rough
    noise = rng.integers(0, 90, (h, w, 1)).astype(np.uint8)
    rgb[tree] = (np.array([30, 80, 30]) + noise[tree]).clip(0, 255)
    fc[tree] = (190, 40, 80)
    return rgb, fc


def test_keyhole_area_is_outer_minus_hole():
    outer = [(0, 0), (10, 0), (10, 10), (0, 10)]
    hole = [(2, 2), (4, 2), (4, 4), (2, 4)]
    ring = aerial_find.keyhole(outer, hole)
    assert abs(aerial_find._signed(ring)) == pytest.approx(96.0)


def test_find_with_infrared():
    rgb, fc = _site()
    found = aerial_find.find(rgb, 1.0, fc)
    by = {}
    for f in found:
        by.setdefault(f["kind"], []).append(f["area"])
    # the lot less its lawn island (2,000 SF), cars filled in
    assert max(by["asphalt"]) == pytest.approx(220 * 230 - 2000, rel=0.06)
    assert max(by["concrete"]) == pytest.approx(25 * 50, rel=0.15)
    # the lawn less the rough tree; the island is lawn too
    assert max(by["turf"]) == pytest.approx(300 * 120 - math.pi * 400,
                                            rel=0.08)
    assert any(a == pytest.approx(2000, rel=0.15) for a in by["turf"])
    assert "infrared" in aerial_find.summary(found, True)


def test_find_on_a_bright_photo_keeps_faded_lot_asphalt_and_skips_roof():
    """Real NAIP summer photos are bright: a faded lot reads light grey and
    a flat white roof is the biggest thing on the site. The lot must still
    be asphalt, the sidewalk concrete, and the roof nothing."""
    h, w = 300, 400
    rgb = np.full((h, w, 3), (120, 100, 80), np.uint8)
    fc = np.full((h, w, 3), (90, 120, 100), np.uint8)
    rgb[20:280, 20:250] = (180, 181, 178)                      # faded lot
    fc[20:280, 20:250] = (175, 180, 181)
    rgb[60:200, 270:390] = (245, 245, 243)                     # white roof
    fc[60:200, 270:390] = (240, 245, 245)
    rgb[220:240, 260:390] = (215, 214, 210)                    # sidewalk
    fc[220:240, 260:390] = (205, 215, 214)
    found = aerial_find.find(rgb, 1.0, fc)
    by = {}
    for f in found:
        by.setdefault(f["kind"], []).append(f["area"])
    assert max(by["asphalt"]) == pytest.approx(260 * 230, rel=0.05)
    assert max(by["concrete"]) == pytest.approx(20 * 130, rel=0.15)
    assert all(a < 5000 for a in by["concrete"])               # not the roof


def test_find_without_infrared_still_finds_the_lot():
    rgb, _fc = _site()
    found = aerial_find.find(rgb, 1.0, None)
    assert any(f["kind"] == "asphalt" and f["area"] > 40000 for f in found)
    assert any(f["kind"] == "turf" and f["area"] > 25000 for f in found)


def test_find_on_an_aerial_page_draws_ai_suggestions():
    rgb, fc = _site()
    import cv2
    ok, jpg = cv2.imencode(".png", rgb[:, :, ::-1])
    d = fitz.open()
    aerial.add_aerial_page_from(d, jpg.tobytes(), 0.3048, 33.7, -78.9,
                                "test", "")
    marks, found, _rgb = aerial_find.find_on_page(d, 0, fc)
    assert marks and len(marks) == len(found)
    for pno, kind, payload in marks:
        annotate.apply_op(d, annotate.new_op(kind, pno, **payload))
    items = annotate.takeoff_items(d)
    lot = max((it for it in items if it.get("group") == "Asphalt paving"),
              key=lambda it: it["value"])
    assert lot["value"] == pytest.approx(220 * 230 - 2000, rel=0.06)
    # AI suggestions: in review, out of every total until accepted
    ann = [a for a in d[0].annots() if a.type[0] == fitz.PDF_ANNOT_POLYGON]
    assert ann and annotate.origin(d, ann[0]) == "ai-pending"
    assert not [g for g in estimate.lines(d) if g["name"] ==
                "Asphalt paving"]
    # a page with no photo says so
    d.new_page()
    with pytest.raises(ValueError):
        aerial_find.find_on_page(d, 1)


# ------------------------------------------------------------ the window
def test_window_measures_finds_and_adds(tmp_path, monkeypatch):
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6.QtWidgets")
    from PySide6.QtWidgets import QApplication, QMessageBox
    from app import settings, sitetakeoff_ui
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)
    for name in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, name,
                            staticmethod(lambda *a, **k: 0))
    monkeypatch.setenv("QUANTISHEET_SMOKE", "1")
    import cv2
    rgb, fc = _site()
    _ok, png = cv2.imencode(".png", rgb[:, :, ::-1])
    d = fitz.open()
    aerial.add_aerial_page_from(d, png.tobytes(), 0.3048, 33.7, -78.9,
                                "test", "")
    path = str(tmp_path / "site.pdf")
    d.save(path)
    from app.main_window import MainWindow
    w = MainWindow()
    try:
        w.open_path(path)
        app.processEvents()
        dlg = sitetakeoff_ui.open_for_window(w, show=False)
        assert dlg.on_photo()
        assert dlg.measure_tab.find_btn.isEnabled()
        # a site button starts the right tool on that item
        assert dlg.measure("stripe")
        assert w._view.tool == "measure_polylength"
        assert dlg.measure("stall")
        assert w._view.tool == "count"
        assert w._view.count_group == "Parking stall"
        # Find (no network: colours only) draws AI suggestions
        dlg.measure_tab.infrared.setChecked(False)
        msg = dlg.find(wait=True)
        assert "Suggested" in msg and "asphalt" in msg
        ann = [a for a in w._view.doc[0].annots()
               if a.type[0] == fitz.PDF_ANNOT_POLYGON]
        assert ann
        # accept them all (Check Takeoff's Accept), then the quantities
        for a in ann:
            annotate.apply_op(w._view.doc, annotate.new_op(
                "set_annot", 0, xref=a.xref, status="Accepted"))
        dlg.tabs.setCurrentIndex(1)
        rows = dlg.qty.refresh()
        assert any(r["desc"].startswith("Pavement sealer") for r in rows)
        ids, upd = dlg.qty.add()
        assert ids and not upd
        assert dlg.qty.export(str(tmp_path / "q.csv"))
    finally:
        for v in w._all_views():
            v.dirty = False
        w.close()
        w.deleteLater()
        app.processEvents()


# ------------------------------------------------- the web's calls
def test_web_calls_photo_page_find_and_quantities(tmp_path):
    import json
    import cv2
    from app import embfiles, webapi, webmarks
    rgb, fc = _site()
    photo = tmp_path / "p.png"
    photo.write_bytes(cv2.imencode(".png", rgb[:, :, ::-1])[1].tobytes())
    fcp = tmp_path / "fc.png"
    fcp.write_bytes(cv2.imencode(".png", fc[:, :, ::-1])[1].tobytes())

    def call(name, **kw):
        got = json.loads(webapi.call(name, json.dumps(kw)))
        assert got["ok"], got
        return got
    job = str(tmp_path / "job.pdf")
    got = call("site_photo_page", photo=str(photo), lat=33.7, lon=-78.9,
               width_ft=400, height_ft=300, out=job)
    assert got["page"] == 0 and got["ppu"] == pytest.approx(0.75)
    info = call("site_page", path=job, page=0)
    assert info["aerial"] and info["w_px"] == 400
    assert info["width_ft"] == pytest.approx(400) and info["lat"] == 33.7
    found = call("site_find", path=job, page=0, fc=str(fcp))
    assert found["infrared"]
    lot = max((f for f in found["found"] if f["kind"] == "asphalt"),
              key=lambda f: f["area"])
    # the browser's marks (PDF space, y up), as web-site.js adds them
    data = {"v": 1, "scales": [], "marks": [
        {"page": 0, "type": "area", "group": lot["group"],
         "pts": lot["pts"]},
        {"page": 0, "type": "count", "group": "Parking stall",
         "pts": [[50, 50]]}]}
    d = fitz.open(job)
    embfiles.put(d, webmarks.EMBEDDED, json.dumps(data).encode(), "web")
    d.save(job, incremental=True, encryption=0)
    d.close()
    q = call("site_quantities", path=job, scopes=["sealcoat", "striping"])
    by = {r["desc"]: r for r in q["rows"]}
    sf = by["Sealcoat, 2 coats"]["qty"]
    assert sf == pytest.approx(lot["area"], rel=0.002)
    assert by["Parking stall layout"]["qty"] == 1
    out = str(tmp_path / "next.pdf")
    got = call("site_add", path=job, out=out, scopes=["sealcoat"])
    assert len(got["added"]) == 2
    d = fitz.open(out)
    assert {ln["desc"] for ln in el.read(d)} == {
        "Sealcoat, 2 coats", "Pavement sealer, 2 coats"}
    got = call("site_export", path=job, out=str(tmp_path / "s.xlsx"))
    assert got["rows"] >= 3
    # a second photo goes on the end of the job
    got = call("site_photo_page", photo=str(photo), lat=33.7, lon=-78.9,
               width_ft=400, path=out, out=str(tmp_path / "n2.pdf"))
    assert got["page"] == 1 and got["pages"] == 2
