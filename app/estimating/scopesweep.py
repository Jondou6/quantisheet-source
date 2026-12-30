"""Scope sweep (gap 12, Dec 29): work on the drawings with no line in the
estimate, and the reverse - estimate lines nothing on the drawings
mentions.

1. On the drawings, not in the estimate. The words of every sheet are read
   for a list of scope items estimators miss (a blow-off, a tie-in to an
   existing main, riprap, bollards, fire dampers, firestopping, a roof
   curb...). An item is covered when an estimate line, a takeoff group or
   an assembly names it; otherwise it is listed with the sheets it is on,
   how many times, and any quantity the note states ("(3) BOLLARDS",
   "120 LF RIPRAP"), so it can go into the estimate in one click.
2. In the estimate, not on the drawings. Lines typed in or brought from a
   template, starter or cost book (not measured) whose words appear on no
   sheet. General conditions (permits, mobilization, supervision...) are
   left out: they never appear on drawings.

No AI; every finding quotes the sheet's own words. A person can mark a
finding "covered" or "not ours" and it stays that way (kept in the job
PDF, embedded file quantisheet_scope_sweep.json).

    sweep(doc, pages=None) -> {"missing": [finding], "unfound": [finding],
                               "sheets": n}
    add_lines(doc, findings) -> [line ids]
"""
import json
import logging
import re

from .. import embfiles

log = logging.getLogger(__name__)

FILE = "quantisheet_scope_sweep.json"

# name: (CSI division, unit, phrases on a drawing that mean it). Phrases
# are specific enough that a match is real scope, not a stray word.
SCOPE = {
    "Blow-off assembly": ("33", "ea", ("blow-off", "blowoff", "blow off "
                                       "assembly", "blow off valve")),
    "Tie-in to existing main": ("33", "ea", ("tie-in", "tie in to exist",
                                             "connect to existing main",
                                             "connect to exist",
                                             "wet tap", "tapping sleeve")),
    "Riprap": ("31", "sy", ("riprap", "rip-rap", "rip rap")),
    "Thrust block": ("33", "ea", ("thrust block", "thrust blocking",
                                  "reaction block")),
    "Cleanout": ("22", "ea", ("cleanout", "clean-out", "clean out to grade",
                              "c.o. to grade")),
    "Manhole": ("33", "ea", ("manhole", "sanitary mh", "storm mh")),
    "Catch basin / inlet": ("33", "ea", ("catch basin", "curb inlet",
                                          "area drain", "yard drain",
                                          "trench drain")),
    "Erosion control / silt fence": ("31", "lf", ("silt fence",
                                                  "erosion control",
                                                  "inlet protection",
                                                  "construction entrance",
                                                  "straw wattle")),
    "Bollard": ("05", "ea", ("bollard",)),
    "Pavement striping": ("32", "lf", ("striping", "pavement marking",
                                       "parking stripe")),
    "Wheel stop": ("32", "ea", ("wheel stop", "parking bumper",
                                "car stop")),
    "Sawcut and patch": ("02", "lf", ("sawcut", "saw cut", "saw-cut")),
    "Demolition / removal": ("02", "ls", ("remove existing", "demolish",
                                          "demolition", "existing to be "
                                          "removed")),
    "Housekeeping pad": ("03", "ea", ("housekeeping pad", "equipment pad",
                                      "concrete pad")),
    "Core drilling": ("03", "ea", ("core drill", "core-drill", "coring")),
    "Vapor barrier": ("03", "sf", ("vapor barrier", "vapor retarder",
                                   "vapour barrier")),
    "Expansion / control joint": ("03", "lf", ("expansion joint",
                                               "control joint",
                                               "isolation joint")),
    "Firestopping": ("07", "ea", ("firestop", "fire stop", "fire-stop",
                                  "penetration seal")),
    "Joint sealant": ("07", "lf", ("sealant", "caulk")),
    "Roof curb": ("07", "ea", ("roof curb", "equipment curb")),
    "Flashing": ("07", "lf", ("flashing", "counterflashing", "coping")),
    "Roof hatch / ladder": ("07", "ea", ("roof hatch", "roof access ladder",
                                         "ship's ladder", "ships ladder")),
    "Access panel": ("08", "ea", ("access panel", "access door")),
    "Door hardware": ("08", "ea", ("hardware set", "door hardware",
                                   "closer", "panic device", "exit device")),
    "Blocking / backing": ("06", "lf", ("blocking", "backing", "wood "
                                        "nailer", "nailer")),
    "Corner guard": ("10", "ea", ("corner guard",)),
    "Toilet accessories": ("10", "ea", ("grab bar", "toilet accessor",
                                        "paper towel dispenser",
                                        "soap dispenser", "mirror")),
    "Fire extinguisher / cabinet": ("10", "ea", ("fire extinguisher",
                                                 "fec", "extinguisher "
                                                 "cabinet")),
    "Signage": ("10", "ea", ("room sign", "signage", "ada sign")),
    "Window treatment / blinds": ("12", "ea", ("window blind", "roller "
                                               "shade", "mini blind")),
    "Fire damper": ("23", "ea", ("fire damper", "smoke damper",
                                 "fire/smoke damper", "fsd")),
    "Volume damper": ("23", "ea", ("volume damper", "balancing damper",
                                   "manual damper")),
    "Test and balance": ("23", "ls", ("test and balance", "testing and "
                                      "balancing", "tab report")),
    "Condensate drain": ("23", "lf", ("condensate drain", "condensate "
                                      "line", "condensate pump")),
    "Duct detector": ("28", "ea", ("duct detector", "duct smoke "
                                   "detector")),
    "Backflow preventer": ("22", "ea", ("backflow", "rpz", "rpbp",
                                        "double check valve")),
    "Pipe insulation": ("22", "lf", ("pipe insulation", "insulate pipe",
                                     "insulated piping")),
    "Hose bibb / wall hydrant": ("22", "ea", ("hose bibb", "wall hydrant",
                                              "hose bib")),
    "Disconnect switch": ("26", "ea", ("disconnect switch",
                                       "fused disconnect",
                                       "non-fused disconnect",
                                       "safety switch")),
    "Grounding": ("26", "ls", ("ground rod", "grounding electrode",
                               "ground ring", "bonding jumper")),
    "Emergency / exit lighting": ("26", "ea", ("exit sign",
                                               "emergency light",
                                               "egress light")),
    "Occupancy sensor": ("26", "ea", ("occupancy sensor", "vacancy sensor")),
    "Temporary power": ("01", "ls", ("temporary power", "temp power")),
    "Traffic control": ("01", "ls", ("traffic control", "flagger",
                                     "detour", "lane closure")),
    "Dewatering": ("31", "ls", ("dewater", "de-water", "well point")),
    "Shoring": ("31", "ls", ("shoring", "trench box", "sheet pile",
                             "sheeting")),
    "Landscape restoration": ("32", "sf", ("restore lawn", "sod",
                                           "hydroseed", "seed and mulch",
                                           "topsoil")),
    "Fence / gate": ("32", "lf", ("chain link", "fence", "gate")),
    # chief's second pass (Dec 29): easy to forget
    "Lintel": ("04", "ea", ("lintel", "lintels", "loose lintel")),
    "Sill": ("04", "lf", ("window sill", "precast sill", "stone sill",
                          "sill plate", "masonry sill")),
    "Ledge / ledger": ("05", "lf", ("ledger angle", "ledger", "ledge",
                                    "shelf angle")),
    "Capping / bond beam": ("04", "lf", ("capping beam", "bond beam",
                                         "cap beam", "coping beam")),
}

# a quantity a note states next to the words: "(3) BOLLARDS", "3 EA",
# "120 LF OF RIPRAP", "RIPRAP - 45 SY"
_UNIT = r"(LF|L\.F\.|SF|S\.F\.|SY|S\.Y\.|CY|C\.Y\.|EA|TONS?|FT|GAL)"
_QTY_BEFORE = re.compile(r"\((\d{1,4})\)\s*$|\b(\d{1,5}(?:\.\d+)?)\s*" +
                         _UNIT + r"\.?\s*(?:OF\s+)?$", re.I)
_QTY_AFTER = re.compile(r"^\s*[-:,]?\s*(\d{1,5}(?:\.\d+)?)\s*" + _UNIT +
                        r"\b", re.I)
_UNIT_NAME = {"lf": "lf", "l.f.": "lf", "ft": "lf", "sf": "sf",
              "s.f.": "sf", "sy": "sy", "s.y.": "sy", "cy": "cy",
              "c.y.": "cy", "ea": "ea", "ton": "ton", "tons": "ton",
              "gal": "gal"}

# words in an estimate line that never appear on drawings
GENERAL = ("permit", "mobiliz", "demobiliz", "supervis", "superintend",
           "project manag", "insurance", "bond", "overhead", "profit",
           "contingency", "escalation", "general condition", "dumpster",
           "clean", "cleanup", "temporary", "toilet rental", "portable "
           "toilet", "fee", "tax", "allowance", "travel", "per diem",
           "small tools", "safety", "layout", "survey", "punch",
           "warranty", "closeout", "submittal", "freight", "delivery",
           "equipment rental", "fuel", "testing", "inspection")
_STOP = {"and", "the", "for", "with", "from", "each", "per", "new",
         "existing", "install", "furnish", "provide", "labor", "material",
         "materials", "work", "misc", "miscellaneous", "type", "item",
         "items", "line", "lines", "total", "unit", "units", "general",
         "standard", "complete", "includes", "including", "all", "set",
         "sets", "both", "each", "only", "other", "level", "area",
         "areas", "room", "rooms", "wall", "walls", "floor"}


def _norm(s):
    return " " + re.sub(r"[^a-z0-9/]+", " ", str(s or "").lower()) + " "


def _has(text_norm, phrase):
    p = _norm(phrase).strip()
    if not p:
        return False
    return f" {p} " in text_norm or (len(p) >= 6 and f" {p}" in text_norm)


# what a counted item needs (chief's second pass, Dec 29: "a camera needs a
# mount, a box, labels, testing, maybe a lift"): item: (words that mean it,
# [(need, unit, phrases that mean the need is priced)])
NEEDS = {
    "Camera": (("camera", "cctv"), [
        ("mount", "ea", ("mount", "bracket")),
        ("back box", "ea", ("back box", "backbox", "junction box")),
        ("labels", "ea", ("label",)),
        ("testing", "ls", ("test", "commission")),
        ("lift", "ls", ("lift", "scissor", "boom"))]),
    "Card reader": (("card reader", "access control"), [
        ("electric strike / lock", "ea", ("strike", "maglock", "mag lock",
                                          "electrified")),
        ("power supply", "ea", ("power supply",)),
        ("request-to-exit", "ea", ("rex", "request to exit"))]),
    "Light fixture": (("light fixture", "luminaire", "fixture type",
                       "troffer", "downlight"), [
        ("box / whip", "ea", ("whip", "fixture box", "junction box")),
        ("lift", "ls", ("lift", "scissor"))]),
    "Fire alarm device": (("smoke detector", "horn strobe", "horn/strobe",
                           "pull station", "heat detector"), [
        ("back box", "ea", ("back box", "backbox")),
        ("testing", "ls", ("test", "commission", "certif"))]),
    "Door": (("door",), [
        ("frame", "ea", ("frame",)),
        ("hardware", "ea", ("hardware", "lockset", "closer", "hinge"))]),
    "Window": (("window",), [
        ("sill", "lf", ("sill",)),
        ("flashing / sealant", "lf", ("flashing", "sealant", "caulk"))]),
    "Toilet": (("water closet", "toilet"), [
        ("carrier", "ea", ("carrier",)),
        ("seat", "ea", ("seat",))]),
    "Sink / lavatory": (("lavatory", "sink"), [
        ("faucet", "ea", ("faucet",)),
        ("trap / supplies", "ea", ("trap", "supply", "stop"))]),
    "Water heater": (("water heater",), [
        ("expansion tank", "ea", ("expansion tank",)),
        ("venting", "ls", ("vent", "flue"))]),
    "Rooftop unit": (("rooftop unit", "rtu", "roof top unit"), [
        ("roof curb", "ea", ("curb",)),
        ("crane", "ls", ("crane", "rigging", "hoist")),
        ("startup", "ls", ("startup", "start-up", "commission"))]),
    "Exhaust fan": (("exhaust fan",), [
        ("roof curb", "ea", ("curb",)),
        ("backdraft damper", "ea", ("damper",))]),
    "Grab bar / wall-hung item": (("grab bar", "tv mount", "monitor",
                                   "wall cabinet", "sign"), [
        ("blocking", "lf", ("blocking", "backing"))]),
}
ZERO_WORDS = ("testing", "test", "survey", "inspection", "layout",
              "special inspection", "commissioning", "balancing", "staking")


def _short_word_in(text, w):
    if len(w) <= 4:
        return re.search(r"(?<![a-z0-9])" + re.escape(w) + r"s?(?![a-z0-9])",
                         text) is not None
    return w in text


def needs(doc):
    """Prompts for what each counted item needs that the estimate has no
    line for: [{key, item, need, qty, unit, have, decision, reason}]."""
    from .. import estimate, estimate_export
    try:
        rows = estimate_export.collect(doc)
    except Exception:                                     # noqa: BLE001
        rows = []
    try:
        groups = estimate.lines(doc)
    except Exception:                                     # noqa: BLE001
        groups = []
    counted = [(g["name"], dmoney_d(g.get("quantity") or g.get("count")))
               for g in groups if g["type"] == "count"]
    counted += [(r["desc"], r["qty"]) for r in rows
                if str(r.get("unit") or "").lower() in ("ea", "each")]
    est = " ".join(str(r["desc"]).lower() for r in rows) + " " + \
        " ".join(g["name"].lower() for g in groups)
    dec, why = decisions(doc), reasons(doc)
    out, seen = [], set()
    for name, q in counted:
        low = name.lower()
        for item, (words, wants) in NEEDS.items():
            if not any(_short_word_in(low, w) for w in words):
                continue
            for need, unit, phrases in wants:
                if any(_short_word_in(est, p) for p in phrases):
                    continue
                key = f"needs:{item}:{need}"
                if key in seen:
                    continue
                seen.add(key)
                out.append({"key": key, "item": item, "need": need,
                            "have": name, "qty": q if unit == "ea" else 1,
                            "unit": unit, "decision": dec.get(key, ""),
                            "reason": why.get(key, ""),
                            "text": f"{name} ({q:g}): what about the {need}? "
                                    "Price it, or say why it's excluded."})
            break
    return out


def dmoney_d(v):
    from .. import dmoney
    try:
        return dmoney.D(round(float(v or 0), 4))
    except (TypeError, ValueError):
        return dmoney.D(0)


def zero_lines(doc):
    """Testing, survey and inspection lines left at $0."""
    from .. import estimate_lines
    out = []
    try:
        priced = estimate_lines.priced(doc)
    except Exception:                                     # noqa: BLE001
        return out
    for p in priced:
        d = p["desc"].lower()
        if p["total"] or not any(re.search(r"(?<![a-z])" + w, d)
                                 for w in ZERO_WORDS):
            continue
        out.append({"key": f"zero:{p['id']}", "line_id": p["id"],
                    "item": p["desc"],
                    "text": f"{p['desc']} is in the estimate at $0. Price it "
                            "or take it out."})
    return out


def add_need_lines(doc, prompts):
    """Accessory prompts into the estimate as unpriced lines (open)."""
    from .. import estimate_lines as EL
    from . import linesource as LS
    lines = [EL.new_line(desc=f"{p['need'][:1].upper() + p['need'][1:]} "
                              f"for {p['have']}", qty=p["qty"] or 1,
                         unit=p["unit"], source="Scope Sweep (needs)")
             for p in prompts]
    ids = EL.add(doc, lines) if lines else []
    for p, lid in zip(prompts, ids):
        LS.set_fields(doc, LS.line_key(lid), basis="typed", status="open")
        decide(doc, p["key"], "covered")
    return ids


# ---- what people decided --------------------------------------------------

def decisions(doc):
    try:
        if doc is None or FILE not in embfiles.names(doc):
            return {}
        data = json.loads(embfiles.get(doc, FILE).decode("utf-8"))
        d = data.get("decisions") if isinstance(data, dict) else None
        return {str(k)[:200]: str(v)[:20] for k, v in (d or {}).items()
                if v in ("covered", "not ours", "excluded")}
    except Exception:                                     # noqa: BLE001
        log.warning("could not read the scope sweep", exc_info=True)
        return {}


def reasons(doc):
    """{key: why it is excluded} (accessory prompts)."""
    try:
        if doc is None or FILE not in embfiles.names(doc):
            return {}
        data = json.loads(embfiles.get(doc, FILE).decode("utf-8"))
        r = data.get("reasons") if isinstance(data, dict) else None
        return {str(k)[:200]: " ".join(str(v).split())[:300]
                for k, v in (r or {}).items()}
    except Exception:                                     # noqa: BLE001
        return {}


def decide(doc, key, decision, reason=None):
    """decision: "covered", "not ours", "excluded" (with the reason, which
    goes on the assumptions list) or "" (ask again)."""
    d, why = decisions(doc), reasons(doc)
    if decision:
        d[key] = decision
    else:
        d.pop(key, None)
    if reason is not None or not decision:
        if reason:
            why[key] = " ".join(str(reason).split())[:300]
        else:
            why.pop(key, None)
    embfiles.put(doc, FILE, json.dumps({"version": 1, "decisions": d,
                                        "reasons": why})
                 .encode("utf-8"), "QuantiSheet scope sweep")
    return d


def excluded_notes(doc):
    """The accessory prompts answered 'excluded', as assumptions."""
    d, why = decisions(doc), reasons(doc)
    out = []
    for k, v in d.items():
        if v == "excluded" and k.startswith("needs:"):
            _n, item, need = (k.split(":", 2) + ["", ""])[:3]
            out.append(f"Excluded: {need} for {item}" +
                       (f" - {why[k]}" if why.get(k) else "") + ".")
    return out


# ---- reading ---------------------------------------------------------------

def _pages(doc, pages=None):
    from ..ai import rfi_finder
    try:
        return rfi_finder.gather(doc, "plans", pages)
    except Exception:                                     # noqa: BLE001
        log.warning("could not read the sheets", exc_info=True)
        return []


def _estimate_names(doc):
    """Everything the estimate names: priced lines, unpriced takeoff
    groups, assemblies, added lines (priced or not)."""
    from .. import estimate, estimate_export, estimate_lines
    names = []
    try:
        names += [f"{x['desc']} {x.get('code', '')}"
                  for x in estimate_export.collect(doc)]
    except Exception:                                     # noqa: BLE001
        log.warning("estimate unavailable", exc_info=True)
    try:
        names += [g["name"] for g in estimate.lines(doc)]
    except Exception:                                     # noqa: BLE001
        pass
    try:
        names += [f"{x['desc']} {x.get('note', '')}"
                  for x in estimate_lines.read(doc)]
    except Exception:                                     # noqa: BLE001
        pass
    return [_norm(n) for n in names if n]


def _qty_near(line, start, end):
    m = _QTY_BEFORE.search(line[max(0, start - 24):start])
    if m:
        if m.group(1):
            return float(m.group(1)), "ea"
        return float(m.group(2)), _UNIT_NAME.get(m.group(3).lower(), "")
    m = _QTY_AFTER.search(line[end:end + 24])
    if m:
        return float(m.group(1)), _UNIT_NAME.get(m.group(2).lower(), "")
    return None


def _mentions(pages):
    """{scope name: {"pages": {(index, sheet)}, "count", "quotes",
    "qty": {unit: total}}}"""
    out = {}
    for i, num, _title, text in pages:
        for raw in text.splitlines():
            line = " ".join(raw.split())
            if len(line) < 3:
                continue
            low = line.lower()
            for name, (_div, unit, phrases) in SCOPE.items():
                for ph in phrases:
                    pos = low.find(ph)
                    if pos < 0:
                        continue
                    # whole words only ("fec" is not "effect")
                    a = low[pos - 1] if pos else " "
                    b = low[pos + len(ph)] if pos + len(ph) < len(low) \
                        else " "
                    if a.isalnum() or (b.isalnum() and len(ph) < 6):
                        continue
                    f = out.setdefault(name, {"pages": [], "count": 0,
                                              "quotes": [], "qty": {}})
                    if (i, num) not in f["pages"]:
                        f["pages"].append((i, num))
                    f["count"] += 1
                    if len(f["quotes"]) < 3 and line[:120] not in f["quotes"]:
                        f["quotes"].append(line[:120])
                    q = _qty_near(line, pos, pos + len(ph))
                    if q:
                        u = q[1] or unit
                        f["qty"][u] = f["qty"].get(u, 0.0) + q[0]
                    break
    return out


def _covered(name, phrases, est):
    keys = [name] + list(phrases)
    for n in est:
        for k in keys:
            if _has(n, k):
                return True
    return False


def _sheet_list(pages):
    return ", ".join(num or f"p. {i + 1}" for i, num in pages[:6]) + \
        (f" +{len(pages) - 6}" if len(pages) > 6 else "")


def _words(desc):
    return [w for w in re.findall(r"[a-z][a-z0-9]{3,}", str(desc).lower())
            if w not in _STOP]


def _stem(w):
    for end in ("ings", "ing", "ies", "es", "s"):
        if w.endswith(end) and len(w) - len(end) >= 4:
            return w[:-len(end)]
    return w


def sweep(doc, pages=None, sheets=None):
    """Both lists. `sheets` (rfi_finder.gather rows) saves reading the set
    again when the caller already has them."""
    from .. import estimate_lines
    plans = sheets if sheets is not None else _pages(doc, pages)
    est = _estimate_names(doc)
    dec = decisions(doc)
    missing = []
    for name, f in _mentions(plans).items():
        div, unit, phrases = SCOPE[name]
        if _covered(name, phrases, est):
            continue
        key = f"missing:{name}"
        qty = f["qty"]
        qu = max(qty, key=lambda u: qty[u]) if qty else ""
        missing.append({
            "key": key, "item": name, "division": div,
            "unit": qu or unit, "qty": round(qty[qu], 3) if qu else None,
            "count": f["count"], "pages": [i for i, _n in f["pages"]],
            "sheets": _sheet_list(f["pages"]), "quotes": f["quotes"],
            "decision": dec.get(key, ""),
            "text": (f"{name}: on {_sheet_list(f['pages'])} "
                     f"({f['count']} mention{'s' if f['count'] != 1 else ''}"
                     + (f", {qty[qu]:g} {qu.upper()} stated" if qu else "")
                     + ") - no line in the estimate.")})
    # 2. typed / template lines whose words are on no sheet
    unfound = []
    if plans:
        words = set()
        for _i, _n, _t, text in plans:
            for w in re.findall(r"[a-z][a-z0-9]{3,}", text.lower()):
                words.add(_stem(w))
        for ln in estimate_lines.read(doc):
            if ln.get("link"):
                continue                        # measured from the sheets
            d = ln["desc"].lower()
            if not d or any(g in d for g in GENERAL) or \
                    str(ln.get("code") or "").startswith("01"):
                continue
            ws = _words(ln["desc"])
            if not ws or any(_stem(w) in words for w in ws):
                continue
            key = f"unfound:{ln['id']}"
            unfound.append({
                "key": key, "item": ln["desc"], "line_id": ln["id"],
                "source": ln.get("source", ""), "decision": dec.get(key, ""),
                "text": (f"{ln['desc']}: in the estimate"
                         + (f" (from {ln['source']})" if ln.get("source")
                            else "") +
                         ", but no sheet mentions it. Check it belongs on "
                         "this job.")})
    return {"missing": missing, "unfound": unfound, "sheets": len(plans),
            "needs": needs(doc), "zero": zero_lines(doc)}


def add_lines(doc, findings):
    """Each 'missing' finding into the estimate as an unpriced line with
    the quantity the drawings state (or 1 ea to count), marked as from
    the notes and open, so it shows on Price These and the assumptions."""
    from .. import estimate_lines as EL
    from . import linesource as LS
    lines = []
    for f in findings:
        q = f.get("qty") or (f.get("count") if f.get("unit") == "ea"
                             else 1) or 1
        lines.append(EL.new_line(
            desc=f["item"], qty=q, unit=f.get("unit") or "ea",
            code=(f.get("division") or "") + " 00 00" if f.get("division")
            else "", source="Scope Sweep",
            note=f"From the drawings: {f.get('sheets', '')}"[:500]))
    ids = EL.add(doc, lines) if lines else []
    for f, lid in zip(findings, ids):
        LS.set_fields(doc, LS.line_key(lid), basis="note", status="open",
                      ref=f.get("sheets", "")[:80],
                      assumption=(f"{f['item']}: quantity read from the "
                                  f"drawing notes ({f.get('sheets', '')}), "
                                  "not measured."))
    return ids
