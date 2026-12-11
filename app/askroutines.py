"""Question Sets for Ask the Project (Dec 10, 2026: the competitor
review's "saved AI routines a team writes once and reruns").

A question set is a name and a list of questions. Run it and every
question is asked of the project in turn (askproject.answer: the best
passages, and a short answer from them when an AI is running), and the
answers come back as one report with where each came from. Write a set
once ("Bid day check"), rerun it on every job, and hand it to a
co-worker as a .qsask file.

Sets live in ask_routines.json beside the settings. Three come built in
and can be changed or removed. No Qt here.
"""
import json
import os
import re

from . import askproject, settings

FILE = "ask_routines.json"
EXT = ".qsask"
MAX_QUESTIONS = 40
MAX_LEN = 300

BUILT_IN = {
    "Bid day check": [
        "When and where are bids due?",
        "Is a bid bond required, and for how much?",
        "Are performance and payment bonds required?",
        "What are the liquidated damages?",
        "How many days are allowed to complete the work?",
        "What retainage is held from payments?",
        "What insurance limits are required?",
        "Is there a pre-bid meeting, and is it mandatory?",
        "Are there alternates or allowances?",
        "What are the wage requirements (prevailing wage, Davis-Bacon)?",
    ],
    "Before we start work": [
        "What submittals are required before work begins?",
        "What are the working hours and noise limits?",
        "What testing and inspections are required?",
        "Who pays for permits and fees?",
        "What are the site access and staging rules?",
        "What are the safety requirements?",
    ],
    "Closeout": [
        "What warranties are required, and for how long?",
        "What closeout documents are required?",
        "What are the requirements for record drawings?",
        "What training or operation and maintenance manuals are required?",
        "What attic stock or spare parts are required?",
    ],
}


class RoutineError(ValueError):
    pass


def _path():
    return os.path.join(settings.DIR, FILE)


def clean_questions(lines):
    """Questions as a list: blanks and doubles dropped, numbering and
    bullets taken off."""
    if isinstance(lines, str):
        lines = lines.replace("\r", "").split("\n")
    out, seen = [], set()
    for q in lines or []:
        q = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", str(q)).strip()
        q = " ".join(q.split())[:MAX_LEN]
        if len(q) < 3 or q.lower() in seen:
            continue
        seen.add(q.lower())
        out.append(q)
    return out[:MAX_QUESTIONS]


def routines():
    """{name: [questions]}: the user's sets, or the built-in ones until
    the file is first written."""
    try:
        with open(_path(), encoding="utf-8") as f:
            got = json.load(f)
        if isinstance(got, dict):
            out = {}
            for name, qs in got.items():
                qs = clean_questions(qs if isinstance(qs, list) else [])
                if isinstance(name, str) and name.strip() and qs:
                    out[name.strip()[:60]] = qs
            return out
    except (FileNotFoundError, ValueError):
        pass
    return {k: list(v) for k, v in BUILT_IN.items()}


def _write(all_):
    os.makedirs(settings.DIR, exist_ok=True)
    tmp = _path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(all_, f, indent=1)
    os.replace(tmp, _path())


def save(name, questions):
    name = " ".join(str(name or "").split())[:60]
    qs = clean_questions(questions)
    if not name:
        raise RoutineError("Give the question set a name.")
    if not qs:
        raise RoutineError("Type at least one question.")
    all_ = routines()
    all_[name] = qs
    _write(all_)
    return qs


def delete(name):
    all_ = routines()
    if name not in all_:
        return False
    del all_[name]
    _write(all_)
    return True


def restore_built_in():
    all_ = routines()
    for k, v in BUILT_IN.items():
        all_.setdefault(k, list(v))
    _write(all_)
    return all_


def export_file(name, path):
    qs = routines().get(name)
    if not qs:
        raise RoutineError("No question set with that name.")
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"quantisheet_question_set": 1, "name": name,
                   "questions": qs}, f, indent=1)
    return path


def import_file(path):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        name, qs = d["name"], d["questions"]
        if not isinstance(qs, list):
            raise TypeError
    except (OSError, ValueError, KeyError, TypeError):
        raise RoutineError("That file is not a QuantiSheet question "
                           "set.") from None
    save(name, qs)
    return " ".join(str(name).split())[:60]


def run(questions, chunks, ask=None, use_ai=True, progress=None, k=4,
        facts=None):
    """Ask every question. Returns [{question, answer, ai, error, hits}].
    progress(i, n, question) may return False to stop. `facts`: the open
    book's bid facts - a question about one gets the answer Bid Prep
    shows (askproject.answer)."""
    out = []
    qs = clean_questions(questions)
    for i, q in enumerate(qs):
        if progress and progress(i, len(qs), q) is False:
            break
        res = askproject.answer(q, chunks, ask=ask, use_ai=use_ai, k=k,
                                facts=facts)
        out.append({"question": q, "answer": res.get("answer") or "",
                    "direct": res.get("direct"),
                    "ai": bool(res.get("ai")),
                    "error": res.get("error") or "",
                    "hits": res.get("hits") or []})
    return out


def _short(text, n=260):
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[:n - 1].rstrip() + "…"


def report_text(name, results, job=""):
    """The run as plain text to copy, save or send."""
    lines = [f"{name}" + (f" - {job}" if job else ""), ""]
    for i, r in enumerate(results, 1):
        lines.append(f"{i}. {r['question']}")
        hits = r["hits"]
        d = r.get("direct")
        if d and d.get("fact"):
            # answer · page · badge, each fact asked for on its own line
            for x in [d] + [m for m in d["more"] if m["kind"] != "also"]:
                ans = d["headline"] + "." if x is d else x["value"]
                lines.append("   " + " · ".join(
                    b for b in (ans, x["where"], x["badge"]) if b))
            if d["kind"] in ("missing", "check") and d["detail"]:
                lines.append(f"   {d['detail']}")
            if d["quote"]:
                lines.append(f"   \"{_short(d['quote'])}\"")
            lines.append("")
            continue
        found = askproject.direct_text(d)
        if found and d["kind"] != "closest":
            lines.append(f"   {found}")
        if r["ai"] and r["answer"]:
            lines.append(f"   Answer (AI, check the sources): {r['answer']}")
        elif not hits:
            lines.append("   Not found in the project documents.")
        elif r["error"]:
            lines.append("   No AI answer; the best passages:")
        else:
            lines.append("   Best passages:")
        for j, h in enumerate(hits[:3], 1):
            lines.append(f"   [{j}] {h['where']}: {_short(h['text'])}")
        lines.append("")
    lines.append(counts_text(results) + " Answers come only from the "
                 "project's own documents; check each against its source.")
    return "\n".join(lines)


def counts(results):
    """How the run came out: {"answered", "blank", "check", "missing"}.
    A question is answered when the documents state it - a passage that
    only shares its words is not an answer."""
    out = {"answered": 0, "blank": 0, "check": 0, "missing": 0}
    for r in results:
        d = r.get("direct")
        kind = d["kind"] if d else "missing"
        if kind == "value" or (r.get("ai") and r.get("answer") and
                               kind in ("closest", "missing")):
            out["answered"] += 1
        elif kind == "blank":
            out["blank"] += 1
        elif kind in ("check", "closest"):
            out["check"] += 1
        else:
            out["missing"] += 1
    return out


def counts_text(results):
    c = counts(results)
    return (f"{len(results)} question{'s' if len(results) != 1 else ''}: "
            f"{c['answered']} answered, {c['blank']} for you to fill in, "
            f"{c['check']} to check, {c['missing']} not in the documents.")


def spoken(result):
    """What to say out loud for one answer: the AI's answer without its
    [1] marks, else the answer read from the documents, else the best
    passage."""
    if result.get("ai") and result.get("answer"):
        return re.sub(r"\s*\[\d+\]", "", result["answer"]).strip()
    hits = result.get("hits") or []
    if not hits:
        d = result.get("direct")
        if d and d.get("fact"):
            return askproject.direct_text(d).replace(": ", ", ", 1)
        return result.get("answer") or askproject.NOT_FOUND
    d = result.get("direct")
    if d and d["kind"] != "closest":
        # "Contract time, 240 calendar days": a colon is read as a stop
        return askproject.direct_text(d).replace(": ", ", ", 1)
    return f"The best match, from {hits[0]['where']}: " + \
        _short(hits[0].get("quote") or hits[0]["text"], 500)
