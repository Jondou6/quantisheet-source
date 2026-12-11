"""Nothing a user sees compares QuantiSheet with another program (Jon,
Oct 30, before the Store). Export and import names that say which
program a file is for (Sage 300, QuickBooks IIF, HeavyBid, MS Project,
P6, DXF, RSMeans, EagleView) stay - Jon: "exporting to you can leave",
imports too. This checks every text in the program (not docstrings or
comments) for programs we only ever compared ourselves with.

Dec 9: Jon asked for a Procore link (budget export, RFI / submittal list
import). Those commands and their help page name Procore as the program
the file is for, in the files listed in PROCORE_FILES only; a text there
that names any other program on the list still fails."""
import ast
import glob
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RIVALS = re.compile(r"\b(acrobat|bluebeam|revu|planswift|procore|togal|"
                    r"stackct|on-?screen takeoff|foxit|stirling|trimble|"
                    r"plangrid|buildertrend|kreo|drawboard)\b", re.I)


PROCORE_FILES = {"app/procore_link.py", "app/procore_ui.py",
                 "app/procore_api.py", "app/procore_api_ui.py",
                 "app/policy.py", "app/legal.py",
                 "installer/policy/QuantiSheet.admx",
                 "installer/policy/en-US/QuantiSheet.adml",
                 "app/mw_menus.py", "app/helpcenter.py", "app/pm/center.py"}
_NOT_PROCORE = re.compile(RIVALS.pattern.replace("procore|", ""), re.I)


def _rival(rel, text):
    if rel.replace(os.sep, "/") in PROCORE_FILES:
        return bool(_NOT_PROCORE.search(text))
    return bool(RIVALS.search(text))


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


def test_no_comparison_with_another_program_in_any_text():
    bad = []
    for pkg in ("app", "quantisheet_claims", "quantisheet_backoffice"):
        for p in glob.glob(os.path.join(ROOT, pkg, "**", "*.py"),
                           recursive=True):
            rel = os.path.relpath(p, ROOT)
            if os.sep + "tests" + os.sep in p or "host_tests" in p or \
                    rel.endswith("oldnames.py"):
                continue
            bad += [f"{rel}:{ln}: {t[:80]!r}" for ln, t in _texts(p)
                    if _rival(rel, t)]
    assert bad == []


def test_procore_is_named_only_as_a_file_format():
    assert _rival("app/estimate.py", "faster than Procore")
    assert not _rival("app/procore_ui.py", "Export Budget to Procore")
    assert _rival("app/procore_ui.py", "unlike Bluebeam or Procore")


def test_web_pages_and_help_files_too():
    bad = []
    for ext in ("html", "js", "md", "txt", "adml", "iss"):
        for p in glob.glob(os.path.join(ROOT, "app", "**", "*." + ext),
                           recursive=True) + glob.glob(
                os.path.join(ROOT, "installer", "**", "*." + ext),
                recursive=True):
            with open(p, encoding="utf-8", errors="replace") as f:
                bad += [f"{os.path.relpath(p, ROOT)}:{i}" for i, ln in
                        enumerate(f, 1)
                        if _rival(os.path.relpath(p, ROOT), ln)]
    assert bad == []
