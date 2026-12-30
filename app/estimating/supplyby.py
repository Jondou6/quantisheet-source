"""Who supplies it? (gap 17, Dec 29)

Some items on a bid come with another item or from the owner: dampers
ship with the air handlers, a VFD with the pump, a curb with the rooftop
unit, an ATS with the generator; the owner buys the kitchen equipment and
the contractor sets it. Priced twice, the bid is high; priced by nobody,
it's a hole. This finds them as procurement questions, before the bid:

1. Owner or others furnish it - the sheets say "OFCI", "OFOI", "owner
   furnished", "furnished by owner", "by owner", "N.I.C." next to an
   item. If the estimate prices that item, the money at stake is shown.
2. It may come with the equipment - the sheets (or the estimate) show the
   equipment, and the estimate prices the part on its own line, or the
   sheets show the part with no word on who furnishes it.

No AI; each question quotes the sheet's words or names the estimate
line.

    questions(doc, sheets=None) -> [{"kind": "owner" | "with equipment",
        "item", "with", "question", "reason", "sheets", "pages",
        "amount" (Decimal: what the estimate carries for it), "quote"}]
    rfi_findings(plans) -> rfi_finder findings (Find RFIs & Questions)
"""
import logging
import re

from decimal import Decimal

from ..dmoney import c2 as _c2

log = logging.getLogger(__name__)

OWNER = re.compile(
    r"\b(O\.?F\.?C\.?I\.?|O\.?F\.?O\.?I\.?|OWNER[- ]FURNISHED|"
    r"FURNISHED BY (?:THE )?OWNER|PROVIDED BY (?:THE )?OWNER|"
    r"BY (?:THE )?OWNER|SUPPLIED BY (?:THE )?OWNER|"
    r"OWNER (?:TO )?(?:FURNISH|PROVIDE|SUPPLY)|"
    r"FURNISHED BY OTHERS|SUPPLIED BY OTHERS|"
    r"FURNISHED WITH (?:THE )?(?:UNIT|EQUIPMENT)|"
    r"(?:FACTORY|UNIT)[- ]MOUNTED|SHIPPED LOOSE)\b", re.I)

# equipment: (words that mean it, [(part, words that mean the part)])
WITH = {
    "air handler / rooftop unit": (
        ("air handler", "air handling unit", "ahu", "rtu",
         "rooftop unit", "roof top unit", "packaged unit", "makeup air",
         "make-up air", "mau", "doas"),
        [("dampers", ("damper",)),
         ("roof curb", ("roof curb", "equipment curb", "curb adapter")),
         ("VFD", ("vfd", "variable frequency drive",
                  "variable speed drive")),
         ("economizer", ("economizer",)),
         ("duct smoke detector", ("duct detector", "duct smoke detector")),
         ("filters", ("filter",)),
         ("unit controls / thermostat", ("thermostat",
                                         "unit controller")),
         ("starter / disconnect", ("starter", "unit disconnect"))]),
    "pump": (
        ("pump",),
        [("VFD", ("vfd", "variable frequency drive")),
         ("starter", ("starter",)),
         ("suction diffuser", ("suction diffuser",)),
         ("inertia base", ("inertia base",))]),
    "boiler / chiller": (
        ("boiler", "chiller"),
        [("controls", ("boiler control", "chiller control",
                       "control panel")),
         ("flow switch", ("flow switch",)),
         ("VFD", ("vfd",))]),
    "generator": (
        ("generator", "genset"),
        [("automatic transfer switch", ("ats", "transfer switch")),
         ("enclosure", ("enclosure",)),
         ("fuel tank", ("sub-base tank", "belly tank", "fuel tank"))]),
    "kitchen hood": (
        ("kitchen hood", "exhaust hood", "type i hood", "type 1 hood"),
        [("fire suppression", ("fire suppression", "ansul",
                               "suppression system")),
         ("exhaust fan", ("exhaust fan", "upblast fan"))]),
    "overhead door": (
        ("overhead door", "coiling door", "rolling door", "sectional door"),
        [("operator", ("operator", "door opener"))]),
    "fan coil / heat pump": (
        ("fan coil", "heat pump", "vrf", "mini split", "mini-split"),
        [("thermostat", ("thermostat",)),
         ("condensate pump", ("condensate pump",)),
         ("line set", ("line set", "lineset"))]),
    "water heater": (
        ("water heater",),
        [("expansion tank", ("expansion tank",)),
         ("recirculation pump", ("recirc pump", "recirculation pump"))]),
}
_SHORT = {"ahu", "rtu", "mau", "doas", "vfd", "ats", "vrf"}


def _word_in(text, w):
    """`w` as a whole word (or the start of one, for longer words)."""
    w = w.lower()
    if w in _SHORT or len(w) <= 4:
        return re.search(r"(?<![a-z0-9])" + re.escape(w) + r"s?(?![a-z0-9])",
                         text) is not None
    return re.search(r"(?<![a-z0-9])" + re.escape(w), text) is not None


def _estimate(doc):
    """[(desc lower, total Decimal, desc)] - every priced line."""
    from .. import estimate_export
    try:
        return [(f"{x['desc']}".lower(), x["total"], x["desc"])
                for x in estimate_export.collect(doc)]
    except Exception:                                     # noqa: BLE001
        log.warning("estimate unavailable", exc_info=True)
        return []


def _sheets(doc):
    from ..ai import rfi_finder
    try:
        return rfi_finder.gather(doc, "plans")
    except Exception:                                     # noqa: BLE001
        return []


def _label(i, num):
    return num or f"p. {i + 1}"


def _owner_lines(plans):
    """[(page, sheet, line, words before the phrase)]"""
    out, seen = [], set()
    for i, num, _t, text in plans:
        for raw in text.splitlines():
            line = " ".join(raw.split())
            m = OWNER.search(line)
            if not m:
                continue
            key = line.upper()[:120]
            if key in seen:
                continue
            seen.add(key)
            item = line[:m.start()].strip(" -:,;()") or \
                line[m.end():].strip(" -:,;()")
            out.append((i, num, line[:140], item[:80], m.group(1).upper()))
    return out


def questions(doc, sheets=None):
    plans = sheets if sheets is not None else _sheets(doc)
    est = _estimate(doc) if doc is not None else []
    out = []
    # 1. owner / others furnish it
    for i, num, line, item, phrase in _owner_lines(plans):
        words = [w for w in re.findall(r"[a-z]{4,}", item.lower())
                 if w not in ("with", "from", "unit", "units", "item",
                              "items", "existing", "shall", "will")]
        amount, hit = Decimal("0.00"), []
        for d, total, desc in est:
            if words and sum(1 for w in words if w in d) >= max(
                    1, (len(words) + 1) // 2):
                amount += total
                hit.append(desc)
        unit_mounted = phrase.startswith(("FACTORY", "UNIT", "FURNISHED "
                                          "WITH", "SHIPPED"))
        what = item or "this item"
        if unit_mounted:
            q = (f'{_label(i, num)}: "{line}" - is {what} furnished with '
                 "the equipment, or do we buy it separately?")
        else:
            q = (f'{_label(i, num)}: "{line}" - does the owner furnish '
                 f"{what}? Who receives, stores and installs it, and is "
                 "the install in our contract?")
        if hit:
            q += (f" Our estimate carries {', '.join(hit[:3])} "
                  f"(${_c2(amount):,.2f}).")
        out.append({"kind": "owner", "item": what, "with": "",
                    "question": q, "sheets": _label(i, num), "pages": [i],
                    "amount": amount, "quote": line,
                    "reason": "Procurement: priced twice or by nobody if "
                              "who furnishes it isn't settled."})
    # 2. may come with the equipment
    text_by_page = [(i, num, t.lower()) for i, num, _x, t in plans]
    est_text = " ".join(d for d, _t, _x in est)
    for equip, (ewords, parts) in WITH.items():
        epages = [(i, num) for i, num, t in text_by_page
                  if any(_word_in(t, w) for w in ewords)]
        in_est = any(_word_in(est_text, w) for w in ewords)
        if not epages and not in_est:
            continue
        for part, pwords in parts:
            priced = [(desc, total) for d, total, desc in est
                      if any(_word_in(d, w) for w in pwords) and
                      not any(_word_in(d, w) for w in ewords)]
            ppages = [(i, num) for i, num, t in text_by_page
                      if any(_word_in(t, w) for w in pwords)]
            where = ", ".join(_label(i, n) for i, n in (epages or [])[:4])
            if priced:
                amt = sum((t for _d, t in priced), Decimal("0.00"))
                q = (f"The estimate prices {', '.join(d for d, _t in priced[:3])}"
                     f" (${_c2(amt):,.2f}) on its own"
                     + (f", and {where} show{'s' if len(epages) == 1 else ''}"
                        f" the {equip}" if epages else
                        f", and the estimate has the {equip}") +
                     f". {part[:1].upper() + part[1:]} often ship with the "
                     f"{equip}: ask the {equip} supplier whether theirs "
                     "includes them, so they aren't bought twice.")
                out.append({"kind": "with equipment", "item": part,
                            "with": equip, "question": q,
                            "sheets": where, "pages": [i for i, _n in
                                                       epages[:4]],
                            "amount": amt, "quote": "",
                            "reason": "Procurement: may come with the "
                                      "equipment."})
            elif est and set(ppages) & set(epages):
                # the part and the equipment on the same sheet, and an
                # estimate to check against
                ppages = [p for p in ppages if p in epages]
                pw = ", ".join(_label(i, n) for i, n in ppages[:4])
                q = (f"{pw} show{'s' if len(ppages) == 1 else ''} {part} "
                     f"and {where} show{'s' if len(epages) == 1 else ''} "
                     f"the {equip}. The estimate has no line for {part}: "
                     f"confirm they come with the {equip}, or price them.")
                out.append({"kind": "with equipment", "item": part,
                            "with": equip, "question": q, "sheets": pw,
                            "pages": [i for i, _n in ppages[:4]],
                            "amount": Decimal("0.00"), "quote": "",
                            "reason": "Procurement: may come with the "
                                      "equipment, or nobody prices it."})
    return out


def rfi_findings(plans):
    """The owner-furnished questions for Find RFIs & Questions (it has no
    estimate, so only what the sheets say)."""
    out = []
    for q in questions(None, plans):
        if q["kind"] != "owner" or "OTHERS" in q["quote"].upper():
            continue                 # "by others" is asked already
        out.append({"question": q["question"], "reason": q["reason"],
                    "reference": q["sheets"], "quote": q["quote"],
                    "page": q["pages"][0] if q["pages"] else 0,
                    "page_no": (q["pages"][0] + 1) if q["pages"] else 1,
                    "doc": "plans", "source": "check"})
    return out
