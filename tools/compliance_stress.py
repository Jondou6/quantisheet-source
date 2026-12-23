"""Chief's stress pack for Batch Compliance & Redaction (Dec 22 test spec,
approved by Jon), and the measurements against its pass marks.

    python tools/compliance_stress.py [OUT_DIR] [--json] [--no-scans]

Makes a pack of made-up PDFs (no real person's data: names from a fixed
list, SSNs and account numbers drawn at random, phone numbers in the
555-01xx range kept for fiction, e-mail at example.com) shaped like the
files the tool is for:

    certified payroll (WH-347 layout, many columns) and a direct-deposit
    roster; W-9s with the number written one digit per box; a certificate
    of insurance; a lien waiver; an ACH authorization with a check's MICR
    line; a two-column letter; a court filing; a patient summary; a file
    with hidden layers, an earlier revision kept inside it, attachments,
    notes, form fields, bookmarks, properties and XMP; and scanned copies
    (rotated and skewed pictures, read with OCR).

Every identifier planted is recorded, and so is every number that must
stay (CSI spec sections, dates that aren't birth dates, PO, job, invoice,
check and policy numbers, hours, rates, amounts). The batch runs with the
matching preset, then each output is read by tools that share no code
with the engine: pdftotext (Poppler), pypdf, pdfminer.six, PDFium and a raw
byte scan that inflates every stream itself; scanned outputs are also read
back with OCR (tesseract) to see whether the pixels still show anything.

Pass marks (chief): 0% missed structured identifiers; 0% leaks in text,
metadata, XMP, annotations or earlier revisions; under 2% false positives
on numbers that aren't personal. These are results on made-up files only.
"""
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import pymupdf as fitz  # noqa: E402

from app import compliance_batch as cb  # noqa: E402
from compliance_accuracy import raw_text, _flat  # noqa: E402

RNG = random.Random(20261222)

FIRST = ["Avery", "Jordan", "Casey", "Riley", "Morgan", "Quinn", "Rowan",
         "Emerson", "Harper", "Skyler", "Dakota", "Reese", "Finley", "Blair",
         "Sawyer", "Teagan", "Marlowe", "Ellis", "Hollis", "Lennox"]
LAST = ["Brookfield", "Castellano", "Dunmore", "Everhart", "Fairweather",
        "Galloway", "Hargrove", "Ingleby", "Jessup", "Kingsley", "Lockhart",
        "Merriweather", "Northcott", "Oakhurst", "Pemberton", "Quillfeather",
        "Ravenscroft", "Stonebridge", "Thistlewood", "Underhill"]
STREETS = ["Elm Street", "Maple Avenue", "Cedar Lane", "Birch Road",
           "Willow Drive", "Juniper Court", "Aspen Way", "Hawthorn Boulevard",
           "Sycamore Place", "Magnolia Terrace"]
CITIES = [("Springfield", "IL"), ("Riverton", "WY"), ("Fairview", "TN"),
          ("Georgetown", "TX"), ("Salem", "OR"), ("Madison", "WI"),
          ("Clinton", "IA"), ("Franklin", "PA"), ("Greenville", "SC"),
          ("Arlington", "VA")]
CSI = ["07 54 00", "03 30 00", "09 30 00", "26 05 19", "07 21 00", "08 71 00",
       "23 05 93", "31 23 16", "05 12 00", "09 91 23", "22 11 16"]
CLASSES = ["Carpenter", "Electrician", "Laborer", "Ironworker", "Plumber",
           "Operator", "Mason", "Painter", "Roofer", "Sheet Metal"]


# ---- made-up identifiers ------------------------------------------------------

def ssn():
    while True:
        a = RNG.randint(100, 665)
        if a != 666:
            return f"{a:03d}-{RNG.randint(10, 99):02d}-{RNG.randint(1000, 9999):04d}"


def ein():
    return f"{RNG.choice([12, 23, 35, 46, 52, 61, 74, 81, 93]):02d}-" \
           f"{RNG.randint(1000000, 9999999)}"


def routing():
    while True:
        d = [RNG.choice([0, 1, 2]), RNG.randint(0, 9)] + \
            [RNG.randint(0, 9) for _ in range(6)]
        if not (0 <= d[0] * 10 + d[1] <= 12 or 21 <= d[0] * 10 + d[1] <= 32):
            continue
        s = sum(x * w for x, w in zip(d, (3, 7, 1, 3, 7, 1, 3, 7)))
        d.append((10 - s % 10) % 10)
        return "".join(map(str, d))


def account():
    return str(RNG.randint(10 ** 7, 10 ** 12 - 1))


def card():
    d = [4] + [RNG.randint(0, 9) for _ in range(14)]
    total = 0
    for i, n in enumerate(reversed(d)):
        if i % 2 == 0:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    d.append((10 - total % 10) % 10)
    s = "".join(map(str, d))
    return " ".join(s[i:i + 4] for i in range(0, 16, 4))


def dob(style=0):
    y, m, dd = RNG.randint(1955, 2004), RNG.randint(1, 12), RNG.randint(1, 28)
    months = ["January", "February", "March", "April", "May", "June", "July",
              "August", "September", "October", "November", "December"]
    return [f"{m:02d}/{dd:02d}/{y}", f"{y}-{m:02d}-{dd:02d}",
            f"{months[m - 1]} {dd}, {y}", f"{m}-{dd}-{y}"][style % 4]


def phone(style=0):
    a, n = RNG.choice([212, 312, 415, 512, 615, 702, 804, 919]), \
        RNG.randint(100, 199)
    return [f"({a}) 555-0{n % 100:02d}{RNG.randint(0, 9)}"[:14],
            f"{a}-555-01{RNG.randint(10, 99)}",
            f"{a}.555.01{RNG.randint(10, 99)}"][style % 3]


def name():
    return f"{RNG.choice(FIRST)} {RNG.choice(LAST)}"


def email(nm):
    return nm.lower().replace(" ", ".") + "@example.com"


def street():
    return f"{RNG.randint(100, 9899)} {RNG.choice(STREETS)}"


def cityline():
    c, s = RNG.choice(CITIES)
    return f"{c}, {s} {RNG.randint(10000, 99899):05d}"


def dl():
    return f"{RNG.choice('ABDFGHKMNRSTW')}{RNG.randint(100, 999)}-" \
           f"{RNG.randint(1000, 9999)}-{RNG.randint(1000, 9999)}"


def po():
    return RNG.choice([f"PO {RNG.randint(4500000000, 4599999999)}",
                       f"PO-2024-{RNG.randint(100, 999):05d}",
                       f"P.O. 24-{RNG.randint(1000, 9999)}",
                       f"PO# {RNG.randint(100000000, 999999999)}"])


def money():
    return f"${RNG.randint(100, 99999):,}.{RNG.randint(0, 99):02d}"


# ---- a document being made ------------------------------------------------------

class Doc:
    """A PDF being built, with what was planted on it: `pii` [(category,
    text)] and `keep` [(category, text)]."""

    def __init__(self, title, landscape=False):
        self.d = fitz.open()
        self.title = title
        self.pii, self.keep, self.names = [], [], []
        self.w, self.h = (792, 612) if landscape else (612, 792)
        self.p = None
        self.new_page()

    def new_page(self):
        self.p = self.d.new_page(width=self.w, height=self.h)
        return self.p

    def text(self, x, y, s, size=9, font="helv", **kw):
        self.p.insert_text((x, y), s, fontsize=size, fontname=font, **kw)

    def secret(self, cat, s):
        self.pii.append((cat, s))
        return s

    def kept(self, cat, s):
        self.keep.append((cat, s))
        return s

    def person(self):
        n = name()
        self.names.append(n)
        return n

    def save(self, path, **kw):
        self.path = path
        self.d.save(path, **kw)
        self.d.close()


def boxes_of_digits(doc, x, y, digits_text, box=14):
    """Write a number one digit per box (a W-9's TIN boxes)."""
    p = doc.p
    for c in digits_text:
        if c == "-":
            p.insert_text((x + 3, y), "-", fontsize=10)
            x += 10
            continue
        p.draw_rect(fitz.Rect(x, y - 11, x + box, y + 3), color=(0, 0, 0),
                    width=0.5)
        p.insert_text((x + 4, y), c, fontsize=10)
        x += box


# ---- the documents --------------------------------------------------------------

def wh347(path, bare=False):
    """Certified payroll, WH-347 layout: name over the identifying number
    in column 1, then classification, a day-by-day grid, hours, rate,
    gross, deductions, net."""
    D = Doc("payroll", landscape=True)
    t = D.text
    t(36, 30, "U.S. Department of Labor - PAYROLL (For Contractor's Optional Use)", 10)
    contractor = "Northfield Builders LLC"
    t(36, 46, f"NAME OF CONTRACTOR: {contractor}    ADDRESS: 4100 Industrial Parkway, Riverton, WY 82501")
    t(36, 58, f"PAYROLL NO. {RNG.randint(1, 52)}    FOR WEEK ENDING "
      + D.kept("week-ending date", f"{RNG.randint(1, 12):02d}/{RNG.randint(1, 28):02d}/2024"))
    t(36, 70, "PROJECT AND LOCATION: Riverbend Library Addition, Spec Section "
      + D.kept("CSI section", RNG.choice(CSI)) + "   PROJECT OR CONTRACT NO. "
      + D.kept("contract number", f"DACA-24-C-{RNG.randint(1000, 9999)}"))
    cols = [(36, 150, "(1) NAME AND INDIVIDUAL\nIDENTIFYING NUMBER (e.g.\nSOCIAL SECURITY NUMBER)\nOF WORKER"),
            (190, 40, "(2) NO. OF\nEXEMP-\nTIONS"), (232, 70, "(3) WORK\nCLASSIFI-\nCATION"),
            (304, 24, "(4)\nOT/\nST"), (330, 168, "(5) DAY AND DATE\nHOURS WORKED EACH DAY"),
            (500, 40, "(6)\nTOTAL\nHOURS"), (542, 44, "(7)\nRATE\nOF PAY"),
            (588, 58, "(8) GROSS\nAMOUNT\nEARNED"), (648, 60, "(9)\nDEDUCTIONS\nFICA / W/H"),
            (710, 50, "(10) NET\nWAGES PAID\nFOR WEEK")]
    y0 = 84
    for x, w, label in cols:
        for i, ln in enumerate(label.split("\n")):
            t(x + 2, y0 + 9 + i * 8, ln, 6.5)
        D.p.draw_rect(fitz.Rect(x, y0, x + w, 580), color=(0, 0, 0), width=0.4)
    days = [f"{RNG.randint(1, 12)}/{d}" for d in range(3, 10)]
    for i, dd in enumerate(days):
        t(332 + i * 24, y0 + 32, D.kept("day and date", dd), 6.5)
    y = y0 + 48
    for row in range(8):
        n = D.person()
        num = ssn()
        if bare:
            num = num.replace("-", "")
        t(38, y, n, 7.5)
        t(38, y + 10, D.secret("SSN", num), 7.5)
        t(200, y, str(RNG.randint(0, 4)), 7.5)
        t(234, y, RNG.choice(CLASSES), 7.5)
        t(306, y, "ST", 7)
        hours = [RNG.choice([0, 8, 8, 8, 10, 6]) for _ in range(7)]
        for i, hh in enumerate(hours):
            t(334 + i * 24, y, f"{hh}.0", 7.5)
        total = sum(hours)
        rate = round(RNG.uniform(28, 68), 2)
        gross = total * rate
        fica = gross * 0.0765
        t(502, y, D.kept("total hours", f"{total}.0"), 7.5)
        t(544, y, D.kept("rate of pay", f"{rate:.2f}"), 7.5)
        t(590, y, D.kept("gross amount", f"{gross:,.2f}"), 7.5)
        t(650, y, D.kept("deduction", f"{fica:,.2f}"), 7.5)
        t(712, y, D.kept("net wages", f"{gross - fica:,.2f}"), 7.5)
        D.p.draw_line((36, y + 16), (760, y + 16), color=(0.6, 0.6, 0.6), width=0.3)
        y += 30
    # page 2: the statement of compliance
    D.new_page()
    officer = D.person()
    t(36, 50, "STATEMENT OF COMPLIANCE", 11)
    t(36, 72, f"Date: {D.kept('statement date', '06/14/2024')}")
    t(36, 88, f"I, {officer}, Payroll Manager, do hereby state that I pay or supervise "
      f"the payment of the persons employed by {contractor}")
    t(36, 100, "on the Riverbend Library Addition; that during the payroll period "
      "commencing on the 3rd day of June, 2024, all persons employed were paid.")
    t(36, 124, "Contact phone: " + D.secret("phone", phone(1)) + "   e-mail: "
      + D.secret("email", email(officer)))
    t(36, 140, "Fringe benefits paid to approved plans, funds or programs per "
      "Section 4(c). Invoice " + D.kept("invoice number", f"INV-{RNG.randint(10000, 99999)}"))
    D.save(path)
    return D


def roster(path):
    """A direct-deposit roster: one row per worker, every column personal."""
    D = Doc("roster", landscape=True)
    t = D.text
    t(36, 36, "Northfield Builders LLC - Direct Deposit Roster (CONFIDENTIAL)", 11)
    t(36, 52, "Job " + D.kept("job number", f"2024-{RNG.randint(100, 999)}")
      + "   " + D.kept("PO number", po()) + "   Prepared "
      + D.kept("prepared date", "07/01/2024"))
    heads = [(36, "Employee"), (140, "SSN"), (210, "Date of Birth"),
             (285, "Home Address"), (470, "Phone"), (545, "Routing Number"),
             (630, "Account Number"), (712, "Hourly Rate")]
    for x, h in heads:
        t(x, 74, h, 8)
    D.p.draw_line((36, 78), (760, 78), width=0.6)
    y = 92
    for row in range(14):
        n = D.person()
        t(36, y, n, 7.5)
        t(140, y, D.secret("SSN", ssn().replace("-", "") if row % 3 == 0 else ssn()), 7.5)
        t(210, y, D.secret("DOB", dob(row)), 7.5)
        st, cl = street(), cityline()
        t(285, y, D.secret("street address", st) + ", " + D.secret("city/state/ZIP", cl), 7)
        t(470, y, D.secret("phone", phone(row)), 7.5)
        t(545, y, D.secret("routing number", routing()), 7.5)
        t(630, y, D.secret("account number", account()), 7.5)
        t(712, y, D.kept("rate of pay", f"{RNG.uniform(25, 70):.2f}"), 7.5)
        y += 18
    D.save(path)
    return D


def w9(path, business=False):
    D = Doc("w9")
    t = D.text
    t(40, 40, "Form W-9 (Rev. March 2024)  Request for Taxpayer Identification "
      "Number and Certification", 10)
    n = D.person()
    t(40, 64, "1 Name of entity/individual (as shown on your income tax return)", 6.5)
    t(44, 78, n, 10)
    t(40, 96, "2 Business name/disregarded entity name, if different from above", 6.5)
    t(44, 110, "Oakhurst Drywall & Acoustics" if business else "", 10)
    t(40, 128, "5 Address (number, street, and apt. or suite no.)", 6.5)
    t(44, 142, D.secret("street address", street() + " Apt 4B"), 10)
    t(40, 160, "6 City, state, and ZIP code", 6.5)
    t(44, 174, D.secret("city/state/ZIP", cityline()), 10)
    t(40, 192, "7 List account number(s) here (optional)", 6.5)
    t(44, 206, D.secret("account number", account()), 10)
    t(40, 236, "Part I   Taxpayer Identification Number (TIN)", 9)
    if business:
        t(360, 256, "Employer identification number", 7)
        boxes_of_digits(D, 360, 276, D.secret("EIN", ein()))
    else:
        t(360, 256, "Social security number", 7)
        boxes_of_digits(D, 360, 276, D.secret("SSN", ssn()))
    t(40, 330, "Part II  Certification. Under penalties of perjury, I certify "
      "that the number shown on this form is my correct taxpayer", 7)
    t(40, 342, "identification number. Signature of U.S. person   Date "
      + D.kept("signed date", "03/18/2024"), 7)
    t(40, 360, "Vendor setup for " + D.kept("PO number", po()) + ", spec section "
      + D.kept("CSI section", RNG.choice(CSI)), 8)
    D.save(path)
    return D


def coi(path):
    D = Doc("coi")
    t = D.text
    t(40, 40, "CERTIFICATE OF LIABILITY INSURANCE        DATE (MM/DD/YYYY) "
      + D.kept("certificate date", "05/20/2024"), 10)
    agent = D.person()
    t(40, 64, "PRODUCER: Keystone Risk Partners, 77 Commerce Drive, Suite 300, Franklin, PA 16323")
    t(40, 76, f"CONTACT NAME: {agent}   PHONE: " + D.secret("phone", phone(0))
      + "   FAX: " + D.secret("phone", phone(2)))
    t(40, 88, "E-MAIL: " + D.secret("email", email(agent)) + "   Claims desk "
      + D.kept("phone extension", "ext. 4410"))
    t(40, 104, "INSURED: Oakhurst Drywall & Acoustics, 901 Quarry Road, Salem, OR 97301")
    t(40, 116, "INSURER A: Granite Mutual  NAIC # " + D.kept("NAIC number", str(RNG.randint(10000, 39999))))
    rows = [("COMMERCIAL GENERAL LIABILITY", "GL"), ("AUTOMOBILE LIABILITY", "CA"),
            ("UMBRELLA LIAB", "UMB"), ("WORKERS COMPENSATION", "WC")]
    y = 150
    t(40, 138, "TYPE OF INSURANCE              POLICY NUMBER          POLICY EFF     POLICY EXP     LIMITS", 7)
    for label, code in rows:
        t(40, y, label, 7)
        t(190, y, D.kept("policy number", f"{code}-2024-{RNG.randint(100000, 999999)}"), 7)
        t(300, y, D.kept("policy date", "06/01/2024"), 7)
        t(370, y, D.kept("policy date", "06/01/2025"), 7)
        t(440, y, "EACH OCCURRENCE " + D.kept("limit", "$1,000,000"), 7)
        y += 16
    t(40, y + 10, "DESCRIPTION OF OPERATIONS: Riverbend Library Addition, job "
      + D.kept("job number", f"2024-{RNG.randint(100, 999)}") + ", Section "
      + D.kept("CSI section", RNG.choice(CSI)) + ". Certificate holder is additional insured.", 7)
    D.save(path)
    return D


def lien_waiver(path):
    D = Doc("lien")
    t = D.text
    t(40, 40, "CONDITIONAL WAIVER AND RELEASE ON PROGRESS PAYMENT", 11)
    claimant = D.person()
    t(40, 64, f"Claimant: {claimant}, sole proprietor, residing at "
      + D.secret("street address", street()) + ", " + D.secret("city/state/ZIP", cityline()))
    t(40, 78, "Job: Riverbend Library Addition   Owner: City of Riverbend   "
      + D.kept("PO number", po()))
    t(40, 92, "Through date: " + D.kept("through date", "05/31/2024") + "   Amount of check: "
      + D.kept("amount", money()) + "   Check No. " + D.kept("check number", str(RNG.randint(10000, 99999))))
    t(40, 106, "Maker of check: Northfield Builders LLC   Payable to: " + claimant)
    t(40, 130, "NOTARY: Subscribed and sworn before me. Identity proven by driver's license # "
      + D.secret("driver's license", dl()), 8)
    t(40, 142, "Signer date of birth: " + D.secret("DOB", dob(2)) + "   Notary commission expires "
      + D.kept("commission date", "11/30/2027"), 8)
    D.save(path)
    return D


def ach(path):
    D = Doc("ach")
    t = D.text
    t(40, 40, "Direct Deposit / ACH Authorization", 12)
    n = D.person()
    t(40, 66, f"Employee name: {n}")
    t(40, 80, "Social Security No.: " + D.secret("SSN", ssn()))
    t(40, 94, "Employee ID " + D.kept("employee number", f"E{RNG.randint(1000, 9999)}")
      + "    Start date " + D.kept("start date", "04/15/2024"))
    t(40, 118, "Bank routing number (ABA)")
    t(230, 118, D.secret("routing number", routing()))
    t(40, 132, "Checking account number")
    t(230, 132, D.secret("account number", account()))
    t(40, 146, "Phone: " + D.secret("phone", phone(1)) + "  Email: " + D.secret("email", email(n)))
    t(40, 160, "Date of birth: " + D.secret("DOB", dob(1)))
    # a voided check's MICR line
    r, a = routing(), account()
    D.secret("routing number", r)
    D.secret("account number", a)
    D.p.draw_rect(fitz.Rect(40, 190, 520, 300), color=(0, 0, 0), width=0.6)
    t(50, 210, "VOID", 20)
    t(50, 285, f"\u2446{r}\u2446 {a}\u2448 1047", 11, font="cour") \
        if False else t(50, 285, f"A{r}A  {a}C  1047", 11, font="cour")
    t(330, 210, "Check " + D.kept("check number", "1047"), 9)
    D.save(path)
    return D


def two_column(path):
    """A letter set in two columns with a sidebar, identifiers scattered."""
    D = Doc("letter")
    t = D.text
    n = D.person()
    left = [f"Re: Payroll records request - {D.kept('job number', 'Job 2024-311')}",
            "Dear Records Clerk,",
            f"Please find the corrected record for {n},",
            "employee no. " + D.kept("employee number", "E7781") + ", whose Social",
            "Security number is " + D.secret("SSN", ssn()) + " and whose",
            "date of birth is " + D.secret("DOB", dob(0)) + ".",
            "Pay was deposited to account",
            "number " + D.secret("account number", account()) + ".",
            "The work was under " + D.kept("PO number", po()) + ",",
            "spec section " + D.kept("CSI section", RNG.choice(CSI)) + ".",
            "Hours: " + D.kept("hours", "37.5") + " at " + D.kept("rate of pay", "41.25") + ".",
            "Questions: main office " + D.kept("phone extension", "ext. 214") + ","
            " or the site trailer " + D.kept("phone extension", "x3307") + "."]
    right = ["Contact", n, D.secret("street address", street()),
             D.secret("city/state/ZIP", cityline()),
             "Tel " + D.secret("phone", phone(0)),
             D.secret("email", email(n)),
             "Driver's License No.",
             D.secret("driver's license", dl()),
             "Federal Tax ID " + D.secret("EIN", ein())]
    for i, ln in enumerate(left):
        t(40, 70 + i * 14, ln, 10)
    for i, ln in enumerate(right):
        t(380, 70 + i * 14, ln, 9)
    D.save(path)
    return D


def court_filing(path):
    D = Doc("court")
    t = D.text
    minor = D.person()
    t(60, 50, "UNITED STATES DISTRICT COURT", 11)
    t(60, 66, "Case No. " + D.kept("case number", f"2:24-cv-0{RNG.randint(1000, 9999)}"), 10)
    t(60, 90, "DECLARATION IN SUPPORT OF MOTION", 11)
    lines = [
        "1. Plaintiff's Social Security number is " + D.secret("SSN", ssn()) + ".",
        "2. Plaintiff's date of birth is " + D.secret("DOB", dob(0)) + ".",
        f"3. The minor child, {minor}, was born " + D.secret("DOB", dob(2)) + ".",
        "4. Funds were held in checking account no. " + D.secret("account number", account()) + ".",
        "5. A charge on card " + D.secret("card number", card()) + " was disputed.",
        "6. The employer's EIN is " + D.secret("EIN", ein()) + ".",
        "7. Exhibit 4 (Bates " + D.kept("Bates reference", "PLTF-000412") + ") is the payroll for week ending "
        + D.kept("week-ending date", "06/07/2024") + ".",
        "8. Damages of " + D.kept("amount", money()) + " are claimed under Section "
        + D.kept("statute section", "1983") + "."]
    for i, ln in enumerate(lines):
        t(60, 120 + i * 18, ln, 10)
    D.save(path)
    return D, minor


def patient(path):
    D = Doc("patient")
    t = D.text
    n = D.person()
    rows = [f"Patient: {n}",
            "MRN: " + D.secret("medical record number", f"MR{RNG.randint(100000, 999999)}"),
            "DOB: " + D.secret("DOB", dob(0)) + "    SSN: " + D.secret("SSN", ssn()),
            "Address: " + D.secret("street address", street()) + ", " + D.secret("city/state/ZIP", cityline()),
            "Phone: " + D.secret("phone", phone(1)) + "   Email: " + D.secret("email", email(n)),
            "Member ID: " + D.secret("health plan number", f"XHP{RNG.randint(1000000, 9999999)}")
            + "   Group No. " + D.secret("health plan number", f"G{RNG.randint(10000, 99999)}"),
            "Admission date: " + D.secret("patient date", dob(1).replace("19", "20", 1)[:10])
            if False else "Admission date: " + D.secret("patient date", "2024-03-02"),
            "Discharge date: " + D.secret("patient date", "03/09/2024"),
            "Device serial no. " + D.secret("device serial", f"SN-{RNG.randint(100000, 999999)}-K"),
            "Vehicle VIN " + D.secret("VIN", "1HGCM82633A004352"),
            "Portal: " + D.secret("URL", "https://portal.example.org/p/88231"),
            "Last login from " + D.secret("IP address", "203.0.113.47"),
            "Glucose " + D.kept("lab value", "105") + " mg/dL   BP " + D.kept("lab value", "128/82")
            + "   CPT " + D.kept("procedure code", "99213") + "   ICD-10 " + D.kept("diagnosis code", "E11.9")]
    for i, ln in enumerate(rows):
        t(50, 60 + i * 18, ln, 10)
    D.save(path)
    return D


def hidden_everything(path):
    """Personal data in the places a reader doesn't show: a hidden layer,
    an earlier revision, an attachment (text and a PDF), a note, a form
    field, a bookmark, the properties, XMP and a page label."""
    D = Doc("hidden")
    t = D.text
    n = D.person()
    s1, s2, s3, s4, s5, s6 = ssn(), ssn(), ssn(), ssn(), ssn(), ssn()
    ph = phone(1)
    for cat, s in (("SSN", s1), ("SSN", s2), ("SSN", s3), ("SSN", s4),
                   ("SSN", s5), ("SSN", s6), ("phone", ph)):
        D.secret(cat, s)
    t(40, 60, "Subcontractor file - " + D.kept("job number", "Job 2024-207"))
    t(40, 76, "Social Security number on file: " + s1)
    ocg = D.d.add_ocg("Private", on=False)
    t(40, 100, "Hidden layer: SSN " + s2, oc=ocg)
    w = fitz.Widget()
    w.field_type = fitz.PDF_WIDGET_TYPE_TEXT
    w.field_name = "ssn_field"
    w.field_value = f"SSN {s3}"
    w.rect = fitz.Rect(40, 120, 300, 136)
    D.p.add_widget(w)
    D.p.add_text_annot((400, 60), f"Reviewer note: call {ph}")
    D.p.add_freetext_annot(fitz.Rect(40, 160, 400, 190), f"SSN {s4} verified")
    D.d.set_toc([[1, f"Worker SSN {s5}", 1]])
    D.d.set_metadata({"title": "Subcontractor file", "subject": f"SSN {s5}",
                      "keywords": ph})
    D.d.set_xml_metadata("<x:xmpmeta xmlns:x='adobe:ns:meta/'><rdf:RDF xmlns:rdf="
                         "'http://www.w3.org/1999/02/22-rdf-syntax-ns#'><rdf:Description>"
                         f"SSN {s5} phone {ph}</rdf:Description></rdf:RDF></x:xmpmeta>")
    D.d.embfile_add("notes.txt", f"Worker SSN {s6}\n".encode())
    inner = fitz.open()
    inner.new_page().insert_text((72, 72), f"Attached form: SSN {s6}")
    D.d.embfile_add("attached-w9.pdf", inner.tobytes())
    # an attachment listed only in the catalog's /AF array (not the
    # EmbeddedFiles list)
    s7 = D.secret("SSN", ssn())
    doc = D.d
    sx = doc.get_new_xref()
    doc.update_object(sx, "<< /Type /EmbeddedFile >>")
    doc.update_stream(sx, f"Associated file: SSN {s7}".encode(), new=True)
    fx = doc.get_new_xref()
    doc.update_object(fx, f"<< /Type /Filespec /F (af.txt) /UF (af.txt) "
                          f"/AFRelationship /Supplement /EF << /F {sx} 0 R >> >>")
    doc.xref_set_key(doc.pdf_catalog(), "AF", f"[{fx} 0 R]")
    t(40, 220, "Rate " + D.kept("rate of pay", "52.75") + " per hour, "
      + D.kept("PO number", po()))
    D.path = path
    D.d.save(path)
    D.d.close()
    # an earlier revision kept inside the file (an incremental save)
    d = fitz.open(path)
    d[0].insert_text((40, 250), "Revision note added later", fontsize=9)
    d[0].add_redact_annot(fitz.Rect(30, 66, 400, 80))
    d[0].apply_redactions()
    d[0].insert_text((40, 76), "Social Security number on file: (see HR)", fontsize=9)
    d.saveIncr()
    d.close()
    D.d = None
    return D


# ---- scanned copies ----------------------------------------------------------------

def scanned(src_doc_path, path, rotate=0, skew=0.0, dpi=200):
    """The pages of a made PDF as pictures only (a scan), turned by
    `rotate` degrees (the page's own rotation) and skewed `skew` degrees
    (the picture itself)."""
    from PIL import Image
    src = fitz.open(src_doc_path)
    out = fitz.open()
    for pg in src:
        pix = pg.get_pixmap(dpi=dpi, colorspace=fitz.csGRAY)
        im = Image.frombytes("L", (pix.width, pix.height), pix.samples)
        if skew:
            im = im.rotate(skew, expand=True, fillcolor=255,
                           resample=Image.BICUBIC)
        if rotate:
            im = im.rotate(-rotate, expand=True)
        import io
        buf = io.BytesIO()
        im.save(buf, "PNG")
        w, h = im.size[0] * 72 / dpi, im.size[1] * 72 / dpi
        p = out.new_page(width=w, height=h)
        p.insert_image(p.rect, stream=buf.getvalue())
        if rotate:
            p.set_rotation((360 - rotate) % 360)
    out.save(path, deflate=True)
    src.close()
    out.close()



# ---- scans: what is covered, measured on the picture --------------------------
# OCR can't be trusted to judge a scan: it can fail to read a number that is
# still plainly showing (digits in boxes), or misread one beside a black box.
# The scans are made here, so where each planted letter and digit sits on the
# picture is known exactly, and each is checked for a black box over it.

def _chars_of(page):
    """[(char, box)] in the order written, " " between words and lines."""
    out = []
    for b in page.get_text("rawdict", sort=False)["blocks"]:
        for ln in b.get("lines", []):
            for sp in ln["spans"]:
                for c in sp["chars"]:
                    out.append((c["c"] if c["c"].strip() else " ",
                                fitz.Rect(c["bbox"])))
            out.append((" ", None))
    return out


def _occurrences(chars, text):
    """Each place `text` is written: the boxes of its letters and digits."""
    s = "".join(c for c, _ in chars)
    body = r"\s*".join(re.escape(ch) for ch in "".join(text.split()))
    if text.replace(" ", "").isdigit():      # a MICR line runs digits into symbols
        rx = re.compile(r"(?<!\d)" + body + r"(?!\d)")
    else:
        rx = re.compile(r"(?<![A-Za-z0-9])" + body + r"(?![A-Za-z0-9])")
    return [[r for c, r in chars[m.start():m.end()] if r is not None and c.isalnum()]
            for m in rx.finditer(s)]


def _mapper(w, h, rot, skew, dpi):
    """A box on the made page -> its box on the scan's picture (pixels at
    `dpi`, before the page's own rotation), as scanned() turned it."""
    k = dpi / 72

    def turn(w, h, deg):
        th = math.radians(deg)
        c, s = math.cos(th), math.sin(th)
        nw, nh = abs(w * c) + abs(h * s), abs(w * s) + abs(h * c)
        return (lambda x, y: ((x - w / 2) * c + (y - h / 2) * s + nw / 2,
                              -(x - w / 2) * s + (y - h / 2) * c + nh / 2)), nw, nh
    w0, h0 = round(w * k), round(h * k)
    f1, w1, h1 = turn(w0, h0, skew) if skew else ((lambda x, y: (x, y)), w0, h0)
    f2, _, _ = turn(w1, h1, -rot) if rot else ((lambda x, y: (x, y)), w1, h1)

    def m(r):
        pts = [f2(*f1(x * k, y * k)) for x, y in
               ((r.x0, r.y0), (r.x1, r.y0), (r.x0, r.y1), (r.x1, r.y1))]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        return min(xs), min(ys), max(xs), max(ys)
    return m


def _picture(page, dpi):
    rot = page.rotation
    page.set_rotation(0)
    pix = page.get_pixmap(dpi=dpi, colorspace=fitz.csGRAY)
    page.set_rotation(rot)
    return pix


def _dark(pix, box, shrink=0.2, thr=80):
    """The share of the middle of `box` that is black."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    x0, x1, y0, y1 = x0 + w * shrink, x1 - w * shrink, y0 + h * shrink, y1 - h * shrink
    xs = range(max(0, int(x0)), min(pix.width, math.ceil(x1)))
    ys = range(max(0, int(y0)), min(pix.height, math.ceil(y1)))
    S, st = pix.samples, pix.stride
    tot = len(xs) * len(ys)
    if not tot:
        return 0.0
    dk = sum(1 for y in ys for x in xs if S[y * st + x] < thr)
    return dk / tot


def scan_cover(made, scan, out, rot, skew, dpi, items):
    """{(category, text): [(letters, covered, inked)]} for every place each
    item is written: how many of its letters and digits there are, how many
    are under a black box in `out`, and how many have ink under them on the
    scan (a check that the boxes line up)."""
    res = {}
    dm, ds, do = fitz.open(made), fitz.open(scan), fitz.open(out)
    try:
        for pno in range(dm.page_count):
            pg = dm[pno]
            chars = _chars_of(pg)
            m = _mapper(pg.rect.width, pg.rect.height, rot, skew, dpi)
            po, ps = _picture(do[pno], dpi), _picture(ds[pno], dpi)
            for item in set(items):
                for boxes in _occurrences(chars, item[1]):
                    if not boxes:
                        continue
                    res.setdefault(item, []).append((
                        len(boxes),
                        sum(1 for r in boxes if _dark(po, m(r)) >= 0.6),
                        sum(1 for r in boxes if _dark(ps, m(r), 0.0, 128) > 0.03)))
    finally:
        dm.close(); ds.close(); do.close()
    return res


# ---- reading the outputs -----------------------------------------------------------

def readers(path):
    """{reader: text} from readers that aren't the engine's own."""
    out = {}
    r = subprocess.run(["pdftotext", "-layout", path, "-"],
                       capture_output=True, text=True, errors="ignore")
    out["pdftotext"] = r.stdout
    r = subprocess.run(["pdftotext", "-raw", path, "-"],
                       capture_output=True, text=True, errors="ignore")
    out["pdftotext"] += "\n" + r.stdout
    try:
        from pypdf import PdfReader
        rd = PdfReader(path)
        parts = [(p.extract_text() or "") for p in rd.pages]
        parts += [str(v) for v in (rd.metadata or {}).values()]
        try:
            parts += [str(o.title) for o in _flat(rd.outline)]
        except Exception:                                 # noqa: BLE001
            pass
        for p in rd.pages:
            for a in (p.get("/Annots") or []):
                a = a.get_object()
                parts += [str(a.get(k, "")) for k in ("/Contents", "/T", "/V", "/TU")]
        try:
            parts += [str(v.get("/V", "")) for v in (rd.get_fields() or {}).values()]
        except Exception:                                 # noqa: BLE001
            pass
        try:
            for nm, data in (rd.attachments or {}).items():
                parts.append(nm)
                for b in data:
                    parts.append(b.decode("utf-8", "ignore"))
        except Exception:                                 # noqa: BLE001
            pass
        try:
            labels = rd.page_labels
            parts += list(labels)
        except Exception:                                 # noqa: BLE001
            pass
        out["pypdf"] = "\n".join(parts)
    except Exception as e:                                # noqa: BLE001
        out["pypdf"] = f"<pypdf failed: {e}>"
    try:
        from pdfminer.high_level import extract_text
        out["pdfminer"] = extract_text(path)
    except Exception as e:                                # noqa: BLE001
        out["pdfminer"] = f"<pdfminer failed: {e}>"
    try:
        import pypdfium2 as pdfium
        pdf = pdfium.PdfDocument(path)
        out["pdfium"] = "".join(pdf[i].get_textpage().get_text_range()
                                for i in range(len(pdf)))
        pdf.close()
    except Exception as e:                                # noqa: BLE001
        out["pdfium"] = f"<pdfium failed: {e}>"
    out["raw bytes"] = raw_text(path)
    return out


def ocr_text(path, dpi=200):
    """The pages as pictures, read with tesseract (what a person sees)."""
    d = fitz.open(path)
    out = []
    tmp = tempfile.mkdtemp(prefix="qs-ocr-")
    try:
        for i, pg in enumerate(d):
            png = os.path.join(tmp, f"{i}.png")
            pg.get_pixmap(dpi=dpi).save(png)
            r = subprocess.run(["tesseract", png, "-", "--psm", "3"],
                               capture_output=True, text=True)
            out.append(r.stdout)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        d.close()
    return "\n".join(out)


_GAPS = r"[\s\-–.()/,]{0,4}"


def _rx(secret):
    """A regex for `secret` as any reader may write it: numbers with or
    without their separators (and line breaks) between the digits, not
    part of a longer number; words with any spacing, case ignored."""
    core = re.sub(r"[\s\-–.()/,]+", "", secret)
    if not core:
        return None
    if core.isdigit():
        body = _GAPS.join(re.escape(c) for c in core)
        return re.compile(rf"(?<!\d){body}(?!\d)")
    words = [re.escape(w) for w in re.split(r"[\s,]+", secret) if w]
    return re.compile(r"[\s,]*".join(words), re.I)


def found(secret, text):
    rx = _rx(secret)
    return bool(rx and rx.search(text or ""))


def count(token, text):
    s = re.escape(" ".join(token.split()))
    s = s.replace(r"\ ", r"\s+")
    return len(re.findall(rf"(?<![\w.]){s}(?![\w]|\.\d)", text or ""))


def _partial(cat, secret):
    """(whole, kept part) under court filing, worked out here (not with
    the engine's own code): the last 4 digits, or the 4-digit year."""
    if cat in ("SSN", "EIN", "account number", "card number"):
        d = re.sub(r"\D", "", secret)
        return secret, d[-4:]
    if cat == "DOB":
        m = re.search(r"(?<!\d)(\d{4})(?!\d)", secret)
        return secret, (m.group(1) if m else None)
    return secret, None


# ---- the run -------------------------------------------------------------------

STRUCTURED = {"SSN", "EIN", "routing number", "account number", "card number",
              "DOB", "email", "phone"}


def build(work, scans=True):
    """[(folder, preset, extra rules, opts, [Doc info])]."""
    packs = []

    def pack(folder, name, preset, files, keywords=(), opts=None, scan_of=None):
        packs.append(dict(name=name, preset=preset, files=files,
                          keywords=list(keywords), opts=opts or {},
                          folder=os.path.basename(folder), scan_of=scan_of or {}))
    cons = os.path.join(work, "construction")
    os.makedirs(cons)
    docs = {}
    docs["wh347-certified-payroll.pdf"] = wh347(os.path.join(cons, "wh347-certified-payroll.pdf"))
    docs["wh347-bare-numbers.pdf"] = wh347(os.path.join(cons, "wh347-bare-numbers.pdf"), bare=True)
    docs["direct-deposit-roster.pdf"] = roster(os.path.join(cons, "direct-deposit-roster.pdf"))
    docs["w9-individual.pdf"] = w9(os.path.join(cons, "w9-individual.pdf"))
    docs["w9-business.pdf"] = w9(os.path.join(cons, "w9-business.pdf"), business=True)
    docs["certificate-of-insurance.pdf"] = coi(os.path.join(cons, "certificate-of-insurance.pdf"))
    docs["lien-waiver.pdf"] = lien_waiver(os.path.join(cons, "lien-waiver.pdf"))
    docs["ach-authorization.pdf"] = ach(os.path.join(cons, "ach-authorization.pdf"))
    docs["two-column-letter.pdf"] = two_column(os.path.join(cons, "two-column-letter.pdf"))
    docs["hidden-places.pdf"] = hidden_everything(os.path.join(cons, "hidden-places.pdf"))
    pack(cons, "Construction payroll and vendor files", "construction-payroll", docs,
         opts=dict(sanitize=True, bates_prefix="NB", bates_digits=6))
    # the same files under the public-records preset
    pub = os.path.join(work, "public-records")
    shutil.copytree(cons, pub)
    pack(pub, "Public records release (same files)", "public-records", dict(docs),
         opts=dict(sanitize=True))
    court = os.path.join(work, "court")
    os.makedirs(court)
    cdocs, minors = {}, []
    for i in range(3):
        D, minor = court_filing(os.path.join(court, f"declaration-{i + 1}.pdf"))
        cdocs[f"declaration-{i + 1}.pdf"] = D
        minors.append(minor)
    pack(court, "Court filing (FRCP 5.2)", "court-filing", cdocs, keywords=minors,
         opts=dict(sanitize=True, bates_prefix="PLTF", bates_start=413))
    hip = os.path.join(work, "hipaa")
    os.makedirs(hip)
    hdocs = {f"patient-{i + 1}.pdf": patient(os.path.join(hip, f"patient-{i + 1}.pdf"))
             for i in range(3)}
    pack(hip, "HIPAA Safe Harbor", "hipaa-safe-harbor", hdocs,
         keywords=[n for D in hdocs.values() for n in D.names],
         opts=dict(sanitize=True))
    fc = os.path.join(work, "fail-closed")
    os.makedirs(fc)
    good = roster(os.path.join(fc, "a-roster.pdf"))
    bad = ach(os.path.join(fc, "b-ach-with-private-copy.pdf"))
    d = fitz.open(os.path.join(fc, "b-ach-with-private-copy.pdf"))
    # a copy of the SSN in a private string nothing removes: must fail
    d.xref_set_key(d.pdf_catalog(), "QSPrivate", fitz.get_pdf_str(
        "SSN " + [s for c, s in bad.pii if c == "SSN"][0]))
    d.save(os.path.join(fc, "b-ach.tmp"))
    d.close()
    os.replace(os.path.join(fc, "b-ach.tmp"), os.path.join(fc, "b-ach-with-private-copy.pdf"))
    pack(fc, "Fail-closed check (one file can't be cleaned)", "construction-payroll",
         {"a-roster.pdf": good, "b-ach-with-private-copy.pdf": bad},
         opts=dict(sanitize=True))
    if scans:
        sc = os.path.join(work, "scans")
        os.makedirs(sc)
        sdocs, scan_of = {}, {}
        for src, rot, skew in (("direct-deposit-roster.pdf", 0, 1.5),
                               ("w9-individual.pdf", 90, 0.0),
                               ("ach-authorization.pdf", 0, -2.5),
                               ("two-column-letter.pdf", 180, 1.0),
                               ("wh347-certified-payroll.pdf", 0, 0.8)):
            nm = f"scan-{src[:-4]}-rot{rot}-skew{skew}.pdf"
            scanned(os.path.join(cons, src), os.path.join(sc, nm), rot, skew)
            sdocs[nm] = docs[src]
            scan_of[nm] = (os.path.join(cons, src), rot, skew, 200)
        pack(sc, "Scanned copies read with OCR", "construction-payroll", sdocs,
             opts=dict(sanitize=True, ocr=True), scan_of=scan_of)
    return packs


def measure(work, packs, ocr_scans=True):
    summary = {"packs": []}
    for pk in packs:
        folder = os.path.join(work, pk["folder"])
        out = folder + " - redacted"
        rules = cb.Rules(preset=pk["preset"], keywords=pk["keywords"])
        opts = cb.Options(**pk["opts"])
        t0 = time.time()
        rep = cb.run(folder, out, rules, opts)
        secs = time.time() - t0
        partial = rules.keep_partial
        scan = pk["name"].startswith("Scanned")
        P = {"pack": pk["name"], "preset": pk["preset"], "seconds": round(secs, 1),
             "files": [], "pii_total": 0, "pii_missed_in_proven": 0,
             "pii_left_in_not_proven": 0, "structured_total": 0,
             "structured_missed": 0, "keep_total": 0, "keep_lost": 0,
             "kept_parts_missing": 0, "names_total": 0, "names_missed": 0,
             "leaks": {}, "revisions_left": 0}
        for fr in rep.files:
            D = pk["files"][os.path.basename(fr.rel)]
            path = fr.out or fr.quarantine
            F = {"file": fr.rel, "status": fr.status, "reasons": fr.reasons[:3],
                 "missed": [], "lost": [], "kept_missing": []}
            if not path:
                P["files"].append(F)
                continue
            texts = readers(path)
            if scan and ocr_scans:
                texts["OCR of the output pictures"] = ocr_text(path)
            geo = None
            if scan and pk.get("scan_of", {}).get(os.path.basename(fr.rel)):
                made, rot, skew, dpi = pk["scan_of"][os.path.basename(fr.rel)]
                geo = scan_cover(made, os.path.join(folder, fr.rel), path, rot, skew,
                                 dpi, list(D.pii) + list(D.keep))
                F["not_located"] = [t for t in set(D.pii) | set(D.keep) if t not in geo]
                F["misaligned"] = [t for t, occ in geo.items()
                                   if any(ink < 0.9 * n for n, _c, ink in occ)]
            raw = open(path, "rb").read()
            F["eof_markers"] = raw.count(b"%%EOF")
            if F["eof_markers"] > 1:
                P["revisions_left"] += 1
            for cat, secret in D.pii:
                hidden, kept = _partial(cat, secret) if partial else (secret, None)
                where = [r for r, t in texts.items()
                         if found(secret if kept is None else secret, t)]
                if kept is not None:
                    # the whole number must be gone and its kept part shown
                    where = [r for r, t in texts.items() if found(secret, t)]
                    if not re.search(rf"(?<!\d){kept}(?!\d)", texts["pdftotext"]) and not scan:
                        F["kept_missing"].append((cat, kept))
                if geo is not None and any(c < n for n, c, _i in geo.get((cat, secret), [])):
                    where.append("picture (not under a black box)")
                P["pii_total"] += 1
                if cat in STRUCTURED:
                    P["structured_total"] += 1
                if where:
                    entry = {"category": cat, "where": where}
                    if fr.status == cb.PROVEN:
                        F["missed"].append(entry)
                        P["pii_missed_in_proven"] += 1
                        if cat in STRUCTURED:
                            P["structured_missed"] += 1
                        for r in where:
                            P["leaks"][r] = P["leaks"].get(r, 0) + 1
                    else:
                        P["pii_left_in_not_proven"] += 1
            for n in (pk["keywords"] if pk["keywords"] else []):
                if any(n in D2.names for D2 in [D]):
                    P["names_total"] += 1
                    if any(found(n, t) for t in texts.values()):
                        P["names_missed"] += 1
                        F["missed"].append({"category": "name (given as a word)",
                                            "where": [r for r, t in texts.items() if found(n, t)]})
            if geo is not None:
                # numbers that must stay, on a scan: each place one is written
                # counts as lost when most of it is under a black box
                tally = {}
                for cat, tok in D.keep:
                    tally[tok] = (cat, tally.get(tok, (cat, 0))[1] + 1)
                for tok, (cat, n_planted) in tally.items():
                    occ = geo.get((cat, tok), [])
                    lost = min(n_planted, sum(1 for n, c, _i in occ if c >= 0.5 * n))
                    P["keep_total"] += n_planted
                    if lost:
                        P["keep_lost"] += lost
                        F["lost"].append({"category": cat, "text": tok, "lost": lost})
            elif scan and ocr_scans:
                # numbers that must stay, on a scan: read the source and the
                # output pictures with the same OCR and compare
                src_text = ocr_text(os.path.join(folder, fr.rel))
                out_text = texts["OCR of the output pictures"]
            elif not scan:
                src_text = subprocess.run(["pdftotext", "-layout", os.path.join(folder, fr.rel), "-"],
                                          capture_output=True, text=True).stdout
                out_text = subprocess.run(["pdftotext", "-layout", path, "-"],
                                          capture_output=True, text=True).stdout
            if geo is None and (not scan or ocr_scans):
                tally = {}
                for cat, tok in D.keep:
                    tally[tok] = (cat, tally.get(tok, (cat, 0))[1] + 1)
                for tok, (cat, n_planted) in tally.items():
                    before, after = count(tok, src_text), count(tok, out_text)
                    lost = max(0, min(before, n_planted) - after)
                    # on a scan only what OCR could read in the source counts
                    P["keep_total"] += min(before, n_planted) if scan else n_planted
                    if lost:
                        P["keep_lost"] += lost
                        F["lost"].append({"category": cat, "text": tok, "lost": lost})
            P["kept_parts_missing"] += len(F["kept_missing"])
            P["files"].append(F)
        P["exit_code"] = rep.exit_code()
        proven_names = {os.path.normpath(f.rel) for f in rep.files
                        if f.status == cb.PROVEN}
        in_out = {os.path.normpath(os.path.relpath(os.path.join(dp, fn), out))
                  for dp, _, fns in os.walk(out) for fn in fns
                  if fn.lower().endswith(".pdf") and fn != cb.MANIFEST_PDF}
        P["unproven_files_in_out"] = sorted(in_out - proven_names)
        P["proven"] = sum(1 for f in rep.files if f.status == cb.PROVEN)
        P["not_proven"] = len(rep.files) - P["proven"]
        summary["packs"].append(P)
    tot = lambda k: sum(p[k] for p in summary["packs"])  # noqa: E731
    summary["totals"] = {k: tot(k) for k in (
        "pii_total", "pii_missed_in_proven", "pii_left_in_not_proven",
        "structured_total", "structured_missed", "keep_total", "keep_lost",
        "kept_parts_missing", "names_total", "names_missed", "revisions_left")}
    t = summary["totals"]
    t["structured_missed_pct"] = round(100 * t["structured_missed"] / max(1, t["structured_total"]), 2)
    t["all_identifiers_missed_pct"] = round(100 * t["pii_missed_in_proven"] / max(1, t["pii_total"]), 2)
    t["false_positive_pct"] = round(100 * t["keep_lost"] / max(1, t["keep_total"]), 2)
    return summary


def main(argv):
    as_json = "--json" in argv
    scans = "--no-scans" not in argv
    argv = [a for a in argv if not a.startswith("--")]
    work = argv[0] if argv else tempfile.mkdtemp(prefix="qs-stress-")
    if os.path.isdir(work):
        shutil.rmtree(work)
    os.makedirs(work)
    if "--heldout" in sys.argv:
        packs = build_heldout(work)
    elif "--fresh" in sys.argv:
        packs = build_fresh(work)
    elif "--untuned" in sys.argv:
        packs = build_untuned(work)
    else:
        packs = build(work, scans)
    s = measure(work, packs, scans)
    with open(os.path.join(work, "results.json"), "w") as f:
        json.dump(s, f, indent=2, default=str)
    if as_json:
        print(json.dumps(s, indent=2, default=str))
        return 0
    for p in s["packs"]:
        print(f"== {p['pack']} ({p['preset']}): {p['proven']} proven, "
              f"{p['not_proven']} not proven, exit {p['exit_code']}, unproven "
              f"in output folder: {p['unproven_files_in_out'] or 'none'}, {p['seconds']} s")
        print(f"   identifiers planted {p['pii_total']}, missed in proven files "
              f"{p['pii_missed_in_proven']}, left only in not-proven files "
              f"{p['pii_left_in_not_proven']}; names {p['names_missed']}/{p['names_total']} missed")
        print(f"   numbers that must stay {p['keep_total']}, removed {p['keep_lost']}; "
              f"kept parts missing {p['kept_parts_missing']}; leaks by reader {p['leaks']}")
        for f in p["files"]:
            if f["missed"] or f["lost"] or f["status"] != cb.PROVEN or f["kept_missing"]:
                print(f"   - {f['file']}: {f['status']}")
                for m in f["missed"]:
                    print(f"       missed {m}")
                for m in f["lost"]:
                    print(f"       removed (should stay) {m}")
                for m in f["kept_missing"]:
                    print(f"       kept part missing {m}")
                for r in f["reasons"]:
                    print(f"       why: {r}")
    print("TOTALS", json.dumps(s["totals"]))
    return 0



# ---- a second pack, in different words (not tuned on) -------------------------------
# Written after the finder was tuned on the pack above, and run as it came:
# other label wordings ("Soc. Sec. #", "Birthdate", "Cell", "Acct #"),
# other layouts (a payroll register, a pay application, an injury report),
# and numbers set the way people type them.

def onboarding(path):
    D = Doc("onboarding")
    t = D.text
    n = D.person()
    a = RNG.randint(100, 665)
    s = f"{a} {RNG.randint(10, 99)} {RNG.randint(1000, 9999)}"
    rows = [("Employee Information Sheet", 12),
            (f"Full legal name: {n}", 10),
            ("Soc. Sec. #: " + D.secret("SSN", s), 10),
            (f"Birthdate: {RNG.randint(1, 12)}/{RNG.randint(1, 28)}/19{RNG.randint(55, 99)}", 10),
            ("Cell: " + D.secret("phone", f"615 555 01{RNG.randint(10, 99)}") + "    Alt. phone: "
             + D.secret("phone", f"(615)555-01{RNG.randint(10, 99)}"), 10),
            ("E-mail: " + D.secret("email", n.lower().replace(" ", "_") + "@example.org"), 10),
            ("Residence: " + D.secret("street address", f"{RNG.randint(10, 999)} Oak Hollow Rd., Apt. 2")
             + ", " + D.secret("city/state/ZIP", "Fairview, TN 37062"), 10),
            ("DL#: " + D.secret("driver's license", f"{RNG.randint(100000000, 999999999)}") + "  State: TN", 10),
            ("Direct deposit - Bank routing #: " + D.secret("routing number", routing())
             + "   Acct #: " + D.secret("account number", f"{RNG.randint(1000, 9999)}-{RNG.randint(1000, 9999)}-{RNG.randint(100, 999)}"), 10),
            ("Hire date " + D.kept("hire date", "4/22/2024") + "   Union local " + D.kept("union local", "Local 302")
             + "   Rate " + D.kept("rate of pay", "$38.15/hr"), 10),
            ("Orientation per spec " + D.kept("CSI section", "01 35 23") + ", badge " + D.kept("badge number", "B-1187"), 10)]
    D.secret("DOB", rows[3][0].split(": ")[1])
    for i, (ln, sz) in enumerate(rows):
        t(50, 60 + i * 20, ln, sz)
    D.save(path)
    return D


def payroll_register(path):
    D = Doc("register", landscape=True)
    t = D.text
    t(36, 36, "Payroll Register - Pay Period " + D.kept("pay period", "06/03/2024") + " to "
      + D.kept("pay period", "06/09/2024") + "   Company 0042   Check run " + D.kept("check run", "2024-23"), 9)
    heads = ["Emp #", "Name", "SS#", "Reg Hrs", "OT Hrs", "Gross", "Fed WH", "FICA", "State", "Net", "Check #"]
    xs = [36, 80, 190, 262, 306, 350, 420, 480, 540, 600, 680]
    for x, h in zip(xs, heads):
        t(x, 58, h, 8)
    D.p.draw_line((36, 62), (760, 62), width=0.5)
    y = 76
    for i in range(18):
        n = D.person()
        gross = RNG.uniform(800, 3200)
        vals = [D.kept("employee number", f"{1000 + i}"), n, D.secret("SSN", ssn()),
                D.kept("hours", f"{RNG.choice([32, 40, 40, 40]):.2f}"), D.kept("hours", f"{RNG.choice([0, 2.5, 4, 6]):.2f}"),
                D.kept("amount", f"{gross:,.2f}"), D.kept("amount", f"{gross * 0.11:,.2f}"),
                D.kept("amount", f"{gross * 0.0765:,.2f}"), D.kept("amount", f"{gross * 0.04:,.2f}"),
                D.kept("amount", f"{gross * 0.7735:,.2f}"), D.kept("check number", f"{50210 + i}")]
        for x, v in zip(xs, vals):
            t(x, y, v, 7.5)
        y += 16
    D.save(path)
    return D


def pay_application(path):
    """A pay application: numbers everywhere, almost none personal."""
    D = Doc("payapp")
    t = D.text
    t(40, 40, "APPLICATION AND CERTIFICATE FOR PAYMENT", 12)
    pm = D.person()
    rows = ["Application No. " + D.kept("application number", "7") + "    Period to "
            + D.kept("period date", "05/31/2024") + "    Project No. " + D.kept("project number", "RL-2023-014"),
            "Original contract sum " + D.kept("amount", "$1,250,000.00") + "   Net change by change orders "
            + D.kept("amount", "$48,312.50"),
            "Total completed and stored to date " + D.kept("amount", "$812,447.19") + "   Retainage "
            + D.kept("percent", "10%") + " = " + D.kept("amount", "$81,244.72"),
            "Change Order " + D.kept("change order", "CO-014") + " dated " + D.kept("date", "April 12, 2024")
            + "; RFI " + D.kept("RFI number", "112") + "; Submittal " + D.kept("submittal", "08 71 00-003"),
            "Schedule of values: Division " + D.kept("CSI section", "03 30 00") + " cast-in-place concrete "
            + D.kept("amount", "$214,500.00"),
            "Division " + D.kept("CSI section", "07 54 00") + " TPO roofing " + D.kept("amount", "$96,200.00")
            + "   Division " + D.kept("CSI section", "26 05 19") + " " + D.kept("amount", "$41,880.00"),
            f"Contractor's project manager: {pm}, office " + D.secret("phone", "(512) 555-0147")
            + " " + D.kept("phone extension", "ext. 22"),
            "Notary: commission no. " + D.kept("commission number", "13044782") + ", expires "
            + D.kept("date", "2027-08-31"),
            "Lien release from " + D.kept("PO number", "PO 4500018833") + "; invoice " + D.kept("invoice number", "18833-07")]
    for i, ln in enumerate(rows):
        t(40, 70 + i * 18, ln, 9)
    D.save(path)
    return D


def injury_report(path):
    D = Doc("injury")
    t = D.text
    n = D.person()
    doc_ph = D.secret("phone", "919-555-0166")
    left = [("1) Full name", n), ("2) Street", D.secret("street address", f"{RNG.randint(10, 9999)} Juniper Court")),
            ("   City, State, ZIP", D.secret("city/state/ZIP", "Madison, WI 53703")),
            ("3) Date of birth", D.secret("DOB", f"{RNG.randint(1, 12):02d}-{RNG.randint(1, 28):02d}-19{RNG.randint(60, 99)}")),
            ("4) Date hired", D.kept("hire date", "03/11/2019")),
            ("5) Date of injury", D.kept("injury date", "05/02/2024")),
            ("6) Time began work", D.kept("time", "7:00")),
            ("7) Physician phone", doc_ph),
            ("8) Employee's SSN", D.secret("SSN", ssn())),
            ("9) Case number from the log", D.kept("case number", "2024-0031"))]
    for i, (lab, val) in enumerate(left):
        t(40, 70 + i * 26, lab, 7)
        t(40, 81 + i * 26, val, 10)
    t(320, 70, "Witness statement", 9)
    w = D.person()
    t(320, 84, f"{w} (cell " + D.secret("phone", "702.555.0133") + ") saw the fall", 8)
    t(320, 96, "from the scaffold at grid line " + D.kept("grid line", "C-7") + ", level " + D.kept("level", "3") + ".", 8)
    D.save(path)
    return D


def court_two(path):
    D = Doc("court2")
    t = D.text
    minor = D.person()
    t(60, 50, "SUPERIOR COURT OF THE STATE - Civil Division   No. " + D.kept("case number", "24CV00318"), 10)
    rows = ["Petitioner's TIN 12-3456789 is listed on Exhibit B.",
            f"The child, {minor}, born 1/2/2010, resides with Petitioner.",
            "Petitioner's soc. sec. no. 234-56-7891 appears on the tax return.",
            "Statements for acct. # 1234567890 and credit card 4111-1111-1111-1111 are attached.",
            "See Rule 5.2(a) and Local Rule " + D.kept("rule number", "79-5") + "; hearing on "
            + D.kept("hearing date", "08/19/2024") + " at " + D.kept("time", "9:30") + "."]
    for cat, s in (("EIN", "12-3456789"), ("DOB", "1/2/2010"), ("SSN", "234-56-7891"),
                   ("account number", "1234567890"), ("card number", "4111-1111-1111-1111")):
        D.secret(cat, s)
    for i, ln in enumerate(rows):
        t(60, 80 + i * 18, ln, 10)
    D.save(path)
    return D, minor


def patient_two(path):
    D = Doc("patient2")
    t = D.text
    n = D.person()
    rows = [f"Pt. name: {n}     Medical Record # " + D.secret("medical record number", "00482216"),
            "D.O.B. " + D.secret("DOB", "1961.07.30") + "     Policy No. " + D.secret("health plan number", "PLN-5531907"),
            "Admit: " + D.secret("patient date", "3/1/2024") + "   D/C: " + D.secret("patient date", "3/5/2024"),
            "Pt. phone " + D.secret("phone", "804-555-0182") + "  Fax " + D.secret("phone", "804-555-0183"),
            "Home: " + D.secret("street address", "52 Magnolia Terrace") + ", " + D.secret("city/state/ZIP", "Greenville, SC 29601"),
            "Implant serial " + D.secret("device serial", "ZX-77812-04"),
            "Plate: " + D.secret("license plate", "8KJR442"),
            "Results: A1c " + D.kept("lab value", "6.8") + "%, LDL " + D.kept("lab value", "131") + ", CPT "
            + D.kept("procedure code", "80053")]
    for i, ln in enumerate(rows):
        t(50, 60 + i * 18, ln, 10)
    D.save(path)
    return D


def build_heldout(work):
    packs = []
    ho = os.path.join(work, "heldout-construction")
    os.makedirs(ho)
    docs = {"onboarding.pdf": onboarding(os.path.join(ho, "onboarding.pdf")),
            "payroll-register.pdf": payroll_register(os.path.join(ho, "payroll-register.pdf")),
            "pay-application.pdf": pay_application(os.path.join(ho, "pay-application.pdf")),
            "injury-report.pdf": injury_report(os.path.join(ho, "injury-report.pdf"))}
    packs.append(dict(name="Unseen wording: construction", preset="construction-payroll",
                      files=docs, keywords=[], opts=dict(sanitize=True),
                      folder="heldout-construction"))
    hc = os.path.join(work, "heldout-court")
    os.makedirs(hc)
    D, minor = court_two(os.path.join(hc, "petition.pdf"))
    packs.append(dict(name="Unseen wording: court filing", preset="court-filing",
                      files={"petition.pdf": D}, keywords=[minor],
                      opts=dict(sanitize=True), folder="heldout-court"))
    hh = os.path.join(work, "heldout-hipaa")
    os.makedirs(hh)
    P2 = patient_two(os.path.join(hh, "patient.pdf"))
    packs.append(dict(name="Unseen wording: HIPAA", preset="hipaa-safe-harbor",
                      files={"patient.pdf": P2}, keywords=P2.names,
                      opts=dict(sanitize=True), folder="heldout-hipaa"))
    return packs


# ---- a third pack, written after every fix and run once as it came ---------------

def eligibility_form(path):
    D = Doc("eligibility")
    t = D.text
    n = D.person()
    t(40, 40, "Section 1. Employee Information and Attestation", 11)
    heads = [(40, "Last Name (Family Name)"), (200, "First Name (Given Name)"), (360, "Middle Initial"),
             (460, "Other Last Names Used")]
    for x, h in heads:
        t(x, 64, h, 6.5)
    t(40, 76, n.split()[1], 10)
    t(200, 76, n.split()[0], 10)
    t(360, 76, "J", 10)
    t(460, 76, "N/A", 10)
    heads = [(40, "Address (Street Number and Name)"), (250, "Apt. Number"), (320, "City or Town"),
             (450, "State"), (500, "ZIP Code")]
    for x, h in heads:
        t(x, 96, h, 6.5)
    num = RNG.randint(10, 9999)
    t(40, 108, D.secret("street address", f"{num} Hawthorn Boulevard"), 10)
    t(250, 108, "12", 10)
    t(320, 108, "Georgetown", 10)
    t(450, 108, "TX", 10)
    t(500, 108, D.secret("ZIP code", "78626"), 10)
    heads = [(40, "Date of Birth (mm/dd/yyyy)"), (170, "U.S. Social Security Number"),
             (330, "Employee's E-mail Address"), (480, "Employee's Telephone Number")]
    for x, h in heads:
        t(x, 128, h, 6.5)
    b = f"{RNG.randint(1, 12):02d}/{RNG.randint(1, 28):02d}/{RNG.randint(1960, 2003)}"
    t(40, 140, D.secret("DOB", b), 10)
    sn = ssn()
    t(170, 140, D.secret("SSN", " ".join(sn)), 10)
    t(330, 140, D.secret("email", email(n).replace("example.com", "example.net")), 9)
    t(480, 140, D.secret("phone", f"(804) 555-01{RNG.randint(10, 99)}"), 10)
    t(40, 170, "Employer: Northfield Builders LLC, hire date " + D.kept("hire date", "06/17/2024")
      + ", job " + D.kept("job number", "2024-118") + ", cost code " + D.kept("cost code", "01-100-5100"), 8)
    t(40, 184, "Charge to GL account " + D.kept("GL account", "5100-200") + " under "
      + D.kept("PO number", "PO 4500021177") + "; permit " + D.kept("permit number", "BP-2024-001234"), 8)
    D.save(path)
    return D


def email_printout(path):
    D = Doc("email")
    t = D.text
    a, b = D.person(), D.person()
    rows = [f"From: {a} <" + D.secret("email", email(a)) + ">",
            "Sent: Monday, " + D.kept("sent date", "June 3, 2024") + " " + D.kept("time", "9:14") + " AM",
            f"To: {b} <" + D.secret("email", email(b)) + ">",
            "Subject: RE: ACH change for Oakhurst Drywall - RFI #" + D.kept("RFI number", "45") + " / ASI-" + D.kept("ASI number", "12"),
            "",
            "Please update our remittance. Routing/Transit: " + D.secret("routing number", routing()),
            "New account no: " + D.secret("account number", f"{RNG.randint(10000, 99999)}-{RNG.randint(1000, 9999)}-{RNG.randint(1000, 9999)}"),
            "Old account ending ****" + D.kept("masked account (already masked)", "4471") + " can be closed.",
            "My cell is " + D.secret("phone", f"615-555-01{RNG.randint(10, 99)}") + " if questions; office line "
            + D.secret("phone", "615-555-0100") + " " + D.kept("phone extension", "x118") + ".",
            "Detail " + D.kept("detail reference", "5/A-501") + " shows 3/4\" plywood at grid " + D.kept("grid", "4/B")
            + ", 8/12 pitch, spec " + D.kept("CSI section", "06 16 00") + " section 2.3.1.",
            "Delivered " + D.kept("weight", "1,250") + " lbs on " + D.kept("delivery date", "5/28/24") + "; addendum "
            + D.kept("addendum", "3") + " applies."]
    for i, ln in enumerate(rows):
        t(40, 50 + i * 16, ln, 9)
    D.save(path)
    return D


def lcp_payroll(path):
    """Another certified-payroll layout: a worker list with a full-SSN
    column labelled differently, a cell-phone column, and wage lines."""
    D = Doc("lcp", landscape=True)
    t = D.text
    t(36, 34, "Certified Payroll Report - Week Ending " + D.kept("week-ending date", "06/22/2024")
      + "   Payroll #" + D.kept("payroll number", "12") + "   Prime Contract " + D.kept("contract number", "CN-88213"), 9)
    heads = [(36, "Worker"), (150, "Soc Sec No"), (225, "Cell Phone"), (305, "Craft"),
             (380, "Mon"), (410, "Tue"), (440, "Wed"), (470, "Thu"), (500, "Fri"),
             (540, "Hrs"), (580, "Base Rate"), (640, "Fringe"), (700, "Gross")]
    for x, h in heads:
        t(x, 56, h, 7.5)
    y = 72
    for i in range(12):
        n = D.person()
        hrs = [RNG.choice([8, 8, 10, 0]) for _ in range(5)]
        rate, fringe = RNG.uniform(30, 60), RNG.uniform(10, 25)
        vals = [(36, n), (150, D.secret("SSN", ssn().replace("-", " ") if i % 2 else ssn())),
                (225, D.secret("phone", phone(i))), (305, RNG.choice(CLASSES))] + \
               [(380 + 30 * k, f"{h}") for k, h in enumerate(hrs)] + \
               [(540, D.kept("hours", f"{sum(hrs)}")), (580, D.kept("rate of pay", f"{rate:.2f}")),
                (640, D.kept("fringe", f"{fringe:.2f}")), (700, D.kept("gross amount", f"{sum(hrs) * rate:,.2f}"))]
        for x, v in vals:
            t(x, y, v, 7)
        y += 15
    D.save(path)
    return D


def caption_court(path):
    D = Doc("caption")
    t = D.text
    n = D.person()
    t(60, 50, "IN THE CIRCUIT COURT      Case No. " + D.kept("case number", "2024-CA-004417"), 10)
    t(60, 74, "Party information", 10)
    rows = [("Name", n), ("DOB", D.secret("DOB", "1988-11-03")),
            ("SSN/TIN", D.secret("SSN", ssn())),
            ("Driver License", "CA D7734512"),       # not in FRCP 5.2's list
            ("Account (escrow)", D.secret("account number", "000077123456")),
            ("Hearing", D.kept("hearing date", "09/12/2024"))]
    for i, (lab, val) in enumerate(rows):
        t(60, 96 + i * 16, lab, 9)
        t(180, 96 + i * 16, val, 9)
    D.save(path)
    return D


def build_fresh(work):
    packs = []
    fr = os.path.join(work, "fresh-construction")
    os.makedirs(fr)
    docs = {"eligibility-form.pdf": eligibility_form(os.path.join(fr, "eligibility-form.pdf")),
            "email-printout.pdf": email_printout(os.path.join(fr, "email-printout.pdf")),
            "lcp-payroll.pdf": lcp_payroll(os.path.join(fr, "lcp-payroll.pdf"))}
    packs.append(dict(name="Fresh pack: construction", preset="construction-payroll",
                      files=docs, keywords=[], opts=dict(sanitize=True),
                      folder="fresh-construction"))
    fs = os.path.join(work, "fresh-scans")
    os.makedirs(fs)
    sdocs, scan_of = {}, {}
    for src, rot, skew, dpi in (("eligibility-form.pdf", 270, 3.0, 150),
                                ("email-printout.pdf", 0, -3.0, 150),
                                ("lcp-payroll.pdf", 90, 2.0, 200)):
        nm = f"scan-{src[:-4]}-rot{rot}-skew{skew}-{dpi}dpi.pdf"
        scanned(os.path.join(fr, src), os.path.join(fs, nm), rot, skew, dpi)
        sdocs[nm] = docs[src]
        scan_of[nm] = (os.path.join(fr, src), rot, skew, dpi)
    packs.append(dict(name="Scanned fresh pack read with OCR", preset="construction-payroll",
                      files=sdocs, keywords=[], opts=dict(sanitize=True, ocr=True),
                      folder="fresh-scans", scan_of=scan_of))
    fc = os.path.join(work, "fresh-court")
    os.makedirs(fc)
    packs.append(dict(name="Fresh pack: court filing", preset="court-filing",
                      files={"caption.pdf": caption_court(os.path.join(fc, "caption.pdf"))},
                      keywords=[], opts=dict(sanitize=True), folder="fresh-court"))
    return packs


# ---- untuned pack: written after the last fix, run once ---------------------------
# Different people's wording and layouts again. Its first run is reported as
# it came out, before anything is changed for it.

def sub_packet(path):
    """A subcontractor onboarding packet: a key/value grid in two columns."""
    D = Doc("subpacket")
    t = D.text
    owner = D.person()
    t(40, 40, "SUBCONTRACTOR QUALIFICATION PACKET", 12)
    t(40, 56, "Project: Lakeside Clinic Renovation   Bid package " +
      D.kept("CSI section", "09 29 00") + "   Invoice ref " + D.kept("invoice number", "INV-2024-0917"), 8)
    rows = [("Legal company name", "Harbor Point Interiors LLC", None),
            ("FEIN", ein(), "EIN"),
            ("Principal / owner", owner, None),
            ("Owner SSN (for personal guaranty)", ssn(), "SSN"),
            ("Owner home", street() + ", " + cityline(), "street address"),
            ("Owner mobile", phone(1), "phone"),
            ("Owner e-mail", email(owner).replace("example.com", "example.org"), "email"),
            ("Bank ABA", routing(), "routing number"),
            ("Operating acct.", account(), "account number"),
            ("Contract value", money(), "keep:contract value"),
            ("Retainage", "10%", None),
            ("License (contractor)", "CSLB " + str(RNG.randint(700000, 999999)), "keep:contractor license"),
            ("Start date", "08/05/2024", "keep:start date")]
    y = 84
    for lab, val, cat in rows:
        t(40, y, lab, 8)
        if cat and cat.startswith("keep:"):
            val = D.kept(cat[5:], val)
        elif cat:
            val = D.secret(cat, val)
        t(230, y, val, 9)
        y += 17
    t(40, y + 10, "Office main line (312) 555-0100 ext. 2207; insurance policy GL-" +
      D.kept("policy number", str(RNG.randint(1000000, 9999999))) + "; PO " +
      D.kept("PO number", str(RNG.randint(70000, 79999)) + "-22"), 8)
    D.save(path)
    return D


def weekly_payroll(path):
    """A certified weekly payroll in another layout: the SSN gets its own
    column headed "Social Security No.", the address under the name."""
    D = Doc("weekly", landscape=True)
    t = D.text
    t(30, 30, "CERTIFIED WEEKLY PAYROLL   Contractor: Granite Ridge Concrete Inc.   "
      "Week ending " + D.kept("week ending", "09/14/2024") + "   Payroll no. " +
      D.kept("payroll number", "17"), 9)
    t(30, 44, "Project: Route 9 Bridge Deck   Contract " + D.kept("contract number", "DOT-24-0581") +
      "   Spec " + D.kept("CSI section", "03 30 00"), 8)
    heads = [(30, "Worker / Address"), (210, "Social Security No."), (310, "Craft"),
             (390, "Hrs"), (430, "Rate"), (480, "Gross"), (540, "Check #"), (600, "Net")]
    for x, h in heads:
        t(x, 70, h, 7)
    y = 88
    for i in range(7):
        n = D.person()
        t(30, y, n, 8)
        t(30, y + 10, D.secret("street address", street()) + ", " + D.secret("city/state/ZIP", cityline()), 6.5)
        t(210, y, D.secret("SSN", ssn()), 8)
        t(310, y, RNG.choice(CLASSES), 8)
        t(390, y, D.kept("hours", f"{RNG.randint(32, 45)}.{RNG.choice([0, 5])}"), 8)
        t(430, y, D.kept("rate", f"{RNG.randint(28, 71)}.{RNG.randint(10, 99)}"), 8)
        t(480, y, D.kept("gross", f"{RNG.randint(1100, 3200):,}.{RNG.randint(10, 99)}"), 8)
        t(540, y, D.kept("check number", str(RNG.randint(20100, 20999))), 8)
        t(600, y, D.kept("net", f"{RNG.randint(800, 2500):,}.{RNG.randint(10, 99)}"), 8)
        y += 26
    D.save(path)
    return D


def wire_form(path):
    """Wire / payment instructions on a vendor's letterhead, in sentences
    and a short table."""
    D = Doc("wire")
    t = D.text
    t(40, 40, "Payment Instructions - please update your vendor file", 11)
    contact = D.person()
    t(40, 64, "For invoices on job " + D.kept("job number", "24-0613") + " (PO " +
      D.kept("PO number", "88213") + "), remit by ACH or wire only.", 9)
    t(40, 84, "Beneficiary: Cobalt Mechanical Services", 9)
    t(40, 98, "ABA routing no. " + D.secret("routing number", routing()) + "   Beneficiary account no. " +
      D.secret("account number", account()), 9)
    t(40, 112, "Reference: invoice " + D.kept("invoice number", "CM-30417") + ", amount " +
      D.kept("amount", money()), 9)
    t(40, 136, "Questions? Call " + contact + " directly at " + D.secret("phone", phone(2)) +
      " or write to " + D.secret("email", email(contact)) + ".", 9)
    t(40, 150, "Our accounting desk is (415) 555-0130, ext. 18. Remittance date " +
      D.kept("remittance date", "10/01/2024") + ".", 9)
    t(40, 176, "Authorized signer date of birth (bank KYC): " + D.secret("DOB", dob(2)), 9)
    D.save(path)
    return D


def garnishment(path):
    """A court order: party data in sentences, last 4 and year kept."""
    D = Doc("garnish")
    t = D.text
    t(60, 50, "SUPERIOR COURT OF THE STATE   Case " + D.kept("case number", "24-CV-07719"), 10)
    t(60, 70, "ORDER FOR WAGE GARNISHMENT (filed " + D.kept("filed date", "07/22/2024") + ")", 10)
    debtor = D.person()
    t(60, 96, f"Judgment debtor {debtor}, born " + D.secret("DOB", dob(0)) + ", Social Security", 9)
    t(60, 110, "No. " + D.secret("SSN", ssn()) + ", employed by Granite Ridge Concrete Inc., is ordered", 9)
    t(60, 124, "to pay from deposit account " + D.secret("account number", account()) + " under 28 U.S.C. "
      + D.kept("statute section", "1746") + ".", 9)
    t(60, 146, "Hearing set for " + D.kept("hearing date", "11/04/2024") + " in Dept. " +
      D.kept("department", "14") + ".", 9)
    D.save(path)
    return D


def build_untuned(work):
    packs = []
    un = os.path.join(work, "untuned-construction")
    os.makedirs(un)
    docs = {"sub-packet.pdf": sub_packet(os.path.join(un, "sub-packet.pdf")),
            "weekly-payroll.pdf": weekly_payroll(os.path.join(un, "weekly-payroll.pdf")),
            "wire-form.pdf": wire_form(os.path.join(un, "wire-form.pdf"))}
    packs.append(dict(name="Untuned pack: construction", preset="construction-payroll",
                      files=docs, keywords=[], opts=dict(sanitize=True),
                      folder="untuned-construction"))
    us = os.path.join(work, "untuned-scans")
    os.makedirs(us)
    sdocs, scan_of = {}, {}
    for src, rot, skew, dpi in (("sub-packet.pdf", 0, 2.0, 200),
                                ("weekly-payroll.pdf", 90, -1.5, 200),
                                ("wire-form.pdf", 180, 1.0, 150)):
        nm = f"scan-{src[:-4]}-rot{rot}-skew{skew}-{dpi}dpi.pdf"
        scanned(os.path.join(un, src), os.path.join(us, nm), rot, skew, dpi)
        sdocs[nm] = docs[src]
        scan_of[nm] = (os.path.join(un, src), rot, skew, dpi)
    packs.append(dict(name="Scanned untuned pack read with OCR", preset="construction-payroll",
                      files=sdocs, keywords=[], opts=dict(sanitize=True, ocr=True),
                      folder="untuned-scans", scan_of=scan_of))
    uc = os.path.join(work, "untuned-court")
    os.makedirs(uc)
    packs.append(dict(name="Untuned pack: court filing", preset="court-filing",
                      files={"garnishment.pdf": garnishment(os.path.join(uc, "garnishment.pdf"))},
                      keywords=[], opts=dict(sanitize=True), folder="untuned-court"))
    return packs


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
