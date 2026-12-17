"""Electrical and ductwork calculators (Dec 12: estimators expect
these and QuantiSheet's Calculators didn't have them).

Plain math, no Qt (calculators_ui.py ElectricalTab and DuctTab are the
forms). The tables are the National Electrical Code's (2023 edition):
conductor sizes and areas from Chapter 9 Tables 5 and 8, conduit areas
from Chapter 9 Table 4, the fill limits from Table 1 and ampacities from
Table 310.16 (75 C column, not more than three current-carrying
conductors, 30 C ambient). They are for estimating: the engineer of
record and the local code decide.

  voltage_drop(size, metal, amps, length_ft, volts, phase)
  wire_for_load(amps, length_ft, volts, phase, metal, max_drop_pct)
  conduit_fill(kind, wires=[(size, count), ...], trade_size=None)
  duct(w_in, h_in, length_ft, ...)   sheet metal pounds, gauge, liner
"""
import math

# AWG / kcmil, smallest to largest
SIZES = ("14", "12", "10", "8", "6", "4", "3", "2", "1", "1/0", "2/0",
         "3/0", "4/0", "250", "300", "350", "400", "500", "600", "750")

# circular mils (NEC Chapter 9 Table 8)
CMIL = {"14": 4110, "12": 6530, "10": 10380, "8": 16510, "6": 26240,
        "4": 41740, "3": 52620, "2": 66360, "1": 83690, "1/0": 105600,
        "2/0": 133100, "3/0": 167800, "4/0": 211600, "250": 250000,
        "300": 300000, "350": 350000, "400": 400000, "500": 500000,
        "600": 600000, "750": 750000}

# K: ohm-cmil per foot, uncoated, at 75 C
K = {"copper": 12.9, "aluminum": 21.2}

# Table 310.16, 75 C column (THWN, THHN wet/dry rated 75 C, XHHW)
AMPS_75 = {
    "copper": {"14": 20, "12": 25, "10": 35, "8": 50, "6": 65, "4": 85,
               "3": 100, "2": 115, "1": 130, "1/0": 150, "2/0": 175,
               "3/0": 200, "4/0": 230, "250": 255, "300": 285, "350": 310,
               "400": 335, "500": 380, "600": 420, "750": 475},
    "aluminum": {"12": 20, "10": 30, "8": 40, "6": 50, "4": 65, "3": 75,
                 "2": 90, "1": 100, "1/0": 120, "2/0": 135, "3/0": 155,
                 "4/0": 180, "250": 205, "300": 230, "350": 250, "400": 270,
                 "500": 310, "600": 340, "750": 385}}

# 240.4(D): small conductors' overcurrent limit
SMALL_LIMIT = {"copper": {"14": 15, "12": 20, "10": 30},
               "aluminum": {"12": 15, "10": 25}}

# THHN / THWN-2 conductor area, sq in (Chapter 9 Table 5)
THHN_AREA = {"14": 0.0097, "12": 0.0133, "10": 0.0211, "8": 0.0366,
             "6": 0.0507, "4": 0.0824, "3": 0.0973, "2": 0.1158,
             "1": 0.1562, "1/0": 0.1855, "2/0": 0.2223, "3/0": 0.2679,
             "4/0": 0.3237, "250": 0.3970, "300": 0.4608, "350": 0.5242,
             "400": 0.5863, "500": 0.7073, "600": 0.8676, "750": 1.0496}

TRADE_SIZES = ("1/2", "3/4", "1", "1-1/4", "1-1/2", "2", "2-1/2", "3",
               "3-1/2", "4")

# total internal area, sq in (Chapter 9 Table 4)
CONDUIT_AREA = {
    "EMT": dict(zip(TRADE_SIZES, (0.304, 0.533, 0.864, 1.496, 2.036, 3.356,
                                  5.858, 8.846, 11.545, 14.753))),
    "PVC Schedule 40": dict(zip(TRADE_SIZES, (0.285, 0.508, 0.832, 1.453,
                                              1.986, 3.291, 4.695, 7.268,
                                              9.737, 12.554))),
    "Rigid (RMC)": dict(zip(TRADE_SIZES, (0.314, 0.549, 0.887, 1.526,
                                          2.071, 3.408, 4.866, 7.499,
                                          10.010, 12.882))),
}


def _pos(v, name, allow_zero=False):
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise ValueError(f"{name}: not a number")
    if not math.isfinite(f) or f < 0 or (f == 0 and not allow_zero):
        raise ValueError(f"{name}: must be more than 0")
    return f


def _phase_mult(phase):
    if str(phase) in ("3", "three", "3-phase"):
        return math.sqrt(3)
    if str(phase) in ("1", "single", "1-phase", "dc"):
        return 2.0
    raise ValueError("phase: 1 or 3")


def _metal(metal):
    m = str(metal).lower()
    if m.startswith("al"):
        return "aluminum"
    if m.startswith("cu") or m.startswith("co"):
        return "copper"
    raise ValueError("metal: copper or aluminum")


def ampacity(size, metal="copper"):
    """What a conductor may carry: the 75 C ampacity, held to 240.4(D)
    for the small sizes. None when there's no such size in that metal."""
    metal = _metal(metal)
    a = AMPS_75[metal].get(str(size))
    if a is None:
        return None
    return min(a, SMALL_LIMIT[metal].get(str(size), a))


def voltage_drop(size, metal, amps, length_ft, volts, phase=1, sets=1):
    """Voltage drop over a one-way run: VD = M x K x I x L / (CM x sets),
    M = 2 (single phase) or 1.732 (three phase). Returns {volts, pct,
    at_load, ampacity, ok_ampacity}."""
    size = str(size)
    if size not in CMIL:
        raise ValueError(f"size: {size} isn't a wire size")
    metal = _metal(metal)
    i = _pos(amps, "amps")
    L = _pos(length_ft, "length")
    v = _pos(volts, "volts")
    n = int(_pos(sets, "parallel sets"))
    vd = _phase_mult(phase) * K[metal] * i * L / (CMIL[size] * n)
    amp = ampacity(size, metal)
    return {"volts": vd, "pct": vd / v * 100, "at_load": v - vd,
            "ampacity": (amp or 0) * n,
            "ok_ampacity": amp is not None and amp * n >= i}


def wire_for_load(amps, length_ft, volts, phase=1, metal="copper",
                  max_drop_pct=3.0):
    """The smallest wire that carries the load (75 C) and keeps the drop
    at or under max_drop_pct. {size, by ('ampacity' or 'voltage drop'),
    drop: voltage_drop(...), smallest_for_amps} or ValueError when even
    750 kcmil won't do (run parallel sets)."""
    metal = _metal(metal)
    i = _pos(amps, "amps")
    limit = _pos(max_drop_pct, "allowed drop")
    by_amps = None
    for s in SIZES:
        a = ampacity(s, metal)
        if a is not None and a >= i:
            by_amps = s
            break
    if by_amps is None:
        raise ValueError(f"{i:g} A is more than one 750 kcmil {metal} "
                         "conductor carries: run parallel sets")
    for s in SIZES[SIZES.index(by_amps):]:
        d = voltage_drop(s, metal, i, length_ft, volts, phase)
        if d["pct"] <= limit + 1e-9:
            return {"size": s, "by": "ampacity" if s == by_amps else
                    "voltage drop", "drop": d, "smallest_for_amps": by_amps}
    raise ValueError(f"No single conductor keeps the drop under {limit:g}% "
                     f"over {float(length_ft):g} ft: run parallel sets or "
                     "raise the voltage")


def fill_limit(n_wires):
    """Chapter 9 Table 1: 53% for one wire, 31% for two, 40% for more."""
    return 0.53 if n_wires == 1 else 0.31 if n_wires == 2 else 0.40


def conduit_fill(kind, wires, trade_size=None):
    """wires: [(size, count), ...] of THHN / THWN-2. With trade_size, how
    full that conduit is; without it, the smallest that holds them.
    {trade_size, wire_area, conduit_area, pct, limit_pct, ok, count}."""
    if kind not in CONDUIT_AREA:
        raise ValueError(f"conduit: {kind}?")
    total, n = 0.0, 0
    for size, count in wires:
        size = str(size)
        if size not in THHN_AREA:
            raise ValueError(f"size: {size} isn't a wire size")
        c = int(_pos(count, "wires", allow_zero=True))
        total += THHN_AREA[size] * c
        n += c
    if n == 0:
        raise ValueError("Add at least one wire")
    limit = fill_limit(n)
    areas = CONDUIT_AREA[kind]
    sizes = [trade_size] if trade_size else list(TRADE_SIZES)
    for t in sizes:
        if t not in areas:
            raise ValueError(f"trade size: {t}?")
        pct = total / areas[t]
        if trade_size or pct <= limit:
            return {"trade_size": t, "wire_area": total,
                    "conduit_area": areas[t], "pct": pct * 100,
                    "limit_pct": limit * 100, "ok": pct <= limit + 1e-9,
                    "count": n}
    raise ValueError(f"These {n} wires need more than 4\" {kind}: split "
                     "the run")


# ----------------------------------------------------------- ductwork
# SMACNA low-pressure (2" w.g.) rectangular duct, galvanized: gauge by
# the larger side, and pounds per square foot of sheet
DUCT_GAUGES = ((12, 26, 0.906), (30, 24, 1.156), (54, 22, 1.406),
               (84, 20, 1.656), (9999, 18, 2.156))


def duct_gauge(larger_in):
    for limit, ga, lb in DUCT_GAUGES:
        if larger_in <= limit:
            return ga, lb
    return DUCT_GAUGES[-1][1:]


def duct(w_in, h_in, length_ft, shape="rect", seams_pct=15.0,
         liner=False, wrap=False, joint_ft=5.0):
    """Sheet metal for a duct run: {sf, lb, gauge, lb_sf, joints,
    liner_sf, wrap_sf, perimeter_ft}. `shape` "round" takes w_in as the
    diameter. seams_pct adds the seams, laps and joints to the sheet."""
    W = _pos(w_in, "width")
    L = _pos(length_ft, "length")
    if shape == "round":
        per = math.pi * W / 12
        big = W
    else:
        H = _pos(h_in, "height")
        per = 2 * (W + H) / 12
        big = max(W, H)
    ga, lbsf = duct_gauge(big)
    sf = per * L * (1 + _pos(seams_pct, "seams", True) / 100)
    joint = _pos(joint_ft, "joint spacing")
    return {"perimeter_ft": per, "sf": sf, "lb": sf * lbsf, "gauge": ga,
            "lb_sf": lbsf, "joints": math.ceil(round(L / joint, 9)),
            "liner_sf": per * L if liner else 0.0,
            # 1-1/2" duct wrap: measured on its outside face
            "wrap_sf": ((math.pi * (W + 3) / 12 if shape == "round" else
                         per + 8 * 1.5 / 12) * L) if wrap else 0.0}
