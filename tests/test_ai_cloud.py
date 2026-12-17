"""Cloud AI with the user's own API key (plan item 7, part 2, Dec 6): off by
default; when on, the AI features' prompts go to Cloud AI instead of the
local model; the IT department can turn it off. No real request is made
here - the SDK client is replaced."""
import os
from types import SimpleNamespace as NS

import pytest

from app import extnames, policy, settings
from app.ai import cloud, review

M_TOP, M_MID, M_FAST = (m for m, _l in extnames.CLOUD_AI_MODELS)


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
        return NS(stop_reason=self.stop, model=M_TOP,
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
    assert cloud.model() == M_TOP


def test_on_sends_prompts_to_cloud_ai(clean, monkeypatch):
    cloud.save("cloudai", api_key="ck-test", model_id=M_MID)
    assert cloud.enabled() and cloud.key() == "ck-test"
    fake = FakeClient()
    monkeypatch.setattr(cloud, "_client", lambda api_key=None: fake)
    assert review._localrt("Summarise this spec") == "Hello there"
    kw = fake.calls[0]
    assert kw["model"] == M_MID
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
    cloud.save("cloudai", api_key="k")
    fake = FakeClient(parts=('```json\n{"items": []}\n```',))
    monkeypatch.setattr(cloud, "_client", lambda api_key=None: fake)
    assert review._localrt("x", json_mode=True) == '{"items": []}'
    assert "JSON" in fake.calls[0]["system"]


def test_errors_become_ai_errors(clean, monkeypatch):
    cloud.save("cloudai", api_key="k")
    fake = FakeClient(stop="refusal", parts=())
    monkeypatch.setattr(cloud, "_client", lambda api_key=None: fake)
    with pytest.raises(review.AIError, match="declined"):
        review._localrt("x")
    import importlib
    sdk = importlib.import_module(extnames.CLOUD_AI_SDK)
    import httpx2
    req = httpx2.Request("POST", f"https://{extnames.CLOUD_AI_HOST}/v1/messages")
    err = sdk.AuthenticationError(
        "bad key", response=httpx2.Response(401, request=req), body=None)
    monkeypatch.setattr(cloud, "_client",
                        lambda api_key=None: FakeClient(error=err))
    with pytest.raises(review.AIError, match="API key"):
        review._localrt("x")
    conn = sdk.APIConnectionError(request=req)
    monkeypatch.setattr(cloud, "_client",
                        lambda api_key=None: FakeClient(error=conn))
    with pytest.raises(review.AIError, match="Can't reach Cloud AI"):
        review._localrt("x")


def test_no_key_says_where_to_put_it(clean):
    cloud.save("cloudai", api_key="")
    with pytest.raises(review.AIError, match="AI Connection"):
        review._localrt("x")


def test_it_can_turn_it_off(clean, monkeypatch):
    cloud.save("cloudai", api_key="k")
    monkeypatch.setattr(cloud, "_client", lambda api_key=None: FakeClient())
    for off in ("cloudai", "ai"):
        monkeypatch.setattr(policy, "allowed", lambda cat, o=off: cat != o)
        with pytest.raises(review.AIError, match="IT department"):
            review._localrt("x")
    assert extnames.CLOUD_AI_HOST in policy.NETWORK["cloudai"][1]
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
    dlg.cloudai.setChecked(True)
    assert dlg.key.isEnabled()
    dlg.save()                                   # no key yet: stays open
    assert not cloud.enabled() and "API key" in dlg.status.text()
    dlg.key.setText("ck-abc")
    dlg.model.setCurrentIndex(dlg.model.findData(M_FAST))
    assert dlg.test() and tried == [("ck-abc", M_FAST)]
    dlg.save()
    assert cloud.enabled() and cloud.key() == "ck-abc"
    assert cloud.model() == M_FAST
    # back to local keeps the key for next time
    dlg = cloud_ui.open_dialog(show=False)
    assert dlg.cloudai.isChecked()
    dlg.local.setChecked(True)
    dlg.save()
    assert not cloud.enabled() and cloud.key() == "ck-abc"
    # IT turned it off: the choice can't be made
    monkeypatch.setattr(policy, "allowed", lambda cat: cat != "cloudai")
    dlg = cloud_ui.open_dialog(show=False)
    assert not dlg.cloudai.isEnabled() and "IT department" in \
        dlg.status.text()
