"""Live links to accounting and suppliers: what the links share.

The links (each reads only; nothing is written to the other program):

  acct_qbo.py        QuickBooks Online   your own free Intuit app keys
  acct_acumatica.py  Acumatica           your own site and sign-in
  acct_sage300.py    Sage 300 CRE        read on this PC (Windows only)
  supplier_abc.py    ABC Supply          your own free ABC Supply keys

Why your own keys: like the Procore link (procore_api.py), a sign-in
secret can't ship inside a program whose source is public, and none of
these services charge a company for keys to its own data. Keys stay on
this computer, encrypted for this user (secretstore), and are never
logged.

An accounting link hands the job's costs over as a table (HEAD and rows),
and costs() turns it into Direct Costs through the same reader the file
import uses (pm/cost_import.py), so a cost code, a category and a date
are understood the same way from a file and from a link.

No Qt here (acct_link_ui.py is the windows).
"""
import json
import logging
import re
import urllib.error
import urllib.parse
import urllib.request

from . import policy
from .dmoney import c2 as _c2

log = logging.getLogger(__name__)

CATEGORY = "accounting"
TIMEOUT = 60
HEAD = ["Date", "Vendor", "Cost Code", "Category", "Amount", "Description",
        "Invoice", "Quantity", "Unit", "Link Key"]


class LinkError(Exception):
    """Said to the user in plain words."""


class SignInRefused(LinkError):
    """The service refused the keys, the code or the saved sign-in."""


class Unauthorized(Exception):
    """401: the caller signs in again or says so."""


def _why(raw):
    """The service's own words for an error, short."""
    try:
        j = json.loads(raw)
    except ValueError:
        return ""
    found = []

    def walk(v, depth=0):
        if depth > 4 or len(found) >= 2:
            return
        if isinstance(v, dict):
            for k in ("error_description", "exceptionMessage", "Message",
                      "message", "Detail", "error"):
                if isinstance(v.get(k), str) and v[k].strip():
                    found.append(v[k].strip())
                    return
            for x in v.values():
                walk(x, depth + 1)
        elif isinstance(v, list):
            for x in v[:3]:
                walk(x, depth + 1)
    walk(j)
    return "; ".join(found)[:240]


def send(name, url, method=None, headers=None, body=None, form=None,
         opener=None, timeout=TIMEOUT):
    """One call. Returns (status, parsed JSON or {}). `body` goes as JSON,
    `form` as a web form. Raises Unauthorized on 401 and LinkError, in
    plain words that name the service, on anything else that failed."""
    policy.check(CATEGORY, url)
    if not str(url).lower().startswith("https://") and \
            not re.match(r"http://(127\.0\.0\.1|localhost)[:/]", str(url)):
        raise LinkError(f"{name}'s address must start with https://.")
    headers = dict(headers or {})
    headers.setdefault("Accept", "application/json")
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    elif form is not None:
        data = urllib.parse.urlencode(form).encode("utf-8")
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    req = urllib.request.Request(
        url, data=data, headers=headers,
        method=method or ("POST" if data is not None else "GET"))
    try:
        with (opener.open if opener else urllib.request.urlopen)(
                req, timeout=timeout) as resp:
            status = resp.status
            raw = resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        raw = ""
        try:
            raw = e.read().decode("utf-8", "replace")
        except Exception:                                 # noqa: BLE001
            pass
        why = _why(raw)
        if e.code == 401:
            raise Unauthorized(why) from e
        if e.code == 403:
            raise LinkError(
                f"{name} says this sign-in isn't allowed to see that"
                + (f" ({why})" if why else "") + ".") from e
        if e.code == 429:
            raise LinkError(f"{name} is asking to slow down. Wait a minute "
                            "and try again.") from e
        raise LinkError(f"{name} answered with error {e.code}"
                        + (f": {why}" if why else ".")) from e
    except (urllib.error.URLError, OSError) as e:
        raise LinkError(f"{name} couldn't be reached. Check the internet "
                        f"connection and the address ({e}).") from e
    if not raw.strip():
        return status, {}
    try:
        return status, json.loads(raw)
    except ValueError as e:
        raise LinkError(f"{name}'s answer couldn't be read.") from e


# ---- what a cost is filed under ------------------------------------------

_CODE = re.compile(r"^\s*(\d{2}[ .-]?\d{2}[ .-]?\d{2}(?:\.\d{2})?|"
                   r"\d{1,3}[-.]\d{2,4})\b")
_CATS = (("Labor", ("labor", "labour", "payroll", "wages")),
         ("Subcontractor", ("subcontract", "sub-contract", "subs ",
                            "subs:", "sub ")),
         ("Equipment", ("equipment", "rental", "equip")),
         ("Material", ("material", "supplies", "lumber", "concrete")),
         ("Overhead", ("overhead", "general conditions")))


def leading_code(name):
    """The cost code a name starts with ("03 30 00 Concrete" -> "03 30
    00", "3-100 Footings" -> "3-100"), else ""."""
    m = _CODE.match(str(name or "").split(":")[-1])
    return m.group(1) if m else ""


def pick_code(names, how="auto"):
    """The cost code for a cost line from the names it is filed under:
    names = {"item": ..., "class": ..., "account": ...}. `how` is one of
    those to always use that one, or "auto": the first that starts with a
    code number, else the item, the class, then the account by name."""
    names = {k: " ".join(str(v or "").split()) for k, v in names.items()}
    if how in names:
        n = names[how]
        return leading_code(n) or n.split(":")[-1].strip()
    for k in ("item", "class", "account"):
        c = leading_code(names.get(k))
        if c:
            return c
    for k in ("item", "class", "account"):
        if names.get(k):
            return names[k].split(":")[-1].strip()
    return ""


def guess_category(*texts):
    """Labor / Material / Subcontractor / Equipment / Overhead from the
    words in an account, item or class name; "Other" when none says."""
    t = " ".join(str(x or "") for x in texts).lower() + " "
    for cat, words in _CATS:
        if any(w in t for w in words):
            return cat
    return "Other"


def costs(rows, source):
    """(records, problems): a link's rows (HEAD order) as Direct Costs."""
    from .pm import cost_import
    if not rows:
        return [], []
    return cost_import.records(HEAD, rows, source=source)


def bring_in(store, rows, source):
    """Add or update the job's Direct Costs from a link's rows. Returns
    cost_import.sync()'s counts plus "problems"."""
    from .pm import cost_import
    recs, problems = costs(rows, source)
    out = cost_import.sync(store, recs)
    out["problems"] = problems
    return out


def summary(res, what):
    """One or two plain sentences for the window."""
    msg = (f"{res['added']} cost(s) added"
           + (f", {res['updated']} brought up to date" if res["updated"]
              else "")
           + f" from {what} (${_c2(abs(res['total'])):,.2f}"
           + (" less" if res["total"] < 0 else "") + ").")
    if res["same"]:
        msg += f" {res['same']} were already here."
    if res["locked"]:
        msg += (f" {res['locked']} changed in accounting but are locked "
                "here and were left as they are.")
    return msg
