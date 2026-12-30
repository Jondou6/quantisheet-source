"""Show the plan before AI Takeoff draws, ask about the spaces it isn't
sure of, draw in steps that undo one by one, and never draw over the
person's own takeoff (gap 8, Dec 29 2026).

    guard_own(doc, marks) -> (kept, held)
        AI marks that land on a person's own measurement are held back:
        an outline overlapping one of the person's outlines by
        OWN_AREA_FRAC of either, a line running along one of their lines
        for OWN_LINE_FRAC of its length, a count within COUNT_TOL_PT of
        one of their counts. held: [{mark, page, group, over, type}].
    plan(marks, rows=None) -> [step]
        what the run found, sheet by sheet and kind by kind, before
        anything is drawn: {key, page, sheet, kind, title, n, qty, unit,
        unsure, marks}. Kinds: rooms, unnamed rooms, walls, symbols,
        lines, areas.
    questions(steps) -> [question]
        the spaces to ask about: rooms with no name and rooms the engine
        flagged for review, least sure first.
    answer(q, choice, name=None)
        "keep" (drawn, still waiting for review), "name" (drawn under the
        name given), "skip" (not drawn), "edit" (drawn, and the person is
        taken to it to fix the outline).
    draw_list(steps, chosen, skipped) -> [(label, [mark])]
        one entry per step the person ticked, in plan order, without the
        skipped marks; each goes on the drawing as its own Undo step.
    RunRecord                     the Undo positions of one run's steps:
        .can_undo_all(history)    every step still the newest on the list
        .steps_to_undo(history)   how many Undo steps take the run off

Nothing here imports Qt, so the web build can use it.
"""
import re

from .dmoney import c2 as _c2

OWN_AREA_FRAC = 0.25     # outline overlap that counts as the same space
OWN_LINE_FRAC = 0.50     # share of a line along one of the person's
LINE_TOL_PT = 6.0        # how close "along" is, page points
COUNT_TOL_PT = 6.0

KINDS = [("rooms", "Rooms"), ("unnamed rooms", "Unnamed rooms"),
         ("walls", "Walls"), ("symbols", "Symbols and counts"),
         ("lines", "Pipe, duct and other lines"),
         ("areas", "Other areas")]
_KIND_TITLE = dict(KINDS)
_KIND_ORDER = {k: i for i, (k, _t) in enumerate(KINDS)}
_UNNAMED = re.compile(r"^(room|space|area)?\s*\d*$", re.I)
REVIEW_SUFFIX = " (review)"


def _meas(pl):
    m = pl.get("measure") if isinstance(pl, dict) else None
    return m if isinstance(m, dict) else None


def _engine(meas):
    m = str(meas.get("method") or "").replace(REVIEW_SUFFIX, "")
    return m[len("AI takeoff: "):].strip() if m.startswith("AI takeoff: ") \
        else m


def unsure(meas):
    return str(meas.get("method") or "").endswith(REVIEW_SUFFIX)


def kind_of(mark):
    """Which list a mark goes in on the plan."""
    _p, kind, pl = mark
    meas = _meas(pl) or {}
    eng = _engine(meas)
    if kind == "add_count":
        return "symbols"
    if eng == "rooms":
        g = str(meas.get("group") or "").strip()
        return "unnamed rooms" if not g or _UNNAMED.match(g) else "rooms"
    if eng == "walls":
        return "walls"
    if kind in ("add_line", "add_polyline"):
        return "lines"
    return "areas"


# ------------------------------------------------------------ own takeoff
def guard_own(doc, marks):
    """(marks to draw, held back): an AI mark that lands on the person's
    own measurement is never drawn over it."""
    from . import rerun
    marks = list(marks)
    pages = {p for p, k, _pl in marks if k in rerun._KINDS}
    have = rerun.existing(doc, pages)
    own = {p: [h for h in hs if h["status"] == "manual"]
           for p, hs in have.items()}
    kept, held = [], []
    for m in marks:
        p, kind, pl = m
        meas = _meas(pl)
        mine = own.get(p) or []
        if kind not in rerun._KINDS or meas is None or not mine:
            kept.append(m)
            continue
        g = rerun._geom(kind, pl)
        if g is None or g.is_empty:
            kept.append(m)
            continue
        hit = _over_own(rerun._KINDS[kind], g, mine)
        if hit is None:
            kept.append(m)
            continue
        held.append({"mark": m, "page": p, "type": hit["type"],
                     "group": meas.get("group") or "",
                     "over": hit["group"] or "your takeoff"})
    return kept, held


def _over_own(mtype, g, mine):
    for h in mine:
        hg = h["geom"]
        if h["type"] != mtype:
            continue
        try:
            if mtype == "area":
                if not g.envelope.intersects(hg.envelope):
                    continue
                inter = g.intersection(hg).area
                small = min(g.area, hg.area)
                if small > 0 and inter / small >= OWN_AREA_FRAC:
                    return h
            elif mtype == "length":
                if g.length <= 0 or g.distance(hg) > LINE_TOL_PT:
                    continue
                along = g.intersection(hg.buffer(LINE_TOL_PT)).length
                if along / g.length >= OWN_LINE_FRAC:
                    return h
            elif g.distance(hg) <= COUNT_TOL_PT:
                return h
        except Exception:                                # noqa: BLE001
            continue
    return None


# ------------------------------------------------------------------ plan
def _sheet(rows_by_page, p):
    r = rows_by_page.get(p) or {}
    return r.get("number") or (f"page {p + 1}" if isinstance(p, int)
                               else "")


def plan(marks, rows=None):
    """The steps the run would draw, before anything is drawn."""
    rows_by_page = {r["page"]: r for r in rows or ()}
    steps = {}
    for m in marks:
        p, kind, pl = m
        meas = _meas(pl)
        if meas is None:
            continue
        k = kind_of(m)
        key = (p, k)
        st = steps.get(key)
        if st is None:
            st = steps[key] = {
                "key": f"{p}:{k}", "page": p,
                "sheet": _sheet(rows_by_page, p), "kind": k,
                "title": _KIND_TITLE[k], "n": 0, "qty": 0.0,
                "unit": str(meas.get("unit") or ""), "unsure": 0,
                "items": {}, "marks": []}
        st["n"] += 1
        st["marks"].append(m)
        try:
            v = float(meas.get("value") or 0)
        except (TypeError, ValueError):
            v = 0.0
        if kind == "add_count":
            v = float(pl.get("n") or 1)
        if str(meas.get("unit") or "") == st["unit"]:
            st["qty"] += v
        if unsure(meas):
            st["unsure"] += 1
        g = str(meas.get("group") or "")
        st["items"][g] = st["items"].get(g, 0) + 1
    out = sorted(steps.values(), key=lambda s: (
        s["page"] if isinstance(s["page"], int) else 10 ** 6,
        _KIND_ORDER[s["kind"]]))
    for s in out:
        s["qty"] = _c2(s["qty"])
        s["what"] = describe(s)
    return out


def describe(step):
    """'12 rooms, 4,210 sq ft (3 not sure)' and the first few names."""
    k, n = step["kind"], step["n"]
    noun = {"rooms": "room", "unnamed rooms": "room with no name",
            "walls": "wall line", "symbols": "count", "lines": "line",
            "areas": "area"}[k]
    if k == "unnamed rooms":
        word = "rooms with no name" if n != 1 else noun
    else:
        word = noun + ("s" if n != 1 else "")
    s = f"{n:,} {word}"
    if step["kind"] != "symbols" and step["qty"]:
        s += f", {step['qty']:,.0f} {step['unit']}"
    if step["unsure"]:
        s += f" ({step['unsure']} not sure)"
    names = [g for g in step["items"] if g][:4]
    if names and k != "unnamed rooms":
        more = len(step["items"]) - len(names)
        s += ": " + ", ".join(names) + (f" and {more} more" if more > 0
                                        else "")
    return s


# ------------------------------------------------------------- questions
def questions(steps, chosen=None):
    """The spaces to ask about while drawing: rooms with no name and
    rooms the engine wasn't sure of, on the steps the person ticked;
    least sure first (no name before a flagged one), then by sheet."""
    out = []
    for s in steps:
        if chosen is not None and s["key"] not in chosen:
            continue
        if s["kind"] not in ("rooms", "unnamed rooms"):
            continue
        for m in s["marks"]:
            meas = _meas(m[2]) or {}
            no_name = s["kind"] == "unnamed rooms"
            if not (no_name or unsure(meas)):
                continue
            why = []
            if no_name:
                why.append("no room name was read")
            if unsure(meas):
                why.append("the outline isn't sure (an open wall, a trace "
                           "that differs from the tag, or an overlap)")
            out.append({"mark": m, "page": s["page"], "sheet": s["sheet"],
                        "step": s["key"], "group": meas.get("group") or "",
                        "value": meas.get("value"),
                        "unit": meas.get("unit") or "",
                        "why": "; ".join(why), "score": len(why),
                        "answer": None, "name": None})
    out.sort(key=lambda q: (-q["score"], q["page"] if isinstance(
        q["page"], int) else 10 ** 6))
    return out


ANSWERS = ("keep", "name", "skip", "edit")


def answer(q, choice, name=None):
    """Record the person's answer to one question; a name is put on the
    mark straight away (its group and its label)."""
    if choice not in ANSWERS:
        raise ValueError(f"Unknown answer: {choice}")
    if choice == "name":
        name = (name or "").strip()
        if not name:
            raise ValueError("Type a name for the space.")
    q["answer"] = choice
    if choice == "name":
        q["name"] = name
        _p, _k, pl = q["mark"]
        meas = _meas(pl)
        if meas is not None:
            meas["group"] = name
        if isinstance(pl, dict):
            lab = str(pl.get("label") or "")
            val = lab.split(": ", 1)[1] if ": " in lab else lab
            pl["label"] = f"{name}: {val}" if val else name
    return q


def answer_rest(qs, choice):
    """'Add all the rest' (keep) or 'Skip all the rest': every question
    not answered yet gets `choice`. Returns how many."""
    n = 0
    for q in qs:
        if q["answer"] is None:
            q["answer"] = choice
            n += 1
    return n


def draw_list(steps, chosen, qs=()):
    """[(undo label, [mark])] for the ticked steps, without the marks the
    person skipped, in plan order. A step left with nothing is dropped."""
    skip = {id(q["mark"]) for q in qs if q["answer"] == "skip"}
    out = []
    for s in steps:
        if s["key"] not in chosen:
            continue
        ms = [m for m in s["marks"] if id(m) not in skip]
        if not ms:
            continue
        out.append((f"AI Takeoff: {s['title'].lower()} on {s['sheet']} "
                    f"({len(ms):,})", ms))
    return out


def find_drawn(doc, mark, min_overlap=0.9):
    """The tag of the measurement `mark` became on the drawing (matched by
    place and shape), or None."""
    from . import rerun
    p, kind, pl = mark
    if kind not in rerun._KINDS:
        return None
    g = rerun._geom(kind, pl)
    if g is None or g.is_empty:
        return None
    best, how = None, 0.0
    for h in (rerun.existing(doc, [p]).get(p) or []):
        if h["type"] != rerun._KINDS[kind] or not h["tag"]:
            continue
        try:
            if kind == "add_polygon":
                u = g.union(h["geom"]).area
                score = g.intersection(h["geom"]).area / u if u else 0.0
            else:
                score = 1.0 if g.distance(h["geom"]) <= 1.0 else 0.0
        except Exception:                                # noqa: BLE001
            continue
        if score > how:
            best, how = h["tag"], score
    return best if how >= min_overlap else None


def to_edit(qs):
    """The marks the person asked to fix by hand, to show them after."""
    return [q["mark"] for q in qs if q["answer"] == "edit"]


class RunRecord:
    """One AI Takeoff run's Undo steps, so 'Undo the whole run' can take
    them all off - only while they are still the newest steps (something
    edited since would be undone with them)."""

    def __init__(self, start_pos):
        self.start = start_pos
        self.labels = []
        self.end = start_pos

    def add(self, history, label):
        if history.pos > self.end:
            self.labels.append(label)
            self.end = history.pos

    @property
    def steps(self):
        return self.end - self.start

    def can_undo_all(self, history):
        return self.steps > 0 and history.pos == self.end

    def steps_to_undo(self, history):
        return self.steps if self.can_undo_all(history) else 0


def held_text(held):
    """One line about the marks held back over the person's own work."""
    if not held:
        return ""
    by = {}
    for h in held:
        by[h["over"]] = by.get(h["over"], 0) + 1
    top = ", ".join(f"{g} ({n})" for g, n in sorted(
        by.items(), key=lambda x: -x[1])[:4])
    return (f"{len(held):,} AI measurement(s) not drawn because they land "
            f"on your own takeoff: {top}.")
