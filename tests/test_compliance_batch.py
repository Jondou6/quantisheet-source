"""Batch Compliance & Redaction (feature #6, phase 1; app/compliance_batch):
a folder of made-up PDFs redacted, read back and proven, Bates-numbered
and stamped, with manifest.json and compliance_manifest.pdf. A file is only
"proven" when every check passes on the written file; anything else is
"not proven" and kept apart, and the command exits 2."""
import json
import os

import fitz
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import cli, compliance_batch as cb            # noqa: E402

NAME = "Smithers"
SSN = "123-45-6789"
CARD = "4111 1111 1111 1111"


def _pdf(path, pages=2, title=None, extra=None):
    d = fitz.open()
    for j in range(pages):
        p = d.new_page(width=612, height=792)
        p.insert_text((72, 100), f"Employee Jane {NAME} SSN {SSN}",
                      fontsize=11)
        p.insert_text((72, 130), "Reach jane@example.com or 555-123-4567",
                      fontsize=11)
        p.insert_text((72, 160), f"Card {CARD} on file", fontsize=11)
        p.insert_text((72, 190), f"Riverbend Library page {j + 1} stays",
                      fontsize=11)
        if extra:
            extra(d, p)
    if title:
        d.set_metadata({"title": title})
    d.save(path)
    d.close()


@pytest.fixture
def folder(tmp_path):
    src = tmp_path / "in"
    src.mkdir()
    for i in (1, 2, 10):
        _pdf(str(src / f"file{i}.pdf"))
    return src


def _all_text(path):
    d = fitz.open(path)
    try:
        return "\n".join(p.get_text() for p in d)
    finally:
        d.close()


def _raw(path):
    with open(path, "rb") as f:
        return f.read()


def test_redacts_proves_and_numbers_the_whole_folder(folder, tmp_path):
    out = tmp_path / "out"
    rules = cb.Rules(keywords=[NAME], patterns=["ssn", "card", "email",
                                                "phone"])
    opts = cb.Options(bates_prefix="ACME", bates_start=7, bates_digits=5,
                      retain_until="2033-12-31", sanitize=True)
    seen = []
    rep = cb.run(str(folder), str(out), rules, opts,
                 progress=lambda i, n, name: seen.append((i, n, name)))
    assert rep.all_proven and rep.exit_code() == 0
    # natural name order: 2 before 10
    assert [f.rel for f in rep.files] == ["file1.pdf", "file2.pdf",
                                          "file10.pdf"]
    assert seen[0] == (0, 3, "file1.pdf")
    # Bates continuous across files
    assert [(f.bates_first, f.bates_last) for f in rep.files] == [
        ("ACME00007", "ACME00008"), ("ACME00009", "ACME00010"),
        ("ACME00011", "ACME00012")]
    for f in rep.files:
        assert f.status == cb.PROVEN
        assert os.path.dirname(f.out) == str(out)
        text = _all_text(f.out)
        for secret in (NAME, SSN, "jane@example.com", "555-123-4567",
                       "4111"):
            assert secret not in text
            assert secret.encode() not in _raw(f.out)
        assert "Riverbend Library" in text           # the rest stays text
        assert "Retain until 2033-12-31" in text
        assert f.bates_first in text
        assert f.out_sha256 == cb.sha256_file(f.out)
        assert f.hits == {"keyword 1": 2, "SSNs": 2,
                          "Credit card numbers": 2, "Email addresses": 2,
                          "Phone numbers": 2}
        assert {c["status"] for c in f.checks} == {"PASS"}
        names = " ".join(c["check"] for c in f.checks)
        assert "proof()" in names and "leak_check()" in names
    # the originals are untouched
    assert NAME in _all_text(str(folder / "file1.pdf"))


def test_manifests_list_every_file_without_the_secret_words(folder,
                                                            tmp_path):
    out = tmp_path / "out"
    rep = cb.run(str(folder), str(out),
                 cb.Rules(keywords=[NAME], regexes=[r"Jane\s+\w+"],
                          patterns=["SSNs"]),
                 cb.Options(bates_prefix="DOC"))
    m = json.loads((out / cb.MANIFEST_JSON).read_text("utf-8"))
    assert m["summary"] == dict(m["summary"], files=3, proven=3,
                                not_proven=0, failed=0, all_proven=True)
    assert m["compliance_manifest_pdf_sha256"] == cb.sha256_file(
        str(out / cb.MANIFEST_PDF))
    for f in m["files"]:
        assert f["source_sha256"] == cb.sha256_file(str(folder /
                                                        f["source"]))
        assert f["output_sha256"] == cb.sha256_file(str(out / f["output"]))
    # keywords and custom expressions only as hashes
    blob = json.dumps(m)
    assert NAME not in blob and "Jane" not in blob
    assert m["rules"]["keywords"][0]["sha256"] == cb._sha(NAME)
    assert m["rules"]["patterns"] == ["SSNs"]
    pdf = str(out / cb.MANIFEST_PDF)
    text = _all_text(pdf)
    assert "Compliance manifest" in text and "is proven." in text
    flat = "".join(text.split())
    assert "10.pdf" in text and m["files"][0]["output_sha256"] in flat
    assert NAME not in text and SSN not in text
    assert rep.manifest_pdf == pdf


def test_a_deliberate_failure_exits_2_and_nothing_unproven_is_in_out(
        tmp_path):
    """Chief's brief: fail closed. A redacted word left in a private string
    of the PDF (a place nothing removes) fails leak_check(); the file is
    never put in --out, the command exits 2, and the manifest says why."""
    src = tmp_path / "in"
    src.mkdir()

    def private(d, p):
        d.xref_set_key(d.pdf_catalog(), "QSPrivate",
                       fitz.get_pdf_str(f"{NAME} personnel file"))
    _pdf(str(src / "a.pdf"), extra=private)
    _pdf(str(src / "b.pdf"))
    out = tmp_path / "out"
    code = cli.main(["compliance-batch", "--in", str(src), "--out", str(out),
                     "--keyword", NAME])
    assert code == 2
    assert sorted(os.listdir(out)) == ["b.pdf", cb.MANIFEST_PDF,
                                       cb.MANIFEST_JSON]
    beside = tmp_path / f"out - {cb.NOT_PROVEN_DIR}"
    assert (beside / "a.pdf").exists()
    m = json.loads((out / cb.MANIFEST_JSON).read_text("utf-8"))
    a = [f for f in m["files"] if f["source"] == "a.pdf"][0]
    assert a["status"] == cb.NOT_PROVEN and a["output"] is None
    assert a["leak_check"] == "FAIL" and a["proof"] == "PASS"
    assert a["not_proven_copy"] == f"{cb.NOT_PROVEN_DIR}/a.pdf"
    assert a["not_proven_copy_sha256"] == cb.sha256_file(str(beside /
                                                             "a.pdf"))
    assert "leak check: still found in other content" in " ".join(a["reasons"])
    # a word left in the title is now removed, not just flagged; and when
    # every file is proven the folder beside the output isn't left behind
    (src / "a.pdf").unlink()
    _pdf(str(src / "a.pdf"), title=f"{NAME} personnel file")
    rep = cb.run(str(src), str(tmp_path / "out2"), cb.Rules(keywords=[NAME]),
                 cb.Options())
    assert rep.all_proven
    assert rep.files[0].extras == {"document properties": 1}
    assert not os.path.exists(cb.quarantine_dir(str(tmp_path / "out2")))


def test_a_rules_file_with_fixed_boxes_stamp_operator_and_utc(tmp_path):
    src = tmp_path / "in"
    src.mkdir()
    _pdf(str(src / "a.pdf"))
    _pdf(str(src / "b.pdf"))
    prof = tmp_path / "rules.json"
    prof.write_text(json.dumps({
        "keywords": [NAME], "patterns": ["ssn"],
        # the line "Card 4111 ..." boxed on page 1 of every file
        "boxes": [{"page": 1, "rect": [60, 140, 400, 170]}],
        "bates": {"prefix": "PRF", "digits": 4, "start": 50},
        "stamp": {"text": "CONFIDENTIAL - retain until {retain_until}",
                  "position": "top-right", "retain_until": "2034-01-31"},
        "sanitize": True, "operator": "J. Tester"}), "utf-8")
    out = tmp_path / "out"
    assert cli.main(["compliance-batch", "--in", str(src / "a.pdf"),
                     "--in", str(src / "b.pdf"), "--out", str(out),
                     "--profile", str(prof)]) == 0
    m = json.loads((out / cb.MANIFEST_JSON).read_text("utf-8"))
    assert m["operator"] == "J. Tester"
    assert m["started_utc"].endswith("Z") and m["finished_utc"].endswith("Z")
    assert m["options"]["fixed_boxes"] == 1
    assert m["options"]["stamp_position"] == "top-right"
    for f in m["files"]:
        assert f["operator"] == "J. Tester"
        assert f["processed_utc"].endswith("Z")
        assert f["retention_stamp"] == \
            "CONFIDENTIAL - retain until 2034-01-31"
        assert f["matches"]["fixed boxes"] == 1
        assert f["proof"] == "PASS" and f["leak_check"] == "PASS"
    assert [(f["bates_first"], f["bates_last"]) for f in m["files"]] == [
        ("PRF0050", "PRF0051"), ("PRF0052", "PRF0053")]
    d = fitz.open(str(out / "a.pdf"))
    try:
        p1, p2 = d[0].get_text(), d[1].get_text()
        assert "4111" not in p1 and "4111" in p2     # the box: page 1 only
        assert "CONFIDENTIAL - retain until 2034-01-31" in p1
        hit = d[0].search_for("CONFIDENTIAL")[0]
        assert hit.y0 < 60 and hit.x0 > 300          # top right
    finally:
        d.close()
    # the command line adds to the file and wins
    rules, opts = cb.load_profile(str(prof), keywords=["Riverbend"],
                                  bates_prefix="CLI")
    assert rules.keywords == [NAME, "Riverbend"] and opts.bates_prefix == "CLI"
    bad = tmp_path / "bad.json"
    bad.write_text('{"keyword": ["x"]}', "utf-8")
    with pytest.raises(ValueError):
        cb.load_profile(str(bad))


def test_hidden_layers_are_shown_searched_and_redacted(tmp_path):
    src = tmp_path / "in"
    src.mkdir()
    d = fitz.open()
    p = d.new_page()
    p.insert_text((72, 100), "Visible line stays", fontsize=12)
    ocg = d.add_ocg("Hidden notes", on=False)
    p.insert_text((72, 140), f"Hidden {NAME} note", fontsize=12, oc=ocg)
    d.save(str(src / "layers.pdf"))
    rep = cb.run(str(src), str(tmp_path / "out"), cb.Rules(keywords=[NAME]),
                 cb.Options(sanitize=True))
    f = rep.files[0]
    assert f.status == cb.PROVEN and f.layers == 1 and f.boxes == 1
    assert NAME.encode() not in _raw(f.out)


def test_each_proven_file_can_be_digitally_signed(tmp_path):
    pytest.importorskip("pyhanko")
    src = tmp_path / "in"
    src.mkdir()
    _pdf(str(src / "a.pdf"), pages=1)
    rep = cb.run(str(src), str(tmp_path / "out"), cb.Rules(keywords=[NAME]),
                 cb.Options(sign={"name": "Records Desk"}, operator="t"))
    f = rep.files[0]
    assert f.status == cb.PROVEN, f.reasons
    assert f.signed and f.result_of("signature") == "PASS"
    from app.sign import verify
    sigs = [r for r in verify.verify_document(f.out) if "field" in r]
    assert len(sigs) == 1 and sigs[0].get("intact", sigs[0].get("valid"))
    assert f.out_sha256 == cb.sha256_file(f.out)
    assert NAME.encode() not in _raw(f.out)


def test_scanned_pages_are_not_proven_unless_allowed(tmp_path):
    src = tmp_path / "in"
    src.mkdir()
    d = fitz.open()
    p = d.new_page()
    pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 40, 40), False)
    pix.clear_with(180)
    p.insert_image(fitz.Rect(72, 72, 300, 300), pixmap=pix)
    d.save(str(src / "scan.pdf"))
    rules = cb.Rules(patterns=["ssn"])
    rep = cb.run(str(src), str(tmp_path / "o1"), rules, cb.Options())
    assert rep.files[0].status == cb.NOT_PROVEN
    assert rep.files[0].scanned == [0]
    assert "OCR" in " ".join(rep.files[0].reasons)
    rep = cb.run(str(src), str(tmp_path / "o2"), rules,
                 cb.Options(allow_scans=True))
    assert rep.files[0].status == cb.PROVEN


def test_locked_and_broken_files_fail_and_give_back_their_numbers(
        folder, tmp_path):
    (folder / "file0.pdf").write_bytes(b"not a pdf at all")
    d = fitz.open()
    d.new_page().insert_text((72, 72), f"{NAME}")
    d.save(str(folder / "file3.pdf"), encryption=fitz.PDF_ENCRYPT_AES_256,
           owner_pw="o", user_pw="u")
    rep = cb.run(str(folder), str(tmp_path / "out"),
                 cb.Rules(keywords=[NAME]), cb.Options(bates_prefix="B"))
    st = {f.rel: f.status for f in rep.files}
    assert st == {"file0.pdf": cb.FAILED, "file1.pdf": cb.PROVEN,
                  "file2.pdf": cb.PROVEN, "file3.pdf": cb.FAILED,
                  "file10.pdf": cb.PROVEN}
    assert rep.exit_code() == 2
    locked = [f for f in rep.files if f.rel == "file3.pdf"][0]
    assert "locked" in locked.reasons[0] and locked.out is None
    # the failed files used no Bates numbers
    assert [f.bates_first for f in rep.files if f.status == cb.PROVEN] == [
        "B000001", "B000003", "B000005"]


def test_rotated_pages_and_form_fields(tmp_path):
    src = tmp_path / "in"
    src.mkdir()

    def field(d, p):
        w = fitz.Widget()
        w.field_type = fitz.PDF_WIDGET_TYPE_TEXT
        w.field_name = f"emp{p.number}"
        w.field_value = f"{NAME} 2"
        w.rect = fitz.Rect(72, 92, 260, 106)
        p.add_widget(w)
    _pdf(str(src / "f.pdf"), pages=1, extra=field)
    d = fitz.open()
    p = d.new_page()
    p.insert_text((72, 100), f"Name {NAME} here")
    p.set_rotation(90)
    d.save(str(src / "r.pdf"))
    rep = cb.run(str(src), str(tmp_path / "out"),
                 cb.Rules(keywords=[NAME]),
                 cb.Options(bates_prefix="R", retain_years=1))
    assert rep.all_proven, cb.summary_lines(rep)
    for f in rep.files:
        assert NAME.encode() not in _raw(f.out)
        assert NAME not in _all_text(f.out)


def test_rules_and_options_check_their_input(tmp_path):
    with pytest.raises(ValueError):
        cb.Rules(regexes=["(unclosed"])
    with pytest.raises(ValueError):
        cb.Rules(patterns=["passport"])
    assert cb.Rules(patterns=["SSN", "ssns", "SSNs"]).patterns == ["SSNs"]
    with pytest.raises(ValueError):
        cb.run(str(tmp_path), str(tmp_path / "o"), cb.Rules())
    with pytest.raises(ValueError):                     # same folder
        cb.run(str(tmp_path), str(tmp_path), cb.Rules(keywords=["x"]))
    with pytest.raises(ValueError):
        cb.Options(retain_until="31/12/2033")
    import datetime
    assert cb._retention_date(None, 7, datetime.date(2024, 2, 29)) == \
        datetime.date(2031, 2, 28)


def test_subfolders_keep_their_layout_and_skip_the_output(folder, tmp_path):
    sub = folder / "HR"
    sub.mkdir()
    _pdf(str(sub / "hr.pdf"), pages=1)
    out = folder / "redacted"               # inside the source folder
    rep = cb.run(str(folder), str(out), cb.Rules(keywords=[NAME]),
                 cb.Options(recursive=True))
    assert sorted(f.rel.replace(os.sep, "/") for f in rep.files) == [
        "HR/hr.pdf", "file1.pdf", "file10.pdf", "file2.pdf"]
    assert (out / "HR" / "hr.pdf").exists()
    # a second run doesn't pick up the first run's output
    rep = cb.run(str(folder), str(out), cb.Rules(keywords=[NAME]),
                 cb.Options(recursive=True))
    assert len(rep.files) == 4


def test_command_line_exit_codes(folder, tmp_path, capsys):
    out = tmp_path / "out"
    kw = tmp_path / "words.txt"
    kw.write_text(f"{NAME}\n\nRiverbend\n", "utf-8")
    code = cli.main(["compliance-batch", str(folder), str(out),
                     "--keywords-file", str(kw), "--pattern", "ssn",
                     "--bates", "CLI", "--retain-years", "7", "--sanitize"])
    assert code == 0
    got = capsys.readouterr().out
    assert "PROVEN" in got and "3 proven" in got
    assert "Riverbend" not in _all_text(str(out / "file1.pdf"))
    # --json, and exit 2 when a file can't be proven
    (folder / "zz.pdf").write_bytes(b"broken")
    code = cli.main(["--json", "compliance-batch", str(folder),
                     str(tmp_path / "o2"), "--keyword", NAME])
    assert code == 2
    m = json.loads(capsys.readouterr().out)
    assert m["summary"]["failed"] == 1
    # bad input is an error (1), not a crash
    assert cli.main(["compliance-batch", str(folder), str(tmp_path / "o3"),
                     "--pattern", "nope"]) == 1


def test_stop_after_the_current_file(folder, tmp_path):
    calls = []

    def cancel():
        calls.append(1)
        return len(calls) > 1
    rep = cb.run(str(folder), str(tmp_path / "out"),
                 cb.Rules(keywords=[NAME]), cb.Options(), cancel=cancel)
    assert len(rep.files) == 1 and rep.cancelled
    assert rep.exit_code() == 2
    m = json.loads((tmp_path / "out" / cb.MANIFEST_JSON).read_text("utf-8"))
    assert m["summary"]["stopped_early"] is True


def test_dialog_runs_the_batch(folder, tmp_path):
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])      # noqa: F841
    from app import compliance_batch_ui as ui
    dlg = ui.ComplianceBatchDialog(None, str(folder))
    assert dlg.out.text().endswith("in - redacted")
    dlg.out.setText(str(tmp_path / "out"))
    dlg.keywords.setPlainText(NAME)
    dlg.bates_on.setChecked(True)
    dlg.bates_prefix.setText("UI")
    dlg.ret_on.setChecked(True)
    src, out, rules, opts = dlg.job()
    assert rules.keywords == [NAME] and "SSNs" in rules.patterns
    assert opts.bates_prefix == "UI" and opts.retain_until and opts.sanitize
    rep = dlg.start(wait=True)
    assert rep is not None and rep.all_proven
    assert "Every file is proven" in dlg.status.text()
    assert dlg.report_btn.isEnabled() and dlg.folder_btn.isEnabled()
    assert "3 proven" in dlg.log.toPlainText()
    dlg.close()


def test_the_web_version_ships_and_sends_nothing():
    """The web build (web, iPad, iPhone, Android) runs the same engine in
    the browser (app/webapi_compliance.py) and checks the files with PDF.js
    before offering the zip (tools/web_test/compliance_run.js plays it on a
    desktop, iPhone and iPad)."""
    import importlib.util
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    spec = importlib.util.spec_from_file_location(
        "build_web_app", os.path.join(root, "tools", "build_web_app.py"))
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    assert "web-compliance.js" in tool.SCRIPTS
    assert {"app.compliance_batch", "app.webapi_compliance"} <= set(
        tool.web_modules())
    with open(os.path.join(root, "web_app", "web-compliance.js"),
              encoding="utf-8") as f:
        js = f.read()
    for word in ("fetch(", "XMLHttpRequest", "sendBeacon", "WebSocket",
                 "localStorage", "http://", "https://"):
        assert word not in js, word
    assert "secondReader(" in js and 'call("compliance_run"' in js
    with open(os.path.join(root, "web_app", "web-redact.js"),
              encoding="utf-8") as f:
        assert "QSCompliance.open()" in f.read()
    from app import webapi
    assert {"compliance_prepare", "compliance_run"} <= set(webapi.CALLS)


def test_web_calls_run_the_batch_and_zip_it(tmp_path):
    import zipfile
    from app import webapi_compliance as w
    root = str(tmp_path / "job")
    d = w.compliance_prepare(root=root)["dir"]
    _pdf(os.path.join(d, "a.pdf"), title=f"{NAME} file")
    got = w.compliance_run({"keywords": [NAME], "patterns": ["SSNs"]},
                           {"bates_prefix": "W", "retain_years": 3,
                            "sanitize": True, "bates_start": ""},
                           root=root)
    assert got["summary"]["all_proven"] and got["exit_code"] == 0
    # the web (Pyodide) always uses /; on Windows the desktop test uses \\
    assert got["files"][0]["output"].replace(os.sep, "/").endswith(
        "/Redacted/a.pdf")
    names = zipfile.ZipFile(got["zip"]).namelist()
    assert sorted(names) == ["Redacted/a.pdf",
                             "Redacted/compliance_manifest.pdf",
                             "Redacted/manifest.json"]
    m = json.loads(zipfile.ZipFile(got["zip"]).read("Redacted/manifest.json"))
    assert m["source_folder"] == "the PDFs picked on this device"
    assert m["files"][0]["output"] == "a.pdf"
    assert NAME not in json.dumps(m)


# ---- chief's test spec (Dec 22): identifiers, presets, court filing ----------

def _text(path):
    d = fitz.open(path)
    try:
        return "\n".join(p.get_text() for p in d)
    finally:
        d.close()


def _one(tmp_path, build, rules, **opts):
    src = tmp_path / "in"
    src.mkdir(exist_ok=True)
    d = fitz.open()
    build(d)
    d.save(str(src / "a.pdf"))
    d.close()
    rep = cb.run(str(src), str(tmp_path / "out"), rules, cb.Options(**opts))
    return rep, rep.files[0]


def test_the_finder_reads_labels_columns_digit_boxes_and_checks_numbers():
    """Structured numbers are checked (Luhn, ABA, VIN, SSN ranges); bare
    numbers are taken only next to a label that says what they are."""
    from app import pii_detect as pd
    f = pd.Finder(patterns=list(pd.PATTERNS)[:-1])
    text = ("SSN: 345567891 and 123-45-6789; job 2024-117, spec 07 54 00, "
            "PO 4500123456, PO 24-1234567, 123-45-67890 stay. EIN 12-3456789. "
            "Routing number: 021000021 Account No. 000123456789. "
            "Visa 4111 1111 1111 1111 but 1234 5678 9012 3456 stays. "
            "Date of birth is June 7, 1983; week ending 06/07/2024 stays. "
            "Call (615) 555-0123 ext. 214. VIN 1HGCM82633A004352. "
            "jane@example.com at 1234 Elm Street, Springfield, IL 62704.")
    got = {(lab, text[s:e]) for lab, s, e in f.spans(text)}
    for want in [("SSNs", "345567891"), ("SSNs", "123-45-6789"),
                 ("Taxpayer IDs (EIN, TIN)", "12-3456789"),
                 ("Bank routing numbers", "021000021"),
                 ("Bank account numbers", "000123456789"),
                 ("Credit card numbers", "4111 1111 1111 1111"),
                 ("Dates of birth", "June 7, 1983"),
                 ("Phone numbers", "(615) 555-0123"),
                 ("Vehicle IDs and plates", "1HGCM82633A004352"),
                 ("Email addresses", "jane@example.com"),
                 ("Street addresses", "1234 Elm Street, Springfield, IL 62704")]:
        assert want in got
    taken = " ".join(t for _, t in got)
    for stays in ("2024-117", "07 54 00", "4500123456", "24-1234567",
                  "67890", "1234 5678 9012 3456", "06/07/2024", "214"):
        assert stays not in taken, stays


def test_column_headers_digit_boxes_and_rotated_pages(tmp_path):
    """A table column under "SSN", a W-9's one-digit-per-box number, and
    the same on a page turned 180 degrees."""
    def build(d):
        for rot in (0, 180):
            p = d.new_page(width=612, height=792)
            p.set_rotation(rot)

            def put(x, y, t, size=9):      # upright as the page is seen
                p.insert_text(fitz.Point(x, y) * p.derotation_matrix, t,
                              fontsize=size, rotate=p.rotation)
            for x, h in ((40, "Employee"), (160, "SSN"), (260, "Rate")):
                put(x, 80, h)
            for i, n in enumerate(("381442210", "402551873")):
                put(40, 100 + 16 * i, f"Worker {i}")
                put(160, 100 + 16 * i, n)
                put(260, 100 + 16 * i, "41.25")
            put(360, 200, "Social security number", 7)
            x = 360
            for c in "209-48-1351":
                put(x + 3, 220, c, 10)
                x += 10 if c == "-" else 14
    rep, f = _one(tmp_path, build, cb.Rules(preset="construction-payroll"))
    assert f.status == cb.PROVEN, f.reasons
    out = _text(f.out)
    for gone in ("381442210", "402551873", "2 0 9", "1351"):
        assert gone not in out
    assert out.count("41.25") == 4


def test_court_filing_keeps_last_four_and_the_year(tmp_path):
    def build(d):
        p = d.new_page()
        p.insert_text((72, 100), "SSN 123-45-6789; DOB 1982-05-06", fontsize=11)
        p.insert_text((72, 130), "Born June 7, 1983. Account no. 000123456789",
                      fontsize=11)
        p.insert_text((72, 160), "Case No. 2:24-cv-01234", fontsize=11)
    rep, f = _one(tmp_path, build, cb.Rules(preset="court-filing"),
                  bates_prefix="PLTF", sanitize=True)
    assert f.status == cb.PROVEN, f.reasons
    out = " ".join(_text(f.out).split())
    for kept in ("6789", "1982", "1983", "6789", "2:24-cv-01234", "PLTF000001"):
        assert kept in out
    for gone in ("123-45", "05-06", "June 7", "00012345"):
        assert gone not in out
    m = json.loads(open(rep.manifest_json, encoding="utf-8").read())
    assert m["rules"]["preset"] == "court-filing"
    assert m["rules"]["keep_last4_and_year"] is True


def test_matches_outside_the_page_text_are_removed(tmp_path):
    """Notes, form fields, bookmarks, properties, XMP, attachments, page
    labels and text outside the crop box: a match there is removed (not
    only flagged), and the file is proven."""
    def build(d):
        p = d.new_page(width=612, height=792)
        p.insert_text((72, 100), f"Employee {NAME}", fontsize=11)
        p.insert_text((72, 700), f"Off-page {NAME} 789-01-2345", fontsize=11)
        p.set_cropbox(fitz.Rect(0, 0, 612, 400))
        p.add_text_annot((300, 100), f"Call about {NAME}")
        w = fitz.Widget()
        w.field_type = fitz.PDF_WIDGET_TYPE_TEXT
        w.field_name = "ssn"
        w.field_value = "SSN 222-33-4444"
        w.rect = fitz.Rect(72, 200, 300, 216)
        p.add_widget(w)
        d.set_toc([[1, f"{NAME} file", 1]])
        d.set_metadata({"title": f"{NAME} file"})
        d.set_xml_metadata(f"<x:xmpmeta xmlns:x='adobe:ns:meta/'>{NAME}</x:xmpmeta>")
        d.embfile_add("notes.txt", b"SSN 555-66-7777")
        d.set_page_labels([{"startpage": 0, "prefix": f"{NAME}-", "style": "D"}])
    rep, f = _one(tmp_path, build, cb.Rules(keywords=[NAME], patterns=["ssn"]))
    assert f.status == cb.PROVEN, f.reasons
    assert f.off_page >= 1
    assert set(f.extras) >= {"markups and notes", "form fields", "bookmarks",
                             "document properties", "XMP metadata",
                             "attached files", "page labels"}
    raw = open(f.out, "rb").read()
    assert NAME.encode() not in raw
    d = fitz.open(f.out)
    assert d.get_toc()[0][1] == "[redacted] file"
    assert not d.embfile_names()
    d.close()


def test_bates_numbers_that_would_outgrow_their_digits_are_refused(folder,
                                                                   tmp_path):
    with pytest.raises(ValueError, match="more than 2 digits"):
        cb.run(str(folder), str(tmp_path / "out"), cb.Rules(keywords=[NAME]),
               cb.Options(bates_prefix="X", bates_start=95, bates_digits=2))
    assert not (tmp_path / "out").exists()


def test_presets_on_the_command_line_and_in_a_rules_file(folder, tmp_path):
    out = tmp_path / "out"
    code = cli.main(["--json", "compliance-batch", "--in", str(folder),
                     "--out", str(out), "--preset", "court-filing"])
    assert code == 0
    prof = tmp_path / "rules.json"
    prof.write_text(json.dumps({"preset": "hipaa-safe-harbor",
                                "keywords": [NAME]}), "utf-8")
    rules, opts = cb.load_profile(str(prof))
    assert rules.preset == "hipaa-safe-harbor"
    assert "Medical record and health plan numbers" in rules.patterns
    assert rules.keywords == [NAME]
    with pytest.raises(ValueError, match="unknown preset"):
        cb.Rules(preset="nope")


def test_the_web_lists_the_same_patterns_and_presets():
    from app import pii_detect as pd
    js = open(os.path.join(os.path.dirname(__file__), "..", "web_app",
                           "web-compliance.js"), encoding="utf-8").read()
    pats = json.loads(js.split("const PATTERNS = ", 1)[1].split(";\n", 1)[0])
    presets = json.loads(js.split("const PRESETS = ", 1)[1].split(";\n", 1)[0])
    assert pats == list(pd.PATTERNS)
    assert {k: (v["patterns"], v["keep"]) for k, v in presets.items()} == {
        k: (v["patterns"], v["keep_partial"]) for k, v in pd.PRESETS.items()}


def test_scan_areas_skip_sentences_and_cover_whole_words():
    """On scans: a label at the end of one sentence line and the start of
    the next is not a table header (its 'column' was a line of other
    numbers), and a box OCR put short of a word's last letters grows over
    the rest of that word but not the next one."""
    from app import pii_detect
    d = fitz.open()
    p = d.new_page()
    p.insert_text((40, 330), "Part II   Certification. I certify that the number is my correct taxpayer", fontsize=7)
    p.insert_text((40, 342), "identification number. Signature of person   Date 03/18/2024", fontsize=7)
    p.insert_text((40, 360), "Vendor setup for P.O. 24-4617, spec section 22 11 16", fontsize=8)
    f = cb.Rules(preset="construction-payroll").finder()
    assert f.column_areas(p) == []
    p.insert_text((40, 420), "jane.doe@example.com  rate 40.47", fontsize=10)
    word = p.search_for("jane.doe@example.com")[0]
    short = fitz.Rect(word.x0, word.y0, word.x1 - 10, word.y1)
    grown = pii_detect.ink_grow(p, short)
    assert grown.x1 >= word.x1 - 0.5
    assert grown.x1 < p.search_for("rate")[0].x0


def test_digits_left_beside_a_label_hold_a_scan_back():
    """The scan read-back: pieces of a number still showing under a label
    that stands alone ("Social Security Number") are reported; another
    field under it ("Start date 04/15/2024") is not."""
    d = fitz.open()
    p = d.new_page()
    p.insert_text((170, 128), "U.S. Social Security Number", fontsize=7)
    p.insert_text((172, 142), "6 3", fontsize=10)
    p.insert_text((240, 142), "9 1", fontsize=10)
    f = cb.Rules(preset="construction-payroll").finder()
    assert "SSNs" in f.label_leftovers(p)
    q = d.new_page()
    q.insert_text((40, 128), "Social Security", fontsize=8)
    q.insert_text((40, 142), "Start date 04/15/2024", fontsize=8)
    assert f.label_leftovers(q) == []
