"""The program names QuantiSheet's code must not use (Jon, Dec 12: "Make
sure there no mention of other programs in the code", then "i think the
names need to come out. Use code names as a reference if you need them").

NAMES are programs QuantiSheet was only ever compared with. PARTNERS are
programs it exchanges files or data with, or online services it can
reach: in the code they go by code names (the table in app/extnames.py),
and the few exact strings another system needs (web addresses, package
and model ids, file-format markers) live in app/extnames.py and
web_app/web-extnames.js only. Everyday programs (Excel, Word, Outlook,
Dropbox, Google Maps, OneDrive and the like) are fine (Jon: "just leave
them all"). tests/test_no_rival_names.py checks every file against these.
"""
import re

NAMES = ("Adobe", "Acrobat", "Bluebeam", "Revu", "Stirling", "Togal",
         "StackCT", "On-Screen Takeoff", "Foxit", "PDF-XChange", "Nitro",
         "Trimble", "PlanGrid", "Buildertrend", "Kreo",
         "eTakeoff", "Beam AI", "PlanRadar", "Jobber", "Housecall Pro",
         "ServiceTitan", "Fieldwire", "Houzz", "zzTakeoff", "Accubid",
         "McCormick", "FastDUCT", "FastPIPE", "AGTEK", "LiveCount",
         "Square Takeoff", "CompanyCam", "Raken", "PreconSuite",
         # outside AI reviewers named in old comments
         "Venice")

# any case
PARTNERS = ("PlanSwift", "Procore", "Autodesk", "BuildingConnected", "Revit",
            "HeavyBid", "HCSS", "Sage 300", "Sage Estimating", "QuickBooks",
            "Intuit", "MS Project", "Microsoft Project", "MSProject",
            "Primavera", "Bid Express", "hh2", "DocuSign", "Twilio",
            "RSMeans", "RS Means", "EagleView", "Xactimate", "SageSure",
            "Ollama", "Anthropic", "Claude", "Grok", "ChatGPT", "Gemini",
            "OpenRouter", "OpenAI", "Microsoft Teams", "Google Chat",
            "Navisworks", "Solibri", "BIMcollab", "Tekla", "ArchiCAD",
            "Timberline", "Esri", "Nearmap", "Bid Board Pro", "PayPal")
# as written (the same letters in lower case are ordinary words)
PARTNERS_CASED = ("Sage", "Stripe", "Slack", "xAI")

LOWER = tuple(n.lower() for n in NAMES)


def _alt(names):
    return "|".join(re.escape(n).replace(r"\-", "-?").replace(r"\ ", r"[ -]?")
                    for n in names)


def _inside(names, cased=()):
    """The name inside an identifier: procore_id, export_procore,
    JobCostReportError, qsJobCostFlash (one-word names; the cased ones only with a
    capital, so stripe_lf_gal stays paint)."""
    out = []
    for n in names + cased:
        if " " in n or "-" in n:
            continue
        lo, cap = re.escape(n.lower()), re.escape(n[0].upper() + n[1:])
        if n not in cased:
            out += [r"(?<![a-z0-9])" + lo + r"(?=_)",
                    r"(?<=_)" + lo + r"(?![a-z])"]
        out += [cap + r"(?=[A-Z0-9_])", r"(?<=[a-z])" + cap + r"(?![a-z])"]
    return "|".join(out)


RIVALS = re.compile(r"\b(" + _alt(NAMES) + r")\b", re.I)
PATTERN = re.compile(r"\b((?i:" + _alt(NAMES + PARTNERS) + r")|" +
                     _alt(PARTNERS_CASED) + r")\b|" +
                     _inside(PARTNERS, PARTNERS_CASED))
