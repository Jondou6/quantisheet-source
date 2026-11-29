"""A saved email (.eml or .msg) opened or dropped on QuantiSheet (Nov
28): the PDFs attached to it open. A whole email dragged out of the new
Outlook arrives as .eml, classic Outlook saves .msg, and other mail
programs save one or the other.

The .zip files attached are saved too, for the window to open the PDFs
inside them (app/zipdrop.py). Everything is saved in Downloads\\QuantiSheet.

An email is somebody else's file, so nothing in it is trusted: only
attachments named .pdf (that start with %PDF) or .zip (that really are
one) are saved, under cleaned-up names; sizes and counts are capped;
nothing in the message is run, shown or followed, and its text is not
read. An email inside the email is looked into the same way, to a
limit. The .eml itself is never changed.
"""
import email
import email.policy
import logging
import os

log = logging.getLogger(__name__)

MAX_EML = 300 * 1024 ** 2             # a saved email larger than this is
MAX_FILES = 40                        # not read at all
MAX_DEPTH = 3


ENDINGS = (".eml", ".msg")


def is_eml_name(name):
    return str(name or "").lower().endswith(ENDINGS)


def _attachments(msg, depth=0):
    """(file name, bytes) for each attachment, emails inside included."""
    if depth > MAX_DEPTH:
        return
    if msg.get_content_type() == "message/rfc822":
        inner = msg.get_payload()
        for sub in inner if isinstance(inner, list) else []:
            yield from _attachments(sub, depth + 1)
        return
    if msg.is_multipart():
        for part in msg.iter_parts():
            yield from _attachments(part, depth)
        return
    name = msg.get_filename()
    if not name:
        return
    try:
        data = msg.get_payload(decode=True)
    except Exception:                                     # noqa: BLE001
        data = None
    if not data:
        return
    if str(name).lower().endswith(".eml"):
        try:
            inner = email.message_from_bytes(data,
                                             policy=email.policy.default)
        except Exception:                                 # noqa: BLE001
            return
        yield from _attachments(inner, depth + 1)
    else:
        yield str(name), data


def extract(path, folder=None):
    """Save the PDFs and .zip files attached to the saved email `path`:

        {"paths": [...], "left_out": n,
         "error": None | "too big" | "not an email" | "nothing"}"""
    from . import browserhost, outlookdrop
    res = {"paths": [], "left_out": 0, "error": None}
    try:
        if os.path.getsize(path) > MAX_EML:
            res["error"] = "too big"
            return res
        with open(path, "rb") as f:
            raw = f.read()
        if str(path).lower().endswith(".msg") or \
                raw[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
            # saved by classic Outlook: a compound file (app/msgfile.py)
            from . import msgfile
            found = msgfile.attachments(raw)
        else:
            msg = email.message_from_bytes(raw, policy=email.policy.default)
            if not msg.keys():
                res["error"] = "not an email"
                return res
            found = _attachments(msg)
    except Exception:                                     # noqa: BLE001
        res["error"] = "not an email"
        return res
    folder = folder or browserhost.folder()
    try:
        for name, data in found:
            if not outlookdrop._takes(name):
                continue
            is_zip = name.lower().endswith(".zip")
            real = outlookdrop._is_zip(data) if is_zip \
                else outlookdrop.is_pdf(data)
            if not real or len(res["paths"]) >= MAX_FILES or \
                    len(data) > outlookdrop.MAX_BYTES:
                res["left_out"] += 1
                continue
            try:
                res["paths"].append(outlookdrop._save(folder, name, data))
            except OSError:
                log.info("an email attachment was not saved", exc_info=True)
                res["left_out"] += 1
    except Exception:                                     # noqa: BLE001
        log.info("the saved email could not be read through", exc_info=True)
    if not res["paths"]:
        res["error"] = "nothing"
    log.info("email drop: %d file(s) saved, %d left out", len(res["paths"]),
             res["left_out"])
    return res


def message(res):
    err = res.get("error")
    if err == "too big":
        return ("That saved email is too large to read here. Open it in "
                "your mail program and drag the PDF onto QuantiSheet.")
    if err == "not an email":
        return "That file couldn't be read as a saved email."
    if err == "nothing":
        return "There is no PDF attached to that email."
    n = len(res["paths"])
    text = (f"{n} attachment{'s' if n != 1 else ''} from the email saved in "
            "Downloads\\QuantiSheet.")
    if res.get("left_out"):
        text += f" {res['left_out']} left out (not a PDF, or too big)."
    return text
