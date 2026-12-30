"""Dec 29 (chief, the office backup PC): "closed unexpectedly last time"
after a session that kept running. Windows' handled access violations
(five, while 1.1.65 started its drawing processes) were written to
crash.log like crashes. A fault QuantiSheet is still running 10 s after
gets a "carried on" line and isn't reported; a real crash still is, and
the report says which run it happened in."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_crashreport import _logs  # noqa: E402

FAULT = ("Windows fatal exception: access violation\n\n"
         "Current thread 0x2 (most recent call first):\n"
         "  File \"multiprocessing\\popen_spawn_win32.py\", line 75 in "
         "__init__\n  File \"app\\render_worker.py\", line 80 in _start\n")


def _fresh(monkeypatch, crashreport):
    monkeypatch.setattr(crashreport, "_watch",
                        {"seen": None, "fault_at": None})
    monkeypatch.setattr(crashreport, "session_start", [None])


def test_fault_it_lived_through_is_marked_and_not_reported(tmp_path,
                                                          monkeypatch):
    from app import crashreport
    _fresh(monkeypatch, crashreport)
    d = _logs(tmp_path, monkeypatch)
    crash = d / "crash.log"
    crash.write_text("--- 2026-12-29T12:00:00 QuantiSheet 1.1.65 pid 9 ---\n",
                     encoding="utf-8")
    assert crashreport.check_previous_run(str(crash)) is None   # first run
    with open(crash, "a", encoding="utf-8") as f:
        f.write("--- 2026-12-29T12:05:35 QuantiSheet 1.1.65 pid 24680 ---\n")
        f.flush()
        crashreport.session_start[0] = os.fstat(f.fileno()).st_size
        assert not crashreport.note_still_running(f, now=100.0)
        f.write(FAULT)                      # the handled one
        f.flush()
        assert not crashreport.note_still_running(f, now=101.0)
        assert not crashreport.note_still_running(f, now=105.0)
        assert crashreport.note_still_running(f, now=111.5)    # 10 s on
        assert not crashreport.note_still_running(f, now=113.0)
        f.write("--- 2026-12-29T15:23:54 QuantiSheet 1.1.75 pid 30 ---\n")
    text = crash.read_text(encoding="utf-8")
    assert "carried on after the fault above pid" in text
    assert crashreport.check_previous_run(str(crash)) is None


def test_a_crash_after_one_it_lived_through_is_still_reported(tmp_path,
                                                              monkeypatch):
    from app import crashreport
    _fresh(monkeypatch, crashreport)
    d = _logs(tmp_path, monkeypatch)
    crash = d / "crash.log"
    crash.write_text("--- 2026-12-29T12:00:00 QuantiSheet 1.1.65 pid 9 ---\n",
                     encoding="utf-8")
    assert crashreport.check_previous_run(str(crash)) is None
    with open(crash, "a", encoding="utf-8") as f:
        f.write("--- 2026-12-29T12:05:35 QuantiSheet 1.1.65 pid 24680 ---\n")
        f.write(FAULT)
        f.write("--- carried on after the fault above pid 24680 "
                "2026-12-29T12:05:50 ---\n")
        f.write("Fatal Python error: Aborted\n\nCurrent thread 0x2:\n"
                "  File \"app\\viewer.py\", line 1 in paint\n")
        f.write("--- 2026-12-29T15:23:54 QuantiSheet 1.1.75 pid 30 ---\n")
    p = crashreport.check_previous_run(str(crash))
    body = open(p, encoding="utf-8").read()
    assert "Fatal Python error: Aborted" in body
    assert "It happened in: 2026-12-29T12:05:35 QuantiSheet 1.1.65 " \
        "pid 24680" in body


def test_a_crash_that_ended_it_is_reported_with_its_version(tmp_path,
                                                           monkeypatch):
    from app import crashreport
    _fresh(monkeypatch, crashreport)
    d = _logs(tmp_path, monkeypatch)
    crash = d / "crash.log"
    crash.write_text("--- 2026-12-29T12:00:00 QuantiSheet 1.1.65 pid 9 ---\n",
                     encoding="utf-8")
    assert crashreport.check_previous_run(str(crash)) is None
    with open(crash, "a", encoding="utf-8") as f:
        f.write(FAULT)              # no "carried on": it ended the run
        f.write("--- 2026-12-29T15:23:54 QuantiSheet 1.1.75 pid 30 ---\n")
    p = crashreport.check_previous_run(str(crash))
    body = open(p, encoding="utf-8").read()
    assert "hard crash in the previous session" in body
    assert "It happened in: 2026-12-29T12:00:00 QuantiSheet 1.1.65 pid 9" \
        in body


def test_freeze_watch_tick_looks_for_faults(monkeypatch):
    from app import crashreport, freeze_watch
    seen = []
    monkeypatch.setattr(crashreport, "note_still_running",
                        lambda f: seen.append(f))
    w = freeze_watch.FreezeWatch.__new__(freeze_watch.FreezeWatch)
    w.file, w.last, w.seconds, w.freezes, w.stopped = "F", 0.0, 10, [], True
    import time
    w.last = time.monotonic()
    w.tick()
    assert seen == ["F"]
