"""Optional connection to another AI service with the user's own key
(Dec 7, Roger: "talk to you or Grok Bot. Or any AI"). Off by default:
until someone picks "Another AI service" in Review > AI Connection,
every AI feature stays on the local model and no document text leaves
the PC.

Most AI services (and AI programs that run on the PC, such as LM Studio)
accept the same chat request: POST <address>/chat/completions with a
bearer key. So one connection covers them all; the user picks a service
from PRESETS or types an address, pastes their key and picks a model
(List Models asks the service which ones the key can use, so no model
name is written into the program and none goes stale).

An address on this PC (localhost) is the no-internet path: plain http is
allowed there and only DisableAI applies. Any other address must be
https, and DisableCloudAI, DisableAI and OfflineMode turn it off. Keys
are kept in the computer's own key store (secretstore: Windows'
encryption, the macOS Keychain or the Linux keyring), one per service.
Requests use the standard library; redirects are not followed, so the
key is only ever sent to the address the user typed.
"""
import json
import logging
import re
import urllib.error
import urllib.parse
import urllib.request

from .cloud import CloudError

log = logging.getLogger(__name__)

PROVIDER_VALUE = "other"           # cloud.PROVIDER == "other"
URL_SETTING = "ai_other_url"
MODEL_SETTING = "ai_other_model"
PRESET_SETTING = "ai_other_preset"
KEY_SECRET = "ai_other_key:"       # + host, in secretstore
TIMEOUT = 600
TEST_TIMEOUT = 30

# (id, what the user sees, address). The address is the part before
# /chat/completions in each service's own documentation.
PRESETS = (
    ("grok", "Grok (xAI)", "https://api.x.ai/v1"),
    ("openai", "ChatGPT (OpenAI)", "https://api.openai.com/v1"),
    ("gemini", "Gemini (Google)",
     "https://generativelanguage.googleapis.com/v1beta/openai"),
    ("openrouter", "OpenRouter - many AIs with one key",
     "https://openrouter.ai/api/v1"),
    ("pc", "An AI program on this PC (LM Studio, ...)",
     "http://localhost:1234/v1"),
    ("custom", "Another service - type its address", ""),
)
SYSTEM = ("You are the AI assistant inside QuantiSheet, a construction "
          "PDF, takeoff and estimating program. Answer exactly what is "
          "asked, in plain text.")
JSON_SYSTEM = (" Reply with one JSON object and nothing else: no code "
               "fence, no words before or after it.")


# -- settings ---------------------------------------------------------

def enabled():
    from .. import settings
    return settings.get("ai_provider") == PROVIDER_VALUE


def preset():
    from .. import settings
    p = settings.get(PRESET_SETTING) or PRESETS[0][0]
    return p if p in {x for x, _l, _u in PRESETS} else "custom"


def preset_url(pid):
    for x, _l, u in PRESETS:
        if x == pid:
            return u
    return ""


def address():
    from .. import settings
    return settings.get(URL_SETTING) or preset_url(preset())


def model():
    from .. import settings
    return (settings.get(MODEL_SETTING) or "").strip()


def _secret_name(url):
    return KEY_SECRET + (urllib.parse.urlparse(url).hostname or "")


def key(url=None):
    from .. import secretstore
    return secretstore.get_secret(_secret_name(url or address()))


def save(url, api_key=None, model_id=None, preset_id=None):
    """Remember the service. api_key None keeps its stored key; "" clears.
    The provider itself is set by cloud.save()."""
    from .. import secretstore, settings
    url = clean_url(url)
    settings.set(URL_SETTING, url)
    if preset_id:
        settings.set(PRESET_SETTING, preset_id)
    if model_id is not None:
        settings.set(MODEL_SETTING, model_id.strip())
    if api_key is not None:
        secretstore.set_secret(_secret_name(url), api_key.strip())


# -- address rules ----------------------------------------------------

def is_local(url):
    """True when the address is this PC (no internet is used)."""
    from . import models
    p = urllib.parse.urlparse(url)
    try:
        models.check_local(f"{p.scheme}://{p.netloc}")
        return True
    except models.NotLocalError:
        return False


def clean_url(url):
    """The address without a trailing slash, or CloudError when it isn't
    a plain https address (http only on this PC)."""
    raw = (url or "").strip().rstrip("/")
    if raw.endswith("/chat/completions"):
        raw = raw[:-len("/chat/completions")]
    p = urllib.parse.urlparse(raw)
    if (not raw or any(ord(c) < 33 or ord(c) == 127 for c in raw)
            or p.scheme not in ("http", "https") or not p.hostname
            or p.username or p.password or p.query or p.fragment
            or "\\" in raw):
        raise CloudError("Type the service's address, such as "
                     "https://api.example.com/v1.")
    if p.scheme == "http" and not is_local(raw):
        raise CloudError("The address must start with https:// (plain http "
                     "only for an AI program on this PC).")
    return raw


def check_allowed(url=None):
    """Raise CloudError when the IT department has turned this off."""
    from .. import policy
    url = clean_url(url or address())
    cats = ("ai",) if is_local(url) else ("ai", "cloudai")
    for cat in cats:
        try:
            policy.check(cat, url)
        except policy.Blocked as e:
            raise CloudError(str(e)) from None
    return url


# -- requests ---------------------------------------------------------

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **kw):
        return None


def _open(req, timeout):
    """Send a request (tests replace this). Redirects aren't followed."""
    return urllib.request.build_opener(_NoRedirect).open(req,
                                                         timeout=timeout)


def _host(url):
    return urllib.parse.urlparse(url).hostname or url


def _explain(e, url, model_id=""):
    """A CloudError a user understands."""
    E = CloudError
    host = _host(url)
    if isinstance(e, urllib.error.HTTPError):
        detail = ""
        try:
            body = json.loads(e.read(4000).decode("utf-8", "replace"))
            err = body.get("error", body)
            detail = (err.get("message") if isinstance(err, dict)
                      else str(err)) or ""
        except Exception:
            pass
        detail = re.sub(r"\s+", " ", str(detail))[:200]
        if e.code in (401, 403):
            return E(f"{host} didn't accept the API key. Check it in "
                     "Review > AI Connection.")
        if e.code == 404:
            return E(f"{host} doesn't know the model {model_id or '?'} "
                     "(or the address is wrong). Click List Models.")
        if e.code == 429:
            return E(f"{host} is busy for this key, or the key is out of "
                     "credit. Try again in a minute.")
        if 300 <= e.code < 400:
            return E(f"{host} sent the request somewhere else. Check the "
                     "address.")
        if 400 <= e.code < 500:
            return E(f"{host} refused the request"
                     + (f": {detail}" if detail else f" ({e.code})."))
        return E(f"{host} error {e.code}. Try again later.")
    if isinstance(e, (urllib.error.URLError, OSError)):
        return E(f"Can't reach {host}. Check the address and the internet "
                 "connection.")
    return E(f"{host} error ({e.__class__.__name__}).")


def _request(url, path, api_key, body=None):
    headers = {"Content-Type": "application/json",
               "User-Agent": "QuantiSheet"}
    if api_key:
        headers["Authorization"] = "Bearer " + api_key
    data = json.dumps(body).encode("utf-8") if body is not None else None
    return urllib.request.Request(url + path, data=data, headers=headers,
                                  method="POST" if data else "GET")


def _need(url, api_key, model_id):
    if not api_key and not is_local(url):
        raise CloudError("Type your API key for this service in Review > AI "
                     "Connection.")
    if not model_id:
        raise CloudError("Pick a model in Review > AI Connection (List Models "
                     "shows the ones your key can use).")


def _messages(prompt, json_mode):
    return [{"role": "system",
             "content": SYSTEM + (JSON_SYSTEM if json_mode else "")},
            {"role": "user", "content": prompt}]


def _unfence(text):
    m = re.match(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", text, re.S)
    return m.group(1) if m else text


def _text_of(reply, host):
    try:
        choice = reply["choices"][0]
        text = choice["message"].get("content") or ""
    except (KeyError, IndexError, TypeError, AttributeError):
        raise CloudError(f"{host} sent a reply QuantiSheet can't read.") \
            from None
    if isinstance(text, list):          # some services send parts
        text = "".join(p.get("text", "") for p in text
                       if isinstance(p, dict))
    if not text and choice.get("finish_reason") == "content_filter":
        raise CloudError(f"{host} declined to answer this one.")
    return text


def complete(prompt, json_mode=False):
    """One whole reply (what review._ollama returns)."""
    url = check_allowed()
    k, m = key(url), model()
    _need(url, k, m)
    req = _request(url, "/chat/completions", k,
                   {"model": m, "messages": _messages(prompt, json_mode),
                    "stream": False})
    try:
        with _open(req, TIMEOUT) as r:
            reply = json.loads(r.read().decode("utf-8", "replace"))
    except ValueError:
        raise CloudError(f"{_host(url)} sent a reply QuantiSheet can't "
                     "read.") from None
    except Exception as e:
        if isinstance(e, CloudError):
            raise
        raise _explain(e, url, m) from None
    text = _text_of(reply, _host(url))
    return _unfence(text) if json_mode else text


def stream(prompt, on_text=None):
    """A short reply, streamed: on_text(piece) as text arrives."""
    url = check_allowed()
    k, m = key(url), model()
    _need(url, k, m)
    req = _request(url, "/chat/completions", k,
                   {"model": m, "messages": _messages(prompt, False),
                    "stream": True})
    out = []
    try:
        with _open(req, TIMEOUT) as r:
            for raw in r:
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    piece = json.loads(data)["choices"][0]["delta"].get(
                        "content") or ""
                except (ValueError, KeyError, IndexError, TypeError,
                        AttributeError):
                    continue
                if piece:
                    out.append(piece)
                    if on_text:
                        on_text(piece)
    except Exception as e:
        if isinstance(e, CloudError):
            raise
        raise _explain(e, url, m) from None
    return "".join(out)


def list_models(url, api_key=None):
    """The model names the service offers this key, sorted."""
    url = check_allowed(url)
    k = api_key if api_key is not None else key(url)
    try:
        with _open(_request(url, "/models", k), TEST_TIMEOUT) as r:
            reply = json.loads(r.read().decode("utf-8", "replace"))
    except ValueError:
        raise CloudError(f"{_host(url)} didn't send a model list.") from None
    except Exception as e:
        if isinstance(e, CloudError):
            raise
        raise _explain(e, url) from None
    items = reply.get("data", reply.get("models", [])) \
        if isinstance(reply, dict) else reply
    names = set()
    for it in items or []:
        n = it.get("id") or it.get("name") if isinstance(it, dict) else it
        if isinstance(n, str) and n.strip():
            names.add(n.strip().removeprefix("models/"))
    return sorted(names)


def test_key(api_key, url, model_id):
    """A tiny request to check the key and model: returns the model that
    answered."""
    url = check_allowed(url)
    _need(url, api_key, model_id)
    req = _request(url, "/chat/completions", api_key,
                   {"model": model_id, "stream": False,
                    "messages": [{"role": "user",
                                  "content": "Reply with: OK"}]})
    try:
        with _open(req, TEST_TIMEOUT) as r:
            reply = json.loads(r.read().decode("utf-8", "replace"))
    except ValueError:
        raise CloudError(f"{_host(url)} sent a reply QuantiSheet can't "
                     "read.") from None
    except Exception as e:
        if isinstance(e, CloudError):
            raise
        raise _explain(e, url, model_id) from None
    _text_of(reply, _host(url))
    return reply.get("model") or model_id
