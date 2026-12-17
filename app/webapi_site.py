"""Aerial Site Takeoff on the web, iPhone, iPad and Android (web-site.js,
Dec 12): the desktop's own code (aerial.py, sitetakeoff.py,
aerial_find.py) run in the browser through webapi.call.

The browser itself fetches the USGS photo (and its infrared) and the
address lookup; these calls only build the photo page, read it, find the
turf and paving on it, and work out the quantities. The job PDF never
leaves the device.

    site_photo_page {photo, lat, lon, width_ft, height_ft, matched?,
                     path?, out}          the photo as a page at real feet,
                                          added at the end of the job (or a
                                          new PDF when no job is open)
    site_page   {path, page}             is it an aerial page; its scale
                                          and where it is on the map (for
                                          the infrared)
    site_find   {path, page, fc?}        turf, asphalt and concrete
                                          outlines in PDF space (y up), to
                                          tick and add as takeoff
    site_quantities {path, scopes?, params?}
    site_add    {path, out, scopes?, params?}   linked estimate lines
    site_export {path, out, scopes?, params?}   the Excel workbook
"""
import os

from . import webapi
from .dmoney import c2 as _c2


def _rows(path, scopes, params):
    from . import estimate, sitetakeoff as st
    if not path:                       # no job yet: the lists only
        return [], []
    doc = webapi._open(path)
    try:
        g = estimate.lines(doc)
        return g, st.rows(g, scopes, params)
    finally:
        doc.close()


def site_photo_page(photo, lat, lon, width_ft, height_ft=None, matched="",
                    out="/job/site.pdf", path=None):
    """(`height_ft` and `matched` are for the page's caller; the photo's
    own size gives the height.)"""
    import fitz
    from . import aerial
    if not os.path.isfile(photo):
        raise ValueError("No photo to add.")
    with open(photo, "rb") as f:
        data = f.read()
    pix = fitz.Pixmap(data)
    w_px = pix.width
    width_ft = float(width_ft)
    if not (10 <= width_ft <= 20000) or w_px < 50:
        raise ValueError("That photo's size isn't right.")
    mpp = width_ft * 0.3048 / w_px
    if path and os.path.isfile(path):
        doc = webapi._raw(path)
    else:
        doc = fitz.open()
    try:
        note = aerial.NAIPSource.note_for(width_ft / w_px)
        pno = aerial.add_aerial_page_from(
            doc, data, mpp, float(lat), float(lon),
            aerial.NAIPSource.name, aerial.NAIPSource.credit, note=note)
        ft_per_px = mpp / 0.3048
        got = webapi._save(doc, out)
        got.update({"page": pno, "pages": doc.page_count,
                    "ppu": 0.75 / ft_per_px, "unit": "ft",
                    "name": f"aerial {ft_per_px:.3f} ft/px"})
        return got
    finally:
        doc.close()


def site_page(path, page):
    from . import aerial_find, annotate
    doc = webapi._raw(path)
    try:
        page = int(page)
        if not 0 <= page < doc.page_count:
            raise ValueError("No such page.")
        out = {"aerial": bool(aerial_find.is_aerial(doc, page)), "page": page}
        if not out["aerial"]:
            return out
        sc = (annotate.read_scales(doc) or {}).get(page) or {}
        out.update({"ppu": sc.get("ppu"), "unit": sc.get("unit"),
                    "name": sc.get("name", "")})
        got = aerial_find.photo_of(doc, page)
        if got is None:
            return out
        rgb, rect, _x = got
        h_px, w_px = rgb.shape[:2]
        out.update({"w_px": w_px, "h_px": h_px,
                    "ft_per_px": aerial_find.ft_per_px_of(doc, page, rect,
                                                          w_px)})
        box = aerial_find.geo_box(doc, page, rect)
        if box:
            out.update({"lat": box[0], "lon": box[1], "width_ft": box[2],
                        "height_ft": box[3]})
        return out
    finally:
        doc.close()


def site_find(path, page, fc=None):
    from . import aerial_find
    doc = webapi._raw(path)
    try:
        page = int(page)
        fca = None
        if fc and os.path.isfile(fc):
            with open(fc, "rb") as f:
                try:
                    fca = aerial_find.decode(f.read())
                except ValueError:
                    fca = None
        marks, found, _rgb = aerial_find.find_on_page(doc, page, fca)
        inv = ~doc[page].transformation_matrix
        out = []
        for (_p, _k, pl), f in zip(marks, found):
            import fitz
            pts = [list(fitz.Point(x, y) * inv) for x, y in pl["pts"]]
            out.append({"group": f["group"], "kind": f["kind"],
                        "color": list(f["color"]), "area": f["area"],
                        "pts": [[_c2(x), _c2(y)] for x, y in pts]})
        return {"found": out,
                "summary": aerial_find.summary(found, fca is not None,
                                              web=True),
                "infrared": fca is not None,
                "page_w": doc[page].rect.width,
                "page_h": doc[page].rect.height}
    finally:
        doc.close()


def site_quantities(path=None, scopes=None, params=None):
    from . import sitetakeoff as st
    g, rs = _rows(path, scopes, params)
    return {"rows": [{k: r[k] for k in ("scope", "scope_name", "desc", "qty",
                                         "unit", "group", "measured",
                                         "measured_unit", "csi",
                                         "formula")} for r in rs],
            "measured": st.measured_table(g), "problems": st.problems(g),
            "params": st.clean_params(params),
            "param_info": {k: list(v) for k, v in st.PARAMS.items()},
            "scopes": [list(s) for s in st.SCOPES],
            "items": [{"key": k, "name": n, "measure": m, "tip": t,
                       "color": list(c)}
                      for k, n, m, c, _s, t in st.ITEMS]}


def site_add(path, out, scopes=None, params=None):
    from . import sitetakeoff as st
    _g, rs = _rows(path, scopes, params)
    if not rs:
        raise ValueError("Nothing measured as a site item yet.")
    doc = webapi._raw(path)
    try:
        ids, upd = st.add_to_estimate(doc, rs)
        got = webapi._save(doc, out)
        got.update({"added": ids, "updated": upd})
        return got
    finally:
        doc.close()


def site_export(path, out, scopes=None, params=None):
    from . import sitetakeoff as st
    g, rs = _rows(path, scopes, params)
    if not rs:
        raise ValueError("Nothing measured as a site item yet.")
    st.export(out, rs, st.measured_table(g))
    return {"out": out, "rows": len(rs)}


CALLS = {"site_photo_page": site_photo_page, "site_page": site_page,
         "site_find": site_find, "site_quantities": site_quantities,
         "site_add": site_add, "site_export": site_export}
