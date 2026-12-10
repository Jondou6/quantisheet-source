"""Signing templates and bulk send, on top of esign.

A signing template keeps where the boxes go (page, place, kind, whose
they are), the signer roles ("Subcontractor", "Project Manager"), the
subject and the message, so the next lien waiver or subcontract is ready
to send in one step. Templates live in sign_templates.json beside the
settings and can be saved to a .qssign file to hand to a co-worker.

Bulk send sends the same PDF to a list of people as separate requests:
each person gets their own copy to sign, their own link and their own
signed PDF. One signer row is the person from the list; the other rows
(you, say) sign every copy.
"""
import csv
import io
import json
import os
import re
import uuid

import fitz

from . import esign, settings

FILE = "sign_templates.json"
EXT = ".qssign"
MAX_BULK = 200
_EMAIL = re.compile(r"[^@\s<>,;]+@[^@\s<>,;]+\.[^@\s<>,;]+")


# ------------------------------------------------------------- templates
def _path():
    return os.path.join(settings.DIR, FILE)


def templates():
    """{name: template}"""
    try:
        with open(_path(), encoding="utf-8") as f:
            got = json.load(f)
        return got if isinstance(got, dict) else {}
    except (FileNotFoundError, ValueError):
        return {}


def _save(all_):
    os.makedirs(settings.DIR, exist_ok=True)
    tmp = _path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(all_, f, indent=1)
    os.replace(tmp, _path())


def make(doc, name, roles=(), title="", message="", days=30):
    """A template from the boxes on `doc`. Raises ESignError when there
    are none."""
    fl = esign.fields(doc)
    if not fl:
        raise esign.ESignError("Place the signature boxes first, then "
                               "save them as a template.")
    name = (name or "").strip()
    if not name:
        raise esign.ESignError("Give the template a name.")
    n = max(f["signer"] for f in fl) + 1
    roles = [str(r).strip() for r in roles][:n]
    roles += [f"Signer {i + 1}" for i in range(len(roles), n)]
    roles = [r or f"Signer {i + 1}" for i, r in enumerate(roles)]
    out = []
    for f in fl:
        r = doc[f["page"]].mediabox
        out.append({"page": f["page"], "rect": [round(v, 3)
                                                for v in f["rect"]],
                    "kind": f["kind"], "signer": f["signer"],
                    "required": bool(f["required"]),
                    "size": [round(r.width, 3), round(r.height, 3)]})
    return {"name": name, "roles": roles, "title": title or "",
            "message": message or "", "days": int(days or 30),
            "fields": out}


def save(tpl):
    all_ = templates()
    all_[tpl["name"]] = tpl
    _save(all_)
    return tpl


def delete(name):
    all_ = templates()
    if all_.pop(name, None) is not None:
        _save(all_)
        return True
    return False


def _clean(tpl):
    """A template read from a file, checked; raises ESignError."""
    try:
        fl = []
        for f in tpl["fields"]:
            if f["kind"] not in esign.KINDS:
                continue
            rect = [float(v) for v in f["rect"]][:4]
            size = [float(v) for v in f.get("size") or (0, 0)][:2]
            if len(rect) != 4 or len(size) != 2:
                continue
            fl.append({"page": int(f["page"]), "rect": rect,
                       "kind": f["kind"], "signer": int(f["signer"]),
                       "required": bool(f.get("required", True)),
                       "size": size})
        if not fl:
            raise ValueError("no fields")
        return {"name": str(tpl["name"]).strip()[:80] or "Template",
                "roles": [str(r)[:60] for r in tpl.get("roles") or []],
                "title": str(tpl.get("title") or "")[:200],
                "message": str(tpl.get("message") or "")[:4000],
                "days": max(1, min(180, int(tpl.get("days") or 30))),
                "fields": fl}
    except (KeyError, TypeError, ValueError):
        raise esign.ESignError("That file is not a QuantiSheet signing "
                               "template.") from None


def export_file(name, path):
    tpl = templates().get(name)
    if not tpl:
        raise esign.ESignError("No template with that name.")
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"quantisheet_signing_template": 1, **tpl}, f, indent=1)
    return path


def import_file(path):
    try:
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
    except (OSError, ValueError):
        raise esign.ESignError("That file is not a QuantiSheet signing "
                               "template.") from None
    if not isinstance(raw, dict):
        raise esign.ESignError("That file is not a QuantiSheet signing "
                               "template.")
    return save(_clean(raw))


def marks(doc, tpl):
    """(marks for apply_marks(), boxes left out because the PDF has fewer
    pages). A box is moved in proportion when the page is another size."""
    out, skipped = [], 0
    have = {(f["page"], f["kind"], f["signer"],
             tuple(round(v) for v in f["rect"])) for f in esign.fields(doc)}
    for f in tpl["fields"]:
        if f["page"] >= doc.page_count:
            skipped += 1
            continue
        box = doc[f["page"]].mediabox
        w, h = f.get("size") or (0, 0)
        sx = box.width / w if w else 1.0
        sy = box.height / h if h else 1.0
        x0, y0, x1, y1 = f["rect"]
        rect = [x0 * sx, y0 * sy, x1 * sx, y1 * sy]
        key = (f["page"], f["kind"], f["signer"],
               tuple(round(v) for v in rect))
        if key in have:                    # used twice: not doubled up
            continue
        have.add(key)
        out.append((f["page"], "add_rect", esign.field_payload(
            f["kind"], f["signer"], rect, required=f["required"])))
    return out, skipped


# ------------------------------------------------------------- bulk send
def parse_people(text):
    """Names and emails from a pasted list or a CSV file's text.
    Takes 'Name, email', 'email, Name', 'Name <email>', tab-separated
    columns and a bare email (the name is then the part before the @).
    Returns (people [{name, email}], lines it could not read)."""
    people, bad, seen = [], [], set()
    for raw in (text or "").replace("\r", "").split("\n"):
        line = raw.strip()
        if not line:
            continue
        m = _EMAIL.search(line)
        if not m:
            low = line.lower()
            if "email" in low or "e-mail" in low:      # a heading row
                continue
            bad.append(line)
            continue
        email = m.group(0).strip(".")
        rest = line[:m.start()] + " " + line[m.end():]
        try:
            cells = next(csv.reader(io.StringIO(rest.replace("\t", ","))))
        except (csv.Error, StopIteration):
            cells = [rest]
        cells = [c.strip(" <>\"'()") for c in cells]
        name = " ".join(c for c in cells if c).strip()
        if not name:
            name = email.split("@")[0].replace(".", " ").replace(
                "_", " ").title()
        if email.lower() in seen:
            continue
        seen.add(email.lower())
        people.append({"name": name, "email": email})
    return people, bad


def bulk_send(path, people, signers, slot=0, title="", message="",
              expires_days=30, provider="hub", client=None, email=True,
              progress=None):
    """One request per person in `people`, each put in row `slot` of
    `signers`. Returns (sent envelopes, [(person, why it failed)]). One
    failure does not stop the rest."""
    if not people:
        raise esign.ESignError("Add at least one person to send to.")
    if len(people) > MAX_BULK:
        raise esign.ESignError(f"Bulk send takes up to {MAX_BULK} people "
                               "at a time. Send the list in parts.")
    if not 0 <= slot < len(signers):
        raise esign.ESignError("Choose which signer the list fills.")
    title = title or os.path.splitext(os.path.basename(path))[0]
    batch = uuid.uuid4().hex[:10]
    sent, failed = [], []
    for i, p in enumerate(people):
        if progress and progress(i, len(people), p) is False:
            break
        row = [dict(s) for s in signers]
        row[slot] = dict(row[slot], name=p["name"], email=p["email"])
        try:
            env = esign.send(path, row, f"{title} - {p['name']}", message,
                             expires_days, provider=provider, client=client,
                             email=email)
        except Exception as e:      # one bad address must not stop the rest
            failed.append((p, str(e) or type(e).__name__))
            if isinstance(e, esign.ESignError) and not sent and i == 0 \
                    and "signer" in str(e).lower():
                break               # the boxes are wrong: every one fails
            continue
        env["batch"] = batch
        env["batch_title"] = title
        esign.remember(env)
        sent.append(env)
    return sent, failed


def summary(envs):
    """{batch id: {title, total, completed, waiting [names]}} for the
    tracker, from registry records."""
    out = {}
    for e in envs:
        b = e.get("batch")
        if not b:
            continue
        row = out.setdefault(b, {"title": e.get("batch_title") or "",
                                 "total": 0, "completed": 0, "waiting": []})
        row["total"] += 1
        if e.get("status") in ("completed", "signed", "finished"):
            row["completed"] += 1
        elif e.get("status") not in ("voided", "declined", "expired"):
            row["waiting"].append(e["title"].rsplit(" - ", 1)[-1])
    return out
