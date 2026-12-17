"""Show how a hand-takeoff workbook is laid out, without its prices.

    python tools/takeoff_layout.py WORKBOOK.xlsx [--rows 12]

For setting up a new benchmark set (tools/aiken_eval.py): prints each sheet's
name and size, its header row, and the first rows under it, so a scoring map
can be written. Prices never leave the workbook: any column whose header
looks like money (price, cost, amount, total, rate, labor, material,
equipment, subcontract, markup, bid, extension, $) and any cell formatted as
currency is printed as [price]. The workbook is opened read-only and nothing
is written anywhere.
"""
import argparse
import re
import sys

MONEY = re.compile(r"price|cost|amount|total|rate|labou?r|material|equip|"
                   r"subcontract|\bsub\b|markup|bid|extension|\bext\b|\$|"
                   r"dollar|tax|fee|margin|overhead|profit|wage|hour", re.I)
HIDDEN = "[price]"


def is_money_format(cell):
    fmt = str(getattr(cell, "number_format", "") or "")
    return "$" in fmt or "[$" in fmt or "Currency" in fmt or "Accounting" in fmt


def header_row(rows):
    """Index of the first row with at least three text cells, or 0."""
    for i, row in enumerate(rows):
        if sum(1 for c in row if isinstance(c.value, str) and c.value.strip()) >= 3:
            return i
    return 0


def show(v):
    if v is None:
        return ""
    if isinstance(v, float):
        return f"{v:.8g}"
    return str(v).replace("\n", " ").strip()[:60]


def layout(path, nrows=12, out=sys.stdout):
    from openpyxl import load_workbook
    wb = load_workbook(path, read_only=False, data_only=True)
    try:
        out.write(f"Workbook: {path.split('/')[-1].split(chr(92))[-1]}\n")
        out.write(f"Sheets: {', '.join(wb.sheetnames)}\n")
        for ws in wb.worksheets:
            out.write(f"\n=== {ws.title}  ({ws.max_row} rows x {ws.max_column} columns)\n")
            rows = list(ws.iter_rows(min_row=1, max_row=min(ws.max_row, 60)))
            if not rows:
                continue
            h = header_row(rows)
            heads = [show(c.value) for c in rows[h]]
            money = {j for j, t in enumerate(heads) if t and MONEY.search(t)}
            out.write(f"header (row {h + 1}): " + " | ".join(
                f"{chr(65 + j) if j < 26 else j + 1}:{t}{' [price]' if j in money else ''}"
                for j, t in enumerate(heads) if t) + "\n")
            for row in rows[h + 1:h + 1 + nrows]:
                cells = []
                for j, c in enumerate(row):
                    if c.value is None:
                        continue
                    v = HIDDEN if (j in money or is_money_format(c)) else show(c.value)
                    cells.append(f"{chr(65 + j) if j < 26 else j + 1}:{v}")
                if cells:
                    out.write("  " + " | ".join(cells) + "\n")
    finally:
        wb.close()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("workbook")
    ap.add_argument("--rows", type=int, default=12)
    a = ap.parse_args(argv)
    layout(a.workbook, a.rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
