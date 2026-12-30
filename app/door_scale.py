"""A sheet's scale checked against its doors (chief's second pass, item
7; Dec 30 2026).

Estimators check each sheet against a door they know - a 3'-0" leaf -
before they trust a scale. A door swing is drawn as a quarter circle
whose radius is the leaf's width, so the swings on a plan, measured at
the sheet's scale, should come out at the widths doors are made in. When
they come out at 6'-0" or 1'-6", the scale is off (a half-size print, or
the wrong scale read), and every length and area on the sheet with it.

    check(page, per_ft) -> {"verdict": "verified" | "ok" | "off" | None,
                            "n": doors measured, "width_ft": the usual
                            leaf at this scale, "factor": how far off
                            (measured / nearest leaf), "why": words}

    verified  the usual leaf is 3'-0" within half a percent
    ok        it is a width doors are made in (2'-0" to 4'-0"), within 3%
    off       it is more than 3% from every width doors are made in,
              from at least MIN_DOORS swings ("far" when more than 20%
              off: under about 2'-5" or over 3'-7" for the usual 3'-0")
    None      fewer than MIN_DOORS swings - no verdict either way

The usual leaf is the largest group of swings within 2% of each other
(the most common door on a plan), not the average of all of them, so a
few closet or pair leaves don't move it.
"""
import math

MIN_DOORS = 3
WIDTHS_FT = (2.0, 2 + 4 / 12, 2.5, 2 + 8 / 12, 2 + 10 / 12, 3.0, 3.5, 4.0)
CHECK_FT = 3.0
VERIFIED_TOL = 0.005
OK_TOL = 0.03


def ft_in(ft):
    """3.0 -> 3'-0\"; 2.833 -> 2'-10\"."""
    inches = int(round(ft * 12))
    return f"{inches // 12}'-{inches % 12}\""


def _swing_radii(page):
    """Radii (points) of the quarter-circle swings on the page, whatever
    the scale (autotakeoff's arc reader)."""
    from . import autotakeoff
    out = []
    for _ctr, r, ends, sweep in autotakeoff._swing_arcs(page):
        if len(ends) == 2 and math.radians(70) <= sweep <= math.radians(110):
            out.append(float(r))
    return out


def usual(radii, tol=0.02):
    """(median radius, how many) of the largest group of radii within
    `tol` of each other."""
    rs = sorted(r for r in radii if r > 0)
    best = (None, 0)
    j = 0
    for i, r in enumerate(rs):
        while rs[j] < r * (1 - tol):
            j += 1
        n = i - j + 1
        if n > best[1]:
            grp = rs[j:i + 1]
            best = (grp[len(grp) // 2], n)
    return best


def judge(width_ft, n):
    """The verdict for a usual leaf of `width_ft` from `n` swings."""
    if n < MIN_DOORS or not width_ft:
        return {"verdict": None, "n": n, "width_ft": width_ft,
                "factor": None,
                "why": f"only {n} door swing{'s' if n != 1 else ''} "
                       "to check the scale against"}
    near = min(WIDTHS_FT, key=lambda w: abs(width_ft / w - 1))
    factor = width_ft / near
    if abs(width_ft / CHECK_FT - 1) <= VERIFIED_TOL:
        return {"verdict": "verified", "n": n, "width_ft": width_ft,
                "factor": width_ft / CHECK_FT,
                "why": f"{n} doors measure {ft_in(width_ft)} at this scale "
                       f"(within 0.5% of a 3'-0\" door)"}
    if abs(factor - 1) <= OK_TOL:
        return {"verdict": "ok", "n": n, "width_ft": width_ft,
                "factor": factor,
                "why": f"{n} doors measure {ft_in(width_ft)} at this scale, "
                       "a width doors are made in"}
    k = width_ft / CHECK_FT
    hint = (f" - lengths on this sheet would come out about {k:.1f}x too "
            "long" if k > 1 else f" - lengths on this sheet would come out "
            f"about {1 / k:.1f}x too short") + \
        " (a print at another size, or the wrong scale?)"
    return {"verdict": "off", "n": n, "width_ft": width_ft,
            "far": not 0.8 <= k <= 1.25,
            "factor": width_ft / CHECK_FT,
            "why": f"{n} doors measure {ft_in(width_ft)} at this scale - no "
                   f"door is made that size{hint}"}


def check(page, per_ft):
    """Check the sheet's scale (`per_ft` points per foot) against its door
    swings."""
    try:
        radii = _swing_radii(page)
    except Exception:                                    # noqa: BLE001
        radii = []
    if not per_ft or per_ft <= 0:
        return judge(None, 0)
    # leaves 1'-6" to 6'-0" at this scale, or anything if the scale is
    # far off: the group is found in points, then judged in feet
    r, n = usual(radii)
    return judge(r / per_ft if r else None, n)


def lines(grades):
    """Summary lines for AI Takeoff: {sheet: record} -> [str]."""
    out = []
    for sheet, g in sorted((grades or {}).items()):
        d = (g or {}).get("doors") or {}
        if d.get("verdict") == "verified":
            out.append(f"  - {sheet}: scale verified against doors - "
                       f"{d['why']}")
        elif d.get("verdict") == "off":
            out.append(f"  - {sheet}: scale check against doors failed - "
                       f"{d['why']}")
    return (["Scale checked against doors:"] + out) if out else []
