"""Use With an AI App on the web version (Dec 29, 2026: the AI takeoff
videos' gap 7). A phone, a tablet or a web page can't start a program for
an AI app the way Review > Connect AI Apps does on a computer
(app/ai_connect.py), so the web version does it by hand, the way a person
already works with a chat app:

  1. package(): the request and the open PDF's sheets, the page's words
     with their positions and its markups, as one block of text to paste
     into any AI chat app (the same prompt Review > Ask AI to Make
     Changes sends, app/aichange.py);
  2. the AI answers with a list of changes, which the person copies back;
  3. check(): every change checked against the PDF and listed in words,
     with what can't be done and why;
  4. apply(): the ticked ones made, one step the person can undo
     (undo()), with the AI as the markups' author.

Nothing is sent anywhere by QuantiSheet: the person copies and pastes.

Measurements, counts and estimate lines are left out here: an AI's
measurement waits in Check Takeoff for a person to accept it, and Check
Takeoff is on the computer versions only. They are listed with that
reason, so the person can do them on a computer.

No Qt; the web version runs this in the page's own Python (webapi.py).
"""
from . import aichange

WEB_SKIP = {"add_measurement", "count_label", "count_like",
            "add_estimate_line"}
SKIP_WHY = ("Measuring and counting is on the computer versions: what an "
            "AI measures waits in Check Takeoff for you to accept it, and "
            "Check Takeoff isn't on this version yet.")

HEAD = """\
[From QuantiSheet. Paste this whole message into your AI app. Its answer
is a block of JSON: copy all of it back into QuantiSheet (Use With an AI
App > Paste the Answer). QuantiSheet checks every change and shows it to
you before anything is made.]

"""
TAIL = """
(On this version the AI can add notes, text, clouds, rectangles,
ellipses and highlights, edit or delete markups, name sheets and set
scales. Measuring and counting are on the computer versions.)
"""


def package(doc, request, page=None):
    """The text to paste into an AI app."""
    return HEAD + aichange.plan_prompt(doc, request, page) + TAIL


def _public(it):
    return {"n": it["n"], "ok": bool(it["ok"]), "text": it["text"],
            "error": it["error"], "do": it.get("do") or ""}


def _resolve(doc, text, by):
    say, actions = aichange.parse_plan(text)
    keep, skipped = [], []
    for i, a in enumerate(actions):
        if isinstance(a, dict) and a.get("do") in WEB_SKIP:
            skipped.append({"n": i + 1, "ok": False, "do": a["do"],
                            "text": f"Change {i + 1} ({a['do']})",
                            "error": SKIP_WHY})
            keep.append({"do": "_skipped"})        # numbers stay in step
        else:
            keep.append(a)
    items = aichange.resolve(doc, keep, by)
    out = []
    skip_n = {s["n"]: s for s in skipped}
    for it in items:
        out.append(skip_n.get(it["n"], it))
    return say, out


def check(doc, text, by="AI"):
    """{"say", "items": [{"n", "ok", "text", "error", "do"}]} for the AI's
    answer. Nothing is changed."""
    say, items = _resolve(doc, text, by)
    return {"say": say, "items": [_public(it) for it in items]}


def apply(doc, text, picks=None, request="", by="AI"):
    """Make the ok changes whose numbers are in `picks` (all of them when
    None). Returns the step (keep it for undo())."""
    _say, items = _resolve(doc, text, by)
    want = None if picks is None else {int(n) for n in picks}
    ready = [it for it in items if it["ok"] and
             (want is None or it["n"] in want)]
    if not ready:
        raise aichange.ChangeError("Nothing to change: tick at least one "
                                   "change that can be made.")
    return aichange.apply(doc, ready, request, by)


def undo(doc, step):
    return aichange.undo(doc, step)
