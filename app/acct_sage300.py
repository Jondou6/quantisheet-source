"""Sage 300 CRE (Timberline) job costs, read straight from Sage on this PC.

Windows only, on a PC where Sage 300 CRE is installed: it reads the Job
Cost transactions of one job through Sage's own ODBC driver ("Timberline
Data", which Sage installs for its reports) and brings the cost
transactions into the job's Direct Costs, the same way Import Actual
Costs reads an exported file, with no export step. Estimates, committed
costs and billing in that table stay out (only transaction types with
"cost" in the name and without "commit" come in). It only reads; the
driver is opened for one SELECT and closed. No internet is used.

How it reaches Sage: Sage's driver is 32-bit and QuantiSheet is 64-bit,
so the read runs in Windows' own 32-bit PowerShell (part of Windows;
nothing is installed), which hands the rows back as a CSV file in the
temp folder that is deleted at once. The Sage password, when Sage
security asks for one, goes to that process in its environment, never on
a command line, and is not saved.

Pick a data source Sage's setup made (one named "Timberline ..."), or
type the Sage data folder. The table read is JCT_CURRENT__TRANSACTION
(Sage's standard name for Job Cost > current transactions); if your
data source uses custom table names, set it to "Standard descriptions"
in ODBC Data Sources or type the table's name.

Costs brought in from an exported file earlier are recognised (the same
date, vendor, code, amount, invoice and description), so going from the
file to this link adds nothing twice.

No Qt here. The reading of rows is tested with made-up rows
(tests/test_acct_sage300.py); the PowerShell step has not been run
against a real Sage 300 CRE.
"""
import csv
import os
import re
import subprocess
import tempfile

from .acctlink import LinkError

NAME = "Sage 300 CRE"
TABLE = "JCT_CURRENT__TRANSACTION"
DRIVER = "Timberline Data"
TIMEOUT = 600
S_SOURCE = "sage300_source"        # a data source's name, or ""
S_FOLDER = "sage300_folder"
S_USER = "sage300_user"
S_TABLE = "sage300_table"

SCRIPT = r"""
$ErrorActionPreference = 'Stop'
try {
  Add-Type -AssemblyName System.Data
  $inv = [System.Globalization.CultureInfo]::InvariantCulture
  $c = New-Object System.Data.Odbc.OdbcConnection($env:QS_ODBC_CONN)
  $c.Open()
  try {
    $cmd = $c.CreateCommand()
    $cmd.CommandText = $env:QS_ODBC_SQL
    $cmd.CommandTimeout = 540
    try { $r = $cmd.ExecuteReader() }
    catch {
      $msg = $_.Exception.Message
      try {
        $names = @($c.GetSchema('Tables') | ForEach-Object { $_.TABLE_NAME } |
                   Where-Object { $_ -match 'JC|TRANSACTION' } |
                   Select-Object -First 40)
        if ($names.Count) { $msg += ' TABLES: ' + ($names -join ', ') }
      } catch { }
      throw $msg
    }
    $enc = New-Object System.Text.UTF8Encoding($false)
    $w = New-Object System.IO.StreamWriter($env:QS_ODBC_OUT, $false, $enc)
    try {
      $n = $r.FieldCount
      $cells = New-Object string[] $n
      for ($i = 0; $i -lt $n; $i++) {
        $cells[$i] = '"' + $r.GetName($i).Replace('"', '""') + '"'
      }
      $w.WriteLine($cells -join ',')
      while ($r.Read()) {
        for ($i = 0; $i -lt $n; $i++) {
          $v = $r.GetValue($i)
          if ($v -is [System.DBNull]) { $t = '' }
          elseif ($v -is [datetime]) { $t = $v.ToString('yyyy-MM-dd', $inv) }
          elseif ($v -is [System.IFormattable]) { $t = $v.ToString($null, $inv) }
          else { $t = [string]$v }
          $cells[$i] = '"' + $t.Replace('"', '""') + '"'
        }
        $w.WriteLine($cells -join ',')
      }
    } finally { $w.Close(); $r.Close() }
  } finally { $c.Close() }
} catch {
  [Console]::Error.WriteLine([string]$_)
  exit 3
}
"""


def available():
    return os.name == "nt"


def powershell(bits=32):
    """Windows' own PowerShell, the 32-bit one for Sage's 32-bit driver."""
    root = os.environ.get("SystemRoot") or r"C:\Windows"
    sub = "SysWOW64" if bits == 32 else "System32"
    return os.path.join(root, sub, "WindowsPowerShell", "v1.0",
                        "powershell.exe")


def data_sources():
    """[{"name", "driver", "bits"}] of the PC's ODBC data sources, Sage's
    first. Empty off Windows."""
    try:
        import winreg
    except ImportError:
        return []
    out, seen = [], set()
    spots = [(winreg.HKEY_LOCAL_MACHINE,
              r"SOFTWARE\WOW6432Node\ODBC\ODBC.INI\ODBC Data Sources", 32),
             (winreg.HKEY_CURRENT_USER,
              r"SOFTWARE\ODBC\ODBC.INI\ODBC Data Sources", 0),
             (winreg.HKEY_LOCAL_MACHINE,
              r"SOFTWARE\ODBC\ODBC.INI\ODBC Data Sources", 64)]
    for hive, key, bits in spots:
        try:
            with winreg.OpenKey(hive, key) as k:
                i = 0
                while True:
                    try:
                        name, driver, _t = winreg.EnumValue(k, i)
                    except OSError:
                        break
                    i += 1
                    if (name, bits) not in seen:
                        seen.add((name, bits))
                        out.append({"name": str(name),
                                    "driver": str(driver), "bits": bits})
        except OSError:
            continue
    out.sort(key=lambda s: (not is_sage(s), s["bits"] == 64,
                            s["name"].lower()))
    return out


def is_sage(source):
    t = f"{source.get('name')} {source.get('driver')}".lower()
    return "timberline" in t or "sage 300" in t


def _clean(v, what):
    """A value that goes inside a connection string or the SELECT."""
    v = " ".join(str(v or "").split())
    if re.search(r"[;{}'\"]", v):
        raise LinkError(f"The {what} can't have ; ' \" {{ or }} in it.")
    return v


def connection(source="", folder="", user="", password=""):
    """The ODBC connection string. `source`: a data source's name; else
    `folder`: the Sage data folder, opened with Sage's driver."""
    source, folder = _clean(source, "data source"), str(folder or "").strip()
    if source:
        conn = f"DSN={source};"
    elif folder:
        if re.search(r"[;{}]", folder):
            raise LinkError("The data folder's path can't have ; { or } in "
                            "it.")
        conn = f"Driver={{{DRIVER}}};StandardMode=1;DBQ={folder};"
    else:
        raise LinkError("Pick Sage's data source, or type the Sage data "
                        "folder.")
    pw = str(password or "")
    if re.search(r"[;{}]", pw):
        pw = "{" + pw.replace("}", "}}") + "}"
    return conn + f"UID={_clean(user, 'user name')};PWD={pw};"


def select(job, table=""):
    job = _clean(job, "job number")
    if not job:
        raise LinkError("Type the job's number as Sage shows it.")
    table = (table or TABLE).strip()
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_ ]*", table):
        raise LinkError("The table's name can only have letters, numbers "
                        "and _.")
    if " " in table:
        table = f'"{table}"'
    return f"SELECT * FROM {table} WHERE Job = '{job}'"


def _run(conn, sql, out_path, bits):
    env = dict(os.environ, QS_ODBC_CONN=conn, QS_ODBC_SQL=sql,
               QS_ODBC_OUT=out_path)
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        p = subprocess.run(
            [powershell(bits), "-NoProfile", "-NonInteractive",
             "-ExecutionPolicy", "Bypass", "-Command", "-"],
            input=SCRIPT, capture_output=True, text=True, env=env,
            timeout=TIMEOUT, creationflags=flags)
    except FileNotFoundError:
        return 127, "Windows PowerShell wasn't found on this PC."
    except subprocess.TimeoutExpired:
        return 124, "Sage took longer than ten minutes to answer."
    return p.returncode, (p.stderr or p.stdout or "").strip()


def explain(err):
    """Sage's or Windows' error, with what to do about it."""
    low = err.lower()
    tables = ""
    if " TABLES: " in err:
        err, tables = err.split(" TABLES: ", 1)
    if "im002" in low or "data source name not found" in low or \
            "im003" in low:
        return ("Sage's ODBC driver wasn't found on this PC. This link "
                "works on a PC where Sage 300 CRE is installed. Pick a "
                "data source named Timberline, or type the Sage data "
                "folder.")
    if "28000" in low or "password" in low or "logon" in low or \
            "login" in low or "operator" in low:
        return ("Sage didn't accept the user name and password. Type your "
                f"Sage 300 user name and password. ({err[:200]})")
    if tables:
        return ("Sage couldn't read the job cost table. The tables it has "
                f"that look like it: {tables[:400]}. Type the right one "
                "in Table, or set the data source to Standard "
                f"descriptions. ({err[:200]})")
    if "constrainedlanguage" in low or "language mode" in low:
        return ("This PC only lets PowerShell run in a restricted mode, "
                "which blocks the read. Export the job cost transactions "
                "from Sage and use Import Actual Costs from Accounting "
                "instead.")
    return f"Sage couldn't be read: {err[:400]}"


def read_table(job, source="", folder="", user="", password="", table="",
               bits=None, run=None):
    """(headings, rows) of the job's transactions, straight from Sage.
    `run(conn, sql, out_path, bits)` -> (exit code, error text) is the
    PowerShell step (a test passes its own)."""
    if run is None and not available():
        raise LinkError("Reading Sage 300 CRE directly works on Windows, "
                        "on a PC where Sage 300 CRE is installed. Here, "
                        "export the job cost transactions from Sage and "
                        "use Import Actual Costs from Accounting.")
    conn = connection(source, folder, user, password)
    sql = select(job, table)
    # Sage's own driver is 32-bit; a 64-bit data source is tried as such
    order = [bits] if bits else [32, 64]
    fd, out_path = tempfile.mkstemp(prefix="qs-sage-", suffix=".csv")
    os.close(fd)
    try:
        err = ""
        for b in order:
            code, err = (run or _run)(conn, sql, out_path, b)
            if code == 0:
                break
            low = err.lower()
            if not ("im002" in low or "im003" in low or "im014" in low or
                    "architecture mismatch" in low or
                    "data source name not found" in low):
                break                     # the other size wouldn't help
        else:
            code = code or 1
        if code != 0:
            raise LinkError(explain(err or "no answer"))
        with open(out_path, newline="", encoding="utf-8-sig") as f:
            table_rows = list(csv.reader(f))
    finally:
        try:
            os.remove(out_path)
        except OSError:
            pass
    if not table_rows:
        return [], []
    return table_rows[0], table_rows[1:]


def _norm(h):
    return re.sub(r"[^a-z0-9]+", " ", str(h or "").lower()).strip()


def is_cost(kind):
    """A Job Cost transaction type that is a cost already spent: AP cost,
    PR cost, JC cost, EQ cost... Not committed cost, estimates, billing."""
    k = _norm(kind)
    return "cost" in k and "commit" not in k


def cost_table(head, rows, since=""):
    """(headings, cost rows, notes): only the cost transactions, dated
    `since` or later."""
    low = [_norm(h) for h in head]
    notes = []
    if "amount" not in low or "cost code" not in low:
        raise LinkError(
            "Sage's table came back without the Amount or Cost Code "
            "column (it has: " + ", ".join(str(h) for h in head[:25])
            + "). Set the data source to Standard descriptions in ODBC "
            "Data Sources.")
    if "transaction type" not in low:
        raise LinkError(
            "Sage's table came back without the Transaction Type column, "
            "so costs can't be told from estimates and commitments. "
            "Nothing was brought in. Set the data source to Standard "
            "descriptions in ODBC Data Sources.")
    ti = low.index("transaction type")
    di = next((low.index(n) for n in ("accounting date", "transaction date")
               if n in low), None)
    since = str(since or "").strip()[:10]
    keep, left, early = [], {}, 0
    for r in rows:
        r = list(r) + [""] * (len(head) - len(r))
        kind = r[ti].strip()
        if not is_cost(kind):
            left[kind or "(blank)"] = left.get(kind or "(blank)", 0) + 1
            continue
        if since and di is not None and r[di][:10] and r[di][:10] < since:
            early += 1
            continue
        keep.append(r)
    if left:
        notes.append("Left out, not costs: " + ", ".join(
            f"{n} {k}" for k, n in sorted(left.items())) + ".")
    if early:
        notes.append(f"{early} cost(s) dated before {since} were left "
                     "out.")
    return list(head), keep, notes


def bring_in(store, head, rows, since=""):
    """Add the job's costs from Sage's rows to Direct Costs. Returns
    cost_import.sync()'s counts plus "problems" and "notes"."""
    from .pm import cost_import
    head, rows, notes = cost_table(head, rows, since)
    recs, problems = cost_import.records(head, rows, source=NAME) \
        if rows else ([], [])
    seen = {}
    for rec in recs:                 # two identical costs are two costs
        k = rec["import_key"]
        seen[k] = seen.get(k, 0) + 1
        if seen[k] > 1:
            rec["import_key"] = f"{k}:{seen[k]}"
    out = cost_import.sync(store, recs)
    out["problems"], out["notes"] = problems, notes
    return out
