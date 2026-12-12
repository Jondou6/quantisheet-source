"""The Outlook proof's own tool (tools/outlook_proof.py), Nov 28. Nothing
here touches the web: the upload and the read-back are stand-ins."""
import importlib.util
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _tool():
    spec = importlib.util.spec_from_file_location(
        "outlook_proof", os.path.join(ROOT, "tools", "outlook_proof.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_manifest_is_made_for_the_address_given():
    o = _tool()
    text = o.manifest("https://files.example.test/outlook-proof/")
    assert "__HOST__" not in text
    assert "https://files.example.test/outlook-proof/proof.html" in text
    assert "<AppDomain>https://files.example.test</AppDomain>" in text
    for bad in ("http://files.example.test", "https://x/y?z=1", "ftp://x"):
        try:
            o.manifest(bad)
        except SystemExit:
            continue
        raise AssertionError(bad)


def test_hosting_sends_only_the_proofs_files_beside_the_testers_folder(
        tmp_path, monkeypatch, capsys):
    o = _tool()
    import r2_release
    legacy = tmp_path / "legacy.txt"
    legacy.write_text("https://files.example.test/madeuptesters")
    monkeypatch.setattr(r2_release, "LEGACY_FILE", str(legacy))
    monkeypatch.setattr(o, "HERE", str(tmp_path))
    for name, _t in o.FILES:
        src = os.path.join(ROOT, "outlook_addin_proof", name)
        (tmp_path / name).write_bytes(open(src, "rb").read())
    (tmp_path / "manifest.template.xml").write_bytes(open(os.path.join(
        ROOT, "outlook_addin_proof", "manifest.template.xml"), "rb").read())
    sent = []

    def put(key, path, ctype):
        sent.append((key, os.path.basename(path), ctype))
        return 200

    def fetch(url):
        name = url.rsplit("/", 1)[1]
        return (tmp_path / name).read_bytes(), dict(o.FILES)[name]

    assert o.host(put, fetch) == 0
    assert [k for k, _n, _t in sent] == [
        "outlook-proof/" + n for n, _t in o.FILES]
    testers = "madeuptesters"
    assert not any(testers in k for k, _n, _t in sent)
    assert sent[0][2].startswith("text/html")
    assert sent[1][2].startswith("text/javascript")
    made = (tmp_path / "manifest.xml").read_text(encoding="utf-8")
    assert "/outlook-proof/proof.html" in made and "__HOST__" not in made
    said = capsys.readouterr().out
    assert "same as here" in said and "DIFFERENT" not in said
    # what is printed never spells out the download address
    assert "madeuptesters" not in said
    # a page that reads back changed is reported
    assert o.host(put, lambda u: (b"other", "text/html")) == 1
