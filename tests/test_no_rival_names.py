"""No other program is named in QuantiSheet's code.

Oct 30 (Jon, before the Store): nothing a user sees compares QuantiSheet
with another program. Dec 12 (Jon: "Make sure there no mention of other
programs in the code", then "i think the names need to come out. Use code
names as a reference if you need them for some reason"): the programs in
tests/rival_names.py are not named anywhere - not in texts, comments,
docstrings, identifiers, file names, tests, tools, the web app or the
guides. The programs QuantiSheet exchanges files or data with go by code
names (GC Portal, Model Cloud, Job Cost, Preset A...; the table is in
app/extnames.py). Everyday programs stay (Jon: "just leave them all").

What may still carry a real name, and why:
* app/extnames.py, web_app/web-extnames.js and the back office's own
  quantisheet_backoffice/extnames.py: the exact strings another
  system needs (web addresses, the AI package and model ids, file-format
  markers, the names saved settings and jobs used before Dec 12);
* installer/policy and docs/IT_DEPLOYMENT.md, cloudflare/site/app-csp.txt:
  host names an IT department or a browser must allow (generated from
  app/extnames.py where they can be), only as host names;
* the files that stop licensed or private material from shipping, or keep
  tools out of Jon's price folders: they must match the real file and
  folder names;
* the install scripts that download the local AI runtime, and the one
  developer tool that reports on the coding assistant installed on Jon's PC;
* app/legal_terms.py, the Terms of Use word for word as quantisheet.com
  shows them (Dec 28, one set of Terms; a legal text names the services
  whose own terms apply), and tools/sync_terms.py, which writes it;
* third-party code kept as it came (vendor/, the PDF.js and pdf-lib
  builds) and county names in the climate-zone data.
"""
import ast
import glob
import os
import re
import subprocess

import pytest

import rival_names

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATTERN = rival_names.PATTERN


def _texts(path):
    tree = ast.parse(open(path, encoding="utf-8").read())
    docs = {id(n.body[0].value) for n in ast.walk(tree)
            if isinstance(n, (ast.Module, ast.FunctionDef,
                              ast.AsyncFunctionDef, ast.ClassDef))
            and n.body and isinstance(n.body[0], ast.Expr)
            and isinstance(n.body[0].value, ast.Constant)}
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and \
                id(n) not in docs:
            yield n.lineno, n.value


def test_no_program_named_in_any_text():
    """The texts a user can see (every string in the program that isn't a
    docstring), outside app/extnames.py."""
    bad = []
    for pkg in ("app", "quantisheet_claims", "quantisheet_backoffice"):
        for p in glob.glob(os.path.join(ROOT, pkg, "**", "*.py"),
                           recursive=True):
            rel = os.path.relpath(p, ROOT).replace(os.sep, "/")
            if "/tests/" in rel or "host_tests" in rel or \
                    rel.endswith("/extnames.py") or rel == "app/extnames.py" or \
                    rel == "app/legal_terms.py":
                continue
            bad += [f"{rel}:{ln}: {t[:80]!r}" for ln, t in _texts(p)
                    if PATTERN.search(KEEP_LINE.sub("", t))]
    assert bad == []


# files whose job needs the real names (see the docstring)
SKIP_FILES = (
    "tests/rival_names.py", "tests/test_no_rival_names.py",
    "app/extnames.py", "web_app/web-extnames.js",
    "quantisheet_backoffice/extnames.py",
    # the Terms of Use, word for word as the website shows them (Dec 28)
    "app/legal_terms.py",
    # the Cloud AI package's own name, which pip needs
    "requirements.txt",
    # licensed / private material never ships; Jon's price folders
    "tools/ship_check.py", "tests/test_ship_check.py",
    "tools/aiken_eval.py", "tools/find_job_pdf.py", "tools/review_copy.py",
    "installer/quantisheet.iss", "installer/quantisheet_server.iss",
    "installer/quantisheet_claims.iss", ".gitignore",
    # downloads and installs the local AI runtime; the coding assistant
    "tools/install_deps.ps1", "tools/claude_code_info.py",
    # not ours / data
    "app/data/climate_zones_2021.json", "data/energy/pages.json",
    "web_app/pdf-lib.min.js", "web_app/fonts/fontkit.umd.min.js",
    # checks that the web page itself names no AI program
    "tests/test_field_ai_dec22.py")
# quantisheet.com comparison pages, which name the other programs on
# purpose, as the live pages do (PR 282, Dec 28)
SKIP_DIRS = ("vendor/", "browser_extension/pdfjs/",
             "website/2026-12-28-comparisons/")
# where a host name may carry a name (it is the address to allow)
HOST_FILES = ("installer/policy/en-US/QuantiSheet.adml",
              "docs/IT_DEPLOYMENT.md", "cloudflare/site/app-csp.txt")
HOST = re.compile(r"[\w*.-]+\.(?:com|net|ai)\b")
# lines a file format or a licence needs as they are: PDF's own Adobe
# character collections and their copyright notice, and the class names
# inside a .btx tool set file that the importer reads, and a field of the
# XML schedule format, the registered media type of an XFDF file, and the
# Spanish word for spring (the season) in the screen word list
KEEP_LINE = re.compile(r"Adobe-(Identity|Japan|GB|CNS|Korea)|Registry \(Adobe\)|"
                       r"vnd\.adobe\.xfdf|\"Spring\": \"Primavera\"|"
                       r"CriticalSlackLimit|"
                       r"Adobe Systems Incorporated|Adobe CMap|"
                       r"Bluebeam\.PDF\.Annotations|adobe:ns|ns\.adobe\.com|"
                       # macOS's own name for the PDF file type (Info.plist)
                       r"com\\?\.adobe\\?\.pdf")
TEXT_EXT = (".py", ".js", ".html", ".css", ".json", ".md", ".txt", ".adml",
            ".admx", ".iss", ".bat", ".sh", ".spec", ".toml", ".ftl", ".xml",
            ".yml", ".yaml", ".plist", ".swift", ".ps1", ".cfg", ".ini",
            ".csv")


def _files():
    try:
        out = subprocess.run(["git", "ls-files"], cwd=ROOT, check=True,
                             capture_output=True, text=True).stdout
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("not a git checkout")
    return [f for f in out.split("\n") if f]


def test_no_other_program_named_anywhere_in_the_code():
    bad = []
    for rel in _files():
        if rel.startswith(SKIP_DIRS):
            continue
        if rel in SKIP_FILES:
            continue
        if PATTERN.search(rel):
            bad.append(rel)
        if not rel.endswith(TEXT_EXT):
            continue
        try:
            with open(os.path.join(ROOT, rel), encoding="utf-8",
                      errors="replace") as f:
                for i, ln in enumerate(f, 1):
                    if rel in HOST_FILES:
                        ln = HOST.sub("", ln)
                    if PATTERN.search(KEEP_LINE.sub("", ln)):
                        bad.append(f"{rel}:{i}: {ln.strip()[:80]}")
        except OSError:
            continue
    assert bad == []


def test_the_wire_file_keeps_its_promise():
    """app/extnames.py names programs only in its strings and comments,
    and nothing in it is shown on screen by itself: the labels it gives
    are neutral."""
    from app import extnames
    for _id, label in extnames.CLOUD_AI_MODELS:
        assert not PATTERN.search(label), label
    for _id, label, _url in extnames.AI_PRESETS:
        assert not PATTERN.search(label), label
