"""Automatic error reports (Jon, Nov 25; Dec 17 to Sentry from every
installed copy): off until the person chooses (first-start notice or the
Help menu), and nothing of the user's leaves - no paths, file names,
prices, emails or log. Made-up text, fake receivers."""
import json
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import errorreports as er, policy                  # noqa: E402

REPORT = '''QuantiSheet crash report
What: error: ValueError
When: 2026-11-25T10:00:00
Version: 9.9.9
Windows: Windows 11 Pro build 26100
Thread: MainThread

Traceback (most recent call last):
  File "<HOME>\\AppData\\Local\\Programs\\QuantiSheet\\_internal\\app\\takeoff.py", line 10, in run
    go()
  File "C:\\Python312\\Lib\\json\\decoder.py", line 5, in decode
    raise ValueError
ValueError: can't read 'C:\\Jobs\\Made-up Clinic\\A-101 Plan.pdf' for someone@example.com at $12,500.00 (see Bid Tab.xlsx)

--- last lines of the log ---
2026-11-25 opened C:\\Jobs\\Made-up Clinic\\A-101 Plan.pdf
'''.replace(
    # put together here so the source itself holds no user-folder path
    "<HOME>", "C:" + "\\Us" + "ers\\made-up")


def _no_network(*a, **k):
    raise AssertionError("a test must not reach Sentry")


@pytest.fixture
def own(tmp_path, monkeypatch):
    from app import settings
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)
    monkeypatch.setattr(policy, "_from_registry", lambda: {})
    monkeypatch.delenv("QUANTISHEET_POLICY_FILE", raising=False)
    monkeypatch.setattr(er, "_post_sentry", _no_network)
    policy.reload()
    p = tmp_path / "crash-1.txt"
    p.write_text(REPORT, encoding="utf-8")
    yield str(p)
    policy.reload()


def test_nothing_of_the_users_is_in_what_is_sent():
    body = er.body_of(REPORT)
    for bad in ("Made-up Clinic", "A-101", "Jobs", "made-up", "example.com",
                "12,500", "Bid Tab", "last lines of the log", "opened",
                "C:\\", "Users"):
        assert bad not in body, bad
    # what helps fix it stays: the error, the version, the program's file
    assert "ValueError" in body and "Version: 9.9.9" in body
    assert 'File "app/takeoff.py", line 10, in run' in body
    assert 'File "decoder.py", line 5' in body
    assert "ValueError: [message removed: it named a file]" in body
    assert "Bid" not in body and "Tab" not in body
    assert er.scrub("KeyError: 'ppu'") == "KeyError: 'ppu'"
    assert er.scrub("total was $1,250.50") == "total was $[amount]"


def _fakes(monkeypatch, team):
    from app import updatecheck
    sent, sentry = [], []
    monkeypatch.setattr(er, "_post", lambda payload, opener=None,
                        timeout=20: sent.append(payload) or 204)
    monkeypatch.setattr(er, "_post_sentry", lambda event, opener=None,
                        timeout=20: sentry.append(event) or 200)
    monkeypatch.setattr(updatecheck, "team_build", lambda: team)
    monkeypatch.setattr(er, "shipped", lambda: True)
    return sent, sentry


def test_off_until_chosen_then_sentry_from_every_copy(own, monkeypatch):
    sent, sentry = _fakes(monkeypatch, team=False)
    assert er.available() and not er.is_on() and not er.asked()
    assert er.maybe_send(own, wait=True) is None and sentry == []   # off
    er.set_on(False)
    assert er.asked() and er.maybe_send(own, wait=True) is None
    er.set_on(True)
    assert er.maybe_send(own, wait=True) == 200
    assert sent == [] and len(sentry) == 1        # not the team copy
    ev = sentry[0]
    assert ev["exception"]["values"][0]["type"] == "ValueError"
    assert ev["exception"]["values"][0]["value"] == \
        "[message removed: it named a file]"
    frames = ev["exception"]["values"][0]["stacktrace"]["frames"]
    assert frames[0]["filename"] == "app/takeoff.py" and frames[0]["in_app"]
    assert frames[0]["lineno"] == 10 and frames[0]["function"] == "run"
    assert ev["server_name"] == "" and "user" not in ev
    assert ev["release"].startswith("quantisheet@")
    text = json.dumps(ev)
    for bad in ("Made-up", "made-up", "someone@", "12,500", "Bid Tab",
                "A-101", "last lines of the log"):
        assert bad not in text, bad


def test_team_copy_sends_to_both(own, monkeypatch):
    sent, sentry = _fakes(monkeypatch, team=True)
    er.set_on(True)
    assert er.maybe_send(own, wait=True) == 204
    assert sent[0]["app"] == "quantisheet" and "ValueError" in \
        sent[0]["report"]
    assert set(sent[0]) == {"app", "version", "report"}   # no ids, no name
    assert len(sentry) == 1 and sentry[0]["environment"] == "team"


def test_a_source_run_never_sends(own, monkeypatch):
    from app import updatecheck
    monkeypatch.setattr(updatecheck, "team_build", lambda: False)
    monkeypatch.setattr(er, "shipped", lambda: False)
    er.set_on(True)
    assert not er.available() and er.maybe_send(own, wait=True) is None


def test_at_most_five_a_day_and_it_can_turn_it_off(own, monkeypatch):
    sent, sentry = _fakes(monkeypatch, team=False)
    er.set_on(True)
    for _ in range(8):
        er.maybe_send(own, wait=True)
    assert len(sentry) == er.PER_DAY
    monkeypatch.setattr(policy, "_from_registry",
                        lambda: {"DisableErrorReports": 1})
    policy.reload()
    assert not er.available()
    monkeypatch.setattr(policy, "_from_registry", lambda: {"OfflineMode": 1})
    policy.reload()
    assert not er.available()


def test_a_failed_send_is_silent_and_hosts_match_policy(own, monkeypatch):
    from app import updatecheck
    monkeypatch.setattr(updatecheck, "team_build", lambda: True)
    monkeypatch.setattr(er, "_post_sentry", _real_sentry)
    er.set_on(True)

    def boom(req, timeout=0):
        raise OSError("no network")
    assert er.maybe_send(own, opener=boom, wait=True) is None
    assert policy.NETWORK["errorreports"] == ("DisableErrorReports",
                                              [er.REPORT_HOST,
                                               er.SENTRY_HOST])
    assert er.REPORT_URL.startswith("https://")
    assert er.SENTRY_URL == ("https://o4512614465404928.ingest.us.sentry.io"
                             "/api/4512614467371008/envelope/")


class _R:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_real_sentry_envelope_shape(own, monkeypatch):
    from app import updatecheck
    monkeypatch.setattr(updatecheck, "team_build", lambda: False)
    monkeypatch.setattr(er, "shipped", lambda: True)
    monkeypatch.setattr(er, "_post_sentry", _real_sentry)
    er.set_on(True)
    seen = {}

    def opener(req, timeout=0):
        seen["url"] = req.full_url
        seen["h"] = dict(req.header_items())
        seen["lines"] = req.data.decode("utf-8").splitlines()
        return _R()
    assert er.maybe_send(own, opener=opener, wait=True) == 200
    assert seen["url"] == er.SENTRY_URL
    assert seen["h"]["X-sentry-auth"].startswith(
        "Sentry sentry_version=7, sentry_key=" + er.SENTRY_KEY)
    assert seen["h"]["Content-type"] == "application/x-sentry-envelope"
    head, item, event = (json.loads(x) for x in seen["lines"])
    assert head["event_id"] == event["event_id"] and item["type"] == "event"
    assert "Made-up" not in seen["lines"][2]


def test_real_post_shape(own, monkeypatch):
    from app import updatecheck
    monkeypatch.setattr(updatecheck, "team_build", lambda: True)
    er.set_on(True)
    seen = {}

    class R(_R):
        status = 204

    def opener(req, timeout=0):
        seen["url"] = req.full_url
        seen["h"] = dict(req.header_items())
        seen["body"] = json.loads(req.data)
        return R()
    assert er.maybe_send(own, opener=opener, wait=True) == 204
    assert seen["url"] == er.REPORT_URL
    assert seen["h"]["X-quantisheet-report"] == "1"
    assert seen["h"]["User-agent"].startswith("QuantiSheet/")
    assert "Made-up" not in json.dumps(seen["body"])


def test_help_menu_switch_in_every_installed_copy(qapp, own, monkeypatch):
    from PySide6.QtWidgets import QMainWindow, QMenu, QMessageBox
    from app import updatecheck
    w = QMainWindow()
    m = QMenu("Help", w)
    monkeypatch.setattr(er, "shipped", lambda: False)
    assert er.install(w, m) is None and not m.actions()   # a source run
    monkeypatch.setattr(updatecheck, "team_build", lambda: False)
    monkeypatch.setattr(er, "shipped", lambda: True)      # Store, Mac, Linux
    a = er.install(w, m)
    assert a.text() == er.MENU_TEXT and a.isCheckable() and not a.isChecked()
    monkeypatch.setattr(QMessageBox, "exec", lambda self: QMessageBox.Cancel)
    a.setChecked(True)                        # asked, said no: stays off
    assert not a.isChecked() and not er.is_on()
    monkeypatch.setattr(QMessageBox, "exec", lambda self: QMessageBox.Ok)
    a.setChecked(True)
    assert er.is_on()
    a.setChecked(False)                       # off needs no question
    assert not er.is_on()


_real_sentry = er._post_sentry


from test_gui import qapp                                   # noqa: E402,F401
