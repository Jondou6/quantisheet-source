"""Made-up sub quotes with the layouts real ones use (Dec 21).

Chief ran 1.1.65's leveling on a real bid package and no quote gave a
priced line. The real files are other companies' bids, so they stay out
of the repo; these invented ones copy their *patterns* only: table cells
the PDF stores as separate pieces, lump sums written out, the total
wordings, letterheads under "Valid until:", alternates, catalog lines in
the exclusions, drawings and spec sheets dropped in the same folder.
Every name, address and price here is made up.
"""
import fitz


def cells(path, rows, size=(612, 792)):
    """A page of text pieces: rows of [(x, text), ...] or a plain string
    for a whole line. Each piece is written separately, the way table
    cells often are, so a PDF reader sees them as separate lines."""
    d = fitz.open()
    pg = d.new_page(width=size[0], height=size[1])
    y = 50
    for r in rows:
        if r is None:                     # next page
            pg = d.new_page(width=size[0], height=size[1])
            y = 50
            continue
        if isinstance(r, str):
            r = [(50, r)]
        for x, t in r:
            pg.insert_text((x, y), t, fontsize=9)
        y += 14
    d.save(str(path))
    d.close()
    return str(path)


def split_table(path):
    """Table rows whose cells are separate pieces; one description wraps
    onto the line above its numbers."""
    return cells(path, [
        "Valid until: 01/30/2027",
        "Item",
        "NORTHFIELD CONCRETE WORKS, INC.",
        "412 Quarry Road, Millbrook, PA 17000",
        "Phone: (555) 010-2233",
        "To: Harbor Point Builders LLC",
        "Project: Elm Street Fire Station",
        [(50, "Description"), (300, "Qty"), (350, "Unit"), (400, "Unit Price"),
         (500, "Amount")],
        [(50, "Spread footings"), (300, "120"), (350, "CY"), (400, "$310.00"),
         (500, "$37,200.00")],
        [(50, "Slab on grade, 5 in."), (300, "8,000"), (350, "SF"),
         (400, "$6.50"), (500, "$52,000.00")],
        [(50, "Foundation walls and pilasters,")],
        [(50, "formed both sides"), (300, "85"), (350, "CY"), (400, "$520.00"),
         (500, "$44,200.00")],
        [(50, "Pump truck"), (300, "1"), (350, "LS"), (400, "$4,800.00"),
         (500, "$4,800.00")],
        [(50, "Total base bid amount:"), (500, "$138,200.00")],
        "Exclusions:",
        "- Winter protection",
        "- Testing and inspections",
        "Continued on Next Page **",
    ])


def lump_letter(path):
    """A letter with one lump sum and no line items."""
    return cells(path, [
        "Ridgeline Mechanical Contractors",
        "88 Foundry Lane, Westbury, OH 44000",
        "December 14, 2026",
        "Harbor Point Builders LLC",
        "Attn: Estimating",
        "Re: Elm Street Fire Station - HVAC",
        "We propose to furnish and install the HVAC work per plans and",
        "specifications for the TOTAL SUM OF Two Hundred Twelve Thousand",
        "Dollars ($212,000.00).",
        "*Add $6,400.00 for a second ERV in the apparatus bay.",
        "Excludes: temporary heat, controls wiring by others.",
        "Respectfully,",
        "Dana Ortiz, Ridgeline Mechanical Contractors",
    ])


def bid_total(path):
    return cells(path, [
        "Customer",
        "Harbor Point Builders LLC",
        "Bluewater Plumbing Co.",
        "BID TOTAL: $96,450.00",
        "ADD ALTERNATE #1 - Tankless water heaters $3,900.00",
        "Exclusions:",
        "- Fixtures by owner",
        "- MODEL WH-55E 50 GAL ELECTRIC HEATER 4500W 240V  $1,180.00",
        "- Kohler K-3999-0 Toilet, Elongated, 1.28 GPF",
    ])


def base_bid_paren(path):
    return cells(path, [
        "Contact: Lee Park",
        "Summit Steel Erectors Ltd.",
        "We hereby submit a base bid of $ (184,700.00) for the structural",
        "steel package.",
        "ALTERNATE ADD 2: Galvanized lintels $2,250.00",
    ])


def price_dots(path):
    return cells(path, [
        "Client: Harbor Point Builders LLC",
        "Phone: 555-010-7788",
        "Keystone Drywall Corp",
        "Scope: metal studs, gypsum board, tape and finish",
        "PRICE..........................$143,980.00",
        "Item A1  Level 5 finish at lobby  $4,100.00",
    ])


def no_dollar(path):
    return cells(path, [
        "Sub Total",
        "Granite State Roofing LLC",
        "TOTAL BID PRICE 77,315.00",
        "Deduct Alternate 1: omit walkway pads ($1,200.00)",
    ])


def project_total(path):
    return cells(path, [
        "Proposal",
        "Brightline Electric, Inc.",
        "Service and distribution  $61,000.00",
        "Lighting and devices  $83,500.00",
        "Fire alarm  $22,000.00",
        "Project Total  $166,500.00",
    ])


def split_label(path):
    """The label and the amount on separate lines; "$" on its own line."""
    return cells(path, [
        "Valid until: 02/15/2027",
        "Cardinal Glass & Glazing Company",
        "Storefront and windows per drawings",
        "Total Price",
        "$",
        "58,240.00",
    ])


def two_totals(path):
    """Two different amounts both called the total: a doubtful total."""
    return cells(path, [
        "Pinecrest Painting LLC",
        "Interior painting  Total: $41,200.00",
        "Exterior painting  Total: $18,900.00",
    ])


def drawing(path):
    """A shop drawing: big sheet, title block, no price."""
    return cells(path, [
        "SHEET A-201", "SCALE: 1/4\" = 1'-0\"", "DRAWN BY: JK",
        "REV 2", "STOREFRONT ELEVATIONS", "DWG NO. SF-3"],
        size=(2592, 1728))


def spec_sheet(path):
    return cells(path, [
        "PRODUCT DATA SHEET",
        "Series 450 Thermal Storefront",
        "Technical Data",
        "Air infiltration: ASTM E283",
        "Water resistance: ASTM E331",
        "Finish: Class I anodized, AAMA 611",
    ])


def surcharge(path):
    return cells(path, [
        "Northfield Concrete Works, Inc.",
        "NOTICE OF FUEL SURCHARGE",
        "Effective January 1, 2027 a fuel surcharge of $12.00 per load",
        "will apply to all ready-mix deliveries.",
    ])


ALL = {"split_table": split_table, "lump_letter": lump_letter,
       "bid_total": bid_total, "base_bid_paren": base_bid_paren,
       "price_dots": price_dots, "no_dollar": no_dollar,
       "project_total": project_total, "split_label": split_label,
       "two_totals": two_totals, "drawing": drawing,
       "spec_sheet": spec_sheet, "surcharge": surcharge}
