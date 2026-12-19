"""Imperial / Metric for the Calculators (Dec 18, chief for Jon: "fold
these calculators into QuantiSheet").

US Imperial is the default; Metric is a remembered toggle. The math
always stays in feet, inches, pounds and gallons - this module only turns
what a person types into feet (or inches) and turns answers into the
units they read, so numbers never drift by going back and forth.

Plain Python, no Qt: the desktop dialog and the web build (headless, the
same code) share it.
"""
import math
import re

from .dmoney import c2

IMPERIAL, METRIC = "imperial", "metric"
SETTING = "calc_units"

FT_M = 0.3048                  # exact
IN_MM = 25.4                   # exact
SF_M2 = FT_M * FT_M
CF_M3 = FT_M ** 3
CY_M3 = 27 * CF_M3
LB_KG = 0.45359237             # exact
TON_KG = 2000 * LB_KG          # US short ton
GAL_L = 3.785411784            # US gallon, exact


def get():
    """The remembered choice (Imperial unless Metric was picked)."""
    try:
        from . import settings
        return METRIC if settings.get(SETTING) == METRIC else IMPERIAL
    except Exception:                                     # noqa: BLE001
        return IMPERIAL


def remember(mode):
    mode = METRIC if mode == METRIC else IMPERIAL
    try:
        from . import settings
        settings.set(SETTING, mode)
    except Exception:                                     # noqa: BLE001
        pass
    return mode


# ------------------------------------------------------------ typed lengths
_NUM = r"(\d+(?:\.\d*)?|\.\d+)"
_FRAC = r"(?:(\d+)\s*[- ]\s*)?(\d+)\s*/\s*(\d+)"


def _number(t):
    """'12', '12.5', '7/8', '1-1/2', '1 1/2' -> float, or None."""
    t = t.strip()
    m = re.fullmatch(_FRAC, t)
    if m:
        whole = float(m.group(1) or 0)
        b = float(m.group(3))
        if b == 0:
            return None
        return whole + float(m.group(2)) / b
    m = re.fullmatch(_NUM, t)
    return float(m.group(1)) if m else None


def parse_length(text, mode=IMPERIAL, default="ft"):
    """What a person typed -> feet.

    Imperial: 12' 6", 12'-6 1/2", 12 ft 6 in, 12.5 (feet), 150" (inches),
    7/8" ... With default="in" a bare number is inches.
    Metric: 3.8 m, 450 mm, 45 cm; a bare number is metres (or millimetres
    with default="in"). Feet and inch marks still work in Metric.
    Raises ValueError with a plain message."""
    t = str(text if text is not None else "").strip().lower()
    t = t.replace("\u2019", "'").replace("\u2032", "'").replace(
        "\u201d", '"').replace("\u2033", '"').replace("''", '"').replace(",", "")
    if not t:
        return 0.0
    m = re.fullmatch(r"(.+?)\s*(mm|cm|m)", t)
    if m:
        v = _number(m.group(1))
        if v is None:
            raise ValueError(f"{text!r}: not a length")
        return v * {"mm": 0.001, "cm": 0.01, "m": 1.0}[m.group(2)] / FT_M
    m = re.fullmatch(r"(?:(.+?)\s*(?:'|ft|feet|foot))?\s*-?\s*"
                     r"(?:(.+?)\s*(?:\"|in|inch|inches))?", t)
    if m and (m.group(1) is not None or m.group(2) is not None):
        ft = _number(m.group(1)) if m.group(1) is not None else 0.0
        inch = _number(m.group(2)) if m.group(2) is not None else 0.0
        if ft is None or inch is None:
            raise ValueError(f"{text!r}: write it like 12' 6\", 12.5 or 150\"")
        return ft + inch / 12
    v = _number(t)
    if v is None:
        raise ValueError(f"{text!r}: write it like 12' 6\", 12.5 or 150\""
                         if mode != METRIC else
                         f"{text!r}: write it like 3.8 m or 450 mm")
    if mode == METRIC:
        return v * (0.001 if default == "in" else 1.0) / FT_M
    return v / 12 if default == "in" else v


def parse_inches(text, mode=IMPERIAL):
    """A small size (a tile, a thickness): a bare number is inches in
    Imperial and millimetres in Metric. -> inches."""
    return parse_length(text, mode, "in") * 12


def parse_area(text, mode=IMPERIAL):
    """SF in Imperial, m2 in Metric (a bare number) -> SF."""
    t = str(text if text is not None else "").strip().lower().replace(",", "")
    if not t:
        return 0.0
    m = re.fullmatch(_NUM + r"\s*(sf|sq ?ft|ft2|m2|m²|sq ?m)?", t)
    if not m:
        raise ValueError(f"{text!r}: not an area")
    v = float(m.group(1))
    unit = m.group(2) or ("m2" if mode == METRIC else "sf")
    return v / SF_M2 if unit in ("m2", "m²", "sqm", "sq m") else v


# ------------------------------------------------------------ shown answers
def ft_in(ft, sixteenths=False):
    """12.5 -> 12'-6\" (to the nearest inch, or 1/16 with sixteenths)."""
    neg = ft < 0
    ft = abs(ft)
    if sixteenths:
        n = int(round(ft * 12 * 16))
        whole_in, frac = divmod(n, 16)
        feet, inch = divmod(whole_in, 12)
        g = math.gcd(frac, 16) if frac else 16
        f = f" {frac // g}/{16 // g}" if frac else ""
        s = f"{feet}'-{inch}{f}\""
    else:
        n = int(round(ft * 12))
        s = f"{n // 12}'-{n % 12}\""
    return "-" + s if neg else s


def length(ft, mode=IMPERIAL):
    """A length to read: 12'-6\" or 3.81 m."""
    if mode == METRIC:
        return f"{c2(ft * FT_M):,.2f} m"
    return ft_in(ft)


def small(inches, mode=IMPERIAL):
    """A small size to read: 7/8\" or 22 mm."""
    if mode == METRIC:
        mm = round(inches * IN_MM, 1)
        return (f"{mm:,.0f}" if mm == int(mm) else f"{mm:,.1f}") + " mm"
    n = int(round(inches * 16))
    if abs(inches * 16 - n) > 1e-6:
        return f"{inches:g}\""
    whole, frac = divmod(n, 16)
    if not frac:
        return f"{whole}\""
    g = math.gcd(frac, 16)
    f = f"{frac // g}/{16 // g}"
    return (f"{whole}-{f}\"" if whole else f"{f}\"")


def lf(ft, mode=IMPERIAL, dec=0):
    return f"{ft * FT_M:,.{max(dec, 1)}f} m" if mode == METRIC else \
        f"{ft:,.{dec}f} LF"


def area(sf, mode=IMPERIAL, dec=0):
    return f"{sf * SF_M2:,.{max(dec, 1)}f} m²" if mode == METRIC else \
        f"{sf:,.{dec}f} SF"


def volume_cy(cy, mode=IMPERIAL, dec=2):
    return f"{cy * CY_M3:,.{dec}f} m³" if mode == METRIC else \
        f"{cy:,.{dec}f} CY"


def volume_cf(cf, mode=IMPERIAL, dec=1):
    return f"{cf * CF_M3:,.{dec + 1}f} m³" if mode == METRIC else \
        f"{cf:,.{dec}f} CF"


def weight_lb(lb, mode=IMPERIAL, dec=0):
    return f"{lb * LB_KG:,.{dec}f} kg" if mode == METRIC else \
        f"{lb:,.{dec}f} lb"


def tons(t, mode=IMPERIAL, dec=2):
    return f"{t * TON_KG / 1000:,.{dec}f} t" if mode == METRIC else \
        f"{t:,.{dec}f} tons"


def gallons(gal, mode=IMPERIAL, dec=0):
    return f"{gal * GAL_L:,.{dec}f} L" if mode == METRIC else \
        f"{gal:,.{dec}f} gal"


# -------------------------------------------------- the older calculators
# Their math and wording stay as they were; in Metric their answer gets
# the same quantities in metric units beside it (display only).
_SHOW = [
    (r"cubic yards \(CY\)|cubic yards|CY|cy", CY_M3, "m³", 2),
    (r"cu ft|CF|cf", CF_M3, "m³", 3),
    (r"sq ft|SF|sf", SF_M2, "m²", 1),
    (r"LF|lf", FT_M, "m", 1),
    (r"tons", TON_KG / 1000, "t", 2),
    (r"lb", LB_KG, "kg", 0),
    (r"gal", GAL_L, "L", 0),
    (r"ft", FT_M, "m", 2),
]
_QTY = re.compile(r"(?<![\w#.$])(\d[\d,]*(?:\.\d+)?)(</b>)?\s?(" +
                  "|".join(p for p, *_ in _SHOW) + r")(?![\w²³/])")


def metric_beside(html):
    """'5.19 cubic yards (CY)' -> '5.19 cubic yards (CY) [3.97 m³]': every
    quantity with an Imperial unit gets its metric value beside it."""
    def one(m):
        num = float(m.group(1).replace(",", ""))
        unit = m.group(3)
        for pat, k, mu, dec in _SHOW:
            if re.fullmatch(pat, unit):
                return (m.group(0) + f" [{num * k:,.{dec}f} {mu}]")
        return m.group(0)
    return _QTY.sub(one, str(html or ""))


# ------------------------------------------------------------ the converter
LENGTH = [("ft-in", "feet-inches", 1.0), ("ft", "feet", 1.0),
          ("in", "inches", 1 / 12), ("yd", "yards", 3.0),
          ("m", "metres", 1 / FT_M), ("mm", "millimetres", 0.001 / FT_M)]
AREA = [("SF", "square feet", 1.0), ("SY", "square yards", 9.0),
        ("squares", "roofing squares (100 SF)", 100.0),
        ("m²", "square metres", 1 / SF_M2)]
VOLUME = [("CF", "cubic feet", 1.0), ("CY", "cubic yards", 27.0),
          ("gal", "US gallons", GAL_L / 1000 / CF_M3),
          ("m³", "cubic metres", 1 / CF_M3),
          ("L", "litres", 0.001 / CF_M3)]
WEIGHT = [("lb", "pounds", 1.0), ("tons", "US tons (2,000 lb)", 2000.0),
          ("kg", "kilograms", 1 / LB_KG),
          ("t", "metric tonnes", 1000 / LB_KG)]
KINDS = {"length": LENGTH, "area": AREA, "volume": VOLUME, "weight": WEIGHT}


def convert(kind, text, unit):
    """Convert what was typed in `unit` to every unit of `kind`.
    Length accepts feet-inch entry (12' 6") whatever the unit.
    -> [(unit, name, shown)]"""
    table = KINDS[kind]
    k = {u: f for u, _n, f in table}
    if unit not in k:
        raise ValueError(f"{unit!r}: not a {kind} unit")
    t = str(text or "").strip()
    if kind == "length" and re.search(r"['\"]|[a-z]$", t.lower()):
        # feet-inch entry (12' 6") or a unit typed with the number
        base = parse_length(t, IMPERIAL)
    else:
        v = _number(t.replace(",", "")) if t else 0.0
        if v is None:
            raise ValueError(f"{text!r}: not a number")
        base = v * k[unit]
    out = []
    for u, name, f in table:
        val = base / f
        if u == "ft-in":
            shown = ft_in(val, sixteenths=True)
        else:
            shown = f"{val:,.4f}".rstrip("0").rstrip(".") if abs(val) < 1000 \
                else f"{c2(val):,.2f}"
        out.append((u, name, shown))
    return out
