"""Off Windows, keys go to the system keychain (macOS Keychain / Secret
Service) instead of settings.json as plain text (Dec 7, chief's test of
PR 29). A fake keyring stands in for the real one."""
import sys
import types

import pytest

from app import secretstore, settings


class FakeBackend:
    priority = 5


class FailBackend:
    priority = 0


FailBackend.__module__ = "keyring.backends.fail"


@pytest.fixture
def env(monkeypatch):
    store, vault = {}, {}
    monkeypatch.setattr(settings, "get", lambda k, d=None: store.get(k, d))
    monkeypatch.setattr(settings, "set",
                        lambda k, v: store.__setitem__(k, v))
    # (the Mac branch keeps its own Keychain store, app/mackeychain.py:
    # keyring is the Linux path here)
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(secretstore, "_keyring_cache", [])
    kr = types.ModuleType("keyring")
    kr.backend = FakeBackend()
    kr.get_keyring = lambda: kr.backend
    kr.set_password = lambda s, k, v: vault.__setitem__((s, k), v)
    kr.get_password = lambda s, k: vault.get((s, k))

    def delete(s, k):
        del vault[(s, k)]
    kr.delete_password = delete
    monkeypatch.setitem(sys.modules, "keyring", kr)
    return store, vault, kr


def test_keys_go_to_the_keychain_not_the_settings_file(env):
    store, vault, _kr = env
    assert secretstore.storage() == "keychain" and secretstore.encrypted()
    secretstore.set_secret("ai_other_key:api.x.ai", "xai-secret")
    assert "xai-secret" not in str(store)
    assert store["ai_other_key:api.x.ai"] == "keyring:ai_other_key:api.x.ai"
    assert vault[("QuantiSheet", "ai_other_key:api.x.ai")] == "xai-secret"
    assert secretstore.get_secret("ai_other_key:api.x.ai") == "xai-secret"
    secretstore.set_secret("ai_other_key:api.x.ai", "")
    assert vault == {} and secretstore.get_secret(
        "ai_other_key:api.x.ai") == ""


def test_an_old_plain_value_moves_into_the_keychain(env):
    store, vault, _kr = env
    store["ai_claude_key"] = "sk-ant-old"
    assert secretstore.get_secret("ai_claude_key") == "sk-ant-old"
    assert store["ai_claude_key"].startswith("keyring:")
    assert vault[("QuantiSheet", "ai_claude_key")] == "sk-ant-old"


def test_no_keychain_is_reported_so_the_window_can_warn(env):
    store, _vault, kr = env
    kr.backend = FailBackend()
    assert secretstore.storage() is None and not secretstore.encrypted()
    secretstore.set_secret("k", "v")
    assert store["k"] == "v"          # as before, and the window says so


def test_ai_connection_window_warns_only_without_a_keychain(env,
                                                            monkeypatch):
    pytest.importorskip("PySide6")
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from app import policy
    from app.ai import cloud_ui
    monkeypatch.setattr(policy, "allowed", lambda cat: True)
    dlg = cloud_ui.open_dialog(show=False)
    dlg.other.setChecked(True)
    assert dlg.keynote.isHidden()               # keychain: no warning
    _store, _vault, kr = env
    kr.backend = FailBackend()
    monkeypatch.setattr(secretstore, "_keyring_cache", [])
    dlg = cloud_ui.open_dialog(show=False)
    assert dlg.keynote.isHidden()               # local AI: no key at all
    dlg.other.setChecked(True)
    assert not dlg.keynote.isHidden() and "unencrypted" in \
        dlg.keynote.text()
