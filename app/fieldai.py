"""AI on phones with the customer's own Cloud AI key (Dec 22): the prompts
and the checks for the web build's AI buttons, kept in Python so the
desktop and the web share them.

The desktop asks the AI picked in Review > AI Connection (ask_desktop);
the web page (web-ai.js) sends each prompt from the device straight to
the Cloud AI with the key the person typed on that device; nothing goes
through a QuantiSheet server. What comes back is checked here before it
is shown:

- Clean Up with AI (Daily Log): the day's work, safety and inspection
  notes rewritten as clear log entries. No number may appear that the
  notes didn't have, and nothing typed is replaced until the person taps
  Use This.
- Word It with AI (punch item): what needs fixing as one clear punch
  item line, and a trade when none was given; the same number check.
- AI Summary (Ask the Project): the passages already found on the
  device, summed up with citations (askproject.prompt / finish, the
  desktop's own checks).
"""
import json
import re

from . import extnames

MODELS = extnames.CLOUD_AI_MODELS
HOST = extnames.CLOUD_AI_HOST
SYSTEM = ("You are the AI assistant inside QuantiSheet, a construction PDF, "
          "takeoff and estimating program, helping a superintendent on a "
          "job site. Answer exactly what is asked.")
JSON_ONLY = (" Reply with one JSON object and nothing else: no code fence, "
             "no words before or after it.")
MAX_IN = 12000


class AIReplyError(ValueError):
    pass


def _numbers(text):
    return set(re.findall(r"\d+(?:\.\d+)?", str(text or "").replace(",", "")))


def _json(text):
    t = str(text or "").strip()
    m = re.match(r"^```(?:json)?\s*(.*?)\s*```$", t, re.S)
    if m:
        t = m.group(1)
    try:
        got = json.loads(t)
    except ValueError:
        m = re.search(r"\{.*\}", t, re.S)
        if not m:
            raise AIReplyError("The AI's answer couldn't be read. Try again.")
        try:
            got = json.loads(m.group(0))
        except ValueError:
            raise AIReplyError("The AI's answer couldn't be read. Try "
                               "again.")
    if not isinstance(got, dict):
        raise AIReplyError("The AI's answer couldn't be read. Try again.")
    return got


def _guard(source, out):
    """Every number in `out` must be in `source`."""
    have = _numbers(source)
    new = sorted(n for n in _numbers(" ".join(str(v) for v in out.values()))
                 if n not in have)
    if new:
        raise AIReplyError(
            "The AI's wording added a number the notes didn't have ("
            + ", ".join(new[:3]) + "), so it wasn't used. Try again, or "
            "keep your own wording.")


def ask_desktop(req):
    """The desktop's own run of a request: the AI picked in Review > AI
    Connection (Local AI, the company's server or the Cloud AI)."""
    from .ai import review
    return review.stream(req["system"] + "\n\n" + req["prompt"],
                         num_ctx=4096, num_predict=req["max_tokens"])


def offer(parent, title, rows):
    """The desktop's Use This / Keep Mine: the AI's wording shown beside
    nothing changed yet. rows: [(label, text)]. True to use it."""
    from html import escape

    from PySide6.QtWidgets import QMessageBox
    from .ai import review
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setText("<b>The AI's wording</b><br>" + "".join(
        f"<p><i>{escape(t)}</i><br>{escape(v).replace(chr(10), '<br>')}</p>"
        for t, v in rows) + "<p>Read it first. The AI isn't allowed to add "
        "a number, and QuantiSheet checked. " + escape(review.privacy_note())
        + "</p>")
    use = box.addButton("Use This", QMessageBox.AcceptRole)
    box.addButton("Keep Mine", QMessageBox.RejectRole)
    box.exec()
    return box.clickedButton() is use


def run_desktop(parent, title, make, check, fields):
    """Prompt, the picked AI, the check: the checked fields, or None (a
    message already shown)."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication, QMessageBox
    try:
        req = make(fields)
    except AIReplyError as e:
        QMessageBox.information(parent, title, str(e))
        return None
    QApplication.setOverrideCursor(Qt.WaitCursor)
    try:
        text = ask_desktop(req)
        return check(fields, text)
    except Exception as e:                                # noqa: BLE001
        QApplication.restoreOverrideCursor()
        QMessageBox.warning(parent, title, "That didn't work: " + str(e))
        return None
    finally:
        if QApplication.overrideCursor():
            QApplication.restoreOverrideCursor()


def request(prompt, json_mode=False, max_tokens=2000):
    """What the page sends (system and the prompt); the page adds the model
    and the key."""
    return {"system": SYSTEM + (JSON_ONLY if json_mode else ""),
            "prompt": str(prompt)[:MAX_IN * 2], "max_tokens": max_tokens}


# ---- Daily Log: Clean Up with AI -------------------------------------------------

DAILY_KEYS = (("work", "Work performed"), ("safety", "Safety and incidents"),
              ("inspections_note", "Inspections today"))


def daily_source(fields):
    f = fields or {}
    parts = []
    crews = [m for m in f.get("manpower") or [] if any(m.values())]
    if crews:
        parts.append("Crews: " + "; ".join(
            " ".join(str(m.get(k) or "") for k in ("company", "workers",
                                                  "trade", "notes")).strip()
            for m in crews))
    for k, label in DAILY_KEYS:
        if (f.get(k) or "").strip():
            parts.append(f"{label}: {f[k].strip()}")
    if (f.get("notes") or "").strip():
        parts.append("Field notes: " + f["notes"].strip())
    return "\n".join(parts)[:MAX_IN]


def daily_prompt(fields):
    src = daily_source(fields)
    if not src.strip():
        raise AIReplyError("Write something in the day first (work, field "
                           "notes, safety or inspections).")
    return request(
        "Rewrite this construction daily log's entries as clear, short, "
        "professional log entries in plain English, one item per line, past "
        "tense. Keep every fact; add none. Do not add any number, name, "
        "time or quantity that is not in the notes. Leave out what the "
        "notes don't say.\n\nNOTES:\n" + src + "\n\nReply as JSON with the "
        'keys "work", "safety" and "inspections_note" (an empty string for '
        "one the notes say nothing about).", json_mode=True)


def daily_check(fields, text):
    got = _json(text)
    out = {k: str(got.get(k) or "").strip()[:8000] for k, _l in DAILY_KEYS}
    if not any(out.values()):
        raise AIReplyError("The AI didn't send back any entries. Try again.")
    _guard(daily_source(fields), out)
    return out


# ---- punch item: Word It with AI ---------------------------------------------------

def punch_source(fields):
    f = fields or {}
    return " | ".join(f"{k}: {str(f.get(k)).strip()}" for k in (
        "description", "location", "trade") if str(f.get(k) or "").strip())


def punch_prompt(fields):
    if not str((fields or {}).get("description") or "").strip():
        raise AIReplyError("Say what needs fixing first.")
    return request(
        "Rewrite this construction punch list item as one clear line a "
        "subcontractor can act on: what is wrong and what to do, under 20 "
        "words, no names. Keep every fact; add none, and no number that is "
        "not in it. Also name the trade that fixes it in one or two words "
        "(for example Drywall, Painting, Electrical, Tile).\n\nITEM: "
        + punch_source(fields)[:2000] + '\n\nReply as JSON with the keys '
        '"description" and "trade".', json_mode=True, max_tokens=600)


def punch_check(fields, text):
    got = _json(text)
    out = {"description": re.sub(r"\s+", " ", str(got.get("description")
                                                  or "")).strip()[:300],
           "trade": re.sub(r"\s+", " ", str(got.get("trade") or ""))
           .strip()[:40]}
    if not out["description"]:
        raise AIReplyError("The AI didn't send back a wording. Try again.")
    _guard(punch_source(fields), {"description": out["description"]})
    return out
