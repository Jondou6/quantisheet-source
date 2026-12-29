"""Detail regions from the web (Dec 28): a box drawn at another scale in
the browser comes to QuantiSheet on a computer as a viewport, so the
desktop measures inside it at the detail's scale too."""
import fitz

from app import annotate, webmarks


def test_region_becomes_a_desktop_viewport():
    doc = fitz.open()
    doc.new_page(width=792, height=612)
    data = {"v": 1, "scales": [{"page": 0, "ppu": 18, "unit": "ft",
                                "name": '1/4" = 1\'-0"'}],
            "regions": [{"page": 0, "name": "Detail 1",
                         "pts": [[400, 500], [700, 200]],
                         "sc": {"ppu": 36, "unit": "ft",
                                "name": '1/2" = 1\'-0"'}},
                        {"page": 0, "pts": [[1, 1]], "sc": {"ppu": 1}}],
            "marks": []}
    assert len(webmarks.clean(data)["regions"]) == 1   # bad one dropped
    marks, _ = webmarks.build(doc, data)
    for p, kind, payload in marks:
        annotate.apply_op(doc, annotate.new_op(kind, p, **payload))
    vps = annotate.read_viewports(doc, 0)
    assert len(vps) == 1 and vps[0]["name"] == "Detail 1"
    assert abs(vps[0]["ppu"] - 36) < 1e-6
    # PDF.js y=500..200 from the bottom -> 112..412 from the top
    r = fitz.Rect(vps[0]["rect"])
    assert abs(r.y0 - 112) < 0.5 and abs(r.y1 - 412) < 0.5
    inside = annotate.scale_at(doc, 0, [(450, 200), (650, 200)])
    assert abs(inside["ppu"] - 36) < 1e-6
    assert abs(annotate.scale_at(doc, 0, [(100, 100)])["ppu"] - 18) < 1e-6
