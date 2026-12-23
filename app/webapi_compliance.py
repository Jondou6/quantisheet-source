"""Batch Compliance & Redaction on the web (web, iPad, iPhone and Android;
web-compliance.js), Dec 22.

The desktop's own batch (app/compliance_batch.py) run in the browser by
Pyodide: the PDFs the person picks are written into the browser's own
memory, redacted, read back and proven exactly as on the desktop, and the
results come back as one zip: "Redacted/" holds only the proven files,
manifest.json and compliance_manifest.pdf; any file not proven is in its
own top folder, "NOT PROVEN (do not send)/", never in "Redacted/". Nothing
is uploaded. Digital signing is desktop only (app/sign isn't shipped).

    compliance_prepare  {}                       -> {"dir": the input folder}
    compliance_run      {rules, options, names?} -> {"zip", "summary",
                                                     "files", "exit_code"}
"""
import os
import shutil
import zipfile

from . import compliance_batch as cb

ROOT = "/job/compliance"
IN = ROOT + "/PDFs"
OUT = ROOT + "/Redacted"
ZIP = ROOT + "/redacted.zip"


def compliance_prepare(root=ROOT):
    """An empty input folder (the last run's files are dropped)."""
    shutil.rmtree(root, ignore_errors=True)
    os.makedirs(os.path.join(root, "PDFs"), exist_ok=True)
    return {"dir": os.path.join(root, "PDFs")}


def compliance_run(rules=None, options=None, root=ROOT):
    rules = rules or {}
    options = dict(options or {})
    r = cb.Rules(keywords=rules.get("keywords") or [],
                 regexes=rules.get("regexes") or [],
                 patterns=rules.get("patterns") or [],
                 case=bool(rules.get("case")),
                 whole_word=rules.get("whole_word", True),
                 preset=rules.get("preset") or None,
                 keep_partial=rules.get("keep_partial"))
    # no OCR engine in the browser: scanned pages are not read here
    options.pop("ocr", None)
    allowed = ("bates_prefix", "bates_start", "bates_digits",
               "retain_until", "retain_years", "retention_label",
               "stamp_text", "stamp_position", "operator", "boxes",
               "sanitize", "strip_job", "allow_scans")
    o = cb.Options(**{k: options[k] for k in allowed
                      if options.get(k) not in (None, "")})
    src, out = os.path.join(root, "PDFs"), os.path.join(root, "Redacted")
    shutil.rmtree(out, ignore_errors=True)
    shutil.rmtree(cb.quarantine_dir(out), ignore_errors=True)
    rep = cb.run(src, out, r, o)
    # the folders as the person knows them, not the browser's own paths
    rep.src_label = "the PDFs picked on this device"
    rep.out_label = "Redacted (in the downloaded zip)"
    cb.write_manifests(rep)
    zpath = os.path.join(root, "redacted.zip")
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for folder, top in ((out, "Redacted"),
                            (cb.quarantine_dir(out), cb.NOT_PROVEN_DIR)):
            for base, _dirs, files in os.walk(folder):
                for f in sorted(files):
                    p = os.path.join(base, f)
                    z.write(p, top + "/" + os.path.relpath(
                        p, folder).replace(os.sep, "/"))
    d = rep.to_dict()
    return {"zip": zpath, "summary": d["summary"],
            "exit_code": rep.exit_code(),
            "files": [{"source": f["source"], "status": f["status"],
                       "output": f["output"] and out + "/" + f["output"],
                       "proof": f["proof"], "leak_check": f["leak_check"],
                       "reasons": f["reasons"][:4], "redactions":
                       f["redactions"], "bates_first": f["bates_first"],
                       "bates_last": f["bates_last"]} for f in d["files"]]}


CALLS = {"compliance_prepare": compliance_prepare,
         "compliance_run": compliance_run}
