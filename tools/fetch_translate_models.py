"""Download the files Translate Document on the web needs into
_incoming/translate/ (kept out of git, like Pyodide), each checked
against the sha256 in tools/translate_models.json.

    python tools/fetch_translate_models.py            English <-> Spanish
    python tools/fetch_translate_models.py fr de      add French and German
    python tools/fetch_translate_models.py all        every language (430 MB)

The engine is the Bergamot translator built for WebAssembly (npm
@browsermt/bergamot-translator 0.4.9, MPL-2.0); the models are Mozilla's
Firefox translation models (MPL-2.0), about 25 MB for each direction of a
language. tools/build_web_app.py ships the pairs it finds here, so the
web build grows by about 50 MB for each language added.
"""
import hashlib
import json
import os
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANIFEST = os.path.join(ROOT, "tools", "translate_models.json")


def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _get(url, to, want):
    if os.path.isfile(to) and _sha(to) == want:
        return False
    os.makedirs(os.path.dirname(to), exist_ok=True)
    tmp = to + ".part"
    urllib.request.urlretrieve(url, tmp)
    if _sha(tmp) != want:
        os.remove(tmp)
        raise SystemExit(f"{os.path.basename(to)}: sha256 doesn't match - "
                         "not kept")
    os.replace(tmp, to)
    return True


def main(argv):
    with open(MANIFEST, encoding="utf-8") as f:
        man = json.load(f)
    dest = os.environ.get("QS_TRANSLATE") or os.path.join(
        ROOT, "_incoming", "translate")
    if "all" in argv:
        pairs = list(man["pairs"])
    elif argv:
        pairs = []
        for lang in argv:
            if lang not in man["languages"] or lang == "en":
                raise SystemExit(f"{lang}: not one of " + ", ".join(
                    k for k in man["languages"] if k != "en"))
            pairs += [f"en-{lang}", f"{lang}-en"]
    else:
        pairs = list(man["default_pairs"])
    eng = man["engine"]
    if _get(eng["url"], os.path.join(dest, eng["name"]), eng["sha256"]):
        print("fetched", eng["name"])
    for pair in pairs:
        for f in man["pairs"][pair]["files"]:
            to = os.path.join(dest, "models", pair, f["name"])
            if _get(man["source"] + "/" + f["path"], to, f["sha256"]):
                print("fetched", pair, f["name"])
    print("ready in", dest, "-", ", ".join(pairs))


if __name__ == "__main__":
    main(sys.argv[1:])
