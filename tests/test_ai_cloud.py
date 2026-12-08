"""Claude with the user's own API key (plan item 7, part 2, Dec 6): off by
default; when on, the AI features' prompts go to Claude instead of the
local model; the IT department can turn it off. No real request is made
here - the SDK client is replaced."""
import os
from types import SimpleNamespace as NS

import pytest

from app import policy, settings
from app.ai import cloud, review


class FakeStream:
    def __init__(self, parts, stop="end_turn"):
        self.parts, self.stop = parts, stop

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    @property
    def text_stream(self):
        return iter(self.parts)

    def get_final_message(self):
        return NS(stop_reason=self.stop, model="claude-opus-5-5",
                  content=[NS(type="thinking", thinking=""),
                           NS(type="text", text="".join(self.parts))])


class FakeClient:
    def __init__(self, parts=("Hello", " there"), stop="end_turn",
                 error=None):
        self.calls = []
        outer = self

        class _M:
            def stream(self, **kw):
                outer.calls.append(kw)
                if error is not None:
                    raise error
                return FakeStream(list(parts), stop)

        self.beta = NS(messages=_M())


@pytest.fixture
def clean(monkeypatch, tmp_path):
    store = {}
    monkeypatch.setattr(settings, "get", lambda k, d=None: store.get(k, d))
    monkeypatch.setattr(settings, "set",
                        lambda k, v: store.__setitem__(k, v))
    from app import secretstore
    monkeypatch.setattr(secretstore, "get_secret",
                        lambda k: store.get("secret:" + k, ""))
    monkeypatch.setattr(secretstore, "set_secret",
                        lambda k, v: store.__setitem__("secret:" + k, v))
    monkeypatch.setattr(policy, "allowed", lambda cat: True)
    return store


def test_off_by_default(clean):
    assert not cloud.enabled()
    assert review._cloud() is None
    assert cloud.model() == "claude-opus-5-5"


def test_on_sends_prompts_to_claude(clean, monkeypatch):
    cloud.save("claude", api_key="sk-ant-test", model_id="claude-sonnet-5-5")
    assert cloud.enabled() and cloud.key() == "sk-ant-test"
    fake = FakeClient()
    monkeypatch.setattr(cloud, "_client", lambda api_key=None: fake)
    assert review._ollama("Summarise this spec") == "Hello there"
    kw = fake.calls[0]
    assert kw["model"] == "claude-sonnet-5-5"
    assert kw["messages"] == [{"role": "user",
                               "content": "Summarise this spec"}]
    assert kw["fallbacks"] == "default" and cloud.FALLBACK_BETA in \
        kw["betas"]
    assert "thinking" not in kw and kw["max_tokens"] == cloud.MAX_TOKENS
    # a streamed draft hands over pieces as they come
    got = []
    assert review.stream("Draft an RFI", on_text=got.append) == "Hello there"
    assert got == ["Hello", " there"]
    assert fake.calls[1]["output_config"] == {"effort": "low"}


def test_json_replies_lose_their_fence(clean, monkeypatch):
    cloud.save("claude", api_key="k")
    fake = FakeClient(parts=('```json\n{"items": []}\n```',))
    monkeypatch.setattr(cloud, "_client", lambda api_key=None: fake)
    assert review._ollama("x", json_mode=True) == '{"items": []}'
    assert "JSON" in fake.calls[0]["system"]


def test_errors_become_ai_errors(clean, monkeypatch):
    cloud.save("claude", api_key="k")
    fake = FakeClient(stop="refusal", parts=())
    monkeypatch.setattr(cloud, "_client", lambda api_key=None: fake)
    with pytest.raises(review.AIError, match="declined"):
        review._ollama("x")
    import anthropic
    import httpx2
    req = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    err = anthropic.AuthenticationError(
        "bad key", response=httpx2.Response(401, request=req), body=None)
    monkeypatch.setattr(cloud, "_client",
                        lambda api_key=None: FakeClient(error=err))
    with pytest.raises(review.AIError, match="API key"):
        review._ollama("x")
    conn = anthropic.APIConnectionError(request=req)
    monkeypatch.setattr(cloud, "_client",
                        lambda api_key=None: FakeClient(error=conn))
    with pytest.raises(review.AIError, match="Can't reach Claude"):
        review._ollama("x")


def test_no_key_says_where_to_put_it(clean):
    cloud.save("claude", api_key="")
    with pytest.raises(review.AIError, match="AI Connection"):
        review._ollama("x")


def test_it_can_turn_it_off(clean, monkeypatch):
    cloud.save("claude", api_key="k")
    monkeypatch.setattr(cloud, "_client", lambda api_key=None: FakeClient())
    for off in ("cloudai", "ai"):
        monkeypatch.setattr(policy, "allowed", lambda cat, o=off: cat != o)
        with pytest.raises(review.AIError, match="IT department"):
            review._ollama("x")
    assert "api.anthropic.com" in policy.NETWORK["cloudai"][1]
    assert "DisableCloudAI" in policy.SETTINGS


def test_unknown_model_falls_back_to_the_default(clean):
    clean[cloud.MODEL_SETTING] = "gpt-something"
    assert cloud.model() == cloud.DEFAULT_MODEL


def test_dialog(clean, monkeypatch):
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from app.ai import cloud_ui
    tried = []
    dlg = cloud_ui.open_dialog(show=False, tester=lambda k, m: tried.append(
        (k, m)) or m)
    assert dlg.local.isChecked() and not dlg.key.isEnabled()
    dlg.claude.setChecked(True)
    assert dlg.key.isEnabled()
    dlg.save()                                   # no key yet: stays open
    assert not cloud.enabled() and "API key" in dlg.status.text()
    dlg.key.setText("sk-ant-abc")
    dlg.model.setCurrentIndex(dlg.model.findData("claude-haiku-5-5"))
    assert dlg.test() and tried == [("sk-ant-abc", "claude-haiku-5-5")]
    dlg.save()
    assert cloud.enabled() and cloud.key() == "sk-ant-abc"
    assert cloud.model() == "claude-haiku-5-5"
    # back to local keeps the key for next time
    dlg = cloud_ui.open_dialog(show=False)
    assert dlg.claude.isChecked()
    dlg.local.setChecked(True)
    dlg.save()
    assert not cloud.enabled() and cloud.key() == "sk-ant-abc"
    # IT turned it off: the choice can't be made
    monkeypatch.setattr(policy, "allowed", lambda cat: cat != "cloudai")
    dlg = cloud_ui.open_dialog(show=False)
    assert not dlg.claude.isEnabled() and "IT department" in \
        dlg.status.text()
