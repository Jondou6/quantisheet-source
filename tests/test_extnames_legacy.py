"""Dec 12: the code names replaced other programs' names in settings, jobs,
IT policies and secrets. Whatever anyone saved before still works: it is
read under the new names (app/extnames.py keeps the old ones)."""
import json

from app import extnames, policy, settings


def test_settings_and_job_data_are_carried_over():
    old = dict.fromkeys(extnames.LEGACY_KEYS, "x")
    data = {"cfg": old, "list": [dict(old)]}
    assert extnames.migrate(data)
    for d in (data["cfg"], data["list"][0]):
        assert set(d) == set(extnames.LEGACY_KEYS.values())
    assert not extnames.migrate(data)              # once is enough


def test_old_values_and_schedule_ids_are_carried_over():
    data = {k: old for (k, old) in extnames.LEGACY_VALUES}
    want = {k: new for (k, _o), new in extnames.LEGACY_VALUES.items()
            if k in data and data[k] == _o}
    for (old_p, new_p) in extnames.LEGACY_PREFIXES:
        data["map"] = {old_p + "12": "a"}
        data["refs"] = [old_p + "7"]
        extnames.migrate(data)
        assert data["map"] == {new_p + "12": "a"}
        assert data["refs"] == [new_p + "7"]
    for k, v in want.items():
        assert data[k] == v


def test_a_settings_file_from_before_reads_under_the_new_names(tmp_path,
                                                                monkeypatch):
    old_key, new_key = next(iter(extnames.LEGACY_KEYS.items()))
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({old_key: "kept"}), encoding="utf-8")
    monkeypatch.setattr(settings, "PATH", str(path))
    monkeypatch.setattr(settings, "_cache", None)
    assert settings.get(new_key) == "kept"


def test_old_it_policy_names_still_apply():
    for old, new in extnames.LEGACY_POLICIES.items():
        assert new in policy.SETTINGS and old not in policy.SETTINGS


def test_old_environment_variables_still_apply(monkeypatch):
    for new, old in extnames.LEGACY_ENV.items():
        monkeypatch.delenv(new, raising=False)
        monkeypatch.setenv(old, "from-before")
        assert extnames.env(new) == "from-before"
        monkeypatch.setenv(new, "now")
        assert extnames.env(new) == "now"
