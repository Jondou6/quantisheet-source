"""Fetch the Pyodide files the web build's Python engine needs, into
_incoming/pyodide/ (or QS_PYODIDE, or the folder given), each checked
against the sha256 in tools/build_web_app.py:

    python tools/fetch_pyodide.py [DIR]

From Pyodide's own GitHub release (the core, and the wheels out of the
full release) and PyPI (the pure-Python wheels). Nothing is kept that
doesn't match. Used by the web deploy check in CI.
"""
import hashlib
import io
import os
import sys
import tarfile
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import build_web_app as B  # noqa: E402

REL = "https://github.com/pyodide/pyodide/releases/download/0.29.5/"
FULL = "pyodide-0.29.5.tar.bz2"
PYPI = {
    "openpyxl-3.1.5-py2.py3-none-any.whl":
        "https://files.pythonhosted.org/packages/py2.py3/o/openpyxl/"
        "openpyxl-3.1.5-py2.py3-none-any.whl",
    "et_xmlfile-2.0.0-py3-none-any.whl":
        "https://files.pythonhosted.org/packages/py3/e/et_xmlfile/"
        "et_xmlfile-2.0.0-py3-none-any.whl",
    "segno-1.6.6-py3-none-any.whl":
        "https://files.pythonhosted.org/packages/py3/s/segno/"
        "segno-1.6.6-py3-none-any.whl",
}


def _get(url, path):
    print("fetch", url)
    with urllib.request.urlopen(url, timeout=600) as r, open(path, "wb") as f:
        while True:
            block = r.read(1 << 20)
            if not block:
                break
            f.write(block)


def main(argv):
    dest = argv[0] if argv else B.pyodide_dir()
    os.makedirs(dest, exist_ok=True)
    want = dict(B.PYODIDE_SHA)
    want.update(B.PYODIDE_SHA_OPTIONAL)

    def ok(name):
        p = os.path.join(dest, name)
        return os.path.isfile(p) and B._sha(p) == want[name]

    if not ok(B.PYODIDE_CORE):
        _get(REL + B.PYODIDE_CORE, os.path.join(dest, B.PYODIDE_CORE))
    from_release = [n for n in want if n != B.PYODIDE_CORE and
                    n not in PYPI and not ok(n)]
    if from_release:
        full = os.path.join(dest, FULL)
        _get(REL + FULL, full)
        with tarfile.open(full, "r:bz2") as t:
            for m in t:
                base = os.path.basename(m.name)
                if m.isfile() and base in from_release:
                    with t.extractfile(m) as f, open(
                            os.path.join(dest, base), "wb") as g:
                        g.write(f.read())
        os.remove(full)
    for name, url in PYPI.items():
        if not ok(name):
            _get(url, os.path.join(dest, name))
    bad = [n for n in want if not ok(n)]
    for n in bad:
        p = os.path.join(dest, n)
        if os.path.isfile(p):
            os.remove(p)
    if bad:
        raise SystemExit("missing or not matching their sha256: " +
                         ", ".join(bad))
    print("all", len(want), "Pyodide files in", dest)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
