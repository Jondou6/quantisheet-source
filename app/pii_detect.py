"""Finding personal information on a page, for Batch Compliance & Redaction.

One finder for the desktop, the command line and the web version (it is
plain Python on PyMuPDF, so it runs in Pyodide too).

How it reads a page: every character of the page (rawdict) goes into one
string, line by line, with a map back to each character's box. The
patterns run on the whole page, so a match can cross a line break, and a
second copy of the string joins words hyphenated at the end of a line
("Smi-" / "thers") and numbers broken after a dash.

Structured numbers are checked before they are taken: card numbers by
their check digit (Luhn), bank routing numbers by the ABA checksum, VINs
by their check digit, SSNs and EINs by the number ranges that are never
issued. Numbers that look like anything (a bare 9 digits, an account
number, a date of birth, a licence number) are only taken when a label
says what they are: written just before them ("DOB: 05/06/1982"), to the
left on the same row, or above them in a table column ("SOCIAL SECURITY
NUMBER" over a column of numbers).

`keep` (court filing, FRCP 5.2): SSNs, taxpayer IDs, account and card
numbers keep their last four digits, dates of birth their year; only the
rest is covered.

What it can't find: names (give them as words), photographs, signatures
and other pictures, and text drawn as shapes instead of letters.
"""
import re

import pymupdf as fitz

# ---- checks on the numbers ------------------------------------------------------


def digits(s):
    return "".join(c for c in str(s) if c.isdigit())


def luhn_ok(s):
    d = [int(c) for c in digits(s)]
    if not 13 <= len(d) <= 19:
        return False
    total = 0
    for i, n in enumerate(reversed(d)):
        if i % 2:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


def card_ok(s):
    d = digits(s)
    return luhn_ok(d) and d[0] in "23456"


def ssn_ok(s):
    d = digits(s)
    if len(d) != 9:
        return False
    area, group, serial = d[:3], d[3:5], d[5:]
    return area not in ("000", "666") and group != "00" and serial != "0000"


# the prefixes the IRS assigns (an EIN never starts with 00, 07-09, 17-19...)
_EIN_PREFIX = {f"{n:02d}" for n in (
    list(range(1, 7)) + list(range(10, 17)) + list(range(20, 28)) +
    list(range(30, 49)) + list(range(50, 69)) + list(range(71, 78)) +
    list(range(80, 89)) + list(range(90, 96)) + [98, 99])}


def ein_ok(s):
    d = digits(s)
    return len(d) == 9 and d[:2] in _EIN_PREFIX and d[2:] != "0000000"


def tin_ok(s):
    return ssn_ok(s) or ein_ok(s)


def aba_ok(s):
    d = digits(s)
    if len(d) != 9 or d == "000000000":
        return False
    p = int(d[:2])
    if not (0 <= p <= 12 or 21 <= p <= 32 or 61 <= p <= 72 or p == 80):
        return False
    w = (3, 7, 1) * 3
    return sum(int(c) * k for c, k in zip(d, w)) % 10 == 0


_VIN_VAL = dict(zip("ABCDEFGHJKLMNPRSTUVWXYZ",
                    (1, 2, 3, 4, 5, 6, 7, 8, 1, 2, 3, 4, 5, 7, 9, 2, 3, 4, 5,
                     6, 7, 8, 9)))
_VIN_W = (8, 7, 6, 5, 4, 3, 2, 10, 0, 9, 8, 7, 6, 5, 4, 3, 2)


def vin_ok(s):
    s = s.upper()
    if len(s) != 17 or not re.fullmatch(r"[A-HJ-NPR-Z0-9]{17}", s):
        return False
    if not re.search(r"\d", s) or not re.search(r"[A-Z]", s):
        return False
    total = sum((int(c) if c.isdigit() else _VIN_VAL[c]) * w
                for c, w in zip(s, _VIN_W))
    check = "X" if total % 11 == 10 else str(total % 11)
    return s[8] == check


def iban_ok(s):
    s = re.sub(r"\s", "", s).upper()
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{11,30}", s):
        return False
    n = "".join(str(int(c, 36)) for c in s[4:] + s[:4])
    return int(n) % 97 == 1


def ipv4_ok(s):
    parts = s.split(".")
    return len(parts) == 4 and all(p.isdigit() and int(p) <= 255 and
                                   (p == "0" or not p.startswith("0"))
                                   for p in parts)


def has_digit(s):
    return any(c.isdigit() for c in s)


def n_digits(lo, hi):
    return lambda s: lo <= len(digits(s)) <= hi


# ---- the patterns ---------------------------------------------------------------

_MON = (r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|"
        r"July?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|"
        r"Dec(?:ember)?)\.?")
DATE = (r"(?:\d{1,2}\s?[/.\-]\s?\d{1,2}\s?[/.\-]\s?(?:\d{4}|\d{2})(?!\d)"
        r"|\d{4}[/.\-]\d{1,2}[/.\-]\d{1,2}(?!\d)"
        rf"|{_MON}\s\d{{1,2}}(?:st|nd|rd|th)?,?\s\d{{4}}"
        rf"|\d{{1,2}}(?:st|nd|rd|th)?\s{_MON},?\s\d{{4}})")
_NUM = r"(?:\s?(?:number|num\.?|no\.?|#)\s?)?"
# between a label and its value: punctuation, "number", a line break
_GAP = re.compile(r"[\s:#.\-–=()\[\]]*(?:\([^()\n]{1,25}\)[\s:#.\-=]*)?"
                  r"(?:(?:number|num|no|nr)\.?)?"
                  r"[\s:#.\-–=()\[\]]*(?:(?:is|was|are|were|of|on|reads|"
                  r"listed as|given as|shown as)\s+)?[\s:#\-–=]*\Z", re.I)
# a value with one of these just before it is a business number, not personal
_BUSINESS = re.compile(
    r"\b(?:P\.?\s?O|purchase order|order|invoice|inv|job|project|proj|"
    r"contract|permit|bid|spec(?:ification)?|section|work order|w\.?o|"
    r"check|cheque|ref(?:erence)?|change order|rfi|submittal|drawing|"
    r"dwg|sheet|item|line|lot|batch|ticket|quote|estimate|cost code|"
    r"phase|task|claim|case|docket|file|matter|bond|naic|dir|cslb)\b"
    r"[\s:#.\-]*(?:number|no\.?|#)?[\s:#.\-]*\Z", re.I)


class Pattern:
    """`value`: the regex of the thing itself (one group-free alternation).
    `check`: a test the matched text must pass. `labels`: a regex of the
    words that say what a value is; with `labeled_only`, a value is taken
    only next to (or under) a label. `keep`: "last4" or "year" when court
    filing keeps part of it."""

    def __init__(self, name, value, check=None, labels=None,
                 labeled_only=False, keep=None, flags=re.I, business=False,
                 bare=None):
        self.name = name
        self.value = re.compile(rf"(?<![\w@/])(?:{value})(?![\w@])", flags)
        self.check = check
        self.labels = re.compile(labels, re.I) if labels else None
        self.labeled_only = labeled_only
        self.keep = keep
        self.business = business      # skip values right after "PO", "Job"
        # a looser form of the value only taken next to a label (a bare 9
        # digits for an SSN, digits in separate boxes)
        self.bare = re.compile(rf"(?<![\w@/])(?:{bare})(?![\w@])", flags) \
            if bare else None


_DIGITS9 = r"\d(?:[ \t]?\d){8}"            # 9 digits, maybe one per box
# a number written one digit per box (a W-9): digits on separate lines,
# with the dashes in boxes of their own
_BOXED9 = r"\d(?:\s?[-–]?\s?\d){8}"
_SSN_LABEL = (r"\b(?:SSN|S\.S\.N\.?|SS\s?#|SS\s?No\.?|social\s+security"
              r"(?:\s+(?:number|no\.?|#))?|soc\.?\s?sec\.?(?:\s?(?:no\.?|#))?"
              r"|ITIN|individual\s+taxpayer\s+identification(?:\s+number)?)")
_TIN_LABEL = (r"\b(?:EIN|E\.I\.N\.?|FEIN|employer\s+identification"
              r"(?:\s+(?:number|no\.?))?|federal\s+(?:tax|employer)\s+"
              r"(?:id(?:entification)?)(?:\s+(?:number|no\.?|#))?|tax\s?(?:payer\s)?"
              r"id(?:entification)?(?:\s+(?:number|no\.?|#))?|TIN|taxpayer\s+"
              r"identification\s+number)")
_ROUTING_LABEL = (r"\b(?:routing|ABA|RTN|R/T|transit)(?:\s+(?:number|no\.?"
                  r"|#|code))?|⑆")
_ACCOUNT_LABEL = (r"(?<!GL )(?<!G/L )(?<!ledger )(?<!expense )(?<!cost )"
                  r"(?<!revenue )(?<!budget )"
                  r"\b(?:(?:bank|checking|savings|deposit|financial|"
                  r"debit)\s+)?(?:account|acct\.?|a/c)(?!\s*(?:name|holder|"
                  r"type|title|payable|receivable|manager|rep|executive|"
                  r"owner|code|class))(?:\s+(?:number|no\.?|#))?|\bIBAN\b")
_DOB_LABEL = (r"\b(?:DOB|D\.O\.B\.?|date\s+of\s+birth|birth\s?date|"
              r"birthday|born(?:\s+on)?)")
_PATIENT_DATE_LABEL = (_DOB_LABEL + r"|\b(?:admi(?:ssion|tted|t)|discharge[d]?"
                       r"|death|died|deceased|date\s+of\s+(?:service|death|"
                       r"admission|discharge|visit|surgery|procedure)|DOS|"
                       r"service\s+date|visit\s+date|surgery\s+date|"
                       r"procedure\s+date|expired|D/C|DOD|DOA)(?:\s+date)?")
_ID_LABEL = (r"\b(?:driver'?s?\s+licen[cs]e|drivers?\s+lic\.?|D\.?L\.?\s?#|"
             r"DLN|D/L|(?:state|government|govt|photo)\s+ID|passport|"
             r"alien\s+(?:registration\s+)?(?:number|no\.?|#)|A-number)"
             r"(?:\s+(?:number|no\.?|#))?")
_MEDICAL_LABEL = (r"\b(?:MRN|medical\s+record(?:\s+(?:number|no\.?|#))?|"
                  r"chart\s+(?:number|no\.?|#)|patient\s+(?:id|number|no\.?|"
                  r"#|account)|(?:member|subscriber|beneficiary|insured|"
                  r"enrollee)\s+(?:id|number|no\.?|#)|health\s+plan\s+(?:id|"
                  r"number|no\.?|#)|group\s+(?:number|no\.?|#)|"
                  r"policy\s+(?:number|no\.?|#)|medicare\s+(?:id|number|no\.?"
                  r"|#)|medicaid\s+(?:id|number|no\.?|#)|MBI|HICN)")
_CERT_LABEL = (r"\b(?:(?:professional|medical|nursing|state|occupational)\s+)?"
               r"(?:licen[cs]e|certificate|certification|cert\.?|"
               r"registration)\s+(?:number|no\.?|#)|\bDEA\s+(?:number|no\.?|#)?")
_PLATE_LABEL = (r"\b(?:licen[cs]e\s+plate|plate\s+(?:number|no\.?|#)|"
                r"tag\s+(?:number|no\.?|#)|registration\s+plate|"
                r"plate(?=\s*[:#])|tag(?=\s*[:#]))")
_SERIAL_LABEL = (r"\b(?:serial(?:\s+(?:number|no\.?|#))?|S/N|SN\s?#|device\s+"
                 r"(?:id|identifier|serial)|UDI|IMEI|MAC\s+address)")
_PHONE_LABEL = (r"\b(?:phone|tel(?:ephone)?|cell(?:ular)?|mobile|fax|ph)"
                r"(?:\s+(?:number|no\.?|#))?")
_STATES = (r"(?:AL|AK|AZ|AR|CA|CO|CT|DE|DC|FL|GA|HI|ID|IL|IN|IA|KS|KY|LA|ME|"
           r"MD|MA|MI|MN|MS|MO|MT|NE|NV|NH|NJ|NM|NY|NC|ND|OH|OK|OR|PA|RI|SC|"
           r"SD|TN|TX|UT|VT|VA|WA|WV|WI|WY|PR|GU|VI)")
_STREET = (r"(?:Street|St|Avenue|Ave|Road|Rd|Drive|Dr|Lane|Ln|Court|Ct|"
           r"Boulevard|Blvd|Way|Place|Pl|Circle|Cir|Terrace|Ter|Parkway|Pkwy|"
           r"Highway|Hwy|Trail|Trl|Square|Sq|Loop|Run|Pike|Alley|Aly|Row|"
           r"Crossing|Xing|Point|Pt|Ridge|Path|Walk|Commons|Heights|Hts)")
_ADDRESS = (rf"(?:\d{{1,6}}[A-Z]?(?:\s(?:[NSEW]|North|South|East|West)\.?)?"
            rf"(?:\s(?:[A-Z][A-Za-z'\-]+|\d{{1,3}}(?:st|nd|rd|th)))"
            rf"{{1,4}}\s{_STREET}\.?"
            rf"(?:\s(?:[NSEW]{{1,2}}|North|South|East|West)\.?)?"
            rf"(?:,?\s(?:Apt|Apartment|Unit|Suite|Ste|Fl|Floor|Rm|Room|#)"
            rf"\.?\s?#?[A-Z0-9\-]+)?"
            rf"(?:,?\s+(?:[A-Z][A-Za-z.'\-]+\s){{0,3}}[A-Z][A-Za-z.'\-]+,?\s"
            rf"{_STATES}\.?\s\d{{5}}(?:-\d{{4}})?)?"
            rf"|P\.?\s?O\.?\s?Box\s\d{{1,6}}"
            rf"|(?:[A-Z][A-Za-z.'\-]+\s){{0,3}}[A-Z][A-Za-z.'\-]+,\s?{_STATES}"
            rf"\.?\s\d{{5}}(?:-\d{{4}})?)")

# (the account is the number after the routing number, whatever the on-us
# symbol after it came out as: C, ⑈, or an OCR guess such as "¢c")
_MICR = re.compile(r"[A⑆]\s?(?P<r>\d{9})\s?[A⑆]\s*(?P<a>\d[\d\- ]{2,16}\d)?")

PATTERNS = {}
# columns covered whole on a page read by OCR (Finder.column_areas)
_LONG_DIGITS = re.compile(r"\d{3}")
# what is left of a value OCR couldn't read whole: two digits or a month
_LEFT_VALUE = re.compile(rf"\d\s?\d|\b{_MON}\b", re.I)
# numbers OCR can't read when written one digit per box (a W-9's TIN boxes)
_BOXED = {"SSNs", "Taxpayer IDs (EIN, TIN)", "Bank routing numbers",
          "Bank account numbers"}
_SWEEP = {"SSNs", "Taxpayer IDs (EIN, TIN)", "Bank routing numbers",
          "Bank account numbers", "Driver's license and ID numbers",
          "Dates of birth", "Phone numbers", "Street addresses",
          "Patient dates (birth, admission, discharge, death)",
          "Medical record and health plan numbers"}


def _add(p):
    PATTERNS[p.name] = p


_add(Pattern("SSNs", r"\d{3}[-–]\d{2}[-–]\d{4}|\d{3}\s\d{2}\s\d{4}",
             check=ssn_ok, labels=_SSN_LABEL, keep="last4",
             bare=_BOXED9))
_add(Pattern("Taxpayer IDs (EIN, TIN)", r"\d{2}[-–]\d{7}", check=ein_ok,
             labels=_TIN_LABEL, keep="last4", business=True,
             bare=_BOXED9))
_add(Pattern("Bank routing numbers", r"\d{9}", check=aba_ok,
             labels=_ROUTING_LABEL, labeled_only=True, bare=_DIGITS9))
_add(Pattern("Bank account numbers",
             r"[A-Z]{2}\d{2}(?:\s?[A-Z0-9]{4}){2,7}(?:\s?[A-Z0-9]{1,3})?",
             check=iban_ok, labels=_ACCOUNT_LABEL, keep="last4",
             business=True,
             bare=r"\d(?:[ \-]?\d){4,16}|[A-Z]{2}\d{2}(?:\s?[A-Z0-9]{4}){2,7}"
             r"(?:\s?[A-Z0-9]{1,3})?"))
_add(Pattern("Credit card numbers", r"\d(?:[ \-]?\d){12,18}", check=card_ok,
             keep="last4"))
_add(Pattern("Driver's license and ID numbers", r"(?!)", labels=_ID_LABEL,
             labeled_only=True, business=True,
             bare=rf"(?:{_STATES}\s)?(?=[A-Z0-9\-]*\d)[A-Z0-9][A-Z0-9\-]{{3,18}}"
             r"[A-Z0-9]"))
_add(Pattern("Dates of birth", r"(?!)", labels=_DOB_LABEL, labeled_only=True,
             keep="year", bare=DATE))
_add(Pattern("Phone numbers",
             r"(?:\+?1[\s.\-]?)?(?:\(\d{3}\)\s?|\d{3}[\s.\-])\d{3}[\s.\-]\d{4}"
             r"|\+\d{1,3}[\s.\-]?\d(?:[\s.\-]?\d){6,13}",
             labels=_PHONE_LABEL, check=n_digits(7, 17),
             bare=r"\d{10}|\d{3}[\s.\-]\d{4}"))
_add(Pattern("Email addresses", r"[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)+"))
_add(Pattern("Street addresses", _ADDRESS, flags=0,
             labels=r"\b(?:ZIP(?:\s?code)?|postal\s+code|zip\+4|(?:home|"
             r"street|mailing|residential|residence|employee'?s?)\s+address)",
             bare=r"\d{5}(?:-\d{4})?"))
# HIPAA Safe Harbor's other identifiers
_add(Pattern("Patient dates (birth, admission, discharge, death)", r"(?!)",
             labels=_PATIENT_DATE_LABEL, labeled_only=True, keep="year",
             bare=DATE))
_add(Pattern("Medical record and health plan numbers", r"(?!)",
             labels=_MEDICAL_LABEL, labeled_only=True,
             bare=r"(?=[A-Z0-9\-]*\d)[A-Z0-9][A-Z0-9\-]{3,18}[A-Z0-9]"))
_add(Pattern("Certificate and license numbers", r"(?!)", labels=_CERT_LABEL,
             labeled_only=True,
             bare=r"(?=[A-Z0-9\-]*\d)[A-Z0-9][A-Z0-9\-]{2,18}[A-Z0-9]"))
_add(Pattern("Vehicle IDs and plates", r"[A-HJ-NPR-Z0-9]{17}", check=vin_ok,
             labels=_PLATE_LABEL,
             bare=r"(?=[A-Z0-9\- ]*\d)[A-Z0-9][A-Z0-9\- ]{1,7}[A-Z0-9]"))
_add(Pattern("Device serial numbers", r"(?!)", labels=_SERIAL_LABEL,
             labeled_only=True,
             bare=r"(?=[A-Z0-9\-:]*\d)[A-Z0-9][A-Z0-9\-:]{3,30}[A-Z0-9]"))
_add(Pattern("Web addresses (URLs)",
             r"(?:https?://|www\.)[^\s<>\"'()]+[^\s<>\"'().,;:!?]"))
_add(Pattern("IP addresses",
             r"(?:\d{1,3}\.){3}\d{1,3}|(?:[0-9A-F]{1,4}:){7}[0-9A-F]{1,4}"
             r"|(?:[0-9A-F]{1,4}:){1,6}:(?:[0-9A-F]{1,4}:?){1,6}",
             check=lambda s: ipv4_ok(s) if "." in s else s.count(":") >= 2))
# the plain date pattern (every date, not only birth dates)
_add(Pattern("Dates", DATE))

ALIASES = {
    "ssn": "SSNs", "ssns": "SSNs", "itin": "SSNs",
    "ein": "Taxpayer IDs (EIN, TIN)", "tin": "Taxpayer IDs (EIN, TIN)",
    "routing": "Bank routing numbers", "aba": "Bank routing numbers",
    "account": "Bank account numbers", "bank": "Bank account numbers",
    "card": "Credit card numbers", "credit": "Credit card numbers",
    "license": "Driver's license and ID numbers",
    "dl": "Driver's license and ID numbers",
    "id": "Driver's license and ID numbers",
    "dob": "Dates of birth", "birth": "Dates of birth",
    "phone": "Phone numbers", "fax": "Phone numbers",
    "email": "Email addresses", "address": "Street addresses",
    "patient-dates": "Patient dates (birth, admission, discharge, death)",
    "mrn": "Medical record and health plan numbers",
    "plan": "Medical record and health plan numbers",
    "certificate": "Certificate and license numbers",
    "vin": "Vehicle IDs and plates", "vehicle": "Vehicle IDs and plates",
    "serial": "Device serial numbers", "device": "Device serial numbers",
    "url": "Web addresses (URLs)", "ip": "IP addresses",
    "date": "Dates", "dates": "Dates",
}

# ---- presets --------------------------------------------------------------------

_CORE = ["SSNs", "Taxpayer IDs (EIN, TIN)", "Bank routing numbers",
         "Bank account numbers", "Credit card numbers",
         "Driver's license and ID numbers", "Dates of birth"]

PRESETS = {
    "construction-payroll": dict(
        title="Construction payroll and vendor files (WH-347, W-9, COI, "
              "lien waivers, ACH)",
        patterns=_CORE + ["Phone numbers", "Email addresses",
                          "Street addresses"],
        keep_partial=False),
    "court-filing": dict(
        title="Court filing (FRCP 5.2): last 4 of SSNs, taxpayer IDs and "
              "account numbers, year of birth",
        patterns=["SSNs", "Taxpayer IDs (EIN, TIN)", "Bank account numbers",
                  "Credit card numbers", "Dates of birth"],
        keep_partial=True),
    "hipaa-safe-harbor": dict(
        title="HIPAA Safe Harbor (the identifiers that can be found "
              "automatically)",
        patterns=["Street addresses",
                  "Patient dates (birth, admission, discharge, death)",
                  "Phone numbers", "Email addresses", "SSNs",
                  "Medical record and health plan numbers",
                  "Bank account numbers", "Credit card numbers",
                  "Certificate and license numbers",
                  "Driver's license and ID numbers",
                  "Vehicle IDs and plates", "Device serial numbers",
                  "Web addresses (URLs)", "IP addresses"],
        keep_partial=False),
    "public-records": dict(
        title="Public records release (FOIA and state open records: "
              "personal privacy)",
        patterns=_CORE + ["Phone numbers", "Email addresses",
                          "Street addresses"],
        keep_partial=False),
}


def preset(name):
    key = str(name or "").strip().lower().replace(" ", "-").replace("_", "-")
    key = {"construction": "construction-payroll", "payroll":
           "construction-payroll", "court": "court-filing", "frcp":
           "court-filing", "hipaa": "hipaa-safe-harbor", "foia":
           "public-records", "public": "public-records"}.get(key, key)
    if key not in PRESETS:
        raise ValueError(f"unknown preset {name!r}; use one of: "
                         + ", ".join(PRESETS))
    return key, PRESETS[key]


def pattern_name(name):
    n = str(name).strip()
    if n in PATTERNS:
        return n
    low = n.lower()
    for k in PATTERNS:
        if k.lower() == low:
            return k
    if low in ALIASES:
        return ALIASES[low]
    raise ValueError(f"unknown pattern {name!r}; use one of: "
                     + ", ".join(PATTERNS))


# ---- reading a page -------------------------------------------------------------

# letters that read the same (curly quotes, long dashes, odd spaces), one
# for one so the map back to the page stays right
_SAME = {"\u2019": "'", "\u2018": "'", "\u00b4": "'", "`": "'",
         "\u2014": "-", "\u2013": "-", "\u2212": "-", "\u2010": "-",
         "\u2011": "-", "\u00a0": " ", "\u2009": " ", "\u202f": " "}


class PageText:
    """A page's characters as one string (lines joined by "\\n") with each
    character's box, and `joined`: the same with line-end hyphens joined.
    `keep(ch)`: which characters to take (all when None)."""

    def __init__(self, page, keep=None):
        self.chars = []                 # (char, Rect, line number)
        # the same boxes as the page is seen (a page turned 90 or 180
        # degrees reads in its own direction): labels and values are
        # matched up in these; the redaction uses self.chars' boxes
        self.disp = []
        try:
            view = page.rotation_matrix
        except Exception:                                 # noqa: BLE001
            view = fitz.Identity
        self.unview = ~view
        self.line_rects = []            # as the page is seen
        self.line_start = []            # where each line starts in text
        text = []
        try:
            raw = page.get_text("rawdict")
        except Exception:                                 # noqa: BLE001
            raw = {"blocks": []}
        ln = 0
        for block in raw.get("blocks", []):
            for line in block.get("lines", []):
                chars = [c for s in line.get("spans", [])
                         for c in s.get("chars", [])]
                if keep is not None:
                    chars = [c for c in chars if keep(fitz.Rect(c["bbox"]))]
                if not chars:
                    continue
                for c in chars:
                    ch = _SAME.get(c["c"], c["c"])
                    self.chars.append((ch, fitz.Rect(c["bbox"]), ln))
                    self.disp.append((fitz.Rect(c["bbox"]) * view).normalize())
                    text.append(ch)
                first = len(self.disp) - len(chars)
                r = fitz.Rect(self.disp[first])
                for d in self.disp[first + 1:]:
                    r |= d
                self.line_rects.append(r)
                self.line_start.append(len(text) - len(chars))
                self.chars.append(("\n", None, ln))
                self.disp.append(None)
                text.append("\n")
                ln += 1
        self.text = "".join(text)
        # the joined copy and its map back to self.text
        j, jmap = [], []
        t = self.text
        i = 0
        while i < len(t):
            c = t[i]
            if c in "-\u00ad" and i + 1 < len(t) and t[i + 1] == "\n" and \
                    i > 0 and i + 2 < len(t):
                a, b = t[i - 1], t[i + 2]
                if a.isalpha() and b.isalpha() and b.islower():
                    i += 2                                # "Smi-\nthers"
                    continue
                if a.isdigit() and b.isdigit():
                    j.append(c)                           # "45-\n6789"
                    jmap.append(i)
                    i += 2
                    continue
            j.append(c)
            jmap.append(i)
            i += 1
        self.joined = "".join(j)
        self.jmap = jmap

    def rects(self, start, end, pad=(0, 0)):
        """Boxes (one per line) over self.text[start:end], `pad` (x, y)
        points bigger, but never reaching into a letter of another line
        (lines set close together: a box that touched the line above
        would take its letters too)."""
        # worked out as the page is seen (lines stack up and down there,
        # whatever the page's rotation), then turned back
        by_line = {}
        for (c, _r, ln), r in zip(self.chars[start:end], self.disp[start:end]):
            if r is None or not c.strip():
                continue
            if ln in by_line:
                by_line[ln] |= r
            else:
                by_line[ln] = fitz.Rect(r)
        out = []
        px, py = pad
        for ln, r in by_line.items():
            box = fitz.Rect(r.x0 - px, r.y0 - py, r.x1 + px, r.y1 + py)
            mid = (r.y0 + r.y1) / 2
            for (c, _r, cl), cr in zip(self.chars, self.disp):
                if cr is None or cl == ln or not c.strip() or \
                        not box.intersects(cr):
                    continue
                if cr.x1 <= box.x0 or cr.x0 >= box.x1:
                    continue
                if (cr.y0 + cr.y1) / 2 < mid:
                    box.y0 = max(box.y0, min(cr.y1, mid - 0.25 * r.height))
                else:
                    box.y1 = min(box.y1, max(cr.y0, mid + 0.25 * r.height))
            out.append((box * self.unview).normalize())
        return out

    def beside(self, lb, boxes):
        """The value nearest to the right of label box `lb` on its row,
        with nothing but punctuation between them."""
        best = None
        for key, vb in boxes.items():
            mid = (vb.y0 + vb.y1) / 2
            # a scan skewed a few degrees lifts or drops a value set far
            # to the right of its label
            tol = 2 + 0.06 * max(0, vb.x0 - lb.x1)
            if not (lb.y0 - tol <= mid <= lb.y1 + tol and vb.x0 >= lb.x1 - 1
                    and vb.x0 - lb.x1 <= 220):
                continue
            # the nearest on the label's own line first, then the closest
            score = abs(mid - (lb.y0 + lb.y1) / 2) + 0.05 * (vb.x0 - lb.x1)
            if best is None or score < best[2]:
                best = (key, vb, score)
        if best is None:
            return []
        vb = best[1]
        between = []
        for (c, _r, ln), r in zip(self.chars, self.disp):
            if r is None:
                continue
            m = (r.x0 + r.x1) / 2
            if lb.x1 + 0.5 < m < vb.x0 - 0.5 and \
                    lb.y0 - 2 <= (r.y0 + r.y1) / 2 <= lb.y1 + 2:
                between.append((m, c))
        gap = "".join(c for _, c in sorted(between))
        if _GAP.match(gap):
            return [best[0]]
        return []

    def next_line(self, ls, le, boxes, text):
        """A label that ends its line, and the value at the start of the
        line under it ("...deposited to account" / "number 9584..."): for
        text in columns, where the next line in reading order may be the
        other column's."""
        if text is not self.text or ls >= len(self.chars):
            return []
        ln = self.chars[ls][2]
        line = self.line_rects[ln]
        end = self.line_start[ln + 1] - 1 if ln + 1 < len(self.line_start) \
            else len(text)
        if text[le:end].strip(" :#.-\t"):
            return []                       # the label doesn't end its line
        out = []
        for j, r in enumerate(self.line_rects):
            if j == ln or not (line.y1 - 1 <= r.y0 <= line.y1 + 1.6 *
                               line.height):
                continue
            if r.x0 > line.x1 or r.x1 < line.x0 or abs(r.x0 - line.x0) > 30:
                continue
            st = self.line_start[j]
            for (s, e) in boxes:
                if s >= st and s - st <= 30 and _GAP.match(text[st:s]):
                    out.append((s, e))
        return out

    def under_line(self, line, boxes):
        """A value standing alone on the line right under the label's
        line (a form: "7 List account number(s) here (optional)" with the
        number under it)."""
        if line is None:
            return []
        out = []
        for key, vb in boxes.items():
            # a scan's skew can lift the value a little into the label's line
            if not (line.y1 - max(1, min(3, 0.3 * line.height)) <= vb.y0
                    <= line.y1 + 1.6 * line.height):
                continue
            if abs(vb.x0 - line.x0) > 30:
                continue                    # not lined up under the label
            between = [r for r in self.line_rects
                       if r.y0 >= line.y1 - 1 and r.y1 <= vb.y0 + 1 and
                       min(r.x1, line.x1) > max(r.x0, line.x0)]
            if between:
                continue                    # another line comes first
            mid = fitz.Point((vb.x0 + vb.x1) / 2, (vb.y0 + vb.y1) / 2)
            own = [r for r in self.line_rects if r.contains(mid)]
            if own and all(vb.width >= 0.8 * r.width for r in own):
                out.append(key)
        return out

    def one_row(self, start, end):
        """Whether text[start:end] sits on one row of the page (a number
        written one digit per box comes out one line per box)."""
        rs = [r for r in self.disp[start:end] if r is not None]
        if not rs:
            return False
        h = max(r.height for r in rs)
        return max(r.y0 for r in rs) - min(r.y0 for r in rs) < 0.5 * h and \
            max(r.x1 for r in rs) - min(r.x0 for r in rs) < 320

    def header_row(self, line):
        """Whether `line` is one cell of a row of cells (a table's header
        row): two or more other lines share its row."""
        if line is None:
            return False
        n = 0
        for r in self.line_rects:
            if r == line:
                continue
            ov = min(r.y1, line.y1) - max(r.y0, line.y0)
            if ov > 0.5 * min(r.height, line.height) and \
                    (r.x0 >= line.x1 or r.x1 <= line.x0):
                n += 1
        return n >= 2

    def line_text(self, ln):
        st = self.line_start[ln]
        end = self.line_start[ln + 1] if ln + 1 < len(self.line_start) \
            else len(self.text)
        return self.text[st:end].strip()

    def whole_cells(self, start, end, share=0.8):
        """Whether text[start:end] is (nearly) the whole of each line it is
        on: a header over two lines ("Routing" over "Number") is, but the
        last word of one sentence line and the first of the next aren't."""
        lines = sorted({self.chars[i][2] for i in range(start, end)
                        if self.chars[i][2] is not None})
        if not lines:
            return False
        for ln in lines:
            idx = [i for i in range(start, end) if self.chars[i][2] == ln]
            part = self.box(idx[0], idx[-1] + 1)
            if part is None or ln >= len(self.line_rects) or \
                    part.width < share * self.line_rects[ln].width:
                return False
        return True

    def rows_view(self):
        """(text, map): every line followed by the cells to its right on
        the same row, joined by spaces, one row per line of text; map[i]
        is the index in self.text of character i (None for an added
        space)."""
        n = len(self.line_rects)
        nxt = {}
        for i, a in enumerate(self.line_rects):
            best = None
            for j, b in enumerate(self.line_rects):
                if j == i:
                    continue
                ov = min(a.y1, b.y1) - max(a.y0, b.y0)
                gap = b.x0 - a.x1
                if ov > 0.5 * min(a.height, b.height) and \
                        -1 <= gap <= 1.5 * max(a.height, b.height):
                    if best is None or b.x0 < self.line_rects[best].x0:
                        best = j
            if best is not None:
                nxt[i] = best
        has_prev = set(nxt.values())
        out, mp = [], []
        for i in range(n):
            if i in has_prev:
                continue
            chain, j = [], i
            while j is not None and j not in chain:
                chain.append(j)
                j = nxt.get(j)
            if len(chain) < 2:
                continue
            for k, ln in enumerate(chain):
                st = self.line_start[ln]
                end = self.line_start[ln + 1] - 1 if ln + 1 < n else len(self.text)
                if k:
                    out.append(" ")
                    mp.append(None)
                for c in range(st, end):
                    if self.text[c] == "\n":
                        continue
                    out.append(self.text[c])
                    mp.append(c)
            out.append("\n")
            mp.append(None)
        return "".join(out), mp

    def row_texts(self, line):
        """The text of the other lines on `line`'s row."""
        out = []
        for j, r in enumerate(self.line_rects):
            if r == line:
                continue
            ov = min(r.y1, line.y1) - max(r.y0, line.y0)
            if ov > 0.5 * min(r.height, line.height):
                out.append(self.line_text(j))
        return out

    def line_of(self, i):
        """The box of the line holding character i."""
        ln = self.chars[i][2] if i < len(self.chars) else None
        return self.line_rects[ln] if ln is not None and \
            ln < len(self.line_rects) else None

    def column(self, lb, boxes, line=None, gap=2):
        """Values in the column under label box `lb` (a table header over
        its column, a form label over its box): walking down the lines
        that share the label's column, every value is taken, until more
        than `gap` lines in a row are something else. Only for a label
        that stands on its own (a header or a form label, not a word in a
        sentence), and the walk stops at a line of running text."""
        if line is not None and (lb.width < 0.6 * line.width or
                                 not self.header_row(line)):
            return []
        lo, hi = lb.x0 - 12, lb.x1 + 12

        def in_col(r):
            ov = min(hi, r.x1) - max(lo, r.x0)
            return ov > 0.5 * min(r.width, hi - lo)
        below = [(vb.y0, key, vb) for key, vb in boxes.items()
                 if vb.y0 >= lb.y1 - 1 and in_col(vb)]
        if not below:
            return []
        rows = sorted(((r.y0, None, r) for r in self.line_rects
                       if r.y0 >= lb.y1 - 1 and in_col(r) and
                       not r.intersects(lb)), key=lambda t: t[0])
        out, other, last_y = [], 0, lb.y1
        vals = sorted(below, key=lambda t: t[0])
        for y, _, r in rows:
            if r.width > 2.5 * (hi - lo) and r.width > 120:
                break                               # running text
            hit = [key for vy, key, vb in vals if vb.intersects(r) and
                   abs(vb.y0 - r.y0) < max(2, r.height)]
            if hit:
                out += [k for k in hit if k not in out]
                other = 0
            else:
                other += 1
                if other > gap:
                    break
            last_y = r.y1
        return out

    def column_area(self, lb):
        """The area of the table column under header box `lb`: its cells
        down to the end of the table (a gap of three rows, or a line of
        running text). None when nothing is under it."""
        lo, hi = lb.x0 - 12, lb.x1 + 12

        def in_col(r):
            ov = min(hi, r.x1) - max(lo, r.x0)
            return ov > 0.5 * min(r.width, hi - lo)
        rows = sorted((r for r in self.line_rects
                       if r.y0 >= lb.y1 - 1 and in_col(r) and
                       not r.intersects(lb)), key=lambda r: r.y0)
        cells, last, steps = [], lb.y1, []
        for r in rows:
            if r.width > 2.5 * (hi - lo) and r.width > 120:
                break
            gap = r.y0 - last
            if gap > 3 * max(r.height, 8):
                break
            if cells:
                step = r.y0 - cells[-1].y0
                if step > 0.5 * r.height:       # a new row, not a piece
                    if len(steps) >= 2 and step > 1.7 * sorted(steps)[
                            len(steps) // 2]:
                        break                   # the table has ended
                    steps.append(step)
            cells.append(r)
            last = max(last, r.y1)
        if not cells:
            return None
        x0 = min([lb.x0] + [r.x0 for r in cells])
        x1 = max([lb.x1] + [r.x1 for r in cells])
        # a value OCR read only part of can run on past what was read: the
        # column reaches to just before the next header on its row
        nxt = [r.x0 for r in self.line_rects if r.x0 > lb.x1 and
               min(r.y1, lb.y1) - max(r.y0, lb.y0) > 0.3 * lb.height]
        if nxt:
            x1 = max(x1, min(min(nxt) - 3, x1 + 40))
        return fitz.Rect(x0 - 1, lb.y1 + 0.5, x1 + 1, last + 1)

    def box(self, start, end):
        """The box round text[start:end] as the page is seen."""
        rs = [r for (c, _r, _l), r in zip(self.chars[start:end],
                                           self.disp[start:end])
              if r is not None and c.strip()]
        if not rs:
            return None
        out = fitz.Rect(rs[0])
        for r in rs[1:]:
            out |= r
        return out


def _ink_extent(page, area, band, gap=18):
    """`area` (page as seen) grown sideways, within `band`, over the ink
    that runs on from it with no gap wider than `gap` points: digits in
    boxes that OCR didn't read are still ink beside the ones it did."""
    clip = fitz.Rect(band.x0, area.y0, band.x1, area.y1) & page.rect
    if clip.is_empty:
        return area
    pix = page.get_pixmap(dpi=72, colorspace=fitz.csGRAY, clip=clip)
    S, st, w = pix.samples, pix.stride, pix.width
    ink = [any(S[y * st + x] < 128 for y in range(pix.height)) for x in range(w)]
    x0 = max(0, min(w - 1, int(area.x0 - clip.x0)))
    x1 = max(0, min(w - 1, int(area.x1 - clip.x0)))
    run = 0
    i = x1
    while i + 1 < w and run <= gap:
        i += 1
        run = 0 if ink[i] else run + 1
        if ink[i]:
            x1 = i
    run = 0
    i = x0
    while i - 1 >= 0 and run <= gap:
        i -= 1
        run = 0 if ink[i] else run + 1
        if ink[i]:
            x0 = i
    return fitz.Rect(clip.x0 + x0 - 2, area.y0 - 2, clip.x0 + x1 + 3, area.y1 + 2)


def ink_grow(page, rect, gap=2.0, limit=30, stops=()):
    """`rect` (page as seen) grown sideways over the ink of the same word:
    on a scan OCR can put a word's end short of where its letters end
    ("...example.c" with "om" left showing). Ink that runs on with no gap
    wider than `gap` points (the space between letters, narrower than the
    space between words) is taken, up to `limit` points each side, but
    never over `stops` (boxes of letters read as something else)."""
    k = 2                                         # pixels per point
    clip = fitz.Rect(rect.x0 - limit, rect.y0, rect.x1 + limit, rect.y1) & page.rect
    if clip.is_empty or rect.height < 2:
        return rect
    pix = page.get_pixmap(matrix=fitz.Matrix(k, k), colorspace=fitz.csGRAY,
                          clip=clip)
    S, st, w, hgt = pix.samples, pix.stride, pix.width, pix.height
    y0, y1 = int(hgt * 0.2), max(int(hgt * 0.8), int(hgt * 0.2) + 1)
    ink = [any(S[y * st + x] < 128 for y in range(y0, y1)) for x in range(w)]
    # never over a letter OCR did read as part of something else
    for r in stops:
        if min(r.y1, rect.y1) - max(r.y0, rect.y0) <= 0.3 * rect.height:
            continue
        lo = max(0, int((r.x0 - clip.x0) * k) - 1)
        hi = min(w, int((r.x1 - clip.x0) * k) + 2)
        for x in range(lo, hi):
            ink[x] = None
    g = gap * k
    a = max(0, min(w - 1, int((rect.x0 - clip.x0) * k)))
    b = max(0, min(w - 1, int((rect.x1 - clip.x0) * k)))
    i, run = b, 0
    while i + 1 < w and run <= g and ink[i + 1] is not None:
        i += 1
        if ink[i]:
            b, run = i, 0
        else:
            run += 1
    i, run = a, 0
    while i - 1 >= 0 and run <= g and ink[i - 1] is not None:
        i -= 1
        if ink[i]:
            a, run = i, 0
        else:
            run += 1
    return fitz.Rect(min(rect.x0, clip.x0 + a / k - 0.5), rect.y0,
                     max(rect.x1, clip.x0 + (b + 1) / k + 0.5), rect.y1)


class Hit:
    __slots__ = ("label", "text", "rects")

    def __init__(self, label, text, rects):
        self.label, self.text, self.rects = label, text, rects


def _keep_span(value, keep):
    """(start, end) of the part of `value` to cover, or None for all of it:
    last4 covers up to the 4th digit from the end, year covers all but the
    year."""
    if keep == "last4":
        pos = [i for i, c in enumerate(value) if c.isdigit()]
        if len(pos) <= 4:
            return None
        return 0, pos[-4]
    if keep == "year":
        # the 4-digit year wherever it is (1982-05-06, 05/06/1982, June 7,
        # 1983); a 2-digit year only at the end (05/06/82)
        m = re.search(r"(?<!\d)\d{4}(?!\d)", value) or \
            re.search(r"\d{2}(?=\D*\Z)", value)
        if not m:
            return None
        if m.start() == 0:                              # 1982-05-06
            return m.end(), len(value)
        return 0, m.start()
    return None


class Finder:
    """Every match of the rules on a page, or in a piece of text.
    `patterns`: names in PATTERNS; `keywords`: words or phrases;
    `regexes`: regular expressions. `keep_partial`: court filing."""

    def __init__(self, patterns=(), keywords=(), regexes=(), case=False,
                 whole_word=True, keep_partial=False):
        self.patterns = [PATTERNS[pattern_name(p)] for p in patterns]
        self.keep_partial = bool(keep_partial)
        flags = 0 if case else re.I
        self.terms = []
        for i, k in enumerate(keywords, 1):
            k = k.strip()
            if not k:
                continue
            # whitespace in a phrase matches any run of spaces or a line end
            body = r"\s+".join(re.escape(p) for p in k.split())
            if whole_word:
                body = rf"(?<!\w){body}(?!\w)"
            self.terms.append((f"keyword {i}", re.compile(body, flags)))
        for i, r in enumerate(regexes, 1):
            self.terms.append((f"regular expression {i}",
                               re.compile(r, flags)))

    # -- spans in a string --
    def spans(self, text, geometry=None):
        """[(label, start, end)] of what to cover in `text`. `geometry`
        (a PageText) also lets labels reach values on the same row or in
        the column under them."""
        out = []
        for label, rx in self.terms:
            for m in rx.finditer(text):
                if m.end() > m.start():
                    out.append((label, m.start(), m.end()))
        for p in self.patterns:
            out += self._pattern_spans(p, text, geometry)
        return out

    def _pattern_spans(self, p, text, geo):
        found = []
        taken = set()

        def take(s, e):
            if (s, e) in taken:
                return
            taken.add((s, e))
            v = text[s:e]
            part = _keep_span(v, p.keep) if self.keep_partial and p.keep \
                else None
            if part:
                s, e = s + part[0], s + part[1]
            while s < e and not text[s].strip():
                s += 1
            while e > s and not text[e - 1].strip():
                e -= 1
            if e > s:
                found.append((p.name, s, e))

        if not p.labeled_only:
            for m in p.value.finditer(text):
                v = m.group(0)
                if p.check and not p.check(v):
                    continue
                if p.business and self._after_business(text, m.start()):
                    continue
                take(m.start(), m.end())
        if p.name in ("Bank routing numbers", "Bank account numbers"):
            # a check's MICR line: transit symbols round the routing number,
            # the on-us symbol after the account (MICR fonts write them as
            # A and C, or as the Unicode symbols)
            for m in _MICR.finditer(text):
                g = "r" if p.name == "Bank routing numbers" else "a"
                if m.group(g) and (g == "a" or aba_ok(m.group(g))):
                    take(m.start(g), m.end(g))
        if not p.labels:
            return found
        labels = [(m.start(), m.end()) for m in p.labels.finditer(text)]
        if not labels:
            return found
        cands = []
        for rx in [x for x in (p.bare, None if p.labeled_only else p.value)
                   if x is not None]:
            for m in rx.finditer(text):
                v = m.group(0)
                s, e = m.start(), m.end()
                # trim a trailing separator a loose value picked up
                while e > s and text[e - 1] in " -\t":
                    e -= 1
                v = text[s:e]
                if p.check and not p.check(v) and not (
                        p.bare is rx and self._bare_ok(p, v)):
                    continue
                if p.bare is rx and not self._bare_ok(p, v):
                    continue
                if p.business and self._after_business(text, s):
                    continue
                if "\n" in text[s:e] and (geo is None or
                                          not geo.one_row(s, e)):
                    continue        # digits from different rows of a table
                cands.append((s, e))
        if not cands:
            return found
        for s, e in cands:
            if any(le <= s and s - le <= 40 and _GAP.match(text[le:s])
                   for ls, le in labels):
                take(s, e)
        if geo is None:
            return found
        boxes = {}
        for s, e in cands:
            b = geo.box(s, e)
            if b is not None and not any(ls <= s < le for ls, le in labels):
                boxes[(s, e)] = b
        for ls, le in labels:
            lb = geo.box(ls, le)
            if lb is None:
                continue
            for (s, e) in geo.beside(lb, boxes):
                take(s, e)
            for (s, e) in geo.column(lb, boxes, geo.line_of(ls)):
                take(s, e)
            for (s, e) in geo.under_line(geo.line_of(ls), boxes):
                take(s, e)
            for (s, e) in geo.next_line(ls, le, boxes, text):
                take(s, e)
        return found

    @staticmethod
    def _bare_ok(p, v):
        d = digits(v)
        n = p.name
        if n == "SSNs":
            return ssn_ok(v)
        if n.startswith("Taxpayer"):
            return tin_ok(v)
        if n == "Bank routing numbers":
            return aba_ok(v)
        if n == "Bank account numbers":
            return iban_ok(v) if v[:2].isalpha() else 5 <= len(d) <= 17
        if n == "Phone numbers":
            return len(d) in (7, 10)
        if n in ("Dates of birth",
                 "Patient dates (birth, admission, discharge, death)"):
            return True
        if n == "Vehicle IDs and plates":
            return has_digit(v) and len(v.replace(" ", "")) >= 2
        return has_digit(v)

    @staticmethod
    def _after_business(text, s):
        return bool(_BUSINESS.search(text[max(0, s - 40):s]))

    # -- a page --
    def page_hits(self, page, keep=None, pad=(0, 0), rows=False):
        """[Hit] on `page` (boxes in the page's unrotated coordinates,
        `pad` (x, y) points bigger than the letters). `rows`: also read
        each row of cells left to right as one line (a scan, where OCR
        can split "4501 Hawthorn" from "Boulevard" on the same row)."""
        pt = PageText(page, keep)
        if not pt.text.strip():
            return [], pt
        seen = {}
        if rows:
            view, mapping = pt.rows_view()
            for label, s, e in self.spans(view):
                idx = sorted({mapping[i] for i in range(s, e)
                              if mapping[i] is not None})
                if not idx:
                    continue
                key = (label, idx[0], idx[-1] + 1)
                if key in seen:
                    continue
                rects, run = [], [idx[0]]
                for i in idx[1:] + [None]:
                    if i is not None and i == run[-1] + 1:
                        run.append(i)
                        continue
                    rects += pt.rects(run[0], run[-1] + 1, pad)
                    if i is not None:
                        run = [i]
                if rects:
                    seen[key] = Hit(label, view[s:e], rects)
            # OCR can put a space inside a number ("41 5.555.0160"): phone
            # numbers are also read with a lone space between digits dropped
            t = pt.text
            keep_i = [i for i, c in enumerate(t)
                      if not (c == " " and 0 < i < len(t) - 1 and
                              t[i - 1].isdigit() and t[i + 1].isdigit())]
            if len(keep_i) < len(t):
                view = "".join(t[i] for i in keep_i)
                for label, s0, e0 in self.spans(view):
                    if label != "Phone numbers":
                        continue
                    a, b = keep_i[s0], keep_i[e0 - 1] + 1
                    key = (label, a, b)
                    if key not in seen:
                        rects = pt.rects(a, b, pad)
                        if rects:
                            seen[key] = Hit(label, t[a:b], rects)
        for view, mapping in ((pt.text, None), (pt.joined, pt.jmap)):
            for label, s, e in self.spans(view, pt):
                if mapping is not None:
                    s0, e0 = mapping[s], mapping[e - 1] + 1
                else:
                    s0, e0 = s, e
                key = (label, s0, e0)
                if key in seen:
                    continue
                rects = pt.rects(s0, e0, pad)
                if rects:
                    seen[key] = Hit(label, view[s:e], rects)
            # OCR can put a space inside a number ("41 5.555.0160"): phone
            # numbers are also read with a lone space between digits dropped
            t = pt.text
            keep_i = [i for i, c in enumerate(t)
                      if not (c == " " and 0 < i < len(t) - 1 and
                              t[i - 1].isdigit() and t[i + 1].isdigit())]
            if len(keep_i) < len(t):
                view = "".join(t[i] for i in keep_i)
                for label, s0, e0 in self.spans(view):
                    if label != "Phone numbers":
                        continue
                    a, b = keep_i[s0], keep_i[e0 - 1] + 1
                    key = (label, a, b)
                    if key not in seen:
                        rects = pt.rects(a, b, pad)
                        if rects:
                            seen[key] = Hit(label, t[a:b], rects)
        # a match inside a longer one of the same label is the same match
        hits = list(seen.values())
        return hits, pt

    def column_areas(self, page):
        """[(label, op rect)]: on a page read by OCR, the whole column under
        a table header such as "SSN" or "Date of Birth", top to bottom of
        the table. OCR can split a value into pieces or drop a piece
        ("November" ... "1989"), so the column is covered as an area, the
        picture under it too, not only the values it could read."""
        pt = PageText(page)
        out = []
        for p in self.patterns:
            if not p.labels or p.name not in _SWEEP:
                continue
            for m in p.labels.finditer(pt.text):
                lb = pt.box(m.start(), m.end())
                line = pt.line_of(m.start())
                # a header is the whole of its cell, among other headers
                # (not a few words of running text beside a date)
                if lb is None or line is None or \
                        not pt.whole_cells(m.start(), m.end()) or \
                        not pt.header_row(line) or \
                        any(_LONG_DIGITS.search(t) for t in pt.row_texts(line)):
                    continue
                area = pt.column_area(lb)
                if area is not None:
                    out.append((p.name, (area * page.derotation_matrix)
                                .normalize()))
        return out

    def boxed_areas(self, page):
        """[(label, op rect)]: on a page read by OCR, a number written one
        digit per box under or beside its label ("Social security number"
        over nine boxes) comes back from OCR as pieces ("1|0", "4/8"),
        which match nothing. When a label stands alone as its own cell, no
        value was found near it, and what OCR read just under or beside it
        is a few short pieces with digits in them, the ink there is covered
        as one area, the digits OCR missed too."""
        pt = PageText(page)
        if not pt.text.strip():
            return []
        hits, _ = self.page_hits(page, rows=True)
        rm = page.rotation_matrix
        found = [(h.label, (r * rm).normalize()) for h in hits for r in h.rects]
        out = []
        for p in self.patterns:
            if not p.labels or p.name not in _BOXED:
                continue
            for m in p.labels.finditer(pt.text):
                lb = pt.box(m.start(), m.end())
                line = pt.line_of(m.start())
                if lb is None or line is None or lb.width < 0.6 * line.width:
                    continue
                h = max(lb.height, 6)
                near = fitz.Rect(lb.x0 - 20, lb.y0 - h, lb.x1 + 200, lb.y1 + 3 * h)
                if any(lab == p.name and r.intersects(near) for lab, r in found):
                    continue
                band = fitz.Rect(lb.x0 - 20, lb.y0 - 0.5 * h, lb.x1 + 200, lb.y1 + 3 * h)
                pieces = [j for j, r in enumerate(pt.line_rects)
                          if r != line and band.contains(r.tl + (1, 1)) and
                          not r.intersects(lb)]
                texts = [pt.line_text(j) for j in pieces]
                if not texts or not any(re.search(r"\d", t) for t in texts) or \
                        any(len(t) > 14 or re.search(r"[A-Za-z]{3}", t)
                            for t in texts):
                    continue
                area = fitz.Rect(pt.line_rects[pieces[0]])
                for j in pieces[1:]:
                    area |= pt.line_rects[j]
                area = _ink_extent(page, area, band)
                out.append((p.name, (area * page.derotation_matrix).normalize()))
        return out

    def label_leftovers(self, page):
        """[label]: on a page read back by OCR after redaction, labels that
        stand alone as a cell ("Social Security Number", "Date of Birth",
        "Routing No.") with digits still showing just beside or under them.
        A value OCR can't read whole (digits in boxes, spaced, faint) can
        still be there in part; such a file isn't proven."""
        pt = PageText(page)
        if not pt.text.strip():
            return []
        views = [pt.text, pt.rows_view()[0]]
        out = []
        for p in self.patterns:
            if not p.labels or p.name not in _SWEEP | _BOXED:
                continue
            # in a sentence: "date of birth (bank KYC): August" with the
            # rest of the date unreadable (OCR may give a row in pieces,
            # so the rows are read joined up too)
            hit = False
            for view in views:
                for m in p.labels.finditer(view):
                    tail = view[m.end():m.end() + 40].split("\n")[0]
                    v = _LEFT_VALUE.search(tail)
                    if v and _GAP.match(tail[:v.start()]) and \
                            not self._after_business(view, m.end() + v.start()):
                        hit = True
                        break
                if hit:
                    break
            if hit:
                out.append(p.name)
                continue
            for m in p.labels.finditer(pt.text):
                lb = pt.box(m.start(), m.end())
                line = pt.line_of(m.start())
                if lb is None or line is None or \
                        not pt.whole_cells(m.start(), m.end(), 0.6):
                    continue
                h = max(lb.height, 6)
                beside = fitz.Rect(line.x1 - 1, line.y0 - 0.3 * h,
                                   line.x1 + 150, line.y1 + 0.3 * h)
                under = fitz.Rect(lb.x0 - 10, line.y1 - 0.3 * h,
                                  lb.x1 + 10, line.y1 + 2.5 * h)
                for j, r in enumerate(pt.line_rects):
                    if r == line:
                        continue
                    c = fitz.Point((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2)
                    first = fitz.Point(r.x0 + 1, c.y)
                    if not (beside.contains(first) or under.contains(c)):
                        continue
                    t = pt.line_text(j)
                    # pieces of a number, not another field ("Start date
                    # 04/15/2024") or a word with a number in it
                    if len(re.findall(r"\d", t)) >= 2 and \
                            not re.search(r"[A-Za-z]{3}", t):
                        out.append(p.name)
                        break
        return out

    def text_hits(self, text):
        """[(label, matched text)] in a string (properties, notes, field
        values, bookmarks, file names)."""
        out = []
        t = str(text or "")
        for label, s, e in self.spans(t):
            out.append((label, t[s:e]))
        j = re.sub(r"(?<=[A-Za-z])-\s*\n\s*(?=[a-z])", "", t)
        if j != t:
            for label, s, e in self.spans(j):
                out.append((label, j[s:e]))
        return out

    def redact_text(self, text, mark="[redacted]"):
        """`text` with every match replaced by `mark`, and how many."""
        t = str(text or "")
        spans = sorted({(s, e) for _, s, e in self.spans(t)})
        if not spans:
            return t, 0
        out, last, n = [], 0, 0
        for s, e in spans:
            if s < last:
                if e > last:
                    last = e
                continue
            out.append(t[last:s])
            out.append(mark)
            last = e
            n += 1
        out.append(t[last:])
        return "".join(out), n

