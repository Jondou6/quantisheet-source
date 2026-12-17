"""The Bid Board, its hit rate and Why Us for QuantiSheet on the web
(Dec 11, the bid-hit ratio work): the desktop's own bidboard.py and
whyus.py, run in the browser by web-bidboard.js through web-py.js. The
board and the Why Us profile live in the per-user folder, which the web
build keeps in the browser's own storage (IndexedDB) - never uploaded.

    board_list   {}                        every bid, the lists the page
                                           needs (statuses, reasons...)
    board_save   {item}                    add or change one bid
    board_remove {id}                      take one off the board
    board_status {id, status, amount?, lost_reason?, lost_note?}
    board_hit    {by?}                     hit rate grouped, why we lost,
                                           bids per month
    whyus_get    {}                        the Why Us profile
    whyus_set    {profile}                 keep it (photos no project uses
                                           are removed)
    whyus_photo  {path}                    keep a picked photo (shrunk);
                                           its stored name
"""
from . import bidboard as B
from . import whyus


def _lists():
    return {"statuses": list(B.STATUSES), "sectors": list(B.SECTORS),
            "lost_reasons": list(B.LOST_REASONS),
            "meeting": [list(x) for x in B.MEETING],
            "fields": list(B.FIELDS), "by": [list(x) for x in B.BY]}


def _row(o, same=None):
    o = dict(o)
    o["state"] = B.state_of(o)
    if same and o["id"] in same:
        o["same"] = f"#{same[o['id']][0]}: {same[o['id']][1]}"
    return o


def board_list():
    items = B.load()
    items.sort(key=B.sort_key)
    same = B.groups(items)
    return {"items": [_row(o, same) for o in items], **_lists()}


def board_save(item):
    if not isinstance(item, dict):
        raise ValueError("item must be an object")
    try:
        o = B.save(item)
    except B.BoardError as e:
        raise ValueError(str(e)) from None
    dups = B.duplicates(o)
    return {"item": _row(o), "same_as": [
        {"project": x["project"], "gc": x["gc"], "status": x["status"],
         "why": w} for x, w in dups]}


def board_remove(id):                                     # noqa: A002
    B.remove(str(id))
    return {"removed": str(id)}


def board_status(id, status, amount=None, lost_reason=None,  # noqa: A002
                 lost_note=None):
    try:
        o = B.set_status(str(id), status,
                         B.parse_amount(amount) if amount else None,
                         lost_reason, lost_note)
    except B.BoardError as e:
        raise ValueError(str(e)) from None
    return {"item": _row(o)}


def board_hit(by="gc"):
    items = B.load()
    try:
        rows = B.hit_rate(items, by or "gc")
    except B.BoardError as e:
        raise ValueError(str(e)) from None
    return {"by": by or "gc", "rows": rows,
            "lost": B.lost_reasons(items),
            "months": B.bids_per_month(items), **_lists()}


def whyus_get():
    p = whyus.profile()
    for x in p["projects"]:
        x["has_photo"] = bool(whyus.photo_path(x["photo"]))
    return {"profile": p}


def whyus_set(profile):
    if not isinstance(profile, dict):
        raise ValueError("profile must be an object")
    return {"profile": whyus.save_profile(profile)}


def whyus_photo(path):
    import os
    if not path or not os.path.isfile(path):
        raise ValueError("No picture to keep.")
    try:
        return {"photo": whyus.store_photo(path)}
    finally:
        try:
            os.remove(path)            # the browser's copy of the pick
        except OSError:
            pass


CALLS = {"board_list": board_list, "board_save": board_save,
         "board_remove": board_remove, "board_status": board_status,
         "board_hit": board_hit, "whyus_get": whyus_get,
         "whyus_set": whyus_set, "whyus_photo": whyus_photo}
