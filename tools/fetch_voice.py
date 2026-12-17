"""Download Lily's voice model (92 MB) into app/data/voice/, checked
against the sha256 in tools/voice_files.json. Run it once before a build
of the program (Windows, Mac, Linux); it does nothing when the file is
already there and right.

    python tools/fetch_voice.py

Lily is Read Aloud's own British voice (app/readaloud_lily.py; Jon picked
her on Dec 11). The model is kept out of git, like Pyodide and the
translation models. A build made without it still works: Read Aloud then
uses the computer's own voice and says Lily isn't in the copy.

The web version (iPhone, iPad, Android, the website) doesn't carry Lily:
tried in a browser on Dec 11 she needed about two seconds to make one
second of speech on one thread, so she would stop between sentences on a
phone. There Read Aloud picks the device's own British voice
(web_app/web-read.js).
"""
import hashlib
import json
import os
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANIFEST = os.path.join(ROOT, "tools", "voice_files.json")
VOICE = os.path.join(ROOT, "app", "data", "voice")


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


def manifest():
    with open(MANIFEST, encoding="utf-8") as f:
        return json.load(f)


def model_path():
    return os.path.join(VOICE, manifest()["model"]["name"])


def have_model():
    m = manifest()["model"]
    p = os.path.join(VOICE, m["name"])
    return os.path.isfile(p) and os.path.getsize(p) == m["bytes"]


def main(argv):
    man = manifest()
    m = man["model"]
    if _get(m["url"], os.path.join(VOICE, m["name"]), m["sha256"]):
        print("fetched", m["name"])
    print("Lily's model is ready in", VOICE)


if __name__ == "__main__":
    main(sys.argv[1:])
