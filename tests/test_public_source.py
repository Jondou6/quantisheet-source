"""Public snapshot export: clean tree, no history, scan fails closed."""
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import public_source  # noqa: E402

_SCRUB = os.path.join(ROOT, "tools", "public_source_scrub.json")
needs_scrub = pytest.mark.skipif(
    not os.path.isfile(_SCRUB),
    reason="tools/public_source_scrub.json is not in the public source")


def _git(repo, *args, env=None):
    subprocess.check_call(
        ["git", "-c", "user.name=QuantiSheet",
         "-c", "user.email=noreply@quantisheet.invalid", *args],
        cwd=repo, env=env, stdout=subprocess.DEVNULL)


def _names(root):
    out = []
    for base, _dirs, files in os.walk(root):
        for name in files:
            out.append(os.path.relpath(os.path.join(base, name), root)
                       .replace("\\", "/"))
    return out


def test_gitignore_and_never_publish_rules():
    ignore = public_source.ignore_from_text([
        ("", "*.secret\nserver/data/\nrelease/\napp/onboard.py\n"),
    ])
    assert ignore.ignored("hidden.secret")
    assert ignore.ignored("sub/hidden.secret")
    assert ignore.ignored("server/data/secret")
    assert ignore.ignored("release/notes.txt")
    assert ignore.ignored("app/onboard.py")
    assert not ignore.ignored("app/main.py")
    assert not ignore.ignored("build.sh")
    assert public_source.exclude_reason("server/data/secret", ignore)
    assert public_source.exclude_reason(".env", None) == ".env*"
    assert public_source.exclude_reason("keys/a.pem", None) == "*.pem"
    assert public_source.exclude_reason("a.pfx", None) == "*.pfx"
    assert public_source.exclude_reason("a.p12", None) == "*.p12"
    assert public_source.exclude_reason(
        "app/data/company_sender.json", None) == "company_*.json"
    assert public_source.exclude_reason(
        "tools/public_source_scrub.json", None).endswith("scrub.json")
    assert public_source.exclude_reason("README.md", ignore) is None


@needs_scrub
def test_kept_email_is_not_a_username_hit(tmp_path):
    text = 'SUPPORT_EMAIL = "' + "jon" + "dou6@hotmail.com" + '"\n'
    (tmp_path / "issue_report.py").write_text(text, encoding="utf-8")
    assert public_source.scan(str(tmp_path)) == []


@needs_scrub
def test_username_windows_path_and_secret_fail(tmp_path):
    user = "jon" + "do"
    users = "Use" + "rs"
    (tmp_path / "note.txt").write_text(
        "C:" + "\\" + users + "\\" + user + "\\Desktop\n", encoding="utf-8")
    (tmp_path / "secret.bin").write_bytes(bytes(range(32)))
    (tmp_path / "ok.txt").write_text("x" * 32, encoding="utf-8")
    findings = public_source.scan(str(tmp_path))
    blob = "\n".join(findings)
    assert "note.txt" in blob and "username" in blob
    assert "Windows user path" in blob
    assert "secret.bin" in blob and "32-byte binary secret" in blob
    assert "ok.txt" not in blob


@needs_scrub
def test_scrubbed_string_fails_and_pending_does_not(tmp_path):
    scrub = public_source.load_scrub()
    enabled = public_source.enabled_strings(scrub)
    assert enabled
    (tmp_path / "leak.txt").write_text(enabled[0][1] + "\n", encoding="utf-8")
    findings = public_source.scan(str(tmp_path))
    assert any("scrubbed string" in f for f in findings)
    kept = [e for e in scrub["entries"] if e["id"] == "support-email"]
    pending = [e for e in scrub["entries"]           # owner: keep (Nov 4)
               if e["id"] == "partner-center-identity"]
    assert kept and kept[0]["status"] == "decided: keep" and not kept[0]["enabled"]
    assert pending and pending[0]["status"] == "decided: keep" and \
        not pending[0]["enabled"]
    folder = tmp_path / "keep"
    folder.mkdir()
    (folder / "mail.txt").write_text(kept[0]["strings"][0] + "\n", encoding="utf-8")
    (folder / "store.json").write_text(
        pending[0]["strings"][0] + "\n", encoding="utf-8")
    assert public_source.scan(str(folder)) == []


@needs_scrub
def test_export_drops_ignored_tracked_files(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    env = os.environ.copy()
    env["GIT_AUTHOR_NAME"] = "QuantiSheet"
    env["GIT_AUTHOR_EMAIL"] = "noreply@quantisheet.invalid"
    env["GIT_COMMITTER_NAME"] = "QuantiSheet"
    env["GIT_COMMITTER_EMAIL"] = "noreply@quantisheet.invalid"
    _git(repo, "init", "-b", "main", env=env)
    (repo / ".gitignore").write_text("*.secret\n", encoding="utf-8")
    (repo / "ok.py").write_text("print('ok')\n", encoding="utf-8")
    (repo / ".env").write_text("TOKEN=nope\n", encoding="utf-8")
    (repo / "hidden.secret").write_text("tracked but ignored\n", encoding="utf-8")
    (repo / "app").mkdir()
    (repo / "app" / "onboard.py").write_text("x = 1\n", encoding="utf-8")
    (repo / "company_acme.json").write_text("{}\n", encoding="utf-8")
    (repo / "sign.pem").write_text("not a real key\n", encoding="utf-8")
    data = repo / "server" / "data"
    data.mkdir(parents=True)
    (data / "secret").write_bytes(bytes(range(32)))
    _git(repo, "add", "-A", "-f", env=env)
    _git(repo, "commit", "-m", "fixture", env=env)
    out = tmp_path / "out"
    gate = tmp_path / "release_onboard.py"
    gate.write_text("RELEASE = True\n", encoding="utf-8")
    # the sign-in gate stays private (Dec 9): it can't be added, and the
    # export is complete without it
    with pytest.raises(public_source.PublicSourceError):
        public_source.export("HEAD", str(tmp_path / "with_gate"),
                             repo=str(repo),
                             add={"app/onboard.py": str(gate)})
    result = public_source.export("HEAD", str(out), repo=str(repo))
    assert result["ok"], result["findings"]
    names = _names(out)
    assert "app/onboard.py" not in names
    assert "ok.py" in names
    assert "PUBLIC_SOURCE_README.md" in names
    assert ".git" not in names
    for banned in (".env", "hidden.secret",
                   "company_acme.json", "sign.pem", "server/data/secret",
                   "tools/public_source_scrub.json"):
        assert banned not in names
    readme = (out / "PUBLIC_SOURCE_README.md").read_text(encoding="utf-8")
    assert "AGPL-3.0" in readme
    assert "corresponding source" in readme
    assert result["sha"] in readme
    assert "quantisheet-source" in result["commands"]
    assert "noreply@quantisheet.invalid" in result["commands"]
    assert "QuantiSheet <noreply@quantisheet.invalid>" in result["commands"]
    assert not os.path.isdir(os.path.join(out, ".git"))
    # an injected secret, and an injected profile path, fail the scan
    (out / "planted.bin").write_bytes(bytes([255]) * 32)
    planted = public_source.scan(str(out))
    assert any("32-byte binary secret" in f for f in planted)
    os.remove(out / "planted.bin")
    user = "jon" + "do"
    (out / "planted.txt").write_text(
        "D:" + "/" + "Use" + "rs" + "/" + user + "/Desktop\n",
        encoding="utf-8")
    planted = public_source.scan(str(out))
    assert any("username" in f or "Windows user path" in f for f in planted)


def test_harness_skips_when_paths_are_unset(tmp_path):
    env = os.environ.copy()
    env["HOME"] = str(tmp_path)
    env["USERPROFILE"] = str(tmp_path)
    for key in list(env):
        if key.startswith("QS_AIKEN_") or key.startswith("QS_COLLETON_") \
                or key == "QS_EVAL_SET":
            env.pop(key)
    proc = subprocess.run(
        [sys.executable, os.path.join(ROOT, "tools", "aiken_eval.py")],
        cwd=ROOT, env=env, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    assert "skipping aiken" in proc.stdout
    assert "not set" in proc.stdout


@needs_scrub
def test_export_head_passes_and_injection_fails(tmp_path):
    if not os.path.isdir(os.path.join(ROOT, ".git")):
        pytest.skip("not a git checkout (e.g. the owner's working folder)")
    out = tmp_path / "head"
    proc = subprocess.run(
        [sys.executable, os.path.join(ROOT, "tools", "public_source.py"),
         "HEAD", str(out)],
        cwd=ROOT, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "public source scan passed" in proc.stdout
    assert "quantisheet-source" in proc.stdout
    assert "noreply@quantisheet.invalid" in proc.stdout
    names = _names(out)
    assert "PUBLIC_SOURCE_README.md" in names
    assert "tools/public_source_scrub.json" not in names
    # the sign-in gate holds built-in secrets and stays private (Dec 9)
    assert "app/onboard.py" not in names
    assert "tools/unlock_code.py" not in names
    assert "app/issue_report.py" in names
    assert "installer/msix_identity.json" in names
    assert not os.path.exists(os.path.join(out, ".git"))
    (out / "planted.bin").write_bytes(bytes(range(32)))
    again = subprocess.run(
        [sys.executable, os.path.join(ROOT, "tools", "public_source.py"),
         "--scan", str(out)],
        cwd=ROOT, capture_output=True, text=True)
    assert again.returncode != 0
    assert "32-byte binary secret" in again.stdout
    os.remove(out / "planted.bin")
    needle = public_source.enabled_strings(public_source.load_scrub())[0][1]
    (out / "planted.txt").write_text(needle + "\n", encoding="utf-8")
    again = subprocess.run(
        [sys.executable, os.path.join(ROOT, "tools", "public_source.py"),
         "--scan", str(out)],
        cwd=ROOT, capture_output=True, text=True)
    assert again.returncode != 0
    assert "scrubbed string" in again.stdout


@needs_scrub
def test_placeholder_user_paths_are_allowed(tmp_path):
    """Nov 4: made-up and documentation paths are not personal data."""
    users = "Use" + "rs"
    lines = ["C:" + "\\" + users + "\\<name>\\x",
             "C:" + "\\\\" + users + "\\\\<name>",
             "C:" + "/" + users + "/x/OneDrive/a.pdf",
             "C:" + "\\" + users + "\\ExampleUser\\Documents",
             "C:" + "\\" + users + "\\Public\\Desktop",
             "C:" + "\\" + users + "\\%USERNAME%\\AppData"]
    (tmp_path / "doc.txt").write_text("\n".join(lines) + "\n",
                                      encoding="utf-8")
    assert public_source.scan(str(tmp_path)) == []
    (tmp_path / "real.txt").write_text(
        "C:" + "\\" + users + "\\RealPerson\\Desktop\n", encoding="utf-8")
    assert any("real.txt" in f and "Windows user path" in f
               for f in public_source.scan(str(tmp_path)))


def test_onboard_stays_private_and_built_in_keys_are_flagged(tmp_path):
    """Owner's decision (Dec 9, replacing Nov 4's): app/onboard.py never
    goes public - it holds the unlock-code secret, the sign-in salt and
    the domain fingerprint. A copy left in a snapshot fails the scan, and
    so does any file with a key built in like those."""
    assert "app/onboard.py" not in public_source.REQUIRED_UNTRACKED
    assert "app/onboard.py" in public_source.ALWAYS_EXACT
    assert public_source.exclude_reason("app/onboard.py", None)
    assert public_source.exclude_reason("tools/unlock_code.py", None)
    snap = tmp_path / "snap"
    (snap / "app").mkdir(parents=True)
    (snap / "app" / "onboard.py").write_text("x = 1\n", encoding="utf-8")
    hexkey = "9f" * 20
    (snap / "app" / "gate.py").write_text(
        f'_UNLOCK_SECRET = b"{hexkey}"\n'
        f'SALT = bytes.fromhex("{hexkey}")\n'
        '_S = b"\\x01\\x9f\\xa3\\x44\\x10\\x22\\x7e\\x5b"\n'
        f'DOMAIN_FINGERPRINT: str = "{hexkey}"\n'
        f'UPDATE_PUBKEY = "{hexkey}"\n'            # public: fine
        'TOKEN_LABEL = "enableGuessAltTextNow"\n'   # a word: fine
        'salt = os.urandom(16)\n', encoding="utf-8")
    (snap / "cfg.json").write_text(
        '{\n  "api_key": "sk-%s"\n}\n' % ("a1" * 12), encoding="utf-8")
    found = public_source.scan(str(snap), scrub={"entries": []})
    assert any(f.startswith("app/onboard.py: excluded path") for f in found)
    keys = [f for f in found if "built-in key" in f]
    assert [f.split(": built-in key ")[0] for f in keys] == [
        "app/gate.py:1", "app/gate.py:2", "app/gate.py:4", "cfg.json:2"]
    assert "(_UNLOCK_SECRET)" in keys[0] and "(api_key)" in keys[3]


def test_the_old_update_folder_never_goes_public(tmp_path, monkeypatch):
    """Private updates (Dec 2): the old public folder's address, kept only
    in the build PC's private file, fails the public-source scan."""
    ps = public_source
    legacy = tmp_path / "legacy.txt"
    legacy.write_text("https://old-host.example.test/madeupfolder12345\n")
    monkeypatch.setattr(ps, "LEGACY_UPDATE_FILE", str(legacy))
    got = dict((t, i) for i, t in ps.private_update_strings())
    assert got == {"old-host.example.test": "update-folder",
                   "madeupfolder12345": "update-folder"}
    assert ("update-folder", "madeupfolder12345") in ps.enabled_strings({"entries": []})
    monkeypatch.setattr(ps, "LEGACY_UPDATE_FILE", str(tmp_path / "none.txt"))
    assert ps.private_update_strings() == []


def test_store_splash_never_goes_public():
    """The Store start screen carries the owner's name and a personal
    quote, so the public source leaves it out (Dec 18)."""
    from tools import public_source
    assert public_source.exclude_reason("splash_store.png", None)
