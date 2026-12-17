"""tools/takeoff_bench.py: AI takeoff accuracy across the benchmark sets
(Dec 16, gap release phase 1). Made-up score files only; the real sets and
their human takeoffs never come into the repository."""
import csv
import importlib.util
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _tool():
    spec = importlib.util.spec_from_file_location(
        "takeoff_bench", os.path.join(ROOT, "tools", "takeoff_bench.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


COLS = ["group", "div", "status", "cmp_unit", "cmp_human", "ai", "diff",
        "review_qty", "unit", "human", "first_desc"]


def _write(work, name, rows):
    d = os.path.join(work, "QuantiSheetWork", name, "out")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "score_groups.csv"), "w", newline="",
              encoding="utf-8") as f:
        w = csv.DictWriter(f, COLS)
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") for c in COLS})


def _g(group, status, human, ai=None, unit="SF", desc="made-up item"):
    diff = "" if ai is None or not human else (ai - human) / human * 100
    return {"group": group, "div": "09", "status": status, "cmp_unit": unit,
            "cmp_human": human, "ai": "" if ai is None else ai, "diff": diff,
            "unit": unit, "human": human, "first_desc": desc}


def test_scores_sets_ranks_misses_and_compares_with_baseline(tmp_path,
                                                             monkeypatch):
    monkeypatch.setenv("QS_BENCH_WORK", str(tmp_path))
    tool = _tool()
    _write(tmp_path, "aiken", [
        _g("A1", "FOUND", 1000, 1010),          # 1 %
        _g("A2", "FOUND", 200, 260),            # 30 %
        _g("A3", "MISSED", 40, unit="EA", desc="made-up downlights"),
        _g("A4", "FLAGGED", 12, unit="EA")])
    _write(tmp_path, "colleton", [
        _g("C1", "FOUND", 500, 480),            # 4 %
        _g("C2", "UNIT_MISMATCH", 80, unit="LF")])
    assert tool.main(["--sets", "aiken,colleton", "--worst", "3", "--save-baseline"]) == 0
    out = tmp_path / "QuantiSheetWork" / "bench"
    bench = json.loads((out / "bench.json").read_text(encoding="utf-8"))
    a, c, t = bench["sets"]["aiken"], bench["sets"]["colleton"], \
        bench["sets"]["all sets"]
    assert (a["groups"], a["found"], a["flagged"], a["missed"]) == (4, 2, 1, 1)
    assert (a["within_2"], a["within_5"], a["median_err"]) == (1, 1, 15.5)
    assert (c["found"], c["unit_mismatch"], c["within_5"]) == (1, 1, 1)
    assert (t["groups"], t["found"], t["found_pct"]) == (6, 3, 50.0)
    # missed first (100 %), then the 30 % one, then 4 %
    assert [(w["set"], w["group"], w["err"]) for w in bench["worst"]] == [
        ("aiken", "A3", 100.0), ("aiken", "A2", 30.0), ("colleton", "C1", 4.0)]
    text = (out / "report.md").read_text(encoding="utf-8")
    assert "| aiken | 4 | 2 (50.0%)" in text and "made-up downlights" in text
    # a fix: A2 now within 2 %, A3 found exactly -> shown against baseline
    _write(tmp_path, "aiken", [
        _g("A1", "FOUND", 1000, 1010), _g("A2", "FOUND", 200, 203),
        _g("A3", "FOUND", 40, 40, unit="EA"), _g("A4", "FLAGGED", 12, unit="EA")])
    tool.main(["--sets", "aiken,colleton"])
    text = (out / "report.md").read_text(encoding="utf-8")
    assert "Compared with the baseline" in text
    assert "3 (75.0%) (+1 better)" in text and "(-1 better)" in text


def test_a_set_with_no_score_fails_loudly(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("QS_BENCH_WORK", str(tmp_path))
    tool = _tool()
    assert tool.main(["--sets", "aiken", "--save-baseline"]) == 1
    err = capsys.readouterr().err
    assert "BENCHMARK NOT RUN" in err and "aiken: no score file" in err
    assert "No baseline saved." in err
    assert not (tmp_path / "QuantiSheetWork" / "bench" /
                "baseline.json").exists()


def _age(tmp_path, name, days):
    p = tmp_path / "QuantiSheetWork" / name / "out" / "score_groups.csv"
    t = p.stat().st_mtime - days * 86400
    os.utime(p, (t, t))


def test_a_crashed_run_is_not_scored_from_old_files(tmp_path, monkeypatch,
                                                    capsys):
    """Dec 16: aiken_eval crashed (plan sets gone), the bench scored the
    October outputs, exited 0 and saved them as the baseline."""
    monkeypatch.setenv("QS_BENCH_WORK", str(tmp_path))
    tool = _tool()
    _write(tmp_path, "aiken", [_g("A1", "FOUND", 1000, 1010)])
    _write(tmp_path, "colleton", [_g("C1", "FOUND", 500, 480)])
    _age(tmp_path, "aiken", 49)
    _age(tmp_path, "colleton", 49)
    monkeypatch.setattr(tool, "run_eval", lambda n: 1 if n == "aiken" else 0)
    assert tool.main(["--sets", "aiken,colleton", "--run", "--save-baseline"]) == 1
    err = capsys.readouterr().err
    assert "aiken: AI Takeoff run failed" in err
    assert "colleton: score file is from" in err and "before this run" in err
    out = tmp_path / "QuantiSheetWork" / "bench"
    assert not (out / "baseline.json").exists()
    # old scores: refused unless asked for, and never as a baseline
    assert tool.main(["--sets", "aiken,colleton"]) == 1
    assert "more than 24 hours old" in capsys.readouterr().err
    assert tool.main(["--sets", "aiken,colleton", "--allow-old", "--save-baseline"]) == 1
    assert tool.main(["--sets", "aiken,colleton", "--allow-old"]) == 0
    assert not (out / "baseline.json").exists()
    text = (out / "report.md").read_text(encoding="utf-8")
    assert "Scored: aiken " in text
    # a run that writes fresh scores goes through
    def ok(n):
        _write(tmp_path, n, [_g("X", "FOUND", 10, 10)])
        return 0
    monkeypatch.setattr(tool, "run_eval", ok)
    assert tool.main(["--sets", "aiken,colleton", "--run", "--save-baseline"]) == 0
    assert (out / "baseline.json").exists()
