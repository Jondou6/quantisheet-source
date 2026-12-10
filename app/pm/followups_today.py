"""Follow-ups due today, across every open bid package of the project.

Follow-ups Due on a bid package already writes the day 3 / 5 / 7 and
due-date reminders for that one package. This looks at all of them at
once, so the Home page can say "4 follow-ups due" and one click walks
through them. Nothing goes out by itself: each package is confirmed, and
each email opens in Outlook for review, from the bid mailbox (see
actions.bid_followups and mail.send).
"""
from .. import bid_followup as fu

STEP_WORDS = {"not_opened": "has not opened the invitation",
              "opened_no_click": "opened it but has not looked at the plans",
              "viewed_no_intent": "looked at the plans but has not answered",
              "due_reminder": "is bidding; bids are due soon"}


def scan(store, today=None):
    """[{"rec", "title", "due": [...], "calls": [...], "coverage": {...}}]
    for each open bid package with something to do today."""
    out = []
    for r in store.list("bidpkg"):
        if r.get("status") != "Open":
            continue
        due = fu.due(r, today)
        calls = fu.call_list(r, today)
        cov = fu.coverage(r, today)
        if due or calls or cov.get("alert"):
            out.append({"rec": r, "title": r.get("title") or "Bid package",
                        "due": due, "calls": calls, "coverage": cov})
    return out


def count(store, today=None):
    """How many follow-up emails are due today."""
    try:
        return sum(len(x["due"]) for x in scan(store, today))
    except Exception:                                     # noqa: BLE001
        return 0


def text(rows):
    """What is due, in plain lines."""
    if not rows:
        return "No follow-ups are due today."
    lines = []
    for x in rows:
        lines.append(f"{x['title']}:")
        for d in x["due"]:
            lines.append(f"  Email {d['company']}: "
                         f"{STEP_WORDS.get(d['step'], d['step'])}.")
        for c in x["calls"]:
            ph = f" at {c['phone']}" if c.get("phone") else ""
            lines.append(f"  Call {c['company']}{ph}: no answer yet.")
        if x["coverage"].get("alert"):
            lines.append(f"  Only {x['coverage']['likely']} bidding on "
                         f"{x['coverage']['trade']}.")
    return "\n".join(lines)


def send_all(ctx, store, today=None):
    """Run Follow-ups Due on each package that has emails due (each asks
    first, each email is reviewed). Returns how many packages changed."""
    from . import actions
    n = 0
    for x in scan(store, today):
        if not x["due"]:
            continue
        r = actions.bid_followups(ctx, x["rec"], today)
        if r is not None:
            store.save_record("bidpkg", r)
            n += 1
    return n


def run(center, today=None, ask=None):
    """Home card: show what is due and offer to go through the emails."""
    from PySide6.QtWidgets import QInputDialog, QMessageBox
    from . import actions
    rows = scan(center.store, today)
    emails = sum(len(x["due"]) for x in rows)
    if not emails:
        QMessageBox.information(center, "Follow-ups Due Today", text(rows))
        return 0
    box = QMessageBox(center)
    box.setWindowTitle("Follow-ups Due Today")
    box.setText(f"{emails} follow-up email(s) are due today.")
    box.setInformativeText(
        text(rows) + "\n\nEach one opens in Outlook for you to read before "
        "it is sent. Nothing goes out by itself.")
    go = box.addButton("Review and Send…", QMessageBox.AcceptRole)
    box.addButton("Not Now", QMessageBox.RejectRole)
    if ask is None:
        box.exec()
        if box.clickedButton() is not go:
            return 0
    elif not ask(box):
        return 0

    def choose(title, options):
        v, ok = QInputDialog.getItem(center, "Follow-ups", title, options,
                                     0, False)
        return v if ok else None
    ctx = actions.Ctx(center.store, ask=choose, notify=center.toast)
    n = send_all(ctx, center.store, today)
    center.home_dirty = True
    try:
        center.home.refresh()
    except Exception:                                     # noqa: BLE001
        pass
    return n
