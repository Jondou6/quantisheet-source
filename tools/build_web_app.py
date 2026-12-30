"""Build QuantiSheet on the web (Dec 1, Jon: a web version for phones and
tablets, to live on quantisheet.com) as a folder of plain files any web
host can serve, and a .zip of it.

    python tools/build_web_app.py [OUT_DIR] [--no-estimate] [--no-check]
    python tools/build_web_app.py --store-app [OUT_DIR] ...

--store-app makes the copy that goes inside the iPhone, iPad and Android
apps only (default OUT_DIR web_app/dist-store, zip
release/web/quantisheet-store-<version>.zip): the public files plus Auto
Takeoff (web-auto.js and the takeoff engines in
tools/web_modules_store.txt). Never put it on quantisheet.com: the
takeoff engines stay out of the public web files (Jon, Dec 10 2026), and
the public build still refuses them.

The deploy check (tools/web_test/deploy_check.js) runs on every build
before the zip is made; a build that fails it is not zipped.

OUT_DIR (default web_app/dist) gets:
    index.html           the viewer itself, for /app/ (noindex, nofollow,
                         as the site's header; the viewer page under pdfjs/web/ is noindex and
                         names /app/ as canonical)
    pdfjs/build, web     Mozilla's PDF.js 4.10.38 (Apache-2.0), the same
                         copy the browser add-on carries
    takeoff.js           the add-on's takeoff column (shared file)
    web-qs.js            this web version's own page script
    sample/practice-floor-plan.pdf
                         a made-up floor plan at 1/4" = 1'-0" for Try
                         Sample Floor Plan on the first screen
    web-tone.js          Drawing Color: the drawing in grey or faded grey (Dec 23)
    web-print.js         Print Preview: each page on its paper, with edits,
                         markups and takeoff, before it prints; Print opens
                         it first (Dec 29)
    web-lang.js          the screens in Spanish (Dec 21) and French
                         (Dec 22): the desktop's word lists (lang/es.json
                         and lang/fr.json, from app/data/lang) put over
                         the page's English as it shows; Language
                         (Idioma, Langue) on the first screen, the >>
                         menu and the phone's More tools. PDF.js's own
                         buttons use pdfjs/web/locale/es-ES and fr
                         (Mozilla's)
    web-telemetry.js     error reports (Sentry) and anonymous usage
                         statistics (PostHog), only after the person
                         chooses on the first-time bar or Privacy Choices
    web-brand.js         the website's brand strip: logo and home link,
                         Get the app (/#platforms), the platforms line
                         (not inside the phone and tablet apps)
    web-edit.js          full PDF editing (text, white-out, redact, shapes,
                         pages, Undo and Redo), with pdf-lib.min.js (pdf-lib
                         1.17.1, MIT)
    web-redact.js        redaction that keeps the page as text (the
                         desktop's, run by the PDF engine) and Search & Redact
    web-compliance.js    Batch Compliance & Redaction: several PDFs redacted
                         and proven by the desktop's code, one zip back
    web-sign.js          Fill & Sign: signature, initials, text, check
                         marks and the date, placed with a finger
    web-phone.js         the phone layout (under 700 px): the same tools in
                         touch-sized bars along the top and bottom
    web-tablet.js        the iPad layout: the desktop's, sized for fingers
    web-pdf.js           PDF Tools: links, stamps, bookmarks, page clean-up
                         and accessibility, with the desktop's own code
    web-ocr.js           Make Searchable (OCR): scanned pages read on the
                         device (ocr/: tesseract.js 7, Apache-2.0, with its
                         English data), written by the desktop's OCR code
    web-formcalc.js      form calculations and number formats worked out
                         without running any script in the PDF
    web-protect.js       Password & Split: password protect, remove
                         security, split and extract (the desktop's code)
    help/                the Features and How-To Guide (PDF) the first
                         screen's guide button opens
    web-review.js        Review with others: start a live review of the
                         PDF and invite guests by a link (the one tool that
                         sends the PDF off the device, through the review
                         server, and only when asked), or join one
    web-tools.js         Tool Chest: saved takeoff tools (a name and a kind
                         of measurement), tool set files from a computer
    web-3d.js            3D Check View: the page's takeoff stood up in 3D
                         (the shapes come from app/view3d.py)
    web-space.js         more room for the drawing (Dec 16): Fit Width on
                         open, panels closed, thin scrollbars, the page
                         number while scrolling, Space-drag pan
    web-read.js          Read Aloud: the page said by the device's own
                         voice (speechSynthesis)
    web-translate.js     Translate Document: a translated copy of the PDF,
                         the words replaced in place by the desktop's
                         code; translated on the device (translate/:
                         the Bergamot engine and Mozilla's Firefox
                         translation models, MPL-2.0)
    web-bidprep.js       Bid Prep: the spec book's bid forms, insurance,
                         LDs, builder's risk, allowances, alternates and
                         unit prices with their pages; clickable contents
    web-rfipin.js        New RFI Here: a pin on the drawing and its RFI
                         in the job's RFI log (the desktop's rfilog.py)
    web-field.js         punch pins with photos and voice notes, sub packets, 360 site walk, daily log
    web-offline.js       works offline (Dec 22): registers sw.js (written by
                         offline_worker from web_app/sw.js), which keeps the
                         app on the device; Get Ready for Offline keeps the
                         engine too; a new version switches when no PDF is open
    web-ai.js            AI on phones (Dec 22): the person's own Cloud AI key,
                         kept encrypted on the device; the prompts go from the
                         device to the AI; app/fieldai.py makes and checks them
    web-ifc.js           3D Model: an IFC model's quantities onto the
                         estimate, the model beside the drawings, and
                         clashes between models (BCF out)
    web-count.js         Count Symbol: box one symbol, every copy found
                         (the desktop's autocount.py), checked, counted
    web-site.js          Aerial Site Takeoff: the free USGS photo of a site
                         by address as a page in real feet, site items,
                         Find Turf & Pavement and trade quantities (the
                         desktop's aerial.py, sitetakeoff.py and
                         aerial_find.py). This device fetches the photo
                         from imagery.nationalmap.gov and the address from
                         nominatim.openstreetmap.org
    web-chat.js          Team Chat: job updates to the user's own Chat A,
                         Chat B or Chat C channel (chatpost.py cards)
    open.html, open.js   where Team Chat's buttons land: opens QuantiSheet
                         on a computer (quantisheet://item?...), or says
                         which job, item and sheet it is
    web-bidboard.js      Bid Board: every bid, won or lost and why, the
                         hit rate by GC, public / private, trade and
                         state, client meeting notes, and the proposal's
                         Why Us section (app/webapi_bidboard.py)
    web-homeowner.js     Leads and Homeowner Packets: the sales list with
                         follow-ups due, and the one-file packet a
                         homeowner answers (app/webapi_homeowner.py)
    web-sync.js          Sync and Excel: the Sync Folder (Bid Board and
                         cost edits shared through OneDrive, Dropbox,
                         Google Drive or iCloud Drive - a folder in Chrome
                         and Edge, one sync file on a phone or tablet)
                         and Excel Live Sync with the bid workbook
                         (app/webapi_sync.py)
    web-markups.js       the Markups List: every markup in the PDF (page,
                         kind, author, date, words), Go to, Delete and
                         Download CSV
    web-keys.js          the keys the website names: F1 the guide, Ctrl+K
                         (Command+K) Command Search over every tool
    web-ask.js           Ask the Project: a question in plain words
                         answered from the open PDF - the figure, its
                         sentence and its page (app/askproject.py)
    web-aiapps.js        Use With an AI App (Dec 29): the request and the
                         page copied to the person's own AI chat app, its
                         answer pasted back, checked and made as ticked
                         changes with Undo (app/ai_package.py)
and release/web/quantisheet-web-<version>.zip beside it.

Nothing in it talks to a server: the PDF is opened from the device and
stays there. The one exception is Team Chat, and only after the user
pastes their own channel's webhook: an update they post goes from the
browser straight to that channel. Aerial Site Takeoff fetches a public
photo and an address lookup from this device; the PDF is not sent.
A review someone starts with Review with others sends the PDF to the
people invited (web-review.js).
"""
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXT = os.path.join(ROOT, "browser_extension")
OLD_LINES = ('  <script src="../../core.js"></script>\n'
             '  <script src="../../viewer-qs.js"></script>\n'
             '  <script src="../../takeoff.js"></script>\n')
SCRIPTS = ("web-telemetry.js", "web-lang.js", "web-tone.js", "web-print.js", "pdf-lib.min.js", "web-qs.js", "web-brand.js", "takeoff.js", "web-edit.js",
           "web-redact.js", "web-jobs.js", "web-py.js", "web-estimate.js", "web-bid.js",
           "web-calc.js", "web-pdf.js", "web-bidprep.js", "web-rfipin.js",
           "web-field.js", "web-ifc.js", "web-count.js", "web-site.js", "web-extnames.js", "web-chat.js", "web-sign.js", "web-phone.js", "web-tablet.js",
           "web-ocr.js", "web-protect.js", "web-compliance.js", "web-formcalc.js",
           "web-bidboard.js", "web-homeowner.js", "web-ask.js", "web-review.js",
           "web-translate.js", "web-tools.js", "web-read.js",
           "web-3d.js", "web-sync.js", "web-markups.js", "web-keys.js", "web-space.js",
           "web-offline.js", "web-ai.js", "web-aiapps.js")

# Web stage W3: the desktop's own estimating code, run in the browser by
# Pyodide 0.29.5 (Python 3.13, WebAssembly) with PyMuPDF 1.26.3. The
# Pyodide files are not kept in git: they come from QS_PYODIDE (default
# _incoming/pyodide/, fetched by Chief with their sha256 in README.txt).
PYODIDE_CORE = "pyodide-core-0.29.5.tar.bz2"
PYODIDE_SHA = {
    "pyodide-core-0.29.5.tar.bz2":
        "ab08aafc11a3c9a0fe73825eb2cec78bda9464348dd17414e7ec0132ef3451e8",
    "pymupdf-1.26.3-cp313-none-pyemscripten_2025_0_wasm32.whl":
        "60eb2b1d1f7ed467e6a5a464cb6932059717be4841f788cc8e10b57e23d0265d",
    "micropip-0.11.1-py3-none-any.whl":
        "a5569ea4002b9cdd6cf50eda0c14fb3fcb0da9d8c702feadcfd04459b4c3040a",
    "packaging-26.2-py3-none-any.whl":
        "7a0e80a4de677fefa2782ea4d34063708a3ac3d54469298f22cedcc4c7bebb4b",
    "openpyxl-3.1.5-py2.py3-none-any.whl":
        "5282c12b107bffeef825f4617dc029afaf41d0ea60823bbb665ef3079dc79de2",
    "et_xmlfile-2.0.0-py3-none-any.whl":
        "7a91720bc756843502c3b7504c77b8fe44217c85c537d85037f0f536151b2caa",
    "sqlite3-1.0.0-cp313-cp313-pyemscripten_2025_0_wasm32.whl":
        "3d64fee45743c2d9662110709086b342a226389253b0ea7f531a92845b008fea",
}
# wheels Chief adds later are taken when present (their sha256 in README)
# loaded only when a tool needs them (the revision tracker's sheet
# alignment): numpy and OpenCV, from the same release (sha256 below)
# segno (pure Python, BSD-3-Clause) draws QR codes for PDF Tools > Add a
# QR Code; from PyPI, installed from this folder the first time it's used
# shapely (BSD-3-Clause, with GEOS, LGPL-2.1, inside it), from the same
# Pyodide release: AI Takeoff's exterior walls, roofs and site areas
# (Auto Takeoff, Dec 10); without it those parts say they were left out
PYODIDE_OPTIONAL = ("numpy-2.2.5-cp313-cp313-pyemscripten_2025_0_wasm32.whl",
                    "opencv_python-4.11.0.86-cp313-cp313-pyemscripten_2025_0_wasm32.whl",
                    "segno-1.6.6-py3-none-any.whl",
                    "shapely-2.0.7-cp313-cp313-pyemscripten_2025_0_wasm32.whl")
PYODIDE_SHA_OPTIONAL = {
    "numpy-2.2.5-cp313-cp313-pyemscripten_2025_0_wasm32.whl":
        "800c98edc0c864dfa49f07005680c699b4b42b84eae1f8cb19d35b3634e7f05c",
    "opencv_python-4.11.0.86-cp313-cp313-pyemscripten_2025_0_wasm32.whl":
        "eb9feb15145b633f2bdc7e9a4758d73dab5be2904d34433391c86e8734c033d9",
    "segno-1.6.6-py3-none-any.whl":
        "28c7d081ed0cf935e0411293a465efd4d500704072cdb039778a2ab8736190c7",
    "shapely-2.0.7-cp313-cp313-pyemscripten_2025_0_wasm32.whl":
        "586daa7290c2d309f9e8d14589d4aa940b1d84502defb3adecc23e17897e476d",
}
CORE_FILES = ("pyodide.js", "pyodide.mjs", "pyodide.asm.js", "pyodide.asm.wasm",
              "python_stdlib.zip", "pyodide-lock.json")
# the app's data the estimate needs (not help, fonts or the ADA files)
APP_DATA = ("costbooks", "assembly_catalog.csv", "heavy_starter.json",
            "assembly_codes_TEMPLATE.csv", "whats_new.json",
            "regional_costs.json")


# only in the copy inside the store apps (--store-app): Auto Takeoff
STORE_SCRIPTS = ("web-auto.js", "web-parts.js")   # web-parts: Dec 29, gaps 28-30


def store_app():
    """True for the copy that goes inside the iPhone, iPad and Android
    apps (--store-app), never for quantisheet.com."""
    return os.environ.get("QS_WEB_TARGET") == "store"


def scripts():
    return SCRIPTS + (STORE_SCRIPTS if store_app() else ())


def new_lines(ver):
    """The web version's scripts, each with ?v=<version> so a browser
    holding an older copy fetches the new one (Chief's fix, Dec 1)."""
    return "".join(f'  <script src="../../{n}?v={ver}"></script>\n'
                   for n in scripts())
# /app/ is the viewer itself (Dec 11: a meta-refresh stub there was a page
# search engines skipped). The same page as pdfjs/web/viewer.html with a
# <base> so its relative addresses (../build/pdf.mjs, viewer.css,
# ../../web-qs.js) still reach pdfjs/web/; the base is relative, so the
# folder works wherever it is served (/app/ on quantisheet.com, / in the
# tests and inside the phone and tablet apps). Its own title and
# description, and the only page of the two that search engines index.
INDEX_TITLE = ("QuantiSheet on the web: plan takeoff and PDF tools in your "
               "browser")
INDEX_DESCRIPTION = (
    "QuantiSheet on the web: open a construction plan PDF in your browser, "
    "set the scale and measure lengths, areas and counts, or edit, sign and "
    "fill in a PDF. Your file stays on your device.")
CANONICAL = "https://quantisheet.com/app/"
NOSCRIPT = ('<noscript><p>QuantiSheet on the web needs JavaScript. '
            '<a href="/">Go to quantisheet.com</a>.</p></noscript>')


# The web stage (Jon's order, Dec 1: W1 editing, W2 jobs, W3 estimate, W4
# bid tools, W5 the rest; W6 the phone and iPad layouts, web-phone.js and
# web-tablet.js). Part of the
# web version's own number, so each stage is a new number even when the
# desktop's hasn't moved.
# w8f: w8e + chief's buyer test P0 fixes: a scale change asks Rescale or Keep and each measurement keeps its own scale, Undo steps back through each action, a reopened PDF asks before bringing kept measurements back, the Leveling Board shows lump-sum quotes, a dialog's OK press survives a redraw (change orders), typing in a table cell survives a redraw (pay apps) (Dec 16)
# w8g: w8f + a computer's top row keeps eight tools and puts the rest under More (no sideways scroll), and on an iPad the takeoff column starts below the Fill & Sign bar, the Excel workbooks end with OH/profit/bid total, the punch list downloads as PDF or Excel, zoomed-out snap prefers a wall's corner to a dimension tick, and Count Symbol is stricter on small symbols with a Tick at certainty choice (Dec 16)
# w8h: w8g + the Calculators card home (search, answer first, big Copy and Add to Estimate), Imperial / Metric, and Tiles & Flooring, Plaster & Stucco, Framing & Lumber, Steel & Rebar Weight, Unit Converter, Concrete bagged and site mix (Dec 18)
# w8i: w8h + quanticalc 0.3.1, the Dec 20 review fixes: the Calculator card carries on from the full answer, leading zeros, ! and % after brackets; drywall tape on the face layer only, built-up posts (Kf), LRFD design strength, 60/75 C terminations and continuous loads, timber sizes, N.m in Metric; a choice refreshes the answer at once (Dec 20)
# w8j: w8i + the calculators no longer make an iPhone zoom in: the search box, the switch-calculator list and every box are 16px on a touch screen; quanticalc 0.3.2 (Dec 20)
# w8k: w8j + screens in Spanish (Language (Idioma), web-lang.js, lang/es.json, the PDF viewer in es-ES) and the sub punch packet in Spanish (Dec 21)
# w8l: w8k + 2,779 more Spanish phrases for the windows (lang/es.json "phrases"; Dec 21)
# w8m: w8l + the QuantiSheet mark (light watermark, footer with quantisheet.com and the Free Edition notice, rights in the PDF properties) on proposal, quote and estimate PDFs (app/qs_mark.py, Dec 21)
# w8n: w8m + sub quotes read as subs really send them (table rows, lump sums, the usual total wordings, letterhead bidder names, alternates, cleaner exclusions; drawings and spec sheets left out) and Whole Bid Folder on the Leveling Board, one Excel file per trade (app/level_folder.py, Dec 21)
# w8o: w8n + chief's rerun fixes for sub quotes: a liability cap never read as the price, "Amount Due", "Client Total", "in the amount of", totals beside a sales-tax note, unit-price and option quotes named, spec sheets and manuals not called drawings, better bidder names, terms kept out of exclusions (Dec 22)
# w8p: w8o + screens in French (Language (Idioma, Langue) > Français, lang/fr.json, the PDF viewer in fr) and the sub punch packet in French (Dec 22)
# w8q: w8p + Daily Log in the Field app (the day's weather, crews, work,
# delays, deliveries, visitors, equipment, safety and inspections with
# photos and voice notes, kept inside the PDF; app/fielddaily.py) (Dec 22)
# w8r: w8q + works offline (sw.js keeps the app on the device, Get Ready
# for Offline keeps the engine; web-offline.js) (Dec 22)
# w8s: w8r + Field > Merge Another Copy (another copy's punch items, daily
# logs, photos and voice notes joined in, nothing overwritten;
# app/fieldmerge.py) (Dec 22)
# w9g: w9f + the script font (Script, Script Bold) in Edit > Text, written into the PDF with fontkit (Dec 22)
# w9h: w9g + Batch Compliance & Redaction (Find & Redact > Many PDFs at once; More > Batch Redact on phones) (Dec 22)
# w9i: w9h + Drawing Color: the drawing in Full Color, Grey or Faded Grey so takeoff colours stand out (web-tone.js) (Dec 23)
# w9j: w9i + quanticalc 0.4.0: the Feet-Inch keypad on the Calculator card, and Stairs, Triangles & Rafters and Circles & Arcs cards (Dec 23)
# w9k: w9j + quanticalc 0.4.1: Fence & Deck, Pavers & Parking and Siding & Trim cards, recently used first (Dec 23)
# w9l: w9k + Client Proposal from Award on the Leveling Board, the Payment Schedule and Alternates tabs and Create Signature Packet in Create Proposal (PR 253, chief's Feature #5 Phase 1) (Dec 23)
# w9m: w9l + Leveling Board totals match the quotes: the stated total kept, two quotes from one company, no hidden plugs, "Base Total" a subtotal (Dec 23)
# w9n: w9m + quanticalc 0.6.4: Stairs to IRC or IBC with landings and a drawing, Ramps (ADA), Egress, Spacing & Balusters, Lumber & Cut List and Retaining Walls cards, "How it's worked out" steps, the disclaimer under every answer and on copied results (Dec 28)
# w9o: w9n + Print Preview: Print shows each page on its paper first (pages, paper, portrait or landscape), with edits, markups and takeoff (web-print.js) (Dec 29)
# w9p: w9o + Auto Takeoff in the copy inside the iPhone, iPad and Android apps only (--store-app: web-auto.js and the takeoff engines; the public build still refuses them; Dec 29)
# w9q: w9p + AI Takeoff in the apps shows what it found before drawing, asks about spaces it isn't sure of, writes each sheet's rooms, walls and counts as their own step to take off again, never draws over your own takeoff, warns about sheets nothing was taken from and counts that differ between disciplines, has Double-check (a second pass) and Measuring rules (Dec 29)
# w9r: w9q + measurement standards (NRM2, CESMM, POMI) for the job: small cut-outs the standard leaves in are not taken off an area, in the totals and saved with the job; chosen in the apps' AI Takeoff Measuring rules (Dec 30); AI Takeoff checks each sheet's scale against its door swings (app.door_scale in the apps)
# w9s: w9r + AI Takeoff in the apps: Ask about spaces it isn't sure of can be turned off (kept on the device), the list before drawing says it is the rehearsal, and each question and second-pass disagreement shows a possible cost where the estimate prices the item; Run as a queue: pick the AI jobs, each with its ticket and stop rules (no sheets, a check figure over its limit), ending with Review takeoff (Dec 30)
WEB_STAGE = "w9s"
SCRIPT_FONT_FILES = ("DancingScript-Regular.ttf", "DancingScript-Bold.ttf",
                     "DancingScript-OFL.txt")
LANG_CODES = ("es", "fr")      # the screens' word lists (app/data/lang)
# w8e: w8d + more room for the drawing: Fit Width on open, panels closed, thin scrollbars, the page number while scrolling, Space-drag pan (web-space.js, Dec 16)
# w8d: w8c + chief's buyer test fixes: F1 opens the guide and Ctrl+K Command Search (web-keys.js), Erase takes a click on the label or near the line, a typed unit cost survives adding a line, Esc finishes the run or area (Dec 16)
# w8c: w8b + the 1.1.65 web tools from the Dec 9-12 line: Bid Board, Leads & Homeowners, Ask the Project, Review with others, Translate, Tool Chest, Read Aloud, 3D Check View, Sync and Excel (Dec 16)
# w8b: w8a + Get the app and the logo work on a phone (the hidden toolbar took their taps), Get the app in the phone's More and More tools (Dec 15)
# w7z: w7y + chief's PR 148 check: a table heading the next page repeats isn't a running header; a section that prints its end keeps its pages (Dec 15)
# w7y: w7x + chief's second Textile Court check: pre-bid "none" when the book chose it, a heading kept when the line is its subject, the section list cut back (Dec 15)
# w7x: w7w + Bid Prep citations fixed from chief's Textile Court check: the right section after a section with no end, no page headers / footers in sentences, no heading fragments on the watch list (Dec 15)
# w7w: w7v + Bid Prep cited lines: tap a line to see its sentence highlighted, Mark It in the Book, the watch list (Dec 15)
# w7v: w7u + the Santa hat worn by the "M" of "Merry Christmas" on the first screen: brim on the letter's cap height, tilted, at desktop and phone widths (chief, Dec 15)
# w7u: w7t + Haul in the Calculators window (answer first, no PDF; Estimate's Haul Calculator opens it) and More calculators: Date and Time, Wood Sheathing, Traced Grades (Dec 15)
# w7s: w7r + Client Selections: picks against allowances, options with pictures, client approval, client sheet PDF, overages to the estimate (Dec 12)
# w7r: Custom Forms: make, fill in, PDF and CSV, on the first screen's tools and Estimate > More tools > Field (Dec 12)
# w7q: w7p + Earthwork From Traced Grades in Estimate > More tools > Civil: cut/fill from EG / FG contours, strip, shrink, swell, map PDF (Dec 12)
# w7p: w7o + Customer Campaigns in the service tools: email (mail app) and postcards to past customers; Reminders & Reviews opens on the web (Dec 12)
# w7o: w7n + Aerial Site Takeoff (web-site.js): the USGS photo of a site by address, site items, Find Turf & Pavement and trade quantities (Dec 12)
# w7n: w7m + Team Chat: new RFI pins and field updates to the job's Chat A, Chat B or Chat C channel; open.html for the chat buttons
# w7m: w7l + Count Symbol: box one symbol and every copy is counted (the desktop's autocount.py)
# w7l: w7k + Estimating Link link in Estimate (phase/item per takeoff item in the job, Excel/CSV/copy for Job Cost, Find Estimate Line by QS ref) (Dec 12)
# w7k: w7j + 3D Model: IFC quantities (from the model's shapes too) onto the estimate, Model vs Drawings, clashes between models with BCF
# w7j: w7i + Service: Dispatch Calendar, Technician Day (clock in with the phone's location), Reminders & Reviews, Online Booking & Payments
# w7i: w7h + Text & Scans in PDF Tools: find and replace, enhance scans, read aloud (Dec 12)
# w7h: w7g + field pins: punch items with photos and voice notes pinned on the drawing, sub punch packets, 360 site walk
# w7g: w7f + Multi-Item Takeoff: Also as in the takeoff column (Dec 12)
# w7f: w7e + Electrical and Ductwork calculators (Dec 12)
# w7e: w7d + Civil bid day: Bid Day (unbalancing inside guardrails, what-if markups, e-bid price file, CivilBid estimate out and in) and Quote Compare in the Civil Estimate window
# w7d: w7c + Christmas on the first screen: a Santa hat on the logo, "Merry Christmas" and "Jesus is the reason for the season", Dec 1 to Jan 6
# w7c: w7b + New RFI Here: RFI Pin, right-click or a held finger puts a pin and its RFI on the drawing
# w7b: w7a + PDF Tools > Pages > Print Check (preflight for print, Fix and Make PDF/X)
# w7a: w6z + the Tool Chest in the takeoff column (Dec 11)
# w6z: w6y + form math (forms work out their totals; PDF Tools > Form Math makes a calculated field) and PDF Tools > Pages > Save as Word
# w6y: w6x + Try Sample Floor Plan on the first screen
# w6x: w6w + the assembly builder (Trade Packs, Parts Library, Import Takeoff Templates)
# w6w: w6v + /app/ is the viewer itself (indexed), the brand strip (web-brand.js); was w6u (a phone starts on its main tools, not in Edit) + Calculators on the first screen, beside Service tools
# (the Dec 9-12 line: "w6zf"  # w6ze + Sync and Excel (the Bid Board and cost edits shared through your own OneDrive, Dropbox or Google Drive folder, or a sync file on a phone; Excel Live Sync with your bid workbook) and the Regional Cost Database; w6ze was: w6zd + Leads (stages, follow-ups due, ready-written emails, win)


def build_id():
    """The commit the build is made from (git short sha, "-changes" when
    the folder has uncommitted changes); "" outside git."""
    import subprocess
    try:
        sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
                             capture_output=True, text=True, check=True
                             ).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain",
                                "--untracked-files=no"], cwd=ROOT,
                               capture_output=True, text=True, check=True
                               ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""
    return sha + ("-changes" if dirty else "")


def web_version():
    """1.1.60-w6l-<commit>: the stage (QS_WEB_STAGE or --stage overrides
    WEB_STAGE, for a test build) and the commit it was built from."""
    stage = os.environ.get("QS_WEB_STAGE") or WEB_STAGE
    bid = build_id()
    return f"{version()}-{stage}" + (f"-{bid}" if bid else "")


def version():
    ns = {}
    with open(os.path.join(ROOT, "app", "__init__.py"), encoding="utf-8") as f:
        exec(f.read(), ns)                                # noqa: S102
    return ns["__version__"]


def viewer_page(text):
    """Mozilla's viewer page with the web version's scripts in place of
    the add-on's, and QuantiSheet's name on the tab."""
    if OLD_LINES not in text:
        raise SystemExit("viewer.html: the add-on's script lines moved; "
                         "update build_web_app.py")
    text = text.replace(OLD_LINES, new_lines(web_version()))
    text = text.replace(
        "<!-- Open in QuantiSheet: the only change to Mozilla's viewer page -->",
        "<!-- QuantiSheet on the web: the only change to Mozilla's viewer "
        "page -->")
    # the page reaches under an iPhone's home bar and notch; the toolbar
    # and the bottom bars pad themselves by the safe area (env(...))
    vp = 'content="width=device-width, initial-scale=1, maximum-scale=1"'
    if vp not in text:
        raise SystemExit("viewer.html: the viewport line moved; update build_web_app.py")
    text = text.replace(vp, vp[:-1] + ', viewport-fit=cover"')
    if "<title>" in text:
        start = text.index("<title>")
        end = text.index("</title>", start)
        text = text[:start] + "<title>QuantiSheet</title>" + text[end + 8:]
    # pdfjs/web/viewer.html is the same page as /app/: not indexed itself,
    # and it names /app/ as the one address to show
    text = text.replace(
        "<title>QuantiSheet</title>",
        "<title>QuantiSheet</title>\n"
        '    <meta name="robots" content="noindex, follow">\n'
        f'    <link rel="canonical" href="{CANONICAL}">', 1)
    return text


def index_page(viewer):
    """/app/ itself: the viewer page (viewer_page's result) with a <base>
    to pdfjs/web/, a real title and description, not indexed, and a line for
    a browser without JavaScript. Mozilla's licence block stays as it is."""
    text = viewer
    meta = '<meta charset="utf-8">'
    if meta not in text or "<body" not in text:
        raise SystemExit("viewer.html: no charset line or body; update "
                         "build_web_app.py")
    text = text.replace(meta, meta + '\n    <base href="pdfjs/web/">', 1)
    text = text.replace("<title>QuantiSheet</title>",
                        f"<title>{INDEX_TITLE}</title>\n"
                        f'    <meta name="description" content="{INDEX_DESCRIPTION}">', 1)
    # Dec 29 (chief): not indexed, matching the X-Robots-Tag: noindex,
    # nofollow the site sends for /app/; the website's pages are the ones
    # search engines show
    text = text.replace('<meta name="robots" content="noindex, follow">',
                        '<meta name="robots" content="noindex, nofollow">', 1)
    start = text.index("<body")
    end = text.index(">", start) + 1
    text = text[:end] + "\n    " + NOSCRIPT + text[end:]
    return text


# The practice drawing (Dec 11, approved by Jon: "Try Sample Floor Plan" on
# the first screen). A made-up one-storey floor plan at 1/4" = 1'-0" (18
# points to the foot) on a Letter sheet, written here byte by byte (no
# library needed). The page opens it with that scale set (web-qs.js).
SAMPLE_PPF = 18                  # points per foot at 1/4" = 1'-0"
SAMPLE_ORIGIN = (60, 150)        # the building's bottom-left corner
SAMPLE_SIZE = (36, 22)           # feet: living room 20 x 22, bedroom
                                 # 16 x 12, office 16 x 10


def _pdf_text(x, y, size, text):
    t = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    return f"BT /F1 {size} Tf {x} {y} Td ({t}) Tj ET\n"


def sample_plan_pdf():
    f = SAMPLE_PPF
    x0, y0 = SAMPLE_ORIGIN
    w, h = SAMPLE_SIZE[0] * f, SAMPLE_SIZE[1] * f
    x1, y1 = x0 + w, y0 + h
    xp = x0 + 20 * f                  # the partition 20 ft in
    yp = y0 + 12 * f                  # bedroom / office wall
    c = ""
    c += f"4 w {x0} {y0} m {x1} {y0} l {x1} {y1} l {x0} {y1} l h S\n"
    c += f"2 w {xp} {y0} m {xp} {y1} l S {xp} {yp} m {x1} {yp} l S\n"
    # dimension strings: 36' over the top, 22' up the left side
    c += f"0.5 w {x0} {y1 + 24} m {x1} {y1 + 24} l S "
    c += f"{x0} {y1 + 18} m {x0} {y1 + 30} l S {x1} {y1 + 18} m {x1} {y1 + 30} l S\n"
    c += f"{x0 - 24} {y0} m {x0 - 24} {y1} l S "
    c += f"{x0 - 30} {y0} m {x0 - 18} {y0} l S {x0 - 30} {y1} m {x0 - 18} {y1} l S\n"
    c += _pdf_text((x0 + x1) / 2 - 18, y1 + 28, 10, "36'-0\"")
    c += _pdf_text(x0 - 54, (y0 + y1) / 2, 10, "22'-0\"")
    c += _pdf_text(x0 + 110, y0 + 210, 14, "LIVING ROOM")
    c += _pdf_text(x0 + 116, y0 + 192, 10, "20'-0\" x 22'-0\"")
    c += _pdf_text(xp + 100, y0 + 110, 14, "BEDROOM")
    c += _pdf_text(xp + 92, y0 + 92, 10, "16'-0\" x 12'-0\"")
    c += _pdf_text(xp + 104, yp + 86, 14, "OFFICE")
    c += _pdf_text(xp + 92, yp + 68, 10, "16'-0\" x 10'-0\"")
    # title block
    c += f"1 w 456 24 m 756 24 l 756 110 l 456 110 l h S\n"
    c += _pdf_text(466, 90, 13, "PRACTICE DRAWING - MADE UP")
    c += _pdf_text(466, 72, 9, "Not a real building. For trying QuantiSheet.")
    c += _pdf_text(466, 56, 9, "A-101  FLOOR PLAN")
    c += _pdf_text(466, 36, 11, "SCALE: 1/4\" = 1'-0\"")
    body = c.encode("latin-1")
    objs = [b"<</Type/Catalog/Pages 2 0 R>>",
            b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
            b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 792 612]/Contents 4 0 R"
            b"/Resources<</Font<</F1 5 0 R>>>>>>",
            b"<</Length " + str(len(body)).encode() + b">>stream\n" + body +
            b"\nendstream",
            b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica"
            b"/Encoding/WinAnsiEncoding>>",
            b"<</Title(Practice floor plan - made up)/Producer(QuantiSheet)>>"]
    out = bytearray(b"%PDF-1.4\n")
    offs = []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += f"{i} 0 obj".encode() + o + b"endobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for o in offs:
        out += f"{o:010d} 00000 n \n".encode()
    out += (f"trailer<</Size {len(objs) + 1}/Root 1 0 R/Info 6 0 R>>\n"
            f"startxref\n{xref}\n%%EOF\n").encode()
    return bytes(out)


GUIDE_NAME = "QuantiSheet-Features-and-How-To.pdf"
# the Android app opens this one (web-qs.js GUIDE_ANDROID)
GUIDE_ANDROID_NAME = "QuantiSheet-Features-and-How-To-Android.pdf"


def build(out):
    if os.path.isdir(out):
        shutil.rmtree(out)
    os.makedirs(out)
    for need in ("pdf.mjs", "pdf.worker.mjs"):
        if not os.path.isfile(os.path.join(EXT, "pdfjs", "build", need)):
            raise SystemExit(f"browser_extension/pdfjs/build/{need} is "
                             "missing: the viewer can't open a PDF without "
                             "it (PDF.js 4.10.38)")
    shutil.copytree(os.path.join(EXT, "pdfjs"), os.path.join(out, "pdfjs"),
                    ignore=shutil.ignore_patterns("*.map"))
    viewer = os.path.join(out, "pdfjs", "web", "viewer.html")
    with open(viewer, encoding="utf-8") as f:
        text = viewer_page(f.read())
    with open(viewer, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    shutil.copy2(os.path.join(EXT, "takeoff.js"), out)
    for name in ("web-telemetry.js", "web-lang.js", "web-tone.js", "web-print.js", "web-qs.js", "web-brand.js", "web-edit.js", "web-redact.js", "web-jobs.js",
                 "web-py.js",
                 "web-estimate.js", "web-bid.js", "web-calc.js", "web-pdf.js",
                 "web-bidprep.js", "web-rfipin.js", "web-field.js",
                 "web-ifc.js",
                 "web-count.js", "web-site.js", "web-extnames.js", "web-chat.js", "open.html", "open.js",
                 "web-sign.js",
                 "web-phone.js", "web-tablet.js", "web-ocr.js",
                 "web-protect.js", "web-compliance.js", "web-formcalc.js",
                 "web-bidboard.js", "web-homeowner.js", "web-ask.js",
                 "web-review.js", "web-translate.js",
                 "web-tools.js", "web-read.js", "web-3d.js", "web-sync.js", "web-markups.js",
                 "web-keys.js", "web-space.js", "web-offline.js",
                 "web-ai.js", "web-aiapps.js", "pdf-lib.min.js",
                 "pdf-lib.LICENSE.md"):
        shutil.copy2(os.path.join(ROOT, "web_app", name), out)
    for name in STORE_SCRIPTS if store_app() else ():
        shutil.copy2(os.path.join(ROOT, "web_app", name), out)
    # the script font (Dec 22): Dancing Script, the desktop's own two files
    # (app/data/fonts, SIL OFL 1.1), and fontkit (MIT) that pdf-lib needs
    # to write it; web-edit.js loads them the first time Script is picked
    fonts = os.path.join(out, "fonts")
    os.makedirs(fonts)
    for name in SCRIPT_FONT_FILES:
        shutil.copy2(os.path.join(ROOT, "app", "data", "fonts", name), fonts)
    for name in ("fontkit.umd.min.js", "fontkit.LICENSE.md"):
        shutil.copy2(os.path.join(ROOT, "web_app", "fonts", name), fonts)
    # the same two font files as a script (web-edit.js reads them with a
    # script tag: it makes no network requests of its own)
    import base64
    data = {}
    for name in SCRIPT_FONT_FILES:
        if name.endswith(".ttf"):
            with open(os.path.join(fonts, name), "rb") as f:
                data[name] = base64.b64encode(f.read()).decode("ascii")
    with open(os.path.join(fonts, "script-fonts.js"), "w",
              encoding="ascii", newline="\n") as f:
        f.write("// Dancing Script (SIL Open Font License 1.1, DancingScript-"
                "OFL.txt beside this file)\nself.QSScriptFonts = "
                + json.dumps(data) + ";\n")
    # the screens in Spanish and French (web-lang.js): the desktop's own
    # word lists
    os.makedirs(os.path.join(out, "lang"))
    for code in LANG_CODES:
        shutil.copy2(os.path.join(ROOT, "app", "data", "lang",
                                  code + ".json"),
                     os.path.join(out, "lang", code + ".json"))
    os.makedirs(os.path.join(out, "sample"))
    with open(os.path.join(out, "sample", "practice-floor-plan.pdf"),
              "wb") as f:
        f.write(sample_plan_pdf())
    # the Features and How-To Guide for iPad, iPhone, Android and the
    # website (tools/build_guides.py keeps web_app/help/ up to date); the
    # first screen's guide button opens it
    os.makedirs(os.path.join(out, "help"))
    for name in (GUIDE_NAME, GUIDE_ANDROID_NAME):
        guide = os.path.join(ROOT, "web_app", "help", name)
        if not os.path.isfile(guide):
            raise SystemExit("web_app/help/" + name + " is missing: run "
                             "python tools/build_guides.py")
        shutil.copy2(guide, os.path.join(out, "help", name))
    has_py = py_files(out)
    has_ocr = has_py and ocr_files(out)
    pairs = translate_files(out) if has_py else []
    with open(os.path.join(out, "index.html"), "w", encoding="utf-8",
              newline="\n") as f:
        f.write(index_page(text))
    with open(os.path.join(out, "version.json"), "w", encoding="utf-8") as f:
        info = {"version": web_version(), "desktop": version()}
        if has_py:
            # what the estimating engine loads (web-py.js)
            info["estimate"] = True
            info["packages"] = ["sqlite3"]
            # loaded when a tool asks (web-py.js ensure)
            have = [n for n in PYODIDE_OPTIONAL
                    if os.path.isfile(os.path.join(out, "pyodide", n))]
            info["later"] = [{"numpy": "numpy", "opencv_python":
                              "opencv-python", "segno": "segno",
                              "shapely": "shapely"}[
                                  n.split("-")[0]] for n in have]
            # pure-Python wheels that aren't Pyodide packages: installed
            # from the file (web-py.js ensure)
            info["wheels"] = {n.split("-")[0]: n for n in have
                              if n.endswith("-py3-none-any.whl")}
        if store_app():
            info["target"] = "store"       # inside the store apps only
            if has_py:
                info["auto"] = True        # web-auto.js: Auto Takeoff
        if has_ocr:
            info["ocr"] = True             # web-ocr.js: Make Searchable
        if pairs:
            info["translate"] = pairs      # web-translate.js: the pairs
        json.dump(info, f)
    # works offline (Dec 22): sw.js, stamped with this build's version and
    # the files it keeps; version.json says how big Get Ready is
    shell_mb, ready_mb = offline_worker(out)
    with open(os.path.join(out, "version.json"), encoding="utf-8") as f:
        info = json.load(f)
    info["offline"] = {"shell_mb": shell_mb, "ready_mb": ready_mb}
    with open(os.path.join(out, "version.json"), "w", encoding="utf-8") as f:
        json.dump(info, f)
    check_public(out)
    return out


# What the service worker keeps (web_app/sw.js, Dec 22). The app itself
# (page, scripts, PDF.js, word lists) is kept when it first opens; the
# engine and the rest below with Get Ready for Offline, or the first time
# each is used. The optional engine parts (numpy, OpenCV, segno), OCR and
# translation models are kept only when used.
OFFLINE_LATER = ("pyodide/", "py/", "help/", "ocr/", "translate/",
                 "pdfjs/web/cmaps/", "pdfjs/web/standard_fonts/", "fonts/")
OFFLINE_READY = ("pyodide/", "py/", "help/", "pdfjs/web/cmaps/",
                 "pdfjs/web/standard_fonts/", "fonts/")
OFFLINE_SKIP = ("numpy-", "opencv_python-", "segno-")


def offline_worker(out):
    """Write sw.js from web_app/sw.js with this build's version and its
    lists. Returns (MB kept at once, MB Get Ready keeps)."""
    shell, ready, sizes = [], [], {}
    for base, _dirs, files in os.walk(out):
        for name in files:
            p = os.path.join(base, name)
            rel = os.path.relpath(p, out).replace(os.sep, "/")
            sizes[rel] = os.path.getsize(p)
            if rel in ("sw.js",) or rel.endswith(".map"):
                continue
            if not rel.startswith(OFFLINE_LATER):
                shell.append(rel)
            elif rel.startswith(OFFLINE_READY) and \
                    not name.startswith(OFFLINE_SKIP):
                ready.append(rel)
    shell.sort()
    ready.sort()
    with open(os.path.join(ROOT, "web_app", "sw.js"), encoding="utf-8") as f:
        src = f.read()
    for key in ("__VERSION__", "__SHELL__", "__READY__"):
        if key not in src:
            raise SystemExit(f"web_app/sw.js: {key} is missing")
    src = (src.replace("__VERSION__", web_version())
           .replace("__SHELL__", json.dumps(shell))
           .replace("__READY__", json.dumps(ready)))
    with open(os.path.join(out, "sw.js"), "w", encoding="utf-8",
              newline="\n") as f:
        f.write(src)
    mb = lambda names: round(sum(sizes[n] for n in names) / 1e6, 1)  # noqa: E731
    return mb(shell), mb(ready)


# Our own files in the build are public: no person's name, no account
# (comments included), and no update address.
PRIVATE = re.compile(r"\b(Chief|Jon|jdougherty\w*)\b|r2\.dev|pub-[0-9a-f]{8}")


def check_public(out):
    mine = list(scripts()) + ["index.html", "version.json", "open.html",
                            "sw.js",
                            ] + [os.path.join("lang", c + ".json")
                                 for c in LANG_CODES] + [
                            "open.js",
                            os.path.join("pdfjs", "web", "viewer.html")]
    bad = []
    for rel in mine:
        p = os.path.join(out, rel)
        if rel == "pdf-lib.min.js" or not os.path.isfile(p):
            continue
        with open(p, encoding="utf-8", errors="replace") as f:
            for n, line in enumerate(f, 1):
                if PRIVATE.search(line):
                    bad.append(f"{rel}:{n}")
    if bad:
        raise SystemExit("private words in the public web files: "
                         + ", ".join(bad[:10]))


def _sha(path):
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def pyodide_dir():
    return os.environ.get("QS_PYODIDE") or os.path.join(ROOT, "_incoming",
                                                        "pyodide")


# a module the web needs a name from, with nothing private in it: the
# update checker's addresses stay out of the web version
STUBS = {
    "app.updatecheck": 'UPDATE_BASE = ""\nUPDATE_HOST = ""\n',
    # Back Office is a separate desktop program: on the web each of its
    # steps says so (the service windows show it), never a Python error
    "app.backoffice_hook": (
        'MESSAGE = ("Back Office is a desktop program - use the QuantiSheet '
        'desktop app for this.")\n'
        'def _desktop_only(*a, **k):\n'
        '    try:\n'
        '        from app import webqt\n'
        '        webqt.NOTES.append({"kind": "info", "title": "Back Office", '
        '"text": MESSAGE})\n'
        '    except Exception:\n'
        '        pass\n'
        '    raise RuntimeError(MESSAGE)\n'
        'launch_snapshot = launch = write_snapshot = write_given_snapshot = '
        'open_from_window = snapshot = _desktop_only\n'),
}

# never in the web version, whatever the list says
# (Dec 10, Jon: automatic takeoff on the web - the AI Takeoff engine,
# app.aitakeoff, reads linework and text and is no language model, so it
# ships; its desktop window and the AI connections, app.ai.*, never do)
NEVER = ("app.main_window", "app.mw_", "app.viewer", "app.docks", "app.ai.",
         "app.aitakeoff_ui", "app.proposal_ai", "app.secretstore",
         "app.betalicense", "app.packaged", "app.collab", "app.mail",
         "app.sign",
         # the automatic takeoff engines: not in the public web files
         # (Jon, Dec 10 2026: "no code public"), so automatic takeoff is
         # on the desktop only
         # (Count Symbol's matcher, app.autocount, is the one exception:
         # Jon, Dec 16, "Keep Count Symbol on the web")
         "app.autoscale", "app.autotakeoff",
         "app.autowalls", "app.tradetakeoff", "app.review_queue",
         "app.rerun", "app.civiltakeoff", "app.structural",
         "app.sitework", "app.envelope",
         # the fittings counters are takeoff engines too
         "app.fittings", "app.runfittings",
         "app.label_search", "app.typed_count", "app.floorlayout")
# never in the copy inside the store apps either (--store-app): the
# desktop's windows and the AI connections. The takeoff engines above may
# go there (tools/web_modules_store.txt) but never on quantisheet.com.
STORE_NEVER = ("app.main_window", "app.mw_", "app.viewer", "app.docks",
               "app.ai.", "app.aitakeoff_ui", "app.proposal_ai",
               "app.secretstore", "app.betalicense", "app.packaged",
               "app.collab", "app.mail", "app.sign")


def web_modules():
    """tools/web_modules.txt: the app modules the web version ships."""
    with open(os.path.join(ROOT, "tools", "web_modules.txt"),
              encoding="utf-8") as f:
        mods = [ln.strip() for ln in f if ln.strip() and
                not ln.startswith("#")]
    bad = [m for m in mods if m == "app.ai" or m.startswith(NEVER)]
    if bad:
        raise SystemExit(f"never in the web version: {bad}")
    if store_app():
        with open(os.path.join(ROOT, "tools", "web_modules_store.txt"),
                  encoding="utf-8") as f:
            more = [ln.strip() for ln in f if ln.strip() and
                    not ln.startswith("#")]
        bad = [m for m in more if m == "app.ai" or
               m.startswith(STORE_NEVER)]
        if bad:
            raise SystemExit(f"never in the store apps either: {bad}")
        mods += [m for m in more if m not in mods]
    return mods


def _module_file(mod):
    p = os.path.join(ROOT, *mod.split("."))
    if os.path.isfile(p + ".py"):
        return p + ".py", "/".join(mod.split(".")) + ".pyc"
    if os.path.isfile(os.path.join(p, "__init__.py")):
        return (os.path.join(p, "__init__.py"),
                "/".join(mod.split(".")) + "/__init__.pyc")
    # a pip-installed package QuantiSheet shares (quanticalc, Dec 19)
    import importlib.util
    spec = importlib.util.find_spec(mod)
    if spec is not None and spec.origin and spec.origin.endswith(".py"):
        arc = "/".join(mod.split("."))
        return spec.origin, (arc + "/__init__.pyc" if
                             spec.origin.endswith("__init__.py") else
                             arc + ".pyc")
    raise SystemExit(f"{mod}: no such module")


COMPILE = r"""
import importlib.util, json, marshal, sys
out = {}
for arc, src, text in json.load(sys.stdin):
    if text is None:
        with open(src, "rb") as f:
            text = f.read().decode("utf-8")
    code = compile(text, arc[:-1], "exec", optimize=2, dont_inherit=True)
    data = (importlib.util.MAGIC_NUMBER + (0).to_bytes(4, "little") +
            (0).to_bytes(8, "little") + marshal.dumps(code))
    out[arc] = data.hex()
json.dump(out, sys.stdout)
"""


def _python313():
    """A Python 3.13 (Pyodide's), to compile with: this one, QS_PY313, or
    python3.13 / py -3.13 on the PATH."""
    if sys.version_info[:2] == (3, 13):
        return [sys.executable]
    if os.environ.get("QS_PY313"):
        return [os.environ["QS_PY313"]]
    for cand in (["python3.13"], ["py", "-3.13"]):
        if shutil.which(cand[0]):
            try:
                v = subprocess.run(cand + ["-c", "import sys; print(sys.version_info[:2])"],
                                   capture_output=True, text=True, timeout=60)
                if v.stdout.strip() == "(3, 13)":
                    return cand
            except (OSError, subprocess.SubprocessError):
                pass
    raise SystemExit("The web version's Python is compiled for Python 3.13 "
                     "(Pyodide's) - none found: install Python 3.13 or set "
                     "QS_PY313. Not built (no source is ever shipped).")


def compiled_modules():
    """{path in app.zip: .pyc bytes}: the listed modules compiled for
    Python 3.13 with docstrings and asserts left out (-OO); no .py file
    and no build path goes in. An unchecked .pyc (no source to compare)."""
    jobs = []
    for mod in web_modules():
        src, arc = _module_file(mod)
        jobs.append([arc, src, STUBS.get(mod)])
    r = subprocess.run(_python313() + ["-I", "-c", COMPILE],
                       input=json.dumps(jobs), capture_output=True, text=True,
                       timeout=600)
    if r.returncode:
        raise SystemExit("couldn't compile the web modules:\n" + r.stderr[-2000:])
    return {k: bytes.fromhex(v) for k, v in json.loads(r.stdout).items()}


def py_files(out):
    """pyodide/ (the checked Pyodide files) and py/app.zip (the modules in
    tools/web_modules.txt, compiled - never the desktop's source) beside
    the page. Without the
    Pyodide files the page still works; Estimate then says it isn't in
    this build."""
    import tarfile
    src = pyodide_dir()
    core = os.path.join(src, PYODIDE_CORE)
    if not os.path.isfile(core):
        print(f"note: {PYODIDE_CORE} isn't in {src} - Estimate and Fill Bid "
              "Form are left out of this build. Put the Pyodide files "
              "there (or set QS_PYODIDE to their folder): "
              f"https://github.com/pyodide/pyodide/releases/download/0.29.5/"
              f"{PYODIDE_CORE} and the wheels listed in PYODIDE_SHA.")
        return False
    dest = os.path.join(out, "pyodide")
    os.makedirs(dest)
    for name, want in PYODIDE_SHA.items():
        p = os.path.join(src, name)
        if _sha(p) != want:
            raise SystemExit(f"{name}: sha256 doesn't match - not built")
    with tarfile.open(core, "r:bz2") as t:
        for m in t.getmembers():
            base = os.path.basename(m.name)
            if m.isfile() and base in CORE_FILES:
                with t.extractfile(m) as f, open(os.path.join(dest, base),
                                                 "wb") as g:
                    shutil.copyfileobj(f, g)
    for name in PYODIDE_OPTIONAL:
        p = os.path.join(src, name)
        if os.path.isfile(p) and _sha(p) != PYODIDE_SHA_OPTIONAL[name]:
            raise SystemExit(f"{name}: sha256 doesn't match - not built")
    for name in list(PYODIDE_SHA) + list(PYODIDE_OPTIONAL):
        if name.endswith(".whl") and os.path.isfile(os.path.join(src, name)):
            shutil.copy2(os.path.join(src, name), dest)
    os.makedirs(os.path.join(out, "py"))
    app = os.path.join(ROOT, "app")
    with zipfile.ZipFile(os.path.join(out, "py", "app.zip"), "w",
                         zipfile.ZIP_DEFLATED) as z:
        for arc, data in compiled_modules().items():
            z.writestr(arc, data)
        for name in APP_DATA:
            full = os.path.join(app, "data", name)
            if os.path.isdir(full):
                for b2, _d2, f2 in os.walk(full):
                    for n2 in sorted(f2):
                        p2 = os.path.join(b2, n2)
                        z.write(p2, os.path.join("app", os.path.relpath(p2,
                                                                        app)))
            elif os.path.isfile(full):
                z.write(full, os.path.join("app", "data", name))
    return True


# Make Searchable (OCR, Dec 8): Tesseract in the browser, from npm's own
# packages (npm pack tesseract.js@7.0.0 tesseract.js-core@7.0.0
# @tesseract.js-data/eng@1.0.0), kept out of git like Pyodide: they come
# from QS_OCR (default _incoming/ocr/), checked against these sha256 (the
# same files as npm's sha512 integrity). Licenses: tesseract.js and
# tesseract.js-core Apache-2.0; the English data is Google's tessdata_best
# (Apache-2.0), integerised by the tesseract.js project (its package says
# MIT). Every file the page loads is here: the page never asks a CDN.
OCR_SHA = {
    "tesseract.js-7.0.0.tgz":
        "9a93bf51c3387f945d10a24bf8b3a4bf2e45c7c7161b8242aafbaf9d3c4b606a",
    "tesseract.js-core-7.0.0.tgz":
        "ba584355515eaff877552022853c0e71f2cb70466e759d1d6940484929718ee0",
    "tesseract.js-data-eng-1.0.0.tgz":
        "c9bddf2e2f0a214ac7918f3f4a3caf45e09ce8674fe26662ae7787ac8927f7bb",
}
# (package, file in it, where it goes under ocr/)
OCR_FILES = (
    ("tesseract.js-7.0.0.tgz", "package/dist/tesseract.min.js",
     "tesseract.min.js"),
    ("tesseract.js-7.0.0.tgz", "package/dist/worker.min.js", "worker.min.js"),
    ("tesseract.js-7.0.0.tgz", "package/LICENSE.md",
     "LICENSE-tesseract.js.txt"),
    # the LSTM-only cores (the English data has no legacy model): with
    # SIMD (current Safari, Chrome, Edge, Firefox) and without
    ("tesseract.js-core-7.0.0.tgz", "package/tesseract-core-simd-lstm.wasm.js",
     "core/tesseract-core-simd-lstm.wasm.js"),
    ("tesseract.js-core-7.0.0.tgz", "package/tesseract-core-lstm.wasm.js",
     "core/tesseract-core-lstm.wasm.js"),
    ("tesseract.js-core-7.0.0.tgz", "package/LICENSE",
     "LICENSE-tesseract.js-core.txt"),
    ("tesseract.js-data-eng-1.0.0.tgz",
     "package/4.0.0_best_int/eng.traineddata.gz", "lang/eng.traineddata.gz"),
)
OCR_NOTICE = """Make Searchable (OCR) in QuantiSheet on the web reads scanned pages
on the device with these, unchanged from npm:

tesseract.js 7.0.0        Apache-2.0   LICENSE-tesseract.js.txt
tesseract.js-core 7.0.0   Apache-2.0   LICENSE-tesseract.js-core.txt
  (Tesseract OCR 5, Apache-2.0, built for WebAssembly)
lang/eng.traineddata.gz   from @tesseract.js-data/eng 1.0.0: Google's
  tessdata_best English model (Apache-2.0,
  https://github.com/tesseract-ocr/tessdata_best), integerised by the
  tesseract.js project
"""


def ocr_dir():
    return os.environ.get("QS_OCR") or os.path.join(ROOT, "_incoming", "ocr")


def ocr_files(out):
    """ocr/ (the checked Tesseract files) beside the page. Without them
    the page still works; Make Searchable then says it isn't in this
    build."""
    import tarfile
    src = ocr_dir()
    if not all(os.path.isfile(os.path.join(src, n)) for n in OCR_SHA):
        print("note: no OCR files in", src, "- Make Searchable left out")
        return False
    for name, want in OCR_SHA.items():
        if _sha(os.path.join(src, name)) != want:
            raise SystemExit(f"{name}: sha256 doesn't match - not built")
    dest = os.path.join(out, "ocr")
    for pkg, member, rel in OCR_FILES:
        with tarfile.open(os.path.join(src, pkg), "r:gz") as t:
            m = t.getmember(member)
            if not m.isfile():
                raise SystemExit(f"{pkg}: {member} isn't a file")
            path = os.path.join(dest, *rel.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with t.extractfile(m) as f, open(path, "wb") as g:
                shutil.copyfileobj(f, g)
    with open(os.path.join(dest, "NOTICE.txt"), "w", encoding="utf-8") as f:
        f.write(OCR_NOTICE)
    return True


# Translate Document (web-translate.js): the Bergamot translator built
# for WebAssembly (npm @browsermt/bergamot-translator 0.4.9, MPL-2.0) and
# Mozilla's Firefox translation models (MPL-2.0), kept out of git like
# Pyodide: they come from QS_TRANSLATE (default _incoming/translate/,
# filled by tools/fetch_translate_models.py) and are checked against the
# sha256 in tools/translate_models.json. The build ships the language
# pairs it finds there (English <-> Spanish by default; about 25 MB for
# each direction of a language). Every file the page loads is here: the
# page never asks another site, and the PDF's words never leave it.
TRANSLATE_FILES = (
    ("package/worker/translator-worker.js", "translator-worker.js"),
    ("package/worker/bergamot-translator-worker.js",
     "bergamot-translator-worker.js"),
    ("package/worker/bergamot-translator-worker.wasm",
     "bergamot-translator-worker.wasm"),
)
TRANSLATE_NOTICE = """Translate Document in QuantiSheet on the web translates on the device
with these, unchanged:

translator-worker.js, bergamot-translator-worker.js and .wasm
  from npm @browsermt/bergamot-translator 0.4.9, Mozilla Public License
  2.0. Source: https://github.com/browsermt/bergamot-translator
models/
  Mozilla's Firefox translation models, Mozilla Public License 2.0.
  Source: https://github.com/mozilla/translations (the files are the
  released models listed in tools/translate_models.json of QuantiSheet's
  source)

The Mozilla Public License 2.0: https://www.mozilla.org/MPL/2.0/
"""


def translate_dir():
    return os.environ.get("QS_TRANSLATE") or os.path.join(
        ROOT, "_incoming", "translate")


def translate_manifest():
    with open(os.path.join(ROOT, "tools", "translate_models.json"),
              encoding="utf-8") as f:
        return json.load(f)


def translate_files(out):
    """translate/ (the checked engine and the language pairs found)
    beside the page; returns the pairs, such as ["en-es", "es-en"].
    Without them the page still works; Translate Document then says it
    isn't in this build."""
    import tarfile
    src, man = translate_dir(), translate_manifest()
    eng = os.path.join(src, man["engine"]["name"])
    if not os.path.isfile(eng):
        print("note: no translation files in", src,
              "- Translate Document left out")
        return []
    if _sha(eng) != man["engine"]["sha256"]:
        raise SystemExit(f"{man['engine']['name']}: sha256 doesn't match "
                         "- not built")
    pairs, listing = [], {}
    for pair, info in man["pairs"].items():
        files = [os.path.join(src, "models", pair, f["name"])
                 for f in info["files"]]
        if not all(os.path.isfile(p) for p in files):
            continue
        for p, f in zip(files, info["files"]):
            if _sha(p) != f["sha256"]:
                raise SystemExit(f"{pair}/{f['name']}: sha256 doesn't "
                                 "match - not built")
        pairs.append(pair)
        listing[pair] = [{"kind": f["kind"], "name": f["name"],
                          "bytes": f["bytes"]} for f in info["files"]]
    if not pairs:
        print("note: no language models in", src,
              "- Translate Document left out")
        return []
    dest = os.path.join(out, "translate")
    os.makedirs(dest, exist_ok=True)
    with tarfile.open(eng, "r:gz") as t:
        for member, rel in TRANSLATE_FILES:
            m = t.getmember(member)
            if not m.isfile():
                raise SystemExit(f"{member} isn't a file")
            with t.extractfile(m) as f, open(os.path.join(dest, rel),
                                             "wb") as g:
                shutil.copyfileobj(f, g)
    for pair in pairs:
        os.makedirs(os.path.join(dest, "models", pair))
        for f in man["pairs"][pair]["files"]:
            shutil.copy2(os.path.join(src, "models", pair, f["name"]),
                         os.path.join(dest, "models", pair, f["name"]))
    with open(os.path.join(dest, "models.json"), "w", encoding="utf-8") as f:
        json.dump({"languages": man["languages"], "pairs": listing}, f)
    with open(os.path.join(dest, "NOTICE.txt"), "w", encoding="utf-8") as f:
        f.write(TRANSLATE_NOTICE)
    return pairs


def zip_it(out):
    rel = os.path.join(ROOT, "release", "web")
    os.makedirs(rel, exist_ok=True)
    kind = "store" if store_app() else "web"
    path = os.path.join(rel, f"quantisheet-{kind}-{web_version()}.zip")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for base, _dirs, files in os.walk(out):
            for name in sorted(files):
                full = os.path.join(base, name)
                z.write(full, os.path.relpath(full, out))
    return path


def main(argv):
    if "--store-app" in argv:            # the copy inside the store apps
        argv = [a for a in argv if a != "--store-app"]
        os.environ["QS_WEB_TARGET"] = "store"
    if "--no-estimate" in argv:          # a build without the engine
        argv = [a for a in argv if a != "--no-estimate"]
        os.environ["QS_PYODIDE"] = os.path.join(ROOT, "_no_pyodide_")
    if "--stage" in argv:                # a test build: --stage w6s
        k = argv.index("--stage")
        os.environ["QS_WEB_STAGE"] = argv[k + 1]
        argv = argv[:k] + argv[k + 2:]
    check = "--no-check" not in argv     # (a quick local build only)
    argv = [a for a in argv if a != "--no-check"]
    out = argv[0] if argv else os.path.join(
        ROOT, "web_app", "dist-store" if store_app() else "dist")
    build(out)
    size = sum(os.path.getsize(os.path.join(b, f))
               for b, _d, fs in os.walk(out) for f in fs)
    print("built", out, f"({size / 1e6:.1f} MB)")
    if check:
        deploy_check(out)
    else:
        print("note: --no-check: the deploy check didn't run - this build "
              "is not to go live")
    print("zip:", zip_it(out))
    return 0


def deploy_check(out):
    """tools/web_test/deploy_check.js (Dec 11): /app/ served with the site's
    /app/ security policy opens a PDF with no violation, the Python engine
    reaches ready, and a 30 ft line calibrates and measures 30.00 ft at
    page-fit, 75% and 200% on mixed sheet sizes. No zip when it fails."""
    node = shutil.which("node")
    if not node:
        raise SystemExit("the deploy check needs Node.js and Playwright "
                         "(npm i playwright): not zipped. --no-check skips "
                         "it for a local build that won't go live.")
    cmd = [node, os.path.join(ROOT, "tools", "web_test", "deploy_check.js"),
           out]
    with open(os.path.join(out, "version.json"), encoding="utf-8") as f:
        if not json.load(f).get("estimate") and os.environ.get(
                "QS_PYODIDE", "").endswith("_no_pyodide_"):
            cmd.append("--no-engine")
    r = subprocess.run(cmd, cwd=ROOT)
    if r.returncode:
        raise SystemExit("the deploy check failed (above): not zipped, not "
                         "to go live")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
