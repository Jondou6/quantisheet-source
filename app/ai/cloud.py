"""Optional connection to Claude with the user's own API key (plan item 7,
part 2). Off by default: until someone picks it in Review > AI
Connection, every AI feature stays on the local model and no document
text leaves the PC.

When it is on, the AI features (summaries, spec checks, RFIs found in
the documents, Ask the Project, proposal drafts, ...) send their prompt -
which carries document text - to Anthropic's API instead of Ollama, over
HTTPS, with the key the user typed. The key is kept in the computer's own
key store (secretstore: Windows' encryption, the macOS Keychain or the
Linux keyring). The IT department can turn this off on its own
(DisableCloudAI) or with every AI feature (DisableAI) or all internet use
(OfflineMode).

Calls go through Anthropic's official Python SDK (`anthropic`).
"""
import logging
import re

log = logging.getLogger(__name__)

PROVIDER = "ai_provider"  # settings: "local" (default), "claude" or
                          # "other" (another AI service, app/ai/compat.py)
MODEL_SETTING = "ai_claude_model"
KEY_SECRET = "ai_claude_key"      # secretstore
MODELS = (                          # (id, what to tell the user)
    ("claude-opus-5-5", "Claude Opus 5.5 - the most capable (default)"),
    ("claude-sonnet-5-5", "Claude Sonnet 5.5 - faster, half the price"),
    ("claude-haiku-5-5", "Claude Haiku 5.5 - fastest and cheapest"),
)
DEFAULT_MODEL = MODELS[0][0]
HOST = "api.anthropic.com"
MAX_TOKENS = 16000                 # one reply (non-streaming)
STREAM_TOKENS = 4096               # a short streamed draft
TIMEOUT = 600.0
FALLBACK_BETA = "server-side-fallback-2026-07-01"


class CloudError(RuntimeError):
    pass


def enabled():
    from .. import settings
    return settings.get(PROVIDER) == "claude"


def model():
    from .. import settings
    m = settings.get(MODEL_SETTING) or DEFAULT_MODEL
    return m if m in {x for x, _ in MODELS} else DEFAULT_MODEL


def key():
    from .. import secretstore
    return secretstore.get_secret(KEY_SECRET)


def save(provider, api_key=None, model_id=None):
    """Remember the choice. api_key None keeps the stored key; "" clears."""
    from .. import secretstore, settings
    if provider not in ("local", "claude", "other"):
        raise ValueError(provider)
    settings.set(PROVIDER, provider)
    if model_id:
        settings.set(MODEL_SETTING, model_id)
    if api_key is not None:
        secretstore.set_secret(KEY_SECRET, api_key.strip())


def check_allowed():
    """Raise CloudError when the IT department has turned this off."""
    from .. import policy
    for cat in ("ai", "cloudai"):
        try:
            policy.check(cat, f"https://{HOST}")
        except policy.Blocked as e:
            raise CloudError(str(e)) from None


def _client(api_key=None):
    try:
        import anthropic
    except ImportError:
        raise CloudError("This copy of QuantiSheet doesn't include the "
                         "Claude connection (the 'anthropic' package).") \
            from None
    k = api_key if api_key is not None else key()
    if not k:
        raise CloudError("Type your Claude API key in Review > AI "
                         "Connection (from console.anthropic.com).")
    return anthropic.Anthropic(api_key=k, timeout=TIMEOUT, max_retries=2)


def _explain(e):
    """A CloudError a user understands, from an SDK error."""
    import anthropic
    if isinstance(e, anthropic.AuthenticationError):
        return CloudError("Claude didn't accept the API key. Check it in "
                          "Review > AI Connection.")
    if isinstance(e, anthropic.PermissionDeniedError):
        return CloudError("That API key isn't allowed to use "
                          f"{model()}. Pick another model or check the key's "
                          "workspace.")
    if isinstance(e, anthropic.NotFoundError):
        return CloudError(f"Claude doesn't know the model {model()}.")
    if isinstance(e, anthropic.RateLimitError):
        return CloudError("Claude is busy for this key (rate limit). Try "
                          "again in a minute.")
    if isinstance(e, anthropic.BadRequestError):
        return CloudError(f"Claude refused the request: {e.message[:200]}")
    if isinstance(e, anthropic.APIStatusError):
        return CloudError(f"Claude error {e.status_code}. Try again later.")
    if isinstance(e, anthropic.APIConnectionError):
        return CloudError("Can't reach Claude (api.anthropic.com). Check "
                          "the internet connection.")
    return CloudError(f"Claude error ({e.__class__.__name__}).")


def _params(prompt, json_mode, max_tokens, effort=None):
    system = ("You are the AI assistant inside QuantiSheet, a construction "
              "PDF, takeoff and estimating program. Answer exactly what is "
              "asked, in plain text.")
    if json_mode:
        system += (" Reply with one JSON object and nothing else: no code "
                   "fence, no words before or after it.")
    p = {"model": model(), "max_tokens": max_tokens, "system": system,
         "messages": [{"role": "user", "content": prompt}],
         "betas": [FALLBACK_BETA], "fallbacks": "default"}
    if effort:
        p["output_config"] = {"effort": effort}
    return p


def _text_of(msg):
    if getattr(msg, "stop_reason", None) == "refusal":
        raise CloudError("Claude declined to answer this one.")
    return "".join(b.text for b in msg.content
                   if getattr(b, "type", "") == "text")


def _unfence(text):
    m = re.match(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", text, re.S)
    return m.group(1) if m else text


def complete(prompt, json_mode=False):
    """One whole reply from Claude (what review._ollama returns)."""
    check_allowed()
    client = _client()
    try:
        import anthropic
        with client.beta.messages.stream(
                **_params(prompt, json_mode, MAX_TOKENS)) as s:
            msg = s.get_final_message()
    except CloudError:
        raise
    except anthropic.AnthropicError as e:
        raise _explain(e) from None
    text = _text_of(msg)
    return _unfence(text) if json_mode else text


def stream(prompt, on_text=None):
    """A short reply, streamed: on_text(piece) as text arrives."""
    check_allowed()
    client = _client()
    out = []
    try:
        import anthropic
        with client.beta.messages.stream(
                **_params(prompt, False, STREAM_TOKENS, effort="low")) as s:
            for piece in s.text_stream:
                out.append(piece)
                if on_text:
                    on_text(piece)
            msg = s.get_final_message()
    except CloudError:
        raise
    except anthropic.AnthropicError as e:
        raise _explain(e) from None
    if getattr(msg, "stop_reason", None) == "refusal" and not out:
        raise CloudError("Claude declined to answer this one.")
    return "".join(out)


def test_key(api_key, model_id=None):
    """A tiny request to check a key: returns the model that answered."""
    check_allowed()
    client = _client(api_key)
    try:
        import anthropic
        msg = client.messages.create(
            model=model_id or model(), max_tokens=64,
            output_config={"effort": "low"},
            messages=[{"role": "user", "content": "Reply with: OK"}])
    except anthropic.AnthropicError as e:
        raise _explain(e) from None
    return msg.model
