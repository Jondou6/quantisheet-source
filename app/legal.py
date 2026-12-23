"""About, Terms of Service, Privacy and third-party licenses.

The publisher details below are filled in once, before QuantiSheet is
handed to anyone outside your company. The texts are a plain-language
starting point for your attorney to review - not legal advice.
"""
import logging
import platform
import sys

from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFileDialog,
                               QHBoxLayout, QLabel, QPushButton, QTabWidget,
                               QTextBrowser, QVBoxLayout)

from . import extnames, settings, version_label

PUBLISHER = {
    "name": "QuantiSheet",                 # the name on the installers
    # the developer and publisher: who the Terms are with and who holds
    # the copyright (Jon, Dec 9: the company, on every version). The
    # installers, the web build (web_app/web-qs.js) and the store listings
    # show this same name.
    "legal_name": "Allstate Services LLC",
    "contact": "support@quantisheet.com",  # support email shown in About
    "website": "",
    "state": "",                          # governing-law state
}
# AGPL source for testers (Jon, Nov 4): a separate public repo with one
# clean snapshot per release. Kept OFF until that repo exists and Jon says
# so - then set SOURCE_PUBLISHED = True.
SOURCE_URL = "https://github.com/Jondou6/quantisheet-source"
SOURCE_PUBLISHED = True


def source_tag():
    """The public tag holding this build's source. A CI build writes its
    own tag name to app/data/build_tag.txt (the Mac build: v<version>-mac.
    <run number>, Dec 7, since its source is not the v<version> release);
    otherwise the release tag v<version>."""
    import os
    from . import __version__
    here = os.path.dirname(os.path.abspath(__file__))
    for base in (here, getattr(sys, "_MEIPASS", "") and os.path.join(sys._MEIPASS, "app")):
        if not base:
            continue
        try:
            with open(os.path.join(base, "data", "build_tag.txt"), encoding="utf-8") as fh:
                tag = fh.read().strip()
            if tag and all(c.isalnum() or c in ".-_" for c in tag):
                return tag
        except OSError:
            pass
    return f"v{__version__}"


def source_line():
    """The About line pointing at this release's source, or "" while the
    public repo doesn't exist yet."""
    if not SOURCE_PUBLISHED:
        return ""
    url = f"{SOURCE_URL}/tree/{source_tag()}"
    return (f"<p>Source code (GNU AGPL): <a href='{url}'>{url}</a></p>")


TERMS_VERSION = "1.1"
TERMS_DATE = "November 25, 2026"


def _pub():
    p = dict(PUBLISHER)
    for k in p:
        v = settings.get(f"publisher_{k}")
        if v:
            p[k] = v
    return p


def developer():
    """The developer and publisher's name, as Help > About, the installers
    and the packages show it."""
    p = _pub()
    return p.get("legal_name") or p["name"]


def _no_contact():
    """Where to ask when no support contact is set (Chief's r46 retest:
    the pages pointed at a contact Help > About didn't show)."""
    from . import betalicense, macstore
    if macstore.is_store_build():
        return "the support contact on QuantiSheet's Mac App Store page"
    if betalicense.is_store():
        return "the support contact on QuantiSheet's Microsoft Store page"
    if betalicense.is_linux():
        return "the support contact on quantisheet.com"
    return "the person or company who gave you QuantiSheet"


def terms_html():
    p = _pub()
    who = p.get("legal_name") or p["name"]
    law = (f"the laws of the State of {p['state']}" if p["state"] else
           "the laws of the state where the publisher has its principal "
           "place of business")
    contact = p["contact"] or _no_contact()
    return f"""
<h2>Terms of Service</h2>
<p style='color:#888'>Version {TERMS_VERSION} · effective {TERMS_DATE}</p>
<p>These terms are an agreement between you (and the company you use
QuantiSheet for) and {who} ("we"). By installing or using QuantiSheet you accept
them. If you don't accept them, don't use the program.</p>

<h3>1. Your license</h3>
<p>You may install and use QuantiSheet for your own business, on the
number of computers your license allows. QuantiSheet's source code is
published under the GNU Affero General Public License, version 3 (Help
&gt; About shows where). You may use, copy, change and share that source
code as that license allows, and nothing in these terms takes those
rights away. Other parts of QuantiSheet are open-source software under
their own licenses (Help &gt; Third-Party Licenses), and those licenses
apply to them.</p>
<p>What the open-source licenses do not give you: you may not sell, rent
or share a license key; you may not use the QuantiSheet name or logo for
a product of your own, or in a way that suggests we stand behind it; and
you may not remove the notices in the program.</p>

<h3>2. Your files and data</h3>
<p>Your drawings, documents, takeoff, estimates and project records belong
to you. QuantiSheet keeps them on your computer, in your files, and on any
server or service you choose to send them to (for example your office's
QuantiLink or relay server, Dropbox or the signature service). We do not receive them.
See Privacy for exactly what leaves your computer and when.</p>

<h3>3. Quantities, estimates and automatic tools</h3>
<p>QuantiSheet measures, counts, calculates and suggests - including with
automatic and AI-assisted tools (Auto Scale, auto takeoff, trade takeoff,
symbol counts, AI Takeoff, AI review, schedules built from the plans).
<b>Results can be wrong.</b> Drawings may be inaccurate, out of scale or
incomplete, and automatic tools can miss or misread items, including a
sheet's scale. You are responsible for checking every quantity, scale,
price, schedule, code check and document before you rely on it, bid it,
sign it or send it. QuantiSheet is a tool for qualified professionals and
does not replace their judgment, a licensed design professional, or the
contract documents.</p>
<p><b>Cost data.</b> Price lists, cost books, labor rates and price
indexes that come with QuantiSheet or that it downloads are reference
figures only. They may be out of date or wrong for your area. The prices
in your bid are yours to set and check.</p>
<p><b>Code and accessibility checks.</b> Checks against building,
energy or accessibility rules are aids for finding things to look at.
They are not a ruling that a design or a building complies, and they are
not legal advice.</p>
<p><b>Generated drawings.</b> Drawings QuantiSheet makes for you (for
example Generate Set) are drafts for planning and pricing. They are not
construction documents and are not prepared or sealed by a licensed
design professional.</p>

<h3>4. Signatures, records and compliance</h3>
<p>Electronic signatures, certificates, pay applications, lien waivers,
compliance checks and other records you create are your responsibility to
use correctly under the laws and contracts that apply to you. Email you
send from QuantiSheet goes out through your own email account.</p>

<h3>5. Back Office and ClaimIT</h3>
<p>The optional Back Office program (job cost, billing, payroll,
certified payroll, accounting exports and related records) and the
optional ClaimIT program (insurance claim estimates) are tools for keeping
and preparing your own records. They do not give accounting, tax, payroll,
legal or insurance advice, and their figures can be wrong. You are
responsible for your filings, your pay, your books and your claims, and
for protecting the employee and financial information you enter. Have a
qualified professional check them.</p>

<h3>6. Services that are not ours</h3>
<p>Some features use services run by others, only when you use them:
Dropbox, the signature service, GC Portal, Model Cloud, Chat A, Chat B and
Chat C (Team Chat), parcel carriers, weather and government data
services, a signature timestamp server if you set one, and the servers
your own office runs (QuantiLink, the collaboration relay, an AI server).
Those services have their own terms and privacy rules, can change or
stop, and are not under our control. We are not responsible for them.</p>

<h3>7. Acceptable use</h3>
<p>Don't use QuantiSheet to break the law, infringe anyone's rights, or
access documents you aren't allowed to.</p>

<h3>8. Test copies, license keys, updates and support</h3>
<p>A test (beta) copy is given to you to try and may have more errors than
a finished release; keep your own backups. A license key may have an end
date. When it ends, QuantiSheet opens your files but stops saving until
you enter a new key. A copy from the Microsoft Store is also covered by
the Microsoft Store's terms, and the Store updates it.</p>
<p>We may provide updates and support, but we don't promise to unless we
have agreed that with you in writing. We may change these terms for
future versions; the version in Help shows which terms apply to the copy
you have.</p>

<h3>9. Error reports and feedback</h3>
<p>If you send us an issue report, an error report or a suggestion, we
may use it to fix and improve QuantiSheet without owing you anything.
Privacy says what a report contains. Automatic error reports are off
unless you turn them on.</p>

<h3>10. No warranty</h3>
<p>QUANTISHEET IS PROVIDED "AS IS" AND "AS AVAILABLE", WITHOUT WARRANTIES OF
ANY KIND, EXPRESS OR IMPLIED, INCLUDING MERCHANTABILITY, FITNESS FOR A
PARTICULAR PURPOSE, ACCURACY AND NON-INFRINGEMENT, TO THE FULLEST EXTENT
THE LAW ALLOWS.</p>

<h3>11. Limitation of liability</h3>
<p>TO THE FULLEST EXTENT THE LAW ALLOWS, WE ARE NOT LIABLE FOR INDIRECT,
INCIDENTAL, SPECIAL, CONSEQUENTIAL OR PUNITIVE DAMAGES, OR FOR LOST
PROFITS, LOST BIDS, LOST DATA OR BUSINESS INTERRUPTION, ARISING FROM YOUR
USE OF QUANTISHEET. OUR TOTAL LIABILITY IS LIMITED TO THE AMOUNT YOU PAID
FOR QUANTISHEET IN THE TWELVE MONTHS BEFORE THE CLAIM. IN NO EVENT SHALL
TOTAL LIABILITY EXCEED THE GREATER OF FEES PAID IN THE PRIOR TWELVE MONTHS
OR US $100, AND NOTHING IN THESE TERMS LIMITS LIABILITY THAT CANNOT BE
EXCLUDED BY LAW.</p>

<h3>12. Ending this agreement</h3>
<p>You may stop using QuantiSheet at any time. Your license under these
terms ends if you break them; then uninstall the program. Your files
remain yours, and your rights under the open-source licenses continue as
those licenses say.</p>

<h3>13. General</h3>
<p>These terms are governed by {law}. If part of them can't be enforced,
the rest still applies. Questions: {contact}.</p>
"""


def license_rows():
    try:
        from . import betalicense
        info = betalicense.current()
    except Exception:
        info = None
    if not info:
        return ""
    who = info.get("n", "")
    if info.get("c"):
        who += f", {info['c']}"
    rows = [("Licensed to", who), ("License", f"Key {info.get('k')} - "
                                   f"ends {info.get('x')}"),
            ("", "Not for resale")]
    return "".join(f"<tr><td style='padding:2px 16px 2px 0;color:#888'>"
                   f"{html_escape(k)}</td><td>{html_escape(v)}</td></tr>"
                   for k, v in rows)


def privacy_html():
    p = _pub()
    contact = p["contact"] or _no_contact()
    return f"""
<h2>Privacy</h2>
<p style='color:#888'>Updated {TERMS_DATE}</p>
<p><b>QuantiSheet does not send your documents or data to us.</b> It runs
on your computer and stores your work in your own files and folders. We
have no accounts for you to sign in to and we keep no copy of your
work.</p>
<h3>What stays on your computer</h3>
<ul>
<li>Your PDFs, markups, takeoff, estimates and job data (inside the PDFs
and in the folders you choose).</li>
<li>Settings, recent files, AutoSave recovery copies and the price database
(in {html_escape(settings.DIR)}).</li>
<li>AI features use a model running on this computer (the local AI runtime); nothing is
sent to an outside AI service. Your IT department can point QuantiSheet at
an local AI runtime server on another computer (the AIHost setting); then the text
the AI reads goes to that server.</li>
<li><b>Cloud AI with your own key</b>: off unless you turn it on in Review
&gt; AI Connection and type your own Cloud AI API key. Then the AI
features send what they ask, including the document text they read, to
the Cloud AI provider's API ({extnames.CLOUD_AI_HOST}) over HTTPS instead
of the local model, under your account with that provider and its terms. The key is kept on this
computer, encrypted by the computer's own key store (Windows' encryption,
the macOS Keychain or the Linux keyring); on a computer with none of these,
the AI Connection window says before you save that the key will be kept
unencrypted in QuantiSheet's settings file.</li>
<li><b>Another AI service with your own key</b>: off unless you turn it
on in Review &gt; AI Connection, pick a service (a preset service,
Preset D or any address you type) and type your own key for it. Then
the AI features send what they ask, including the document text they
read, to that service over HTTPS instead of the local model, under your
account with that service and its terms. Each service's key is kept on
this computer the same way. If you pick an AI program on
this computer instead (such as LM Studio), nothing leaves the
computer.</li>
<li><b>Your name on your work</b>: markups, measurements and records
carry the name set in QuantiSheet (your Windows user name unless you
change it). It is saved inside the PDFs and job files, so anyone you give
those files to can see it.</li>
<li><b>Time Log</b>: how long QuantiSheet is actively used on each job
and sheet is kept on this computer (Tools &gt; Time Log). It is not sent
anywhere.</li>
<li><b>License key and sign-in</b>: a license key is checked on this
computer, without contacting us. If a test copy asks for your work email
the first time it starts, the address is checked on this computer and is
not sent to us.</li>
<li><b>Back Office and ClaimIT</b> (optional programs) keep their own
records on this computer, in their own data folders. Back Office encrypts
Social Security numbers, tax IDs and bank details, and its backups are
encrypted.</li>
</ul>
<h3>What leaves your computer - only when you use it</h3>
<ul>
<li><b>Project sharing, live collaboration and signature requests</b> go
through the server you or your company set up (the relay). Whoever runs
that server holds that data.</li>
<li><b>Reviews with people outside the office</b>: when you choose Share
with people outside the office, the PDF, the markups, and the names and
companies people give pass through QuantiSheet's review server
(review.quantisheet.com, run on Cloudflare) to the people who have your
link. The server keeps none of it: it passes it along while the review
is open and forgets the review when everyone has left. Anyone with the
link can see that PDF until you stop sharing.</li>
<li><b>Send with QuantiLink</b>: the files you choose to send go to your
office's own QuantiLink server, together with your name (so the office
can see who sent them). Whoever runs that server holds those files. The
share links it gives back open the files for anyone who has the link,
until the link ends.</li>
<li><b>Back Office self-service</b> (optional): if your office runs the
Back Office self-service server, Publish and Pull send employee details
to it and bring requests and time punches back, only when someone clicks
them. Whoever runs that server holds that data.</li>
<li><b>the signature service</b>: documents you choose to send with the signature service go to
the signature service under its own terms.</li>
<li><b>Signature timestamps</b>: off unless a timestamp server has been
set for QuantiSheet. When one is set, signing a PDF sends that server a
fingerprint
of the document (not the document) to get a signed time.</li>
<li><b>Email</b> goes out through your own Outlook account.</li>
<li><b>A PDF dragged from an Outlook message</b> onto QuantiSheet is saved
on this computer (Downloads\\QuantiSheet) and opened. Only the PDF and
.zip attachments you drag (or, when you drag a whole email, the PDFs and
.zip files attached to it) are read; nothing else in the message is. The
PDFs in a dropped .zip are saved in the same place. From a saved email
(.eml or .msg) you open or drop, only the PDF and .zip attachments are saved; its
text is not read and the email is not kept.</li>
<li><b>Weather</b> for daily logs and <b>BLS price indexes</b> are fetched
from public services; only the location or index asked for is sent. A new
Owner Report fetches the weather and forecast (Open-Meteo) by itself when
the project has a location set.</li>
<li><b>Dropbox</b>: files you choose to send to or bring in from Dropbox go
through your own Dropbox account, under Dropbox's terms.</li>
<li><b>GC Portal</b> (Project &gt; GC Portal Link, only after you sign in): the
RFIs, pay applications and bid PDFs you choose to send go into the GC Portal
project you pick, through your own GC Portal sign-in, under the GC Portal's terms.
Your sign-in is kept encrypted on this computer.</li>
<li><b>Model Cloud</b> (Project &gt; Model Cloud Link, only after you
sign in): the RFIs, submittal packages, pay applications and bid PDFs you
choose to send go into the Model Cloud project you pick, through your own
Model Cloud sign-in, under the Model Cloud's terms. The same sign-in reads your
Bid Network Bid Board when you choose Sync in the Bid Board; nothing is
sent to Bid Network. Your sign-in is kept encrypted on this
computer.</li>
<li><b>Team Chat</b> (Project &gt; Team Chat, only after you paste a
channel's incoming webhook): the job updates that channel asked for (RFIs,
submittals, punch items, daily logs, change events, bid results, addenda
and a morning summary, with the job's and people's names in them) go from
this computer straight to that team chat
channel, under that service's terms. The webhook address is kept
encrypted on this computer; on the web it stays in your browser.</li>
<li><b>Bid invitations</b> sent from a project shared through your own
relay carry a small picture that tells your relay when the email was
opened, and the relay notes which bid files each invited company
downloads. This goes only to your own relay (Project &gt; Track When Bid
Invitations Are Opened turns the picture off).</li>
<li><b>OneDrive, SharePoint and Google Drive</b> (File &gt; Copies &amp;
Cloud, only after your company sets its own app ID and you sign in): files
you choose to open from or save to them go through your own Microsoft or
Google account, under that company's terms. The sign-in is kept on your
computer.</li>
<li><b>Site and address lookups</b> (aerial images, flood zones, wetlands,
addresses) send the address or map area you look up to public U.S.
government services (USGS, Census, FEMA, U.S. Fish and Wildlife).</li>
<li><b>Package status</b> (Package Tracker &gt; Check Status, only with a
carrier's keys you entered) sends just the tracking number to that
carrier (UPS, FedEx, USPS or DHL).</li>
<li><b>GC Portal Sign-In and Sync</b> (Project Center, only with your
company's own GC Portal app keys and after you sign in) reads the RFIs and
Submittals of the project you pick from the GC Portal. It sends your
sign-in to the GC Portal and nothing from your drawings or estimates, and
writes nothing there.</li>
<li><b>Accounting and supplier links</b> (Project Center &gt; Accounting
Link for Books Online, Xero and Acumatica; Estimating Tools &gt; Live
Supplier Prices for ABC Supply; only with your company's own keys or
sign-in for that service) read the costs of the job you pick, your item
costs, and your own prices for the items you ask about. They send your
sign-in and the item numbers you price to that service and nothing from
your drawings or estimates, and write nothing there. Reading the job cost
program and a Gusto payroll report file happens on your PC and uses no
internet.</li>
<li><b>Leads and homeowner packets</b> (Leads &amp; Homeowners) are kept on
this computer, or in the browser's own storage on the web. A homeowner
packet is a file you send yourself; the replies come back as files.
QuantiSheet sends nothing and has no server for them.</li>
<li><b>Links that open your web browser</b> (videos, code references,
carrier tracking pages, permit offices, the source code) take you to
those websites, which have their own privacy rules.</li>
<li><b>Report an Issue</b> writes an email in your own mail program with
what you typed, a screenshot you can drop, facts about the open drawing
(page count, sheet sizes, how many markups - never its content), and a
support summary (versions, settings summary, the recent log, crash and
freeze records) with email addresses, keys, your Windows user name and
network paths taken out. Nothing goes until you click Send; the drawing
itself goes only if you tick "Attach this drawing".</li>
</ul>
<p><b>Crash and freeze records</b> are written to your own data folder so
the next start can offer a report.</p>
<p><b>Error reports and usage statistics</b>: on its first start
QuantiSheet asks about each, and nothing is sent before you choose. Change
either at any time on the Help menu. <b>Send Error Reports
Automatically</b>: after an error QuantiSheet sends a short report - what
happened, the QuantiSheet and system versions, and where in the program
the error was - to our error tracker (Sentry, in the United States).
<b>Share Anonymous Usage Statistics</b>: the names of the menu commands
you use, the QuantiSheet and system versions and a random number made for
this copy go to our statistics service (PostHog, in the United States),
which is told not to work out a place from your internet address. Neither
sends drawings, job files, file or folder names, anything you type,
prices, email addresses, your name, your computer's name or the log.</p>
<p><b>Backups</b> made with Tools &gt; Back Up My QuantiSheet Data (and the
daily copy in Documents\\QuantiSheet Backups) hold your settings,
signing key, carrier keys and Back Office data. They stay where they are
saved; keep them somewhere private.</p>
{_updates_html()}
<p>IT can turn off the weather, site lookups, price indexes, the signature service,
Dropbox, the other cloud drives, GC Portal Link, Model Cloud Link, Team Chat, Send with QuantiLink, package status, automatic error reports and usage statistics
for everyone, each by its own setting or all at once (the OfflineMode
setting){_updates_it()}, the AI features (DisableAI) and Cloud AI or
another AI service with your own key (DisableCloudAI).</p>
<h3>Deleting your data</h3>
<p>Your drawings and job folders are yours and stay where you put them.
QuantiSheet's own settings, recovery copies and price database are in
{html_escape(settings.DIR)}; delete that folder to remove them. When you
uninstall a copy installed with the QuantiSheet setup, it asks whether to
remove that folder too; a Microsoft Store copy leaves it for you to
delete.</p>
<p>Questions: {contact}.</p>
"""


def _updates_html():
    """The update paragraph: what this copy does about updates."""
    from . import betalicense, macstore, updatecheck
    if macstore.is_store_build():
        return ("<p><b>Updates</b>: this copy is updated by the Mac App "
                "Store - QuantiSheet never downloads or installs updates "
                "itself and doesn't check for them.</p>")
    if betalicense.is_store():
        return ("<p><b>Updates</b>: this copy is updated by the Microsoft "
                "Store - QuantiSheet never downloads or installs updates "
                "itself. Once a day (and when you choose Help &gt; Check for "
                "Updates Now) it asks the Microsoft Store on this PC whether "
                "an update is waiting, and if so shows a reminder; the Store "
                "does the download and install. Nothing is sent to us. Turn "
                "the reminder off with Help &gt; Check for Updates "
                "Automatically.</p>")
    if updatecheck.team_build():
        return ("<p><b>Update check (team copy)</b>: once a day, and when "
                "you choose Help &gt; Check for Updates Now, QuantiSheet "
                "downloads a small file that says which version is newest. "
                "It sends no documents, settings, names, email addresses, "
                "license or computer IDs - only a plain web request (which, "
                "like any web request, shows your internet address to the "
                "server). An update downloads and installs only when you "
                "click Update now; QuantiSheet then closes, updates and "
                "opens again by itself. Turn it off "
                "with Help &gt; Check for Updates Automatically.</p>"
                "<p><b>Error reports (team copy)</b>: when Help &gt; Send "
                "Error Reports Automatically is on, the team copy also "
                "sends the same short report to the QuantiSheet team's "
                "own receiver.</p>")
    if betalicense.is_linux():
        return ("<p><b>Updates</b>: this copy never checks for, downloads "
                "or installs updates. To update, download the newer "
                "AppImage or .deb from quantisheet.com and use it in "
                "place of this one; your settings and jobs stay.</p>")
    return ("<p><b>Updates</b>: this copy doesn't check for updates; ask "
            "the person or company who gave it to you.</p>")


def _updates_it():
    from . import betalicense, updatecheck
    if updatecheck.team_build():
        return ", the team copy's update check (DisableUpdateCheck)"
    if betalicense.is_store():
        return ", the update reminder (DisableUpdateCheck)"
    return ""


def html_escape(s):
    import html
    return html.escape(str(s))


# name, license, used for
THIRD_PARTY = [
    ("PyMuPDF / MuPDF (Artifex)", "GNU AGPL v3, or a commercial license "
     "from Artifex", "Reading, drawing and writing PDFs"),
    ("Qt for Python (PySide6)", "GNU LGPL v3", "The window and controls"),
    ("OpenCV", "Apache 2.0", "Auto takeoff, symbol counts, overlay"),
    ("NumPy", "BSD 3-Clause", "Image and grid calculations"),
    ("pyHanko", "MIT", "Digital signatures"),
    ("cryptography", "Apache 2.0 or BSD", "Certificates and encryption"),
    ("Pillow", "MIT-CMU (HPND)", "Images"),
    ("pyHanko certvalidator and asn1crypto", "MIT",
     "Checking signing certificates"),
    ("ezdxf", "MIT", "AutoCAD DXF import and export"),
    ("openpyxl", "MIT", "Reading and writing Excel workbooks"),
    ("python-pptx", "MIT", "Writing PowerPoint files"),
    ("lxml (with libxml2 and libxslt)", "BSD 3-Clause; MIT",
     "Reading and writing the XML inside Office files"),
    ("Shapely (with GEOS)", "BSD 3-Clause; GEOS is GNU LGPL v2.1",
     "Shapes and areas for takeoff and generated drawings"),
    ("OpenBLAS (inside NumPy)", "BSD 3-Clause", "Fast number work"),
    ("fontTools", "MIT", "Reading fonts for PDF text"),
    ("aiohttp, multidict, yarl, frozenlist", "Apache 2.0",
     "A web-request library that comes with another component"),
    ("certifi", "Mozilla Public License 2.0",
     "The list of trusted web certificates"),
    ("tzdata", "Apache 2.0", "Time zones"),
    ("Modulor", "MIT", "Generate Set: walls, openings and rooms "
     "(the drawing kernel)"),
    ("manifold3d", "Apache 2.0", "Geometry used by Modulor"),
    ("websockets", "BSD 3-Clause", "Live collaboration and the relay"),
    ("pywin32 (Windows)", "PSF license", "Outlook email"),
    ("PyObjC (macOS)", "MIT", "Keeping access to picked files in the "
     "Mac App Store copy"),
    ("keyring (Mac and Linux)", "MIT", "Keeping keys in the system "
     "keychain"),
    ("Tesseract OCR (optional)", "Apache 2.0", "Making scans searchable"),
    ("Ghostscript (optional)", "GNU AGPL v3", "PDF/A conversion"),
    ("the local AI runtime and Llama 3.2 (optional)", "MIT; Llama 3.2 Community "
     "License", "Local AI features"),
    ("Liberation Sans 2.1.5 (Red Hat; Arimo digitized data, Google)",
     "SIL Open Font License 1.1 (text in app/data/fonts/OFL.txt)",
     "The font embedded in the Weekly Owner Report PDF"),
    ("Dancing Script (Impallari Type; the Dancing Script Project Authors)",
     "SIL Open Font License 1.1 (text in "
     "app/data/fonts/DancingScript-OFL.txt)",
     "The script font for text on a PDF (Edit Text, Text Box, Callout, "
     "Fill Text), embedded in the PDF where it is used"),
    ("fontkit (web version)", "MIT",
     "Lets the web version write the script font into a PDF"),
    ("Kargul Calender Design Prototype (Kargul Studio) - design only, "
     "no code included", "MIT (Copyright (c) 2026 Kargul Studio)",
     "The look of the project Calendar page"),
    ("Python", "PSF license", "The language QuantiSheet is written in"),
]


def third_party_html():
    rows = "".join(f"<tr><td style='padding:4px 14px 4px 0'><b>"
                   f"{html_escape(n)}</b></td><td style='padding:4px 14px "
                   f"4px 0'>{html_escape(l)}</td><td>{html_escape(u)}</td>"
                   "</tr>" for n, l, u in THIRD_PARTY)
    return f"""
<h2>Third-party licenses</h2>
<p>QuantiSheet is built on these open-source components. Each is used under
its own license; their full texts come with each package.</p>
<table cellspacing=0><tr><th align=left>Component</th><th align=left>
License</th><th align=left>Used for</th></tr>{rows}</table>
<p style='color:#888'>Components under the GNU AGPL (MuPDF, Ghostscript)
require the program's source to be offered to its users, unless a
commercial license is obtained from Artifex. QuantiSheet's source for
this version is offered under the GNU AGPL v3; Help &gt; About shows
where. Qt (LGPL) and GEOS (LGPL) are separate library files that you may
replace with your own builds.</p>
"""


def versions():
    out = [("QuantiSheet", version_label()),
           ("Python", platform.python_version()),
           ("Windows" if sys.platform == "win32" else "System",
            platform.platform())]
    try:
        import fitz
        out.append(("PyMuPDF", getattr(fitz, "VersionBind", "")))
    except Exception:
        logging.getLogger(__name__).debug("ignored error", exc_info=True)
    try:
        import PySide6
        from PySide6.QtCore import qVersion
        out.append(("Qt", f"{qVersion()} (PySide6 {PySide6.__version__})"))
    except Exception:
        logging.getLogger(__name__).debug("ignored error", exc_info=True)
    try:
        import cv2
        out.append(("OpenCV", cv2.__version__))
    except Exception:
        logging.getLogger(__name__).debug("ignored error", exc_info=True)
    return out


def update_status(now=None):
    """" · Up to date · last checked Nov 4, 2:10 PM" (Nov 4, review
    Part F), or "" when this copy doesn't check. The Microsoft Store
    copy says what the Store has for it, not "Up to date"."""
    import time
    from . import updatecheck
    try:
        if not (updatecheck.team_build() or _store()):
            return ""
        last = float(settings.get(updatecheck.S_LAST) or 0)
    except Exception:                                     # noqa: BLE001
        return ""
    if not last:
        return " · not checked yet (Help &gt; Check for Updates Now)"
    waiting = None
    try:
        waiting = updatecheck.waiting()
    except Exception:                                     # noqa: BLE001
        waiting = None
    when = time.strftime("%b %d, %I:%M %p", time.localtime(last)) \
        .replace(" 0", " ")
    if _store() and not updatecheck.team_build():
        # the Store copy only knows what the Microsoft Store has for it:
        # "Up to date" read as "the newest QuantiSheet there is" (Nov 12)
        state = ("an update is ready in the Microsoft Store" if waiting
                 else "No update is waiting in the Microsoft Store "
                      "(updates come through the Store)")
    else:
        state = (f"version {waiting['version']} is ready to install"
                 if waiting else "Up to date")
    auto = "" if updatecheck.enabled() else " · automatic checks are off"
    return f" · {state} · last checked {when}{auto}"


def _store():
    try:
        from . import betalicense
        return betalicense.is_store()
    except Exception:                                     # noqa: BLE001
        return False


def about_html():
    p = _pub()
    rows = "".join(f"<tr><td style='padding:2px 16px 2px 0;color:#888'>"
                   f"{html_escape(k)}</td><td>{html_escape(v)}</td></tr>"
                   for k, v in versions())
    contact = ""
    if p["contact"]:
        contact += f"<p>Support: <a href='mailto:{p['contact']}'>" \
                   f"{html_escape(p['contact'])}</a></p>"
    if p["website"]:
        contact += f"<p><a href='{p['website']}'>{html_escape(p['website'])}"\
                   "</a></p>"
    return f"""
<h1 style='margin-bottom:0'>QuantiSheet</h1>
<p style='margin-top:4px'>Version {version_label()}{update_status()}</p>
<p>Drawings, PDF editing, markup, takeoff, estimating, scheduling and
project control in one program.</p>
{contact}
<table cellspacing=0>
<tr><td style='padding:2px 16px 2px 0;color:#888'>Developer</td>
<td>{html_escape(developer())}</td></tr>{license_rows()}{rows}
<tr><td style='padding:2px 16px 2px 0;color:#888'>Settings and data</td>
<td>{html_escape(settings.DIR)}</td></tr>
<tr><td style='padding:2px 16px 2px 0;color:#888'>Terms</td>
<td>Version {TERMS_VERSION}, {TERMS_DATE}</td></tr></table>
{source_line()}<p style='color:#888'>© 2026 {html_escape(p.get('legal_name') or p['name'])}. Built with
open-source software - see Third-Party Licenses.</p>
"""


class LegalDialog(QDialog):
    """About / Terms / Privacy / Third-party licenses, one tab each."""
    PAGES = (("About", about_html), ("Terms of Service", terms_html),
             ("Privacy", privacy_html),
             ("Third-Party Licenses", third_party_html))

    def __init__(self, parent=None, page="About"):
        super().__init__(parent)
        self.setWindowTitle("About QuantiSheet")
        self.resize(760, 620)
        v = QVBoxLayout(self)
        self.tabs = QTabWidget()
        self.browsers = {}
        for name, fn in self.PAGES:
            b = QTextBrowser()
            b.setOpenExternalLinks(True)
            b.setHtml(fn())
            self.tabs.addTab(b, name)
            self.browsers[name] = b
        v.addWidget(self.tabs, 1)
        row = QHBoxLayout()
        copy = QPushButton("Copy System Info")
        copy.clicked.connect(self.copy_info)
        save = QPushButton("Save as PDF…")
        save.clicked.connect(lambda _c=False: self.save_pdf())
        for b in (copy, save):
            b.setAutoDefault(False)
        row.addWidget(copy)
        row.addWidget(save)
        row.addStretch()
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.reject)
        row.addWidget(bb)
        v.addLayout(row)
        self.show_page(page)

    def show_page(self, name):
        for i in range(self.tabs.count()):
            if self.tabs.tabText(i) == name:
                self.tabs.setCurrentIndex(i)

    def info_text(self):
        lines = [f"{k}: {val}" for k, val in versions()]
        lines.append(f"Data folder: {settings.DIR}")
        return "\n".join(lines)

    def copy_info(self):
        QGuiApplication.clipboard().setText(self.info_text())
        return self.info_text()

    def save_pdf(self, path=None):
        name = self.tabs.tabText(self.tabs.currentIndex())
        if not path:
            path, _ = QFileDialog.getSaveFileName(
                self, "Save as PDF", f"QuantiSheet - {name}.pdf",
                "PDF (*.pdf)")
        if not path:
            return None
        import fitz
        html = dict(self.PAGES)[name]()
        doc = fitz.open()
        story = fitz.Story(html=html)
        writer = fitz.DocumentWriter(path)
        rect = fitz.paper_rect("letter")
        where = rect + (54, 54, -54, -54)
        more = True
        while more:
            dev = writer.begin_page(rect)
            more, _ = story.place(where)
            story.draw(dev)
            writer.end_page()
        writer.close()
        doc.close()
        return path
