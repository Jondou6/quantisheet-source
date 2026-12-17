"""Find Turf & Pavement on an aerial photo page (1.1.62, Dec 12): outlines
of lawn, asphalt and concrete drawn as AI suggestions on the Aerial Site
Takeoff groups (Turf, Asphalt paving, Concrete paving). Like every AI
measurement they are dashed with an AI badge and count in no total until
they are accepted in Check Takeoff, where a wrong one is deleted.

What it reads: the photo's colours, and where the USGS photo has it (NAIP
is flown with a near-infrared band) the infrared, which tells growing
plants from everything else far better than green does: living leaves
reflect infrared strongly (NDVI = (NIR - red) / (NIR + red)).

    lawn       plants (infrared, else green) with a smooth texture; trees
               and shrubs are rough and are left out
    asphalt    grey (little colour) and darker
    concrete   grey and light

Known limits, said in the window: flat roofs look like paving (delete
those suggestions, or they are drawn over the building), shade hides what
is under it, parked cars cut holes in a lot (the outline is still the lot,
holes smaller than a parking stall are filled), and painted stripes and
curbs are too thin for a 1-2 ft photo: trace those yourself.

numpy and OpenCV only; the web version runs this same code in the browser.
"""
import math

import numpy as np

KINDS = {
    "turf": ("Turf", (0.2, 0.7, 0.2)),
    "asphalt": ("Asphalt paving", (0.25, 0.25, 0.30)),
    "concrete": ("Concrete paving", (0.62, 0.62, 0.58)),
}
MIN_SF = {"turf": 300.0, "asphalt": 1500.0, "concrete": 400.0}
HOLE_SF = 360.0                  # a hole smaller than 2 stalls is filled
MAX_EACH = 30                    # outlines per kind (the biggest)
METHOD = "AI takeoff: aerial site (review)"


def _cv():
    import cv2
    return cv2


def decode(data):
    """PNG/JPEG bytes -> HxWx3 uint8 RGB."""
    cv2 = _cv()
    a = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if a is None:
        raise ValueError("That photo couldn't be read.")
    return a[:, :, ::-1].copy()


ROOF_GRAY = 228      # brighter than this is white roof, not paving
CONCRETE_GAP = 28   # concrete is this much lighter than the median paving


def classify(rgb, ft_per_px, fc=None):
    """{kind: HxW bool} for turf, asphalt and concrete. `fc` is the false
    colour photo of the same place (NIR, red, green), or None."""
    cv2 = _cv()
    a = rgb.astype(np.float32)
    r, g, b = a[:, :, 0], a[:, :, 1], a[:, :, 2]
    mx = a.max(axis=2)
    mn = a.min(axis=2)
    sat = (mx - mn) / np.maximum(mx, 1.0)
    if fc is not None and fc.shape[:2] == rgb.shape[:2]:
        nir = fc[:, :, 0].astype(np.float32)
        red = fc[:, :, 1].astype(np.float32)
        ndvi = (nir - red) / np.maximum(nir + red, 1.0)
        veg = ndvi > 0.18
        not_veg = ndvi < 0.08
    else:
        exg = (2 * g - r - b) / np.maximum(r + g + b, 1.0)
        veg = (exg > 0.05) & (g >= r)
        not_veg = exg < 0.03
    gray = (0.299 * r + 0.587 * g + 0.114 * b)
    k = max(3, int(round(6.0 / max(ft_per_px, 0.1))) | 1)
    m1 = cv2.blur(gray, (k, k))
    m2 = cv2.blur(gray * gray, (k, k))
    tex = np.sqrt(np.maximum(m2 - m1 * m1, 0))
    lit = mx >= 40                                    # not deep shade
    turf = veg & (tex < 16) & lit
    # Paving is grey and not plant. Near-white is roof (flat white roofs
    # are the biggest thing on most commercial sites), so it's left out.
    pave = not_veg & (sat < 0.22) & lit & (gray < ROOF_GRAY)
    # Real photos vary a lot in brightness (faded asphalt in a bright NAIP
    # summer photo is lighter than new concrete in a dull one), so asphalt
    # and concrete are judged against this photo's own paving: most paved
    # area on a site is asphalt, and concrete reads clearly lighter.
    split = 135.0
    sample = gray[pave & (gray >= 70)]
    if sample.size >= 500:
        split = float(np.median(sample)) + CONCRETE_GAP
    asphalt = pave & (gray < split)
    concrete = pave & (gray >= split)
    return {"turf": turf, "asphalt": asphalt, "concrete": concrete}


def _clean(mask, ft_per_px):
    cv2 = _cv()
    m = mask.astype(np.uint8) * 255
    k = max(3, int(round(3.0 / max(ft_per_px, 0.1))) | 1)
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, ker)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, ker)
    return m


def _signed(pts):
    s = 0.0
    n = len(pts)
    for i in range(n):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % n]
        s += x0 * y1 - x1 * y0
    return s / 2.0


def keyhole(outer, hole):
    """One ring that is `outer` with `hole` cut out, joined by a slit of
    no width at their closest points: its shoelace area is outer - hole, so
    every takeoff tool (desktop and web) measures it right."""
    if _signed(outer) * _signed(hole) > 0:
        hole = hole[::-1]
    best = None
    for i, p in enumerate(outer):
        for j, q in enumerate(hole):
            d = (p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2
            if best is None or d < best[0]:
                best = (d, i, j)
    _d, i, j = best
    return (list(outer[:i + 1]) + list(hole[j:]) + list(hole[:j + 1]) +
            list(outer[i:]))


def outlines(mask, ft_per_px, min_sf, hole_sf=HOLE_SF, limit=MAX_EACH):
    """[(pts in pixels, area in SF)] of the mask's pieces, biggest first."""
    cv2 = _cv()
    m = _clean(mask, ft_per_px)
    sf_px = ft_per_px * ft_per_px
    found = cv2.findContours(m, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    cs, hier = found[-2], found[-1]
    if hier is None:
        return []
    hier = hier[0]
    eps = max(1.0, 1.5 / ft_per_px)
    out = []
    for i, c in enumerate(cs):
        if hier[i][3] != -1:                      # a hole: done with its outer
            continue
        a = cv2.contourArea(c) * sf_px
        if a < min_sf:
            continue
        ring = [(float(x), float(y)) for x, y in
                cv2.approxPolyDP(c, eps, True)[:, 0, :]]
        if len(ring) < 3:
            continue
        area = abs(_signed(ring))
        ch = hier[i][2]
        while ch != -1:
            h = cs[ch]
            ha = cv2.contourArea(h) * sf_px
            if ha >= hole_sf:
                hr = [(float(x), float(y)) for x, y in
                      cv2.approxPolyDP(h, eps, True)[:, 0, :]]
                if len(hr) >= 3:
                    ring = keyhole(ring, hr)
                    area -= abs(_signed(hr))
            ch = hier[ch][0]
        area *= sf_px
        if area >= min_sf:
            out.append((ring, area))
    out.sort(key=lambda t: -t[1])
    return out[:limit]


def find(rgb, ft_per_px, fc=None, kinds=("turf", "asphalt", "concrete")):
    """[{kind, group, color, pts (pixels), area (SF)}] on the photo."""
    masks = classify(rgb, ft_per_px, fc)
    res = []
    for k in kinds:
        if k not in masks:
            continue
        group, color = KINDS[k]
        for pts, area in outlines(masks[k], ft_per_px, MIN_SF[k]):
            res.append({"kind": k, "group": group, "color": color,
                        "pts": pts, "area": area})
    return res


def summary(found, infrared, web=False):
    """'Found 3 turf (12,400 SF), 2 asphalt ... ' for the window."""
    by = {}
    for f in found:
        n, a = by.get(f["group"], (0, 0.0))
        by[f["group"]] = (n + 1, a + f["area"])
    if not by:
        return ("Nothing found to suggest on this photo. Measure the site "
                "with the buttons instead.")
    parts = [f"{n} {g.lower()} ({a:,.0f} SF)" for g, (n, a) in by.items()]
    how = ("the photo's infrared and colours" if infrared else
           "the photo's colours (no infrared for this photo: less sure)")
    if web:
        return ("Found " + ", ".join(parts) + f", from {how}. Untick roofs, "
                "shade and anything else that isn't the item; the ticked "
                "ones become measurements.")
    return ("Suggested " + ", ".join(parts) + f", from {how}. They count "
            "only when accepted in Check Takeoff: delete roofs, shade and "
            "anything else that isn't the item.")


# ------------------------------------------------------- the PDF page
def photo_of(doc, pno):
    """(rgb array, image rect on the page, image xref) of an aerial page's
    photo: its biggest image with no transparency (site layers drawn over
    it are transparent), or None."""
    import fitz
    page = doc[pno]
    best = None
    for info in page.get_image_info(xrefs=True):
        x = info.get("xref") or 0
        if not x:
            continue
        r = fitz.Rect(info["bbox"])
        try:
            smask = doc.xref_get_key(x, "SMask")[0] != "null"
        except Exception:                                 # noqa: BLE001
            smask = False
        if smask:
            continue
        if best is None or r.get_area() > best[1].get_area():
            best = (x, r)
    if best is None:
        return None
    pix = fitz.Pixmap(doc, best[0])
    if pix.n - pix.alpha != 3:
        pix = fitz.Pixmap(fitz.csRGB, pix)
    if pix.alpha:
        pix = fitz.Pixmap(pix, 0)
    a = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width,
                                                     3).copy()
    return a, best[1], best[0]


def page_marks(pno, found, img_rect, w_px, h_px, ft_per_px):
    """The suggestions as add_polygon marks on page `pno` (page coords)."""
    sx = img_rect.width / float(w_px)
    sy = img_rect.height / float(h_px)
    out = []
    for f in found:
        pts = [[img_rect.x0 + x * sx, img_rect.y0 + y * sy]
               for x, y in f["pts"]]
        c = list(f["color"])
        out.append((pno, "add_polygon", {
            "pts": pts, "color": c, "fill": c, "opacity": 0.3,
            "label": f"{f['group']}: {f['area']:,.0f} sq ft (AI)",
            "measure": {"type": "area", "value": round(f["area"], 4),
                        "unit": "sq ft", "group": f["group"],
                        "method": METHOD}}))
    return out


def is_aerial(doc, pno):
    """True on a page made from an aerial photo (its scale record has a
    place on the map or an 'aerial' name; as roof_ui.is_aerial_page, with
    no Qt, for the web)."""
    from . import annotate
    try:
        sc = (annotate.read_scales(doc) or {}).get(pno) or {}
    except Exception:                                     # noqa: BLE001
        return False
    return isinstance(sc, dict) and ("geo" in sc or str(
        sc.get("name", "")).lower().startswith("aerial"))


def ft_per_px_of(doc, pno, img_rect, w_px):
    """Feet per photo pixel from the page's scale (points per foot)."""
    from . import annotate
    sc = (annotate.read_scales(doc) or {}).get(pno) or {}
    ppu = sc.get("ppu") if isinstance(sc, dict) else None
    if not ppu or sc.get("unit") not in ("ft", None):
        return None
    pts_per_px = img_rect.width / float(w_px)
    return pts_per_px / float(ppu)


def geo_box(doc, pno, img_rect):
    """(lat, lon, width_ft, height_ft) of a USGS photo page (for its
    infrared), or None when the page has no place on the map."""
    from . import annotate
    sc = (annotate.read_scales(doc) or {}).get(pno) or {}
    geo = sc.get("geo") if isinstance(sc, dict) else None
    ppu = sc.get("ppu") if isinstance(sc, dict) else None
    if not geo or not ppu:
        return None
    try:
        lat, lon = float(geo["lat"]), float(geo["lon"])
    except (KeyError, TypeError, ValueError):
        return None
    if not (math.isfinite(lat) and math.isfinite(lon)):
        return None
    return lat, lon, img_rect.width / ppu, img_rect.height / ppu


def find_on_page(doc, pno, fc=None):
    """(marks, found, rgb) for an aerial page; raises ValueError when the
    page has no photo or no scale in feet."""
    got = photo_of(doc, pno)
    if got is None:
        raise ValueError("This page has no photo. Use Aerial Photo Page "
                         "first.")
    rgb, rect, _x = got
    h_px, w_px = rgb.shape[:2]
    fpp = ft_per_px_of(doc, pno, rect, w_px)
    if not fpp:
        raise ValueError("This page has no scale in feet. Aerial Photo "
                         "Page sets it; for a photo file, calibrate first.")
    if fc is not None and fc.shape[:2] != rgb.shape[:2]:
        _cv2 = _cv()
        fc = _cv2.resize(fc, (w_px, h_px), interpolation=_cv2.INTER_LINEAR)
    found = find(rgb, fpp, fc)
    return page_marks(pno, found, rect, w_px, h_px, fpp), found, rgb
