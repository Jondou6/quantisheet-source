"""Anonymous usage statistics (Dec 17, PostHog) and the first-start
notice: nothing is sent before the person chooses, a source run never
sends, a command name that could hold the user's words is dropped, IT can
turn it off, and the batch carries no person profile or place."""
import json
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import errorreports as er, policy, usagestats as us  # noqa: E402


@pytest.fixture
def own(tmp_path, monkeypatch):
    from app import settings, updatecheck
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)
    monkeypatch.setattr(policy, "_from_registry", lambda: {})
    monkeypatch.delenv("QUANTISHEET_POLICY_FILE", raising=False)
    monkeypatch.setattr(updatecheck, "team_build", lambda: False)
    monkeypatch.setattr(er, "shipped", lambda: True)
    monkeypatch.setattr(us, "_arm", lambda: None)         # no timer thread
    us._queue.clear()
    us._seen.clear()
    policy.reload()
    sent = []
    monkeypatch.setattr(us, "_post", lambda batch, opener=None, timeout=15:
                        sent.append(batch) or 200)
    yield sent
    us._queue.clear()
    us._seen.clear()
    policy.reload()


def test_nothing_before_a_choice_and_nothing_when_off(own):
    assert us.available() and not us.asked()
    assert not us.feature("Measure Area") and us.flush() is None
    us.set_on(False)
    assert us.asked() and not us.feature("Measure Area")
    assert own == []


def test_on_sends_names_once_and_no_person(own):
    us.set_on(True)
    assert us.feature("&Measure Area…")
    assert not us.feature("&Measure Area…")              # once a start
    assert us.track("app opened")
    assert us.flush() == 200
    batch = own[0]
    assert [e["event"] for e in batch] == ["feature used", "app opened"]
    assert batch[0]["properties"]["feature"] == "Measure Area"
    did = batch[0]["distinct_id"]
    assert len(did) == 32 and all(e["distinct_id"] == did for e in batch)
    p = batch[1]["properties"]
    assert p["app"] == "quantisheet" and p["platform"] == "desktop"
    assert p["$geoip_disable"] is True and p["$process_person_profile"] is \
        False
    assert set(p) == {"app", "platform", "version", "edition", "os",
                      "os_version", "$geoip_disable",
                      "$process_person_profile", "$lib"}
    assert us.install_id() == did                          # kept


def test_words_that_could_be_the_users_are_dropped(own):
    us.set_on(True)
    for bad in ("C:\\Jobs\\A-101.pdf", "Made-up Plan.pdf", "jon@example.com",
                "Job 12345", "$1,250", "x" * 80, ""):
        assert us.clean_name(bad) is None, bad
        assert not us.feature(bad)
    assert us.clean_name("Fill && Sign") == "Fill & Sign"
    assert own == [] and us.flush() is None


def test_policy_source_run_and_failures(own, monkeypatch):
    us.set_on(True)
    assert policy.NETWORK["usagestats"] == ("DisableUsageStats",
                                            [us.POSTHOG_HOST])
    assert us.BATCH_URL == "https://us.i.posthog.com/batch/"
    monkeypatch.setattr(policy, "_from_registry",
                        lambda: {"DisableUsageStats": 1})
    policy.reload()
    assert not us.available() and not us.track("app opened")
    monkeypatch.setattr(policy, "_from_registry", lambda: {"OfflineMode": 1})
    policy.reload()
    assert not us.available()
    monkeypatch.setattr(policy, "_from_registry", lambda: {})
    policy.reload()
    monkeypatch.setattr(er, "shipped", lambda: False)
    assert not us.available()                              # a source run
    monkeypatch.setattr(er, "shipped", lambda: True)

    def boom(*a, **k):
        raise OSError("no network")
    monkeypatch.setattr(us, "_post", boom)
    us.track("app opened")
    assert us.flush() is None                              # silent


def test_real_batch_shape(own, monkeypatch):
    monkeypatch.setattr(us, "_post", us.__wrapped_post__)
    us.set_on(True)
    us.track("app opened")
    seen = {}

    class R:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def opener(req, timeout=0):
        seen["url"] = req.full_url
        seen["body"] = json.loads(req.data)
        return R()
    assert us.flush(opener=opener) == 200
    assert seen["url"] == us.BATCH_URL
    assert seen["body"]["api_key"] == us.POSTHOG_KEY
    assert seen["body"]["batch"][0]["event"] == "app opened"


def test_first_start_notice(qapp, own, monkeypatch):
    from PySide6.QtWidgets import QDialog
    from app import telemetry_ui
    assert telemetry_ui.needed()
    chosen = {}

    def run(self):
        boxes = {b.objectName(): b for b in self.findChildren(
            __import__("PySide6.QtWidgets", fromlist=["QCheckBox"])
            .QCheckBox)}
        assert set(boxes) == {"telemetryCrash", "telemetryUsage"}
        assert all(b.isChecked() for b in boxes.values())   # both ticked
        boxes["telemetryUsage"].setChecked(False)
        chosen["shown"] = True
        return QDialog.Accepted
    monkeypatch.setattr(QDialog, "exec", run)
    assert telemetry_ui.ask() == (True, False)
    assert chosen["shown"] and not telemetry_ui.needed()
    assert er.asked() and us.asked() and own == []


def test_closing_the_notice_turns_both_off(qapp, own, monkeypatch):
    from PySide6.QtWidgets import QDialog
    from app import telemetry_ui
    monkeypatch.setattr(QDialog, "exec", lambda self: QDialog.Rejected)
    assert telemetry_ui.ask() == (False, False)
    assert not telemetry_ui.needed()


def test_menu_commands_are_counted(qapp, own):
    from PySide6.QtWidgets import QMainWindow, QMenu
    from app.main_window import MainWindow
    us.set_on(True)
    w = QMainWindow()
    m = QMenu("Tools", w)
    hit = []
    w._doc_actions = []
    a = MainWindow._act(w, m, "Count From a Picture…", None,
                        lambda: hit.append(1), False)
    a.trigger()
    assert hit == [1]
    assert us._queue[-1]["properties"]["feature"] == "Count From a Picture"


us.__wrapped_post__ = us._post


from test_gui import qapp                                   # noqa: E402,F401
