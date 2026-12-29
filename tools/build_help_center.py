"""Build the QuantiSheet Help Center: static pages for quantisheet.com/help/.

    python tools/build_help_center.py            # writes help_center/site/
    python tools/build_help_center.py OUT_DIR

The pages are plain HTML with one stylesheet (help.css) and one script
(help.js, the search). No inline scripts or styles, nothing from another
site, no cookies, no analytics: the site's strict security policy serves
them as they are. Upload the whole site/ folder to the bucket under help/
(chief deploys it to R2). The screenshots in src/img/ were taken from the
real web app on the made-up practice drawing and made-up files
(tools/web_test/*_made_up.py); nothing in them is a real job.

The content lives here, in PAGES, so the search index and the pages can
never disagree. tests/test_help_center.py checks that site/ is what this
script makes, every page has its screenshot, every link works, and the
pages carry no inline script or style.
"""
import html
import json
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "help_center", "src")
OUT = os.path.join(ROOT, "help_center", "site")

APP = "/app/"                 # QuantiSheet on the web
DOWNLOADS = "/#platforms"

# Where each tool is. "computer": the desktop app (Windows and Linux; Mac
# coming soon). "web": quantisheet.com/app and the iPhone, iPad and Android
# apps (on a phone, tools not on the bar are under More tools).
PAGES = [
    {
        "slug": "open-and-set-scale",
        "title": "Open a plan and set its scale",
        "summary": "Open a PDF plan set and tell QuantiSheet the scale "
                   "of each sheet so every measurement is right.",
        "img": "01-open-and-set-scale.jpg",
        "alt": "A floor plan open with the Takeoff panel showing the "
               "scale picker set to 1/4 inch = 1 foot",
        "computer": [
            "File > Open (Ctrl+O), or drag the PDF onto the window.",
            "On the Takeoff tab, pick the scale in the Scale box, or "
            "choose Auto Scale (Read Sheets) to read the scale printed on "
            "every sheet.",
            "No printed scale? Choose Calibrate (Set Scale), click both "
            "ends of a known dimension and type its length.",
            "Or Takeoff > Scale (Pick, Draw or Read the Sheet): one "
            "window to pick a standard scale, draw along a known length, "
            "or read the sheet's scale note. A scale it reads is set only "
            "when you press Use This Scale.",
            "A detail drawn at another scale gets its own region: in the "
            "same window pick its scale and Draw Its Box. What you measure "
            "inside the box uses it; the sheet's own scale doesn't change.",
        ],
        "web": [
            "Tap Open a PDF (or Try Sample Floor Plan to practise).",
            "Tap Takeoff. When the sheet says its scale, tap Use it.",
            "Otherwise pick it in Set scale..., or tap By two points, "
            "tap both ends of a known dimension and type its length.",
            "A detail at another scale: Detail at another scale, pick its "
            "scale, tap two corners around it.",
        ],
        "tips": [
            "Check the scale on a dimension you know before you measure: "
            "measure it once and compare.",
            "A scale read from the title block is marked unconfirmed until "
            "you check it.",
        ],
        "words": "calibrate scale viewport sheet dimension open pdf plan",
    },
    {
        "slug": "measure",
        "title": "Measure lengths and areas",
        "summary": "Trace walls, runs and rooms. Totals add up by item "
                   "as you go.",
        "img": "02-measure.jpg",
        "alt": "The living room measured as 440 square feet and an "
               "interior wall as 22 feet",
        "computer": [
            "Takeoff tab > Length or Area. Type what you are measuring "
            "(Base, Carpet) when it asks.",
            "Click each corner. Double-click or press Enter to finish.",
            "Cutout (Deduct) takes an opening out of an area. Wall Area "
            "multiplies a length by a height.",
            "Totals are in the Estimate panel (F9).",
        ],
        "web": [
            "Tap Takeoff, type a Name (Living room floor), then tap Length "
            "or Area.",
            "Tap each corner, then Done. Snap to the drawing's line ends "
            "puts each point on the line.",
            "The totals are under the tools. Undo takes back the last "
            "point or run.",
        ],
        "tips": [
            "Hold Shift for a straight or 45-degree line.",
            "Copy As adds the same points as another item: a room's area "
            "also gives its perimeter.",
        ],
        "words": "length area polyline cutout deduct wall trace room "
                 "square feet",
    },
    {
        "slug": "count",
        "title": "Count fixtures and devices",
        "summary": "Click each symbol once. Counts are numbered on the "
                   "sheet so nothing is counted twice.",
        "img": "03-count.jpg",
        "alt": "Seven outlets counted, each with a numbered red dot",
        "computer": [
            "Takeoff tab > Count. Name the item (Outlets) and click each "
            "symbol.",
            "Count Symbol: box one symbol. Every copy is outlined in red, "
            "turned and mirrored ones too, and a bar floats at the bottom "
            "of the sheet: slide Exact to Loose, look on This sheet, "
            "Every sheet, or a box or polygon you draw, click a copy to "
            "leave it out, then Count.",
            "Save to Tray keeps the symbol: Takeoff > Symbol Tray counts "
            "it on the next sheet in one click (right-click for every "
            "sheet).",
            "Count by Label counts tags such as WC or EXIT. Check Takeoff "
            "(Ctrl+Alt+K) looks every count over before you price it.",
        ],
        "web": [
            "Tap Takeoff, type a Name, tap Count and tap each symbol.",
            "Tap Count again (or Done) when you are finished.",
            "Estimate > More tools > Count Symbol: Box a Symbol, drag "
            "around one. The same red outlines, Exact to Loose slider, "
            "This sheet, Every sheet, Box or Polygon, tap a copy to leave "
            "it out, Save to Tray, then Count.",
        ],
        "tips": [
            "Use a Tool Chest tool (Outlets, Doors, Light Fixtures) to get "
            "the same name and colour every time.",
        ],
        "words": "count symbol fixtures devices outlets doors each",
    },
    {
        "slug": "build-an-estimate",
        "title": "Build an estimate",
        "summary": "Your takeoff becomes the estimate. Add a unit cost to "
                   "each item and the totals, overhead and profit follow.",
        "img": "04-estimate.jpg",
        "alt": "The Estimate window with unit costs on three items and a "
               "total of $3,671.00",
        "computer": [
            "Open the Estimate panel (View > Bottom Panels, F9) or the "
            "Estimate tab.",
            "Type a unit cost on each line, or price from a Cost Book or "
            "an assembly.",
            "One click: right-click a measurement (or an item in the "
            "Takeoff panel) > Price With an Assembly. A 169 sq ft room "
            "with Drywall - 1/2\" Board (by Area) shows 6 boards at 10% "
            "waste, screws, mud, tape and the labor, priced; Apply puts it "
            "in the estimate in place of the unpriced line.",
            "Markups & Proposal sets overhead, profit and the client.",
        ],
        "web": [
            "Tap Estimate. Every takeoff item is listed with its quantity.",
            "Type each unit cost. Add a line for things not on the plan "
            "(a dumpster, a permit).",
            "Or tap Assembly... on an unpriced line: pick the assembly, "
            "set the waste, see its material and labor lines, then Apply "
            "to the Estimate.",
            "Markups & Proposal... sets overhead and profit. Save Job keeps "
            "the prices with the PDF.",
        ],
        "tips": [
            "Regional Cost Database and Location Factors adjust prices to "
            "the job's city.",
        ],
        "words": "estimate price unit cost overhead profit markup total "
                 "cost book assembly",
    },
    {
        "slug": "export",
        "title": "Export quantities, estimates and proposals",
        "summary": "Send your numbers to Excel, a client-ready proposal "
                   "PDF or a CSV.",
        "img": "05-export.jpg",
        "alt": "The Estimate window's buttons: Estimate (Excel), "
               "Assemblies (Excel), Proposal (PDF)",
        "computer": [
            "Estimate tab > Output: Create Proposal, or Export My "
            "Estimate for Excel.",
            "File > Export To turns the PDF itself into Word, Excel, "
            "PowerPoint, images or PDF/A.",
        ],
        "web": [
            "In Estimate: Estimate (Excel), Assemblies (Excel) or Proposal "
            "(PDF).",
            "In Takeoff: Quantities (CSV) for the bare quantities.",
            "PDF Tools > Pages: Export to Excel or Save as Word for a "
            "report or table in the PDF.",
        ],
        "tips": [
            "Files are made on your device. Nothing is uploaded.",
            "In the free version, proposal, quote, estimate and takeoff "
            "sheet PDFs carry a light QuantiSheet watermark and a small "
            "footer: \u201cMeasured with QuantiSheet \u2014 Free PDF "
            "Takeoff (quantisheet.com)\u201d. Filled-in bid forms stay "
            "unmarked.",
        ],
        "words": "export excel xlsx csv proposal pdf word docx download "
                 "save watermark footer free edition",
    },
    {
        "slug": "bid-prep",
        "title": "Bid Prep: read the spec book",
        "summary": "Get the bid-day answers (bid forms, bonds, insurance, "
                   "contract time, alternates) with the page each came "
                   "from.",
        "img": "06-bid-prep.jpg",
        "alt": "Bid Prep listing the bid forms found on pages 6, 7 and 8 "
               "of a spec book",
        "computer": [
            "Open the project manual, then Project Analysis > Bid Prep.",
            "Each card shows the answer, the sentence it came from and "
            "its page. Double-click to open the page with the sentence "
            "highlighted.",
            "Bid Prep Packet PDF makes a summary to hand to the team.",
        ],
        "web": [
            "Open the spec book and tap Bid Prep.",
            "Tap a page number to go there. Watch List adds your own "
            "things to look for on every job.",
        ],
        "tips": [
            "Badges say how far to trust each line: Answered, You fill in, "
            "Needs your check, Not in this book.",
            "Scanned pages are named; make them searchable (OCR) first.",
        ],
        "words": "bid prep spec book project manual bonds insurance "
                 "liquidated damages alternates contract time",
    },
    {
        "slug": "bid-form-fill",
        "title": "Fill a bid form from Excel",
        "summary": "Put your spreadsheet's prices on the owner's bid form "
                   "and check every line and the total add up.",
        "img": "07-bid-form-fill.jpg",
        "alt": "Bid Form from Excel showing every line checked OK and the "
               "total $2,223,050.00",
        "computer": [
            "Open the bid form PDF, then Estimate tab > Fill Bid Form from "
            "Excel.",
            "Pick your spreadsheet. QuantiSheet finds the bid form pages "
            "and matches the lines.",
            "Fill & Check writes the prices and checks the math line by "
            "line. Linked Bid Forms refill when the spreadsheet changes.",
        ],
        "web": [
            "Open the bid form, tap Bid Tools > Bid Form from Excel.",
            "Spreadsheet... picks the workbook. Find Bid Form, then Fill & "
            "Check.",
        ],
        "tips": [
            "A line that doesn't add up is shown in red with the reason "
            "before anything is written.",
        ],
        "words": "bid form excel spreadsheet fill prices check math total "
                 "owner schedule",
    },
    {
        "slug": "markup",
        "title": "Mark up a drawing",
        "summary": "Add boxes, clouds, arrows and notes, then save them "
                   "into the PDF.",
        "img": "08-markup.jpg",
        "alt": "A red box around the office, an arrow and the note Check "
               "office door swing",
        "computer": [
            "Markup tab: Rectangle, Cloud, Arrow, Text Box, Callout, "
            "Sticky Note, Stamp, Highlight.",
            "Markup Color and Line Styles set the look. Markups stay "
            "editable annotations.",
            "File > Save keeps them in the PDF.",
        ],
        "web": [
            "Tap Edit. Pick a shape (box, ellipse, line, arrow) and a "
            "colour, then drag.",
            "Text adds a note on empty paper, or changes the PDF's own "
            "words.",
            "Save PDF writes the markups into the file.",
        ],
        "tips": [
            "Redact removes what is under the box for good when you save; "
            "White-out only covers it.",
        ],
        "words": "markup cloud arrow note text box callout highlight "
                 "stamp redline comment",
    },
    {
        "slug": "compare",
        "title": "Compare two issues of a drawing set",
        "summary": "See what changed between revisions, sheet by sheet, "
                   "with each change clouded.",
        "img": "09-compare.jpg",
        "alt": "Compare Revisions listing A-101 with 2 changes, A-102 no "
               "change and A-103 added",
        "computer": [
            "Open the newer set, then File > Compare > Compare Revisions "
            "(Overlay) (Ctrl+Alt+O) and pick the older one.",
            "Red is the older drawing, green the newer; what did not "
            "change stays dark.",
            "Revision Changes (Old > New) shows which takeoff quantities "
            "changed.",
        ],
        "web": [
            "Open the newer set, then PDF Tools > Pages > Compare "
            "Revisions... and pick the older file.",
            "The list names each changed, unchanged and added sheet. Save "
            "the Comparison PDF to see the clouds.",
        ],
        "tips": [
            "Sheets are matched by sheet number, so a re-ordered set still "
            "compares.",
        ],
        "words": "compare revision overlay changes addendum issue diff "
                 "sheets",
    },
    {
        "slug": "ocr",
        "title": "Make scanned pages searchable (OCR)",
        "summary": "OCR is built in. Scanned pages get real text you can "
                   "find, copy and use in Bid Prep, with nothing to "
                   "install.",
        "img": "10-ocr.jpg",
        "alt": "Make Searchable reporting 3 pages made searchable at 94% "
               "average confidence",
        "computer": [
            "Document > Make Searchable (OCR).",
            "Pick the pages (the scanned ones are filled in) and start.",
            "The page looks exactly the same; the text is added under it.",
        ],
        "web": [
            "Open the menu (>> on a computer or iPad, More on a phone) > "
            "Make Searchable (OCR).",
            "It reads the scanned pages on your device, then Save "
            "searchable copy.",
        ],
        "tips": [
            "Built in on every version: you do not need to install "
            "Tesseract or any other program, and nothing is sent anywhere.",
            "Check Scan Quality and Straighten Scanned Pages help with "
            "crooked or faint scans.",
        ],
        "words": "ocr scan scanned searchable text recognition tesseract "
                 "find copy",
    },
]

GETTING_STARTED = {
    "slug": "getting-started",
    "title": "Getting Started",
    "summary": "Your first job in QuantiSheet, from opening a plan to "
               "sending a price.",
    "sections": [
        ("Get QuantiSheet",
         ["Use it in your browser at quantisheet.com/app, nothing to "
          "install. It also runs as an app on Windows, Linux, iPhone, "
          "iPad and Android. The Mac app is coming soon.",
          "Your PDFs stay on your device. Nothing is uploaded and there "
          "is no account to make."]),
        ("1. Open a plan",
         ["Open a PDF plan set, or start with the practice floor plan "
          "(Try Sample Floor Plan on the first screen)."]),
        ("2. Set the scale",
         ["Tell QuantiSheet each sheet's scale before you measure. "
          "Check it against a dimension you know."]),
        ("3. Take off",
         ["Measure lengths and areas and count symbols. Give each item "
          "a name; totals add up by name."]),
        ("4. Price it",
         ["Open Estimate, type unit costs and set overhead and profit."]),
        ("5. Send it",
         ["Export the estimate to Excel or make a proposal PDF. Save Job "
          "keeps the takeoff and prices with the PDF."]),
        ("Before bid day",
         ["Run Bid Prep on the spec book, fill the bid form from your "
          "spreadsheet, and compare the latest addendum against the last "
          "set."]),
        ("Keyboard",
         ["On a computer, F1 opens help and Ctrl+K finds any tool, sheet "
          "or item by name."]),
    ],
    "words": "start first job install account begin tutorial overview",
}

CSS = """:root{--bg:#fbfbfd;--card:#fff;--ink:#1d1d1f;--sub:#6e6e73;
--line:#d2d2d7;--brand:#0e6a60;--brand-ink:#fff;--soft:#f2f6f5}
@media (prefers-color-scheme:dark){:root{--bg:#000;--card:#1c1c1e;
--ink:#f5f5f7;--sub:#a1a1a6;--line:#38383a;--brand:#3fb8a8;
--brand-ink:#00201c;--soft:#12201e}}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);
font:17px/1.5 -apple-system,BlinkMacSystemFont,"SF Pro Text","Segoe UI",
system-ui,Roboto,"Helvetica Neue",Arial,sans-serif}
a{color:var(--brand);text-decoration:none}
a:hover{text-decoration:underline}
.bar{position:sticky;top:0;z-index:2;background:rgba(251,251,253,.86);
-webkit-backdrop-filter:saturate(180%) blur(20px);
backdrop-filter:saturate(180%) blur(20px);border-bottom:1px solid var(--line)}
@media (prefers-color-scheme:dark){.bar{background:rgba(0,0,0,.72)}}
.bar .in{max-width:980px;margin:0 auto;padding:0 22px;height:52px;
display:flex;align-items:center;gap:18px}
.bar .home{display:flex;align-items:center;gap:8px;color:var(--ink);
font-weight:600}
.bar .home img{width:22px;height:22px}
.bar .sp{flex:1}
.bar .app{background:var(--brand);color:var(--brand-ink);border-radius:980px;
padding:6px 14px;font-size:14px;font-weight:600}
.bar .app:hover{text-decoration:none;opacity:.9}
main{max-width:980px;margin:0 auto;padding:0 22px 80px}
.hero{text-align:center;padding:64px 0 28px}
.hero h1{font-size:48px;line-height:1.08;letter-spacing:-.015em;margin:0 0 12px}
.hero p{font-size:21px;color:var(--sub);margin:0 auto;max-width:34em}
.search{max-width:620px;margin:28px auto 0;position:relative}
.search input{width:100%;font:inherit;font-size:19px;padding:14px 18px 14px 46px;
border:1px solid var(--line);border-radius:14px;background:var(--card);
color:var(--ink);outline:none}
.search input:focus{border-color:var(--brand);
box-shadow:0 0 0 4px color-mix(in srgb,var(--brand) 22%,transparent)}
.search .glass{position:absolute;left:17px;top:50%;width:18px;height:18px;
margin-top:-9px;border:2px solid var(--sub);border-radius:50%}
.search .glass:after{content:"";position:absolute;width:8px;height:2px;
background:var(--sub);right:-7px;bottom:-3px;transform:rotate(45deg)}
#results{max-width:620px;margin:10px auto 0;list-style:none;padding:0}
#results li a{display:block;padding:12px 16px;border-radius:12px;
color:var(--ink)}
#results li a:hover,#results li a:focus{background:var(--soft);
text-decoration:none;outline:none}
#results li b{display:block}
#results li span{color:var(--sub);font-size:15px}
#results .none{padding:12px 16px;color:var(--sub)}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));
gap:18px;margin-top:40px}
.card{display:block;background:var(--card);border-radius:18px;
overflow:hidden;color:var(--ink);border:1px solid var(--line);
transition:transform .2s ease,box-shadow .2s ease}
.card:hover{text-decoration:none;transform:translateY(-2px);
box-shadow:0 10px 30px rgba(0,0,0,.08)}
.card img{display:block;width:100%;aspect-ratio:16/10;object-fit:cover;
object-position:top left;border-bottom:1px solid var(--line)}
.card div{padding:16px 18px 20px}
.card b{display:block;font-size:19px;margin-bottom:4px}
.card span{color:var(--sub);font-size:15px}
.card.start{grid-column:1/-1;display:flex;align-items:center;
background:var(--soft)}
.card.start div{padding:26px 28px}
.card.start b{font-size:24px}
h2.sec{font-size:28px;margin:56px 0 0;letter-spacing:-.01em}
article{max-width:760px;margin:0 auto}
article .crumb{padding-top:36px;font-size:15px;color:var(--sub)}
article h1{font-size:40px;line-height:1.1;letter-spacing:-.015em;
margin:8px 0 10px}
article .lede{font-size:21px;color:var(--sub);margin:0 0 28px}
figure{margin:0 0 32px}
figure img{display:block;width:100%;height:auto;border-radius:14px;
border:1px solid var(--line);box-shadow:0 12px 40px rgba(0,0,0,.08)}
figure figcaption{font-size:14px;color:var(--sub);margin-top:10px;
text-align:center}
article h2{font-size:24px;margin:34px 0 8px;letter-spacing:-.005em}
article ol,article ul{padding-left:1.3em;margin:0}
article li{margin:6px 0}
.note{background:var(--soft);border-radius:14px;padding:16px 20px;
margin-top:30px;font-size:16px}
.note b{display:block;margin-bottom:4px}
.pager{display:flex;justify-content:space-between;gap:16px;margin-top:48px;
padding-top:22px;border-top:1px solid var(--line);font-size:16px}
footer{border-top:1px solid var(--line);color:var(--sub);font-size:13px}
footer .in{max-width:980px;margin:0 auto;padding:20px 22px 40px}
@media (max-width:640px){.hero{padding-top:40px}.hero h1{font-size:34px}
.hero p{font-size:18px}article h1{font-size:30px}.card.start{display:block}}
"""

JS = """/* Help Center search: the index is in search-index.js; nothing is sent
 * anywhere. */
(function () {
  "use strict";
  var box = document.getElementById("q"), list = document.getElementById("results");
  if (!box || !list || !window.QS_HELP_INDEX) return;
  var grid = document.getElementById("grid");
  function norm(s) { return (s || "").toLowerCase().replace(/[^a-z0-9$]+/g, " "); }
  var pages = window.QS_HELP_INDEX.map(function (p) {
    return { p: p, title: norm(p.title), all: norm(p.title + " " + p.summary + " " + p.text + " " + p.words) };
  });
  function score(e, words) {
    var s = 0;
    for (var i = 0; i < words.length; i++) {
      var w = words[i], hit = false;
      if (e.title.indexOf(w) >= 0) { s += 5; hit = true; }
      var re = new RegExp("(^| )" + w.replace(/[$]/g, "\\\\$"), "g");
      var n = (e.all.match(re) || []).length;
      if (n) { s += 1 + Math.min(n, 4); hit = true; }
      if (!hit) return 0;
    }
    return s;
  }
  function show() {
    var words = norm(box.value).split(" ").filter(Boolean);
    list.textContent = "";
    if (grid) grid.hidden = words.length > 0;
    if (!words.length) return;
    var found = pages.map(function (e) { return [score(e, words), e.p]; })
      .filter(function (x) { return x[0] > 0; })
      .sort(function (a, b) { return b[0] - a[0]; });
    if (!found.length) {
      var li = document.createElement("li"); li.className = "none";
      li.textContent = "Nothing found for \\u201c" + box.value.trim() + "\\u201d. Try another word, like scale, count or export.";
      list.appendChild(li); return;
    }
    found.forEach(function (x) {
      var li = document.createElement("li"), a = document.createElement("a");
      a.href = x[1].url;
      var b = document.createElement("b"); b.textContent = x[1].title;
      var s = document.createElement("span"); s.textContent = x[1].summary;
      a.appendChild(b); a.appendChild(s); li.appendChild(a); list.appendChild(li);
    });
  }
  box.addEventListener("input", show);
  box.addEventListener("keydown", function (e) {
    if (e.key === "Enter") { var a = list.querySelector("a"); if (a) location.href = a.href; }
  });
  var q = /[?&]q=([^&]*)/.exec(location.search);
  if (q) { box.value = decodeURIComponent(q[1].replace(/\\+/g, " ")); show(); }
  document.addEventListener("keydown", function (e) {
    if (e.key === "/" && document.activeElement !== box) { e.preventDefault(); box.focus(); }
  });
})();
"""

E = html.escape


def head(title, desc, depth=""):
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{E(title)}</title>
<meta name="description" content="{E(desc)}">
<meta name="color-scheme" content="light dark">
<link rel="stylesheet" href="{depth}help.css">
<link rel="icon" href="/img/mark.png">
</head>
<body>
<header class="bar"><div class="in">
<a class="home" href="{depth}index.html"><img src="/img/mark.png" alt="">QuantiSheet Help</a>
<span class="sp"></span>
<a href="/">quantisheet.com</a>
<a class="app" href="{APP}">Open QuantiSheet</a>
</div></header>
"""


FOOT = """<footer><div class="in">QuantiSheet Help Center. Screenshots use a
made-up practice drawing and made-up files. &copy; 2026 Allstate Services
LLC.</div></footer>
</body>
</html>
"""


def page_html(i, p):
    prev = PAGES[i - 1] if i > 0 else None
    nxt = PAGES[i + 1] if i + 1 < len(PAGES) else None
    steps = lambda items: "\n".join(f"<li>{E(s)}</li>" for s in items)
    tips = "".join(f"<p>{E(t)}</p>" for t in p["tips"])
    pager = '<nav class="pager">'
    pager += (f'<a href="{prev["slug"]}.html">&larr; {E(prev["title"])}</a>'
              if prev else '<a href="getting-started.html">&larr; Getting '
              'Started</a>')
    pager += (f'<a href="{nxt["slug"]}.html">{E(nxt["title"])} &rarr;</a>'
              if nxt else '<a href="index.html">All topics &rarr;</a>')
    pager += "</nav>"
    return head(p["title"] + " - QuantiSheet Help", p["summary"]) + f"""<main><article>
<div class="crumb"><a href="index.html">Help Center</a></div>
<h1>{E(p["title"])}</h1>
<p class="lede">{E(p["summary"])}</p>
<figure><img src="img/{p["img"]}" alt="{E(p["alt"])}" loading="lazy">
<figcaption>{E(p["alt"])}.</figcaption></figure>
<h2>On a computer</h2>
<ol>
{steps(p["computer"])}
</ol>
<h2>On the web, iPhone, iPad and Android</h2>
<ol>
{steps(p["web"])}
</ol>
<div class="note"><b>Good to know</b>{tips}</div>
{pager}
</article></main>
""" + FOOT


def start_html():
    g = GETTING_STARTED
    body = ""
    for h, paras in g["sections"]:
        body += f"<h2>{E(h)}</h2>\n" + "".join(f"<p>{E(x)}</p>\n" for x in paras)
    links = "\n".join(f'<li><a href="{p["slug"]}.html">{E(p["title"])}</a>'
                      f' - {E(p["summary"])}</li>' for p in PAGES)
    return head(g["title"] + " - QuantiSheet Help", g["summary"]) + f"""<main><article>
<div class="crumb"><a href="index.html">Help Center</a></div>
<h1>{E(g["title"])}</h1>
<p class="lede">{E(g["summary"])}</p>
{body}<h2>Each step, with a picture</h2>
<ul>
{links}
</ul>
<nav class="pager"><a href="index.html">&larr; Help Center</a>
<a href="{PAGES[0]["slug"]}.html">{E(PAGES[0]["title"])} &rarr;</a></nav>
</article></main>
""" + FOOT


def index_html():
    cards = "\n".join(
        f'<a class="card" href="{p["slug"]}.html"><img src="img/{p["img"]}" '
        f'alt="" loading="lazy"><div><b>{E(p["title"])}</b>'
        f'<span>{E(p["summary"])}</span></div></a>' for p in PAGES)
    return head("QuantiSheet Help Center",
                "How to use QuantiSheet: getting started and every main "
                "workflow, with pictures.") + f"""<main>
<section class="hero">
<h1>How can we help?</h1>
<p>Takeoff, estimating and PDF tools for builders. Find a how-to, or start
from the beginning.</p>
<div class="search"><span class="glass"></span>
<input id="q" type="search" placeholder="Search help (scale, count, export...)"
 aria-label="Search help" autocomplete="off" autofocus></div>
<ul id="results" aria-live="polite"></ul>
</section>
<div id="grid">
<div class="grid">
<a class="card start" href="getting-started.html"><div><b>Getting Started</b>
<span>{E(GETTING_STARTED["summary"])} Five steps, about ten minutes.</span>
</div></a>
{cards}
</div>
<h2 class="sec">More help</h2>
<p>The full <a href="{APP}help/QuantiSheet-Features-and-How-To.pdf">Features and
How-To Guide</a> (PDF) covers every tool. In the desktop app, Help &gt; Help
Center &amp; Tutorials has step-by-step tutorials with Show Me.
OCR is built in on every version, with nothing to install.</p>
</div>
</main>
<script src="search-index.js"></script>
<script src="help.js"></script>
""" + FOOT


def text_of(p):
    parts = p.get("computer", []) + p.get("web", []) + p.get("tips", [])
    for h, paras in p.get("sections", []):
        parts += [h] + paras
    return " ".join(parts)


def index_js():
    rows = [{"title": GETTING_STARTED["title"],
             "summary": GETTING_STARTED["summary"],
             "url": "getting-started.html", "words": GETTING_STARTED["words"],
             "text": text_of(GETTING_STARTED)}]
    rows += [{"title": p["title"], "summary": p["summary"],
              "url": p["slug"] + ".html", "words": p["words"],
              "text": text_of(p)} for p in PAGES]
    return ("/* made by tools/build_help_center.py: edit PAGES there */\n"
            "window.QS_HELP_INDEX = " + json.dumps(rows, indent=1) + ";\n")


def files():
    """{relative path: text} for every generated text file."""
    out = {"index.html": index_html(), "getting-started.html": start_html(),
           "help.css": CSS, "help.js": JS, "search-index.js": index_js()}
    for i, p in enumerate(PAGES):
        out[p["slug"] + ".html"] = page_html(i, p)
    return out


def build(out=OUT):
    if os.path.isdir(out):
        shutil.rmtree(out)
    os.makedirs(os.path.join(out, "img"))
    for name, text in files().items():
        with open(os.path.join(out, name), "w", encoding="utf-8",
                  newline="\n") as f:
            f.write(text)
    for name in sorted(os.listdir(os.path.join(SRC, "img"))):
        shutil.copyfile(os.path.join(SRC, "img", name),
                        os.path.join(out, "img", name))
    return out


if __name__ == "__main__":
    print(build(sys.argv[1] if len(sys.argv) > 1 else OUT))
