"""The job cost program (jobcost) read on the PC. The PowerShell step is replaced by one
that writes made-up rows, so what is tested is the connection string,
the SELECT, the 32-then-64-bit order, the errors said in plain words and
the rows becoming Direct Costs. The real program was never read."""
import csv
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import acct_jobcost as sage                           # noqa: E402
from app import extnames                                       # noqa: E402

DSN = extnames.JOBCOST_DRIVER + " Source"
from app.acctlink import LinkError                             # noqa: E402

HEAD = ["Job", "Extra", "Cost_Code", "Category", "Transaction_Type",
        "Transaction_Date", "Accounting_Date", "Description", "Units",
        "Unit_Cost", "Amount", "Vendor", "Invoice", "Debit_Account",
        "Credit_Account"]
ROWS = [
    ["26-001", "", "03-300", "M", "AP cost", "2026-11-03", "2026-11-05",
     "Ready mix, made up", "24", "150", "3600.00", "MADEUP", "INV-77",
     "5000", "2000"],
    ["26-001", "", "03-300", "L", "PR cost", "2026-11-07", "2026-11-07",
     "Payroll week 45", "80", "", "4120.50", "", "", "5100", "1000"],
    ["26-001", "", "03-300", "L", "PR cost", "2026-11-07", "2026-11-07",
     "Payroll week 45", "80", "", "4120.50", "", "", "5100", "1000"],
    ["26-001", "", "09-290", "S", "AP cost", "2026-12-01", "2026-12-02",
     "Drywall draw 1", "", "", "2500.00", "PRETEND", "S-1", "5200", "2000"],
    ["26-001", "", "09-290", "S", "JC cost", "2026-12-03", "2026-12-03",
     "Correction", "", "", "-100.00", "", "", "5200", "5200"],
    ["26-001", "", "03-300", "M", "Original estimate", "2026-10-01",
     "2026-10-01", "Budget", "30", "", "5000.00", "", "", "", ""],
    ["26-001", "", "09-290", "S", "Committed cost", "2026-10-15",
     "2026-10-15", "Subcontract", "", "", "9000.00", "PRETEND", "", "", ""],
    ["26-001", "", "", "", "Scheduled value", "2026-10-01", "2026-10-01",
     "Contract", "", "", "50000.00", "", "", "", ""]]


class Runner:
    def __init__(self, fail=None, head=HEAD, rows=ROWS):
        self.calls, self.fail, self.head, self.rows = [], fail or {}, head, \
            rows

    def __call__(self, conn, sql, out_path, bits):
        self.calls.append((conn, sql, bits))
        if bits in self.fail:
            return 3, self.fail[bits]
        with open(out_path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, quoting=csv.QUOTE_ALL)
            w.writerow(self.head)
            w.writerows(self.rows)
        self.out_path = out_path
        return 0, ""


class Store:
    def __init__(self):
        self.recs = {}

    def list(self, coll):
        return [dict(r) for r in self.recs.values()]

    def save_record(self, coll, rec):
        rec = dict(rec)
        rec.setdefault("_id", f"c{len(self.recs) + 1}")
        self.recs[rec["_id"]] = rec
        return rec


def test_connection_string_and_select():
    assert sage.connection(DSN, user="jon", password="pw") == \
        f"DSN={DSN};UID=jon;PWD=pw;"
    assert sage.connection(folder=r"C:\TLData\Made Up Co") == \
        "Driver={" + extnames.JOBCOST_DRIVER + "};StandardMode=1;" \
        r"DBQ=C:\TLData\Made Up Co;" \
        "UID=;PWD=;"
    assert sage.connection("x", password="a;b}c").endswith("PWD={a;b}}c};")
    with pytest.raises(LinkError, match="data source"):
        sage.connection()
    with pytest.raises(LinkError):
        sage.connection("bad;DSN=other")
    assert sage.select("26-001") == \
        "SELECT * FROM JCT_CURRENT__TRANSACTION WHERE Job = '26-001'"
    assert sage.select("26-001", "JC Transactions").startswith(
        'SELECT * FROM "JC Transactions" WHERE')
    for bad in ("", "1' OR '1'='1", "a;b"):
        with pytest.raises(LinkError):
            sage.select(bad)
    with pytest.raises(LinkError):
        sage.select("26-001", "T; DROP")


def test_read_tries_the_32_bit_driver_first_and_cleans_up():
    run = Runner()
    head, rows = sage.read_table("26-001", source=DSN,
                                 run=run)
    assert head == HEAD and len(rows) == len(ROWS)
    assert [c[2] for c in run.calls] == [32]
    assert not os.path.exists(run.out_path)       # the temp file is gone
    # no 32-bit data source by that name: the 64-bit one is tried
    run = Runner(fail={32: "ERROR [IM002] [Microsoft][ODBC Driver Manager] "
                       "Data source name not found"})
    sage.read_table("26-001", source=DSN + " 64", run=run)
    assert [c[2] for c in run.calls] == [32, 64]
    # a wrong password isn't retried on the other size
    run = Runner(fail={32: "ERROR [28000] Invalid operator or password",
                       64: "x"})
    with pytest.raises(LinkError, match="user name and password"):
        sage.read_table("26-001", source="T", run=run)
    assert [c[2] for c in run.calls] == [32]


def test_errors_are_said_with_what_to_do():
    nf = "ERROR [IM002] Data source name not found and no default driver"
    run = Runner(fail={32: nf, 64: nf})
    with pytest.raises(LinkError, match="where the job cost program is installed"):
        sage.read_table("26-001", folder=r"C:\TLData", run=run)
    run = Runner(fail={32: "ERROR [42S02] table not found TABLES: "
                       "JCT_CUR_TRANS, JCM_MASTER__JOB"})
    with pytest.raises(LinkError, match="JCT_CUR_TRANS.*Standard desc"):
        sage.read_table("26-001", source="T", run=run)
    assert "restricted mode" in sage.explain(
        "Cannot create type. Only core types are supported in this "
        "language mode.")


def test_off_windows_it_says_so(monkeypatch):
    monkeypatch.setattr(sage, "available", lambda: False)
    with pytest.raises(LinkError, match="works on Windows"):
        sage.read_table("26-001", source="T")
    assert sage.data_sources() == [] or os.name == "nt"


def test_only_costs_come_in_and_repeats_count(tmp_path):
    store = Store()
    res = sage.bring_in(store, HEAD, ROWS)
    # 5 cost rows (one an exact repeat, which is its own cost); the
    # estimate, the committed cost and the scheduled value stay out
    assert res["added"] == 5 and not res["problems"]
    assert "1 Committed cost" in res["notes"][0]
    assert "1 Original estimate" in res["notes"][0]
    assert "1 Scheduled value" in res["notes"][0]
    recs = list(store.recs.values())
    assert round(sum(r["amount"] for r in recs), 2) == round(
        3600 + 4120.5 * 2 + 2500 - 100, 2)
    mix = next(r for r in recs if r["description"].startswith("Ready"))
    assert mix["date"] == "2026-11-05"            # the accounting date
    assert mix["cost_code"] == "03-300" and mix["category"] == "Material"
    assert mix["vendor"] == "MADEUP" and mix["invoice"] == "INV-77"
    assert mix["quantity"] == 24.0 and mix["source"] == sage.NAME
    assert {r["category"] for r in recs} == {"Material", "Labor",
                                             "Subcontractor"}
    again = sage.bring_in(store, HEAD, ROWS)
    assert again["added"] == 0 and again["same"] == 5
    more = sage.bring_in(store, HEAD, ROWS + [
        ["26-001", "", "03-300", "M", "AP cost", "2026-12-09", "2026-12-09",
         "Rebar", "", "", "640.00", "MADEUP", "INV-90", "", ""]])
    assert more["added"] == 1 and more["total"] == 640.0


def test_a_file_import_from_before_is_recognised(tmp_path):
    """The same costs exported from the program to a CSV and imported, then read
    directly: nothing twice."""
    from app.pm import cost_import
    p = tmp_path / "jc.csv"
    with open(p, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([h.replace("_", " ") for h in HEAD])
        w.writerows(r for r in ROWS if sage.is_cost(r[4]))
    store = Store()
    recs, _ = cost_import.read(str(p))
    cost_import.run(store, recs)
    n = len(store.recs)
    res = sage.bring_in(store, HEAD, ROWS)
    assert res["added"] == 5 - n and len(store.recs) == 5


def test_since_and_tables_without_the_needed_columns():
    store = Store()
    res = sage.bring_in(store, HEAD, ROWS, since="2026-12-01")
    assert res["added"] == 2
    assert "3 cost(s) dated before 2026-12-01" in res["notes"][1]
    with pytest.raises(LinkError, match="Transaction Type"):
        sage.bring_in(Store(), ["Job", "Cost Code", "Amount"],
                      [["26-001", "03-300", "5"]])
    with pytest.raises(LinkError, match="Standard descriptions"):
        sage.bring_in(Store(), ["Job", "Phase", "Dollars"], [])


def test_which_types_are_costs():
    for k in ("AP cost", "PR cost", "JC cost", "EQ cost", "IV cost",
              "SM cost", "JTD cost"):
        assert sage.is_cost(k), k
    for k in ("Committed cost", "Original estimate", "Approved est changes",
              "Scheduled value", "Billing", "Aprvd cmmtmnt chgs", ""):
        assert not sage.is_cost(k), k


def test_the_script_keeps_the_password_off_the_command_line():
    assert "QS_ODBC_CONN" in sage.SCRIPT and "PWD" not in sage.SCRIPT
    assert "ExecuteReader" in sage.SCRIPT
    for word in ("INSERT", "UPDATE", "DELETE", "ExecuteNonQuery"):
        assert word not in sage.SCRIPT
    assert sage.powershell(32).endswith(
        os.path.join("SysWOW64", "WindowsPowerShell", "v1.0",
                     "powershell.exe"))
