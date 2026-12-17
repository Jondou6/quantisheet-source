"""quantisheet:// links (Jon, Nov 25: the browser extension "Open in
QuantiSheet").

The extension saves a PDF to this computer, then opens

    quantisheet://open?path=<the saved file>

Windows starts QuantiSheet with that link as its argument (the setup
registers the link type), and files() turns it into the file to open.
Nothing is downloaded or run from a link: it can only name a PDF that is
already on this computer. Anything else - another kind of file, a network
(UNC) path, a web address, a file that doesn't exist - is ignored.

Team Chat's buttons (Dec 12, chatpost.py) open

    quantisheet://item?job=<job>&tool=rfi&id=<record>&no=RFI-004
    quantisheet://item?job=<job>&tool=pdf&file=<name.pdf>&page=3

item_from() reads one: only short plain words (a job's name, a Project
Center tool, a record id, a file NAME - never a path), which the running
window looks up among its own recent projects.
"""
import os
from urllib.parse import parse_qs, unquote, urlsplit

SCHEME = "quantisheet"
MAX_LINK = 2000


def path_from(link):
    """The local PDF a quantisheet://open link names, or None."""
    if not isinstance(link, str) or len(link) > MAX_LINK:
        return None
    try:
        u = urlsplit(link.strip().strip('"'))
    except ValueError:
        return None
    if u.scheme.lower() != SCHEME or \
            (u.netloc or u.path.strip("/")).lower() != "open":
        return None
    raw = (parse_qs(u.query).get("path") or [""])[0]
    path = unquote(raw) if "%" in raw else raw
    if not path or "\x00" in path:
        return None
    # this computer's own drives only: no \\server\share, no //host, no
    # web address or device path
    if path.startswith(("\\\\", "//")) or "://" in path:
        return None
    if not os.path.isabs(path) or not path.lower().endswith(".pdf"):
        return None
    path = os.path.normpath(path)
    if not os.path.isfile(path):
        return None
    return path


def ref_from(link):
    """The Estimating Link drill-down ref (QS-xxxxxx) on a
    quantisheet://open link, or "" (Dec 12)."""
    if not isinstance(link, str) or len(link) > MAX_LINK:
        return ""
    try:
        q = parse_qs(urlsplit(link.strip().strip('"')).query)
    except ValueError:
        return ""
    from .estlink import parse_ref
    return parse_ref((q.get("ref") or [""])[0])


def files(argv):
    """The PDFs named by quantisheet:// links among the arguments."""
    out = []
    try:                    # IT may turn the add-on's links off
        from . import policy
        if policy.on("DisableBrowserAddon"):
            return out
    except Exception:                                     # noqa: BLE001
        pass
    for a in argv[1:]:
        if isinstance(a, str) and a.lower().startswith(SCHEME + ":"):
            p = path_from(a)
            if p:
                out.append(p)
                ref = ref_from(a)       # a Estimating Link drill-down
                if ref:
                    try:
                        from .estlink import remember_drill
                        remember_drill(p, ref)
                    except Exception:                     # noqa: BLE001
                        pass
    return out


ITEM_KEYS = ("job", "tool", "id", "no", "file", "page", "sheet", "do")


def item_from(link):
    """A quantisheet://item link's fields (job, tool, id, no, file, page,
    sheet, do), or None. A file is a name only: no folder, no drive."""
    if not isinstance(link, str) or len(link) > MAX_LINK:
        return None
    try:
        u = urlsplit(link.strip().strip('"'))
    except ValueError:
        return None
    if u.scheme.lower() != SCHEME or \
            (u.netloc or u.path.strip("/")).lower() != "item":
        return None
    q = parse_qs(u.query)
    out = {}
    for k in ITEM_KEYS:
        v = (q.get(k) or [""])[0]
        if any(c in v for c in "\x00\r\n") or len(v) > 300:
            return None
        out[k] = v
    if not out["tool"] or not out["tool"].replace("_", "").isalnum():
        return None
    if out["file"] and (out["file"] != os.path.basename(out["file"]) or
                        "\\" in out["file"] or "/" in out["file"] or
                        not out["file"].lower().endswith(".pdf")):
        return None
    if out["page"] and not out["page"].isdigit():
        return None
    return out


def item_links(argv):
    """The quantisheet://item links among the arguments (as given)."""
    try:
        from . import policy
        if policy.on("DisableTeamChat"):
            return []
    except Exception:                                     # noqa: BLE001
        pass
    return [a for a in argv[1:] if isinstance(a, str) and item_from(a)]
