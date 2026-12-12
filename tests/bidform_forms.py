"""Made-up bid forms and pricing sheets of the kinds Chief's 8-form test
(Dec 8) found missed: forms without ruled row lines (EJCDC-style, with
"$____" blanks and alternates), lump-sum forms with one Cost column,
unit prices with more than 2 decimals, and sheets with subtotal, markup,
contingency and alternate rows. Made-up projects and companies only."""
from decimal import ROUND_HALF_UP, Decimal

import fitz

CENT = Decimal("0.01")


def ext(q, p):
    return (Decimal(str(q)) * Decimal(str(p))).quantize(CENT, ROUND_HALF_UP)


# ---- EJCDC-style: column rules only, "$____" blanks, total line, alternates ---

def ejcdc_items(n=31):
    units = ["LS", "LF", "SY", "EA", "CY", "TON"]
    out = []
    for k in range(1, n + 1):
        desc = f"Made-up work item number {k}"
        if k % 5 == 0:     # a description that wraps to a second line
            desc += " including all fittings, testing and restoration"
        out.append((str(k), desc, units[k % len(units)],
                    1 if k % 6 == 0 else 10 * k + 5,
                    Decimal(str(12 + k)) + Decimal("0.25") * (k % 4)))
    return out


EJCDC_ALTS = [("A1-1", "Alternate 1-1: made-up canopy", "LS", 1,
               Decimal("18500")),
              ("A1-2", "Alternate 1-2: made-up paving upgrade", "SY", 640,
               Decimal("27.5")),
              ("A2-1", "Alternate 2-1: made-up generator", "EA", 1,
               Decimal("42000"))]
X = [54, 96, 300, 342, 402, 482, 562]   # item|desc|unit|qty|unit price|bid price


def _words(p, x, y, text, size=8.5):
    p.insert_text((x, y), text, fontsize=size)


def _wrap(desc, width=34):
    out, cur = [], ""
    for w in desc.split():
        if len(cur) + len(w) + 1 > width and cur:
            out.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    return out + [cur]


def ejcdc_form(path, items=None, alts=EJCDC_ALTS, per_page=18, ruled=False,
               dollars=True):
    """Bid form, EJCDC style: a heading, a column-ruled table (no row
    lines unless ruled) with "$ ________" blanks in the two price columns,
    "TOTAL OF ALL BID PRICES $ ____" under the last item, then a table of
    alternates."""
    items = items or ejcdc_items()
    doc = fitz.open()
    p = doc.new_page(width=612, height=792)
    _words(p, 72, 72, "SECTION 00 41 13 - BID FORM", 12)
    _words(p, 72, 96, "Bidder will complete the Work in accordance with the "
           "Contract Documents for the following prices:", 9)
    pages = [items[i:i + per_page] for i in range(0, len(items), per_page)]
    for n, chunk in enumerate(pages):
        if n:
            p = doc.new_page(width=612, height=792)
            _words(p, 72, 60, "BID FORM (continued)", 11)
        top = 120
        _table_head(p, top)
        y = top + 44
        rows_y = [top, top + 30]
        for no, desc, unit, q, _pr in chunk:
            lines = _wrap(desc)
            _words(p, X[0] + 4, y, no)
            for k, t in enumerate(lines):
                _words(p, X[1] + 4, y + 11 * k, t)
            _words(p, X[2] + 6, y, unit)
            _words(p, X[3] + 4, y, f"{q:,}")
            if dollars:
                _words(p, X[4] + 4, y, "$ __________")
                _words(p, X[5] + 4, y, "$ __________")
            y += 11 * len(lines) + 9
            rows_y.append(y - 11)
        bottom = y - 6
        for x in X:
            p.draw_line((x, top), (x, bottom), width=0.8)
        p.draw_line((X[0], top), (X[-1], top), width=0.8)
        p.draw_line((X[0], top + 30), (X[-1], top + 30), width=0.8)
        p.draw_line((X[0], bottom), (X[-1], bottom), width=0.8)
        if ruled:
            for ry in rows_y[2:-1]:
                p.draw_line((X[0], ry), (X[-1], ry), width=0.5)
    y = bottom + 26
    _words(p, 150, y, "TOTAL OF ALL BID PRICES (Items 1 through "
           f"{len(items)})", 9)
    _words(p, X[5] + 4, y, "$ __________", 9)
    if alts:
        y += 40
        _words(p, 72, y, "ALTERNATES", 11)
        top = y + 12
        _table_head(p, top)
        y = top + 44
        for no, desc, unit, q, _pr in alts:
            _words(p, X[0] + 4, y, no)
            for k, t in enumerate(_wrap(desc)):
                _words(p, X[1] + 4, y + 11 * k, t)
            _words(p, X[2] + 6, y, unit)
            _words(p, X[3] + 4, y, f"{q:,}")
            _words(p, X[4] + 4, y, "$ __________")
            _words(p, X[5] + 4, y, "$ __________")
            y += 11 * len(_wrap(desc)) + 9
        for x in X:
            p.draw_line((x, top), (x, y - 6), width=0.8)
        for yy in (top, top + 30, y - 6):
            p.draw_line((X[0], yy), (X[-1], yy), width=0.8)
    doc.save(str(path))
    return str(path)


def _table_head(p, top):
    for x, h in zip(X, (("Item", "No."), ("Description", ""), ("Unit", ""),
                        ("Estimated", "Quantity"), ("Bid Unit", "Price"),
                        ("Bid Price", ""))):
        _words(p, x + 4, top + 12, h[0], 8)
        if h[1]:
            _words(p, x + 4, top + 23, h[1], 8)


def ejcdc_sheet(path, items=None, alts=EJCDC_ALTS):
    from openpyxl import Workbook
    items = items or ejcdc_items()
    wb = Workbook()
    ws = wb.active
    ws.title = "Bid"
    ws.append(["Made-Up Mill Road Improvements - Bid"])
    ws.append([])
    ws.append(["Item No.", "Description", "Unit", "Est. Quantity",
               "Unit Price", "Bid Price"])
    first = ws.max_row + 1
    for no, desc, unit, q, pr in items:
        r = ws.max_row + 1
        ws.append([no, desc, unit, q, float(pr), f"=D{r}*E{r}"])
    last = ws.max_row
    ws.append(["", "TOTAL OF ALL BID PRICES", None, None, None,
               f"=SUM(F{first}:F{last})"])
    ws.append([])
    ws.append(["", "Alternates"])
    for no, desc, unit, q, pr in alts:
        r = ws.max_row + 1
        ws.append([no, desc, unit, q, float(pr), f"=D{r}*E{r}"])
    wb.save(str(path))
    return str(path)


# ---- lump sum: Item | Description | Unit | Cost, TOTAL BID AMOUNT ------------

LUMP = [("1", "Mobilization, bonds and insurance", "LS", Decimal("48500")),
        ("2", "Made-up headworks screening equipment", "LS",
         Decimal("612000")),
        ("3", "Made-up grit removal system", "LS", Decimal("288750.50")),
        ("4", "Concrete structures", "LS", Decimal("196400")),
        ("5", "Yard piping and valves", "LS", Decimal("87325")),
        ("6", "Electrical and instrumentation", "LS", Decimal("154900")),
        ("7", "Site work and paving", "LS", Decimal("43210.25")),
        ("8", "Demolition", "LS", Decimal("21000")),
        ("9", "Startup, testing and training", "LS", Decimal("12500"))]
LX = [60, 100, 400, 450, 560]          # item | description | unit | cost


def lump_form(path, items=LUMP, scan=False):
    doc = fitz.open()
    p = doc.new_page(width=612, height=792)
    _words(p, 200, 60, "EXHIBIT A - BID SCHEDULE", 12)
    top, rh = 90, 26
    ys = [top, top + 26] + [top + 26 + rh * (k + 1) for k in range(len(items))]
    ys.append(ys[-1] + 28)
    for y in ys:
        p.draw_line((LX[0], y), (LX[-1], y), width=1)
    for x in LX:
        p.draw_line((x, ys[0]), (x, ys[-2]), width=1)
    for x in (LX[0], LX[-2], LX[-1]):            # the total row: label | cost
        p.draw_line((x, ys[-2]), (x, ys[-1]), width=1)
    for x, h in zip(LX, ("Item", "Description", "Unit", "Cost")):
        _words(p, x + 4, top + 16, h, 9)
    for k, (no, desc, unit, _c) in enumerate(items):
        y = ys[k + 1] + 16
        _words(p, LX[0] + 4, y, no, 9)
        _words(p, LX[1] + 4, y, desc, 9)
        _words(p, LX[2] + 12, y, unit, 9)
    _words(p, 250, ys[-2] + 18, "TOTAL BID AMOUNT", 10)
    if scan:
        flat = fitz.open()
        pix = p.get_pixmap(dpi=150)
        q = flat.new_page(width=612, height=792)
        q.insert_image(q.rect, pixmap=pix)
        doc = flat
    doc.save(str(path))
    return str(path)


def lump_sheet(path, items=LUMP, total=True):
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "Exhibit A"
    ws.append(["Made-Up Headworks Improvements"])
    ws.append([])
    ws.append(["Item", "Description", "Unit", "Cost ($)"])
    first = ws.max_row + 1
    for no, desc, unit, c in items:
        ws.append([no, desc, unit, float(c)])
    if total:
        ws.append(["", "TOTAL BID AMOUNT", "", f"=SUM(D{first}:D{ws.max_row})"])
    wb.save(str(path))
    return str(path)


LUMP_TOTAL = sum(c for *_x, c in LUMP)


# ---- subtotal, mobilization %, contingency %, alternate, grand total ---------

DIGITS = ['1" Pump Suction', '2" Tank Fill', '4/2" NPW Piping', '6/4" PW Piping',
          "Relocate Tanks"]


def wwtp_items(numbered=True):
    """27 made-up items whose extended amounts add up to $1,234,567.89.
    numbered=False: no item numbers, and descriptions that start with
    digits (1" Pump Suction) - as Chief's real sheet has."""
    units = ["LS", "LF", "CY", "EA", "SY", "TON"]
    out = []
    for k in range(1, 28):
        q = 1 if k % 7 == 1 else k
        pr = Decimal(str(300 + 37 * k)) + Decimal("0.35") * (k % 3)
        desc = f"Made-up plant work {k}"
        if not numbered and 2 <= k <= 6:
            desc = DIGITS[k - 2]
        out.append((str(k) if numbered else "", desc, units[k % 6], q, pr))
    have = sum(ext(q, p) for *_a, q, p in out)
    no, desc, unit, q, p = out[0]                 # item 1 is 1 LS: absorbs
    out[0] = (no, desc, unit, 1, p + Decimal("1234567.89") - have)
    return out


WWTP = {"subtotal": Decimal("1234567.89"), "mob": Decimal("43209.88"),
        "base": Decimal("1277777.77"), "cont": Decimal("127777.78"),
        "with_cont": Decimal("1405555.55"), "alt": Decimal("36900.00"),
        "grand": Decimal("1442455.55")}
WWTP_ROWS = [("Subtotal", "subtotal"),
             ("Mobilization (3.5% of Subtotal)", "mob"),
             ("Base Bid Total", "base"),
             ("Contingency (10%)", "cont"),
             ("Total Base Bid with Contingency", "with_cont"),
             ("Alternate No. 1 - Made-up odor control", "alt"),
             ("Grand Total (Base Bid with Contingency + Alternate 1)",
              "grand")]


def wwtp_sheet(path, items=None, formulas=True, item_col="Item"):
    """item_col=None: no item column; "Item" holding the descriptions when
    item_col == "desc" (no Description column)."""
    from openpyxl import Workbook
    items = items or wwtp_items()
    wb = Workbook()
    ws = wb.active
    ws.title = "BID Form"
    ws.append(["Made-Up WWTP Improvements - Bid Form"])
    ws.append([])
    ws.append(["Item" if item_col == "Item" else "", "Description"
               if item_col != "desc" else "Item", "Unit", "Quantity",
               "Unit Price", "Total Price"])
    first = ws.max_row + 1
    for no, desc, unit, q, pr in items:
        r = ws.max_row + 1
        ws.append([no if item_col == "Item" else "", desc, unit, q, float(pr),
                   f"=D{r}*E{r}" if formulas else float(ext(q, pr))])
    last = ws.max_row
    rows = {}
    for label, key in WWTP_ROWS:
        r = ws.max_row + 1
        rows[key] = r
        f = {"subtotal": f"=SUM(F{first}:F{last})",
             "mob": f"=ROUND(F{rows.get('subtotal')}*0.035,2)",
             "base": f"=F{rows.get('subtotal')}+F{rows.get('mob')}",
             "cont": f"=ROUND(F{rows.get('base')}*0.1,2)",
             "with_cont": f"=F{rows.get('base')}+F{rows.get('cont')}",
             "alt": 36900,
             "grand": f"=F{rows.get('with_cont')}+F{rows.get('alt')}"}[key]
        ws.append(["", label, None, None, None,
                   f if formulas else float(WWTP[key])])
    wb.save(str(path))
    return str(path)


WX = [40, 80, 330, 370, 420, 495, 575]  # item|desc|unit|qty|unit price|total


def wwtp_form(path, items=None, subtotal_full=True, scan=False,
              placeholders=False):
    """The bid form "printed from Excel": every row ruled; the subtotal row
    ruled like an item row (subtotal_full), the rows under it a label cell
    and an amount cell. placeholders: Excel's "$ -" printed in the empty
    money cells."""
    items = items or wwtp_items()
    doc = fitz.open()
    pages = [items[:20], items[20:]]
    for n, chunk in enumerate(pages):
        p = doc.new_page(width=612, height=792)
        _words(p, 220, 50, "BID FORM" + (" (continued)" if n else ""), 12)
        top, rh = 70, 22
        ys = [top, top + 28] + [top + 28 + rh * (k + 1)
                                for k in range(len(chunk))]
        full = list(ys)
        tail = []
        if n == len(pages) - 1:
            rows = WWTP_ROWS
            if subtotal_full:
                full.append(full[-1] + rh)
                rows = rows[1:]
            y = full[-1]
            for _r in rows:
                tail.append((y, y + rh))
                y += rh
        for y in full:
            p.draw_line((WX[0], y), (WX[-1], y), width=0.8)
        for x in WX:
            p.draw_line((x, full[0]), (x, full[-1]), width=0.8)
        for y0, y1 in tail:
            p.draw_line((WX[0], y1), (WX[-1], y1), width=0.8)
            for x in (WX[0], WX[-2], WX[-1]):
                p.draw_line((x, y0), (x, y1), width=0.8)
        for x, h in zip(WX, ("Item", "Description", "Unit", "Qty",
                             "Unit Price", "Total Price")):
            _words(p, x + 3, top + 17, h, 8)
        for k, (no, desc, unit, q, _pr) in enumerate(chunk):
            y = ys[k + 1] + 14
            _words(p, WX[0] + 3, y, no, 8)
            _words(p, WX[1] + 3, y, desc, 8)
            _words(p, WX[2] + 3, y, unit, 8)
            _words(p, WX[3] + 3, y, f"{q:,}", 8)
            if placeholders:
                _words(p, WX[4] + 3, y, "$", 8)
                _words(p, WX[5] - 14, y, "-", 8)
                _words(p, WX[5] + 3, y, "$", 8)
                _words(p, WX[6] - 14, y, "-", 8)
        if n == len(pages) - 1:
            labels = [label for label, _k in WWTP_ROWS]
            if subtotal_full:
                _words(p, WX[1] + 3, full[-2] + 14, labels[0], 8)
                labels = labels[1:]
            for (y0, _y1), label in zip(tail, labels):
                _words(p, WX[1] + 3, y0 + 14, label, 8)
    if scan:
        flat = fitz.open()
        for pg in doc:
            pix = pg.get_pixmap(dpi=150)
            q = flat.new_page(width=612, height=792)
            q.insert_image(q.rect, pixmap=pix)
        doc = flat
    doc.save(str(path))
    return str(path)


PARAS = ["Bidder accepts all of the terms and conditions of the Instructions "
         "to Bidders, including without limitation those dealing with the",
         "disposition of Bid security. This Bid will remain subject to "
         "acceptance for 60 days after the Bid opening, or for such"]


def _paragraphs(p, y, art, n=3):
    _words(p, 72, y, f"ARTICLE {art} - MADE-UP TERMS", 10)
    y += 18
    for k in range(1, n + 1):
        _words(p, 72, y, f"{art}.0{k}", 9)
        for j, t in enumerate(PARAS):
            _words(p, 100, y + 12 * j, t, 9)
        y += 34
    return y


def ejcdc_real_form(path, items=None, alts=EJCDC_ALTS, first=22):
    """Closer to a real EJCDC C-410 bid form: numbered article paragraphs
    (4.01 ...) above the table, the table running on to the next page
    without its headings, the total line, the alternates, then the next
    article's numbered paragraphs."""
    items = items or ejcdc_items()
    doc = fitz.open()
    p = doc.new_page(width=612, height=792)
    y = _paragraphs(p, 60, 4, 3)
    _words(p, 72, y + 6, "ARTICLE 5 - BASIS OF BID", 10)
    _words(p, 72, y + 22, "5.01 Bidder will complete the Work in accordance "
           "with the Contract Documents for the following prices:", 9)
    top = y + 34
    _table_head(p, top)
    y = top + 44
    chunks = [items[:first], items[first:]]
    for n, chunk in enumerate(chunks):
        if n:
            p = doc.new_page(width=612, height=792)
            top = 50
            y = top + 14
        for no, desc, unit, q, _pr in chunk:
            lines = _wrap(desc)
            _words(p, X[0] + 4, y, no)
            for k, t in enumerate(lines):
                _words(p, X[1] + 4, y + 11 * k, t)
            _words(p, X[2] + 6, y, unit)
            _words(p, X[3] + 4, y, f"{q:,}")
            _words(p, X[4] + 4, y, "$ __________")
            _words(p, X[5] + 4, y, "$ __________")
            y += 11 * len(lines) + 9
        bottom = y - 6
        for x in X:
            p.draw_line((x, top), (x, bottom), width=0.8)
        p.draw_line((X[0], bottom), (X[-1], bottom), width=0.8)
        if not n:
            p.draw_line((X[0], top), (X[-1], top), width=0.8)
            p.draw_line((X[0], top + 30), (X[-1], top + 30), width=0.8)
    y = bottom + 24
    _words(p, 150, y, "Total of All Bid Prices", 9)
    _words(p, X[5] + 4, y, "$ __________", 9)
    y += 30
    _words(p, 72, y, "5.02 Alternates:", 10)
    top = y + 10
    _table_head(p, top)
    y = top + 44
    for no, desc, unit, q, _pr in alts:
        _words(p, X[0] + 4, y, no)
        for k, t in enumerate(_wrap(desc)):
            _words(p, X[1] + 4, y + 11 * k, t)
        _words(p, X[2] + 6, y, unit)
        _words(p, X[3] + 4, y, f"{q:,}")
        _words(p, X[4] + 4, y, "$ __________")
        _words(p, X[5] + 4, y, "$ __________")
        y += 11 * len(_wrap(desc)) + 9
    for x in X:
        p.draw_line((x, top), (x, y - 6), width=0.8)
    for yy in (top, top + 30, y - 6):
        p.draw_line((X[0], yy), (X[-1], yy), width=0.8)
    _paragraphs(p, y + 20, 6, 3)
    doc.save(str(path))
    return str(path)


# ---- Chief's real-file round (Dec 8): lookalikes, made-up data only ---------

def tall_items():
    """20 made-up items: on page one, mostly two-line rows and one of five
    lines; on page two, one-line rows and one of four lines."""
    out = []
    for k in range(1, 21):
        if k == 5:
            desc = ("Made-up packaged pump station with enclosure, outlet "
                    "bend, check valves, plug valve, controls, wiring and "
                    "start-up by the maker")
        elif k == 16:
            desc = ("All other made-up electrical work (excludes the "
                    "generator, its pad and transfer switch, which are by "
                    "the Owner)")
        elif k <= 12 and k % 3:
            desc = f"Made-up site work item {k} including restoration"
        else:
            desc = f"Made-up item {k}"
        out.append((str(k), desc, ["LS", "LF", "EA", "SY"][k % 4],
                    1 if k % 4 == 0 else 7 * k + 3,
                    Decimal(str(100 + 13 * k)) + Decimal("0.37")))
    return out


TX = [121, 162, 319, 364, 423, 472, 549]


def tall_form(path, items=None):
    """Every row ruled, the headings row as tall as a two-line row (the
    median on page one), a five-line row on page one and a four-line row
    among one-line rows on page two (taller than 3.2x them); "Total
    $ ____" under the table, outside its rules."""
    items = items or tall_items()
    doc = fitz.open()
    for n, chunk in enumerate([items[:12], items[12:]]):
        p = doc.new_page(width=612, height=792)
        top = 90
        ys = [top]
        if not n:
            for x, h in zip(TX, (("Item", "No."), ("Description", ""),
                                 ("Unit", ""), ("Estimated", "Quantity"),
                                 ("Bid Unit", "Price"), ("Bid Amount", ""))):
                _words(p, x + 4, top + 10, h[0], 8)
                if h[1]:
                    _words(p, x + 4, top + 21, h[1], 8)
            ys.append(top + 25)
        for no, desc, unit, q, _pr in chunk:
            lines = _wrap(desc, 30)
            y = ys[-1] + 10
            _words(p, TX[0] + 4, y, no, 8)
            for k, t in enumerate(lines):
                _words(p, TX[1] + 4, y + 12 * k, t, 8)
            _words(p, TX[2] + 4, y, unit, 8)
            _words(p, TX[3] + 4, y, f"{q:,}", 8)
            _words(p, TX[4] + 4, y, "$", 8)
            _words(p, TX[5] + 4, y, "$", 8)
            ys.append(ys[-1] + 12.5 * len(lines) + 0.5)
        for y in ys:
            p.draw_line((TX[0], y), (TX[-1], y), width=0.7)
        for x in TX:
            p.draw_line((x, ys[0]), (x, ys[-1]), width=0.7)
        if n:
            _words(p, 420, ys[-1] + 16, "Total", 9)
            _words(p, 470, ys[-1] + 16, "$ ______________", 9)
            _words(p, 72, ys[-1] + 60, "B. Bidder acknowledges that the "
                   "made-up quantities are estimates only.", 9)
    doc.save(str(path))
    return str(path)


ALT_ITEMS = [("A1-1", "Made-up steel casing bore", "LF", 30, Decimal("611.25")),
             ("A1-2", "Made-up carrier pipe threaded through the casing", "LF",
              30, Decimal("288.40")),
             ("A2-1", "Made-up flowable fill for the open cut from the top of "
              "pipe to the stone base", "LF", 30, Decimal("97.15"))]


def _alt_head(p, y, title):
    """An alternates table's headings with no Item column heading: a
    title over the description, "Units / Quantity / Unit Price / Total
    Price" on staggered lines."""
    _words(p, 72, y, title, 9)
    _words(p, 72, y + 14, "Add made-up work for the road crossing", 9)
    _words(p, 340, y + 7, "Units", 9)
    _words(p, 390, y + 7, "Quantity", 9)
    _words(p, 450, y, "Unit", 9)
    _words(p, 450, y + 14, "Price", 9)
    _words(p, 515, y, "Total", 9)
    _words(p, 515, y + 14, "Price", 9)


def _alt_row(p, y, no, desc, unit, q):
    """The item number centred on the row: a two-line description wraps
    above and below it."""
    lines = _wrap(desc, 40)
    if len(lines) > 1:
        _words(p, 100, y - 6, lines[0], 9)
        _words(p, 100, y + 7, " ".join(lines[1:]), 9)
    else:
        _words(p, 100, y, lines[0], 9)
    _words(p, 72, y, no, 9)
    _words(p, 345, y, unit, 9)
    _words(p, 400, y, f"{q:,}", 9)
    _words(p, 450, y, "$", 9)
    _words(p, 515, y, "$", 9)


def alt_tables_form(path, items=None, alts=ALT_ITEMS):
    """Like a real EJCDC addendum: the items on two pages (column-ruled, then a
    "Total $ ____" line), then "Alternate Bid Item 1" whose first row sits
    at the foot of the page and whose second row and "Total of Alternate
    Bid Item 1: $____" are on the next page, then "Alternate Bid Item 2"
    and its total."""
    items = items or ejcdc_items(30)
    doc = fitz.open()
    p = doc.new_page(width=612, height=792)
    _words(p, 72, 60, "3.02 Unit Price Bids", 10)
    top = 80
    _table_head(p, top)
    y = top + 44
    chunks = [items[:22], items[22:]]
    for n, chunk in enumerate(chunks):
        if n:
            p = doc.new_page(width=612, height=792)
            top = 50
            y = top + 14
        for no, desc, unit, q, _pr in chunk:
            lines = _wrap(desc)
            _words(p, X[0] + 4, y, no)
            for k, t in enumerate(lines):
                _words(p, X[1] + 4, y + 11 * k, t)
            _words(p, X[2] + 6, y, unit)
            _words(p, X[3] + 4, y, f"{q:,}")
            _words(p, X[4] + 4, y, "$")
            _words(p, X[5] + 4, y, "$")
            y += 11 * len(lines) + 9
        bottom = y - 6
        for x in X:
            p.draw_line((x, top), (x, bottom), width=0.8)
        p.draw_line((X[0], bottom), (X[-1], bottom), width=0.8)
        if not n:
            p.draw_line((X[0], top), (X[-1], top), width=0.8)
            p.draw_line((X[0], top + 30), (X[-1], top + 30), width=0.8)
    y = bottom + 22
    _words(p, 430, y, "Total", 9)
    _words(p, 470, y, "$ ______________", 9)
    _words(p, 72, y + 30, "_" * 50 + " DOLLARS ________ CENTS", 9)
    y = max(y + 70, 560)
    _alt_head(p, y, "Alternate Bid Item 1:")
    _alt_row(p, 640, *alts[0][:3], alts[0][3])
    p = doc.new_page(width=612, height=792)
    _alt_row(p, 90, *alts[1][:3], alts[1][3])
    _words(p, 72, 140, "Total of Alternate Bid Item 1:", 9)
    _words(p, 450, 140, "$___________________", 9)
    _alt_head(p, 200, "Alternate Bid Item 2:")
    _alt_row(p, 250, *alts[2][:3], alts[2][3])
    _words(p, 72, 300, "Total of Alternate Bid Item 2:", 9)
    _words(p, 450, 300, "$___________________", 9)
    _words(p, 72, 350, "B. Bidder acknowledges that:", 9)
    _words(p, 90, 366, "1. each Bid Unit Price includes an amount considered "
           "by Bidder to be adequate", 9)
    doc.save(str(path))
    return str(path)


def alt_sheet(path, items=None, alts=ALT_ITEMS, inline=False):
    """The made-up pricing: alternates listed with the items under one
    total of everything (inline), or under a "Total Base Bid" row."""
    from openpyxl import Workbook
    items = items or ejcdc_items(30)
    wb = Workbook()
    ws = wb.active
    ws.append(["Made-Up Road Crossing - Bid"])
    ws.append([])
    ws.append(["Item No.", "Description", "Unit", "Est. Quantity",
               "Unit Price", "Bid Amount"])
    first = ws.max_row + 1
    rows = items + (list(alts) if inline else [])
    for no, desc, unit, q, pr in rows:
        r = ws.max_row + 1
        ws.append([no, desc, unit, q, float(pr), f"=D{r}*E{r}"])
    last = ws.max_row
    ws.append(["", "Total Bid Amount" if inline else "Total Base Bid", None,
               None, None, f"=SUM(F{first}:F{last})"])
    if not inline:
        for no, desc, unit, q, pr in alts:
            r = ws.max_row + 1
            ws.append([no, desc, unit, q, float(pr), f"=D{r}*E{r}"])
    wb.save(str(path))
    return str(path)


BOX_ROWS = [("Base Bid Subtotal", None), ("Mobilization (3.5%)", "pct"),
            ("Base Bid Total", "sum"), ("Contingency (10%)", "pct"),
            (None, None), ("Base Bid Total Including Contingency", "sum"),
            ("Made-up Duct Bank (Bid Alternate)", "alt"),
            ("Total Including Bid Alternate", "sum")]


def boxes_form(path, items=None):
    """WWTP-like, printed from Excel: a ruled item table (no item numbers,
    descriptions starting with digits), then the rows under it as labels
    at the left and "$" boxes at the right only - no rule across the page
    - an alternate row with its quantity and unit, the grand total."""
    items = items or wwtp_items(numbered=False)
    xs = [90, 280, 330, 370, 430, 520]
    doc = fitz.open()
    p = doc.new_page(width=612, height=792)
    _words(p, 200, 50, "MADE-UP TREATMENT PLANT BID FORM", 11)
    top, rh = 80, 12.25
    ys = [top, top + 12] + [top + 12 + rh * (k + 1) for k in range(len(items))]
    for y in ys:
        p.draw_line((xs[0], y), (xs[-1], y), width=0.7)
    for x in xs:
        p.draw_line((x, ys[0]), (x, ys[-1]), width=0.7)
    for x, h in zip(xs, ("Item", "Quantity", "Units", "Unit Price", "Total")):
        _words(p, x + 4, top + 9, h, 8)
    for k, (_no, desc, unit, q, _pr) in enumerate(items):
        y = ys[k + 1] + 9.5
        _words(p, xs[0] + 3, y, desc, 8)
        _words(p, xs[1] + 12, y, f"{q:,}", 8)
        _words(p, xs[2] + 8, y, unit.lower(), 8)
        _words(p, xs[3] + 3, y, "$", 8)
        _words(p, xs[4] + 3, y, "$", 8)
    y = ys[-1] + 20
    for label, _k in BOX_ROWS:
        if label and "Alternate)" in label:
            y += 14
            p.draw_rect(fitz.Rect(xs[0], y - 10, xs[-1], y + 3), width=0.7)
            _words(p, xs[0] + 3, y, label, 8)
            _words(p, xs[1] + 12, y, "1", 8)
            _words(p, xs[2] + 8, y, "ls", 8)
            _words(p, xs[4] + 3, y, "$", 8)
            y += 24
            continue
        if label and label.startswith("Total Including"):
            p.draw_rect(fitz.Rect(xs[0], y - 10, xs[-1], y + 3), width=0.7)
            _words(p, 150, y, label, 8)
            _words(p, xs[4] + 3, y, "$", 8)
            y += 13
            continue
        p.draw_rect(fitz.Rect(xs[4] - 2, y - 10, xs[-1], y + 3), width=0.7)
        if label:
            _words(p, 300 - len(label) * 4, y, label, 8)
            _words(p, xs[4] + 3, y, "$", 8)
        y += 13
    _words(p, xs[0], y + 30, "Note: this made-up form contains formulas.", 8)
    doc.save(str(path))
    return str(path)


def boxes_amounts(items=None):
    items = items or wwtp_items(numbered=False)
    sub = sum(ext(q, pr) for *_a, q, pr in items)
    mob = (sub * Decimal("0.035")).quantize(CENT, ROUND_HALF_UP)
    base = sub + mob
    cont = (base * Decimal("0.1")).quantize(CENT, ROUND_HALF_UP)
    alt = Decimal("31750.00")
    return {"Base Bid Subtotal": sub, "Mobilization (3.5%)": mob,
            "Base Bid Total": base, "Contingency (10%)": cont,
            "Base Bid Total Including Contingency": base + cont,
            "Made-up Duct Bank (Bid Alternate)": alt,
            "Total Including Bid Alternate": base + cont + alt}


def boxes_sheet(path, items=None):
    """The made-up priced workbook for boxes_form: items, then the rows
    under them (the alternate row carries its quantity and unit)."""
    from openpyxl import Workbook
    items = items or wwtp_items(numbered=False)
    amt = boxes_amounts(items)
    wb = Workbook()
    ws = wb.active
    ws.append(["Made-Up Treatment Plant"])
    ws.append(["Item", "Quantity", "Units", "Unit Price", "Total"])
    for _no, desc, unit, q, pr in items:
        ws.append([desc, q, unit.lower(), float(pr), float(ext(q, pr))])
    ws.append([])
    for label, _k in BOX_ROWS:
        if label is None:
            ws.append([])
        elif "Alternate)" in label:
            ws.append([label, 1, "ls", None, float(amt[label])])
        else:
            ws.append([label, None, None, None, float(amt[label])])
    wb.save(str(path))
    return str(path)


def cost_total_sheet(path, items=LUMP):
    """A Cost-only sheet whose "Total Bid Amount" sits in the No. column,
    under the items, with the qty column blank."""
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.append(["Bid Summary"])
    ws.append([])
    ws.append(["No.", "Description", "Qty.", "Unit", "Cost ($)"])
    for no, desc, unit, c in items:
        ws.append([no, desc, 1, unit, float(c)])
    # the amount Excel saved with the formula
    ws.append(["Total Bid Amount", None, None, None,
               float(sum(c for *_x, c in items))])
    wb.save(str(path))
    return str(path)
