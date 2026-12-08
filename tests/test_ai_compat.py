"""Another AI service with the user's own key (Dec 7, Roger: "need to add
Grok, ChatGPT, Gemini, etc" and "other users ... may have something
else"): off by default; when on, the AI features' prompts go to the
address the user picked with their key; plain http only on this PC; the
IT department can turn the online services off while an AI program on
this PC keeps working. No real request is made - compat._open is
replaced."""
import io
import json
import os
import urllib.error

import pytest

from app import policy, settings
from app.ai import cloud, compat, review


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeNet:
    """Records requests; answers chat, streamed chat and model lists."""

    def __init__(self, reply="Hello there", error=None, models=None):
        self.reqs, self.reply, self.error = [], reply, error
        self.models = models if models is not None else [
            {"id": "grok-b"}, {"id": "grok-a"}]

    def __call__(self, req, timeout):
        body = json.loads(req.data) if req.data else None
        self.reqs.append((req.full_url, dict(req.header_items()), body))
        if self.error is not None:
            raise self.error
        if req.full_url.endswith("/models"):
            return FakeResponse(json.dumps({"data": self.models}).encode())
        if body.get("stream"):
            lines = [f"data: {json.dumps({'choices': [{'delta': {'content': p}}]})}"
                     for p in ("Hello", " there")]
            lines += [": keep-alive", "data: [DONE]"]
            return FakeResponse("\n\n".join(lines).encode())
        return FakeResponse(json.dumps(
            {"model": body["model"], "choices": [
                {"message": {"role": "assistant", "content": self.reply},
                 "finish_reason": "stop"}]}).encode())


@pytest.fixture
def clean(monkeypatch):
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
    net = FakeNet()
    monkeypatch.setattr(compat, "_open", net)
    store["net"] = net
    return store


def _turn_on(url="https://api.x.ai/v1", k="xai-test", m="grok-a"):
    compat.save(url, api_key=k, model_id=m, preset_id="grok")
    cloud.save("other")


def test_off_by_default(clean):
    assert not compat.enabled() and review._cloud() is None
    assert compat.preset() == "grok"


def test_presets_cover_the_common_services_and_any_address():
    labels = " ".join(label for _p, label, _u in compat.PRESETS)
    for word in ("Grok", "ChatGPT", "Gemini", "OpenRouter", "this PC",
                 "type its address"):
        assert word in labels
    for _p, _l, url in compat.PRESETS:
        if url:
            assert compat.clean_url(url) == url


def test_on_sends_prompts_to_the_service(clean):
    _turn_on()
    assert review._cloud() is compat and not cloud.enabled()
    assert review._ollama("Summarise this spec") == "Hello there"
    url, headers, body = clean["net"].reqs[0]
    assert url == "https://api.x.ai/v1/chat/completions"
    assert headers["Authorization"] == "Bearer xai-test"
    assert body["model"] == "grok-a" and body["stream"] is False
    assert body["messages"][-1] == {"role": "user",
                                    "content": "Summarise this spec"}
    got = []
    assert review.stream("Draft an RFI", on_text=got.append) == \
        "Hello there"
    assert got == ["Hello", " there"]
    assert clean["net"].reqs[1][2]["stream"] is True


def test_json_replies_lose_their_fence(clean):
    _turn_on()
    clean["net"].reply = '```json\n{"items": []}\n```'
    assert review._ollama("x", json_mode=True) == '{"items": []}'
    assert "JSON" in clean["net"].reqs[0][2]["messages"][0]["content"]


def test_each_service_keeps_its_own_key(clean):
    compat.save("https://api.x.ai/v1", api_key="xai-1")
    compat.save("https://api.openai.com/v1", api_key="sk-2")
    assert compat.key("https://api.x.ai/v1") == "xai-1"
    assert compat.key("https://api.openai.com/v1") == "sk-2"
    assert compat.address() == "https://api.openai.com/v1"


def test_addresses(clean):
    assert compat.clean_url("https://ai.example.com/v1/chat/completions/") \
        == "https://ai.example.com/v1"
    assert compat.clean_url("http://localhost:1234/v1") == \
        "http://localhost:1234/v1"
    for bad in ("http://ai.example.com/v1", "ftp://x/v1", "",
                "https://user:pw@ai.example.com/v1",
                "https://ai.example.com/v1?x=1", "not an address"):
        with pytest.raises(cloud.CloudError):
            compat.clean_url(bad)


def test_errors_become_ai_errors(clean, monkeypatch):
    _turn_on()

    def http(code, msg=""):
        body = io.BytesIO(json.dumps({"error": {"message": msg}}).encode())
        return urllib.error.HTTPError("https://api.x.ai/v1", code, "x", {},
                                      body)
    for err, match in ((http(401), "API key"), (http(404), "List Models"),
                       (http(429), "busy"),
                       (http(400, "context too long"), "context too long"),
                       (http(500), "error 500"),
                       (urllib.error.URLError("down"), "Can't reach")):
        monkeypatch.setattr(compat, "_open", FakeNet(error=err))
        with pytest.raises(review.AIError, match=match):
            review._ollama("x")


def test_missing_key_or_model_says_where_to_put_it(clean):
    _turn_on(k="")
    with pytest.raises(review.AIError, match="API key"):
        review._ollama("x")
    _turn_on(m="")
    with pytest.raises(review.AIError, match="model"):
        review._ollama("x")


def test_a_program_on_this_pc_needs_no_key_and_no_internet(clean,
                                                           monkeypatch):
    _turn_on(url="http://localhost:1234/v1", k="", m="local-model")
    # IT turned the online services off: the PC's own program still works
    monkeypatch.setattr(policy, "allowed", lambda cat: cat != "cloudai")
    assert review._ollama("x") == "Hello there"
    url, headers, _b = clean["net"].reqs[0]
    assert url.startswith("http://localhost:1234/") and \
        "Authorization" not in headers
    # DisableAI turns everything off
    monkeypatch.setattr(policy, "allowed", lambda cat: cat != "ai")
    with pytest.raises(review.AIError, match="IT department"):
        review._ollama("x")


def test_it_can_turn_online_services_off(clean, monkeypatch):
    _turn_on()
    for off in ("cloudai", "ai"):
        monkeypatch.setattr(policy, "allowed", lambda cat, o=off: cat != o)
        with pytest.raises(review.AIError, match="IT department"):
            review._ollama("x")
    assert clean["net"].reqs == []


def test_list_models_and_test_key(clean):
    url = "https://generativelanguage.googleapis.com/v1beta/openai"
    clean["net"].models = [{"id": "models/gemini-x"}, {"id": "gemini-y"}]
    assert compat.list_models(url, "g-key") == ["gemini-x", "gemini-y"]
    assert compat.test_key("g-key", url, "gemini-y") == "gemini-y"
    assert clean["net"].reqs[-1][0] == url + "/chat/completions"


def test_redirects_are_not_followed():
    import urllib.request
    h = compat._NoRedirect()
    assert h.redirect_request(urllib.request.Request("https://a/v1"), None,
                              302, "Found", {}, "https://b/v1") is None


def test_dialog(clean, monkeypatch):
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from app.ai import cloud_ui
    tried = []
    dlg = cloud_ui.open_dialog(
        show=False, other_tester=lambda k, u, m: tried.append((k, u, m))
        or m, lister=lambda u, k: ["grok-a", "grok-b"])
    assert dlg.local.isChecked() and dlg.other_box.isHidden()
    dlg.other.setChecked(True)
    assert not dlg.other_box.isHidden() and dlg.test_btn.isEnabled()
    assert dlg.address.text() == "https://api.x.ai/v1"
    dlg.save()                                   # no key yet: stays open
    assert not compat.enabled() and "API key" in dlg.status.text()
    dlg.okey.setText("xai-abc")
    assert dlg.list_models() == ["grok-a", "grok-b"]
    dlg.omodel.setCurrentIndex(1)
    assert dlg.test() and tried == [("xai-abc", "https://api.x.ai/v1",
                                     "grok-b")]
    dlg.save()
    assert compat.enabled() and not cloud.enabled()
    assert compat.key() == "xai-abc" and compat.model() == "grok-b"
    # another service: pick "type its address"
    dlg = cloud_ui.open_dialog(show=False)
    assert dlg.other.isChecked()
    dlg.service.setCurrentIndex(dlg.service.findData("custom"))
    assert dlg.address.text() == ""
    dlg.address.setText("https://ai.mycompany.example/v1")
    dlg.okey.setText("co-key")
    dlg.omodel.setEditText("company-model")
    dlg.save()
    assert compat.address() == "https://ai.mycompany.example/v1"
    assert compat.key() == "co-key" and compat.preset() == "custom"
    # IT turned the online services off: an online service can't be saved
    monkeypatch.setattr(policy, "allowed", lambda cat: cat != "cloudai")
    dlg = cloud_ui.open_dialog(show=False)
    assert "IT department" in dlg.status.text()
    dlg.save()
    assert "IT department" in dlg.status.text()
    # ... but an AI program on this PC can
    dlg.service.setCurrentIndex(dlg.service.findData("pc"))
    dlg.omodel.setEditText("local-model")
    dlg.save()
    assert compat.address() == "http://localhost:1234/v1"
    # DisableAI: the choice can't be made at all
    monkeypatch.setattr(policy, "allowed", lambda cat: False)
    dlg = cloud_ui.open_dialog(show=False)
    assert not dlg.other.isEnabled() and dlg.local.isChecked()


def test_labels_say_where_the_text_goes(clean, monkeypatch):
    """Chief's test of PR 29: "nothing leaves this PC" must stay true
    when an online AI is picked."""
    assert review.where() == "pc"
    assert review.privacy_note() == "Nothing leaves this PC."
    assert review.short_name() == "Local AI"
    _turn_on()
    assert review.where() == "online"
    assert review.ai_name() == "Grok (xAI)"
    assert "Grok (xAI) over the internet" in review.privacy_note()
    assert "Nothing leaves" not in review.privacy_note()
    compat.save("https://ai.mycompany.example/v1", preset_id="custom")
    assert review.ai_name() == "ai.mycompany.example"
    compat.save("http://localhost:1234/v1", preset_id="pc")
    assert review.where() == "pc" and "Nothing leaves" in \
        review.privacy_note()
    cloud.save("claude", api_key="k")
    assert review.ai_name(cap=True) == "Claude" and review.where() == \
        "online"
    # the local AI with an Ollama server the IT department named
    cloud.save("local")
    monkeypatch.setattr(policy, "get", lambda name, *a: (
        "http://ai-server:11434" if name == "AIHost" else None))
    assert review.where() == "server"
    assert "company's AI server" in review.privacy_note()


def test_local_ai_only_reaches_this_pc(clean, monkeypatch):
    """With the local AI picked, a request never leaves the PC: another
    address is refused before connecting."""
    with pytest.raises(review.AIError, match="only talks to the AI on this"):
        review._allowed_host("http://203.0.113.5:11434")
    assert review._allowed_host("http://localhost:11434") == \
        "http://localhost:11434"


def test_ai_windows_use_the_true_sentence(clean):
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from app import projanalysis
    _turn_on()
    row = projanalysis.with_ai_summary([], "x")[0]
    assert "Grok" in row["label"] and "this PC" not in row["text"]
    import ast
    import glob
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    # no window text promises the PC alone does the AI work any more
    bad = []
    for p in glob.glob(os.path.join(root, "app", "**", "*_ui.py"),
                       recursive=True) + [os.path.join(root, "app",
                                                       "mw_ai.py")]:
        if p.endswith("models_ui.py"):       # the Ollama window itself
            continue
        tree = ast.parse(open(p, encoding="utf-8").read())
        docs = {id(x.value) for x in ast.walk(tree)
                if isinstance(x, ast.Expr)}
        for n in ast.walk(tree):
            if isinstance(n, ast.Constant) and isinstance(n.value, str) \
                    and id(n) not in docs:
                t = n.value.lower()
                if ("ai on this pc" in t or "local model rewords" in t or
                        "with local ai" in t) and "cloud_ui" not in p:
                    bad.append(f"{os.path.relpath(p, root)}:{n.lineno}")
    assert bad == []
