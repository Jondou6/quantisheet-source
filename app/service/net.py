"""The service desk's only network calls (Dec 12). Each
is opt-in and runs only when a person presses a button:

  * an address looked up on OpenStreetMap (schedule.geocode), once the
    office turns that on in the Dispatch Calendar;
  * a text sent through the office's own the text service account (messages);
  * a pay link made, or checked, on the office's own the card processor account
    (payments).

Everything else in app/service stays off the network. The web version
(Pyodide) has no sockets: these raise there and the windows say so.
"""
import json
import sys
from urllib import error as _err
from urllib import request as _req


class NetError(RuntimeError):
    pass


def fetch(url, data=None, headers=None, method=None, timeout=20):
    """The response body; NetError with the service's own message on an
    HTTP error (the card processor and the text service put it in JSON)."""
    if sys.platform == "emscripten":
        raise NetError("This is done in QuantiSheet on a computer.")
    req = _req.Request(url, data=data, headers=headers or {},
                       method=method or ("POST" if data else "GET"))
    try:
        with _req.urlopen(req, timeout=timeout) as r:
            return r.read()
    except _err.HTTPError as e:
        try:
            got = json.loads(e.read() or b"{}")
            msg = (got.get("error") or {}).get("message") if isinstance(
                got.get("error"), dict) else got.get("message")
        except Exception:                                 # noqa: BLE001
            msg = None
        raise NetError(msg or str(e)) from e
    except OSError as e:
        raise NetError(f"couldn't connect ({e})") from e
